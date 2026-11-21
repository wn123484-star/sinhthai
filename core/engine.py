"""Core 3-Phase Simulation Engine (Scan/Plan -> Resolve/Causality -> Batch Commit). # [ALIFE-T010]"""

from __future__ import annotations

import os
import random
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable

from core.config import Settings
from core.energy_ledger import EnergyAuditResult, EnergyLedger
from core.os_guardian import GuardianStatus, OSGuardian
from core.state_db import EntityRecord, FolderRecord, StateDB, WorldMemoryCache, generate_cell_filename
from core.validator import CORE_EXTENSIONS, compute_sha256, sign_payload, verify_payload_bytes
from core.warden import CapacityDeniedError, SandboxViolation, TheWarden, WallDeniedError, WardenDenied
from entities.base_matter import make_matter_record
from entities.creature import classify_diet_role, compute_dynamic_bmr, create_cell_record, serialize_cell_record
from environment.biome_manager import TOPO_COST_HORIZONTAL, TOPO_COST_VERTICAL, BiomeManager
from environment.climate import ClimateManager, ClimateModifiers
from environment.spawner import Spawner


@dataclass
class ActionIntent:
    op: str
    src_id: str
    dst_id: str = ""
    ap_step: int = 1
    src_max_ap: int = 1
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class IOOperation:
    kind: str  # WRITE, DELETE, MOVE, DECAY_RENAME
    folder: str
    filename: str
    data: bytes = b""
    dst_folder: str = ""
    dst_filename: str = ""
    enforce_capacity: bool = True
    is_pioneer: bool = False


