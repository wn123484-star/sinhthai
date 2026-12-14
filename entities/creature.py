"""Living .cell creature model: DNA structure, pure-integer dynamic BMR, species_hash. # [ALIFE-T009]"""

from __future__ import annotations

import hashlib
import random
from typing import Any

from core.config import PhysicsConfig
from core.state_db import EntityRecord, FolderRecord, WorldMemoryCache, generate_cell_filename
from core.validator import fast_dumps, sign_payload, validate_extension
from entities.traits_catalog import (
    METABOLIC_PATHWAYS,
    REGULATORY_CONDITIONS,
    REGULATORY_RESPONSES,
    TRAIT_LIMITS_1024,
    aggregate_trait_effects,
)


VALID_BRAIN_OPS = (
    "EAT",
    "MOVE_UP",
    "MOVE_DOWN",
    "MOVE_SIDE",
    "FOLLOW_PHEROMONE",
    "EMIT_PHEROMONE",
    "REPRODUCE",
    "DIG",
    "RANDOM_WALK",
    "SEEK_FOOD",
    "HUNT_PREY",
    "FLEE_PREDATOR",
    "SHARE_KIN",
    "TEND_FLORA",
    "REST",
    "FORAGE_MEMORY",
    "SIGNAL_ALARM",
    "CROSS_BRIDGE",
    "ABSORB_PLASMID",
    "IF_HUNGRY",
    "IF_READY",
    "IF_DANGER",
    "IF_NO_FOOD",
    "IF_CROWDED",
    "IF_PHER_FOOD",
    "IF_PHER_WARN",
    "IF_INJURED",
    "IF_RICH_CAVE",
    "IF_ALONE",
    "IF_DEEP",
    "IF_BRIDGE",
    "IF_PLASMID",
)

CONDITIONAL_GATES = frozenset({
    "IF_HUNGRY", "IF_READY", "IF_DANGER", "IF_NO_FOOD", "IF_CROWDED",
    "IF_PHER_FOOD", "IF_PHER_WARN", "IF_INJURED", "IF_RICH_CAVE", "IF_ALONE", "IF_DEEP",
    "IF_BRIDGE", "IF_PLASMID",
})
SMART_ACTION_OPS = frozenset({
    "SEEK_FOOD", "HUNT_PREY", "FLEE_PREDATOR", "SHARE_KIN", "TEND_FLORA", "REST",
    "FORAGE_MEMORY", "SIGNAL_ALARM", "CROSS_BRIDGE", "ABSORB_PLASMID",
})
FUNCTIONAL_MOTIFS = frozenset({
    ("IF_HUNGRY", "EAT"),
    ("IF_HUNGRY", "SEEK_FOOD"),
    ("IF_HUNGRY", "FORAGE_MEMORY"),
    ("IF_HUNGRY", "HUNT_PREY"),
    ("IF_INJURED", "FLEE_PREDATOR"),
    ("IF_INJURED", "REST"),
    ("IF_READY", "REPRODUCE"),
    ("IF_READY", "SHARE_KIN"),
    ("IF_DANGER", "FLEE_PREDATOR"),
    ("IF_DANGER", "SIGNAL_ALARM"),
    ("IF_DANGER", "EMIT_PHEROMONE"),
    ("IF_DANGER", "CROSS_BRIDGE"),
    ("IF_PHER_WARN", "FLEE_PREDATOR"),
    ("IF_PHER_FOOD", "FOLLOW_PHEROMONE"),
    ("IF_RICH_CAVE", "REPRODUCE"),
    ("IF_RICH_CAVE", "EMIT_PHEROMONE"),
    ("IF_ALONE", "FOLLOW_PHEROMONE"),
    ("IF_DEEP", "DIG"),
    ("IF_BRIDGE", "CROSS_BRIDGE"),
    ("IF_PLASMID", "ABSORB_PLASMID"),
    ("IF_NO_FOOD", "SEEK_FOOD"),
    ("IF_NO_FOOD", "FORAGE_MEMORY"),
    ("IF_NO_FOOD", "CROSS_BRIDGE"),
    ("IF_NO_FOOD", "HUNT_PREY"),
    ("IF_NO_FOOD", "MOVE_DOWN"),
    ("IF_NO_FOOD", "MOVE_UP"),
    ("IF_NO_FOOD", "DIG"),
    ("IF_CROWDED", "DIG"),
    ("IF_CROWDED", "CROSS_BRIDGE"),
    ("IF_CROWDED", "MOVE_DOWN"),
    ("IF_CROWDED", "MOVE_SIDE"),
    ("EAT", "REST"),
    ("REPRODUCE", "REST"),
})

