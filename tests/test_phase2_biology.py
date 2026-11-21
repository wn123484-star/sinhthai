"""Comprehensive Phase 2 Unit Tests covering [ALIFE-T021] through [ALIFE-T036]. # [ALIFE-T040]"""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from core.config import load_settings
from core.engine import SimulationEngine
from core.snapshot_mgr import SnapshotManager
from core.state_db import enqueue_god_command
from core.validator import validate_extension
from core.warden import CapacityDeniedError
from entities.base_matter import make_matter_record
from entities.creature import create_cell_record
from entities.genetics import crossover_dna, handle_reproduction, mutate_dna
from entities.instinct_parser import parse_creature_instincts
from entities.interaction import apply_virx_exposure, handle_eat_interaction
from entities.speciation import SpeciationTracker
from visualizer.morphology import dna_to_morphology, render_morphology_svg


def _attach_all(eng: SimulationEngine) -> SpeciationTracker:
    eng.instinct_hook = parse_creature_instincts
    eng.interaction_hook = handle_eat_interaction
    eng.reproduce_hook = handle_reproduction
    tracker = SpeciationTracker(eng.settings)
    eng.speciation_hook = tracker.evaluate_tick
    eng.maintenance_hooks.append(apply_virx_exposure)
    return tracker


def _isolate_world(eng: SimulationEngine, *, disable_spawner: bool = True) -> None:
    eng.cache.entities.clear()
    eng.cache.live_cell_ids.clear()
    eng.cache.pher_ids.clear()
    eng.cache.virx_ids.clear()
    eng.cache.inert_ids.clear()
    eng.cache.dirty_entities.clear()
    eng.cache.deleted_entities.clear()
    for f in list(eng.cache.folders.values()):
        eng.cache.folder_entities[f.folder_id] = set()
        f.file_count = 0
    eng.ledger = eng.ledger.__class__()
    eng.spawner.ledger = eng.ledger
    if disable_spawner:
        eng.spawner.spawn_periodic = lambda *a, **kw: {"food": 0, "virx": 0}