class SimulationEngine:
    """Deterministic 3-phase universe loop with integer energy audit and WAL persistence. # [ALIFE-T010]"""

    def __init__(
        self,
        settings: Settings,
        *,
        seed: int = 42,
        recover: bool = False,
    ) -> None:
        self.settings = settings
        self.rng = random.Random(seed)
        self.warden = TheWarden(settings)
        self.db = StateDB(settings.db_path)
        self.cache = WorldMemoryCache()
        self.ledger = EnergyLedger()
        self.guardian = OSGuardian(settings)
        self.biomes = BiomeManager(settings, self.warden, self.rng)
        self.climate = ClimateManager(settings)
        self.spawner = Spawner(settings, self.warden, self.biomes, self.ledger, self.rng)

        self.tick: int = 0
        self.paused: bool = False
        self.speed_multiplier: int = 1
        self.shutdown_requested: bool = False
        self.is_saving: bool = False
        self.hibernated: bool = False
        self.last_audit: EnergyAuditResult | None = None
        self.last_guardian: GuardianStatus | None = None
        self._queue_seq: int = 0
        self._executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="warden-io")

        # Phase 2 injectable biological plugins (upgraded seamlessly in Phase 2 tasks)
        self.instinct_hook: Callable[[SimulationEngine, EntityRecord, ClimateModifiers], list[ActionIntent]] | None = None
        self.interaction_hook: Callable[[SimulationEngine, ActionIntent, list[IOOperation]], bool] | None = None
        self.reproduce_hook: Callable[[SimulationEngine, ActionIntent, list[IOOperation]], bool] | None = None
        self.speciation_hook: Callable[[SimulationEngine, int], int] | None = None
        self.snapshot_hook: Callable[[SimulationEngine, int], str | None] | None = None
        self.maintenance_hooks: list[Callable[[SimulationEngine, int], None]] = []

        if recover and self._has_existing_state():
            self._recover_from_db()
        else:
            self.initialize_universe()

    def _has_existing_state(self) -> bool:
        row = self.db.conn.execute("SELECT COUNT(*) AS cnt FROM folders").fetchone()
        return bool(row and int(row["cnt"]) > 0)

    def _recover_from_db(self) -> None:
        meta = self.db.load_into_cache(self.cache)
        self.tick = int(meta.get("tick", "0"))
        if "ledger" in meta:
            from core.validator import fast_loads
            self.ledger = EnergyLedger.from_dict(fast_loads(meta["ledger"]))
            self.spawner.ledger = self.ledger
        max_f = 0
        for fid, rec in self.cache.folders.items():
            if rec.level == 1:
                self.biomes.protected_folder_ids.add(fid)
            if fid.startswith("FLD_F"):
                try:
                    max_f = max(max_f, int(fid[5:], 16))
                except ValueError:
                    pass
            if self.warden.is_virtual:
                self.warden.ensure_folder(rec.rel_path)
        self.biomes._folder_seq = max(self.biomes._folder_seq, max_f)
        for ent in self.cache.entities.values():
            if ent.ext == "cell":
                ent.diet_role = classify_diet_role(ent.get_dna().get("digest", [".food"]))
            if self.warden.is_virtual:
                raw = self._materialize_virtual_bytes(ent)
                self.warden.write_file(ent.rel_path, ent.filename, raw, enforce_capacity=False)

    def _materialize_virtual_bytes(self, ent: EntityRecord) -> bytes:
        if ent.ext == "cell":
            raw, _ = serialize_cell_record(ent)
            return raw
        return sign_payload({"id": ent.entity_id, "type": ent.ext, "energy": ent.energy, "trapped_energy": ent.trapped_energy})

    def initialize_universe(self) -> None:
        """Reset workspace/DB and seed Adam & Eve via Spawner.genesis. # [ALIFE-T010]"""
        self.warden.clear_virtual_or_disk_entities()
        self.spawner.genesis(self.cache, tick=0)
        self._record_metrics(tick_ms=0, species_count=len({e.species_hash for e in self.cache.entities.values() if e.ext == "cell"}))
        self.cache.pending_meta["tick"] = "0"
        self.cache.pending_meta["ledger"] = self._ledger_json()
        self.db.flush_cache(self.cache)

    def _ledger_json(self) -> str:
        from core.validator import fast_dumps
        return fast_dumps(self.ledger.to_dict()).decode("utf-8")

    # ------------------------------------------------------------------
    # Phase 1: Scan & Plan (STRICTLY ZERO DISK I/O) # [ALIFE-T010]
    # ------------------------------------------------------------------
    def phase1_scan_plan(self, climate: ClimateModifiers) -> list[ActionIntent]:
        """Scan RAM/SQLite cache only, deduct integer BMR, emit lightweight ActionIntents. # [ALIFE-T010]"""
        intents: list[ActionIntent] = []
        ice_mult = self.guardian.current_bmr_multiplier()
        virus_mult = self.settings.physics.virus_bmr_multiplier
        entities = self.cache.entities

        for eid in list(self.cache.live_cell_ids):
            ent = entities.get(eid)
            if ent is None or ent.ext != "cell" or ent.is_dead:
                continue
            infected = self.tick <= ent.infected_until_tick
            v_mult = virus_mult if infected else 1
            eff_bmr = max(1, ent.bmr * climate.bmr_multiplier * v_mult * ice_mult)
            paid = min(ent.energy, eff_bmr)
            ent.energy -= paid
            ent.updated_tick = self.tick
            ent.disk_dirty = True
            self.ledger.record_bmr(paid)
            self.cache.mark_entity_dirty(eid)

            if ent.energy <= 0:
                intents.append(ActionIntent(op="STARVE_DECAY", src_id=eid, dst_id=eid, ap_step=0, src_max_ap=1))
                continue

            if self.instinct_hook is not None:
                intents.extend(self.instinct_hook(self, ent, climate))
            else:
                intents.extend(self._default_phase1_instincts(ent))
        return intents

    def _default_phase1_instincts(self, ent: EntityRecord) -> list[ActionIntent]:
        dna = ent.get_dna()
        brain = dna.get("brain", ["EAT", "RANDOM_WALK"])
        max_ap = max(1, min(5, int(dna.get("max_ap", 1))))
        digest = set(dna.get("digest", [".food"]))
        out: list[ActionIntent] = []
        cursor = getattr(ent, "_brain_cursor", 0)
        for step_idx in range(1, max_ap + 1):
            token = brain[cursor % len(brain)]
            cursor += 1
            dst_id = ""
            if token == "EAT":
                dst_id = self._pick_food_target(ent, digest)
            out.append(ActionIntent(op=token, src_id=ent.entity_id, dst_id=dst_id, ap_step=step_idx, src_max_ap=max_ap))
        setattr(ent, "_brain_cursor", cursor % max(1, len(brain)))
        return out

    def _pick_food_target(self, ent: EntityRecord, digest: set[str]) -> str:
        entities = self.cache.entities
        for eid in self.cache.folder_entities.get(ent.folder_id, ()):
            if eid == ent.entity_id:
                continue
            other = entities.get(eid)
            if other is None or other.is_dead:
                continue
            if f".{other.ext}" in digest:
                return eid
        return ""

    # ------------------------------------------------------------------
    # Phase 2: Resolve & Causality (Shuffle, max_ap, Anti-Zombie) # [ALIFE-T011]
    # ------------------------------------------------------------------
    def phase2_resolve(self, intents: list[ActionIntent]) -> list[IOOperation]:
        """Apply Quantum Entropy shuffle, max_ap contention, and Anti-Zombie death flag. # [ALIFE-T011]"""
        starve_first = [it for it in intents if it.op == "STARVE_DECAY"]
        active = [it for it in intents if it.op != "STARVE_DECAY"]
        self.rng.shuffle(active)
        # Keep AP step progression ordered while letting higher max_ap win ties on same step
        indexed = list(enumerate(active))
        indexed.sort(key=lambda pair: (pair[1].ap_step, -pair[1].src_max_ap, pair[0]))

        dead_ids: set[str] = set()
        claimed_targets: set[str] = set()
        io_ops: list[IOOperation] = []

        for intent in starve_first:
            self._convert_cell_to_dung(intent.src_id, dead_ids, io_ops, evap_kind="decay")

        for _, intent in indexed:
            src = self.cache.entities.get(intent.src_id)
            if src is None or src.is_dead or intent.src_id in dead_ids or src.energy <= 0:
                continue
            # Pay exponential AP fatigue: 2^(ap_step - 1)
            ap_cost = 1 << max(0, intent.ap_step - 1)
            paid_ap = min(src.energy, ap_cost)
            src.energy -= paid_ap
            src.updated_tick = self.tick
            src.disk_dirty = True
            self.ledger.record_fatigue(paid_ap)
            self.cache.mark_entity_dirty(src.entity_id)

            if src.energy <= 0:
                self._convert_cell_to_dung(src.entity_id, dead_ids, io_ops, evap_kind="decay")
                continue

            self._dispatch_resolved_intent(intent, src, dead_ids, claimed_targets, io_ops)
            if src.entity_id in self.cache.entities and src.energy <= 0 and not src.is_dead:
                self._convert_cell_to_dung(src.entity_id, dead_ids, io_ops, evap_kind="decay")
        return io_ops

    def _dispatch_resolved_intent(
        self,
        intent: ActionIntent,
        src: EntityRecord,
        dead_ids: set[str],
        claimed_targets: set[str],
        io_ops: list[IOOperation],
    ) -> None:
        if intent.op == "EAT":
            self._resolve_eat(intent, src, dead_ids, claimed_targets, io_ops)
        elif intent.op == "REPRODUCE":
            if self.reproduce_hook is not None and self.reproduce_hook(self, intent, io_ops):
                return
            self._resolve_default_reproduce(src, io_ops)
        elif intent.op in ("MOVE_UP", "MOVE_DOWN", "MOVE_SIDE", "FOLLOW_PHEROMONE", "RANDOM_WALK"):
            self._resolve_move(intent, src, io_ops)
        elif intent.op == "DIG":
            self._resolve_dig(src)
        elif intent.op == "EMIT_PHEROMONE":
            self._resolve_emit_pheromone(src, dead_ids, io_ops)

    def _resolve_eat(
        self,
        intent: ActionIntent,
        src: EntityRecord,
        dead_ids: set[str],
        claimed_targets: set[str],
        io_ops: list[IOOperation],
    ) -> None:
        if self.interaction_hook is not None:
            if intent.dst_id and intent.dst_id in claimed_targets:
                return
            if self.interaction_hook(self, intent, io_ops):
                if intent.dst_id:
                    claimed_targets.add(intent.dst_id)
                return

        if not intent.dst_id or intent.dst_id in claimed_targets or intent.dst_id in dead_ids:
            return
        dst = self.cache.entities.get(intent.dst_id)
        if dst is None or dst.is_dead or dst.folder_id != src.folder_id:
            return
        digest = set(src.get_dna().get("digest", [".food"]))
        if f".{dst.ext}" not in digest:
            return

        claimed_targets.add(dst.entity_id)
        self._apply_digestion_math(src, dst, dead_ids, io_ops)

    def _apply_digestion_math(
        self,
        predator: EntityRecord,
        prey: EntityRecord,
        dead_ids: set[str],
        io_ops: list[IOOperation],
    ) -> None:
        """Pure integer 70-30 + efficiency_pct digestion preserving delta == 0. # [ALIFE-T011]"""
        phys = self.settings.physics
        eff_pct = int(predator.get_dna().get("efficiency_pct", 55))
        max_e = phys.max_cell_energy
        source_e = prey.energy if prey.ext != "cell" and not prey.is_inert else (prey.trapped_energy if prey.is_inert else prey.energy)

        if prey.ext == "cell":
            dung_e = (source_e * phys.dung_decay_pct) // 100
            max_extractable = (source_e * phys.absorption_cap_pct) // 100
            gained_raw = (max_extractable * eff_pct) // 100
            new_e = min(max_e, predator.energy + gained_raw)
            actual_gained = new_e - predator.energy
            overflow = gained_raw - actual_gained
            transfer_loss = source_e - dung_e - gained_raw
            predator.energy = new_e
            predator.disk_dirty = True
            self.cache.mark_entity_dirty(predator.entity_id)
            self.ledger.record_digest_loss(transfer_loss)
            self.ledger.record_overflow_loss(overflow)
            dead_ids.add(prey.entity_id)
            self._transform_eaten_cell_to_dung(prey, dung_e, io_ops)
            return

        max_extractable = (source_e * phys.absorption_cap_pct) // 100
        gained_raw = (max_extractable * eff_pct) // 100
        new_e = min(max_e, predator.energy + gained_raw)
        actual_gained = new_e - predator.energy
        overflow = gained_raw - actual_gained
        transfer_loss = source_e - gained_raw
        predator.energy = new_e
        predator.disk_dirty = True
        self.cache.mark_entity_dirty(predator.entity_id)
        self.ledger.record_digest_loss(transfer_loss)
        self.ledger.record_overflow_loss(overflow)
        dead_ids.add(prey.entity_id)
        prey.is_dead = 1
        self.cache.remove_entity(prey.entity_id)
        io_ops.append(IOOperation(kind="DELETE", folder=prey.rel_path, filename=prey.filename))

    def _transform_eaten_cell_to_dung(self, prey: EntityRecord, dung_energy: int, io_ops: list[IOOperation]) -> None:
        prey.is_dead = 1
        old_folder, old_name = prey.rel_path, prey.filename
        self.cache.remove_entity(prey.entity_id)
        folder = self.cache.folders.get(prey.folder_id)
        if folder is None:
            self.ledger.record_decay_evap(dung_energy)
            io_ops.append(IOOperation(kind="DELETE", folder=old_folder, filename=old_name))
            return
        dung_rec, raw = make_matter_record(
            self.cache,
            folder,
            ext="dung",
            energy=dung_energy,
            tick=self.tick,
            physics=self.settings.physics,
            rng=self.rng,
            source_id=prey.entity_id,
            pos_x=prey.pos_x,
            pos_y=prey.pos_y,
        )
        self.cache.upsert_entity(dung_rec)
        io_ops.append(
            IOOperation(
                kind="DECAY_RENAME",
                folder=old_folder,
                filename=old_name,
                dst_folder=folder.rel_path,
                dst_filename=dung_rec.filename,
                data=raw,
            )
        )

    def _convert_cell_to_dung(
        self,
        cell_id: str,
        dead_ids: set[str],
        io_ops: list[IOOperation],
        *,
        evap_kind: str = "decay",
    ) -> None:
        ent = self.cache.entities.get(cell_id)
        if ent is None or ent.is_dead or ent.ext != "cell":
            return
        dead_ids.add(cell_id)
        ent.is_dead = 1
        rem = max(0, int(ent.energy))
        dung_e = (rem * self.settings.physics.dung_decay_pct) // 100
        lost = rem - dung_e
        if evap_kind == "tamper":
            self.ledger.record_tamper_evap(lost)
        else:
            self.ledger.record_decay_evap(lost)

        old_folder, old_name = ent.rel_path, ent.filename
        folder = self.cache.folders.get(ent.folder_id)
        self.cache.remove_entity(cell_id)
        if folder is None:
            self.ledger.record_decay_evap(dung_e)
            io_ops.append(IOOperation(kind="DELETE", folder=old_folder, filename=old_name))
            return

        dung_rec, raw = make_matter_record(
            self.cache,
            folder,
            ext="dung",
            energy=dung_e,
            tick=self.tick,
            physics=self.settings.physics,
            rng=self.rng,
            source_id=cell_id,
            pos_x=ent.pos_x,
            pos_y=ent.pos_y,
        )
        self.cache.upsert_entity(dung_rec)
        io_ops.append(
            IOOperation(
                kind="DECAY_RENAME",
                folder=old_folder,
                filename=old_name,
                dst_folder=folder.rel_path,
                dst_filename=dung_rec.filename,
                data=raw,
            )
        )

    def _resolve_default_reproduce(self, mother: EntityRecord, io_ops: list[IOOperation]) -> bool:
        if len(self.cache.entities) >= self.settings.max_files:
            return False
        folder = self.cache.folders.get(mother.folder_id)
        if folder is None:
            return False
        phys = self.settings.physics
        child_energy = (mother.energy * phys.reproduce_share_pct) // 100
        child_dna = dict(mother.get_dna())
        child_bmr = compute_dynamic_bmr(child_dna, phys.base_bmr)
        if child_energy < phys.reproduce_survival_ticks * child_bmr:
            return False

        pioneer = self._is_pioneer_for_folder(child_dna, folder)
        try:
            self.warden.check_folder_entry(folder.rel_path, folder.file_count, self.tick, is_pioneer_scavenger=pioneer)
        except CapacityDeniedError:
            return False

        self._queue_seq += 1
        mother.energy -= child_energy
        mother.disk_dirty = True
        self.cache.mark_entity_dirty(mother.entity_id)

        child_rec, raw = create_cell_record(
            self.cache,
            folder,
            dna=child_dna,
            energy=child_energy,
            tick=self.tick,
            physics=phys,
            rng=self.rng,
            parent_m=mother.entity_id,
            parent_f=mother.entity_id,
            generation=mother.generation + 1,
            queue_index=self._queue_seq,
        )
        self.cache.upsert_entity(child_rec)
        io_ops.append(
            IOOperation(
                kind="WRITE",
                folder=folder.rel_path,
                filename=child_rec.filename,
                data=raw,
                enforce_capacity=False,
            )
        )
        return True

    def _is_pioneer_for_folder(self, dna: dict[str, Any], folder: FolderRecord) -> bool:
        digest = {d.lstrip(".") for d in dna.get("digest", [])}
        inert_exts = {e.ext for e in self.cache.folder_entity_list(folder.folder_id) if e.is_inert}
        return bool(digest & inert_exts)

    def _resolve_move(self, intent: ActionIntent, src: EntityRecord, io_ops: list[IOOperation]) -> None:
        if intent.meta.get("insufficient_ap"):
            return
        cur = self.cache.folders.get(src.folder_id)
        if cur is None:
            return
        dst_folder: FolderRecord | None = None
        if intent.op == "MOVE_UP" and cur.parent_id:
            dst_folder = self.cache.folders.get(cur.parent_id)
        elif intent.op == "MOVE_DOWN":
            children = self.biomes.get_children(self.cache, cur.folder_id)
            if children:
                dst_folder = self.rng.choice(children)
        elif intent.op == "MOVE_SIDE":
            siblings = self.biomes.get_siblings(self.cache, cur.folder_id)
            if siblings:
                dst_folder = self.rng.choice(siblings)
        elif intent.op == "FOLLOW_PHEROMONE":
            if intent.dst_id and intent.dst_id in self.cache.folders:
                dst_folder = self.cache.folders[intent.dst_id]
            else:
                cands = [
                    f for f in self.biomes.visible_folders(self.cache, cur.folder_id, int(src.get_dna().get("vision", 1)))
                    if f.folder_id != cur.folder_id
                ]
                if cands:
                    best = max(cands, key=lambda f: f.pheromone)
                    if best.pheromone > 0 and best.pheromone >= cur.pheromone:
                        dst_folder = best
        elif intent.op == "RANDOM_WALK":
            pool = self.biomes.get_children(self.cache, cur.folder_id) + self.biomes.get_siblings(self.cache, cur.folder_id)
            if cur.parent_id and cur.parent_id in self.cache.folders:
                pool.append(self.cache.folders[cur.parent_id])
            if pool:
                dst_folder = self.rng.choice(pool)
            else:
                src.pos_x = round(max(0.08, min(0.92, src.pos_x + self.rng.uniform(-0.12, 0.12))), 4)
                src.pos_y = round(max(0.08, min(0.92, src.pos_y + self.rng.uniform(-0.12, 0.12))), 4)
                self.cache.mark_entity_dirty(src.entity_id)

        if dst_folder is None or dst_folder.folder_id == cur.folder_id:
            return
        pioneer = self._is_pioneer_for_folder(src.get_dna(), dst_folder)
        try:
            self.warden.check_folder_entry(dst_folder.rel_path, dst_folder.file_count, self.tick, is_pioneer_scavenger=pioneer)
        except CapacityDeniedError:
            return
        old_rel = src.rel_path
        src.folder_id = dst_folder.folder_id
        src.rel_path = dst_folder.rel_path
        src.pos_x = round(self.rng.uniform(0.15, 0.85), 4)
        src.pos_y = round(self.rng.uniform(0.15, 0.85), 4)
        self.cache.upsert_entity(src)
        io_ops.append(
            IOOperation(
                kind="MOVE",
                folder=old_rel,
                filename=src.filename,
                dst_folder=dst_folder.rel_path,
                dst_filename=src.filename,
                enforce_capacity=False,
            )
        )

    def _resolve_dig(self, src: EntityRecord) -> None:
        cur = self.cache.folders.get(src.folder_id)
        if cur is None or len(self.cache.folders) >= 48:
            return
        try:
            self.biomes.create_folder(self.cache, parent_id=cur.folder_id, biome=cur.biome, pheromone=0)
        except WardenDenied:
            # L5 wall or path limit hit: creature still paid AP fatigue with 0 new folder
            return

    def _resolve_emit_pheromone(self, src: EntityRecord, dead_ids: set[str], io_ops: list[IOOperation]) -> None:
        folder = self.cache.folders.get(src.folder_id)
        if folder is None:
            return
        tax = min(src.energy, self.settings.physics.pheromone_energy_tax)
        src.energy -= tax
        src.disk_dirty = True
        self.ledger.record_pher_tax(tax)
        self.cache.mark_entity_dirty(src.entity_id)
        self.biomes.add_pheromone(self.cache, folder.folder_id, 5)
        if len(self.cache.entities) < self.settings.max_files:
            try:
                self.warden.check_folder_entry(folder.rel_path, folder.file_count, self.tick)
                pher_rec, raw = make_matter_record(
                    self.cache,
                    folder,
                    ext="pher",
                    energy=0,
                    tick=self.tick,
                    physics=self.settings.physics,
                    rng=self.rng,
                    source_id=src.entity_id,
                    pos_x=src.pos_x,
                    pos_y=src.pos_y,
                )
                self.cache.upsert_entity(pher_rec)
                io_ops.append(IOOperation(kind="WRITE", folder=folder.rel_path, filename=pher_rec.filename, data=raw, enforce_capacity=False))
            except CapacityDeniedError:
                pass
        if src.energy <= 0:
            self._convert_cell_to_dung(src.entity_id, dead_ids, io_ops, evap_kind="decay")

    # ------------------------------------------------------------------
    # Phase 3: Batched I/O Commit + Single Transaction SQLite WAL # [ALIFE-T012]
    # ------------------------------------------------------------------
    def phase3_commit(self, io_ops: list[IOOperation], *, flush_db: bool = True) -> None:
        """Execute batched file operations through TheWarden and commit SQLite WAL. # [ALIFE-T012]"""
        batch_size = max(1, self.settings.batch_size)
        for i in range(0, len(io_ops), batch_size):
            chunk = io_ops[i : i + batch_size]
            seen_names: set[str] = set()
            has_conflict_or_move = False
            for op in chunk:
                if op.kind in ("MOVE", "DECAY_RENAME") or op.filename in seen_names:
                    has_conflict_or_move = True
                    break
                seen_names.add(op.filename)
            if len(chunk) >= 64 and not has_conflict_or_move:
                list(self._executor.map(self._exec_single_io, chunk))
            else:
                for op in chunk:
                    self._exec_single_io(op)

        if self.tick % max(1, self.settings.cell_disk_sync_interval) == 0:
            self.sync_dirty_cells_to_disk()

        if flush_db:
            self.cache.pending_meta["tick"] = str(self.tick)
            self.cache.pending_meta["ledger"] = self._ledger_json()
            self.db.flush_cache(self.cache)

    def _exec_single_io(self, op: IOOperation) -> None:
        if op.kind == "WRITE":
            self.warden.write_file(
                op.folder,
                op.filename,
                op.data,
                current_tick=self.tick,
                enforce_capacity=op.enforce_capacity,
                is_pioneer_scavenger=op.is_pioneer,
            )
        elif op.kind == "DELETE":
            self.warden.delete_file(op.folder, op.filename)
        elif op.kind == "MOVE":
            if self.warden.file_exists(op.folder, op.filename):
                self.warden.move_file(
                    op.folder,
                    op.filename,
                    op.dst_folder,
                    op.dst_filename or op.filename,
                    current_tick=self.tick,
                    is_pioneer_scavenger=op.is_pioneer,
                )
        elif op.kind == "DECAY_RENAME":
            self.warden.delete_file(op.folder, op.filename)
            self.warden.write_file(
                op.dst_folder,
                op.dst_filename,
                op.data,
                current_tick=self.tick,
                enforce_capacity=False,
            )

    def sync_dirty_cells_to_disk(self) -> int:
        """Flush all modified living .cell JSON+SHA-256 records to disk/VFS. # [ALIFE-T012]"""
        flushed = 0
        entities = self.cache.entities
        for eid in list(self.cache.live_cell_ids):
            ent = entities.get(eid)
            if ent is not None and ent.ext == "cell" and not ent.is_dead and ent.disk_dirty:
                raw, _ = serialize_cell_record(ent)
                self.warden.write_file(ent.rel_path, ent.filename, raw, current_tick=self.tick, enforce_capacity=False)
                self.cache.mark_entity_dirty(eid)
                flushed += 1
        return flushed

    # ------------------------------------------------------------------
    # Periodic Background Tasks (1 / 100 / 500 / 1000 / 5000 ticks) # [ALIFE-T014]
    # ------------------------------------------------------------------
    def _expire_short_ttl(self, exts: tuple[str, ...]) -> int:
        removed = 0
        if exts == ("pher",):
            if not self.cache.pher_ids:
                return 0
            candidates = [self.cache.entities[eid] for eid in list(self.cache.pher_ids) if eid in self.cache.entities]
        else:
            candidates = list(self.cache.entities.values())
        for ent in candidates:
            if ent.ext in exts and ent.expires_tick > 0 and self.tick >= ent.expires_tick:
                if ent.energy > 0:
                    self.ledger.record_ttl_evap(ent.energy)
                self.cache.remove_entity(ent.entity_id)
                self.warden.delete_file(ent.rel_path, ent.filename)
                removed += 1
        return removed

    def _run_inert_erosion(self) -> int:
        """Deduct inert durability every 100 ticks and erode 2-5% overdue waste. # [ALIFE-T014]"""
        if not self.cache.inert_ids:
            return 0
        inerts = [self.cache.entities[eid] for eid in list(self.cache.inert_ids) if eid in self.cache.entities]
        if not inerts:
            return 0
        for ent in inerts:
            ent.durability = max(0, ent.durability - self.settings.maintenance.audit_interval)
            self.cache.mark_entity_dirty(ent.entity_id)
        overdue = [e for e in inerts if e.durability <= 0]
        if not overdue:
            return 0
        pct = self.rng.randint(self.settings.maintenance.inert_erosion_min_pct, self.settings.maintenance.inert_erosion_max_pct)
        drop_n = max(1, (len(overdue) * pct) // 100)
        eroded = 0
        for ent in overdue[:drop_n]:
            if ent.trapped_energy > 0:
                self.ledger.record_erosion_evap(ent.trapped_energy)
            self.cache.remove_entity(ent.entity_id)
            self.warden.delete_file(ent.rel_path, ent.filename)
            eroded += 1
        return eroded

    def _run_tamper_audit_5pct(self) -> int:
        """Sample 5% of .cell files on disk/VFS and decay tampered files to .dung. # [ALIFE-T014]"""
        self.sync_dirty_cells_to_disk()
        cells = [self.cache.entities[eid] for eid in self.cache.live_cell_ids if eid in self.cache.entities]
        if not cells:
            return 0
        sample_n = max(1, (len(cells) * self.settings.maintenance.tamper_sample_pct) // 100)
        sampled = self.rng.sample(cells, min(sample_n, len(cells)))
        tampered = 0
        dead_ids: set[str] = set()
        io_ops: list[IOOperation] = []
        for ent in sampled:
            try:
                raw = self.warden.read_file(ent.rel_path, ent.filename)
                ok, _ = verify_payload_bytes(raw)
            except FileNotFoundError:
                ok = False
            if not ok:
                self._convert_cell_to_dung(ent.entity_id, dead_ids, io_ops, evap_kind="tamper")
                tampered += 1
        for op in io_ops:
            self._exec_single_io(op)
        return tampered

    def run_energy_audit(self) -> EnergyAuditResult:
        """Verify E_cur == E_init + E_spawn - E_bmr - E_digest - E_evap; trim anomalies. # [ALIFE-T013]"""
        actual = self.cache.total_universe_energy()
        res = self.ledger.audit(self.tick, actual)
        if res.delta > 0:
            # Trim unexpected surplus energy from highest-energy entities
            excess = res.delta
            for ent in sorted(self.cache.entities.values(), key=lambda e: -e.energy):
                if excess <= 0:
                    break
                cut = min(ent.energy, excess)
                ent.energy -= cut
                excess -= cut
                ent.disk_dirty = True
                self.cache.mark_entity_dirty(ent.entity_id)
            res.trimmed_amount = res.delta
            res = self.ledger.audit(self.tick, self.cache.total_universe_energy())
            res.trimmed_amount = excess
        self.last_audit = res
        return res

    def _run_maintenance(self, status: GuardianStatus) -> None:
        m = self.settings.maintenance
        # Short-lived .pher (TTL=15) evaporates promptly every tick
        self._expire_short_ttl(("pher",))
        self.warden.expire_buffers(self.tick)

        if self.tick > 0 and self.tick % m.audit_interval == 0:
            self._expire_short_ttl(("food", "dung"))
            self._run_tamper_audit_5pct()
            self._run_inert_erosion()
            self.biomes.decay_and_sync_pheromones(self.cache)
            self.biomes.update_wasteland_flags(self.cache)

        if self.tick > 0 and self.tick % m.disk_check_interval == 0:
            _, _, _, hib = self.guardian.check_disk_space()
            if hib:
                self.hibernated = True

        if self.tick > 0 and self.tick % m.evaporate_prune_interval == 0:
            self._expire_short_ttl(("food", "dung", "virx"))
            # Purge any remaining 0-durability inert waste at 1000-tick cleanup
            for ent in [e for e in self.cache.entities.values() if e.is_inert and e.durability <= 0]:
                if ent.trapped_energy > 0:
                    self.ledger.record_erosion_evap(ent.trapped_energy)
                self.cache.remove_entity(ent.entity_id)
                self.warden.delete_file(ent.rel_path, ent.filename)
            self.biomes.prune_empty(self.cache)

        if self.tick > 0 and self.tick % m.audit_interval == 0:
            self.run_energy_audit()

        for hook in self.maintenance_hooks:
            hook(self, self.tick)

        if self.speciation_hook is not None and self.tick > 0 and self.tick % 25 == 0:
            self.speciation_hook(self, self.tick)

        if self.snapshot_hook is not None and self.tick > 0 and self.tick % m.snapshot_interval == 0:
            self.sync_dirty_cells_to_disk()
            self.db.flush_cache(self.cache)
            self.snapshot_hook(self, self.tick)

    def _cmd_collapse_folder(self, payload: dict[str, Any]) -> None:
        target_fid = str(payload.get("folder_id", ""))
        if not target_fid:
            cands = [f for f in self.cache.folders.values() if f.level >= 2]
            if cands:
                target_fid = max(cands, key=lambda f: f.level).folder_id
        if target_fid:
            self.biomes.collapse_folder(self.cache, target_fid, self.tick)

    def _cmd_snapshot_now(self, _payload: dict[str, Any]) -> None:
        if self.snapshot_hook is not None:
            self.sync_dirty_cells_to_disk()
            self.db.flush_cache(self.cache)
            self.snapshot_hook(self, self.tick)

    def _process_god_commands(self) -> None:
        cmds = self.db.fetch_pending_god_commands()
        if not cmds:
            return
        dispatch: dict[str, Callable[[dict[str, Any]], None]] = {
            "PAUSE": lambda _p: setattr(self, "paused", True),
            "RESUME": lambda _p: setattr(self, "paused", False),
            "SET_SPEED": lambda p: setattr(self, "speed_multiplier", max(1, min(50, int(p.get("speed", 1))))),
            "RAIN_FOOD": lambda p: self.spawner.god_rain_food(self.cache, self.tick, count=int(p.get("count", 25)), energy_each=int(p.get("energy", 120))),
            "SET_CLIMATE": lambda p: self.climate.set_forced_season(str(p.get("season", "WINTER")), self.tick, int(p.get("duration", 200))),
            "TRIGGER_ICE_AGE": lambda p: (setattr(self.guardian, "forced_ice_age", bool(p.get("active", True))), self.guardian.evaluate_population(len(self.cache.entities))),
            "COLLAPSE_FOLDER": self._cmd_collapse_folder,
            "SNAPSHOT_NOW": self._cmd_snapshot_now,
        }
        done_ids: list[int] = []
        for item in cmds:
            handler = dispatch.get(item["command"].upper())
            if handler is not None:
                handler(item["payload"])
            done_ids.append(item["cmd_id"])
        self.db.mark_god_commands_done(done_ids, self.tick)

    def _record_metrics(self, *, tick_ms: int, species_count: int) -> None:
        herb = pred = scav = food = dung = pher = virx = inert = 0
        total_e = 0
        for e in self.cache.entities.values():
            total_e += e.energy + e.trapped_energy
            if e.ext == "cell":
                role = e.diet_role or classify_diet_role(e.get_dna().get("digest", [".food"]))
                if role == "predator":
                    pred += 1
                elif role == "scavenger":
                    scav += 1
                else:
                    herb += 1
            elif e.ext == "food":
                food += 1
            elif e.ext == "dung":
                dung += 1
            elif e.ext == "pher":
                pher += 1
            elif e.ext == "virx":
                virx += 1
            elif e.is_inert:
                inert += 1
        self.cache.pending_metrics.append(
            (
                self.tick,
                len(self.cache.entities),
                herb + pred + scav,
                herb,
                pred,
                scav,
                food,
                dung,
                pher,
                virx,
                inert,
                total_e,
                1 if self.guardian.ice_age_active else 0,
                self.climate.current_season,
                int(tick_ms),
                species_count,
            )
        )

    def step(self) -> GuardianStatus:
        """Advance universe by exactly 1 Tick across Phases 1 -> 2 -> 3. # [ALIFE-T010]"""
        t0 = time.perf_counter()
        self._process_god_commands()
        self.tick += 1
        climate_mod = self.climate.update(self.tick)
        status = self.guardian.inspect(len(self.cache.entities), check_disk=False)
        self.last_guardian = status

        self.spawner.spawn_periodic(self.cache, self.tick, climate_mod, len(self.cache.entities))
        intents = self.phase1_scan_plan(climate_mod)
        io_ops = self.phase2_resolve(intents)
        self.phase3_commit(io_ops, flush_db=False)
        self._run_maintenance(status)

        tick_ms = int((time.perf_counter() - t0) * 1000)
        species_count = len({e.species_hash for e in self.cache.entities.values() if e.ext == "cell"})
        self._record_metrics(tick_ms=tick_ms, species_count=species_count)
        self.cache.pending_meta["tick"] = str(self.tick)
        self.cache.pending_meta["ledger"] = self._ledger_json()
        self.db.flush_cache(self.cache)
        return status

    def run_ticks(self, count: int, *, sleep_governed: bool = False) -> list[GuardianStatus]:
        statuses: list[GuardianStatus] = []
        for _ in range(count):
            if self.shutdown_requested or self.hibernated:
                break
            st = self.step()
            statuses.append(st)
            if sleep_governed and st.tick_delay_ms > 0:
                delay_s = (st.tick_delay_ms / 1000.0) / max(1, self.speed_multiplier)
                time.sleep(delay_s)
        return statuses

    def close(self) -> None:
        self.sync_dirty_cells_to_disk()
        self.cache.pending_meta["tick"] = str(self.tick)
        self.cache.pending_meta["ledger"] = self._ledger_json()
        self.db.flush_cache(self.cache)
        self._executor.shutdown(wait=True)
        self.db.close()
