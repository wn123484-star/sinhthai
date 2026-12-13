"""Key-level 50/50 DNA crossover, closed-loop substrate mutation & emergent traits. # [ALIFE-V3-GENETICS]"""

from __future__ import annotations

import random
from typing import Any

from core.engine import IOOperation, SimulationEngine
from core.state_db import EntityRecord, FolderRecord
from core.validator import BIOME_SUBSTRATE_EXT, INERT_SEED_EXTENSIONS
from core.warden import CapacityDeniedError
from entities.base_matter import make_matter_record
from entities.creature import (
    TRAIT_LIMITS,
    VALID_BRAIN_OPS,
    compute_dynamic_bmr,
    create_cell_record,
    normalize_digest,
    normalize_traits,
)


def _pick_evolvable_ext(rng: random.Random, available_exts: tuple[str, ...] | None = None) -> str:
    """Select an active world matter extension so digest mutations NEVER hit orphan dead ends. # [ALIFE-V3-GENETICS]"""
    if available_exts and rng.random() < 0.72:
        return "." + rng.choice(available_exts)
    return "." + rng.choice(tuple(sorted(INERT_SEED_EXTENSIONS)))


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
    """Key-level 50/50 trait inheritance including emergent traits dictionary. # [ALIFE-V3-GENETICS]"""
    tm = normalize_traits(dna_m.get("traits"))
    if dna_f is None:
        out = {
            "vision": int(dna_m.get("vision", 1)),
            "max_ap": int(dna_m.get("max_ap", 2)),
            "digest": list(dna_m.get("digest", [".food"])),
            "efficiency_pct": int(dna_m.get("efficiency_pct", 55)),
            "brain": list(dna_m.get("brain", ["EAT", "RANDOM_WALK"])),
            "toxic_hash": str(dna_m.get("toxic_hash", "")),
        }
        if tm:
            out["traits"] = dict(tm)
        return out

    child: dict[str, Any] = {}
    for key in ("vision", "max_ap", "digest", "efficiency_pct", "brain", "toxic_hash"):
        src = dna_m if rng.random() < 0.5 else dna_f
        val = src.get(key)
        child[key] = list(val) if isinstance(val, list) else val

    tf = normalize_traits(dna_f.get("traits"))
    merged_traits: dict[str, int] = {}
    for tkey in TRAIT_LIMITS:
        chosen = tm.get(tkey, 0) if rng.random() < 0.5 else tf.get(tkey, 0)
        if chosen > 0:
            merged_traits[tkey] = chosen
    if merged_traits:
        child["traits"] = merged_traits
    return child


def _mutate_emergent_traits(
    traits: dict[str, int],
    digest: list[str],
    rng: random.Random,
    p: float,
    diet_catalyst: str,
    folder_biome: str,
) -> dict[str, int]:
    """Evolve or prune emergent traits catalyzed by food subtypes, substrates & biome. # [ALIFE-V3-GENETICS]"""
    out = dict(traits)
    if rng.random() >= (p * 1.15):
        return normalize_traits(out)

    exts = {d.lstrip(".") for d in digest}
    cat = (diet_catalyst or "").upper()
    weighted: list[str] = list(TRAIT_LIMITS.keys())
    if "cell" in exts or cat == "CELL":
        weighted.extend(("ferocity", "ferocity", "antitoxin", "keen_sense"))
    if cat in ("CRYS", "BONE", "MINR") or folder_biome in ("HANG", "SAMAC"):
        weighted.extend(("armor", "armor", "chemosynthesis", "burrow", "burrow"))
    if cat in ("SPOR", "TOXN", "TOX") or folder_biome == "TUYET":
        weighted.extend(("antitoxin", "antitoxin", "cold_resist", "cold_resist"))
    if cat in ("ALGA", "NECT", "MYCO") or folder_biome in ("BIEN", "RUNG", "DAM"):
        weighted.extend(("keen_sense", "armor", "photosym", "photosym"))
    if "dung" in exts or (exts & set(INERT_SEED_EXTENSIONS)):
        weighted.extend(("chemosynthesis", "chemosynthesis", "antitoxin"))

    chosen = rng.choice(weighted)
    cur = out.get(chosen, 0)
    delta = 1 if (cur == 0 or rng.random() < 0.62) else -1
    new_val = max(0, min(TRAIT_LIMITS[chosen], cur + delta))
    if new_val > 0:
        out[chosen] = new_val
    else:
        out.pop(chosen, None)
    return normalize_traits(out)


