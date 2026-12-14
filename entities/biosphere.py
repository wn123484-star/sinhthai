"""Living Biosphere Subsystem: Primary Producer Flora (.flor) & Cryptobiosis Seed Bank (.seed). # [ALIFE-V32-BIO]"""

from __future__ import annotations

from typing import Any

from core.state_db import EntityRecord, FolderRecord, WorldMemoryCache
from core.validator import BIOME_FOOD_SUBTYPE, fast_dumps, fast_loads
from core.warden import CapacityDeniedError
from entities.base_matter import make_matter_record
from entities.creature import classify_guild, create_cell_record


FLORA_SEASON_GAIN = {
    "SPRING": 24,
    "SUMMER": 21,
    "WINTER": 15,
    "DROUGHT": 15,
}
FLORA_MAX_ENERGY = 460
FLORA_FRUIT_THRESHOLD = 185
FLORA_FRUIT_ENERGY = 155
MAX_FLORA_PER_CAVE = 3
MAX_WORLD_FLORA = 96
MAX_WORLD_SEEDS = 72


def seed_initial_flora(engine: Any, tick: int = 0) -> int:
    """Plant 1-2 living .flor producer patches in Genesis L1/L2 caves (pure integer ledger). # [ALIFE-V32-BIO]"""
    added = 0
    for folder in list(engine.cache.folders.values()):
        if folder.level > 2 or folder.file_count >= engine.settings.folder_capacity - 15:
            continue
        patches = 2 if folder.level == 1 else 1
        sub = BIOME_FOOD_SUBTYPE.get(folder.biome, "HERB")
        for _ in range(patches):
            if added >= MAX_WORLD_FLORA or len(engine.cache.entities) >= engine.settings.max_files - 10:
                break
            rec, raw = make_matter_record(
                engine.cache,
                folder,
                ext="flor",
                energy=200,
                tick=tick,
                physics=engine.settings.physics,
                rng=engine.rng,
                subtype=sub,
            )
            try:
                engine.warden.write_file(folder.rel_path, rec.filename, raw, current_tick=tick, folder_count=folder.file_count)
            except CapacityDeniedError:
                continue
            engine.cache.upsert_entity(rec)
            if tick == 0:
                engine.ledger.record_init(rec.energy)
            else:
                engine.ledger.record_spawn(rec.energy)
            added += 1
    return added


def _count_guild_cells_and_seeds(cache: WorldMemoryCache) -> tuple[dict[str, int], dict[str, int], list[EntityRecord], list[EntityRecord]]:
    guild_cells = {"herbivore": 0, "predator": 0, "scavenger": 0, "waste_eater": 0}
    guild_seeds = {"herbivore": 0, "predator": 0, "scavenger": 0, "waste_eater": 0}
    floras: list[EntityRecord] = []
    seeds: list[EntityRecord] = []
    for ent in cache.entities.values():
        if ent.is_dead:
            continue
        if ent.ext == "cell":
            g = classify_guild(ent.get_dna())
            guild_cells[g] = guild_cells.get(g, 0) + 1
        elif ent.ext == "flor":
            floras.append(ent)
        elif ent.ext == "seed":
            seeds.append(ent)
            g = classify_guild(ent.get_dna()) if ent.dna_json else "herbivore"
            guild_seeds[g] = guild_seeds.get(g, 0) + 1
    return guild_cells, guild_seeds, floras, seeds


