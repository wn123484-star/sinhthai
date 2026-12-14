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
    normalize_pathway,
    normalize_ploidy,
    normalize_reg_switches,
    normalize_traits,
)
from entities.traits_catalog import (
    METABOLIC_PATHWAYS,
    REGULATORY_CONDITIONS,
    REGULATORY_RESPONSES,
    aggregate_trait_effects,
    pick_catalyst_trait,
)


def _pick_evolvable_ext(rng: random.Random, available_exts: tuple[str, ...] | None = None) -> str:
    """Select an active world matter extension so digest mutations NEVER hit orphan dead ends. # [ALIFE-V3-GENETICS]"""
    if available_exts and rng.random() < 0.72:
        return "." + rng.choice(available_exts)
    return "." + rng.choice(tuple(sorted(INERT_SEED_EXTENSIONS)))


def find_compatible_mate(engine: SimulationEngine, mother: EntityRecord, *, allow_ecotone_hybrid: bool = False) -> EntityRecord | None:
    """Fast mate lookup via species_hash, plus natural cross-biome hybridization inside ECOTONE chambers. # [ALIFE-V8-GENOME]"""
    entities = engine.cache.entities
    hybrid_cand: EntityRecord | None = None
    for eid in engine.cache.folder_entities.get(mother.folder_id, ()):
        if eid == mother.entity_id:
            continue
        peer = entities.get(eid)
        if peer is None or peer.is_dead or peer.ext != "cell":
            continue
        if peer.species_hash == mother.species_hash:
            return peer
        if allow_ecotone_hybrid and hybrid_cand is None and peer.diet_role == mother.diet_role:
            hybrid_cand = peer
    return hybrid_cand


def crossover_dna(dna_m: dict[str, Any], dna_f: dict[str, Any] | None, rng: random.Random) -> dict[str, Any]:
    """O(k) key-level 50/50 multi-layer genome recombination (alleles, ploidy, pathway, GRN switches). # [ALIFE-V8-GENOME]"""
    tm = normalize_traits(dna_m.get("traits"))
    pm = normalize_ploidy(dna_m.get("ploidy", 1))
    pwm = normalize_pathway(dna_m.get("pathway"))
    rm = normalize_reg_switches(dna_m.get("reg_switches"))
    if dna_f is None:
        out: dict[str, Any] = {
            "vision": int(dna_m.get("vision", 1)),
            "max_ap": int(dna_m.get("max_ap", 2)),
            "digest": list(dna_m.get("digest", [".food"])),
            "efficiency_pct": int(dna_m.get("efficiency_pct", 55)),
            "brain": list(dna_m.get("brain", ["EAT", "RANDOM_WALK"])),
            "toxic_hash": str(dna_m.get("toxic_hash", "")),
        }
        if tm:
            out["traits"] = dict(tm)
        if pm > 1:
            out["ploidy"] = pm
        if pwm:
            out["pathway"] = pwm
        if rm:
            out["reg_switches"] = dict(rm)
        return out

    child: dict[str, Any] = {}
    for key in ("vision", "max_ap", "digest", "efficiency_pct", "brain", "toxic_hash"):
        src = dna_m if rng.random() < 0.5 else dna_f
        val = src.get(key)
        child[key] = list(val) if isinstance(val, list) else val

    tf = normalize_traits(dna_f.get("traits"))
    merged_traits: dict[str, int] = {}
    for tkey in (set(tm.keys()) | set(tf.keys())):
        vm = tm.get(tkey, 0)
        vf = tf.get(tkey, 0)
        chosen = max(vm, vf) if (vm > 0 and vf > 0 and rng.random() < 0.65) else (vm if rng.random() < 0.5 else vf)
        if chosen > 0:
            merged_traits[tkey] = chosen
    if merged_traits:
        child["traits"] = merged_traits

    pf = normalize_ploidy(dna_f.get("ploidy", 1))
    ploidy = max(pm, pf) if (pm != pf and rng.random() < 0.65) else (pm if rng.random() < 0.5 else pf)
    if ploidy > 1:
        child["ploidy"] = ploidy
    pwf = normalize_pathway(dna_f.get("pathway"))
    pw = pwm if rng.random() < 0.5 else pwf
    if pw:
        child["pathway"] = pw
    rf = normalize_reg_switches(dna_f.get("reg_switches"))
    merged_reg: dict[str, str] = {}
    for rk in (set(rm.keys()) | set(rf.keys())):
        val_r = rm.get(rk) if rng.random() < 0.5 else rf.get(rk)
        if val_r and len(merged_reg) < 4:
            merged_reg[rk] = val_r
    if merged_reg:
        child["reg_switches"] = merged_reg
    return child


