"""Mother Nature spawner: multi-guild founders, polymorphic .food_<SUBTYPE> & dynamic carry. # [ALIFE-V3-SPAWN]"""

from __future__ import annotations

import random
from typing import Any

from core.config import Settings
from core.energy_ledger import EnergyLedger
from core.state_db import FolderRecord, WorldMemoryCache
from core.validator import BIOME_FOOD_SUBTYPE, BIOME_SUBSTRATE_EXT
from core.warden import CapacityDeniedError, TheWarden
from entities.base_matter import make_matter_record
from entities.creature import create_cell_record
from environment.biome_manager import BIOMES, BiomeManager
from environment.climate import ClimateModifiers


STARTER_GENOMES: list[dict[str, Any]] = [
    # 1. Herbivore-Dig pioneer (grazes .food, opens deep caves)
    {
        "vision": 1,
        "max_ap": 2,
        "digest": [".food"],
        "efficiency_pct": 72,
        "brain": ["EAT", "EAT", "DIG", "MOVE_DOWN", "EAT", "REPRODUCE"],
        "toxic_hash": "",
        "traits": {"keen_sense": 1},
    },
    # 2. Armored Herbivore (resists weak predation, grazes .food)
    {
        "vision": 1,
        "max_ap": 2,
        "digest": [".food"],
        "efficiency_pct": 70,
        "brain": ["EAT", "EAT", "RANDOM_WALK", "EAT", "REPRODUCE"],
        "toxic_hash": "",
        "traits": {"armor": 1},
    },
    # 3. Apex Predator (hunts .cell strictly, balanced efficiency=66, follows _Pxx prey trails)
    {
        "vision": 2,
        "max_ap": 2,
        "digest": [".cell"],
        "efficiency_pct": 66,
        "brain": ["EAT", "FOLLOW_PHEROMONE", "EAT", "RANDOM_WALK", "REPRODUCE"],
        "toxic_hash": "",
        "traits": {"ferocity": 2, "antitoxin": 2, "keen_sense": 1},
    },
    # 4. Decomposer / Scavenger (digests .dung + .bone + .dfhd, recycles nutrients back to .food_fert!)
    {
        "vision": 1,
        "max_ap": 2,
        "digest": [".dung", ".bone", ".dfhd"],
        "efficiency_pct": 74,
        "brain": ["EAT", "EAT", "RANDOM_WALK", "EAT", "REPRODUCE"],
        "toxic_hash": "",
        "traits": {"chemosynthesis": 2},
    },
    # 5. Toxic Pheromone Herbivore (defends with toxic_hash + cold_resist, emits colony trails)
    {
        "vision": 1,
        "max_ap": 2,
        "digest": [".food"],
        "efficiency_pct": 74,
        "brain": ["EAT", "EMIT_PHEROMONE", "EAT", "FOLLOW_PHEROMONE", "EAT", "REPRODUCE"],
        "toxic_hash": "TOX_A101",
        "traits": {"cold_resist": 1},
    },
    # 6. Substrate Purifier / Pioneer (eats mineral & organic waste substrates: .alga/.crys/.nect/.spor/.dfhd)
    {
        "vision": 1,
        "max_ap": 2,
        "digest": [".dfhd", ".alga", ".nect", ".crys", ".spor"],
        "efficiency_pct": 72,
        "brain": ["EAT", "EAT", "DIG", "RANDOM_WALK", "REPRODUCE"],
        "toxic_hash": "",
        "traits": {"chemosynthesis": 1, "cold_resist": 1},
    },
]


