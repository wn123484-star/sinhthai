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
                sp = cell.get_trait_profile()
                imm = min(3, sp.vir_shield)
                thick = min(3, sp.thick_mem)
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
    dp = prey.get_trait_profile()
    regen = min(3, dp.regen)
    pct = max(18, 35 - regen * 6)
    bruise = max(10, (prey.energy * pct) // 100)
    bruise = min(prey.energy - 4, bruise)
    if bruise <= 0:
        return
    # Spines counter-damage: thorny prey reflects integer recoil onto attacker (delta == 0!) # [ALIFE-V7-TRAITS]
    spines = min(4, dp.spines)
    if spines > 0 and predator.energy > 12:
        recoil = min(predator.energy - 5, spines * 7)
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
    """Resolve toxins, flora refuge, stealth/evasion, and armor vs ferocity via O(1) 320-trait profiles. # [ALIFE-V7-TRAITS]"""
    sp = src.get_trait_profile()
    dp = dst.get_trait_profile()
    dst_dna = dst.get_dna()
    toxic_hash = str(dst_dna.get("toxic_hash", ""))
    antitoxin = min(3, sp.antitoxin)
    detox = min(3, sp.detox)
    if toxic_hash and antitoxin < 2:
        raw_pen = engine.settings.physics.toxic_poison_penalty + min(4, dp.toxin_power) * 10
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

    pincer = min(3, sp.pincer)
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
        hide_prob = max(0.18, 0.55 - pincer * 0.12)
        if prey_here <= 2 and engine.rng.random() < hide_prob:
            engine.cache.push_fx({"type": "FLORA_HIDE", "tick": engine.tick, "folder_id": src.folder_id, "src_id": src.entity_id, "dst_id": dst.entity_id})
            return True

    pred_vis = int(src_dna.get("vision", 0)) + min(3, sp.electro_sense)
    prey_vis = int(dst_dna.get("vision", 0))
    evade_score = min(6, dp.evasion)
    if (prey_vis >= 2 and prey_vis > pred_vis) or evade_score > min(4, sp.electro_sense) + 1:
        dodge_p = min(0.45, 0.16 + max(0, evade_score - min(4, sp.electro_sense)) * 0.05)
        if engine.rng.random() < dodge_p:
            engine.cache.push_fx({"type": "FLORA_HIDE", "tick": engine.tick, "folder_id": src.folder_id, "src_id": src.entity_id, "dst_id": dst.entity_id})
            return True

    acid_eff = max(0, min(4, sp.armor_pierce) - min(3, dp.acid_resist))
    colony_armor = 0
    if dp.colony_fusion > 0:
        kin_def = sum(
            1 for eid in f_eids
            if eid in engine.cache.entities and engine.cache.entities[eid].ext == "cell"
            and engine.cache.entities[eid].species_hash == dst.species_hash
        )
        if kin_def >= 2:
            colony_armor = 1
    prey_armor = max(0, min(6, dp.armor) + colony_armor - acid_eff)
    pred_ferocity = min(6, sp.ferocity) + (1 if sp.armor_pierce >= 2 else 0)
    cur_f = engine.cache.folders.get(src.folder_id)
    if sp.ambush > 0 and cur_f is not None and cur_f.level >= 3:
        pred_ferocity += 1
    if sp.pack_hunt > 0:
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

    # Contact with .virx: aggregated vir_shield neutralizes phage; thick_mem halves duration # [ALIFE-V7-TRAITS]
    if dst.ext == "virx":
        sp = src.get_trait_profile()
        if sp.vir_shield < 2:
            dur = engine.settings.physics.virus_duration_ticks
            if sp.thick_mem >= 1 or sp.vir_shield == 1:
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
    # Passive HGT encounter when complex/ecotone cells forage beside a free .plsm spore (delta == 0) # [ALIFE-V8-HGT]
    if engine.runtime_controls.hgt_enabled and not src.is_dead and engine.cache.plsm_ids:
        if src.get_trait_profile().hgt_affinity > 0 or (engine.cache.folders.get(src.folder_id) and engine.cache.folders[src.folder_id].biome == "ECOTONE"):
            for eid in list(engine.cache.folder_entities.get(src.folder_id, ())):
                cand = engine.cache.entities.get(eid)
                if cand is not None and not cand.is_dead and cand.ext == "plsm":
                    from entities.epigenetics_hgt import resolve_absorb_plasmid
                    resolve_absorb_plasmid(engine, src, eid, io_ops)
                    break
    return True
