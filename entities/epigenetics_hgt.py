"""Horizontal Gene Transfer (HGT) via .plsm Genetic Plasmids & Adaptive DNA Exchange (strict delta == 0). # [ALIFE-V8-HGT]"""

from __future__ import annotations

import json
import random
from typing import Any

from core.engine import IOOperation, SimulationEngine
from core.state_db import EntityRecord, FolderRecord
from core.validator import fast_dumps, sign_payload
from core.warden import CapacityDeniedError
from entities.base_matter import make_matter_record
from entities.creature import (
    CONDITIONAL_GATES,
    SMART_ACTION_OPS,
    TRAIT_LIMITS,
    compute_dynamic_bmr,
    compute_species_hash,
    derive_evo_tag,
    normalize_pathway,
    normalize_ploidy,
    normalize_reg_switches,
    normalize_traits,
)
from entities.traits_catalog import (
    METABOLIC_PATHWAYS,
    REGULATORY_CONDITIONS,
    REGULATORY_RESPONSES,
    TRAIT_SPECS,
)


MAX_WORLD_PLASMIDS = 120


def _extract_plasmid_payload(dna: dict[str, Any], rng: random.Random, source_species: str) -> dict[str, Any]:
    """Pack 1-3 adaptive traits + optional GRN switch/pathway/motif from donor genome. # [ALIFE-V8-HGT]"""
    traits = normalize_traits(dna.get("traits"))
    keys = list(traits.keys())
    rng.shuffle(keys)
    picked = {k: traits[k] for k in keys[:3]}
    if not picked:
        t = rng.choice(TRAIT_SPECS).key
        picked = {t: 1}
    brain = [str(op) for op in dna.get("brain", [])]
    motif: list[str] = []
    for i in range(len(brain) - 1):
        if brain[i] in CONDITIONAL_GATES and brain[i + 1] in SMART_ACTION_OPS:
            motif = [brain[i], brain[i + 1]]
            break
    reg = normalize_reg_switches(dna.get("reg_switches"))
    reg_pick = dict(list(reg.items())[:1]) if reg else {}
    return {
        "traits": picked,
        "pathway": normalize_pathway(dna.get("pathway")),
        "reg_switches": reg_pick,
        "motif": motif,
        "source_species": source_species,
    }


def try_crystallize_plasmid(
    engine: SimulationEngine,
    donor: EntityRecord,
    folder: FolderRecord,
    energy_slice: int,
    io_ops: list[IOOperation],
) -> int:
    """Crystallize a .plsm gene-archive spore using strictly transferred donor energy (delta == 0). # [ALIFE-V8-HGT]"""
    if not engine.runtime_controls.hgt_enabled:
        return 0
    if energy_slice < 12 or len(engine.cache.plsm_ids) >= MAX_WORLD_PLASMIDS:
        return 0
    if len(engine.cache.entities) >= engine.settings.max_files - 10:
        return 0
    try:
        engine.warden.check_folder_entry(folder.rel_path, folder.file_count, engine.tick)
    except CapacityDeniedError:
        return 0

    dna = donor.get_dna()
    plsm_data = _extract_plasmid_payload(dna, engine.rng, donor.species_hash)
    rec, raw = make_matter_record(
        engine.cache,
        folder,
        ext="plsm",
        energy=int(energy_slice),
        tick=engine.tick,
        physics=engine.settings.physics,
        rng=engine.rng,
        source_id=donor.entity_id,
        subtype="PLSM",
        pos_x=donor.pos_x,
        pos_y=donor.pos_y,
    )
    rec.species_hash = donor.species_hash
    rec.dna_json = fast_dumps(plsm_data).decode("utf-8")
    rec.dna_cache = plsm_data
    engine.cache.upsert_entity(rec)
    io_ops.append(IOOperation(kind="WRITE", folder=folder.rel_path, filename=rec.filename, data=raw, enforce_capacity=False))
    return int(energy_slice)