class Spawner:
    """Seeds Genesis biomes, Adam & Eve strains, and periodic matter replenishment. # [ALIFE-T016]"""

    def __init__(
        self,
        settings: Settings,
        warden: TheWarden,
        biomes: BiomeManager,
        ledger: EnergyLedger,
        rng: random.Random,
    ) -> None:
        self.settings = settings
        self.warden = warden
        self.biomes = biomes
        self.ledger = ledger
        self.rng = rng
        self.food_spawn_override: int | None = None

    def genesis(
        self,
        cache: WorldMemoryCache,
        tick: int = 0,
        custom_dnas: list[dict[str, Any]] | None = None,
        seed_count: int | None = None,
    ) -> dict[str, int]:
        """Populate initial L1/L2 ecosystem folders, founders (including DIG pioneers), and .food. # [ALIFE-V2-T007]"""
        eco = self.settings.ecology
        created_folders: list[FolderRecord] = []
        for idx in range(eco.initial_biomes):
            biome = BIOMES[idx % len(BIOMES)]
            l1 = self.biomes.create_folder(cache, parent_id=None, biome=biome, pheromone=10, protected=True, created_tick=tick, dug_by_species="GENESIS")
            created_folders.append(l1)
            l2 = self.biomes.create_folder(cache, parent_id=l1.folder_id, biome=biome, pheromone=5, protected=False, created_tick=tick, dug_by_species="GENESIS")
            created_folders.append(l2)

        genomes = custom_dnas if custom_dnas else STARTER_GENOMES
        total_target = int(seed_count) if seed_count is not None else eco.initial_biomes * eco.initial_founders_per_biome
        per_folder = max(1, total_target // max(1, len(created_folders)))
        extra = total_target - per_folder * len(created_folders)

        cells_spawned = 0
        food_spawned = 0
        q_idx = 0
        for f_order, folder in enumerate(created_folders):
            food_n = eco.initial_food_per_biome if folder.level == 1 else max(8, eco.initial_food_per_biome // 2)
            sub_tag = BIOME_FOOD_SUBTYPE.get(folder.biome, "HERB")
            for idx_f in range(food_n):
                s_tag = "BIOF" if idx_f % 6 == 5 else sub_tag
                if self._spawn_single_matter(cache, folder, "food", self.settings.physics.default_food_energy, tick, is_init=True, subtype=s_tag):
                    food_spawned += 1
            sub_ext = BIOME_SUBSTRATE_EXT.get(folder.biome, "dfhd")
            self._spawn_single_matter(cache, folder, sub_ext, 0, tick, is_init=True, trapped_energy=115, subtype="BIOME")
            self._spawn_single_matter(cache, folder, "dung", 120, tick, is_init=True, subtype="CARR")
            founders_here = per_folder + (1 if f_order < extra else 0)
            for f_idx in range(founders_here):
                dna = dict(genomes[(f_idx + q_idx) % len(genomes)])
                parent_label = "ADAM" if f_idx % 2 == 0 else "EVE"
                if self._spawn_founder_cell(cache, folder, dna, eco.founder_energy, tick, parent_label, q_idx, is_init=(tick == 0)):
                    cells_spawned += 1
                q_idx += 1
        return {"folders": len(created_folders), "cells": cells_spawned, "food": food_spawned}

    def _spawn_founder_cell(
        self,
        cache: WorldMemoryCache,
        folder: FolderRecord,
        dna: dict[str, Any],
        energy: int,
        tick: int,
        parent_label: str,
        q_idx: int,
        *,
        is_init: bool,
    ) -> bool:
        rec, raw = create_cell_record(
            cache,
            folder,
            dna=dna,
            energy=int(energy),
            tick=tick,
            physics=self.settings.physics,
            rng=self.rng,
            parent_m=parent_label,
            parent_f="GENESIS",
            generation=0,
            queue_index=q_idx,
        )
        try:
            self.warden.write_file(
                folder.rel_path,
                rec.filename,
                raw,
                current_tick=tick,
                folder_count=folder.file_count,
            )
        except CapacityDeniedError:
            return False
        cache.upsert_entity(rec)
        if is_init:
            self.ledger.record_init(rec.energy)
        else:
            self.ledger.record_spawn(rec.energy)
        return True

    def spawn_founders_in_existing(
        self,
        cache: WorldMemoryCache,
        tick: int,
        custom_dnas: list[dict[str, Any]] | None = None,
        count: int = 12,
        target_folder_id: str | None = None,
    ) -> int:
        """Spawn founder cells (RESEED_GENESIS / INJECT_LINEAGE) preserving delta == 0. # [ALIFE-V2-T012]"""
        genomes = custom_dnas if custom_dnas else STARTER_GENOMES
        if target_folder_id and target_folder_id in cache.folders:
            pool = [cache.folders[target_folder_id]]
        else:
            pool = [f for f in cache.folders.values() if f.level <= 2] or list(cache.folders.values())
        if not pool:
            return 0
        spawned = 0
        energy_each = self.settings.ecology.founder_energy
        for i in range(max(1, int(count))):
            folder = pool[i % len(pool)]
            dna = dict(genomes[i % len(genomes)])
            if self._spawn_founder_cell(cache, folder, dna, energy_each, tick, "INJECT", i, is_init=False):
                spawned += 1
        return spawned

    def _dynamic_food_plan(
        self,
        cache: WorldMemoryCache,
        climate: ClimateModifiers,
    ) -> tuple[int, int]:
        """Compute adaptive food packet count/cave and energy density from live biomass & starvation pressure. # [ALIFE-V3-SPAWN]"""
        eco = self.settings.ecology
        base_e = self.settings.physics.default_food_energy
        per_biome = self.food_spawn_override if self.food_spawn_override is not None else eco.food_spawn_per_biome
        base_count = max(1, (per_biome * climate.food_spawn_num) // max(1, climate.food_spawn_den))
        if not eco.dynamic_food_enabled or self.food_spawn_override is not None:
            return base_count, base_e

        live_cells = [cache.entities[eid] for eid in cache.live_cell_ids if eid in cache.entities]
        n_cells = len(live_cells)
        food_now = sum(1 for e in cache.entities.values() if e.ext == "food")
        avg_e = (sum(c.energy for c in live_cells) // max(1, n_cells)) if n_cells else base_e

        target_food = max(165, min(260, n_cells * 3 + 55))
        if food_now >= target_food or len(cache.entities) >= self.settings.ice_age_trigger_files - 1000:
            return 0, base_e

        hunger_boost = 0
        energy_bonus = 0
        if n_cells < 22 or (n_cells > 0 and avg_e < 130) or food_now < max(90, n_cells * 2):
            hunger_boost = 1
            energy_bonus = 30
        elif climate.season in ("WINTER", "DROUGHT") and food_now < max(75, n_cells * 2):
            hunger_boost = 1
            energy_bonus = 25
        if n_cells >= 95:
            return 1, base_e
        return min(2, base_count + hunger_boost), min(165, base_e + energy_bonus)

    def _reachable_active_folders(self, cache: WorldMemoryCache) -> tuple[list[FolderRecord], list[FolderRecord]]:
        """Return (occupied_caves, reachable_frontier_caves) so resources never strand in dead zones. # [ALIFE-V3-SPAWN]"""
        cap_guard = self.settings.folder_capacity - 15
        reachable_ids: set[str] = set()
        for fid, f in cache.folders.items():
            cur: FolderRecord | None = f
            hops = 0
            while cur is not None and cur.parent_id is not None and hops < 8:
                cur = cache.folders.get(cur.parent_id)
                hops += 1
            if cur is not None and cur.parent_id is None:
                reachable_ids.add(fid)

        valid = [cache.folders[fid] for fid in reachable_ids if not cache.folders[fid].wasteland and cache.folders[fid].file_count < cap_guard]
        occupied = [
            f for f in valid
            if any(cache.entities[eid].ext == "cell" for eid in cache.folder_entities.get(f.folder_id, ()) if eid in cache.entities)
        ]
        occ_ids = {f.folder_id for f in occupied}
        occ_parents = {f.parent_id for f in occupied if f.parent_id}
        frontier = [
            f for f in valid
            if f.folder_id in occ_ids or f.level == 1 or f.parent_id in occ_ids or f.folder_id in occ_parents
        ]
        return occupied, (frontier or valid)

    def spawn_periodic(
        self,
        cache: WorldMemoryCache,
        tick: int,
        climate: ClimateModifiers,
        total_files: int,
    ) -> dict[str, int]:
        """Dynamically replenish polymorphic .food_<SUBTYPE>, substrates, and .virx strictly inside reachable zones. # [ALIFE-V3-SPAWN]"""
        eco = self.settings.ecology
        food_added = 0
        virx_added = 0
        if total_files >= self.settings.max_files or not cache.folders:
            return {"food": 0, "virx": 0}
        occupied, frontier = self._reachable_active_folders(cache)
        if not frontier:
            return {"food": 0, "virx": 0}

        if tick > 0 and tick % max(1, eco.food_spawn_interval) == 0:
            base_count, food_energy = self._dynamic_food_plan(cache, climate)
            if base_count > 0:
                pool = occupied if (occupied and self.rng.random() < 0.92) else frontier
                n_live = len(cache.live_cell_ids)
                chosen = self.rng.sample(pool, min(5 if n_live >= 45 else 4, len(pool)))
                for folder in chosen:
                    sub = BIOME_FOOD_SUBTYPE.get(folder.biome, "HERB")
                    for idx_p in range(base_count):
                        if total_files + food_added >= self.settings.max_files:
                            break
                        s_tag = "BIOF" if (idx_p == 0 and self.rng.random() < 0.14) else sub
                        pkt_e = food_energy + (20 if s_tag == "BIOF" else 0)
                        if self._spawn_single_matter(cache, folder, "food", pkt_e, tick, is_init=False, subtype=s_tag):
                            food_added += 1

        if tick > 0 and tick % 20 == 0 and sum(1 for eid in cache.inert_ids if eid in cache.entities) < 90:
            sub_pool = occupied if occupied else frontier
            sub_folder = self.rng.choice(sub_pool)
            if sub_folder.file_count < 400:
                sub_ext = BIOME_SUBSTRATE_EXT.get(sub_folder.biome, "dfhd")
                self._spawn_single_matter(cache, sub_folder, sub_ext, 0, tick, is_init=False, trapped_energy=115, subtype="BIOME")
                self._spawn_single_matter(cache, sub_folder, "dung", 115, tick, is_init=False, subtype="CARR")

        if tick >= 80 and eco.virx_spawn_interval > 0 and tick % eco.virx_spawn_interval == 0:
            if total_files + food_added < self.settings.max_files:
                target = self.rng.choice(occupied if occupied else frontier)
                if self._spawn_single_matter(cache, target, "virx", 0, tick, is_init=False):
                    virx_added += 1
        return {"food": food_added, "virx": virx_added}

    def god_rain_food(self, cache: WorldMemoryCache, tick: int, count: int = 25, energy_each: int = 120) -> int:
        occupied, frontier = self._reachable_active_folders(cache)
        pool = occupied if occupied else frontier
        if not pool:
            return 0
        added = 0
        total_files = len(cache.entities)
        for idx in range(max(1, count)):
            if total_files + added >= self.settings.max_files:
                break
            folder = self.rng.choice(pool)
            sub = "BIOF" if idx % 5 == 0 else BIOME_FOOD_SUBTYPE.get(folder.biome, "HERB")
            if self._spawn_single_matter(cache, folder, "food", energy_each, tick, is_init=False, subtype=sub):
                added += 1
        return added

    def _spawn_single_matter(
        self,
        cache: WorldMemoryCache,
        folder: FolderRecord,
        ext: str,
        energy: int,
        tick: int,
        *,
        is_init: bool,
        trapped_energy: int = 0,
        subtype: str = "",
    ) -> bool:
        rec, raw = make_matter_record(
            cache,
            folder,
            ext=ext,
            energy=int(energy),
            trapped_energy=int(trapped_energy),
            tick=tick,
            physics=self.settings.physics,
            rng=self.rng,
            subtype=subtype,
        )
        try:
            self.warden.write_file(
                folder.rel_path,
                rec.filename,
                raw,
                current_tick=tick,
                folder_count=folder.file_count,
            )
        except CapacityDeniedError:
            return False
        cache.upsert_entity(rec)
        total_e = int(energy) + int(trapped_energy)
        if total_e > 0:
            if is_init:
                self.ledger.record_init(total_e)
            else:
                self.ledger.record_spawn(total_e)
        return True