def _step_flora_growth_and_fruiting(engine: Any, floras: list[EntityRecord], season: str) -> tuple[int, int]:
    """Photosynthesize solar/geothermal energy, absorb excess .dung roots, and bud ripe .food (delta == 0). # [ALIFE-V32-BIO]"""
    cache = engine.cache
    gain_base = FLORA_SEASON_GAIN.get(season, 10)
    food_total = sum(1 for e in cache.entities.values() if e.ext == "food" and not e.is_dead)
    fruited = 0
    absorbed_dung = 0

    for flor in floras:
        folder = cache.folders.get(flor.folder_id)
        if folder is None:
            continue
        f_eids = cache.folder_entities.get(folder.folder_id, ())
        local_foods = 0
        local_dungs: list[EntityRecord] = []
        has_decomposer = False
        for eid in f_eids:
            other = cache.entities.get(eid)
            if other is None or other.is_dead:
                continue
            if other.ext == "food":
                local_foods += 1
            elif other.ext == "dung":
                local_dungs.append(other)
            elif other.ext == "cell" and classify_guild(other.get_dna()) in ("scavenger", "waste_eater"):
                has_decomposer = True

        # Root nutrient absorption: only absorb severe .dung excess (>=12 in cave) so scavengers keep ample carrion
        if engine.tick % 12 == 0 and len(local_dungs) >= 12 and flor.energy < FLORA_MAX_ENERGY - 30:
            rot = local_dungs[0]
            take = min(rot.energy, FLORA_MAX_ENERGY - flor.energy)
            lost = rot.energy - take
            flor.energy += take
            flor.updated_tick = engine.tick
            if lost > 0:
                engine.ledger.record_digest_loss(lost)
            cache.mark_entity_dirty(flor.entity_id)
            rot.is_dead = 1
            cache.remove_entity(rot.entity_id)
            engine.warden.delete_file(rot.rel_path, rot.filename)
            absorbed_dung += 1

        # Solar / geothermal photosynthesis on 3-tick pulse (3x gain, pure integer delta == 0, -67% SQLite writes!)
        if engine.tick % 3 == 0:
            bonus = 4 if (has_decomposer or len(local_dungs) >= 1) else 0
            space = max(0, FLORA_MAX_ENERGY - flor.energy)
            if space > 0:
                gained = min(space, (gain_base + bonus) * 3)
                flor.energy += gained
                flor.updated_tick = engine.tick
                engine.ledger.record_spawn(gained)
                cache.mark_entity_dirty(flor.entity_id)

        # Bud ripe .food_<SUBTYPE> or shed organic biome leaf-litter substrate (22%) for purifiers (delta == 0!)
        fruit_threshold = 170 if food_total < 320 else FLORA_FRUIT_THRESHOLD
        if (
            flor.energy >= fruit_threshold
            and local_foods < 32
            and food_total < 1480
            and folder.file_count < engine.settings.folder_capacity - 15
            and len(cache.entities) < engine.settings.max_files - 10
        ):
            from core.validator import BIOME_SUBSTRATE_EXT
            drop_litter = engine.rng.random() < 0.22 and len(cache.inert_ids) < 520
            pkt_e = FLORA_FRUIT_ENERGY
            flor.energy -= pkt_e
            flor.updated_tick = engine.tick
            cache.mark_entity_dirty(flor.entity_id)
            if drop_litter:
                sub_ext = BIOME_SUBSTRATE_EXT.get(folder.biome, "dfhd")
                mat_rec, raw = make_matter_record(
                    cache, folder, ext=sub_ext, energy=0, trapped_energy=pkt_e, tick=engine.tick,
                    physics=engine.settings.physics, rng=engine.rng, source_id=flor.entity_id, subtype="LEAF",
                    pos_x=max(0.12, min(0.88, flor.pos_x + engine.rng.uniform(-0.08, 0.08))),
                    pos_y=max(0.12, min(0.88, flor.pos_y + engine.rng.uniform(-0.08, 0.08))),
                )
            else:
                sub = flor.subtype or BIOME_FOOD_SUBTYPE.get(folder.biome, "HERB")
                mat_rec, raw = make_matter_record(
                    cache, folder, ext="food", energy=pkt_e, tick=engine.tick,
                    physics=engine.settings.physics, rng=engine.rng, source_id=flor.entity_id, subtype=sub,
                    pos_x=max(0.12, min(0.88, flor.pos_x + engine.rng.uniform(-0.08, 0.08))),
                    pos_y=max(0.12, min(0.88, flor.pos_y + engine.rng.uniform(-0.08, 0.08))),
                )
            try:
                engine.warden.write_file(folder.rel_path, mat_rec.filename, raw, current_tick=engine.tick, enforce_capacity=False)
                cache.upsert_entity(mat_rec)
                if not drop_litter:
                    food_total += 1
                    fruited += 1
            except CapacityDeniedError:
                flor.energy += pkt_e
    return fruited, absorbed_dung


