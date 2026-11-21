"""Chemical & physical interactions: 70-30 digestion, toxic_hash, .virx infection, Wasteland. # [ALIFE-T022]"""

from __future__ import annotations

from core.engine import ActionIntent, IOOperation, SimulationEngine
from core.state_db import EntityRecord


def apply_virx_exposure(engine: SimulationEngine, tick: int) -> int:
    """Infect living .cell creatures sharing a folder with .virx (2x BMR for 50 ticks). # [ALIFE-T022]"""
    if not engine.cache.virx_ids:
        return 0
    dur = engine.settings.physics.virus_duration_ticks
    infected_count = 0
    entities = engine.cache.entities
    virx_folders: set[str] = set()
    for vid in engine.cache.virx_ids:
        v = entities.get(vid)
        if v is not None and not v.is_dead:
            virx_folders.add(v.folder_id)
    for fid in virx_folders:
        for eid in engine.cache.folder_entities.get(fid, ()):
            cell = entities.get(eid)
            if cell is not None and cell.ext == "cell" and not cell.is_dead and cell.infected_until_tick < tick:
                cell.infected_until_tick = tick + dur
                engine.cache.mark_entity_dirty(eid)
                infected_count += 1
    return infected_count


def handle_eat_interaction(
    engine: SimulationEngine,
    intent: ActionIntent,
    io_ops: list[IOOperation],
) -> bool:
    """Resolve EAT: digest compatibility, toxic_hash poisoning, 70-30 + efficiency_pct. # [ALIFE-T022]"""
    if not intent.dst_id:
        return True
    src = engine.cache.entities.get(intent.src_id)
    dst = engine.cache.entities.get(intent.dst_id)
    if src is None or dst is None or src.is_dead or dst.is_dead:
        return True
    if src.folder_id != dst.folder_id:
        return True

    digest = set(src.get_dna().get("digest", [".food"]))
    if f".{dst.ext}" not in digest:
        return True

    # Contact with .virx infects predator even if trying to digest it
    if dst.ext == "virx":
        src.infected_until_tick = engine.tick + engine.settings.physics.virus_duration_ticks
        engine.cache.mark_entity_dirty(src.entity_id)
        if dst.energy == 0:
            dst.is_dead = 1
            engine.cache.remove_entity(dst.entity_id)
            io_ops.append(IOOperation(kind="DELETE", folder=dst.rel_path, filename=dst.filename))
        return True

    # Toxicity DNA Defense: eating toxic prey fails and poisons the predator
    if dst.ext == "cell":
        toxic_hash = str(dst.get_dna().get("toxic_hash", ""))
        if toxic_hash:
            penalty = min(src.energy, engine.settings.physics.toxic_poison_penalty)
            src.energy -= penalty
            src.disk_dirty = True
            engine.ledger.record_poison(penalty)
            engine.cache.mark_entity_dirty(src.entity_id)
            engine.cache.push_fx({"type": "TOXIC_HIT", "tick": engine.tick, "folder_id": src.folder_id, "src_id": src.entity_id, "dst_id": dst.entity_id})
            if src.energy <= 0:
                dead_ids: set[str] = set()
                engine._convert_cell_to_dung(src.entity_id, dead_ids, io_ops, evap_kind="decay")
            return True

    dead_ids_local: set[str] = set()
    engine._apply_digestion_math(src, dst, dead_ids_local, io_ops)
    return True
