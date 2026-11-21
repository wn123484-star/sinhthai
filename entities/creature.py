"""Living .cell creature model: DNA structure, pure-integer dynamic BMR, species_hash. # [ALIFE-T009]"""

from __future__ import annotations

import hashlib
import random
from typing import Any

from core.config import PhysicsConfig
from core.state_db import EntityRecord, FolderRecord, WorldMemoryCache, generate_cell_filename
from core.validator import fast_dumps, sign_payload, validate_extension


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
)

VISION_BMR_COST = {0: 0, 1: 1, 2: 3, 3: 6}


def normalize_digest(raw_digest: list[str]) -> list[str]:
    cleaned: list[str] = []
    for item in raw_digest:
        s = item if item.startswith(".") else f".{item}"
        validate_extension(s[1:])
        if s not in cleaned:
            cleaned.append(s)
    return cleaned or [".food"]


def compute_species_hash(dna: dict[str, Any]) -> str:
    """Deterministic genotype hash invariant to dynamic energy/ID/checksum. # [ALIFE-T009]"""
    genotype = {
        "vision": int(dna.get("vision", 0)),
        "max_ap": int(dna.get("max_ap", 1)),
        "digest": sorted(normalize_digest(list(dna.get("digest", [".food"])))),
        "eff_bucket": int(dna.get("efficiency_pct", 50)) // 10,
        "toxic": bool(dna.get("toxic_hash", "")),
        "brain": list(dna.get("brain", ["EAT", "RANDOM_WALK"])),
    }
    digest = hashlib.sha256(fast_dumps(genotype, sort_keys=True)).hexdigest()[:8].upper()
    return f"SP_{digest}"


def compute_dynamic_bmr(dna: dict[str, Any], base_bmr: int = 2) -> int:
    """Pure-integer BMR scaled by logical DNA JSON complexity (vision, brain, traits). # [ALIFE-T009]"""
    vision = max(0, min(3, int(dna.get("vision", 0))))
    max_ap = max(1, min(5, int(dna.get("max_ap", 1))))
    eff_pct = max(10, min(80, int(dna.get("efficiency_pct", 50))))
    brain = list(dna.get("brain", []))
    digest = list(dna.get("digest", []))
    toxic_cost = 1 if dna.get("toxic_hash") else 0

    logical_len = len(fast_dumps(dna, sort_keys=True))
    complexity_cost = logical_len // 120
    brain_cost = len(brain) // 3
    ap_cost = (max_ap - 1) // 2
    eff_cost = max(0, (eff_pct - 20) // 20)
    digest_cost = max(0, len(digest) - 1)
    vision_cost = VISION_BMR_COST.get(vision, 6)

    total = int(base_bmr) + vision_cost + ap_cost + eff_cost + digest_cost + brain_cost + toxic_cost + complexity_cost
    return max(1, int(total))


def classify_diet_role(digest: list[str]) -> str:
    exts = {d.lstrip(".") for d in digest}
    if "cell" in exts:
        return "predator"
    if any(ext not in {"food", "cell", "pher", "virx"} for ext in exts):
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
) -> tuple[EntityRecord, bytes]:
    """Instantiate a living .cell EntityRecord + signed payload bytes. # [ALIFE-T009]"""
    clean_dna = {
        "vision": max(0, min(3, int(dna.get("vision", 1)))),
        "max_ap": max(1, min(5, int(dna.get("max_ap", 2)))),
        "digest": normalize_digest(list(dna.get("digest", [".food"]))),
        "efficiency_pct": max(10, min(80, int(dna.get("efficiency_pct", 55)))),
        "brain": [op for op in dna.get("brain", ["EAT", "RANDOM_WALK"]) if op in VALID_BRAIN_OPS] or ["RANDOM_WALK"],
        "toxic_hash": str(dna.get("toxic_hash", "")),
    }
    species_hash = compute_species_hash(clean_dna)
    bmr = compute_dynamic_bmr(clean_dna, physics.base_bmr)
    eid = cache.next_entity_id("C")
    filename = generate_cell_filename(tick, parent_m, parent_f, queue_index)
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
        dna_cache=clean_dna,
        disk_dirty=False,
        diet_role=classify_diet_role(clean_dna["digest"]),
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
