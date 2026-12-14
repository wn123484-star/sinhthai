"""Mother Nature spawner: multi-guild founders, polymorphic .food_<SUBTYPE> & dynamic carry. # [ALIFE-V3-SPAWN]"""

from __future__ import annotations

import random
from typing import Any

from core.config import Settings
from core.energy_ledger import EnergyLedger
from core.state_db import FolderRecord, WorldMemoryCache
from core.validator import BIOME_FOOD_POOL, BIOME_FOOD_SUBTYPE, BIOME_SUBSTRATE_EXT
from core.warden import CapacityDeniedError, TheWarden
from entities.base_matter import make_matter_record
from entities.creature import create_cell_record
from environment.biome_manager import BIOMES, BiomeManager
from environment.climate import ClimateModifiers


STARTER_GENOMES: list[dict[str, Any]] = [
    # 1. Herbivore-Dig-Bridge pioneer (grazes .food, opens deep L2-L5 tunnels & explores Ecotone bridges)
    {
        "vision": 2,
        "max_ap": 2,
        "digest": [".food"],
        "efficiency_pct": 72,
        "brain": ["EAT", "IF_PLASMID", "ABSORB_PLASMID", "IF_NO_FOOD", "SEEK_FOOD", "IF_NO_FOOD", "CROSS_BRIDGE", "DIG", "IF_READY", "REPRODUCE"],
        "toxic_hash": "",
        "ploidy": 2,
        "pathway": "PHOTO_MIXOTROPH",
        "reg_switches": {"ECOTONE": "bmr_save", "LOW_E": "bmr_save"},
        "traits": {"keen_sense": 1, "ecotone_pioneer": 1, "corridor_homing": 1},
    },
    # 2. Armored Grazing Colonist (defends & flees danger, scales into large L1-L5 colonies)
    {
        "vision": 2,
        "max_ap": 2,
        "digest": [".food"],
        "efficiency_pct": 74,
        "brain": ["IF_DANGER", "FLEE_PREDATOR", "EAT", "SEEK_FOOD", "IF_PLASMID", "ABSORB_PLASMID", "IF_READY", "REPRODUCE"],
        "toxic_hash": "",
        "ploidy": 2,
        "pathway": "GLYCOLYSIS",
        "reg_switches": {"WINTER": "bmr_save"},
        "traits": {"armor": 1, "plasmid_core": 1, "diploid_vigor": 1},
    },
    # 3. Symbiotic Farmer Herbivore (tends .flor/.myco, shares energy with kin, HGT network)
    {
        "vision": 2,
        "max_ap": 2,
        "digest": [".food"],
        "efficiency_pct": 74,
        "brain": ["EAT", "TEND_FLORA", "EMIT_PHEROMONE", "IF_READY", "SHARE_KIN", "REPRODUCE"],
        "toxic_hash": "TOX_A101",
        "ploidy": 2,
        "pathway": "SYMBIO_FLUX",
        "reg_switches": {"ECOTONE": "bmr_save"},
        "traits": {"cold_resist": 1, "photosym": 1, "rhizosphere_bond": 1, "plasmid_shedder": 1},
    },
    # 4. Pure Carrion Scavenger (strictly digests .dung, seeks carrion across tunnels & corridors)
    {
        "vision": 2,
        "max_ap": 2,
        "digest": [".dung"],
        "efficiency_pct": 76,
        "brain": ["EAT", "IF_NO_FOOD", "SEEK_FOOD", "IF_BRIDGE", "CROSS_BRIDGE", "IF_READY", "REPRODUCE", "REST"],
        "toxic_hash": "TOX_DUNG",
        "ploidy": 2,
        "pathway": "FERMENT_SAPRO",
        "reg_switches": {"DROUGHT": "bmr_save"},
        "traits": {"chemosynthesis": 2, "armor": 1, "cold_resist": 1, "detox_lyase": 1},
    },
    # 5. Deep-Tunnel Mineral Purifier (digests biome substrates incl. .toxn/.biof + burrows into L3-L5)
    {
        "vision": 2,
        "max_ap": 2,
        "digest": [".dfhd", ".alga", ".crys", ".bone", ".spor", ".nect", ".toxn", ".biof"],
        "efficiency_pct": 76,
        "brain": ["EAT", "IF_NO_FOOD", "SEEK_FOOD", "DIG", "IF_READY", "REPRODUCE"],
        "toxic_hash": "",
        "ploidy": 2,
        "pathway": "LITHOTROPH",
        "reg_switches": {"DEEP": "bmr_save"},
        "traits": {"chemosynthesis": 2, "armor": 2, "cold_resist": 1, "burrow": 1, "diamond_borer": 1},
    },
    # 6. Smart Pack Stalker Predator (tracks prey across caves & bridges with vision, rests when fed)
    {
        "vision": 2,
        "max_ap": 2,
        "digest": [".cell"],
        "efficiency_pct": 76,
        "brain": ["EAT", "IF_NO_FOOD", "HUNT_PREY", "IF_BRIDGE", "CROSS_BRIDGE", "IF_READY", "REPRODUCE", "REST"],
        "toxic_hash": "",
        "ploidy": 2,
        "pathway": "CHEMO_OXIDATIVE",
        "reg_switches": {"LOW_E": "bmr_save"},
        "traits": {"ferocity": 2, "antitoxin": 1, "cold_resist": 1, "keen_sense": 1, "recurrent_loop": 1},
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
        self.food_energy_override: int | None = None
        self.virx_interval_override: int | None = None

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
            self._spawn_single_matter(cache, folder, sub_ext, 0, tick, is_init=True, trapped_energy=120, subtype="BIOME")
            self._spawn_single_matter(cache, folder, "dung", 125, tick, is_init=True, subtype="CARR")
            founders_here = per_folder + (1 if f_order < extra else 0)
            for f_idx in range(founders_here):
                if custom_dnas:
                    dna = dict(genomes[(f_idx + q_idx) % len(genomes)])
                elif folder.level == 1:
                    # L1 sanctuaries host herbivores + scavengers + purifiers so prey colonies establish before predation
                    l1_slots = (0, 1, 2, 3, 4, 0, 1, 3, 4)
                    dna = dict(STARTER_GENOMES[l1_slots[q_idx % len(l1_slots)]])
                else:
                    # L2 hunting caves place ~4 balanced predators (~11% Eltonian pyramid) alongside decomposers & herbivores
                    l2_slots = (0, 3, 4, 1, 5, 2, 3, 4, 5)
                    dna = dict(STARTER_GENOMES[l2_slots[q_idx % len(l2_slots)]])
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
        base_e = int(self.food_energy_override) if self.food_energy_override is not None else self.settings.physics.default_food_energy
        per_biome = self.food_spawn_override if self.food_spawn_override is not None else eco.food_spawn_per_biome
        if per_biome <= 0:
            return 0, base_e
        base_count = max(1, (per_biome * climate.food_spawn_num) // max(1, climate.food_spawn_den))
        if not eco.dynamic_food_enabled:
            return base_count, base_e

        live_cells = [cache.entities[eid] for eid in cache.live_cell_ids if eid in cache.entities]
        n_cells = len(live_cells)
        n_herb = sum(1 for c in live_cells if ".food" in c.get_dna().get("digest", []))
        food_now = sum(1 for e in cache.entities.values() if e.ext == "food")
        avg_e = (sum(c.energy for c in live_cells) // max(1, n_cells)) if n_cells else base_e

        # v7.0 Multi-Thousand Mega-Biosphere Carrying Capacity (1,000-4,000+ living cells cleanly < 19k Ice Age) # [ALIFE-V7-SCALE]
        soft_file_guard = int(self.settings.ice_age_trigger_files * 0.82)
        target_food = max(720, min(3000, n_herb * 2 + 520))
        if food_now >= target_food or len(cache.entities) >= soft_file_guard:
            return 0, base_e

        hunger_boost = 0
        energy_bonus = 0
        if n_herb < 60 or food_now < max(320, n_herb * 2) or (n_cells > 0 and avg_e < 120):
            hunger_boost = 1
            energy_bonus = 20
        elif climate.season in ("WINTER", "DROUGHT") and food_now < max(360, n_herb * 2):
            hunger_boost = 1
            energy_bonus = 15
        cap_pkt = 5 if len(cache.entities) < int(soft_file_guard * 0.68) else 2
        return min(cap_pkt, base_count + hunger_boost), min(350, base_e + energy_bonus)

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
                pool = occupied if (occupied and self.rng.random() < 0.90) else frontier
                n_herb = sum(
                    1 for eid in cache.live_cell_ids
                    if eid in cache.entities and ".food" in cache.entities[eid].get_dna().get("digest", [])
                )
                food_now = sum(1 for e in cache.entities.values() if e.ext == "food")
                cave_quota = min(36, max(14, len(pool) // 2))
                chosen = self.rng.sample(pool, min(cave_quota, len(pool)))
                for folder in chosen:
                    sub_pool_f = BIOME_FOOD_POOL.get(folder.biome) or (BIOME_FOOD_SUBTYPE.get(folder.biome, "HERB"),)
                    for idx_p in range(base_count):
                        if total_files + food_added >= self.settings.max_files:
                            break
                        s_tag = "BIOF" if (idx_p == 0 and self.rng.random() < 0.14) else self.rng.choice(sub_pool_f)
                        pkt_e = food_energy + (20 if s_tag in ("BIOF", "SYMB", "THER") else 0)
                        if self._spawn_single_matter(cache, folder, "food", pkt_e, tick, is_init=False, subtype=s_tag):
                            food_added += 1

        if tick > 0 and tick % 2 == 0:
            rich_inert_now = sum(1 for eid in cache.inert_ids if eid in cache.entities and cache.entities[eid].trapped_energy > 0)
            dung_now = sum(1 for e in cache.entities.values() if e.ext == "dung" and e.energy > 0)
            sub_pool = occupied if occupied else frontier
            if rich_inert_now < 520:
                w_caves = [
                    f for f in sub_pool
                    if any(
                        eid in cache.entities and cache.entities[eid].ext == "cell"
                        and any(d.lstrip(".") not in {"food", "cell", "dung", "pher", "virx", "flor", "seed", "myco", "vent"} for d in cache.entities[eid].get_dna().get("digest", []))
                        for eid in cache.folder_entities.get(f.folder_id, ())
                    )
                ]
                picks = self.rng.sample(w_caves, min(3, len(w_caves))) + self.rng.sample(sub_pool, min(2, len(sub_pool)))
                for sub_folder in picks:
                    if sub_folder.file_count < 420:
                        sub_ext = BIOME_SUBSTRATE_EXT.get(sub_folder.biome, "dfhd")
                        self._spawn_single_matter(cache, sub_folder, sub_ext, 0, tick, is_init=False, trapped_energy=150, subtype="BIOME")
            if dung_now < 380:
                s_caves = [
                    f for f in sub_pool
                    if any(
                        eid in cache.entities and cache.entities[eid].ext == "cell"
                        and ".dung" in cache.entities[eid].get_dna().get("digest", [])
                        for eid in cache.folder_entities.get(f.folder_id, ())
                    )
                ]
                picks_d = self.rng.sample(s_caves, min(3, len(s_caves))) + self.rng.sample(sub_pool, min(2, len(sub_pool)))
                for sub_folder in picks_d:
                    if sub_folder.file_count < 420:
                        self._spawn_single_matter(cache, sub_folder, "dung", 145, tick, is_init=False, subtype="CARR")

        # Kill-the-Winner Red Queen .virx spawning (respects live virx_interval_override; capped at 48) # [ALIFE-V7-REDQUEEN]
        eff_virx_iv = self.virx_interval_override if self.virx_interval_override is not None else eco.virx_spawn_interval
        if tick >= 60 and eff_virx_iv > 0 and tick % eff_virx_iv == 0:
            virx_now = sum(1 for e in cache.entities.values() if e.ext == "virx" and not e.is_dead)
            if virx_now < 48 and total_files + food_added < self.settings.max_files:
                pool_v = occupied if occupied else frontier
                target = max(pool_v, key=lambda f: f.file_count + (40 if f.biome == "DAM" else 0))
                if self._spawn_single_matter(cache, target, "virx", 0, tick, is_init=False, subtype="PHAG"):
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