class Phase2BiologyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="alife_p2_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_t021_instinct_traps_hoarding_pheromone_l5wall(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp)
        eng = SimulationEngine(settings, seed=31)
        _attach_all(eng)
        _isolate_world(eng)

        # 1. No Hoarding Trap: creature at max_cell_energy still eats .food
        f1 = next(iter(eng.cache.folders.values()))
        full_dna = {"vision": 0, "max_ap": 1, "digest": [".food"], "efficiency_pct": 80, "brain": ["EAT"], "toxic_hash": ""}
        c_full, _ = create_cell_record(eng.cache, f1, dna=full_dna, energy=settings.physics.max_cell_energy, tick=1, physics=settings.physics, rng=eng.rng)
        food, _ = make_matter_record(eng.cache, f1, ext="food", energy=100, tick=1, physics=settings.physics, rng=eng.rng)
        eng.cache.upsert_entity(c_full)
        eng.cache.upsert_entity(food)
        eng.ledger.record_init(c_full.energy + food.energy)
        eng.step()
        self.assertNotIn(food.entity_id, eng.cache.entities)
        self.assertLessEqual(c_full.energy, settings.physics.max_cell_energy)
        self.assertEqual(eng.run_energy_audit().delta, 0)

        # 2. Pheromone Loop Trap: ping-pong between two _P50 folders
        f_a = eng.biomes.create_folder(eng.cache, parent_id=None, biome="RUNG", pheromone=50)
        f_b = eng.biomes.create_folder(eng.cache, parent_id=f_a.folder_id, biome="RUNG", pheromone=50)
        loop_dna = {"vision": 2, "max_ap": 1, "digest": [".food"], "efficiency_pct": 50, "brain": ["FOLLOW_PHEROMONE"], "toxic_hash": ""}
        looper, _ = create_cell_record(eng.cache, f_b, dna=loop_dna, energy=30, tick=eng.tick, physics=settings.physics, rng=eng.rng)
        eng.cache.upsert_entity(looper)
        eng.ledger.record_init(looper.energy)
        eng.step()
        self.assertEqual(looper.folder_id, f_a.folder_id)
        eng.step()
        self.assertEqual(looper.folder_id, f_b.folder_id)

        # 3. L5 Wall Death Trap: creature at depth 5 with brain=["DIG"] burns AP & BMR without digging L6
        parent_f = f_b
        for _ in range(3):
            parent_f = eng.biomes.create_folder(eng.cache, parent_id=parent_f.folder_id, biome="HANG", pheromone=0)
        self.assertEqual(parent_f.level, 5)
        digger_dna = {"vision": 0, "max_ap": 3, "digest": [".food"], "efficiency_pct": 50, "brain": ["DIG", "DIG", "DIG"], "toxic_hash": ""}
        digger, _ = create_cell_record(eng.cache, parent_f, dna=digger_dna, energy=25, tick=eng.tick, physics=settings.physics, rng=eng.rng)
        eng.cache.upsert_entity(digger)
        eng.ledger.record_init(digger.energy)
        eng.run_ticks(5)
        self.assertNotIn(digger.entity_id, eng.cache.entities)  # Died slamming into L5 wall
        self.assertFalse(any(f.level > 5 for f in eng.cache.folders.values()))
        self.assertEqual(eng.run_energy_audit().delta, 0)
        eng.close()

    def test_t022_toxic_hash_and_virx_infection(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp)
        eng = SimulationEngine(settings, seed=12)
        _attach_all(eng)
        _isolate_world(eng)
        f1 = next(iter(eng.cache.folders.values()))

        pred_dna = {"vision": 0, "max_ap": 1, "digest": [".cell"], "efficiency_pct": 70, "brain": ["EAT"], "toxic_hash": ""}
        tox_dna = {"vision": 0, "max_ap": 1, "digest": [".food"], "efficiency_pct": 50, "brain": ["EAT"], "toxic_hash": "TOX_DEAD"}
        pred, _ = create_cell_record(eng.cache, f1, dna=pred_dna, energy=120, tick=1, physics=settings.physics, rng=eng.rng, queue_index=1)
        prey, _ = create_cell_record(eng.cache, f1, dna=tox_dna, energy=120, tick=1, physics=settings.physics, rng=eng.rng, queue_index=2)
        virx, _ = make_matter_record(eng.cache, f1, ext="virx", energy=0, tick=1, physics=settings.physics, rng=eng.rng)
        for r in (pred, prey, virx):
            eng.cache.upsert_entity(r)
            eng.ledger.record_init(r.energy)

        eng.step()
        # Predator tried to eat toxic prey -> poisoned by toxic_poison_penalty (40) AND prey survived
        self.assertIn(prey.entity_id, eng.cache.entities)
        self.assertLess(pred.energy, 120 - settings.physics.toxic_poison_penalty + 1)
        # .virx contact infected both
        self.assertGreater(prey.infected_until_tick, eng.tick)
        self.assertEqual(eng.run_energy_audit().delta, 0)
        eng.close()

    def test_t023_genetics_1000_crossovers_no_broken_json(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp)
        import random
        rng = random.Random(77)
        d1 = {"vision": 1, "max_ap": 2, "digest": [".food"], "efficiency_pct": 55, "brain": ["EAT", "REPRODUCE"], "toxic_hash": ""}
        d2 = {"vision": 3, "max_ap": 4, "digest": [".cell", ".food"], "efficiency_pct": 75, "brain": ["EAT", "MOVE_SIDE", "REPRODUCE"], "toxic_hash": "TOX_A"}
        mutations_seen = set()
        for _ in range(1000):
            child = crossover_dna(d1, d2, rng)
            mutated, shed = mutate_dna(child, rng, rate_pct=5)
            self.assertIn(mutated["vision"], (0, 1, 2, 3))
            self.assertIn(mutated["max_ap"], (1, 2, 3, 4, 5))
            self.assertGreaterEqual(len(mutated["brain"]), 1)
            for ext in mutated["digest"]:
                validate_extension(ext[1:])
            mutations_seen.add((mutated["vision"], tuple(mutated["digest"]), bool(mutated["toxic_hash"])))
            if shed:
                validate_extension(shed)
        self.assertGreater(len(mutations_seen), 15)

    def test_t024_wasteland_500_dfhd_and_pioneer_rescue(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp)
        eng = SimulationEngine(settings, seed=24)
        _attach_all(eng)
        _isolate_world(eng)
        f_dead = eng.biomes.create_folder(eng.cache, parent_id=None, biome="SAMAC", pheromone=0)
        for _ in range(500):
            w, raw = make_matter_record(eng.cache, f_dead, ext="dfhd", energy=0, tick=0, physics=settings.physics, rng=eng.rng)
            eng.warden.write_file(f_dead.rel_path, w.filename, raw, enforce_capacity=False)
            eng.cache.upsert_entity(w)

        normal_dna = {"vision": 0, "max_ap": 1, "digest": [".food"], "efficiency_pct": 50, "brain": ["EAT"], "toxic_hash": ""}
        pioneer_dna = {"vision": 0, "max_ap": 2, "digest": [".dfhd"], "efficiency_pct": 50, "brain": ["EAT", "EAT"], "toxic_hash": ""}
        with self.assertRaises(CapacityDeniedError):
            eng.warden.check_folder_entry(f_dead.rel_path, f_dead.file_count, eng.tick, is_pioneer_scavenger=False)

        self.assertTrue(eng._is_pioneer_for_folder(pioneer_dna, f_dead))
        pioneer, raw_p = create_cell_record(eng.cache, f_dead, dna=pioneer_dna, energy=200, tick=eng.tick, physics=settings.physics, rng=eng.rng)
        eng.warden.write_file(f_dead.rel_path, pioneer.filename, raw_p, current_tick=eng.tick, folder_count=f_dead.file_count, is_pioneer_scavenger=True)
        eng.cache.upsert_entity(pioneer)
        eng.ledger.record_init(pioneer.energy)
        eng.run_ticks(3)
        # Scavenger consumed multiple .dfhd files, pulling folder below 500 cap
        dfhd_left = sum(
            1
            for eid in eng.cache.folder_entities.get(f_dead.folder_id, ())
            if eid in eng.cache.entities and eng.cache.entities[eid].ext == "dfhd"
        )
        self.assertLess(dfhd_left, 500)
        self.assertLess(f_dead.file_count, 500)
        self.assertEqual(eng.run_energy_audit().delta, 0)
        eng.close()

    def test_t025_pheromone_spam_starvation_and_ttl15(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp)
        eng = SimulationEngine(settings, seed=25)
        _attach_all(eng)
        _isolate_world(eng)
        f1 = next(iter(eng.cache.folders.values()))

        spam_dna = {"vision": 0, "max_ap": 2, "digest": [".food"], "efficiency_pct": 50, "brain": ["EMIT_PHEROMONE", "EMIT_PHEROMONE"], "toxic_hash": ""}
        spammer, _ = create_cell_record(eng.cache, f1, dna=spam_dna, energy=80, tick=0, physics=settings.physics, rng=eng.rng)
        eng.cache.upsert_entity(spammer)
        eng.ledger.record_init(spammer.energy)

        eng.run_ticks(4)
        self.assertNotIn(spammer.entity_id, eng.cache.entities)  # Starved from heavy tax
        pher_before = [e for e in eng.cache.entities.values() if e.ext == "pher"]
        self.assertGreater(len(pher_before), 0)
        eng.run_ticks(16)
        pher_after = [e for e in eng.cache.entities.values() if e.ext == "pher"]
        self.assertEqual(len(pher_after), 0)
        self.assertEqual(eng.run_energy_audit().delta, 0)
        eng.close()

    def test_t026_speciation_suppresses_2gen_confirms_3gen_and_fossils(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp)
        eng = SimulationEngine(settings, seed=26)
        tracker = SpeciationTracker(settings)
        f1 = next(iter(eng.cache.folders.values()))
        short_dna = {"vision": 3, "max_ap": 4, "digest": [".cell"], "efficiency_pct": 70, "brain": ["EAT"], "toxic_hash": "TOX_X"}
        c1, _ = create_cell_record(eng.cache, f1, dna=short_dna, energy=100, tick=1, physics=settings.physics, rng=eng.rng, generation=1, queue_index=1)
        c2, _ = create_cell_record(eng.cache, f1, dna=short_dna, energy=100, tick=2, physics=settings.physics, rng=eng.rng, generation=2, queue_index=2)
        eng.cache.upsert_entity(c1)
        eng.cache.upsert_entity(c2)
        tracker.evaluate_tick(eng, 2)
        self.assertEqual(eng.cache.species[c1.species_hash]["is_confirmed"], 0)

        # Gen 3 survival confirms new species, then extinction creates fossil
        c3, _ = create_cell_record(eng.cache, f1, dna=short_dna, energy=100, tick=3, physics=settings.physics, rng=eng.rng, generation=3, queue_index=3)
        eng.cache.upsert_entity(c3)
        tracker.evaluate_tick(eng, 3)
        self.assertEqual(eng.cache.species[c1.species_hash]["is_confirmed"], 1)

        for cid in (c1.entity_id, c2.entity_id, c3.entity_id):
            eng.cache.remove_entity(cid)
        tracker.evaluate_tick(eng, 4)
        self.assertTrue(any(f["species_hash"] == c1.species_hash and "<svg" in f["svg_markup"] for f in eng.cache.pending_fossils))
        eng.close()

    def test_t027_t028_snapshot_and_sudden_death_recovery(self) -> None:
        ws = self.tmp / "ws"
        bk = self.tmp / "bk"
        settings = load_settings("settings.json", storage_mode_override="local_sandbox", workspace_override=ws, backup_override=bk)
        eng = SimulationEngine(settings, seed=42)
        _attach_all(eng)
        eng.run_ticks(30)
        eng.sync_dirty_cells_to_disk()
        snap_mgr = SnapshotManager(settings)
        # Plant stale temp_backup left from hypothetical power loss
        (bk / "temp_backup_stale.zip").write_bytes(b"corrupt")
        zip_path = snap_mgr.capture_async(eng.warden, eng.db, eng.cache, eng.tick, block=True)
        saved_tick = eng.tick
        saved_count = len(eng.cache.entities)
        saved_energy = eng.cache.total_universe_energy()
        eng.close()

        # Wipe workspace and recover from zip
        shutil.rmtree(ws, ignore_errors=True)
        snap_mgr.restore_from_zip(Path(zip_path))
        self.assertFalse((bk / "temp_backup_stale.zip").exists())

        eng2 = SimulationEngine(settings, seed=42, recover=True)
        _attach_all(eng2)
        self.assertEqual(eng2.tick, saved_tick)
        self.assertEqual(len(eng2.cache.entities), saved_count)
        self.assertEqual(eng2.cache.total_universe_energy(), saved_energy)
        self.assertEqual(eng2.run_energy_audit().delta, 0)
        eng2.run_ticks(20)
        self.assertEqual(eng2.run_energy_audit().delta, 0)
        eng2.close()

    def test_t029_morphology_50_variants_and_t036_god_commands(self) -> None:
        import random
        rng = random.Random(29)
        for i in range(50):
            dna = {
                "vision": rng.randint(0, 3),
                "max_ap": rng.randint(1, 5),
                "digest": rng.choice([[".food"], [".cell"], [".dfhd"], [".dung"]]),
                "efficiency_pct": rng.randrange(10, 81, 10),
                "brain": ["EAT", "RANDOM_WALK"],
                "toxic_hash": "TOX_1" if i % 3 == 0 else "",
            }
            m = dna_to_morphology(dna, species_hash=f"SP_{i:04d}", energy=200)
            svg = render_morphology_svg(dna, species_hash=f"SP_{i:04d}")
            self.assertIn("<svg", svg)
            if ".cell" in dna["digest"]:
                self.assertEqual(m["mouth_type"], "predator_fangs")
            if dna["toxic_hash"]:
                self.assertGreater(m["spike_count"], 0)
            if dna["vision"] == 3:
                self.assertEqual(m["eye_count"], 4)

        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp / "god")
        eng = SimulationEngine(settings, seed=36)
        before_food = sum(1 for e in eng.cache.entities.values() if e.ext == "food")
        enqueue_god_command(settings.db_path, "RAIN_FOOD", {"count": 12, "energy": 100})
        eng.step()
        after_food = sum(1 for e in eng.cache.entities.values() if e.ext == "food")
        self.assertGreater(after_food, before_food)
        self.assertEqual(eng.run_energy_audit().delta, 0)
        eng.close()


if __name__ == "__main__":
    unittest.main()
