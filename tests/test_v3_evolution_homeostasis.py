"""Unit Tests for v3.0 Polymorphic Matter Subtypes, Traits, Fitness Revival & Self-Test Governor. # [ALIFE-V3-TESTS]"""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from core.config import load_settings
from core.engine import SimulationEngine
from core.homeostasis import REGIME_CRISIS, REGIME_SELF_TEST
from core.state_db import enqueue_god_command
from core.validator import extract_validated_extension
from entities.base_matter import make_matter_record
from entities.creature import classify_guild, compute_species_hash, create_cell_record, derive_evo_tag
from entities.genetics import crossover_dna, mutate_dna
from entities.interaction import handle_eat_interaction
from entities.speciation import SpeciationTracker, compute_species_fitness
from main import _attach_phase2_plugins
from visualizer.queries import GodEyeQueries
from visualizer.server import create_godeye_app


class V3EvolutionHomeostasisTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="alife_v3_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_v3_polymorphic_subtypes_and_closed_recycling_loop(self) -> None:
        settings = load_settings(
            "settings.json",
            storage_mode_override="memory_lab",
            workspace_override=self.tmp / "ws1",
            backup_override=self.tmp / "bk1",
        )
        eng = SimulationEngine(settings, seed=301)
        eng.interaction_hook = handle_eat_interaction
        folder = next(iter(eng.cache.folders.values()))

        # Food subtype preserves strict ^[a-z]{4}$ extension + subtype tag in filename & payload
        food_rec, _ = make_matter_record(eng.cache, folder, ext="food", energy=120, tick=1, physics=settings.physics, rng=eng.rng, subtype="ALGA")
        self.assertEqual(extract_validated_extension(food_rec.filename), "food")
        self.assertIn("_ALGA.food", food_rec.filename)
        self.assertEqual(food_rec.subtype, "ALGA")

        # Decomposer eating .dung with trapped remainder mineralizes .food_fert back to the soil (delta == 0)
        eng.cache.entities.clear()
        eng.cache.folder_entities[folder.folder_id] = set()
        eng.ledger = eng.ledger.__class__()
        eng.spawner.ledger = eng.ledger

        scav_dna = {
            "vision": 1,
            "max_ap": 2,
            "digest": [".dung"],
            "efficiency_pct": 50,
            "brain": ["EAT"],
            "toxic_hash": "",
            "traits": {"chemosynthesis": 2},
        }
        scav, _ = create_cell_record(eng.cache, folder, dna=scav_dna, energy=150, tick=1, physics=settings.physics, rng=eng.rng)
        self.assertIn("SCAV_CHM", scav.filename)
        dung, _ = make_matter_record(eng.cache, folder, ext="dung", energy=160, tick=1, physics=settings.physics, rng=eng.rng)
        eng.cache.upsert_entity(scav)
        eng.cache.upsert_entity(dung)
        eng.ledger.record_init(scav.energy + dung.energy)

        from core.engine import ActionIntent
        eng.phase2_resolve([ActionIntent(op="EAT", src_id=scav.entity_id, dst_id=dung.entity_id, ap_step=1, src_max_ap=2)])
        fert_foods = [e for e in eng.cache.entities.values() if e.ext == "food" and e.subtype == "FERT"]
        self.assertEqual(len(fert_foods), 1)
        self.assertEqual(eng.run_energy_audit().delta, 0)
        eng.close()

    def test_v3_emergent_traits_armor_antitoxin_kin_and_no_dead_end_mutations(self) -> None:
        settings = load_settings(
            "settings.json",
            storage_mode_override="memory_lab",
            workspace_override=self.tmp / "ws2",
            backup_override=self.tmp / "bk2",
        )
        eng = SimulationEngine(settings, seed=302)
        _attach_phase2_plugins(eng)
        folder = next(iter(eng.cache.folders.values()))

        # Crossover & substrate-catalyzed mutations evolve emergent traits cleanly
        d1 = {"vision": 2, "max_ap": 3, "digest": [".cell"], "efficiency_pct": 75, "brain": ["EAT", "REPRODUCE"], "toxic_hash": "", "traits": {"ferocity": 2}}
        d2 = {"vision": 1, "max_ap": 2, "digest": [".food"], "efficiency_pct": 70, "brain": ["EAT", "DIG", "REPRODUCE"], "toxic_hash": "TOX_A", "traits": {"armor": 2}}
        traits_evolved = set()
        digest_targets = set()
        for _ in range(400):
            c = crossover_dna(d1, d2, eng.rng)
            m, _ = mutate_dna(c, eng.rng, rate_pct=8, available_exts=("alga", "crys", "dfhd"), diet_catalyst="CELL", folder_biome="HANG")
            for k in m.get("traits", {}):
                traits_evolved.add(k)
            for d in m["digest"]:
                digest_targets.add(d)
        from entities.traits_catalog import TRAIT_SPEC_MAP
        self.assertTrue({"ferocity", "armor"}.issubset(traits_evolved))
        self.assertTrue(any(TRAIT_SPEC_MAP[k].effect == "antitoxin" for k in traits_evolved if k in TRAIT_SPEC_MAP))
        self.assertGreaterEqual(len(traits_evolved), 80)
        self.assertTrue(digest_targets.issubset({".cell", ".food", ".dung", ".alga", ".crys", ".dfhd", ".toxn", ".bone", ".nect", ".spor", ".biof"}))

        # Predators with antitoxin >= 2 survive toxic prey, and kin aren't cannibalized
        eng.cache.entities.clear()
        eng.cache.folder_entities[folder.folder_id] = set()
        eng.ledger = eng.ledger.__class__()
        pred_dna = {"vision": 2, "max_ap": 2, "digest": [".cell"], "efficiency_pct": 75, "brain": ["EAT"], "toxic_hash": "", "traits": {"ferocity": 2, "antitoxin": 2}}
        prey_dna = {"vision": 1, "max_ap": 1, "digest": [".food"], "efficiency_pct": 50, "brain": ["EAT"], "toxic_hash": "TOX_Z", "traits": {"armor": 1}}
        pred, _ = create_cell_record(eng.cache, folder, dna=pred_dna, energy=200, tick=1, physics=settings.physics, rng=eng.rng, queue_index=1)
        kin, _ = create_cell_record(eng.cache, folder, dna=pred_dna, energy=150, tick=1, physics=settings.physics, rng=eng.rng, queue_index=2)
        prey, _ = create_cell_record(eng.cache, folder, dna=prey_dna, energy=140, tick=1, physics=settings.physics, rng=eng.rng, queue_index=3)
        for rec in (pred, kin, prey):
            eng.cache.upsert_entity(rec)
            eng.ledger.record_init(rec.energy)

        from core.engine import ActionIntent
        eng.phase2_resolve([
            ActionIntent(op="EAT", src_id=pred.entity_id, dst_id=kin.entity_id, ap_step=1, src_max_ap=2),
            ActionIntent(op="EAT", src_id=pred.entity_id, dst_id=prey.entity_id, ap_step=2, src_max_ap=2),
        ])
        self.assertIn(kin.entity_id, eng.cache.entities)      # Kin protected by species_hash
        self.assertNotIn(prey.entity_id, eng.cache.entities)  # Antitoxin + ferocity hunted toxic prey!
        self.assertEqual(eng.run_energy_audit().delta, 0)
        eng.close()

    def test_v3_elite_fitness_revival_and_self_test_crisis_recovery(self) -> None:
        settings = load_settings(
            "settings.json",
            storage_mode_override="memory_lab",
            workspace_override=self.tmp / "ws3",
            backup_override=self.tmp / "bk3",
        )
        eng = SimulationEngine(settings, seed=303)
        _attach_phase2_plugins(eng)
        eng.run_ticks(60)

        # Archive an elite predator species into elite_hall, then wipe live predators -> governor revives it selectively!
        elite_dna = {
            "vision": 2,
            "max_ap": 3,
            "digest": [".cell"],
            "efficiency_pct": 78,
            "brain": ["EAT", "EAT", "RANDOM_WALK", "REPRODUCE"],
            "toxic_hash": "",
            "traits": {"ferocity": 3, "antitoxin": 2, "keen_sense": 1},
        }
        sh = compute_species_hash(elite_dna)
        import json
        fit = compute_species_fitness({"first_tick": 1, "last_seen_tick": 250, "generation_streak": 6, "peak_population": 18, "is_confirmed": 1}, elite_dna, 250)
        self.assertGreater(fit, 250)
        eng.cache.pending_elites.append({
            "species_hash": sh,
            "species_name": "Nova-Elite-Apex",
            "diet_role": "predator",
            "evo_tag": derive_evo_tag(elite_dna),
            "fitness_score": max(fit, 9999),
            "generation_streak": 6,
            "peak_population": 18,
            "lifespan_ticks": 249,
            "extinct_tick": 60,
            "revival_count": 0,
            "last_revived_tick": -1000,
            "sample_dna_json": json.dumps(elite_dna),
            "svg_markup": "<svg></svg>",
        })
        eng.db.flush_cache(eng.cache)

        # Wipe predators to trigger Selective Elite Revival via command / crisis governor
        for eid in list(eng.cache.live_cell_ids):
            ent = eng.cache.entities[eid]
            if classify_guild(ent.get_dna()) == "predator":
                eng.ledger.record_decay_evap(ent.energy)
                eng.cache.remove_entity(eid)
        enqueue_god_command(settings.db_path, "REVIVE_BEST_ELITE", {"role": "predator", "count": 4})
        enqueue_god_command(settings.db_path, "INJECT_MUTANT_BRANCH", {"role": "waste_eater", "count": 3})
        enqueue_god_command(settings.db_path, "TRIGGER_SELF_TEST", {})
        eng.step()

        preds_after = [e for e in eng.cache.entities.values() if e.ext == "cell" and e.species_hash == sh]
        self.assertGreaterEqual(len(preds_after), 4)
        self.assertEqual(eng.governor.regime, REGIME_SELF_TEST)
        self.assertGreaterEqual(eng.governor.elites_revived_total, 1)
        self.assertGreaterEqual(eng.governor.branches_injected_total, 1)
        self.assertEqual(eng.run_energy_audit().delta, 0)

        # Check REST endpoints expose elites, subtypes, and governor state cleanly
        app = create_godeye_app(settings.db_path, backup_dir=settings.backup_dir)
        client = TestClient(app)
        self.assertEqual(client.get("/api/elites").status_code, 200)
        an = client.get("/api/analytics").json()
        self.assertIn("governor", an)
        self.assertIn("matter_subtypes", an)
        self.assertIn("emergent_traits", an)
        app.state.queries.close()
        eng.close()

    def test_v32_living_biosphere_flora_seed_and_lab_api(self) -> None:
        settings = load_settings(
            "settings.json",
            storage_mode_override="memory_lab",
            workspace_override=self.tmp / "ws4",
            backup_override=self.tmp / "bk4",
        )
        eng = SimulationEngine(settings, seed=2026)
        _attach_phase2_plugins(eng)
        floras_init = [e for e in eng.cache.entities.values() if e.ext == "flor"]
        self.assertGreaterEqual(len(floras_init), 6)
        self.assertEqual(eng.run_energy_audit().delta, 0)

        # Boost one herbivore to encyst a dormant .seed, then run ticks to verify fruiting + germination + delta==0
        sample_cell = next(eng.cache.entities[eid] for eid in eng.cache.live_cell_ids)
        sample_cell.energy += 200
        eng.ledger.record_spawn(200)
        eng.cache.mark_entity_dirty(sample_cell.entity_id)

        eng.run_ticks(60)
        seeds_now = [e for e in eng.cache.entities.values() if e.ext == "seed" and not e.is_dead]
        floras_now = [e for e in eng.cache.entities.values() if e.ext == "flor" and not e.is_dead]
        self.assertGreaterEqual(len(floras_now), 6)
        self.assertGreaterEqual(len(seeds_now), 1)
        self.assertEqual(eng.run_energy_audit().delta, 0)

        # Force germination by wiping live cells of the seed's guild while keeping food present
        seed_ent = seeds_now[0]
        seed_guild = classify_guild(seed_ent.get_dna())
        for eid in list(eng.cache.live_cell_ids):
            c = eng.cache.entities[eid]
            if classify_guild(c.get_dna()) == seed_guild:
                eng.ledger.record_decay_evap(c.energy)
                eng.cache.remove_entity(eid)
        eng.run_ticks(12)
        revived = [eng.cache.entities[eid] for eid in eng.cache.live_cell_ids if classify_guild(eng.cache.entities[eid].get_dna()) == seed_guild]
        self.assertGreaterEqual(len(revived), 1)
        self.assertEqual(eng.run_energy_audit().delta, 0)

        # Verify v3.2 Lab Status & Cleanup REST endpoints
        app = create_godeye_app(settings.db_path, backup_dir=settings.backup_dir)
        client = TestClient(app)
        st_resp = client.get("/api/lab/status")
        self.assertEqual(st_resp.status_code, 200)
        self.assertIn("running", st_resp.json())
        cl_resp = client.post("/api/lab/cleanup")
        self.assertEqual(cl_resp.status_code, 200)
        self.assertIn("disk_free_gb", cl_resp.json())
        app.state.queries.close()
        eng.close()

    def test_v33_symbiosis_myco_vent_autotuner_and_health_api(self) -> None:
        settings = load_settings(
            "settings.json",
            storage_mode_override="memory_lab",
            workspace_override=self.tmp / "ws5",
            backup_override=self.tmp / "bk5",
        )
        eng = SimulationEngine(settings, seed=2026)
        _attach_phase2_plugins(eng)
        mycos = [e for e in eng.cache.entities.values() if e.ext == "myco"]
        vents = [e for e in eng.cache.entities.values() if e.ext == "vent"]
        self.assertGreaterEqual(len(mycos), 4)
        self.assertGreaterEqual(len(vents), 3)
        self.assertEqual(eng.run_energy_audit().delta, 0)

        eng.run_ticks(80)
        self.assertEqual(eng.run_energy_audit().delta, 0)
        food_subs = {e.subtype for e in eng.cache.entities.values() if e.ext == "food" and not e.is_dead}
        self.assertTrue("MYCO" in food_subs or "MINR" in food_subs or len(food_subs) >= 4)

        app = create_godeye_app(settings.db_path, backup_dir=settings.backup_dir)
        client = TestClient(app)
        h_resp = client.get("/api/health")
        self.assertEqual(h_resp.status_code, 200)
        body = h_resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertIn("autotuner", body)
        self.assertTrue(body["autotuner"].get("enabled"))
        app.state.queries.close()
        eng.close()

    def test_v40_cognitive_brain_if_gates_share_kin_tend_flora_and_iq(self) -> None:
        from entities.creature import compute_cognitive_iq
        settings = load_settings(
            "settings.json",
            storage_mode_override="memory_lab",
            workspace_override=self.tmp / "ws6",
            backup_override=self.tmp / "bk6",
        )
        eng = SimulationEngine(settings, seed=2026)
        _attach_phase2_plugins(eng)

        dumb_dna = {"vision": 0, "max_ap": 2, "digest": [".food"], "efficiency_pct": 60, "brain": ["EAT", "RANDOM_WALK"]}
        smart_dna = {
            "vision": 3, "max_ap": 3, "digest": [".food"], "efficiency_pct": 70,
            "brain": ["IF_DANGER", "FLEE_PREDATOR", "IF_NO_FOOD", "SEEK_FOOD", "TEND_FLORA", "IF_READY", "SHARE_KIN", "REPRODUCE", "REST"],
        }
        self.assertGreater(compute_cognitive_iq(smart_dna), compute_cognitive_iq(dumb_dna) + 55)

        # Spawn 2 smart kin + 1 local .flor and verify SHARE_KIN + TEND_FLORA conserve energy (delta == 0)
        folder = next(iter(eng.cache.folders.values()))
        c1, raw1 = create_cell_record(eng.cache, folder, dna=smart_dna, energy=360, tick=eng.tick, physics=settings.physics, rng=eng.rng, queue_index=901)
        c2, raw2 = create_cell_record(eng.cache, folder, dna=smart_dna, energy=40, tick=eng.tick, physics=settings.physics, rng=eng.rng, queue_index=902)
        eng.warden.write_file(folder.rel_path, c1.filename, raw1, enforce_capacity=False)
        eng.warden.write_file(folder.rel_path, c2.filename, raw2, enforce_capacity=False)
        eng.cache.upsert_entity(c1)
        eng.cache.upsert_entity(c2)
        eng.ledger.record_spawn(c1.energy + c2.energy)

        eng.run_ticks(30)
        self.assertEqual(eng.run_energy_audit().delta, 0)
        eng.db.compact_history(eng.tick)
        self.assertEqual(eng.run_energy_audit().delta, 0)
        eng.close()

    def test_v50_54_traits_exact_live_counts_and_phylogeny_api(self) -> None:
        from entities.traits_catalog import TRAIT_SPECS, TRAIT_FAMILIES_VI
        self.assertGreaterEqual(len(TRAIT_SPECS), 1024)
        self.assertGreaterEqual(len(TRAIT_FAMILIES_VI), 32)

        settings = load_settings(
            "settings.json",
            storage_mode_override="memory_lab",
            workspace_override=self.tmp / "ws7",
            backup_override=self.tmp / "bk7",
        )
        eng = SimulationEngine(settings, seed=2026)
        _attach_phase2_plugins(eng)
        eng.run_ticks(60)
        self.assertEqual(eng.run_energy_audit().delta, 0)

        app = create_godeye_app(settings.db_path, backup_dir=settings.backup_dir)
        client = TestClient(app)

        cat = client.get("/api/traits-catalog")
        self.assertEqual(cat.status_code, 200)
        cat_data = cat.json()
        self.assertGreaterEqual(cat_data["total"], 320)
        self.assertGreaterEqual(len(cat_data["families"]), 32)

        uni = client.get("/api/universe?limit=4500").json()
        m = uni["metrics"]
        guild_sum = m["herbivores"] + m["predators"] + m["scavengers"] + m["waste_eaters"]
        self.assertEqual(guild_sum, m["cells"])
        self.assertEqual(m["cells"], len(eng.cache.live_cell_ids))

        tree = client.get("/api/lineage/tree").json()
        self.assertEqual(tree["live_cells_total"], m["cells"])
        self.assertGreater(tree["live_species_count"], 0)
        self.assertTrue(any(sp.get("is_alive") for sp in tree["species"]))

        an = client.get("/api/analytics").json()
        self.assertEqual(an["energy_audit"]["delta"], 0)
        self.assertGreaterEqual(an["traits_catalog_total"], 54)
        self.assertEqual(
            an["trophic_pyramid"]["herbivore"]
            + an["trophic_pyramid"]["predator"]
            + an["trophic_pyramid"]["scavenger"]
            + an["trophic_pyramid"]["waste_eater"],
            m["cells"],
        )

        app.state.queries.close()
        eng.close()

    def test_v60_persistent_controls_64_traits_deep_phylogeny_and_nocache(self) -> None:
        settings = load_settings(
            "settings.json",
            storage_mode_override="memory_lab",
            workspace_override=self.tmp / "ws8",
            backup_override=self.tmp / "bk8",
        )
        eng = SimulationEngine(settings, seed=2026)
        _attach_phase2_plugins(eng)
        eng.run_ticks(120)
        self.assertEqual(eng.run_energy_audit().delta, 0)

        # Enqueue 20x speed + custom live tuning + pause -> verify persistence across reload AND engine restart!
        enqueue_god_command(settings.db_path, "SET_SPEED", {"speed": 20})
        enqueue_god_command(settings.db_path, "UPDATE_LIVE_SETTINGS", {"tick_rate_ms": 40, "mutation_rate_pct": 7, "food_spawn_per_biome": 6})
        enqueue_god_command(settings.db_path, "PAUSE", {})
        eng.step()
        eng.close()

        # Re-open a brand-new Engine instance with recover=True -> must restore 20x, 7% mutation, 6 food, and paused!
        eng2 = SimulationEngine(settings, seed=2026, recover=True)
        _attach_phase2_plugins(eng2)
        self.assertEqual(eng2.speed_multiplier, 20)
        self.assertTrue(eng2.paused)
        self.assertEqual(eng2.live_tick_rate_ms, 40)
        self.assertEqual(eng2.live_mutation_rate_pct, 7)
        self.assertEqual(eng2.spawner.food_spawn_override, 6)

        app = create_godeye_app(settings.db_path, backup_dir=settings.backup_dir)
        client = TestClient(app)

        # Verify Cache-Control: no-store header on / and /static/app.js
        r_idx = client.get("/")
        self.assertEqual(r_idx.status_code, 200)
        self.assertIn("no-store", r_idx.headers.get("cache-control", "").lower())
        r_js = client.get("/static/app.js")
        self.assertEqual(r_js.status_code, 200)
        self.assertIn("no-store", r_js.headers.get("cache-control", "").lower())

        # Verify /api/controls, /api/health, and /api/universe expose v8.1.0-alife + persisted 20x!
        c_res = client.get("/api/controls").json()
        self.assertEqual(c_res["version"], "8.1.0-alife")
        self.assertEqual(c_res["controls"]["speed_multiplier"], 20)
        self.assertTrue(c_res["controls"]["is_paused"])

        h_res = client.get("/api/health").json()
        self.assertEqual(h_res["version"], "8.1.0-alife")
        self.assertEqual(h_res["controls"]["speed_multiplier"], 20)

        u_res = client.get("/api/universe?limit=4500").json()
        self.assertEqual(u_res["version"], "8.1.0-alife")
        self.assertEqual(u_res["controls"]["speed_multiplier"], 20)
        self.assertIn("corridors", u_res)

        # Verify unlimited CTE phylogeny API includes tree_depth, total_recorded_species & direct_children
        tree = client.get("/api/lineage/tree").json()
        self.assertIn("max_tree_depth", tree)
        self.assertIn("total_recorded_species", tree)
        self.assertGreaterEqual(tree["max_tree_depth"], 1)
        self.assertTrue(all("tree_depth" in sp and "direct_children" in sp for sp in tree["species"]))

        app.state.queries.close()
        eng2.close()

    def test_v70_320_traits_env_controls_and_cambrian_commands(self) -> None:
        from entities.traits_catalog import TRAIT_SPECS, TRAIT_FAMILIES_VI, aggregate_trait_effects
        self.assertGreaterEqual(len(TRAIT_SPECS), 320)
        self.assertGreaterEqual(len(TRAIT_FAMILIES_VI), 16)
        self.assertEqual(len({s.key for s in TRAIT_SPECS}), len(TRAIT_SPECS))
        prof = aggregate_trait_effects({"armor": 2, "silica_hull": 2, "epigenetic_memory": 1, "deep_excavator": 2})
        self.assertEqual(prof.armor, 4)
        self.assertEqual(prof.epigenetic_mem, 1)
        self.assertEqual(prof.dig_bonus, 2)

        settings = load_settings(
            "settings.json",
            storage_mode_override="memory_lab",
            workspace_override=self.tmp / "ws9",
            backup_override=self.tmp / "bk9",
        )
        eng = SimulationEngine(settings, seed=2027)
        _attach_phase2_plugins(eng)
        eng.run_ticks(20)
        enqueue_god_command(settings.db_path, "UPDATE_LIVE_SETTINGS", {
            "bmr_scale_pct": 80, "food_energy_override": 200, "virx_interval_override": 15,
            "climate_cycle_override": 120, "max_caves_override": 140, "micro_climate_enabled": False,
        })
        enqueue_god_command(settings.db_path, "CAMBRIAN_BURST", {"waves": 2})
        enqueue_god_command(settings.db_path, "PLANT_FLORA_WAVE", {"count": 4})
        enqueue_god_command(settings.db_path, "RELEASE_VIRUS_WAVE", {"count": 4})
        eng.step()
        self.assertEqual(eng.runtime_controls.bmr_scale_pct, 80)
        self.assertEqual(eng.spawner.food_energy_override, 200)
        self.assertEqual(eng.spawner.virx_interval_override, 15)
        self.assertEqual(eng.climate.cycle_override, 120)
        self.assertEqual(eng.runtime_controls.max_caves_override, 140)
        self.assertFalse(eng.runtime_controls.micro_climate_enabled)
        self.assertEqual(eng.run_energy_audit().delta, 0)
        eng.close()

    def test_v80_1024_alleles_synergies_ecotone_corridors_and_hgt_plasmids(self) -> None:
        from core.runtime_controls import RuntimeControls
        from entities.creature import compute_genome_complexity
        from entities.traits_catalog import GENE_SYNERGIES, TRAIT_FAMILIES_VI, TRAIT_SPECS, aggregate_trait_effects

        self.assertEqual(len(TRAIT_SPECS), 1024)
        self.assertEqual(len(TRAIT_FAMILIES_VI), 32)
        self.assertEqual(len({s.key for s in TRAIT_SPECS}), 1024)
        self.assertEqual(len(GENE_SYNERGIES), 24)
        # Corrupted control input must self-heal safely without crashing
        safe_ctrl = RuntimeControls.from_dict({"speed_multiplier": "bad", "bmr_scale_pct": "NaN", "max_caves_override": 9999})
        self.assertEqual(safe_ctrl.speed_multiplier, 1)
        self.assertEqual(safe_ctrl.bmr_scale_pct, 100)
        self.assertEqual(safe_ctrl.max_caves_override, 160)

        rich_dna = {
            "vision": 3, "max_ap": 4, "digest": [".food"], "efficiency_pct": 75,
            "ploidy": 3, "pathway": "SYMBIO_FLUX", "reg_switches": {"ECOTONE": "bmr_save", "WINTER": "bmr_save"},
            "brain": ["IF_PLASMID", "ABSORB_PLASMID", "IF_BRIDGE", "CROSS_BRIDGE", "EAT", "REPRODUCE"],
            "traits": {"ecotone_pioneer": 2, "corridor_homing": 2, "plasmid_core": 2, "rhizosphere_bond": 1, "recurrent_loop": 2, "hippocampal_grid": 1},
        }
        prof = aggregate_trait_effects(rich_dna["traits"])
        self.assertGreaterEqual(prof.synergy_count, 3)
        self.assertGreaterEqual(compute_genome_complexity(rich_dna, profile=prof), 65)

        settings = load_settings(
            "settings.json",
            storage_mode_override="memory_lab",
            workspace_override=self.tmp / "ws10",
            backup_override=self.tmp / "bk10",
        )
        eng = SimulationEngine(settings, seed=2028)
        _attach_phase2_plugins(eng)
        self.assertGreaterEqual(len(eng.cache.corridors), 5)
        enqueue_god_command(settings.db_path, "OPEN_ECOTONE_BRIDGE", {})
        enqueue_god_command(settings.db_path, "OPEN_CROSS_TIER_TUNNEL", {})
        enqueue_god_command(settings.db_path, "RELEASE_PLASMID_WAVE", {"count": 12})
        eng.run_ticks(35)
        self.assertGreater(eng.cache.corridor_flux_total, 0)
        self.assertGreater(eng.cache.hgt_transfers_total, 0)
        self.assertEqual(eng.run_energy_audit().delta, 0)

        app = create_godeye_app(settings.db_path, backup_dir=settings.backup_dir)
        client = TestClient(app)
        cat = client.get("/api/traits-catalog").json()
        self.assertEqual(cat["total"], 1024)
        self.assertEqual(len(cat["families"]), 32)
        self.assertEqual(len(cat["synergies"]), 24)
        cors = client.get("/api/corridors").json()
        self.assertGreaterEqual(cors["total"], 5)
        an = client.get("/api/analytics").json()
        self.assertEqual(an["traits_catalog_total"], 1024)
        self.assertEqual(an["domains_total"], 32)
        self.assertEqual(an["energy_audit"]["delta"], 0)
        self.assertGreater(an["dna_complexity"]["avg_gci"], 40)

        # v8.1: Spatial proximity & same-tier affinity + 12-organ morphology + 10-axis phenotype + cave geochemistry
        from core.state_db import FolderRecord
        from core.validator import FOOD_SUBTYPES
        from entities.phenotype import analyze_organism_phenotype
        from environment.corridor_manager import biome_ring_distance, compute_proximity_weight
        from visualizer.morphology import dna_to_morphology

        self.assertEqual(len(FOOD_SUBTYPES), 14)
        self.assertEqual(biome_ring_distance("RUNG", "BIEN"), 1)
        self.assertEqual(biome_ring_distance("RUNG", "HANG"), 3)
        f_r2 = FolderRecord("A", None, "A", 2, "RUNG")
        f_b2 = FolderRecord("B", None, "B", 2, "BIEN")
        f_h4 = FolderRecord("C", None, "C", 4, "HANG")
        self.assertGreater(compute_proximity_weight(f_r2, f_b2), compute_proximity_weight(f_r2, f_h4) * 10.0)
        self.assertGreaterEqual(len(eng.cache.corridors), 12)

        morph = dna_to_morphology(rich_dna, species_hash="SP_V81TEST", energy=220)
        self.assertEqual(morph["nuclei_count"], 3)
        self.assertTrue(morph["epistasis_star"])
        self.assertGreater(morph["plasmid_rings"], 0)
        pheno = analyze_organism_phenotype(rich_dna)
        self.assertEqual(len(pheno["axes"]), 10)
        self.assertGreaterEqual(len(pheno["organs_vi"]), 4)
        fid0 = next(iter(eng.cache.folders))
        fdet = client.get(f"/api/folder/{fid0}").json()
        self.assertIn("chemistry", fdet)
        self.assertIn("ph_x10", fdet["chemistry"])
        app.state.queries.close()
        eng.close()


if __name__ == "__main__":
    unittest.main()
