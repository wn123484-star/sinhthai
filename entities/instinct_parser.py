"""Blind sequential instinct compiler with O(1) per-tick sensory cache & evolvable cognitive ops. # [ALIFE-V4-IQ]"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from core.engine import ActionIntent, SimulationEngine
from core.state_db import EntityRecord
from entities.creature import CONDITIONAL_GATES
from environment.climate import ClimateModifiers


@dataclass(slots=True)
class FolderSense:
    ext_energy: dict[str, int] = field(default_factory=dict)
    best_noncell: dict[str, tuple[int, str]] = field(default_factory=dict)
    cell_energy_total: int = 0
    cell_energy_by_sp: dict[str, int] = field(default_factory=dict)
    pred_total: int = 0
    pred_by_sp: dict[str, int] = field(default_factory=dict)
    flora_count: int = 0
    cell_count: int = 0
    pher_food: int = 0
    pher_warn: int = 0
    plsm_id: str = ""
    prey_by_sp: dict[str, tuple[int, str, str]] = field(default_factory=dict)  # sp -> (energy, eid, parent_m)


def _get_sense_map(engine: SimulationEngine) -> dict[str, FolderSense]:
    """Build O(N) per-tick folder sensory summary once per tick so all vision scans are O(1). # [ALIFE-V4-PERF]"""
    if getattr(engine, "_sense_tick", -1) == engine.tick:
        cached = getattr(engine, "_sense_map", None)
        if cached is not None:
            return cached
    smap: dict[str, FolderSense] = {}
    for ent in engine.cache.entities.values():
        if ent.is_dead:
            continue
        fs = smap.get(ent.folder_id)
        if fs is None:
            fs = FolderSense()
            smap[ent.folder_id] = fs
        if ent.ext == "cell":
            fs.cell_count += 1
            e_val = max(20, int(ent.energy))
            fs.cell_energy_total += e_val
            sh = ent.species_hash
            fs.cell_energy_by_sp[sh] = fs.cell_energy_by_sp.get(sh, 0) + e_val
            prev_p = fs.prey_by_sp.get(sh)
            if prev_p is None or e_val > prev_p[0]:
                fs.prey_by_sp[sh] = (e_val, ent.entity_id, ent.parent_m)
            if ent.diet_role == "predator":
                fs.pred_total += 1
                fs.pred_by_sp[sh] = fs.pred_by_sp.get(sh, 0) + 1
        elif ent.ext in ("flor", "myco"):
            fs.flora_count += 1
        elif ent.ext == "pher":
            if ent.subtype == "WARN":
                fs.pher_warn += 1
            else:
                fs.pher_food += 1
        elif ent.ext == "plsm":
            if not fs.plsm_id:
                fs.plsm_id = ent.entity_id
        else:
            key = f".{ent.ext}"
            raw_e = int(ent.energy) + int(ent.trapped_energy)
            fs.ext_energy[key] = fs.ext_energy.get(key, 0) + max(20, raw_e)
            prev_best = fs.best_noncell.get(key)
            if prev_best is None or raw_e > prev_best[0]:
                fs.best_noncell[key] = (raw_e, ent.entity_id)
    setattr(engine, "_sense_tick", engine.tick)
    setattr(engine, "_sense_map", smap)
    return smap