def mutate_dna(
    dna: dict[str, Any],
    rng: random.Random,
    rate_pct: int = 4,
    *,
    available_exts: tuple[str, ...] | None = None,
    diet_catalyst: str = "",
    folder_biome: str = "",
) -> tuple[dict[str, Any], str | None]:
    """Apply background + substrate-catalyzed mutation without dead-end extensions. # [ALIFE-V3-GENETICS]"""
    p = max(1, min(100, int(rate_pct))) / 100.0
    cat = (diet_catalyst or "").upper()
    out: dict[str, Any] = {
        "vision": int(dna.get("vision", 1)),
        "max_ap": int(dna.get("max_ap", 2)),
        "digest": normalize_digest(list(dna.get("digest", [".food"]))),
        "efficiency_pct": int(dna.get("efficiency_pct", 55)),
        "brain": list(dna.get("brain", ["EAT", "RANDOM_WALK"])),
        "toxic_hash": str(dna.get("toxic_hash", "")),
    }
    traits = normalize_traits(dna.get("traits"))
    shed_waste_ext: str | None = None

    if rng.random() < (p * (1.5 if cat in ("ALGA", "MYCO") else 1.15)):
        delta_v = 1 if (out["vision"] < 2 and rng.random() < 0.65) else rng.choice((-1, 1))
        out["vision"] = max(0, min(3, out["vision"] + delta_v))
    if rng.random() < (p * (1.3 if cat == "ALGA" else 1.0)):
        out["max_ap"] = max(1, min(5, out["max_ap"] + rng.choice((-1, 1))))
    if rng.random() < (p * (1.4 if cat in ("NECT", "BIOF", "MINR") else 1.0)):
        out["efficiency_pct"] = max(10, min(80, out["efficiency_pct"] + rng.choice((-5, 5))))

    if rng.random() < (p * 1.45):
        brain = out["brain"]
        roll = rng.random()
        motifs = (
            ("IF_NO_FOOD", "SEEK_FOOD"),
            ("IF_DANGER", "FLEE_PREDATOR"),
            ("IF_READY", "REPRODUCE"),
            ("IF_HUNGRY", "EAT"),
            ("IF_HUNGRY", "SEEK_FOOD"),
            ("IF_CROWDED", "DIG"),
            ("IF_READY", "SHARE_KIN"),
            ("TEND_FLORA", "EAT"),
            ("EAT", "REST"),
            ("IF_NO_FOOD", "HUNT_PREY"),
        )
        if roll < 0.24 and len(brain) >= 2:
            i, j = rng.sample(range(len(brain)), 2)
            brain[i], brain[j] = brain[j], brain[i]
        elif roll < 0.60 and len(brain) <= 16:
            # Transposition of functional sensory-action motif (natural neural complexity growth!)
            pair = rng.choice(motifs)
            pos = rng.randint(0, len(brain))
            brain[pos:pos] = list(pair)
        elif roll < 0.80 and len(brain) < 18:
            op = "DIG" if (cat in ("CRYS", "MINR") and rng.random() < 0.35) else rng.choice(VALID_BRAIN_OPS)
            brain.insert(rng.randint(0, len(brain)), op)
        elif len(brain) > 2:
            brain.pop(rng.randrange(len(brain)))
        else:
            brain[0] = rng.choice(VALID_BRAIN_OPS)

    if rng.random() < p:
        roll = rng.random()
        if ".cell" in out["digest"] and len(out["digest"]) == 1:
            if roll < 0.14:
                out["digest"] = [".food"]
        elif roll < 0.18:
            out["digest"] = [".cell"]
        elif roll < 0.34:
            out["digest"] = [".dung"]
        elif roll < 0.56:
            out["digest"] = [".food"]
        elif roll < 0.84:
            cand = _pick_evolvable_ext(rng, available_exts)
            if ".food" in out["digest"] or ".cell" in out["digest"]:
                out["digest"] = sorted({cand, ".dfhd", ".alga", ".crys", ".bone", ".toxn"})
            elif cand not in out["digest"] and len(out["digest"]) < 7:
                out["digest"].append(cand)
        elif len(out["digest"]) > 1:
            out["digest"].pop(rng.randrange(len(out["digest"])))

    if rng.random() < (p * 0.55):
        out["toxic_hash"] = "" if out["toxic_hash"] and rng.random() < 0.45 else f"TOX_{rng.randrange(0xFFFF):04X}"

    evolved_traits = _mutate_emergent_traits(traits, out["digest"], rng, p, cat, folder_biome)
    if evolved_traits:
        out["traits"] = evolved_traits

    if rng.random() < p:
        biome_ext = BIOME_SUBSTRATE_EXT.get(folder_biome, "")
        shed_waste_ext = biome_ext if (biome_ext and rng.random() < 0.5) else _pick_evolvable_ext(rng, available_exts).lstrip(".")

    out["digest"] = normalize_digest(out["digest"])
    return out, shed_waste_ext


