"""Symbiosis Subsystems: Underground Mycelium Network (.myco) & Hydrothermal Vents (.vent). # [ALIFE-V33-SYMB]"""

from __future__ import annotations

from typing import Any

from core.state_db import EntityRecord, WorldMemoryCache
from core.warden import CapacityDeniedError
from entities.base_matter import make_matter_record


MAX_WORLD_MYCO = 48
MAX_WORLD_VENTS = 18
MYCO_MAX_ENERGY = 420
VENT_MAX_ENERGY = 460
VENT_BIOMES = frozenset({"BIEN", "HANG", "SAMAC", "TUYET"})
MYCO_BIOMES = frozenset({"DAM", "HANG", "RUNG"})


def seed_initial_symbiosis(engine: Any, tick: int = 0) -> dict[str, int]:
    """Seed initial .myco fungal networks and .vent geothermal anchors (pure integer ledger). # [ALIFE-V33-SYMB]"""
    myco_added = 0
    vent_added = 0
    for folder in list(engine.cache.folders.values()):
        if folder.file_count >= engine.settings.folder_capacity - 20:
            continue
        if len(engine.cache.entities) >= engine.settings.max_files - 15:
            break
        if folder.biome in MYCO_BIOMES and myco_added < 6:
            if _plant_anchor(engine, folder, "myco", 180, "MYCO", tick):
                myco_added += 1
        if folder.biome in VENT_BIOMES and folder.level == 2 and vent_added < 4:
            if _plant_anchor(engine, folder, "vent", 220, "MINR", tick):
                vent_added += 1
    return {"myco": myco_added, "vent": vent_added}


def _plant_anchor(engine: Any, folder: Any, ext: str, energy: int, subtype: str, tick: int) -> bool:
    rec, raw = make_matter_record(
        engine.cache,
        folder,
        ext=ext,
        energy=energy,
        tick=tick,
        physics=engine.settings.physics,
        rng=engine.rng,
        subtype=subtype,
    )
    try:
        engine.warden.write_file(folder.rel_path, rec.filename, raw, current_tick=tick, folder_count=folder.file_count)
    except CapacityDeniedError:
        return False
    engine.cache.upsert_entity(rec)
    if tick == 0:
        engine.ledger.record_init(rec.energy)
    else:
        engine.ledger.record_spawn(rec.energy)
    return True


def _collect_anchors(cache: WorldMemoryCache) -> tuple[list[EntityRecord], list[EntityRecord], dict[str, list[EntityRecord]], int]:
    mycos: list[EntityRecord] = []
    vents: list[EntityRecord] = []
    floras_by_folder: dict[str, list[EntityRecord]] = {}
    food_total = 0
    for ent in cache.entities.values():
        if ent.is_dead:
            continue
        if ent.ext == "myco":
            mycos.append(ent)
        elif ent.ext == "vent":
            vents.append(ent)
        elif ent.ext == "flor":
            floras_by_folder.setdefault(ent.folder_id, []).append(ent)
        elif ent.ext == "food":
            food_total += 1
    return mycos, vents, floras_by_folder, food_total


