"""Mother Nature spawner: Genesis Adam & Eve founders plus .food/.virx drops. # [ALIFE-T016]"""

from __future__ import annotations

import random
from typing import Any

from core.config import Settings
from core.energy_ledger import EnergyLedger
from core.state_db import FolderRecord, WorldMemoryCache
from core.warden import CapacityDeniedError, TheWarden
from entities.base_matter import make_matter_record
from entities.creature import create_cell_record
from environment.biome_manager import BIOMES, BiomeManager
from environment.climate import ClimateModifiers


STARTER_GENOMES: list[dict[str, Any]] = [
    {
        "vision": 1,
        "max_ap": 2,
        "digest": [".food"],
        "efficiency_pct": 72,
        "brain": ["EAT", "EAT", "MOVE_DOWN", "EAT", "RANDOM_WALK", "REPRODUCE"],
        "toxic_hash": "",
    },
    {
        "vision": 1,
        "max_ap": 2,
        "digest": [".food"],
        "efficiency_pct": 70,
        "brain": ["EAT", "EAT", "DIG", "MOVE_DOWN", "EAT", "REPRODUCE"],
        "toxic_hash": "",
    },
    {
        "vision": 1,
        "max_ap": 2,
        "digest": [".dung", ".food"],
        "efficiency_pct": 70,
        "brain": ["EAT", "EAT", "EAT", "RANDOM_WALK", "EAT", "REPRODUCE"],
        "toxic_hash": "",
    },
    {
        "vision": 1,
        "max_ap": 2,
        "digest": [".food"],
        "efficiency_pct": 72,
        "brain": ["EAT", "DIG", "EAT", "RANDOM_WALK", "EAT", "REPRODUCE"],
        "toxic_hash": "",
    },
    {
        "vision": 1,
        "max_ap": 2,
        "digest": [".food"],
        "efficiency_pct": 75,
        "brain": ["EAT", "EMIT_PHEROMONE", "EAT", "FOLLOW_PHEROMONE", "EAT", "REPRODUCE"],
        "toxic_hash": "",
    },
    {
        "vision": 0,
        "max_ap": 1,
        "digest": [".food"],
        "efficiency_pct": 68,
        "brain": ["EAT", "EAT", "RANDOM_WALK", "EAT", "REPRODUCE"],
        "toxic_hash": "",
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
            for _ in range(food_n):
                if self._spawn_single_matter(cache, folder, "food", self.settings.physics.default_food_energy, tick, is_init=True):
                    food_spawned += 1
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

    def spawn_periodic(
        self,
        cache: WorldMemoryCache,
        tick: int,
        climate: ClimateModifiers,
        total_files: int,
    ) -> dict[str, int]:
        """Replenish .food and occasional .virx respecting the 20k hard file cap. # [ALIFE-T016]"""
        eco = self.settings.ecology
        food_added = 0
        virx_added = 0
        if total_files >= self.settings.max_files:
            return {"food": 0, "virx": 0}
        folders = list(cache.folders.values())
        if not folders:
            return {"food": 0, "virx": 0}

        if tick > 0 and tick % max(1, eco.food_spawn_interval) == 0:
            food_now = sum(1 for e in cache.entities.values() if e.ext == "food")
            available = [f for f in folders if f.file_count < self.settings.folder_capacity - 15]
            if available and food_now < 950:
                per_biome = self.food_spawn_override if self.food_spawn_override is not None else eco.food_spawn_per_biome
                base_count = max(1, (per_biome * climate.food_spawn_num) // max(1, climate.food_spawn_den))
                cell_folders = [
                    f for f in available
                    if any(cache.entities[eid].ext == "cell" for eid in cache.folder_entities.get(f.folder_id, ()) if eid in cache.entities)
                ]
                pool = cell_folders if cell_folders else available
                sample_n = min(8, len(pool))
                chosen = self.rng.sample(pool, sample_n)
                for folder in chosen:
                    for _ in range(base_count):
                        if total_files + food_added >= self.settings.max_files:
                            break
                        if self._spawn_single_matter(cache, folder, "food", self.settings.physics.default_food_energy, tick, is_init=False):
                            food_added += 1

        if tick >= 80 and eco.virx_spawn_interval > 0 and tick % eco.virx_spawn_interval == 0:
            if total_files + food_added < self.settings.max_files:
                target = self.rng.choice(folders)
                if self._spawn_single_matter(cache, target, "virx", 0, tick, is_init=False):
                    virx_added += 1
        return {"food": food_added, "virx": virx_added}

    def god_rain_food(self, cache: WorldMemoryCache, tick: int, count: int = 25, energy_each: int = 120) -> int:
        folders = list(cache.folders.values())
        if not folders:
            return 0
        added = 0
        total_files = len(cache.entities)
        for _ in range(max(1, count)):
            if total_files + added >= self.settings.max_files:
                break
            folder = self.rng.choice(folders)
            if self._spawn_single_matter(cache, folder, "food", energy_each, tick, is_init=False):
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
    ) -> bool:
        rec, raw = make_matter_record(
            cache,
            folder,
            ext=ext,
            energy=int(energy),
            tick=tick,
            physics=self.settings.physics,
            rng=self.rng,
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
        if energy > 0:
            if is_init:
                self.ledger.record_init(energy)
            else:
                self.ledger.record_spawn(energy)
        return True