VISION_BMR_COST = {0: 0, 1: 0, 2: 0, 3: 0}
TRAIT_LIMITS: dict[str, int] = dict(TRAIT_LIMITS_1024)
_VALID_PATHWAYS = frozenset(METABOLIC_PATHWAYS)
_VALID_REG_COND = frozenset(REGULATORY_CONDITIONS)
_VALID_REG_RESP = frozenset(REGULATORY_RESPONSES)


def normalize_traits(raw_traits: Any) -> dict[str, int]:
    """Sanitize emergent integer traits in O(k) without scanning all 54 catalog keys. # [ALIFE-V5-PERF]"""
    if not isinstance(raw_traits, dict) or not raw_traits:
        return {}
    out: dict[str, int] = {}
    for key, val in raw_traits.items():
        max_lvl = TRAIT_LIMITS.get(key)
        if max_lvl is not None and val:
            lvl = int(val)
            if lvl > 0:
                out[key] = max_lvl if lvl > max_lvl else lvl
    return out


def normalize_digest(raw_digest: list[str]) -> list[str]:
    cleaned: list[str] = []
    for item in raw_digest:
        s = item if item.startswith(".") else f".{item}"
        validate_extension(s[1:])
        if s not in cleaned:
            cleaned.append(s)
    return cleaned or [".food"]


def normalize_reg_switches(raw_reg: Any) -> dict[str, str]:
    """Sanitize Gene Regulatory Network (GRN) condition->response switches (max 4). # [ALIFE-V8-GENOME]"""
    if not isinstance(raw_reg, dict) or not raw_reg:
        return {}
    out: dict[str, str] = {}
    for k, v in raw_reg.items():
        ks = str(k).upper()
        vs = str(v)
        if ks in _VALID_REG_COND and vs in _VALID_REG_RESP:
            out[ks] = vs
            if len(out) >= 4:
                break
    return out


def normalize_pathway(raw_pw: Any) -> str:
    pw = str(raw_pw or "").upper()
    return pw if pw in _VALID_PATHWAYS else ""


def normalize_ploidy(raw_ploidy: Any) -> int:
    try:
        v = int(raw_ploidy or 1)
    except (TypeError, ValueError):
        v = 1
    return max(1, min(3, v))


def compute_cognitive_iq(dna: dict[str, Any], *, profile: Any = None) -> int:
    """Measure evolved cognitive intelligence (0-100) from vision, conditional gates, smart ops, GRN & synergies. # [ALIFE-V8-GENOME]"""
    vision = max(0, min(3, int(dna.get("vision", 0))))
    brain = [str(op) for op in dna.get("brain", [])]
    gates = {op for op in brain if op in CONDITIONAL_GATES}
    smart = {op for op in brain if op in SMART_ACTION_OPS}
    motif_hits = 0
    for i in range(len(brain) - 1):
        if (brain[i], brain[i + 1]) in FUNCTIONAL_MOTIFS:
            motif_hits += 1
    coop_bonus = (6 if "SHARE_KIN" in smart else 0) + (6 if "TEND_FLORA" in smart else 0) + (5 if "CROSS_BRIDGE" in smart else 0)
    prof = profile if profile is not None else aggregate_trait_effects(normalize_traits(dna.get("traits")))
    reg_cnt = len(normalize_reg_switches(dna.get("reg_switches")))
    neural_bonus = min(
        22,
        prof.iq_bonus * 2 + prof.epigenetic_mem * 2 + prof.neural_plast * 2 + prof.vision_deep + prof.signal_gram * 2 + prof.vision_all + reg_cnt * 2 + prof.synergy_count,
    )
    iq = vision * 7 + min(24, len(gates) * 6) + min(26, len(smart) * 5) + min(20, motif_hits * 5) + min(23, coop_bonus + neural_bonus)
    return max(0, min(100, int(iq)))


