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
                tr = cell.get_dna().get("traits") or {}
                imm = int(tr.get("vir_immunity", 0))
                thick = int(tr.get("thick_membrane", 0))
                if imm >= 3:
                    continue
                eff_dur = max(10, dur - imm * 12 - thick * 6)
                cell.infected_until_tick = tick + eff_dur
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
    prey_tr = prey.get_dna().get("traits") or {}
    regen = int(prey_tr.get("regeneration", 0))
    pct = max(18, 35 - regen * 6)
    bruise = max(10, (prey.energy * pct) // 100)
    bruise = min(prey.energy - 4, bruise)
    if bruise <= 0:
        return
    # Spines counter-damage: thorny prey reflects integer recoil onto attacker (delta == 0!)
    spines = int(prey_tr.get("spines", 0))
    if spines > 0 and predator.energy > 12:
        recoil = min(predator.energy - 5, spines * 8)
        predator.energy -= recoil
        engine.ledger.record_poison(recoil)
        engine.cache.mark_entity_dirty(predator.entity_id)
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


def _resolve_predation_defenses(
    engine: SimulationEngine,
    src: EntityRecord,
    dst: EntityRecord,
    src_dna: dict[str, Any],
    io_ops: list[IOOperation],
) -> bool:
    """Resolve toxins, flora refuge, stealth/evasion, and armor vs ferocity; returns True if attack aborted. # [ALIFE-V5-TRAITS]"""
    src_traits = src_dna.get("traits") or {}
    dst_dna = dst.get_dna()
    dst_traits = dst_dna.get("traits") or {}
    toxic_hash = str(dst_dna.get("toxic_hash", ""))
    antitoxin = int(src_traits.get("antitoxin", 0))
    detox = int(src_traits.get("detox_liver", 0))
    if toxic_hash and antitoxin < 2:
        raw_pen = engine.settings.physics.toxic_poison_penalty + int(dst_traits.get("toxin_synthesis", 0)) * 12
        eff_pen = max(10, raw_pen // (3 + detox)) if (antitoxin == 1 or detox >= 1) else raw_pen
        penalty = min(src.energy, eff_pen)
        src.energy -= penalty
        src.disk_dirty = True
        src.last_diet_tag = "TOX"
        engine.ledger.record_poison(penalty)
        engine.cache.mark_entity_dirty(src.entity_id)
        engine.cache.push_fx({"type": "TOXIC_HIT", "tick": engine.tick, "folder_id": src.folder_id, "src_id": src.entity_id, "dst_id": dst.entity_id})
        if src.energy <= 0:
            engine._convert_cell_to_dung(src.entity_id, set(), io_ops, evap_kind="decay")
            return True
        if antitoxin == 0:
            return True

    # Holling Type-III Natural Flora Prey Refuge (countered partially by predator pincer)
    pincer = int(src_traits.get("pincer", 0))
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
        hide_prob = max(0.20, 0.55 - pincer * 0.14)
        if prey_here <= 2 and engine.rng.random() < hide_prob:
            engine.cache.push_fx({"type": "FLORA_HIDE", "tick": engine.tick, "folder_id": src.folder_id, "src_id": src.entity_id, "dst_id": dst.entity_id})
            return True

    # Cognitive & Sensory Arms Race (camouflage, threat_radar, buoyancy vs electro_sense, pack_hunt, ambush, acid_spit)
    pred_vis = int(src_dna.get("vision", 0)) + int(src_traits.get("electro_sense", 0))
    prey_vis = int(dst_dna.get("vision", 0))
    evade_score = int(dst_traits.get("camouflage", 0)) + int(dst_traits.get("threat_radar", 0)) + int(dst_traits.get("buoyancy", 0))
    if (prey_vis >= 2 and prey_vis > pred_vis) or evade_score > int(src_traits.get("electro_sense", 0)) + 1:
        dodge_p = min(0.45, 0.16 + max(0, evade_score - int(src_traits.get("electro_sense", 0))) * 0.06)
        if engine.rng.random() < dodge_p:
            engine.cache.push_fx({"type": "FLORA_HIDE", "tick": engine.tick, "folder_id": src.folder_id, "src_id": src.entity_id, "dst_id": dst.entity_id})
            return True

    acid_eff = max(0, int(src_traits.get("acid_spit", 0)) - int(dst_traits.get("acid_resist", 0)))
    colony_armor = 0
    if int(dst_traits.get("colony_fusion", 0)) >= 1:
        kin_def = sum(
            1 for eid in f_eids
            if eid in engine.cache.entities and engine.cache.entities[eid].ext == "cell"
            and engine.cache.entities[eid].species_hash == dst.species_hash
        )
        if kin_def >= 2:
            colony_armor = 1
    prey_armor = max(0, int(dst_traits.get("armor", 0)) + int(dst_traits.get("bio_shield", 0)) + colony_armor - acid_eff)
    pred_ferocity = int(src_traits.get("ferocity", 0)) + int(src_traits.get("jaw_crush", 0)) + (1 if int(src_traits.get("venom_gland", 0)) >= 2 else 0)
    cur_f = engine.cache.folders.get(src.folder_id)
    if int(src_traits.get("ambush", 0)) >= 1 and cur_f is not None and cur_f.level >= 3:
        pred_ferocity += 1
    if int(src_traits.get("pack_hunt", 0)) >= 1:
        kin_preds = sum(
            1 for eid in f_eids
            if eid in engine.cache.entities and engine.cache.entities[eid].ext == "cell"
            and engine.cache.entities[eid].species_hash == src.species_hash
        )
        if kin_preds >= 2:
            pred_ferocity += 1
    if pred_vis >= 2 and ("HUNT_PREY" in src_dna.get("brain", []) or "IF_NO_FOOD" in src_dna.get("brain", [])):
        pred_ferocity += 1
    if prey_armor > pred_ferocity and dst.energy > 45:
        _resolve_armor_bruise(engine, src, dst)
        return True
    return False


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
    if src is None or dst is None or src.is_dead or dst.is_dead or src.folder_id != dst.folder_id:
        return True
    if dst.ext == "cell":
        if dst.parent_m == src.entity_id or src.parent_m == dst.entity_id:
            return True
        if dst.species_hash and dst.species_hash == src.species_hash:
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

    # Contact with .virx: viral_phage_shield neutralizes phage; otherwise infects predator # [ALIFE-V6-REDQUEEN]
    if dst.ext == "virx":
        src_tr = src_dna.get("traits") or {}
        phage_shield = int(src_tr.get("viral_phage_shield", 0)) + int(src_tr.get("vir_immunity", 0))
        if phage_shield < 2:
            dur = engine.settings.physics.virus_duration_ticks
            if int(src_tr.get("thick_membrane", 0)) >= 1 or phage_shield == 1:
                dur = max(12, dur // 2)
            src.infected_until_tick = engine.tick + dur
            engine.cache.mark_entity_dirty(src.entity_id)
        if dst.energy == 0:
            dst.is_dead = 1
            engine.cache.remove_entity(dst.entity_id)
            io_ops.append(IOOperation(kind="DELETE", folder=dst.rel_path, filename=dst.filename))
        return True

    if dst.ext == "cell" and _resolve_predation_defenses(engine, src, dst, src_dna, io_ops):
        return True

    src.last_diet_tag = dst.subtype or dst.ext.upper()
    engine._apply_digestion_math(src, dst, set(), io_ops)
    return True