def _step_mycelium(
    engine: Any,
    mycos: list[EntityRecord],
    floras_by_folder: dict[str, list[EntityRecord]],
    food_total: int,
) -> tuple[int, int, int]:
    """Mycelium recycles deep detritus, bridges energy across tunnels to .flor, and buds .food_MYCO. # [ALIFE-V33-SYMB]"""
    cache = engine.cache
    bridged = 0
    spores = 0
    for myc in mycos:
        folder = cache.folders.get(myc.folder_id)
        if folder is None:
            continue
        local_foods = 0
        local_dungs: list[EntityRecord] = []
        for eid in cache.folder_entities.get(folder.folder_id, ()):
            other = cache.entities.get(eid)
            if other is None or other.is_dead:
                continue
            if other.ext == "food":
                local_foods += 1
            elif other.ext == "dung" and other.energy > 0:
                local_dungs.append(other)

        # Saprotrophic soil uptake on 3-tick pulse (3x gain, pure integer delta == 0, -67% SQLite writes!)
        if engine.tick % 3 == 0:
            space = max(0, MYCO_MAX_ENERGY - myc.energy)
            if space > 0:
                gain = min(space, (11 if folder.level >= 2 else 9) * 3)
                myc.energy += gain
                myc.updated_tick = engine.tick
                engine.ledger.record_spawn(gain)
                cache.mark_entity_dirty(myc.entity_id)

        # Absorb excess .dung (>= 8) so deep caves stay clean & productive
        if engine.tick % 10 == 0 and len(local_dungs) >= 8 and myc.energy < MYCO_MAX_ENERGY - 35:
            rot = local_dungs[0]
            take = min(rot.energy, MYCO_MAX_ENERGY - myc.energy)
            lost = rot.energy - take
            myc.energy += take
            if lost > 0:
                engine.ledger.record_digest_loss(lost)
            cache.mark_entity_dirty(myc.entity_id)
            rot.is_dead = 1
            cache.remove_entity(rot.entity_id)
            engine.warden.delete_file(rot.rel_path, rot.filename)

        # Tunnel Nutrient Bridge: feed low-energy .flor in same or parent cave (delta == 0!)
        if myc.energy >= 175 and engine.tick % 6 == 0:
            neighbor_fids = [folder.folder_id]
            if folder.parent_id:
                neighbor_fids.append(folder.parent_id)
            for nfid in neighbor_fids:
                targets = [fl for fl in floras_by_folder.get(nfid, ()) if not fl.is_dead and fl.energy < 150]
                if targets:
                    dst_fl = targets[0]
                    xfer = 60
                    myc.energy -= xfer
                    dst_fl.energy += xfer
                    cache.mark_entity_dirty(myc.entity_id)
                    cache.mark_entity_dirty(dst_fl.entity_id)
                    cache.push_fx({"type": "MYCO_BRIDGE", "tick": engine.tick, "src_folder": folder.folder_id, "dst_folder": nfid})
                    bridged += 1
                    break

        # Bud energy-rich .food_MYCO spores inside deep L2-L5 & damp caves (delta == 0!)
        if (
            myc.energy >= 185
            and local_foods < 32
            and food_total < 1480
            and folder.file_count < engine.settings.folder_capacity - 15
            and len(cache.entities) < engine.settings.max_files - 10
        ):
            pkt_e = 145
            myc.energy -= pkt_e
            cache.mark_entity_dirty(myc.entity_id)
            rec, raw = make_matter_record(
                cache, folder, ext="food", energy=pkt_e, tick=engine.tick,
                physics=engine.settings.physics, rng=engine.rng, source_id=myc.entity_id, subtype="MYCO",
                pos_x=max(0.12, min(0.88, myc.pos_x + engine.rng.uniform(-0.08, 0.08))),
                pos_y=max(0.12, min(0.88, myc.pos_y + engine.rng.uniform(-0.08, 0.08))),
            )
            try:
                engine.warden.write_file(folder.rel_path, rec.filename, raw, current_tick=engine.tick, enforce_capacity=False)
                cache.upsert_entity(rec)
                food_total += 1
                spores += 1
            except CapacityDeniedError:
                myc.energy += pkt_e
    return bridged, spores, food_total


