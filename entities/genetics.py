"""Key-level 50/50 DNA crossover, species_hash mating, and 1-5% background mutation. # [ALIFE-T023]"""

from __future__ import annotations

import random
import string
from typing import Any

from core.engine import IOOperation, SimulationEngine
from core.state_db import EntityRecord, FolderRecord
from core.validator import INERT_SEED_EXTENSIONS
from core.warden import CapacityDeniedError
from entities.base_matter import make_matter_record
from entities.creature import VALID_BRAIN_OPS, compute_dynamic_bmr, create_cell_record, normalize_digest


def _random_4char_ext(rng: random.Random) -> str:
    if rng.random() < 0.7:
        return "." + rng.choice(tuple(INERT_SEED_EXTENSIONS))
    return "." + "".join(rng.choice(string.ascii_lowercase) for _ in range(4))


def find_compatible_mate(engine: SimulationEngine, mother: EntityRecord) -> EntityRecord | None:
    """Fast mate lookup via species_hash on RAM/SQLite cache in the same folder. # [ALIFE-T023]"""
    entities = engine.cache.entities
    for eid in engine.cache.folder_entities.get(mother.folder_id, ()):
        if eid == mother.entity_id:
            continue
        peer = entities.get(eid)
        if peer is None or peer.is_dead or peer.ext != "cell":
            continue
        if peer.species_hash == mother.species_hash:
            return peer
    return None


def crossover_dna(dna_m: dict[str, Any], dna_f: dict[str, Any] | None, rng: random.Random) -> dict[str, Any]:
    """Key-level 50/50 trait inheritance preserving valid JSON schema. # [ALIFE-T023]"""
    if dna_f is None:
        return {
            "vision": int(dna_m.get("vision", 1)),
            "max_ap": int(dna_m.get("max_ap", 2)),
            "digest": list(dna_m.get("digest", [".food"])),
            "efficiency_pct": int(dna_m.get("efficiency_pct", 55)),
            "brain": list(dna_m.get("brain", ["EAT", "RANDOM_WALK"])),
            "toxic_hash": str(dna_m.get("toxic_hash", "")),
        }
    child: dict[str, Any] = {}
    for key in ("vision", "max_ap", "digest", "efficiency_pct", "brain", "toxic_hash"):
        src = dna_m if rng.random() < 0.5 else dna_f
        val = src.get(key)
        child[key] = list(val) if isinstance(val, list) else val
    return child


def mutate_dna(dna: dict[str, Any], rng: random.Random, rate_pct: int = 4) -> tuple[dict[str, Any], str | None]:
    """Apply 1-5% background mutation (Value Shift, Array Shuffle, digest/toxin/waste). # [ALIFE-T023]"""
    p = max(1, min(100, int(rate_pct))) / 100.0
    out = {
        "vision": int(dna.get("vision", 1)),
        "max_ap": int(dna.get("max_ap", 2)),
        "digest": normalize_digest(list(dna.get("digest", [".food"]))),
        "efficiency_pct": int(dna.get("efficiency_pct", 55)),
        "brain": list(dna.get("brain", ["EAT", "RANDOM_WALK"])),
        "toxic_hash": str(dna.get("toxic_hash", "")),
    }
    shed_waste_ext: str | None = None

    if rng.random() < p:
        out["vision"] = max(0, min(3, out["vision"] + rng.choice((-1, 1))))
    if rng.random() < p:
        out["max_ap"] = max(1, min(5, out["max_ap"] + rng.choice((-1, 1))))
    if rng.random() < p:
        out["efficiency_pct"] = max(10, min(80, out["efficiency_pct"] + rng.choice((-5, 5))))

    if rng.random() < p:
        brain = out["brain"]
        roll = rng.random()
        if roll < 0.34 and len(brain) >= 2:
            i, j = rng.sample(range(len(brain)), 2)
            brain[i], brain[j] = brain[j], brain[i]
        elif roll < 0.67 and len(brain) < 10:
            brain.insert(rng.randint(0, len(brain)), rng.choice(VALID_BRAIN_OPS))
        elif len(brain) > 1:
            brain.pop(rng.randrange(len(brain)))
        else:
            brain[0] = rng.choice(VALID_BRAIN_OPS)

    if rng.random() < p:
        roll = rng.random()
        if roll < 0.45:
            cand = rng.choice([".cell", ".dung", ".food", _random_4char_ext(rng)])
            if cand not in out["digest"] and len(out["digest"]) < 5:
                out["digest"].append(cand)
        elif roll < 0.75:
            cand = _random_4char_ext(rng)
            if cand not in out["digest"] and len(out["digest"]) < 5:
                out["digest"].append(cand)
        elif len(out["digest"]) > 1:
            out["digest"].pop(rng.randrange(len(out["digest"])))

    if rng.random() < (p * 0.6):
        out["toxic_hash"] = "" if out["toxic_hash"] and rng.random() < 0.4 else f"TOX_{rng.randrange(0xFFFF):04X}"

    if rng.random() < p:
        shed_waste_ext = _random_4char_ext(rng).lstrip(".")

    out["digest"] = normalize_digest(out["digest"])
    return out, shed_waste_ext