def handle_reproduction(
    engine: SimulationEngine,
    intent: Any,
    io_ops: list[IOOperation],
) -> bool:
    """Execute activation-energy gated division with crossover, mutation, and rich waste shedding. # [ALIFE-V3-GENETICS]"""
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
    world_inert_exts = tuple({
        engine.cache.entities[eid].ext
        for eid in list(engine.cache.inert_ids)[:64]
        if eid in engine.cache.entities
    }) or None
    child_dna, shed_ext = mutate_dna(
        raw_child_dna,
        engine.rng,
        eff_mut,
        available_exts=world_inert_exts,
        diet_catalyst=mother.last_diet_tag,
        folder_biome=folder.biome,
    )

    child_bmr = compute_dynamic_bmr(child_dna, phys.base_bmr)
    child_energy = (mother.energy * phys.reproduce_share_pct) // 100
    is_predator = ".cell" in child_dna.get("digest", []) or ".cell" in mother.get_dna().get("digest", [])
    if is_predator:
        if mother.energy < 160:
            return True
        preds_here = sum(
            1 for eid in engine.cache.folder_entities.get(folder.folder_id, ())
            if eid in engine.cache.entities and engine.cache.entities[eid].ext == "cell"
            and ".cell" in engine.cache.entities[eid].get_dna().get("digest", [])
        )
        if preds_here >= 8:
            return True  # Territorial density cap scales for large colonies while encouraging dispersal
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

    if shed_ext and len(engine.cache.inert_ids) < 360 and len(engine.cache.entities) < 6000 and engine.rng.random() < 0.45:
        _try_shed_inert_waste(engine, folder, mother, shed_ext, io_ops)
    return True


def _try_shed_inert_waste(
    engine: SimulationEngine,
    folder: FolderRecord,
    mother: EntityRecord,
    waste_ext: str,
    io_ops: list[IOOperation],
) -> None:
    """Shed metabolic substrate carrying real trapped_energy from mother (delta == 0, no dead ends!). # [ALIFE-V3-GENETICS]"""
    try:
        engine.warden.check_folder_entry(folder.rel_path, folder.file_count, engine.tick)
    except CapacityDeniedError:
        return
    trapped = min(24, mother.energy // 8) if mother.energy >= 40 else 0
    if trapped > 0:
        mother.energy -= trapped
        mother.disk_dirty = True
        engine.cache.mark_entity_dirty(mother.entity_id)
    waste_rec, waste_raw = make_matter_record(
        engine.cache,
        folder,
        ext=waste_ext,
        energy=0,
        trapped_energy=trapped,
        tick=engine.tick,
        physics=engine.settings.physics,
        rng=engine.rng,
        source_id=mother.entity_id,
        subtype="META",
    )
    engine.cache.upsert_entity(waste_rec)
    io_ops.append(IOOperation(kind="WRITE", folder=folder.rel_path, filename=waste_rec.filename, data=waste_raw, enforce_capacity=False))