def _plan_eat(
    engine: SimulationEngine,
    ent: EntityRecord,
    step: int,
    max_ap: int,
    exclude_targets: set[str] | None = None,
) -> ActionIntent:
    """Blindly attempt to consume matching digest matter in same folder (kin-aware, no hoarding guard). # [ALIFE-V3-INSTINCT]"""
    dna = ent.get_dna()
    digest = set(dna.get("digest", [".food"]))
    keen = int((dna.get("traits") or {}).get("keen_sense", 0))
    entities = engine.cache.entities
    folder_eids = engine.cache.folder_entities.get(ent.folder_id, ())
    is_pred = ".cell" in digest
    allow_territorial = False
    if is_pred:
        fs = _get_sense_map(engine).get(ent.folder_id)
        if fs is not None:
            same_sp_preds = fs.pred_by_sp.get(ent.species_hash, 0)
            other_cells = fs.cell_count - same_sp_preds
            allow_territorial = same_sp_preds >= 5 and other_cells <= 0

    dst_id = ""
    fs = _get_sense_map(engine).get(ent.folder_id)
    if not is_pred:
        if fs is not None:
            best_v = -1
            for d in digest:
                cand = fs.best_noncell.get(d)
                if cand is not None and (not exclude_targets or cand[1] not in exclude_targets):
                    if cand[0] > best_v:
                        best_v = cand[0]
                        dst_id = cand[1]
            if dst_id:
                if exclude_targets is not None:
                    exclude_targets.add(dst_id)
                return ActionIntent(op="EAT", src_id=ent.entity_id, dst_id=dst_id, ap_step=step, src_max_ap=max_ap)
        if fs is None or not any(d in fs.best_noncell for d in digest):
            return ActionIntent(op="EAT", src_id=ent.entity_id, dst_id="", ap_step=step, src_max_ap=max_ap)

    # O(species_in_cave) fast prey targeting for predators using FolderSense # [ALIFE-V5-PERF]
    if fs is not None and not allow_territorial:
        best_v = -1
        for sh, (pe, peid, p_parent) in fs.prey_by_sp.items():
            if peid == ent.entity_id or (exclude_targets and peid in exclude_targets):
                continue
            if sh and sh == ent.species_hash:
                continue
            if p_parent == ent.entity_id or ent.parent_m == peid:
                continue
            if pe > best_v:
                best_v = pe
                dst_id = peid
        if dst_id:
            if exclude_targets is not None:
                exclude_targets.add(dst_id)
            return ActionIntent(op="EAT", src_id=ent.entity_id, dst_id=dst_id, ap_step=step, src_max_ap=max_ap)
        if len(digest) == 1:
            return ActionIntent(op="EAT", src_id=ent.entity_id, dst_id="", ap_step=step, src_max_ap=max_ap)

    best_score = -1
    for eid in folder_eids:
        if eid == ent.entity_id or (exclude_targets and eid in exclude_targets):
            continue
        other = entities.get(eid)
        if other is None or other.is_dead:
            continue
        if other.ext == "cell":
            if other.parent_m == ent.entity_id or ent.parent_m == other.entity_id:
                continue
            if other.species_hash and other.species_hash == ent.species_hash and not allow_territorial:
                continue
        if f".{other.ext}" in digest:
            if keen <= 0 and not (".cell" in digest and len(digest) > 1):
                dst_id = eid
                break
            score = other.energy + other.trapped_energy + (80 if other.ext == "cell" else 0)
            if score > best_score:
                best_score = score
                dst_id = eid
    if dst_id and exclude_targets is not None:
        exclude_targets.add(dst_id)
    return ActionIntent(op="EAT", src_id=ent.entity_id, dst_id=dst_id, ap_step=step, src_max_ap=max_ap)


def _effective_vision(engine: SimulationEngine, ent: EntityRecord) -> int:
    """Aggregated 320-trait vision boosts (+1 everywhere for vision_all, +1 in L2..L5 for vision_deep). # [ALIFE-V7-TRAITS]"""
    vision = int(ent.get_dna().get("vision", 0))
    prof = ent.get_trait_profile()
    if prof.vision_all > 0:
        vision = min(3, vision + 1)
    if prof.vision_deep > 0:
        cur = engine.cache.folders.get(ent.folder_id)
        if cur is not None and cur.level >= 2:
            vision = min(3, vision + 1)
    return vision


def _plan_follow_pheromone(engine: SimulationEngine, ent: EntityRecord, step: int, max_ap: int) -> ActionIntent:
    """Follow strongest visible _Pxx gradient; equal high neighbors form a natural loop trap. # [ALIFE-T021]"""
    vision = _effective_vision(engine, ent)
    visible = engine.biomes.visible_folders(engine.cache, ent.folder_id, vision)
    cur = engine.cache.folders.get(ent.folder_id)
    cur_p = cur.pheromone if cur else 0
    neighbors = [f for f in visible if f.folder_id != ent.folder_id]
    dst_folder = ""
    if neighbors:
        best = max(neighbors, key=lambda f: f.pheromone)
        if best.pheromone > 0 and best.pheromone >= cur_p:
            dst_folder = best.folder_id
    return ActionIntent(
        op="FOLLOW_PHEROMONE",
        src_id=ent.entity_id,
        dst_id=dst_folder,
        ap_step=step,
        src_max_ap=max_ap,
        meta={"target_folder_id": dst_folder},
    )