def _colonize_new_flora(engine: Any, floras: list[EntityRecord]) -> int:
    """Seed .flor into newly dug caves that host living cells so deep L2-L4 ecosystems become self-sustaining. # [ALIFE-V32-BIO]"""
    if len(floras) >= MAX_WORLD_FLORA or len(engine.cache.entities) >= engine.settings.max_files - 20:
        return 0
    flora_per_folder: dict[str, int] = {}
    for fl in floras:
        flora_per_folder[fl.folder_id] = flora_per_folder.get(fl.folder_id, 0) + 1

    added = 0
    for folder in list(engine.cache.folders.values()):
        if len(floras) + added >= MAX_WORLD_FLORA:
            break
        target_p = MAX_FLORA_PER_CAVE if folder.level <= 2 else 2
        if flora_per_folder.get(folder.folder_id, 0) >= target_p or folder.file_count >= engine.settings.folder_capacity - 20:
            continue
        has_live = any(eid in engine.cache.live_cell_ids for eid in engine.cache.folder_entities.get(folder.folder_id, ()))
        if not has_live and folder.level > 2:
            continue
        sub = BIOME_FOOD_SUBTYPE.get(folder.biome, "HERB")
        rec, raw = make_matter_record(
            engine.cache,
            folder,
            ext="flor",
            energy=160,
            tick=engine.tick,
            physics=engine.settings.physics,
            rng=engine.rng,
            subtype=sub,
        )
        try:
            engine.warden.write_file(folder.rel_path, rec.filename, raw, current_tick=engine.tick, folder_count=folder.file_count)
        except CapacityDeniedError:
            continue
        engine.cache.upsert_entity(rec)
        engine.ledger.record_spawn(rec.energy)
        added += 1
    return added


