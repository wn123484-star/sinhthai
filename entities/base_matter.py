"""Base inanimate matter definitions (.food, .dung, .pher, .virx, inert waste). # [ALIFE-T008]"""

from __future__ import annotations

import random
from typing import Any

from core.config import PhysicsConfig
from core.state_db import EntityRecord, FolderRecord, WorldMemoryCache
from core.validator import CORE_EXTENSIONS, sign_payload, validate_extension


def _clean_subtype(subtype: str) -> str:
    return "".join(ch for ch in (subtype or "").upper() if ch.isalnum())[:8]


def create_matter_payload(
    *,
    entity_id: str,
    ext: str,
    energy: int,
    tick: int,
    ttl: int,
    durability: int = 0,
    trapped_energy: int = 0,
    source_id: str = "",
    subtype: str = "",
) -> tuple[dict[str, Any], bytes, str]:
    """Create canonical matter payload + signed JSON bytes + checksum. # [ALIFE-V3-MATTER]"""
    clean_ext = validate_extension(ext)
    clean_sub = _clean_subtype(subtype)
    payload: dict[str, Any] = {
        "id": entity_id,
        "type": clean_ext,
        "energy": int(energy),
        "trapped_energy": int(trapped_energy),
        "ttl": int(ttl),
        "durability": int(durability),
        "created_tick": int(tick),
        "source_id": source_id,
    }
    if clean_sub:
        payload["subtype"] = clean_sub
        payload["matter_tag"] = f".{clean_ext}_{clean_sub.lower()}"
    raw = sign_payload(payload)
    # Trailing checksum sits inside canonical JSON
    checksum = raw[-66:-2].decode("ascii")
    payload["checksum"] = checksum
    return payload, raw, checksum


def make_matter_record(
    cache: WorldMemoryCache,
    folder: FolderRecord,
    *,
    ext: str,
    energy: int,
    tick: int,
    physics: PhysicsConfig,
    rng: random.Random,
    trapped_energy: int = 0,
    source_id: str = "",
    subtype: str = "",
    pos_x: float | None = None,
    pos_y: float | None = None,
) -> tuple[EntityRecord, bytes]:
    """Instantiate an EntityRecord for .food_<subtypes>, .dung, .pher, .virx, or substrates. # [ALIFE-V3-MATTER]"""
    clean_ext = validate_extension(ext)
    clean_sub = _clean_subtype(subtype)
    is_inert = 0 if clean_ext in CORE_EXTENSIONS else 1

    ttl_map = {
        "food": physics.ttl_food,
        "dung": physics.ttl_dung,
        "pher": physics.ttl_pher,
        "virx": physics.ttl_virx,
        "plsm": 120,
    }
    ttl = int(ttl_map.get(clean_ext, 0))
    durability = (
        rng.randint(physics.inert_durability_min, physics.inert_durability_max)
        if is_inert
        else 0
    )
    expires_tick = (tick + ttl) if ttl > 0 else 0
    eid = cache.next_entity_id(clean_ext.upper()[0])
    filename = f"{tick}_{eid}_{clean_sub}.{clean_ext}" if clean_sub else f"{tick}_{eid}.{clean_ext}"
    payload, raw, checksum = create_matter_payload(
        entity_id=eid,
        ext=clean_ext,
        energy=int(energy),
        tick=tick,
        ttl=ttl,
        durability=durability,
        trapped_energy=int(trapped_energy),
        source_id=source_id,
        subtype=clean_sub,
    )
    px = round(pos_x if pos_x is not None else rng.uniform(0.12, 0.88), 4)
    py = round(pos_y if pos_y is not None else rng.uniform(0.12, 0.88), 4)
    rec = EntityRecord(
        entity_id=eid,
        filename=filename,
        ext=clean_ext,
        folder_id=folder.folder_id,
        rel_path=folder.rel_path,
        energy=int(energy),
        trapped_energy=int(trapped_energy),
        ttl=ttl,
        expires_tick=expires_tick,
        durability=durability,
        is_dead=0,
        is_inert=is_inert,
        species_hash="",
        parent_m=source_id,
        parent_f="",
        generation=0,
        created_tick=tick,
        updated_tick=tick,
        bmr=0,
        infected_until_tick=0,
        dna_json="",
        checksum=checksum,
        pos_x=px,
        pos_y=py,
        subtype=clean_sub,
        disk_dirty=False,
    )
    return rec, raw


def tick_down_matter_ttl(ent: EntityRecord, amount: int = 1) -> int:
    """Decrement integer TTL or durability cleanly without float drift. # [ALIFE-T008]"""
    if ent.is_inert:
        ent.durability = max(0, int(ent.durability) - int(amount))
        return ent.durability
    ent.ttl = max(0, int(ent.ttl) - int(amount))
    return ent.ttl