def resolve_absorb_plasmid(
    engine: SimulationEngine,
    cell: EntityRecord,
    plsm_id: str,
    io_ops: list[IOOperation],
) -> bool:
    """Absorb .plsm via pure-integer 70-30 energy conservation & integrate novel HGT genes (delta == 0). # [ALIFE-V8-HGT]"""
    plsm = engine.cache.entities.get(plsm_id)
    if plsm is None or plsm.is_dead or plsm.ext != "plsm" or plsm.folder_id != cell.folder_id:
        return False

    plsm.is_dead = 1
    engine.cache.remove_entity(plsm.entity_id)
    io_ops.append(IOOperation(kind="DELETE", folder=plsm.rel_path, filename=plsm.filename))

    raw_e = max(0, int(plsm.energy) + int(plsm.trapped_energy))
    phys = engine.settings.physics
    gained = (raw_e * phys.absorption_cap_pct) // 100
    loss = raw_e - gained
    dna = dict(cell.get_dna())
    prof = cell.get_trait_profile()
    from entities.traits_catalog import compute_max_energy_cap

    max_cap = compute_max_energy_cap(phys.max_cell_energy, dna.get("traits") or {}, profile=prof)
    new_e = min(max_cap, cell.energy + gained)
    actual_gain = new_e - cell.energy
    overflow = gained - actual_gain
    cell.energy = new_e
    engine.ledger.record_digest_loss(loss)
    engine.ledger.record_overflow_loss(overflow)

    # Integrate horizontal genes safely
    try:
        pdata = plsm.dna_cache if isinstance(plsm.dna_cache, dict) else (json.loads(plsm.dna_json) if plsm.dna_json else {})
    except ValueError:
        pdata = {}

    traits = normalize_traits(dna.get("traits"))
    ploidy = normalize_ploidy(dna.get("ploidy", 1))
    max_slots = 24 + (ploidy - 1) * 8
    take_limit = 3 if prof.hgt_affinity >= 2 else 2
    added_traits: list[str] = []
    for tk, tv in (pdata.get("traits") or {}).items():
        if len(added_traits) >= take_limit:
            break
        max_lvl = TRAIT_LIMITS.get(tk)
        if max_lvl is None:
            continue
        cur = traits.get(tk, 0)
        if cur == 0 and len(traits) >= max_slots:
            continue
        new_lvl = min(max_lvl, max(cur, int(tv or 1)))
        if new_lvl > cur:
            traits[tk] = new_lvl
            added_traits.append(tk)
            engine.cache.discovered_traits.add(tk)

    if traits:
        dna["traits"] = traits
    if not dna.get("pathway") and pdata.get("pathway"):
        pw = normalize_pathway(pdata["pathway"])
        if pw:
            dna["pathway"] = pw
    reg = normalize_reg_switches(dna.get("reg_switches"))
    for rk, rv in (pdata.get("reg_switches") or {}).items():
        if rk not in reg and len(reg) < 4:
            reg[rk] = rv
    if reg:
        dna["reg_switches"] = reg
    motif = pdata.get("motif") or []
    brain = list(dna.get("brain", ["EAT", "RANDOM_WALK"]))
    if len(motif) == 2 and len(brain) <= 26 and motif[0] not in brain:
        brain.extend(motif)
        dna["brain"] = brain

    old_sh = cell.species_hash
    new_sh = compute_species_hash(dna)
    cell.species_hash = new_sh
    cell.subtype = derive_evo_tag(dna)
    cell.bmr = compute_dynamic_bmr(dna, phys.base_bmr)
    cell.set_dna(dna)
    if old_sh and new_sh != old_sh and new_sh not in engine.cache.species_parent_links:
        engine.cache.species_parent_links[new_sh] = old_sh
    engine.cache.mark_entity_dirty(cell.entity_id)
    engine.cache.hgt_transfers_total += 1
    engine.cache.push_fx({
        "type": "HGT_TRANSFER",
        "tick": engine.tick,
        "folder_id": cell.folder_id,
        "src_id": cell.entity_id,
        "traits": added_traits,
    })
    return True


def spawn_plasmid_wave(engine: SimulationEngine, count: int = 12) -> int:
    """Seed diverse .plsm genetic spores into Ecotone & Myco caves via God Command (delta == 0). # [ALIFE-V8-HGT]"""
    folders = list(engine.cache.folders.values())
    if not folders:
        return 0
    preferred = [f for f in folders if f.biome == "ECOTONE"] or folders
    spawned = 0
    for i in range(max(1, min(40, int(count)))):
        if len(engine.cache.entities) >= engine.settings.max_files - 10:
            break
        folder = preferred[i % len(preferred)] if i % 2 == 0 else engine.rng.choice(folders)
        try:
            engine.warden.check_folder_entry(folder.rel_path, folder.file_count, engine.tick)
        except CapacityDeniedError:
            continue
        t1 = engine.rng.choice(TRAIT_SPECS).key
        t2 = engine.rng.choice(TRAIT_SPECS).key
        pdata = {
            "traits": {t1: 1, t2: 1},
            "pathway": engine.rng.choice(METABOLIC_PATHWAYS),
            "reg_switches": {engine.rng.choice(REGULATORY_CONDITIONS): engine.rng.choice(REGULATORY_RESPONSES)},
            "motif": ["IF_BRIDGE", "CROSS_BRIDGE"] if i % 2 == 0 else ["IF_PLASMID", "ABSORB_PLASMID"],
            "source_species": "COSMIC_PLASMID",
        }
        energy = 24
        rec, raw = make_matter_record(
            engine.cache,
            folder,
            ext="plsm",
            energy=energy,
            tick=engine.tick,
            physics=engine.settings.physics,
            rng=engine.rng,
            source_id="PLASMID_WAVE",
            subtype="PLSM",
        )
        rec.dna_json = fast_dumps(pdata).decode("utf-8")
        rec.dna_cache = pdata
        engine.cache.upsert_entity(rec)
        engine.ledger.record_spawn(energy)
        engine.warden.write_file(folder.rel_path, rec.filename, raw, enforce_capacity=False)
        spawned += 1
    return spawned