def _step_vents_and_colonize(engine: Any, vents: list[EntityRecord], mycos: list[EntityRecord], food_total: int) -> tuple[int, int]:
    """Geothermal .vent anchors emit year-round .food_MINR & .crys; .myco colonizes L2-L5 tunnels. # [ALIFE-V33-SYMB]"""
    cache = engine.cache
    season = engine.climate.current_season
    emitted = 0
    for vent in vents:
        folder = cache.folders.get(vent.folder_id)
        if folder is None:
            continue
        if engine.tick % 3 == 0:
            gain_step = (18 if season in ("WINTER", "DROUGHT") else 15) * 3
            space = max(0, VENT_MAX_ENERGY - vent.energy)
            if space > 0:
                g = min(space, gain_step)
                vent.energy += g
                vent.updated_tick = engine.tick
                engine.ledger.record_spawn(g)
                cache.mark_entity_dirty(vent.entity_id)

        local_foods = sum(
            1 for eid in cache.folder_entities.get(folder.folder_id, ())
            if eid in cache.entities and cache.entities[eid].ext == "food" and not cache.entities[eid].is_dead
        )
        if (
            vent.energy >= 190
            and local_foods < 32
            and food_total < 1480
            and folder.file_count < engine.settings.folder_capacity - 15
            and len(cache.entities) < engine.settings.max_files - 10
        ):
            pkt_e = 155
            drop_crys = engine.rng.random() < 0.30 and len(cache.inert_ids) < 520
            vent.energy -= pkt_e
            cache.mark_entity_dirty(vent.entity_id)
            if drop_crys:
                rec, raw = make_matter_record(
                    cache, folder, ext="crys", energy=0, trapped_energy=pkt_e, tick=engine.tick,
                    physics=engine.settings.physics, rng=engine.rng, source_id=vent.entity_id, subtype="VENT",
                    pos_x=max(0.12, min(0.88, vent.pos_x + engine.rng.uniform(-0.07, 0.07))),
                    pos_y=max(0.12, min(0.88, vent.pos_y + engine.rng.uniform(-0.07, 0.07))),
                )
            else:
                rec, raw = make_matter_record(
                    cache, folder, ext="food", energy=pkt_e, tick=engine.tick,
                    physics=engine.settings.physics, rng=engine.rng, source_id=vent.entity_id, subtype="MINR",
                    pos_x=max(0.12, min(0.88, vent.pos_x + engine.rng.uniform(-0.07, 0.07))),
                    pos_y=max(0.12, min(0.88, vent.pos_y + engine.rng.uniform(-0.07, 0.07))),
                )
            try:
                engine.warden.write_file(folder.rel_path, rec.filename, raw, current_tick=engine.tick, enforce_capacity=False)
                cache.upsert_entity(rec)
                if not drop_crys:
                    food_total += 1
                    emitted += 1
            except CapacityDeniedError:
                vent.energy += pkt_e

    colonized = 0
    if engine.tick % 25 == 0 and len(mycos) < MAX_WORLD_MYCO and len(cache.entities) < engine.settings.max_files - 20:
        has_myco = {m.folder_id for m in mycos}
        for folder in list(cache.folders.values()):
            if len(mycos) + colonized >= MAX_WORLD_MYCO:
                break
            if folder.level < 2 or folder.folder_id in has_myco or folder.file_count >= engine.settings.folder_capacity - 20:
                continue
            if any(eid in cache.live_cell_ids for eid in cache.folder_entities.get(folder.folder_id, ())) or folder.level >= 3:
                if _plant_anchor(engine, folder, "myco", 160, "MYCO", engine.tick):
                    colonized += 1
    if engine.tick % 60 == 0 and len(vents) < MAX_WORLD_VENTS and len(cache.entities) < engine.settings.max_files - 20:
        has_vent = {v.folder_id for v in vents}
        for folder in list(cache.folders.values()):
            if len(vents) >= MAX_WORLD_VENTS:
                break
            if folder.level >= 3 and folder.folder_id not in has_vent and folder.file_count < engine.settings.folder_capacity - 20:
                if _plant_anchor(engine, folder, "vent", 200, "MINR", engine.tick):
                    vents.append(next(iter(cache.entities.values())))
                    break
    return emitted, colonized


def step_symbiosis(engine: Any, tick: int) -> dict[str, int]:
    """Advance .myco fungal networks & .vent hydrothermal anchors strictly preserving delta == 0. # [ALIFE-V33-SYMB]"""
    if engine.guardian.ice_age_active:
        return {"bridged": 0, "spores": 0, "vent_food": 0, "colonized": 0}
    mycos, vents, floras_by_folder, food_total = _collect_anchors(engine.cache)
    bridged, spores, food_total = _step_mycelium(engine, mycos, floras_by_folder, food_total)
    vent_food, colonized = _step_vents_and_colonize(engine, vents, mycos, food_total)
    return {"bridged": bridged, "spores": spores, "vent_food": vent_food, "colonized": colonized}
