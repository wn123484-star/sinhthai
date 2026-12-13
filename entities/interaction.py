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


def _resolve_armor_bruise(
    engine: SimulationEngine,
    predator: EntityRecord,
    prey: EntityRecord,
) -> None:
    """Armored prey survives weaker predator jaws, losing 35% energy cleanly (delta == 0). # [ALIFE-V3-INTERACTION]"""
    phys = engine.settings.physics
    bruise = max(12, (prey.energy * 35) // 100)
    bruise = min(prey.energy - 4, bruise)
    if bruise <= 0:
        return
    prey.energy -= bruise
    prey.disk_dirty = True
    engine.cache.mark_entity_dirty(prey.entity_id)

    gained_raw = (bruise * phys.absorption_cap_pct) // 100
    new_e = min(phys.max_cell_energy, predator.energy + gained_raw)
    actual_gained = new_e - predator.energy
    overflow = gained_raw - actual_gained
    loss = bruise - gained_raw
    predator.energy = new_e
    predator.disk_dirty = True
    predator.last_diet_tag = "CELL"
    engine.cache.mark_entity_dirty(predator.entity_id)
    engine.ledger.record_digest_loss(loss)
    engine.ledger.record_overflow_loss(overflow)
    engine.cache.push_fx({"type": "ARMOR_DEFLECT", "tick": engine.tick, "folder_id": predator.folder_id, "src_id": predator.entity_id, "dst_id": prey.entity_id})


def handle_eat_interaction(
    engine: SimulationEngine,
    intent: ActionIntent,
    io_ops: list[IOOperation],
) -> bool:
    """Resolve EAT: kin recognition, antitoxin vs toxic_hash, armor vs ferocity, 70-30 cycle. # [ALIFE-V3-INTERACTION]"""
    if not intent.dst_id:
        return True
    src = engine.cache.entities.get(intent.src_id)
    dst = engine.cache.entities.get(intent.dst_id)
    if src is None or dst is None or src.is_dead or dst.is_dead:
        return True
    if src.folder_id != dst.folder_id:
        return True
    if dst.ext == "cell":
        if dst.parent_m == src.entity_id or src.parent_m == dst.entity_id:
            return True
        if dst.species_hash and dst.species_hash == src.species_hash:
            # Allow apex predator territorial self-thinning only when crowded (>=4 same-species, 0 non-kin prey)
            f_eids = engine.cache.folder_entities.get(src.folder_id, ())
            same_c = 0
            other_c = 0
            for eid in f_eids:
                cand = engine.cache.entities.get(eid)
                if cand is not None and not cand.is_dead and cand.ext == "cell":
                    if cand.species_hash == src.species_hash:
                        same_c += 1
                    else:
                        other_c += 1
            if not (same_c >= 3 and other_c == 0):
                return True

    src_dna = src.get_dna()
    digest = set(src_dna.get("digest", [".food"]))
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

    src_traits = src_dna.get("traits") or {}
    if dst.ext == "cell":
        dst_dna = dst.get_dna()
        toxic_hash = str(dst_dna.get("toxic_hash", ""))
        antitoxin = int(src_traits.get("antitoxin", 0))
        if toxic_hash and antitoxin < 2:
            raw_pen = engine.settings.physics.toxic_poison_penalty
            eff_pen = max(12, raw_pen // 3) if antitoxin == 1 else raw_pen
            penalty = min(src.energy, eff_pen)
            src.energy -= penalty
            src.disk_dirty = True
            src.last_diet_tag = "TOX"
            engine.ledger.record_poison(penalty)
            engine.cache.mark_entity_dirty(src.entity_id)
            engine.cache.push_fx({"type": "TOXIC_HIT", "tick": engine.tick, "folder_id": src.folder_id, "src_id": src.entity_id, "dst_id": dst.entity_id})
            if src.energy <= 0:
                dead_ids: set[str] = set()
                engine._convert_cell_to_dung(src.entity_id, dead_ids, io_ops, evap_kind="decay")
                return True
            if antitoxin == 0:
                return True  # Naive predator (antitoxin=0) recoils & prey escapes; antitoxin=1 endures reduced toxin to finish hunt

        # Holling Type-III Natural Flora Prey Refuge: thriving .flor bushes shelter the last 1-2 prey in a cave
        f_eids = engine.cache.folder_entities.get(src.folder_id, ())
        has_lush_flora = any(
            eid in engine.cache.entities and engine.cache.entities[eid].ext == "flor" and engine.cache.entities[eid].energy >= 120
            for eid in f_eids
        )
        if has_lush_flora:
            prey_here = sum(
                1 for eid in f_eids
                if eid in engine.cache.entities and engine.cache.entities[eid].ext == "cell"
                and not engine.cache.entities[eid].is_dead and ".cell" not in engine.cache.entities[eid].get_dna().get("digest", [])
            )
            if prey_here <= 2 and engine.rng.random() < 0.55:
                engine.cache.push_fx({"type": "FLORA_HIDE", "tick": engine.tick, "folder_id": src.folder_id, "src_id": src.entity_id, "dst_id": dst.entity_id})
                return True

        # Cognitive Arms Race: higher-vision prey dodge blind hunters; high-IQ hunters outsmart low-IQ armored prey (delta == 0)
        pred_vis = int(src_dna.get("vision", 0))
        prey_vis = int(dst_dna.get("vision", 0))
        if prey_vis >= 2 and prey_vis > pred_vis and engine.rng.random() < 0.24:
            engine.cache.push_fx({"type": "FLORA_HIDE", "tick": engine.tick, "folder_id": src.folder_id, "src_id": src.entity_id, "dst_id": dst.entity_id})
            return True

        prey_armor = int((dst_dna.get("traits") or {}).get("armor", 0))
        pred_ferocity = int(src_traits.get("ferocity", 0))
        if pred_vis >= 2 and ("HUNT_PREY" in src_dna.get("brain", []) or "IF_NO_FOOD" in src_dna.get("brain", [])):
            pred_ferocity += 1
        if prey_armor > pred_ferocity and dst.energy > 45:
            _resolve_armor_bruise(engine, src, dst)
            return True

    src.last_diet_tag = dst.subtype or dst.ext.upper()
    dead_ids_local: set[str] = set()
    engine._apply_digestion_math(src, dst, dead_ids_local, io_ops)
    return True