def compute_genome_complexity(dna: dict[str, Any], *, profile: Any = None) -> int:
    """Compute rigorous Genome Complexity Index (GCI 0-100) across alleles, domains, epistasis, GRN, ploidy & IQ. # [ALIFE-V8-GENOME]"""
    traits = normalize_traits(dna.get("traits"))
    prof = profile if profile is not None else aggregate_trait_effects(traits)
    ploidy = normalize_ploidy(dna.get("ploidy", 1))
    reg_cnt = len(normalize_reg_switches(dna.get("reg_switches")))
    has_pw = 1 if normalize_pathway(dna.get("pathway")) else 0
    vision = max(0, min(3, int(dna.get("vision", 0))))
    iq = compute_cognitive_iq(dna, profile=prof)

    allelic_pts = min(26, len(traits) * 2 + sum(traits.values()) // 4)
    domain_pts = min(18, prof.domain_diversity * 2)
    synergy_pts = min(16, prof.synergy_count * 4)
    arch_pts = min(14, (ploidy - 1) * 3 + reg_cnt * 2 + has_pw * 2)
    neural_pts = min(18, (iq * 18) // 100)
    sensory_pts = min(8, vision * 2 + min(2, prof.vision_all + prof.vision_deep))
    return max(0, min(100, int(allelic_pts + domain_pts + synergy_pts + arch_pts + neural_pts + sensory_pts)))


def derive_evo_tag(dna: dict[str, Any]) -> str:
    """Derive human-readable evolutionary suffix tag (e.g. APEX_IQ, HERB_ECO, PURI_HGT). # [ALIFE-V8-GENOME]"""
    exts = {d.lstrip(".") for d in dna.get("digest", [".food"])}
    traits = normalize_traits(dna.get("traits"))
    if "cell" in exts:
        base = "APEX" if (traits.get("ferocity", 0) >= 2 or traits.get("antitoxin", 0) >= 2) else "PRED"
    elif any(ext not in {"food", "cell", "dung", "pher", "virx", "flor", "seed", "myco", "vent", "plsm"} for ext in exts):
        base = "PURI"
    elif "dung" in exts and "food" in exts:
        base = "OMNI"
    elif "dung" in exts:
        base = "SCAV"
    else:
        base = "HERB"

    prof = aggregate_trait_effects(traits)
    if prof.synergy_count >= 2:
        return f"{base}_SYN"
    if prof.corridor_affinity >= 2 or prof.bmr_ecotone >= 2:
        return f"{base}_ECO"
    if prof.hgt_affinity >= 2 or prof.plasmid_yield >= 2:
        return f"{base}_HGT"
    if compute_cognitive_iq(dna) >= 65:
        return f"{base}_IQ"
    if traits.get("antitoxin", 0) >= 2:
        return f"{base}_ATX"
    if traits.get("ferocity", 0) >= 2:
        return f"{base}_FER"
    if traits.get("armor", 0) >= 2:
        return f"{base}_ARM"
    if traits.get("chemosynthesis", 0) >= 2:
        return f"{base}_CHM"
    if dna.get("toxic_hash"):
        return f"{base}_TOX"
    if "DIG" in dna.get("brain", []):
        return f"{base}_DIG"
    return base


def compute_species_hash(dna: dict[str, Any]) -> str:
    """Deterministic genotype hash invariant to dynamic energy/ID/checksum. # [ALIFE-V8-GENOME]"""
    traits = normalize_traits(dna.get("traits"))
    genotype: dict[str, Any] = {
        "vision": int(dna.get("vision", 0)),
        "max_ap": int(dna.get("max_ap", 1)),
        "digest": sorted(normalize_digest(list(dna.get("digest", [".food"])))),
        "eff_bucket": int(dna.get("efficiency_pct", 50)) // 10,
        "toxic": bool(dna.get("toxic_hash", "")),
        "brain": list(dna.get("brain", ["EAT", "RANDOM_WALK"])),
    }
    if traits:
        genotype["traits"] = traits
    ploidy = normalize_ploidy(dna.get("ploidy", 1))
    if ploidy > 1:
        genotype["ploidy"] = ploidy
    pw = normalize_pathway(dna.get("pathway"))
    if pw:
        genotype["pathway"] = pw
    reg = normalize_reg_switches(dna.get("reg_switches"))
    if reg:
        genotype["reg_switches"] = reg
    digest = hashlib.sha256(fast_dumps(genotype, sort_keys=True)).hexdigest()[:8].upper()
    return f"SP_{digest}"


def compute_dynamic_bmr(dna: dict[str, Any], base_bmr: int = 2) -> int:
    """Pure-integer O(1) BMR scaled by DNA complexity (vision, brain, traits, ploidy). # [ALIFE-V8-GENOME]"""
    vision = max(0, min(3, int(dna.get("vision", 0))))
    max_ap = max(1, min(5, int(dna.get("max_ap", 1))))
    eff_pct = max(10, min(80, int(dna.get("efficiency_pct", 50))))
    brain = dna.get("brain") or ()
    digest = dna.get("digest") or ()
    toxic_cost = 1 if dna.get("toxic_hash") else 0
    traits = normalize_traits(dna.get("traits"))
    ploidy = normalize_ploidy(dna.get("ploidy", 1))
    trait_cost = min(3, sum(traits.values()) // 16) + (1 if traits.get("armor", 0) >= 3 else 0)
    ploidy_cost = 1 if ploidy >= 3 else 0

    logical_len = 80 + len(brain) * 14 + len(digest) * 10 + len(traits) * 12
    complexity_cost = min(2, logical_len // 260)
    brain_cost = min(2, len(brain) // 8)
    ap_cost = (max_ap - 1) // 2
    eff_cost = max(0, (eff_pct - 45) // 35)
    digest_cost = max(0, (len(digest) - 2) // 3)
    vision_cost = 1 if (vision >= 3 and len(traits) == 0) else VISION_BMR_COST.get(vision, 0)

    total = int(base_bmr) + vision_cost + ap_cost + eff_cost + digest_cost + brain_cost + toxic_cost + trait_cost + complexity_cost + ploidy_cost
    return max(2, int(total))


def classify_diet_role(digest: list[str]) -> str:
    exts = {d.lstrip(".") for d in digest}
    if "cell" in exts:
        return "predator"
    if any(ext not in {"food", "cell", "pher", "virx", "flor", "seed", "myco", "vent", "plsm"} for ext in exts):
        return "scavenger"
    return "herbivore"


def classify_guild(dna: dict[str, Any]) -> str:
    """Fine-grained 4-tier guild including waste/substrate purifiers. # [ALIFE-V3-TRAITS]"""
    exts = {d.lstrip(".") for d in dna.get("digest", [".food"])}
    if "cell" in exts:
        return "predator"
    if any(ext not in {"food", "cell", "dung", "pher", "virx", "flor", "seed", "myco", "vent", "plsm"} for ext in exts):
        return "waste_eater"
    if "dung" in exts:
        return "scavenger"
    return "herbivore"


def build_cell_payload(
    *,
    entity_id: str,
    energy: int,
    dna: dict[str, Any],
    species_hash: str,
    parent_m: str,
    parent_f: str,
    generation: int,
    created_tick: int,
    bmr: int,
) -> tuple[dict[str, Any], bytes, str]:
    """Assemble full .cell JSON document and seal with trailing SHA-256 checksum. # [ALIFE-T009]"""
    payload = {
        "id": entity_id,
        "type": "cell",
        "energy": int(energy),
        "bmr": int(bmr),
        "species_hash": species_hash,
        "parent_m": parent_m,
        "parent_f": parent_f,
        "generation": int(generation),
        "created_tick": int(created_tick),
        "dna": dna,
    }
    raw = sign_payload(payload)
    checksum = raw[-66:-2].decode("ascii")
    payload["checksum"] = checksum
    return payload, raw, checksum


def create_cell_record(
    cache: WorldMemoryCache,
    folder: FolderRecord,
    *,
    dna: dict[str, Any],
    energy: int,
    tick: int,
    physics: PhysicsConfig,
    rng: random.Random,
    parent_m: str = "ADAM",
    parent_f: str = "EVE",
    generation: int = 0,
    queue_index: int = 0,
    pos_x: float | None = None,
    pos_y: float | None = None,
    parent_species_hash: str = "",
) -> tuple[EntityRecord, bytes]:
    """Instantiate a living .cell EntityRecord + signed payload bytes. # [ALIFE-T009]"""
    traits = normalize_traits(dna.get("traits"))
    clean_dna: dict[str, Any] = {
        "vision": max(0, min(3, int(dna.get("vision", 1)))),
        "max_ap": max(1, min(5, int(dna.get("max_ap", 2)))),
        "digest": normalize_digest(list(dna.get("digest", [".food"]))),
        "efficiency_pct": max(10, min(80, int(dna.get("efficiency_pct", 55)))),
        "brain": [op for op in dna.get("brain", ["EAT", "RANDOM_WALK"]) if op in VALID_BRAIN_OPS] or ["RANDOM_WALK"],
        "toxic_hash": str(dna.get("toxic_hash", "")),
    }
    if traits:
        clean_dna["traits"] = traits
    ploidy = normalize_ploidy(dna.get("ploidy", 1))
    if ploidy > 1:
        clean_dna["ploidy"] = ploidy
    pw = normalize_pathway(dna.get("pathway"))
    if pw:
        clean_dna["pathway"] = pw
    reg = normalize_reg_switches(dna.get("reg_switches"))
    if reg:
        clean_dna["reg_switches"] = reg
    evo_tag = derive_evo_tag(clean_dna)
    species_hash = compute_species_hash(clean_dna)
    bmr = compute_dynamic_bmr(clean_dna, physics.base_bmr)
    eid = cache.next_entity_id("C")
    filename = generate_cell_filename(tick, parent_m, parent_f, queue_index, evo_tag=evo_tag)
    payload, raw, checksum = build_cell_payload(
        entity_id=eid,
        energy=int(energy),
        dna=clean_dna,
        species_hash=species_hash,
        parent_m=parent_m,
        parent_f=parent_f,
        generation=generation,
        created_tick=tick,
        bmr=bmr,
    )
    px = round(pos_x if pos_x is not None else rng.uniform(0.15, 0.85), 4)
    py = round(pos_y if pos_y is not None else rng.uniform(0.15, 0.85), 4)
    rec = EntityRecord(
        entity_id=eid,
        filename=filename,
        ext="cell",
        folder_id=folder.folder_id,
        rel_path=folder.rel_path,
        energy=int(energy),
        trapped_energy=0,
        ttl=0,
        expires_tick=0,
        durability=0,
        is_dead=0,
        is_inert=0,
        species_hash=species_hash,
        parent_m=parent_m,
        parent_f=parent_f,
        generation=int(generation),
        created_tick=tick,
        updated_tick=tick,
        bmr=bmr,
        infected_until_tick=0,
        dna_json=fast_dumps(clean_dna).decode("utf-8"),
        checksum=checksum,
        pos_x=px,
        pos_y=py,
        subtype=evo_tag,
        dna_cache=clean_dna,
        disk_dirty=False,
        diet_role=classify_diet_role(clean_dna["digest"]),
        parent_species_hash=parent_species_hash if parent_species_hash != species_hash else "",
    )
    return rec, raw


def serialize_cell_record(ent: EntityRecord) -> tuple[bytes, str]:
    """Re-seal an existing EntityRecord after energy/metadata updates. # [ALIFE-T009]"""
    dna = ent.get_dna()
    _, raw, checksum = build_cell_payload(
        entity_id=ent.entity_id,
        energy=int(ent.energy),
        dna=dna,
        species_hash=ent.species_hash,
        parent_m=ent.parent_m,
        parent_f=ent.parent_f,
        generation=ent.generation,
        created_tick=ent.created_tick,
        bmr=ent.bmr,
    )
    ent.checksum = checksum
    ent.disk_dirty = False
    return raw, checksum