def _mutate_emergent_traits(
    traits: dict[str, int],
    digest: list[str],
    rng: random.Random,
    p: float,
    diet_catalyst: str,
    folder_biome: str,
    ploidy: int = 1,
) -> dict[str, int]:
    """Open-ended adaptive radiation across all 1,024 alleles catalyzed by biome, ecotone & diet. # [ALIFE-V8-GENOME]"""
    out = dict(traits)
    max_slots = 24 + (ploidy - 1) * 8  # 24 haploid, 32 diploid, 40 triploid
    ecotone_boost = 1.45 if folder_biome == "ECOTONE" else 1.0
    prob = min(0.72, p * 3.8 * ecotone_boost)
    if rng.random() >= prob:
        return normalize_traits(out)

    rolls = 3 if (folder_biome == "ECOTONE" and rng.random() < 0.45) else (2 if rng.random() < 0.58 else 1)
    for _ in range(rolls):
        chosen = pick_catalyst_trait(digest, rng, diet_catalyst=diet_catalyst, folder_biome=folder_biome)
        cur = out.get(chosen, 0)
        if cur == 0 and len(out) >= max_slots:
            drop_k = rng.choice(list(out.keys()))
            out.pop(drop_k, None)
        delta = 1 if (cur == 0 or rng.random() < 0.80) else -1
        new_val = max(0, min(TRAIT_LIMITS.get(chosen, 2), cur + delta))
        if new_val > 0:
            out[chosen] = new_val
        else:
            out.pop(chosen, None)
    return normalize_traits(out)


def _mutate_genome_layers(out: dict[str, Any], rng: random.Random, p: float, folder_biome: str) -> None:
    """Evolve chromosomal ploidy (1..3), metabolic pathway & GRN epigenetic switches. # [ALIFE-V8-GENOME]"""
    ploidy = normalize_ploidy(out.get("ploidy", 1))
    if rng.random() < min(0.22, p * 1.4):
        step = 1 if (ploidy < 2 and rng.random() < 0.78) else rng.choice((-1, 1))
        ploidy = max(1, min(3, ploidy + step))
    if ploidy > 1:
        out["ploidy"] = ploidy
    else:
        out.pop("ploidy", None)

    pw = normalize_pathway(out.get("pathway"))
    if not pw and rng.random() < min(0.30, p * 2.2):
        out["pathway"] = rng.choice(METABOLIC_PATHWAYS)
    elif pw and rng.random() < min(0.14, p * 0.9):
        out["pathway"] = rng.choice(METABOLIC_PATHWAYS)

    reg = normalize_reg_switches(out.get("reg_switches"))
    if rng.random() < min(0.32, p * 2.1 * (1.35 if folder_biome == "ECOTONE" else 1.0)):
        cond = "ECOTONE" if (folder_biome == "ECOTONE" and rng.random() < 0.45) else rng.choice(REGULATORY_CONDITIONS)
        if cond in reg and rng.random() < 0.28:
            reg.pop(cond, None)
        elif len(reg) < 4 or cond in reg:
            reg[cond] = rng.choice(REGULATORY_RESPONSES)
    if reg:
        out["reg_switches"] = reg
    else:
        out.pop("reg_switches", None)


_BRAIN_MUTATION_MOTIFS: tuple[tuple[str, str], ...] = (
    ("IF_NO_FOOD", "SEEK_FOOD"),
    ("IF_NO_FOOD", "FORAGE_MEMORY"),
    ("IF_BRIDGE", "CROSS_BRIDGE"),
    ("IF_PLASMID", "ABSORB_PLASMID"),
    ("IF_NO_FOOD", "CROSS_BRIDGE"),
    ("IF_DANGER", "CROSS_BRIDGE"),
    ("IF_DANGER", "FLEE_PREDATOR"),
    ("IF_DANGER", "SIGNAL_ALARM"),
    ("IF_INJURED", "FLEE_PREDATOR"),
    ("IF_INJURED", "REST"),
    ("IF_PHER_WARN", "FLEE_PREDATOR"),
    ("IF_PHER_FOOD", "FOLLOW_PHEROMONE"),
    ("IF_RICH_CAVE", "REPRODUCE"),
    ("IF_READY", "REPRODUCE"),
    ("IF_HUNGRY", "EAT"),
    ("IF_HUNGRY", "FORAGE_MEMORY"),
    ("IF_CROWDED", "DIG"),
    ("IF_DEEP", "DIG"),
    ("IF_NO_FOOD", "DIG"),
    ("IF_READY", "SHARE_KIN"),
    ("TEND_FLORA", "EAT"),
    ("EAT", "REST"),
    ("IF_NO_FOOD", "HUNT_PREY"),
)