def _folder_food_score(smap: dict[str, FolderSense], fid: str, digest: set[str], ent: EntityRecord) -> int:
    fs = smap.get(fid)
    if fs is None:
        return 0
    score = 0
    for d in digest:
        if d == ".cell":
            score += max(0, fs.cell_energy_total - fs.cell_energy_by_sp.get(ent.species_hash, 0))
        else:
            score += fs.ext_energy.get(d, 0)
    if ".food" in digest:
        score += fs.flora_count * 35
    return score


def _folder_predator_count(smap: dict[str, FolderSense], fid: str, ent: EntityRecord) -> int:
    fs = smap.get(fid)
    if fs is None:
        return 0
    return max(0, fs.pred_total - fs.pred_by_sp.get(ent.species_hash, 0))


def _plan_seek_food(engine: SimulationEngine, ent: EntityRecord, step: int, max_ap: int) -> ActionIntent:
    """Use evolved vision (0-3) to navigate toward richest visible digest resource cave (O(1) lookup). # [ALIFE-V4-IQ]"""
    dna = ent.get_dna()
    vision = _effective_vision(engine, ent)
    if vision <= 0:
        return ActionIntent(op="RANDOM_WALK", src_id=ent.entity_id, dst_id="", ap_step=step, src_max_ap=max_ap)
    digest = set(dna.get("digest", [".food"]))
    smap = _get_sense_map(engine)
    visible = engine.biomes.visible_folders(engine.cache, ent.folder_id, vision)
    cur_score = _folder_food_score(smap, ent.folder_id, digest, ent)
    best_fid = ""
    best_val = cur_score
    epi_mem = ent.get_trait_profile().epigenetic_mem > 0
    mem_fid = ent.last_rich_folder_id
    for f in visible:
        if f.folder_id == ent.folder_id:
            continue
        val = _folder_food_score(smap, f.folder_id, digest, ent) - (f.file_count // 4)
        if epi_mem and mem_fid and f.folder_id == mem_fid and val > 0:
            val += 85
        if val > best_val:
            best_val = val
            best_fid = f.folder_id
    # Sighted exploration: never freeze in an empty cave if adjacent caves are also bare! # [ALIFE-V6-VISION]
    if not best_fid and cur_score == 0:
        others = [f for f in visible if f.folder_id != ent.folder_id]
        if others:
            best_fid = engine.rng.choice(others).folder_id
    return ActionIntent(
        op="SEEK_FOOD",
        src_id=ent.entity_id,
        dst_id=best_fid,
        ap_step=step,
        src_max_ap=max_ap,
        meta={"target_folder_id": best_fid},
    )


def _plan_hunt_prey(engine: SimulationEngine, ent: EntityRecord, step: int, max_ap: int) -> ActionIntent:
    """Use evolved vision to stalk densest non-kin prey cave while avoiding predator crowding. # [ALIFE-V4-IQ]"""
    vision = _effective_vision(engine, ent)
    if vision <= 0:
        return ActionIntent(op="RANDOM_WALK", src_id=ent.entity_id, dst_id="", ap_step=step, src_max_ap=max_ap)
    smap = _get_sense_map(engine)
    visible = engine.biomes.visible_folders(engine.cache, ent.folder_id, vision)
    prey_set = {".cell"}

    def _hunt_val(fid: str) -> int:
        prey_s = _folder_food_score(smap, fid, prey_set, ent)
        rivals = _folder_predator_count(smap, fid, ent) if vision >= 2 else 0
        return prey_s - rivals * 120

    best_fid = ""
    best_val = _hunt_val(ent.folder_id)
    for f in visible:
        if f.folder_id == ent.folder_id:
            continue
        val = _hunt_val(f.folder_id)
        if val > best_val:
            best_val = val
            best_fid = f.folder_id
    if not best_fid and _folder_food_score(smap, ent.folder_id, prey_set, ent) == 0:
        others = [f for f in visible if f.folder_id != ent.folder_id]
        if others:
            best_fid = engine.rng.choice(others).folder_id
    return ActionIntent(
        op="HUNT_PREY",
        src_id=ent.entity_id,
        dst_id=best_fid,
        ap_step=step,
        src_max_ap=max_ap,
        meta={"target_folder_id": best_fid},
    )


def _plan_flee_predator(engine: SimulationEngine, ent: EntityRecord, step: int, max_ap: int) -> ActionIntent:
    """Evade predators using vision to escape to safest adjacent cave with flora refuge. # [ALIFE-V4-IQ]"""
    vision = _effective_vision(engine, ent)
    if vision <= 0:
        return ActionIntent(op="RANDOM_WALK", src_id=ent.entity_id, dst_id="", ap_step=step, src_max_ap=max_ap)
    smap = _get_sense_map(engine)
    visible = engine.biomes.visible_folders(engine.cache, ent.folder_id, vision)
    best_fid = ""
    best_safety = -999999
    for f in visible:
        if f.folder_id == ent.folder_id:
            continue
        preds = _folder_predator_count(smap, f.folder_id, ent)
        fs = smap.get(f.folder_id)
        floras = fs.flora_count if fs is not None else 0
        safety = -preds * 200 + floras * 30 - (f.file_count // 10)
        if safety > best_safety:
            best_safety = safety
            best_fid = f.folder_id
    return ActionIntent(
        op="FLEE_PREDATOR",
        src_id=ent.entity_id,
        dst_id=best_fid,
        ap_step=step,
        src_max_ap=max_ap,
        meta={"target_folder_id": best_fid},
    )


def _plan_share_kin(engine: SimulationEngine, ent: EntityRecord, step: int, max_ap: int) -> ActionIntent:
    """Identify hungriest same-species kin in cave for altruistic energy sharing (delta == 0). # [ALIFE-V4-IQ]"""
    dst_id = ""
    lowest_e = ent.energy - 35
    entities = engine.cache.entities
    for eid in engine.cache.folder_entities.get(ent.folder_id, ()):
        if eid == ent.entity_id:
            continue
        other = entities.get(eid)
        if other is not None and not other.is_dead and other.ext == "cell":
            if other.species_hash == ent.species_hash and other.energy < lowest_e:
                lowest_e = other.energy
                dst_id = eid
    return ActionIntent(op="SHARE_KIN", src_id=ent.entity_id, dst_id=dst_id, ap_step=step, src_max_ap=max_ap)


def _plan_tend_flora(engine: SimulationEngine, ent: EntityRecord, step: int, max_ap: int) -> ActionIntent:
    """Locate local .flor/.myco symbiont to cultivate & accelerate fruiting (delta == 0). # [ALIFE-V4-IQ]"""
    dst_id = ""
    entities = engine.cache.entities
    for eid in engine.cache.folder_entities.get(ent.folder_id, ()):
        other = entities.get(eid)
        if other is not None and not other.is_dead and other.ext in ("flor", "myco"):
            dst_id = eid
            break
    return ActionIntent(op="TEND_FLORA", src_id=ent.entity_id, dst_id=dst_id, ap_step=step, src_max_ap=max_ap)


def _plan_simple(op: str, required_slots: int = 1) -> Callable[[SimulationEngine, EntityRecord, int, int], ActionIntent]:
    def _builder(_engine: SimulationEngine, ent: EntityRecord, step: int, max_ap: int) -> ActionIntent:
        return ActionIntent(
            op=op,
            src_id=ent.entity_id,
            dst_id="",
            ap_step=step,
            src_max_ap=max_ap,
            meta={"ap_slots_required": required_slots},
        )
    return _builder


def _cond_hungry(_eng: SimulationEngine, ent: EntityRecord) -> bool:
    return ent.energy < 165


def _cond_ready(_eng: SimulationEngine, ent: EntityRecord) -> bool:
    return ent.energy >= 125


def _cond_danger(eng: SimulationEngine, ent: EntityRecord) -> bool:
    return _folder_predator_count(_get_sense_map(eng), ent.folder_id, ent) > 0


def _cond_no_food(eng: SimulationEngine, ent: EntityRecord) -> bool:
    digest = set(ent.get_dna().get("digest", [".food"]))
    return _folder_food_score(_get_sense_map(eng), ent.folder_id, digest, ent) == 0


def _cond_crowded(eng: SimulationEngine, ent: EntityRecord) -> bool:
    folder = eng.cache.folders.get(ent.folder_id)
    if folder is None:
        return False
    if folder.file_count >= 120:
        return True
    fs = _get_sense_map(eng).get(ent.folder_id)
    return (fs.cell_count if fs is not None else 0) >= 20


def _plan_forage_memory(engine: SimulationEngine, ent: EntityRecord, step: int, max_ap: int) -> ActionIntent:
    """Use epigenetic memory to head back toward last rich foraging cave if visible, else SEEK_FOOD. # [ALIFE-V7-AI]"""
    mem_fid = ent.last_rich_folder_id
    if mem_fid and mem_fid != ent.folder_id and mem_fid in engine.cache.folders:
        vision = max(1, _effective_vision(engine, ent))
        visible_ids = {f.folder_id for f in engine.biomes.visible_folders(engine.cache, ent.folder_id, vision)}
        if mem_fid in visible_ids:
            return ActionIntent(op="SEEK_FOOD", src_id=ent.entity_id, dst_id=mem_fid, ap_step=step, src_max_ap=max_ap, meta={"target_folder_id": mem_fid})
    return _plan_seek_food(engine, ent, step, max_ap)


def _cond_pher_food(eng: SimulationEngine, ent: EntityRecord) -> bool:
    fs = _get_sense_map(eng).get(ent.folder_id)
    return (fs.pher_food if fs is not None else 0) > 0


def _cond_pher_warn(eng: SimulationEngine, ent: EntityRecord) -> bool:
    fs = _get_sense_map(eng).get(ent.folder_id)
    return (fs.pher_warn if fs is not None else 0) > 0


def _cond_injured(_eng: SimulationEngine, ent: EntityRecord) -> bool:
    return ent.energy < 95


def _cond_rich_cave(eng: SimulationEngine, ent: EntityRecord) -> bool:
    digest = set(ent.get_dna().get("digest", [".food"]))
    return _folder_food_score(_get_sense_map(eng), ent.folder_id, digest, ent) >= 400


def _cond_alone(eng: SimulationEngine, ent: EntityRecord) -> bool:
    fs = _get_sense_map(eng).get(ent.folder_id)
    if fs is None:
        return True
    return fs.cell_count <= 2


def _plan_cross_bridge(engine: SimulationEngine, ent: EntityRecord, step: int, max_ap: int) -> ActionIntent:
    """Cross an active Ecotone transitional chamber or Cross-Tier bridge (1 AP with affinity, else 1). # [ALIFE-V8-ECOTONE]"""
    links = engine.cache.get_corridor_neighbors(ent.folder_id)
    dst_fid = ""
    cor_id = ""
    if links:
        smap = _get_sense_map(engine)
        digest = set(ent.get_dna().get("digest", [".food"]))
        best_score = -10**9
        for folder, cor in links:
            sc = _folder_food_score(smap, folder.folder_id, digest, ent) - (folder.file_count // 3)
            if folder.biome == "ECOTONE":
                sc += 45
            if sc > best_score:
                best_score = sc
                dst_fid = folder.folder_id
                cor_id = cor.corridor_id
    return ActionIntent(
        op="CROSS_BRIDGE",
        src_id=ent.entity_id,
        dst_id=dst_fid,
        ap_step=step,
        src_max_ap=max_ap,
        meta={"target_folder_id": dst_fid, "corridor_id": cor_id},
    )


def _plan_absorb_plasmid(engine: SimulationEngine, ent: EntityRecord, step: int, max_ap: int) -> ActionIntent:
    """Target a local .plsm genetic spore for Horizontal Gene Transfer (HGT). # [ALIFE-V8-HGT]"""
    fs = _get_sense_map(engine).get(ent.folder_id)
    dst_id = fs.plsm_id if fs is not None else ""
    return ActionIntent(op="ABSORB_PLASMID", src_id=ent.entity_id, dst_id=dst_id, ap_step=step, src_max_ap=max_ap)


def _cond_bridge(eng: SimulationEngine, ent: EntityRecord) -> bool:
    return bool(eng.cache.get_corridor_neighbors(ent.folder_id))


def _cond_plasmid(eng: SimulationEngine, ent: EntityRecord) -> bool:
    fs = _get_sense_map(eng).get(ent.folder_id)
    return bool(fs is not None and fs.plsm_id)


def _cond_deep(eng: SimulationEngine, ent: EntityRecord) -> bool:
    f = eng.cache.folders.get(ent.folder_id)
    return f is not None and f.level >= 3


CONDITION_DISPATCH: dict[str, Callable[[SimulationEngine, EntityRecord], bool]] = {
    "IF_HUNGRY": _cond_hungry,
    "IF_READY": _cond_ready,
    "IF_DANGER": _cond_danger,
    "IF_NO_FOOD": _cond_no_food,
    "IF_CROWDED": _cond_crowded,
    "IF_PHER_FOOD": _cond_pher_food,
    "IF_PHER_WARN": _cond_pher_warn,
    "IF_INJURED": _cond_injured,
    "IF_RICH_CAVE": _cond_rich_cave,
    "IF_ALONE": _cond_alone,
    "IF_DEEP": _cond_deep,
    "IF_BRIDGE": _cond_bridge,
    "IF_PLASMID": _cond_plasmid,
}

INSTINCT_DISPATCH: dict[str, Callable[[SimulationEngine, EntityRecord, int, int], ActionIntent]] = {
    "EAT": _plan_eat,
    "MOVE_UP": _plan_simple("MOVE_UP", 1),
    "MOVE_DOWN": _plan_simple("MOVE_DOWN", 1),
    "MOVE_SIDE": _plan_simple("MOVE_SIDE", 2),
    "FOLLOW_PHEROMONE": _plan_follow_pheromone,
    "EMIT_PHEROMONE": _plan_simple("EMIT_PHEROMONE", 1),
    "SIGNAL_ALARM": _plan_simple("EMIT_PHEROMONE", 1),
    "REPRODUCE": _plan_simple("REPRODUCE", 1),
    "DIG": _plan_simple("DIG", 1),
    "RANDOM_WALK": _plan_simple("RANDOM_WALK", 1),
    "SEEK_FOOD": _plan_seek_food,
    "FORAGE_MEMORY": _plan_forage_memory,
    "HUNT_PREY": _plan_hunt_prey,
    "FLEE_PREDATOR": _plan_flee_predator,
    "SHARE_KIN": _plan_share_kin,
    "TEND_FLORA": _plan_tend_flora,
    "CROSS_BRIDGE": _plan_cross_bridge,
    "ABSORB_PLASMID": _plan_absorb_plasmid,
}


def parse_creature_instincts(
    engine: SimulationEngine,
    ent: EntityRecord,
    _climate: ClimateModifiers,
) -> list[ActionIntent]:
    """Read brain tokens sequentially up to max_ap; only evolved IF_* gates branch, 0 hardcoded safety. # [ALIFE-V4-IQ]"""
    dna = ent.get_dna()
    brain = list(dna.get("brain", ["EAT", "RANDOM_WALK"]))
    if not brain:
        brain = ["RANDOM_WALK"]
    max_ap = max(1, min(5, int(dna.get("max_ap", 1))))
    cursor = int(getattr(ent, "_brain_cursor", 0))
    n_tok = len(brain)

    intents: list[ActionIntent] = []
    exclude_targets: set[str] = set()
    slots_left = max_ap
    step_idx = 0
    guard = 0
    while slots_left > 0 and step_idx < max_ap and guard < max_ap * 3:
        guard += 1
        token = brain[cursor % n_tok]
        cursor += 1
        if token in CONDITIONAL_GATES:
            pred = CONDITION_DISPATCH[token]
            if not pred(engine, ent):
                cursor += 1
            continue
        if token == "REST":
            break
        step_idx += 1
        if token == "EAT":
            intent = _plan_eat(engine, ent, step_idx, max_ap, exclude_targets)
        else:
            handler = INSTINCT_DISPATCH.get(token, INSTINCT_DISPATCH["RANDOM_WALK"])
            intent = handler(engine, ent, step_idx, max_ap)
        req = int(intent.meta.get("ap_slots_required", 1))
        if req > slots_left:
            intent.meta["insufficient_ap"] = True
            intents.append(intent)
            break
        slots_left -= req
        intents.append(intent)

    setattr(ent, "_brain_cursor", cursor % n_tok)
    return intents