def _step_seed_bank(
    engine: Any,
    guild_cells: dict[str, int],
    guild_seeds: dict[str, int],
    seeds: list[EntityRecord],
) -> tuple[int, int]:
    """Cryptobiosis Seed Bank: healthy organisms encyst dormant .seed (BMR=0) and awaken when niche opens (delta == 0). # [ALIFE-V32-BIO]"""
    cache = engine.cache
    encysted = 0
    germinated = 0

    # 1. Encystment: healthy organisms of ALL 4 guilds store dormant .seed cysts (up to 5/guild, delta == 0)
    if engine.tick % 12 == 0 and len(seeds) < MAX_WORLD_SEEDS and len(cache.entities) < engine.settings.max_files - 15:
        for eid in list(cache.live_cell_ids):
            if len(seeds) + encysted >= MAX_WORLD_SEEDS:
                break
            cell = cache.entities.get(eid)
            if cell is None or cell.is_dead:
                continue
            dna = cell.get_dna()
            g = classify_guild(dna)
            weaver = int((dna.get("traits") or {}).get("seed_weaver", 0))
            min_e = max(95, (200 if g == "herbivore" else 140) - 35 * min(2, weaver))
            if cell.energy < min_e or guild_seeds.get(g, 0) >= 18:
                continue
            folder = cache.folders.get(cell.folder_id)
            if folder is None or folder.file_count >= engine.settings.folder_capacity - 20:
                continue
            seed_e = 85 if g == "herbivore" else 70
            cell.energy -= seed_e
            cell.disk_dirty = True
            cache.mark_entity_dirty(cell.entity_id)
            rec, raw = make_matter_record(
                cache,
                folder,
                ext="seed",
                energy=seed_e,
                tick=engine.tick,
                physics=engine.settings.physics,
                rng=engine.rng,
                source_id=cell.entity_id,
                subtype=g[:4].upper(),
                pos_x=cell.pos_x,
                pos_y=cell.pos_y,
            )
            rec.dna_json = cell.dna_json
            rec.dna_cache = dict(cell.get_dna())
            rec.species_hash = cell.species_hash
            rec.generation = cell.generation
            try:
                engine.warden.write_file(folder.rel_path, rec.filename, raw, current_tick=engine.tick, enforce_capacity=False)
                cache.upsert_entity(rec)
                guild_seeds[g] = guild_seeds.get(g, 0) + 1
                encysted += 1
            except CapacityDeniedError:
                cell.energy += seed_e

    # 2. Germination: awaken dormant .seed into live .cell when its guild is scarce & food/substrate is ready (delta == 0!)
    if engine.tick % 10 == 0 and seeds and len(cache.entities) < engine.settings.max_files - 10:
        food_n = sum(1 for e in cache.entities.values() if e.ext == "food" and not e.is_dead)
        dung_n = sum(1 for e in cache.entities.values() if e.ext == "dung" and not e.is_dead and e.energy > 0)
        inert_n = sum(1 for eid in cache.inert_ids if eid in cache.entities and cache.entities[eid].trapped_energy > 0)
        prey_n = guild_cells["herbivore"] + guild_cells["scavenger"] + guild_cells["waste_eater"]

        for sd in list(seeds):
            if sd.is_dead or not sd.dna_json:
                continue
            dna = sd.get_dna()
            g = classify_guild(dna)
            should_wake = (
                (g == "herbivore" and guild_cells["herbivore"] < 14 and food_n >= 8)
                or (g == "predator" and guild_cells["predator"] < 4 and prey_n >= 16)
                or (g == "scavenger" and guild_cells["scavenger"] < 5 and dung_n >= 8)
                or (g == "waste_eater" and guild_cells["waste_eater"] < 5 and inert_n >= 15)
            )
            if not should_wake:
                continue
            folder = cache.folders.get(sd.folder_id)
            if folder is None or folder.file_count >= engine.settings.folder_capacity - 5:
                continue

            # Optional nursery boost transferred internally from a local thriving .flor patch (delta == 0)
            nursery_e = 0
            for fid_eid in cache.folder_entities.get(folder.folder_id, ()):
                fl = cache.entities.get(fid_eid)
                if fl is not None and fl.ext == "flor" and not fl.is_dead and fl.energy >= 140:
                    nursery_e = 65
                    fl.energy -= nursery_e
                    fl.updated_tick = engine.tick
                    cache.mark_entity_dirty(fl.entity_id)
                    break

            birth_e = int(sd.energy) + nursery_e
            engine._queue_seq += 1
            cell_rec, raw_c = create_cell_record(
                cache,
                folder,
                dna=dna,
                energy=birth_e,
                tick=engine.tick,
                physics=engine.settings.physics,
                rng=engine.rng,
                parent_m=sd.entity_id,
                parent_f="SEEDBANK",
                generation=max(1, int(sd.generation) + 1),
                queue_index=engine._queue_seq,
                pos_x=sd.pos_x,
                pos_y=sd.pos_y,
            )
            sd.is_dead = 1
            cache.remove_entity(sd.entity_id)
            engine.warden.delete_file(sd.rel_path, sd.filename)
            engine.warden.write_file(folder.rel_path, cell_rec.filename, raw_c, current_tick=engine.tick, enforce_capacity=False)
            cache.upsert_entity(cell_rec)
            guild_cells[g] = guild_cells.get(g, 0) + 1
            cache.push_fx({"type": "SEED_BLOOM", "tick": engine.tick, "folder_id": folder.folder_id, "species_hash": cell_rec.species_hash})
            germinated += 1
    return encysted, germinated


def step_biosphere(engine: Any, tick: int) -> dict[str, int]:
    """Advance Living Flora (.flor) & Cryptobiosis Seed Bank (.seed) strictly preserving delta == 0. # [ALIFE-V32-BIO]"""
    if engine.guardian.ice_age_active:
        return {"fruited": 0, "absorbed_dung": 0, "colonized": 0, "encysted": 0, "germinated": 0}
    guild_cells, guild_seeds, floras, seeds = _count_guild_cells_and_seeds(engine.cache)
    fruited, absorbed_dung = _step_flora_growth_and_fruiting(engine, floras, engine.climate.current_season)
    colonized = _colonize_new_flora(engine, floras) if (tick % 20 == 0) else 0
    encysted, germinated = _step_seed_bank(engine, guild_cells, guild_seeds, seeds)
    return {
        "fruited": fruited,
        "absorbed_dung": absorbed_dung,
        "colonized": colonized,
        "encysted": encysted,
        "germinated": germinated,
    }