def _mutate_brain_sequence(brain: list[str], rng: random.Random, cat: str) -> None:
    """Apply motif insertion, swap, op insertion, or trim on evolvable brain ops. # [ALIFE-V8-GENOME]"""
    roll = rng.random()
    if roll < 0.22 and len(brain) >= 2:
        i, j = rng.sample(range(len(brain)), 2)
        brain[i], brain[j] = brain[j], brain[i]
    elif roll < 0.62 and len(brain) <= 26:
        pair = rng.choice(_BRAIN_MUTATION_MOTIFS)
        pos = rng.randint(0, len(brain))
        brain[pos:pos] = list(pair)
    elif roll < 0.84 and len(brain) < 28:
        op = "DIG" if (cat in ("CRYS", "MINR") and rng.random() < 0.35) else rng.choice(VALID_BRAIN_OPS)
        brain.insert(rng.randint(0, len(brain)), op)
    elif len(brain) > 2:
        brain.pop(rng.randrange(len(brain)))
    else:
        brain[0] = rng.choice(VALID_BRAIN_OPS)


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
    ploidy = normalize_ploidy(dna.get("ploidy", 1))
    if ploidy > 1:
        out["ploidy"] = ploidy
    pw = normalize_pathway(dna.get("pathway"))
    if pw:
        out["pathway"] = pw
    reg = normalize_reg_switches(dna.get("reg_switches"))
    if reg:
        out["reg_switches"] = reg
    traits = normalize_traits(dna.get("traits"))
    shed_waste_ext: str | None = None

    if rng.random() < (p * (2.2 if cat in ("ALGA", "MYCO", "MINR") else 1.8)):
        delta_v = 1 if (out["vision"] < 3 and rng.random() < 0.80) else rng.choice((-1, 1))
        out["vision"] = max(0, min(3, out["vision"] + delta_v))
    if rng.random() < (p * (1.3 if cat == "ALGA" else 1.0)):
        out["max_ap"] = max(1, min(5, out["max_ap"] + rng.choice((-1, 1))))
    if rng.random() < (p * (1.4 if cat in ("NECT", "BIOF", "MINR") else 1.0)):
        out["efficiency_pct"] = max(10, min(80, out["efficiency_pct"] + rng.choice((-5, 5))))

    prof = aggregate_trait_effects(traits)
    plasticity = 1.0 + 0.28 * min(3, prof.neural_plast)
    repair_damp = 0.74 if prof.dna_repair >= 2 else 1.0
    if rng.random() < (p * 1.55 * plasticity * repair_damp):
        _mutate_brain_sequence(out["brain"], rng, cat)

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

    _mutate_genome_layers(out, rng, p, folder_biome)
    evolved_traits = _mutate_emergent_traits(
        traits, out["digest"], rng, p, cat, folder_biome, ploidy=normalize_ploidy(out.get("ploidy", 1))
    )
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
    child_energy = (mother.energy * phys.reproduce_share_pct) // 100
    if child_energy < phys.reproduce_survival_ticks * max(2, phys.base_bmr):
        return True  # Fast O(1) reject before crossover/mutate

    # Biological mitosis cooldown: at most 1 successful division per mother per tick (stops multi-split churn) # [ALIFE-V5-PERF]
    if getattr(engine, "_repro_tick", -1) != engine.tick:
        setattr(engine, "_repro_tick", engine.tick)
        setattr(engine, "_repro_done", set())
        inert_cache = tuple({
            engine.cache.entities[eid].ext
            for eid in list(engine.cache.inert_ids)[:64]
            if eid in engine.cache.entities
        }) or None
        setattr(engine, "_inert_exts_tick", inert_cache)
    repro_done: set[str] = getattr(engine, "_repro_done")
    if mother.entity_id in repro_done:
        return True

    mother_dna = mother.get_dna()
    if ".cell" in mother_dna.get("digest", []) and mother.energy < 160:
        return True

    mate = find_compatible_mate(engine, mother, allow_ecotone_hybrid=(folder.biome == "ECOTONE"))
    raw_child_dna = crossover_dna(mother_dna, mate.get_dna() if mate else None, engine.rng)
    mut_rate = getattr(engine, "live_mutation_rate_pct", None)
    eff_mut = int(mut_rate) if mut_rate is not None else phys.mutation_rate_pct
    world_inert_exts = getattr(engine, "_inert_exts_tick", None)
    child_dna, shed_ext = mutate_dna(
        raw_child_dna,
        engine.rng,
        eff_mut,
        available_exts=world_inert_exts,
        diet_catalyst=mother.last_diet_tag,
        folder_biome=folder.biome,
    )

    child_bmr = compute_dynamic_bmr(child_dna, phys.base_bmr)
    is_predator = ".cell" in child_dna.get("digest", []) or ".cell" in mother_dna.get("digest", [])
    if is_predator:
        if mother.energy < 160:
            return True
        preds_here = sum(
            1 for eid in engine.cache.folder_entities.get(folder.folder_id, ())
            if eid in engine.cache.entities and engine.cache.entities[eid].ext == "cell"
            and ".cell" in engine.cache.entities[eid].get_dna().get("digest", [])
        )
        if preds_here >= 24:
            return True  # Territorial density cap scales smoothly for multi-thousand mega-colonies
    if child_energy < phys.reproduce_survival_ticks * child_bmr:
        return True  # Failed activation energy: AP was spent, no child created

    pioneer = engine._is_pioneer_for_folder(child_dna, folder)
    try:
        engine.warden.check_folder_entry(folder.rel_path, folder.file_count, engine.tick, is_pioneer_scavenger=pioneer)
    except CapacityDeniedError:
        return True

    repro_done.add(mother.entity_id)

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
        parent_species_hash=mother.species_hash,
    )
    if mother.species_hash and child_rec.species_hash != mother.species_hash:
        links = engine.cache.species_parent_links
        if child_rec.species_hash not in links:
            if len(links) >= 8000:
                for k in list(links.keys())[:2000]:
                    links.pop(k, None)
            links[child_rec.species_hash] = mother.species_hash
    engine.cache.upsert_entity(child_rec)
    if child_dna.get("traits"):
        engine.cache.discovered_traits.update(child_dna["traits"].keys())
    if mate is not None and mate.species_hash != mother.species_hash and folder.biome == "ECOTONE":
        engine.cache.hybrid_births_total += 1
    engine.cache.push_fx({"type": "SPLIT", "tick": engine.tick, "folder_id": folder.folder_id, "src_id": mother.entity_id, "child_id": child_rec.entity_id})
    io_ops.append(IOOperation(kind="WRITE", folder=folder.rel_path, filename=child_rec.filename, data=raw, enforce_capacity=False))

    if shed_ext and len(engine.cache.inert_ids) < 900 and len(engine.cache.entities) < 13000 and engine.rng.random() < 0.45:
        _try_shed_inert_waste(engine, folder, mother, shed_ext, io_ops)
    _maybe_bud_plasmid(engine, folder, mother, io_ops)
    return True


def _maybe_bud_plasmid(
    engine: SimulationEngine,
    folder: FolderRecord,
    mother: EntityRecord,
    io_ops: list[IOOperation],
) -> None:
    """Bud a .plsm gene-archive spore in Ecotones or from plasmid-shedding lineages (strict delta == 0). # [ALIFE-V8-HGT]"""
    if (
        not engine.runtime_controls.hgt_enabled
        or mother.energy < 95
        or len(engine.cache.plsm_ids) >= 100
    ):
        return
    if not (folder.biome == "ECOTONE" or mother.get_trait_profile().plasmid_yield > 0):
        return
    if engine.rng.random() >= (0.28 if folder.biome == "ECOTONE" else 0.12):
        return
    from entities.epigenetics_hgt import try_crystallize_plasmid
    plsm_e = try_crystallize_plasmid(engine, mother, folder, 16, io_ops)
    if plsm_e > 0:
        mother.energy -= plsm_e
        mother.disk_dirty = True
        engine.cache.mark_entity_dirty(mother.entity_id)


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
