"""Core 3-Phase Simulation Engine (Scan/Plan -> Resolve/Causality -> Batch Commit). # [ALIFE-T010]"""

from __future__ import annotations

import os
import random
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from core.config import Settings
from core.energy_ledger import EnergyAuditResult, EnergyLedger
from core.os_guardian import GuardianStatus, OSGuardian
from core.runtime_controls import RuntimeControls, load_persisted_controls, save_persisted_controls
from core.state_db import EntityRecord, FolderRecord, StateDB, WorldMemoryCache, generate_cell_filename
from core.telemetry import TelemetryCollector
from core.validator import CORE_EXTENSIONS, compute_sha256, fast_dumps, sign_payload, verify_payload_bytes
from core.warden import CapacityDeniedError, SandboxViolation, TheWarden, WallDeniedError, WardenDenied
from entities.base_matter import make_matter_record
from entities.creature import classify_diet_role, compute_dynamic_bmr, create_cell_record, serialize_cell_record
from environment.biome_manager import TOPO_COST_HORIZONTAL, TOPO_COST_VERTICAL, BiomeManager
from environment.climate import ClimateManager, ClimateModifiers
from environment.corridor_manager import CorridorManager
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
        self.corridors = CorridorManager(self.biomes, self.rng)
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
        self.telemetry = TelemetryCollector(settings.workspace_root, settings.db_path)
        self.extinction_logged: bool = False
        self.live_tick_rate_ms: int | None = None
        self.live_mutation_rate_pct: int | None = None
        self.runtime_controls = RuntimeControls()
        self.governor: Any = None
        self._queue_seq: int = 0
        self._executor = ThreadPoolExecutor(max_workers=12, thread_name_prefix="warden-io")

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
        self._load_runtime_controls()

    def _load_runtime_controls(self) -> None:
        """Restore persisted Pause, Speed (1x/5x/20x), Tuning & Climate across restarts/reloads. # [ALIFE-V6-CTRL]"""
        row = self.db.conn.execute("SELECT meta_value FROM simulation_meta WHERE meta_key = 'runtime_controls'").fetchone()
        meta_raw = str(row["meta_value"]) if row else ""
        ctrl = load_persisted_controls(self.settings.backup_dir, meta_raw)
        self.runtime_controls = ctrl
        self.paused = ctrl.is_paused
        self.speed_multiplier = ctrl.speed_multiplier
        if ctrl.tick_rate_ms is not None:
            self.live_tick_rate_ms = ctrl.tick_rate_ms
        if ctrl.mutation_rate_pct is not None:
            self.live_mutation_rate_pct = ctrl.mutation_rate_pct
        if ctrl.food_spawn_per_biome is not None:
            self.spawner.food_spawn_override = ctrl.food_spawn_per_biome
        if ctrl.food_energy_override is not None:
            self.spawner.food_energy_override = ctrl.food_energy_override
        if ctrl.virx_interval_override is not None:
            self.spawner.virx_interval_override = ctrl.virx_interval_override
        if ctrl.climate_cycle_override is not None:
            self.climate.cycle_override = ctrl.climate_cycle_override
        if ctrl.climate_override and ctrl.climate_until_tick > self.tick:
            self.climate.set_forced_season(ctrl.climate_override, self.tick, ctrl.climate_until_tick - self.tick)
        if ctrl.forced_ice_age:
            self.guardian.forced_ice_age = True
            self.guardian.evaluate_population(len(self.cache.entities))
        self._persist_runtime_controls(flush_now=True)

    def _persist_runtime_controls(self, *, flush_now: bool = False) -> None:
        """Atomically persist all 12+ runtime & environment controls to Backup JSON & SQLite WAL meta. # [ALIFE-V7-CTRL]"""
        c = self.runtime_controls
        c.is_paused = bool(self.paused)
        c.speed_multiplier = max(1, min(50, int(self.speed_multiplier)))
        c.tick_rate_ms = self.live_tick_rate_ms
        c.mutation_rate_pct = self.live_mutation_rate_pct
        c.food_spawn_per_biome = self.spawner.food_spawn_override
        c.food_energy_override = self.spawner.food_energy_override
        c.virx_interval_override = self.spawner.virx_interval_override
        c.climate_cycle_override = self.climate.cycle_override
        c.forced_ice_age = bool(self.guardian.forced_ice_age)
        c.updated_tick = int(self.tick)
        raw = save_persisted_controls(self.settings.backup_dir, c)
        self.cache.pending_meta["runtime_controls"] = raw
        if flush_now:
            self.db.flush_cache(self.cache)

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
        self.corridors.sync_sequence_from_cache(self.cache)
        if "discovered_traits" in meta:
            try:
                from core.validator import fast_loads
                dt = fast_loads(meta["discovered_traits"])
                if isinstance(dt, list):
                    self.cache.discovered_traits.update(str(x) for x in dt)
            except (ValueError, TypeError):
                pass
        if "v8_stats" in meta:
            try:
                from core.validator import fast_loads
                st = fast_loads(meta["v8_stats"])
                if isinstance(st, dict):
                    self.cache.hgt_transfers_total = int(st.get("hgt_transfers_total", 0))
                    self.cache.corridor_flux_total = int(st.get("corridor_flux_total", 0))
                    self.cache.hybrid_births_total = int(st.get("hybrid_births_total", 0))
            except (ValueError, TypeError):
                pass
        ghost_ids: list[str] = []
        for ent in list(self.cache.entities.values()):
            if ent.ext == "cell":
                ent.diet_role = classify_diet_role(ent.get_dna().get("digest", [".food"]))
            if self.warden.is_virtual:
                if ent.folder_id in self.cache.folders:
                    raw = self._materialize_virtual_bytes(ent)
                    self.warden.write_file(ent.rel_path, ent.filename, raw, enforce_capacity=False)
            elif not self.warden.file_exists(ent.rel_path, ent.filename):
                # Purge stale ghost rows left in SQLite from an older wiped workspace
                ghost_ids.append(ent.entity_id)
        for gid in ghost_ids:
            self.cache.remove_entity(gid)
        self.biomes.rescue_stranded_entities(self.cache, self.tick, serialize_cell_record)
        actual_e = self.cache.total_universe_energy()
        expected_e = self.ledger.audit(self.tick, actual_e).expected
        if expected_e > actual_e:
            self.ledger.record_tamper_evap(expected_e - actual_e)
        elif actual_e > expected_e:
            self.ledger.record_spawn(actual_e - expected_e)
        self.cache.pending_meta["ledger"] = self._ledger_json()
        self.db.flush_cache(self.cache)
        self.db.reconcile_with_cache(self.cache)

    def _materialize_virtual_bytes(self, ent: EntityRecord) -> bytes:
        if ent.ext == "cell":
            raw, _ = serialize_cell_record(ent)
            return raw
        return sign_payload({"id": ent.entity_id, "type": ent.ext, "energy": ent.energy, "trapped_energy": ent.trapped_energy})

    def initialize_universe(self) -> None:
        """Reset workspace/DB and seed Adam & Eve via Spawner.genesis. # [ALIFE-V2-T006]"""
        self.extinction_logged = False
        self.warden.clear_virtual_or_disk_entities()
        self.db.reset_all_tables()
        stats = self.spawner.genesis(self.cache, tick=0)
        cor_n = self.corridors.seed_initial_ecotones(self.cache, tick=0) if self.runtime_controls.corridors_enabled else 0
        for f in list(self.cache.folders.values()):
            if f.biome == "ECOTONE":
                for _ in range(3):
                    self.spawner._spawn_single_matter(self.cache, f, "food", self.settings.physics.default_food_energy, 0, is_init=True, subtype="BIOF")
        self.cache.log_event(
            0,
            "GENESIS",
            "INFO",
            f"Khởi tạo Vũ trụ v8: {stats['folders']} hang, {cor_n} hành lang giao thoa, {stats['cells']} Thủy tổ, {stats['food']} .food",
        )
        self._record_metrics(tick_ms=0, species_count=len({e.species_hash for e in self.cache.entities.values() if e.ext == "cell"}))
        self.cache.pending_meta["tick"] = "0"
        self.cache.pending_meta["ledger"] = self._ledger_json()
        self.cache.pending_meta["recent_fx"] = "[]"
        self.cache.pending_meta["extinction_info"] = ""
        self.cache.pending_meta["telemetry"] = self._build_telemetry_json(0.0, 0.0, 0.0, 0.0, 0)
        self.db.flush_cache(self.cache)
        self.db.reconcile_with_cache(self.cache)

    def _build_telemetry_json(
        self,
        phase1_ms: float,
        phase2_ms: float,
        phase3_ms: float,
        total_tick_ms: float,
        io_ops_count: int,
    ) -> str:
        snap = self.telemetry.build_snapshot(
            tick=self.tick,
            phase1_ms=phase1_ms,
            phase2_ms=phase2_ms,
            phase3_ms=phase3_ms,
            total_tick_ms=total_tick_ms,
            io_ops_per_tick=io_ops_count,
            file_count=len(self.cache.entities),
            max_files=self.settings.max_files,
            ice_age_trigger_files=self.settings.ice_age_trigger_files,
            ice_age_active=self.guardian.ice_age_active,
        )
        return fast_dumps(snap).decode("utf-8")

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

        from entities.traits_catalog import compute_effective_bmr_adjustment
        flora_fids: set[str] = set()
        myco_fids: set[str] = set()
        warm_fids: set[str] = set()
        kin_counts: dict[tuple[str, str], int] = {}
        for e in entities.values():
            if e.is_dead:
                continue
            if e.ext == "flor":
                flora_fids.add(e.folder_id)
            elif e.ext == "myco":
                myco_fids.add(e.folder_id)
            elif e.ext == "vent":
                warm_fids.add(e.folder_id)
            elif e.ext == "cell":
                k = (e.folder_id, e.species_hash)
                kin_counts[k] = kin_counts.get(k, 0) + 1

        for eid in list(self.cache.live_cell_ids):
            ent = entities.get(eid)
            if ent is None or ent.ext != "cell" or ent.is_dead:
                continue
            infected = self.tick <= ent.infected_until_tick
            v_mult = virus_mult if infected else 1
            dna = ent.get_dna()
            traits = dna.get("traits") or {}
            f_cur = self.cache.folders.get(ent.folder_id)
            raw_bmr, cold_shield = compute_effective_bmr_adjustment(
                ent.bmr,
                traits=traits,
                energy=ent.energy,
                season=climate.season,
                biome=f_cur.biome if f_cur is not None else "RUNG",
                level=f_cur.level if f_cur is not None else 1,
                in_flora=ent.folder_id in flora_fids,
                in_myco=ent.folder_id in myco_fids,
                in_vent=ent.folder_id in warm_fids,
                kin_here=kin_counts.get((ent.folder_id, ent.species_hash), 1),
                folder_files=f_cur.file_count if f_cur is not None else 50,
                micro_climate_enabled=self.runtime_controls.micro_climate_enabled,
                profile=ent.get_trait_profile(),
                pathway=str(dna.get("pathway", "")),
                reg_switches=dna.get("reg_switches") if isinstance(dna.get("reg_switches"), dict) else None,
            )
            clim_mult = 1 if (climate.bmr_multiplier > 1 and cold_shield) else climate.bmr_multiplier
            scaled_raw = max(1, (raw_bmr * self.runtime_controls.bmr_scale_pct) // 100)
            eff_bmr = max(1, scaled_raw * clim_mult * v_mult * ice_mult)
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

        if self.tick > 0 and self.tick % 10 == 0:
            for fid, eids in self.cache.folder_entities.items():
                if len(eids) >= 3:
                    live_here = sum(1 for x in eids if x in entities and entities[x].ext == "cell" and not entities[x].is_dead)
                    if live_here >= 3:
                        self.biomes.add_pheromone(self.cache, fid, 1)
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
        elif intent.op in ("MOVE_UP", "MOVE_DOWN", "MOVE_SIDE", "FOLLOW_PHEROMONE", "RANDOM_WALK", "SEEK_FOOD", "HUNT_PREY", "FLEE_PREDATOR", "CROSS_BRIDGE"):
            self._resolve_move(intent, src, io_ops)
        elif intent.op == "ABSORB_PLASMID":
            self._resolve_absorb_plasmid(intent, src, claimed_targets, io_ops)
        elif intent.op == "DIG":
            self._resolve_dig(src, io_ops)
        elif intent.op == "EMIT_PHEROMONE":
            self._resolve_emit_pheromone(src, dead_ids, io_ops)
        elif intent.op == "SHARE_KIN":
            self._resolve_share_kin(intent, src, dead_ids)
        elif intent.op == "TEND_FLORA":
            self._resolve_tend_flora(intent, src, io_ops)

    def _resolve_absorb_plasmid(
        self,
        intent: ActionIntent,
        src: EntityRecord,
        claimed_targets: set[str],
        io_ops: list[IOOperation],
    ) -> None:
        if not self.runtime_controls.hgt_enabled or not intent.dst_id or intent.dst_id in claimed_targets:
            return
        from entities.epigenetics_hgt import resolve_absorb_plasmid
        if resolve_absorb_plasmid(self, src, intent.dst_id, io_ops):
            claimed_targets.add(intent.dst_id)

    def _resolve_share_kin(self, intent: ActionIntent, src: EntityRecord, dead_ids: set[str]) -> None:
        """Pure-integer altruistic energy transfer to starving same-species kin (delta == 0). # [ALIFE-V4-IQ]"""
        if src.energy < 120 or not intent.dst_id or intent.dst_id in dead_ids:
            return
        dst = self.cache.entities.get(intent.dst_id)
        if dst is None or dst.is_dead or dst.ext != "cell" or dst.folder_id != src.folder_id:
            return
        if dst.species_hash != src.species_hash or dst.energy >= src.energy - 25:
            return
        altruism = int((src.get_dna().get("traits") or {}).get("kin_altruism", 0))
        cap_room = max(0, self.settings.physics.max_cell_energy - dst.energy)
        gift = min(45 + altruism * 18, src.energy // 4, cap_room)
        if gift <= 0:
            return
        src.energy -= gift
        dst.energy += gift
        src.disk_dirty = True
        dst.disk_dirty = True
        self.cache.mark_entity_dirty(src.entity_id)
        self.cache.mark_entity_dirty(dst.entity_id)
        self.cache.push_fx({"type": "SHARE_KIN", "tick": self.tick, "folder_id": src.folder_id, "src_id": src.entity_id, "dst_id": dst.entity_id})

    def _resolve_tend_flora(self, intent: ActionIntent, src: EntityRecord, io_ops: list[IOOperation]) -> None:
        """Symbiotic cultivation: nourish local .flor/.myco with energy or composted .dung (delta == 0). # [ALIFE-V4-IQ]"""
        if not intent.dst_id:
            return
        plant = self.cache.entities.get(intent.dst_id)
        if plant is None or plant.is_dead or plant.ext not in ("flor", "myco") or plant.folder_id != src.folder_id:
            return
        max_p = 400 if plant.ext == "flor" else 360
        room = max(0, max_p - plant.energy)
        if room <= 0:
            return
        # Prefer composting local .dung into plant nutrients first (delta == 0)
        for eid in list(self.cache.folder_entities.get(src.folder_id, ())):
            rot = self.cache.entities.get(eid)
            if rot is not None and not rot.is_dead and rot.ext == "dung" and rot.energy > 0:
                take = min(rot.energy, room)
                lost = rot.energy - take
                plant.energy += take
                if lost > 0:
                    self.ledger.record_digest_loss(lost)
                rot.is_dead = 1
                self.cache.remove_entity(rot.entity_id)
                io_ops.append(IOOperation(kind="DELETE", folder=rot.rel_path, filename=rot.filename))
                self.cache.mark_entity_dirty(plant.entity_id)
                self.cache.push_fx({"type": "TEND_FLORA", "tick": self.tick, "folder_id": src.folder_id, "src_id": src.entity_id})
                return
        gardener = int((src.get_dna().get("traits") or {}).get("flora_gardener", 0))
        if src.energy >= 90:
            gift = min(18 + gardener * 8, room)
            src.energy -= gift
            plant.energy += gift
            src.disk_dirty = True
            self.cache.mark_entity_dirty(src.entity_id)
            self.cache.mark_entity_dirty(plant.entity_id)
            self.cache.push_fx({"type": "TEND_FLORA", "tick": self.tick, "folder_id": src.folder_id, "src_id": src.entity_id})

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
        """Pure integer 70-30 + emergent trait & closed nutrient-cycle digestion (delta == 0). # [ALIFE-V3-LOOP]"""
        phys = self.settings.physics
        dna = predator.get_dna()
        traits = dna.get("traits") or {}
        digest_list = list(dna.get("digest", [".food"]))
        from entities.traits_catalog import compute_max_energy_cap
        eff_pct = int(dna.get("efficiency_pct", 55))
        prof = predator.get_trait_profile()
        flex = min(4, prof.omni_flex)
        vis_lvl = int(dna.get("vision", 0))
        vis_bonus = (8 if vis_lvl >= 2 else 0) + (6 if (vis_lvl >= 2 and prof.vision_all > 0) else 0)
        apex_bonus = min(3, prof.apex_meta) * 5 if int(dna.get("max_ap", 1)) >= 4 else 0
        if ".cell" in digest_list and len(digest_list) > 1:
            eff_pct = min(88, eff_pct - 10 + flex * 10 + apex_bonus) if flex >= 2 else max(20, (eff_pct * (42 + flex * 18)) // 100)
        elif ".food" in digest_list and len(digest_list) > 1:
            eff_pct = min(90, (eff_pct * (64 + flex * 12)) // 100 + vis_bonus)
        elif prey.ext == "cell":
            eff_pct = min(98, eff_pct + 12 + min(4, prof.ferocity) * 4 + min(3, prof.digest_cell) * 4 + apex_bonus)
        elif prey.ext == "food":
            eff_pct = min(96, eff_pct + 12 + min(3, prof.digest_food) * 4 + vis_bonus)
        elif prey.ext == "dung" or prey.is_inert:
            eff_pct = min(96, eff_pct + min(4, prof.digest_dung) * 5 + min(4, prof.digest_mineral) * 5 + vis_bonus)

        max_e = compute_max_energy_cap(phys.max_cell_energy, traits, profile=prof)
        source_e = prey.trapped_energy if prey.is_inert else prey.energy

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
            self.cache.push_fx({"type": "EAT_LINK", "tick": self.tick, "folder_id": predator.folder_id, "src_id": predator.entity_id, "dst_ext": prey.ext})
            self._transform_eaten_cell_to_dung(prey, dung_e, io_ops)
            return

        max_extractable = (source_e * phys.absorption_cap_pct) // 100
        gained_raw = (max_extractable * eff_pct) // 100
        fertilizer_e = self._maybe_mineralize_waste_to_food(predator, prey, source_e - gained_raw, io_ops)
        new_e = min(max_e, predator.energy + gained_raw)
        actual_gained = new_e - predator.energy
        overflow = gained_raw - actual_gained
        transfer_loss = source_e - gained_raw - fertilizer_e
        predator.energy = new_e
        if actual_gained > 0:
            predator.last_rich_folder_id = predator.folder_id
        predator.disk_dirty = True
        self.cache.mark_entity_dirty(predator.entity_id)
        self.ledger.record_digest_loss(transfer_loss)
        self.ledger.record_overflow_loss(overflow)
        dead_ids.add(prey.entity_id)
        prey.is_dead = 1
        self.cache.push_fx({"type": "EAT_LINK", "tick": self.tick, "folder_id": predator.folder_id, "src_id": predator.entity_id, "dst_ext": prey.ext})
        self.cache.remove_entity(prey.entity_id)
        io_ops.append(IOOperation(kind="DELETE", folder=prey.rel_path, filename=prey.filename))

    def _maybe_mineralize_waste_to_food(
        self,
        consumer: EntityRecord,
        waste: EntityRecord,
        remainder_e: int,
        io_ops: list[IOOperation],
    ) -> int:
        """Close the trophic loop: decomposers eating .dung/substrates recycle part into .food_fert (delta == 0). # [ALIFE-V3-LOOP]"""
        if self.interaction_hook is None or (waste.ext != "dung" and not waste.is_inert):
            return 0
        if remainder_e < 24 or len(self.cache.entities) >= 1500:
            return 0
        chemo = int((consumer.get_dna().get("traits") or {}).get("chemosynthesis", 0))
        recycled_e = min(remainder_e, 28 + chemo * 12)
        folder = self.cache.folders.get(consumer.folder_id)
        if folder is None or folder.file_count >= self.settings.folder_capacity - 20:
            return 0
        fert_rec, raw = make_matter_record(
            self.cache,
            folder,
            ext="food",
            energy=recycled_e,
            tick=self.tick,
            physics=self.settings.physics,
            rng=self.rng,
            source_id=consumer.entity_id,
            subtype="FERT",
            pos_x=waste.pos_x,
            pos_y=waste.pos_y,
        )
        self.cache.upsert_entity(fert_rec)
        io_ops.append(IOOperation(kind="WRITE", folder=folder.rel_path, filename=fert_rec.filename, data=raw, enforce_capacity=False))
        return recycled_e

    def _transform_eaten_cell_to_dung(self, prey: EntityRecord, dung_energy: int, io_ops: list[IOOperation]) -> None:
        prey.is_dead = 1
        old_folder, old_name = prey.rel_path, prey.filename
        self.cache.remove_entity(prey.entity_id)
        folder = self.cache.folders.get(prey.folder_id)
        if folder is None:
            self.ledger.record_decay_evap(dung_energy)
            io_ops.append(IOOperation(kind="DELETE", folder=old_folder, filename=old_name))
            return
        plsm_slice = 0
        if dung_energy >= 36 and self.runtime_controls.hgt_enabled and self.rng.random() < (0.45 if folder.biome == "ECOTONE" else 0.18):
            from entities.epigenetics_hgt import try_crystallize_plasmid
            plsm_slice = try_crystallize_plasmid(self, prey, folder, min(20, dung_energy // 3), io_ops)
        rem_dung = max(0, dung_energy - plsm_slice)
        if rem_dung <= 0:
            io_ops.append(IOOperation(kind="DELETE", folder=old_folder, filename=old_name))
            return
        dung_rec, raw = make_matter_record(
            self.cache,
            folder,
            ext="dung",
            energy=rem_dung,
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
        old_folder, old_name = ent.rel_path, ent.filename
        folder = self.cache.folders.get(ent.folder_id)
        self.cache.remove_entity(cell_id)
        # Crystallize .plsm gene-archive spore from complex/ecotone organisms strictly out of rem (delta == 0!) # [ALIFE-V8-HGT]
        plsm_slice = 0
        if folder is not None and rem >= 40 and evap_kind != "tamper" and self.runtime_controls.hgt_enabled:
            prof = ent.get_trait_profile()
            if (prof.plasmid_yield > 0 or folder.biome == "ECOTONE" or len(ent.get_dna().get("traits") or {}) >= 3) and self.rng.random() < (0.45 if folder.biome == "ECOTONE" else 0.16):
                from entities.epigenetics_hgt import try_crystallize_plasmid
                plsm_slice = try_crystallize_plasmid(self, ent, folder, min(26, rem // 4), io_ops)
        rem_after_plsm = rem - plsm_slice
        dung_e = (rem_after_plsm * self.settings.physics.dung_decay_pct) // 100
        lost = rem_after_plsm - dung_e
        if evap_kind == "tamper":
            self.ledger.record_tamper_evap(lost)
        else:
            self.ledger.record_decay_evap(lost)
        if folder is None or dung_e <= 0:
            if dung_e > 0:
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
        self.cache.push_fx({"type": "SPLIT", "tick": self.tick, "folder_id": folder.folder_id, "src_id": mother.entity_id, "child_id": child_rec.entity_id})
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
        if folder.file_count < self.settings.folder_capacity:
            return False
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
        elif intent.op in ("SEEK_FOOD", "HUNT_PREY", "FLEE_PREDATOR", "CROSS_BRIDGE"):
            if intent.dst_id and intent.dst_id in self.cache.folders:
                dst_folder = self.cache.folders[intent.dst_id]
        elif intent.op == "RANDOM_WALK":
            pool = self.biomes.get_children(self.cache, cur.folder_id) + self.biomes.get_siblings(self.cache, cur.folder_id)
            if cur.parent_id and cur.parent_id in self.cache.folders:
                pool.append(self.cache.folders[cur.parent_id])
            for cf, _cor in self.cache.get_corridor_neighbors(cur.folder_id):
                pool.append(cf)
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
        crossed_cor = None
        for nf, cor in self.cache.get_corridor_neighbors(cur.folder_id):
            if nf.folder_id == dst_folder.folder_id:
                crossed_cor = cor
                self.corridors.record_traversal(self.cache, cor, cell_affinity=src.get_trait_profile().corridor_affinity)
                break
        self.cache.push_fx({
            "type": "BRIDGE_MIGRATE" if crossed_cor is not None else "MIGRATE",
            "tick": self.tick,
            "src_folder": cur.folder_id,
            "dst_folder": dst_folder.folder_id,
            "src_id": src.entity_id,
            "species_hash": src.species_hash,
            "corridor_id": crossed_cor.corridor_id if crossed_cor is not None else "",
        })
        io_ops.append(
            IOOperation(
                kind="MOVE",
                folder=old_rel,
                filename=src.filename,
                dst_folder=dst_folder.rel_path,
                dst_filename=src.filename,
                enforce_capacity=False,
                is_pioneer=pioneer,
            )
        )

    def _excavate_subterranean_mineral(self, src: EntityRecord, cur: FolderRecord, io_ops: list[IOOperation]) -> bool:
        """Crack buried inert rock OR tap surplus .vent/.myco into edible .food_MINR 1-to-1 (delta == 0). # [ALIFE-V6-DIG]"""
        if cur.file_count >= self.settings.folder_capacity - 10:
            return False
        for eid in list(self.cache.folder_entities.get(cur.folder_id, ())):
            rock = self.cache.entities.get(eid)
            if rock is None or rock.is_dead:
                continue
            if rock.is_inert and rock.trapped_energy > 0:
                trapped = int(rock.trapped_energy)
                rock.is_dead = 1
                self.cache.remove_entity(rock.entity_id)
                io_ops.append(IOOperation(kind="DELETE", folder=rock.rel_path, filename=rock.filename))
                food_rec, raw = make_matter_record(
                    self.cache, cur, ext="food", energy=trapped, tick=self.tick,
                    physics=self.settings.physics, rng=self.rng, source_id=src.entity_id,
                    subtype="MINR", pos_x=rock.pos_x, pos_y=rock.pos_y,
                )
                self.cache.upsert_entity(food_rec)
                io_ops.append(IOOperation(kind="WRITE", folder=cur.rel_path, filename=food_rec.filename, data=raw, enforce_capacity=False))
                self.cache.push_fx({"type": "DIG_MINERAL", "tick": self.tick, "folder_id": cur.folder_id, "src_id": src.entity_id})
                return True
            if rock.ext in ("vent", "myco") and rock.energy >= 145:
                pkt = 55
                rock.energy -= pkt
                rock.updated_tick = self.tick
                self.cache.mark_entity_dirty(rock.entity_id)
                food_rec, raw = make_matter_record(
                    self.cache, cur, ext="food", energy=pkt, tick=self.tick,
                    physics=self.settings.physics, rng=self.rng, source_id=src.entity_id,
                    subtype="MINR", pos_x=rock.pos_x, pos_y=rock.pos_y,
                )
                self.cache.upsert_entity(food_rec)
                io_ops.append(IOOperation(kind="WRITE", folder=cur.rel_path, filename=food_rec.filename, data=raw, enforce_capacity=False))
                self.cache.push_fx({"type": "DIG_MINERAL", "tick": self.tick, "folder_id": cur.folder_id, "src_id": src.entity_id})
                return True
        return False

    def _resolve_dig(self, src: EntityRecord, io_ops: list[IOOperation]) -> None:
        cur = self.cache.folders.get(src.folder_id)
        if cur is None:
            return
        if cur.level >= self.settings.max_depth:
            if not self._excavate_subterranean_mineral(src, cur, io_ops):
                self.cache.push_fx({
                    "type": "DIG_L5_WALL",
                    "tick": self.tick,
                    "folder_id": cur.folder_id,
                    "src_id": src.entity_id,
                    "level": cur.level,
                })
            return
        max_caves = max(24, min(160, int(self.runtime_controls.max_caves_override)))
        prof = src.get_trait_profile()
        max_children = 4 if prof.dig_bonus > 0 else 3
        # Bio-excavated cross-tunnel: deep burrowing pioneers easily breach into adjacent same-level biomes! # [ALIFE-V8.1-ECOTONE]
        if (
            self.runtime_controls.corridors_enabled
            and cur.level >= 2
            and (prof.dig_bonus >= 1 or prof.corridor_affinity >= 1 or cur.level >= 3)
            and self.rng.random() < (0.28 if cur.level >= 3 else 0.14)
        ):
            if self.corridors.try_bio_excavate_cross_tunnel(self.cache, cur, src.species_hash, self.tick) is not None:
                return
        if len(self.cache.folders) >= max_caves or len(self.biomes.get_children(self.cache, cur.folder_id)) >= max_children:
            self._excavate_subterranean_mineral(src, cur, io_ops)
            return
        try:
            new_f = self.biomes.create_folder(
                self.cache,
                parent_id=cur.folder_id,
                biome=cur.biome,
                pheromone=0,
                created_tick=self.tick,
                dug_by_species=src.species_hash or "MUTANT",
            )
            self.cache.push_fx({
                "type": "DIG_SUCCESS",
                "tick": self.tick,
                "folder_id": new_f.folder_id,
                "parent_id": cur.folder_id,
                "level": new_f.level,
                "biome": new_f.biome,
                "species_hash": src.species_hash,
                "src_id": src.entity_id,
            })
            self.cache.log_event(
                self.tick,
                "DIG",
                "INFO",
                f"Đào mở hang mới tầng L{new_f.level} ({new_f.biome})",
                fast_dumps({"folder_id": new_f.folder_id, "parent_id": cur.folder_id, "dug_by": src.species_hash}).decode("utf-8"),
            )
        except WardenDenied:
            return

    def _resolve_emit_pheromone(self, src: EntityRecord, dead_ids: set[str], io_ops: list[IOOperation]) -> None:
        folder = self.cache.folders.get(src.folder_id)
        if folder is None:
            return
        pher_amp = int((src.get_dna().get("traits") or {}).get("pheromone_amp", 0))
        base_tax = self.settings.physics.pheromone_energy_tax
        if pher_amp >= 1:
            base_tax = max(3, (base_tax * 60) // 100)
        tax = min(src.energy, base_tax)
        src.energy -= tax
        src.disk_dirty = True
        self.ledger.record_pher_tax(tax)
        self.cache.mark_entity_dirty(src.entity_id)
        self.biomes.add_pheromone(self.cache, folder.folder_id, 5 + 3 * min(2, pher_amp))
        if len(self.cache.entities) < self.settings.max_files:
            try:
                self.warden.check_folder_entry(folder.rel_path, folder.file_count, self.tick)
                has_pred = any(
                    eid in self.cache.entities and self.cache.entities[eid].ext == "cell"
                    and not self.cache.entities[eid].is_dead
                    and self.cache.entities[eid].diet_role == "predator"
                    and self.cache.entities[eid].species_hash != src.species_hash
                    for eid in self.cache.folder_entities.get(folder.folder_id, ())
                )
                pher_sub = "WARN" if has_pred else "FOOD"
                pher_rec, raw = make_matter_record(
                    self.cache,
                    folder,
                    ext="pher",
                    energy=0,
                    tick=self.tick,
                    physics=self.settings.physics,
                    rng=self.rng,
                    source_id=src.entity_id,
                    subtype=pher_sub,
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
        """Execute batched file operations through TheWarden and commit SQLite WAL. # [ALIFE-V3-IO]"""
        if self.warden.is_virtual:
            for op in io_ops:
                self._exec_single_io(op)
        else:
            batch_size = max(1, self.settings.batch_size)
            for i in range(0, len(io_ops), batch_size):
                chunk = io_ops[i : i + batch_size]
                parallel_ops: list[IOOperation] = []
                serial_ops: list[IOOperation] = []
                seen_keys: set[tuple[str, str]] = set()
                for op in chunk:
                    k_src = (op.folder, op.filename)
                    if op.kind in ("WRITE", "DELETE") and k_src not in seen_keys:
                        seen_keys.add(k_src)
                        parallel_ops.append(op)
                    else:
                        seen_keys.add(k_src)
                        if op.dst_folder or op.dst_filename:
                            seen_keys.add((op.dst_folder, op.dst_filename))
                        serial_ops.append(op)
                if len(parallel_ops) >= 4:
                    list(self._executor.map(self._exec_single_io, parallel_ops))
                else:
                    for op in parallel_ops:
                        self._exec_single_io(op)
                for op in serial_ops:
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
                    dst_count=0 if not op.enforce_capacity else None,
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
        """Flush all modified living .cell JSON+SHA-256 records to disk/VFS. # [ALIFE-V3-IO]"""
        entities = self.cache.entities
        write_jobs: list[tuple[str, str, bytes]] = []
        for eid in list(self.cache.live_cell_ids):
            ent = entities.get(eid)
            if ent is not None and ent.ext == "cell" and not ent.is_dead and ent.disk_dirty:
                raw, _ = serialize_cell_record(ent)
                write_jobs.append((ent.rel_path, ent.filename, raw))
                self.cache.mark_entity_dirty(eid)
        if not self.warden.is_virtual and len(write_jobs) >= 4:
            list(self._executor.map(lambda j: self.warden.write_file(j[0], j[1], j[2], current_tick=self.tick, enforce_capacity=False), write_jobs))
        else:
            for folder_rel, fname, raw in write_jobs:
                self.warden.write_file(folder_rel, fname, raw, current_tick=self.tick, enforce_capacity=False)
        return len(write_jobs)

    # ------------------------------------------------------------------
    # Periodic Background Tasks (1 / 100 / 500 / 1000 / 5000 ticks) # [ALIFE-T014]
    # ------------------------------------------------------------------
    def _expire_short_ttl(self, exts: tuple[str, ...]) -> int:
        removed = 0
        phys = self.settings.physics
        ttl_defaults = {"food": phys.ttl_food, "dung": phys.ttl_dung, "pher": phys.ttl_pher, "virx": phys.ttl_virx, "plsm": 120}
        if exts == ("pher",):
            if not self.cache.pher_ids:
                return 0
            candidates = [self.cache.entities[eid] for eid in list(self.cache.pher_ids) if eid in self.cache.entities]
        else:
            candidates = [e for e in self.cache.entities.values() if e.ext in exts]
        for ent in candidates:
            if ent.expires_tick <= 0 and ent.ext in ttl_defaults:
                ent.expires_tick = max(1, int(ent.created_tick) + int(ttl_defaults[ent.ext]))
            unclaimed_stale = (
                ent.ext == "food"
                and self.tick - int(ent.created_tick) >= 95
                and not any(
                    eid in self.cache.live_cell_ids
                    for eid in self.cache.folder_entities.get(ent.folder_id, ())
                )
            )
            if (ent.expires_tick > 0 and self.tick >= ent.expires_tick) or unclaimed_stale:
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
        # Short-lived .pher evaporates every tick; .food, .dung, .virx, .plsm evaporate continuously every 5 ticks
        self._expire_short_ttl(("pher",))
        if self.tick > 0 and self.tick % 5 == 0:
            self._expire_short_ttl(("food", "dung", "virx", "plsm"))
        if self.tick > 0 and self.tick % 20 == 0:
            self.biomes.rescue_stranded_entities(self.cache, self.tick, serialize_cell_record)
            self.corridors.maintain_corridors(self.cache, self.tick, enabled=self.runtime_controls.corridors_enabled)
            for eid in list(self.cache.live_cell_ids):
                c_ent = self.cache.entities.get(eid)
                if c_ent is not None and not c_ent.is_dead:
                    tr = c_ent.get_dna().get("traits")
                    if tr:
                        self.cache.discovered_traits.update(tr.keys())
            self.cache.pending_meta["discovered_traits"] = fast_dumps(sorted(self.cache.discovered_traits)).decode("utf-8")
            self.cache.pending_meta["v8_stats"] = fast_dumps({
                "hgt_transfers_total": self.cache.hgt_transfers_total,
                "corridor_flux_total": self.cache.corridor_flux_total,
                "hybrid_births_total": self.cache.hybrid_births_total,
                "discovered_traits_count": len(self.cache.discovered_traits),
            }).decode("utf-8")
        self.warden.expire_buffers(self.tick)

        if self.tick > 0 and self.tick % m.audit_interval == 0:
            self._expire_short_ttl(("food", "dung", "virx", "plsm"))
            self._run_tamper_audit_5pct()
            self._run_inert_erosion()
            self.biomes.reclaim_abandoned_caves(self.cache, self.tick)
            self.biomes.decay_and_sync_pheromones(self.cache)
            self.biomes.update_wasteland_flags(self.cache)
            self.db.reconcile_with_cache(self.cache)

        if self.tick > 0 and self.tick % m.disk_check_interval == 0:
            _, _, _, hib = self.guardian.check_disk_space()
            if hib:
                self.hibernated = True
            if self.tick >= 2000:
                self.db.compact_history(self.tick)

        if self.tick > 0 and self.tick % m.evaporate_prune_interval == 0:
            self._expire_short_ttl(("food", "dung", "virx", "plsm"))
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
            empty_cands = [
                f for f in self.cache.folders.values()
                if f.level >= 2 and not any(eid in self.cache.live_cell_ids for eid in self.cache.folder_entities.get(f.folder_id, ()))
            ]
            cands = empty_cands or [f for f in self.cache.folders.values() if f.level >= 2]
            if cands:
                target_fid = max(cands, key=lambda f: f.level).folder_id
        if target_fid:
            moved = self.biomes.collapse_folder(self.cache, target_fid, self.tick)
            self.cache.log_event(self.tick, "DISASTER", "WARNING", f"Đánh sập hang {target_fid} (di tản an toàn {moved} thực thể)")

    def _cmd_rescue_stranded(self, _payload: dict[str, Any]) -> None:
        rescued = self.biomes.rescue_stranded_entities(self.cache, self.tick, serialize_cell_record)
        reclaimed = self.biomes.reclaim_abandoned_caves(self.cache, self.tick)
        expired = self._expire_short_ttl(("food", "dung", "virx"))
        self.db.flush_cache(self.cache)
        sf, se = self.db.reconcile_with_cache(self.cache)
        self.cache.log_event(
            self.tick,
            "HOMEOSTASIS",
            "INFO",
            f"Giải cứu {rescued} cá thể kẹt, thu hồi {reclaimed} vật chất, hủy {expired} đồ thiu, dọn {sf}+{se} bóng ma DB",
        )

    def _cmd_snapshot_now(self, _payload: dict[str, Any]) -> None:
        self.sync_dirty_cells_to_disk()
        self.db.flush_cache(self.cache)
        if self.snapshot_hook is not None:
            self.snapshot_hook(self, self.tick)
        else:
            from core.snapshot_mgr import SnapshotManager
            SnapshotManager(self.settings).capture_async(self.warden, self.db, self.cache, self.tick, block=True)
        self.cache.log_event(self.tick, "BACKUP", "INFO", f"Tạo Snapshot thủ công tại Tick {self.tick}")

    def _resolve_gene_dnas(self, gene_ids: list[str]) -> list[dict[str, Any]]:
        if not gene_ids:
            return []
        from core.gene_bank import GeneBank
        gb_path = self.settings.backup_dir / "gene_bank.sqlite3"
        if not gb_path.exists():
            return []
        gb = GeneBank(gb_path)
        try:
            dnas: list[dict[str, Any]] = []
            for gid in gene_ids:
                row = gb.get_gene(str(gid))
                if row is not None and isinstance(row.get("dna"), dict):
                    dnas.append(row["dna"])
            return dnas
        finally:
            gb.close()

    def _cmd_reset_universe(self, payload: dict[str, Any]) -> None:
        """Reset universe to Tick 0 cleanly with optional pre-backup & Gene Bank seeding. # [ALIFE-V2-T012]"""
        if bool(payload.get("auto_backup", True)) and self.tick > 0:
            from core.snapshot_mgr import SnapshotManager
            self.sync_dirty_cells_to_disk()
            self.db.flush_cache(self.cache)
            SnapshotManager(self.settings).capture_async(self.warden, self.db, self.cache, self.tick, block=True)

        self.warden.clear_virtual_or_disk_entities()
        self.cache = WorldMemoryCache()
        self.ledger = EnergyLedger()
        self.spawner.ledger = self.ledger
        self.db.reset_all_tables()
        self.tick = 0
        self.extinction_logged = False
        self._queue_seq = 0
        self.biomes._folder_seq = 0
        self.corridors._cor_seq = 0
        self.biomes.protected_folder_ids.clear()
        self.guardian.forced_ice_age = False
        self.guardian.ice_age_active = False
        if self.speciation_hook is not None and hasattr(getattr(self.speciation_hook, "__self__", None), "reset"):
            self.speciation_hook.__self__.reset()
        if hasattr(self, "governor") and self.governor is not None:
            self.governor.reset()

        seed_mode = str(payload.get("seed_mode", "random"))
        custom_dnas = list(payload.get("dnas") or [])
        if seed_mode == "gene_bank" and not custom_dnas:
            custom_dnas = self._resolve_gene_dnas(list(payload.get("gene_ids") or []))
        seed_count = payload.get("seed_count")
        stats = self.spawner.genesis(
            self.cache,
            tick=0,
            custom_dnas=custom_dnas or None,
            seed_count=int(seed_count) if seed_count else None,
        )
        if self.runtime_controls.corridors_enabled:
            self.corridors.seed_initial_ecotones(self.cache, tick=0)
            for f in list(self.cache.folders.values()):
                if f.biome == "ECOTONE":
                    for _ in range(3):
                        self.spawner._spawn_single_matter(self.cache, f, "food", self.settings.physics.default_food_energy, 0, is_init=True, subtype="BIOF")
        if any(getattr(h, "__name__", "") == "step_biosphere" for h in self.maintenance_hooks):
            from entities.biosphere import seed_initial_flora
            seed_initial_flora(self, tick=0)
        if any(getattr(h, "__name__", "") == "step_symbiosis" for h in self.maintenance_hooks):
            from entities.symbiosis import seed_initial_symbiosis
            seed_initial_symbiosis(self, tick=0)
        self.cache.log_event(
            0,
            "RESET",
            "INFO",
            f"Reset Vũ trụ ({'Ngân hàng Gen' if custom_dnas else 'Ngẫu nhiên'}): {stats['cells']} Thủy tổ, delta=0",
        )
        self._record_metrics(tick_ms=0, species_count=len({e.species_hash for e in self.cache.entities.values() if e.ext == "cell"}))
        self.cache.pending_meta["tick"] = "0"
        self.cache.pending_meta["ledger"] = self._ledger_json()
        self.cache.pending_meta["recent_fx"] = "[]"
        self.cache.pending_meta["extinction_info"] = ""
        self.cache.pending_meta["telemetry"] = self._build_telemetry_json(0.0, 0.0, 0.0, 0.0, 0)
        self.db.flush_cache(self.cache)

    def _cmd_reseed_genesis(self, payload: dict[str, Any]) -> None:
        """Spawn new founders in existing caves after extinction without losing terrain (delta == 0). # [ALIFE-V2-T012]"""
        custom_dnas = list(payload.get("dnas") or []) or self._resolve_gene_dnas(list(payload.get("gene_ids") or []))
        count = max(1, min(60, int(payload.get("count", 12))))
        added = self.spawner.spawn_founders_in_existing(self.cache, self.tick, custom_dnas=custom_dnas or None, count=count)
        self.extinction_logged = False
        self.cache.pending_meta["extinction_info"] = ""
        self.cache.log_event(self.tick, "RESEED", "INFO", f"Tái khởi sinh {added} cá thể mới (delta=0)")

    def _cmd_inject_lineage(self, payload: dict[str, Any]) -> None:
        """Inject saved Gene Bank lineage into a target cave preserving delta == 0. # [ALIFE-V2-T013]"""
        dnas: list[dict[str, Any]] = []
        if isinstance(payload.get("dna"), dict):
            dnas = [payload["dna"]]
        elif payload.get("gene_id"):
            dnas = self._resolve_gene_dnas([str(payload["gene_id"])])
        count = max(1, min(30, int(payload.get("count", 4))))
        target_fid = str(payload.get("folder_id") or "") or None
        added = self.spawner.spawn_founders_in_existing(
            self.cache, self.tick, custom_dnas=dnas or None, count=count, target_folder_id=target_fid
        )
        self.extinction_logged = False
        self.cache.pending_meta["extinction_info"] = ""
        self.cache.log_event(self.tick, "INJECT", "INFO", f"Cấy {added} cá thể nhánh Gen vào {target_fid or 'L1/L2'}")

    def _cmd_recover_snapshot(self, payload: dict[str, Any]) -> None:
        """Hot-restore universe cleanly from a .zip snapshot preserving delta == 0. # [ALIFE-V2-T013]"""
        fname = str(payload.get("zip_filename") or "").strip()
        if not fname or Path(fname).name != fname or not fname.endswith(".zip"):
            return
        from core.snapshot_mgr import SnapshotManager
        zip_path = (self.settings.backup_dir / fname).resolve()
        if not zip_path.is_file() or not zip_path.is_relative_to(self.settings.backup_dir.resolve()):
            return
        self.db.close()
        SnapshotManager(self.settings).restore_from_zip(zip_path)
        self.db = StateDB(self.settings.db_path)
        self.cache = WorldMemoryCache()
        self._recover_from_db()
        self.telemetry = TelemetryCollector(self.settings.workspace_root, self.settings.db_path)
        self.extinction_logged = len(self.cache.live_cell_ids) == 0
        self.cache.log_event(self.tick, "RECOVERY", "WARNING", f"Khôi phục nóng từ {fname} tại Tick {self.tick}")
        self.cache.pending_meta["tick"] = str(self.tick)
        self.cache.pending_meta["ledger"] = self._ledger_json()
        self.cache.pending_meta["telemetry"] = self._build_telemetry_json(0.0, 0.0, 0.0, 0.0, 0)
        self.db.flush_cache(self.cache)

    def _cmd_update_live_settings(self, payload: dict[str, Any]) -> None:
        if "tick_rate_ms" in payload and payload["tick_rate_ms"] is not None:
            self.live_tick_rate_ms = max(0, min(2000, int(payload["tick_rate_ms"])))
            self.runtime_controls.user_locked_speed = True
        if "mutation_rate_pct" in payload and payload["mutation_rate_pct"] is not None:
            self.live_mutation_rate_pct = max(1, min(40, int(payload["mutation_rate_pct"])))
            self.runtime_controls.user_locked_mutation = True
        if "food_spawn_per_biome" in payload and payload["food_spawn_per_biome"] is not None:
            self.spawner.food_spawn_override = max(0, min(25, int(payload["food_spawn_per_biome"])))
            self.runtime_controls.user_locked_food = True
        if "food_energy_override" in payload and payload["food_energy_override"] is not None:
            self.spawner.food_energy_override = max(50, min(350, int(payload["food_energy_override"])))
        if "bmr_scale_pct" in payload and payload["bmr_scale_pct"] is not None:
            self.runtime_controls.bmr_scale_pct = max(50, min(300, int(payload["bmr_scale_pct"])))
        if "virx_interval_override" in payload and payload["virx_interval_override"] is not None:
            self.spawner.virx_interval_override = max(0, min(500, int(payload["virx_interval_override"])))
        if "climate_cycle_override" in payload and payload["climate_cycle_override"] is not None:
            self.climate.cycle_override = max(60, min(800, int(payload["climate_cycle_override"])))
        if "max_caves_override" in payload and payload["max_caves_override"] is not None:
            self.runtime_controls.max_caves_override = max(24, min(160, int(payload["max_caves_override"])))
        if "micro_climate_enabled" in payload:
            self.runtime_controls.micro_climate_enabled = bool(payload["micro_climate_enabled"])
        if "corridors_enabled" in payload:
            self.runtime_controls.corridors_enabled = bool(payload["corridors_enabled"])
        if "hgt_enabled" in payload:
            self.runtime_controls.hgt_enabled = bool(payload["hgt_enabled"])
        if "auto_reseed_on_extinction" in payload:
            self.runtime_controls.auto_reseed_on_extinction = bool(payload["auto_reseed_on_extinction"])
        if payload.get("climate_override"):
            self._cmd_set_climate({"season": payload["climate_override"], "duration": int(payload.get("duration", 200))})
        self._persist_runtime_controls(flush_now=self.paused)
        self.cache.log_event(self.tick, "SETTINGS", "INFO", "Cập nhật và lưu bền vững thiết lập môi trường v8")

    def _cmd_open_ecotone_bridge(self, payload: dict[str, Any]) -> None:
        cor = self.corridors.open_ecotone_bridge(
            self.cache, self.tick, src_fid=payload.get("src_folder_id"), dst_fid=payload.get("dst_folder_id")
        )
        if cor is not None and cor.ecotone_folder_id in self.cache.folders:
            eco_f = self.cache.folders[cor.ecotone_folder_id]
            for _ in range(3):
                self.spawner._spawn_single_matter(self.cache, eco_f, "food", self.settings.physics.default_food_energy, self.tick, is_init=False, subtype="BIOF")

    def _cmd_open_cross_tier_tunnel(self, payload: dict[str, Any]) -> None:
        self.corridors.open_cross_tier_tunnel(
            self.cache, self.tick, src_fid=payload.get("src_folder_id"), dst_fid=payload.get("dst_folder_id"), creator="GOD_HAND"
        )

    def _cmd_release_plasmid_wave(self, payload: dict[str, Any]) -> None:
        from entities.epigenetics_hgt import spawn_plasmid_wave
        n = spawn_plasmid_wave(self, count=int(payload.get("count", 14)))
        self.cache.log_event(self.tick, "HGT", "INFO", f"Phát tán làn sóng Plasmid di truyền +{n} bào tử .plsm (ΔE=0)")

    def _cmd_cambrian_burst(self, payload: dict[str, Any]) -> None:
        """Spawn diverse mutant radiation across all 4 guilds (Cambrian Explosion, delta == 0). # [ALIFE-V7-ENV]"""
        waves = max(2, min(8, int(payload.get("waves", 4))))
        roles = ("herbivore", "predator", "scavenger", "waste_eater")
        if self.governor is not None:
            for i in range(waves):
                self.governor.inject_random_branch(self, target_role=roles[i % 4], count=4, reason="Bùng Nổ Kỷ Cambri")
        self.cache.log_event(self.tick, "MUTANT_BRANCH", "INFO", f"Bùng nổ Kỷ Cambri: gieo {waves * 4} cá thể đa bậc dinh dưỡng (ΔE=0)")

    def _cmd_plant_flora_wave(self, payload: dict[str, Any]) -> None:
        """Plant fresh .flor primary producer patches into sparse caves (delta == 0). # [ALIFE-V7-ENV]"""
        from core.validator import BIOME_FOOD_SUBTYPE
        count = max(1, min(24, int(payload.get("count", 12))))
        added = 0
        cands = sorted(self.cache.folders.values(), key=lambda f: f.file_count)
        for folder in cands:
            if added >= count or len(self.cache.entities) >= self.settings.max_files - 15:
                break
            if folder.file_count >= self.settings.folder_capacity - 20:
                continue
            sub = BIOME_FOOD_SUBTYPE.get(folder.biome, "HERB")
            rec, raw = make_matter_record(self.cache, folder, ext="flor", energy=220, tick=self.tick, physics=self.settings.physics, rng=self.rng, subtype=sub)
            try:
                self.warden.write_file(folder.rel_path, rec.filename, raw, current_tick=self.tick, folder_count=folder.file_count)
                self.cache.upsert_entity(rec)
                self.ledger.record_spawn(rec.energy)
                added += 1
            except CapacityDeniedError:
                continue
        self.cache.log_event(self.tick, "HOMEOSTASIS", "INFO", f"Gieo sóng thực vật +{added} cụm .flor mới (ΔE=0)")

    def _cmd_release_virus_wave(self, payload: dict[str, Any]) -> None:
        """Release Red Queen .virx bacteriophages into densest caves (delta == 0). # [ALIFE-V7-ENV]"""
        count = max(1, min(20, int(payload.get("count", 10))))
        added = 0
        cands = sorted(self.cache.folders.values(), key=lambda f: -f.file_count)
        for folder in cands[:count]:
            if len(self.cache.entities) >= self.settings.max_files - 10:
                break
            if self.spawner._spawn_single_matter(self.cache, folder, "virx", 0, self.tick, is_init=False, subtype="PHAG"):
                added += 1
        self.cache.log_event(self.tick, "HOMEOSTASIS", "WARNING", f"Phát tán làn sóng thực khuẩn thể +{added} .virx Red Queen")

    def _cmd_reset_env_defaults(self, _payload: dict[str, Any]) -> None:
        """Restore environment parameters cleanly to defaults (keeps universe running). # [ALIFE-V7-ENV]"""
        self.live_tick_rate_ms = None
        self.live_mutation_rate_pct = None
        self.spawner.food_spawn_override = None
        self.spawner.food_energy_override = None
        self.spawner.virx_interval_override = None
        self.climate.cycle_override = None
        self.climate.forced_season = None
        self.guardian.forced_ice_age = False
        self.speed_multiplier = 1
        self.runtime_controls = RuntimeControls()
        self._persist_runtime_controls(flush_now=True)
        self.cache.log_event(self.tick, "SETTINGS", "INFO", "Đã khôi phục toàn bộ tham số môi trường về mặc định")

    def _cmd_set_speed(self, payload: dict[str, Any]) -> None:
        spd = max(1, min(50, int(payload.get("speed", 1))))
        self.speed_multiplier = spd
        self.runtime_controls.user_locked_speed = True
        self._persist_runtime_controls(flush_now=self.paused)

    def _cmd_set_pause(self, paused_flag: bool) -> None:
        self.paused = paused_flag
        self._persist_runtime_controls(flush_now=True)

    def _cmd_set_climate(self, payload: dict[str, Any]) -> None:
        season = str(payload.get("season", "WINTER")).upper()
        dur = int(payload.get("duration", 200))
        if season == "AUTO":
            self.climate.forced_season = None
            self.runtime_controls.climate_override = ""
            self.runtime_controls.climate_until_tick = 0
        else:
            self.climate.set_forced_season(season, self.tick, dur)
            self.runtime_controls.climate_override = season
            self.runtime_controls.climate_until_tick = self.tick + dur
        self._persist_runtime_controls(flush_now=self.paused)

    def _cmd_set_ice_age(self, payload: dict[str, Any]) -> None:
        self.guardian.forced_ice_age = bool(payload.get("active", True))
        self.guardian.evaluate_population(len(self.cache.entities))
        self._persist_runtime_controls(flush_now=self.paused)

    def _process_god_commands(self) -> bool:
        cmds = self.db.fetch_pending_god_commands()
        if not cmds:
            return False
        dispatch: dict[str, Callable[[dict[str, Any]], None]] = {
            "PAUSE": lambda _p: self._cmd_set_pause(True),
            "RESUME": lambda _p: self._cmd_set_pause(False),
            "SET_SPEED": self._cmd_set_speed,
            "RAIN_FOOD": lambda p: self.spawner.god_rain_food(self.cache, self.tick, count=int(p.get("count", 25)), energy_each=int(p.get("energy", 120))),
            "SET_CLIMATE": self._cmd_set_climate,
            "TRIGGER_ICE_AGE": self._cmd_set_ice_age,
            "COLLAPSE_FOLDER": self._cmd_collapse_folder,
            "RESCUE_STRANDED": self._cmd_rescue_stranded,
            "SNAPSHOT_NOW": self._cmd_snapshot_now,
            "RESET_UNIVERSE": self._cmd_reset_universe,
            "RESEED_GENESIS": self._cmd_reseed_genesis,
            "INJECT_LINEAGE": self._cmd_inject_lineage,
            "RECOVER_SNAPSHOT": self._cmd_recover_snapshot,
            "UPDATE_LIVE_SETTINGS": self._cmd_update_live_settings,
            "CAMBRIAN_BURST": self._cmd_cambrian_burst,
            "PLANT_FLORA_WAVE": self._cmd_plant_flora_wave,
            "RELEASE_VIRUS_WAVE": self._cmd_release_virus_wave,
            "OPEN_ECOTONE_BRIDGE": self._cmd_open_ecotone_bridge,
            "OPEN_CROSS_TIER_TUNNEL": self._cmd_open_cross_tier_tunnel,
            "RELEASE_PLASMID_WAVE": self._cmd_release_plasmid_wave,
            "RESET_ENV_DEFAULTS": self._cmd_reset_env_defaults,
            "TRIGGER_SELF_TEST": lambda _p: self.governor.start_self_test(self) if self.governor else None,
            "INJECT_MUTANT_BRANCH": lambda p: self.governor.inject_random_branch(
                self, target_role=str(p.get("role", "auto")), count=max(1, min(12, int(p.get("count", 3)))), reason="Lệnh Đấng Tạo Hóa"
            ) if self.governor else None,
            "REVIVE_BEST_ELITE": lambda p: self.governor.revive_best_elite(
                self, target_role=str(p.get("role", "any")), count=max(1, min(12, int(p.get("count", 4))))
            ) if self.governor else None,
        }
        done_ids: list[int] = []
        world_replaced = False
        for item in cmds:
            cmd_name = item["command"].upper()
            handler = dispatch.get(cmd_name)
            if handler is not None:
                handler(item["payload"])
                if cmd_name in ("RESET_UNIVERSE", "RECOVER_SNAPSHOT"):
                    world_replaced = True
            done_ids.append(item["cmd_id"])
        self.db.mark_god_commands_done(done_ids, self.tick)
        return world_replaced

    def _check_extinction_forensics(self) -> None:
        live_n = len(self.cache.live_cell_ids)
        if live_n > 0:
            if self.extinction_logged:
                self.extinction_logged = False
                self.cache.pending_meta["extinction_info"] = ""
            return
        if not self.extinction_logged and self.tick > 0:
            self.extinction_logged = True
            foods = sum(1 for e in self.cache.entities.values() if e.ext == "food")
            dungs = sum(1 for e in self.cache.entities.values() if e.ext == "dung")
            info = {
                "tick": self.tick,
                "season": self.climate.current_season,
                "foods_left": foods,
                "dungs_left": dungs,
                "species_seen": len(self.cache.species),
            }
            self.cache.pending_meta["extinction_info"] = fast_dumps(info).decode("utf-8")
            self.cache.log_event(
                self.tick,
                "EXTINCTION",
                "CRITICAL",
                f"Tuyệt chủng toàn vũ trụ tại Tick {self.tick} (Mùa {self.climate.current_season}, còn {foods} .food)",
                fast_dumps(info).decode("utf-8"),
            )
            if self.settings.ecology.auto_reseed_on_extinction or self.runtime_controls.auto_reseed_on_extinction:
                self._cmd_reseed_genesis({"count": 16})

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
        """Advance universe by exactly 1 Tick across Phases 1 -> 2 -> 3. # [ALIFE-V2-T017]"""
        t0 = time.perf_counter()
        if self._process_god_commands():
            return self.guardian.inspect(len(self.cache.entities), check_disk=False)

        self.tick += 1
        climate_mod = self.climate.update(self.tick)
        status = self.guardian.inspect(len(self.cache.entities), check_disk=False)
        self.last_guardian = status

        self.spawner.spawn_periodic(self.cache, self.tick, climate_mod, len(self.cache.entities))
        tp1 = time.perf_counter()
        intents = self.phase1_scan_plan(climate_mod)
        tp2 = time.perf_counter()
        io_ops = self.phase2_resolve(intents)
        tp3 = time.perf_counter()
        self.phase3_commit(io_ops, flush_db=False)
        self._run_maintenance(status)
        tp_end = time.perf_counter()

        self._check_extinction_forensics()
        if self.governor is not None:
            self.governor.on_tick(self)
            if self.tick <= 2 or self.tick % 5 == 0 or getattr(self.governor, "regime_changed", False):
                self.cache.pending_meta["governor_state"] = fast_dumps(self.governor.snapshot_status()).decode("utf-8")
        p1_ms = (tp2 - tp1) * 1000.0
        p2_ms = (tp3 - tp2) * 1000.0
        p3_ms = (tp_end - tp3) * 1000.0
        total_ms = (tp_end - t0) * 1000.0

        species_count = len({e.species_hash for e in self.cache.entities.values() if e.ext == "cell"})
        self._record_metrics(tick_ms=int(total_ms), species_count=species_count)
        self.cache.pending_meta["tick"] = str(self.tick)
        self.cache.pending_meta["ledger"] = self._ledger_json()
        self.cache.pending_meta["recent_fx"] = fast_dumps(
            [fx for fx in self.cache.recent_fx if self.tick - int(fx.get("tick", 0)) <= 4][-60:]
        ).decode("utf-8")
        self.cache.pending_meta["telemetry"] = self._build_telemetry_json(p1_ms, p2_ms, p3_ms, total_ms, len(io_ops))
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