def handle_reproduction(
    engine: SimulationEngine,
    intent: Any,
    io_ops: list[IOOperation],
) -> bool:
    """Execute activation-energy gated division with crossover, mutation, and waste shedding. # [ALIFE-T023]"""
    if len(engine.cache.entities) >= engine.settings.max_files:
        return True
    mother = engine.cache.entities.get(intent.src_id)
    if mother is None or mother.is_dead:
        return True
    folder = engine.cache.folders.get(mother.folder_id)
    if folder is None:
        return True

    phys = engine.settings.physics
    mate = find_compatible_mate(engine, mother)
    raw_child_dna = crossover_dna(mother.get_dna(), mate.get_dna() if mate else None, engine.rng)
    mut_rate = getattr(engine, "live_mutation_rate_pct", None)
    eff_mut = int(mut_rate) if mut_rate is not None else phys.mutation_rate_pct
    child_dna, shed_ext = mutate_dna(raw_child_dna, engine.rng, eff_mut)

    child_bmr = compute_dynamic_bmr(child_dna, phys.base_bmr)
    child_energy = (mother.energy * phys.reproduce_share_pct) // 100
    if child_energy < phys.reproduce_survival_ticks * child_bmr:
        return True  # Failed activation energy: AP was spent, no child created

    pioneer = engine._is_pioneer_for_folder(child_dna, folder)
    try:
        engine.warden.check_folder_entry(folder.rel_path, folder.file_count, engine.tick, is_pioneer_scavenger=pioneer)
    except CapacityDeniedError:
        return True

    engine._queue_seq += 1
    mother.energy -= child_energy
    mother.disk_dirty = True
    engine.cache.mark_entity_dirty(mother.entity_id)

    parent_f = mate.entity_id if mate is not None else mother.entity_id
    gen = max(mother.generation, mate.generation if mate else mother.generation) + 1
    child_rec, raw = create_cell_record(
        engine.cache,
        folder,
        dna=child_dna,
        energy=child_energy,
        tick=engine.tick,
        physics=phys,
        rng=engine.rng,
        parent_m=mother.entity_id,
        parent_f=parent_f,
        generation=gen,
        queue_index=engine._queue_seq,
        pos_x=max(0.1, min(0.9, mother.pos_x + engine.rng.uniform(-0.06, 0.06))),
        pos_y=max(0.1, min(0.9, mother.pos_y + engine.rng.uniform(-0.06, 0.06))),
    )
    engine.cache.upsert_entity(child_rec)
    engine.cache.push_fx({"type": "SPLIT", "tick": engine.tick, "folder_id": folder.folder_id, "src_id": mother.entity_id, "child_id": child_rec.entity_id})
    io_ops.append(IOOperation(kind="WRITE", folder=folder.rel_path, filename=child_rec.filename, data=raw, enforce_capacity=False))

    if shed_ext and len(engine.cache.entities) < engine.settings.max_files:
        _try_shed_inert_waste(engine, folder, mother.entity_id, shed_ext, io_ops)
    return True


def _try_shed_inert_waste(
    engine: SimulationEngine,
    folder: FolderRecord,
    source_id: str,
    waste_ext: str,
    io_ops: list[IOOperation],
) -> None:
    try:
        engine.warden.check_folder_entry(folder.rel_path, folder.file_count, engine.tick)
    except CapacityDeniedError:
        return
    waste_rec, waste_raw = make_matter_record(
        engine.cache,
        folder,
        ext=waste_ext,
        energy=0,
        trapped_energy=0,
        tick=engine.tick,
        physics=engine.settings.physics,
        rng=engine.rng,
        source_id=source_id,
    )
    engine.cache.upsert_entity(waste_rec)
    io_ops.append(IOOperation(kind="WRITE", folder=folder.rel_path, filename=waste_rec.filename, data=waste_raw, enforce_capacity=False))
