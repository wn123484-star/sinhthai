"""Blind sequential instinct compiler (brain array -> ActionIntents, no AI safety). # [ALIFE-T021]"""

from __future__ import annotations

from typing import Callable

from core.engine import ActionIntent, SimulationEngine
from core.state_db import EntityRecord
from environment.climate import ClimateModifiers


def _plan_eat(
    engine: SimulationEngine,
    ent: EntityRecord,
    step: int,
    max_ap: int,
    exclude_targets: set[str] | None = None,
) -> ActionIntent:
    """Blindly attempt to consume matching digest matter in same folder (no hoarding guard). # [ALIFE-T021]"""
    dna = ent.get_dna()
    digest = set(dna.get("digest", [".food"]))
    entities = engine.cache.entities
    dst_id = ""
    # Iterate folder_entities IDs directly with 0 list allocation; avoid targeting same item twice in 1 tick
    for eid in engine.cache.folder_entities.get(ent.folder_id, ()):
        if eid == ent.entity_id or (exclude_targets and eid in exclude_targets):
            continue
        other = entities.get(eid)
        if other is None or other.is_dead:
            continue
        if f".{other.ext}" in digest:
            dst_id = eid
            if exclude_targets is not None:
                exclude_targets.add(eid)
            break
    return ActionIntent(op="EAT", src_id=ent.entity_id, dst_id=dst_id, ap_step=step, src_max_ap=max_ap)


def _plan_follow_pheromone(engine: SimulationEngine, ent: EntityRecord, step: int, max_ap: int) -> ActionIntent:
    """Follow strongest visible _Pxx gradient; equal high neighbors form a natural loop trap. # [ALIFE-T021]"""
    vision = int(ent.get_dna().get("vision", 0))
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


INSTINCT_DISPATCH: dict[str, Callable[[SimulationEngine, EntityRecord, int, int], ActionIntent]] = {
    "EAT": _plan_eat,
    "MOVE_UP": _plan_simple("MOVE_UP", 1),
    "MOVE_DOWN": _plan_simple("MOVE_DOWN", 1),
    "MOVE_SIDE": _plan_simple("MOVE_SIDE", 2),
    "FOLLOW_PHEROMONE": _plan_follow_pheromone,
    "EMIT_PHEROMONE": _plan_simple("EMIT_PHEROMONE", 1),
    "REPRODUCE": _plan_simple("REPRODUCE", 1),
    "DIG": _plan_simple("DIG", 1),
    "RANDOM_WALK": _plan_simple("RANDOM_WALK", 1),
}


def parse_creature_instincts(
    engine: SimulationEngine,
    ent: EntityRecord,
    _climate: ClimateModifiers,
) -> list[ActionIntent]:
    """Read brain tokens sequentially up to max_ap without any protective AI filtering. # [ALIFE-T021]"""
    dna = ent.get_dna()
    brain = list(dna.get("brain", ["EAT", "RANDOM_WALK"]))
    if not brain:
        brain = ["RANDOM_WALK"]
    max_ap = max(1, min(5, int(dna.get("max_ap", 1))))
    cursor = int(getattr(ent, "_brain_cursor", 0))

    intents: list[ActionIntent] = []
    exclude_targets: set[str] = set()
    slots_left = max_ap
    step_idx = 0
    while slots_left > 0 and step_idx < max_ap:
        step_idx += 1
        token = brain[cursor % len(brain)]
        cursor += 1
        if token == "EAT":
            intent = _plan_eat(engine, ent, step_idx, max_ap, exclude_targets)
        else:
            handler = INSTINCT_DISPATCH.get(token, INSTINCT_DISPATCH["RANDOM_WALK"])
            intent = handler(engine, ent, step_idx, max_ap)
        req = int(intent.meta.get("ap_slots_required", 1))
        if req > slots_left:
            # Insufficient AP for horizontal step: creature still spends attempt without moving
            intent.meta["insufficient_ap"] = True
            intents.append(intent)
            break
        slots_left -= req
        intents.append(intent)

    setattr(ent, "_brain_cursor", cursor % len(brain))
    return intents
