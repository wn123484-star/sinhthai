"""Self-Regulating Homeostasis Governor, Selective Elite Revival & 2-Phase Self-Test. # [ALIFE-V3-HOMEO]"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from core.state_db import EntityRecord, FolderRecord
from core.validator import BIOME_SUBSTRATE_EXT, INERT_SEED_EXTENSIONS, fast_dumps, fast_loads
from entities.creature import (
    TRAIT_LIMITS,
    classify_diet_role,
    classify_guild,
    compute_species_hash,
    derive_evo_tag,
    normalize_traits,
)


REGIME_SELF_TEST = "SELF_TEST_HANDS_OFF"
REGIME_CRISIS = "CRISIS_INTERVENTION"


@dataclass
class WorldHealthSnapshot:
    tick: int
    live_cells: int
    herbivores: int
    predators: int
    scavengers: int
    waste_eaters: int
    food_count: int
    dung_count: int
    inert_count: int
    wasteland_count: int
    avg_energy: int
    shannon_h: float
    dominant_share: float
    avg_fitness: int
    traits_active: int
    max_level: int
    eco_score: int


def _shannon(counts: dict[str, int]) -> float:
    total = sum(v for v in counts.values() if v > 0)
    if total <= 0:
        return 0.0
    h = 0.0
    for c in counts.values():
        if c > 0:
            p = c / total
            h -= p * math.log(p)
    return round(h, 3)


def measure_world_health(engine: Any) -> WorldHealthSnapshot:
    """Measure live multi-trophic & evolutionary balance from WorldMemoryCache. # [ALIFE-V3-HOMEO]"""
    herb = pred = scav = waste = food = dung = inert = sum_e = 0
    sp_counts: dict[str, int] = {}
    trait_types: set[str] = set()

    for ent in engine.cache.entities.values():
        if ent.is_dead:
            continue
        if ent.ext == "cell":
            sum_e += int(ent.energy)
            sh = ent.species_hash or "UNK"
            sp_counts[sh] = sp_counts.get(sh, 0) + 1
            dna = ent.get_dna()
            guild = classify_guild(dna)
            if guild == "predator":
                pred += 1
            elif guild == "waste_eater":
                waste += 1
            elif guild == "scavenger":
                scav += 1
            else:
                herb += 1
            for tk, tv in (dna.get("traits") or {}).items():
                if int(tv or 0) > 0:
                    trait_types.add(tk)
        elif ent.ext == "food":
            food += 1
        elif ent.ext == "dung":
            dung += 1
        elif ent.is_inert:
            inert += 1

    live_cells = herb + pred + scav + waste
    avg_e = (sum_e // live_cells) if live_cells > 0 else 0
    shannon_h = _shannon(sp_counts)
    tier_list = [herb, pred, scav + waste]
    dom_share = (max(tier_list) / live_cells) if live_cells > 0 else 1.0
    wastelands = sum(1 for f in engine.cache.folders.values() if f.wasteland)
    max_lvl = max((f.level for f in engine.cache.folders.values()), default=1)
    live_fits = [
        int(rec.get("fitness_score", 0))
        for rec in engine.cache.species.values()
        if int(rec.get("population", 0)) > 0
    ]
    avg_fit = (sum(live_fits) // max(1, len(live_fits))) if live_fits else 0

    score = _compute_eco_score(
        live_cells=live_cells,
        herb=herb,
        pred=pred,
        decomposers=scav + waste,
        shannon_h=shannon_h,
        dom_share=dom_share,
        traits_active=len(trait_types),
        avg_fit=avg_fit,
        max_lvl=max_lvl,
        wastelands=wastelands,
    )
    return WorldHealthSnapshot(
        tick=int(engine.tick),
        live_cells=live_cells,
        herbivores=herb,
        predators=pred,
        scavengers=scav,
        waste_eaters=waste,
        food_count=food,
        dung_count=dung,
        inert_count=inert,
        wasteland_count=wastelands,
        avg_energy=avg_e,
        shannon_h=shannon_h,
        dominant_share=round(dom_share, 3),
        avg_fitness=avg_fit,
        traits_active=len(trait_types),
        max_level=max_lvl,
        eco_score=score,
    )


def _compute_eco_score(
    *,
    live_cells: int,
    herb: int,
    pred: int,
    decomposers: int,
    shannon_h: float,
    dom_share: float,
    traits_active: int,
    avg_fit: int,
    max_lvl: int,
    wastelands: int,
) -> int:
    if live_cells <= 0:
        return 0
    s = 12
    # Carrying capacity sweet spot (18..400 cells)
    s += min(20, live_cells // 2 if live_cells < 40 else 20)
    # Trophic balance & anti-monoculture
    tiers = (1 if herb > 0 else 0) + (1 if pred > 0 else 0) + (1 if decomposers > 0 else 0)
    s += tiers * 10
    if dom_share <= 0.65:
        s += 8
    elif dom_share >= 0.85:
        s -= 14
    elif dom_share >= 0.75:
        s -= 6
    # Diversity & evolution
    s += min(18, int(shannon_h * 9.0))
    s += min(12, traits_active * 2)
    s += min(10, avg_fit // 35)
    s += min(6, max(0, max_lvl - 1) * 2)
    s -= min(18, wastelands * 6)
    return max(5, min(100, int(s)))


@dataclass
class HomeostasisGovernor:
    """Manages Self-Test (hands-off equilibrium checks) vs Crisis Intervention & Elite Revival. # [ALIFE-V3-HOMEO]"""

    regime: str = REGIME_SELF_TEST
    window_start_tick: int = 0
    baseline_score: int = 50
    baseline_fitness: int = 0
    last_score: int = 50
    peak_cells_in_window: int = 0
    monoculture_streak: int = 0
    no_predator_streak: int = 0
    stable_crisis_streak: int = 0
    zero_cells_streak: int = 0
    last_intervention_tick: int = -1000
    last_radiation_tick: int = 0
    interventions_total: int = 0
    elites_revived_total: int = 0
    branches_injected_total: int = 0
    passed_self_tests: int = 0
    failed_self_tests: int = 0
    last_verdict_vi: str = "Đang chạy Tự Kiểm Thử Cân Bằng (Không can thiệp)."
    last_crisis_reason: str = ""
    regime_changed: bool = False
    history_verdicts: list[dict[str, Any]] = field(default_factory=list)
    _last_snap: WorldHealthSnapshot | None = None

    def reset(self) -> None:
        self.regime = REGIME_SELF_TEST
        self.window_start_tick = 0
        self.baseline_score = 50
        self.baseline_fitness = 0
        self.last_score = 50
        self.peak_cells_in_window = 0
        self.monoculture_streak = 0
        self.no_predator_streak = 0
        self.stable_crisis_streak = 0
        self.zero_cells_streak = 0
        self.last_intervention_tick = -1000
        self.last_radiation_tick = 0
        self.interventions_total = 0
        self.elites_revived_total = 0
        self.branches_injected_total = 0
        self.passed_self_tests = 0
        self.failed_self_tests = 0
        self.last_verdict_vi = "Khởi tạo chu kỳ Tự Kiểm Thử Cân Bằng."
        self.last_crisis_reason = ""
        self.regime_changed = True
        self.history_verdicts.clear()
        self._last_snap = None

    def snapshot_status(self) -> dict[str, Any]:
        s = self._last_snap
        return {
            "regime": self.regime,
            "regime_vi": "🔬 Tự Kiểm Thử (0 Can Thiệp)" if self.regime == REGIME_SELF_TEST else "🚑 Can Thiệp Biến Động Căng",
            "window_start_tick": self.window_start_tick,
            "baseline_score": self.baseline_score,
            "current_score": self.last_score,
            "score_delta": self.last_score - self.baseline_score,
            "fitness_index": s.avg_fitness if s else self.baseline_fitness,
            "passed_self_tests": self.passed_self_tests,
            "failed_self_tests": self.failed_self_tests,
            "interventions_total": self.interventions_total,
            "elites_revived_total": self.elites_revived_total,
            "branches_injected_total": self.branches_injected_total,
            "last_verdict_vi": self.last_verdict_vi,
            "last_crisis_reason": self.last_crisis_reason,
            "dominant_share_pct": round((s.dominant_share * 100.0), 1) if s else 0.0,
            "traits_active": s.traits_active if s else 0,
            "guilds": {
                "herbivores": s.herbivores if s else 0,
                "predators": s.predators if s else 0,
                "scavengers": s.scavengers if s else 0,
                "waste_eaters": s.waste_eaters if s else 0,
            },
            "recent_verdicts": self.history_verdicts[-6:],
        }

    def start_self_test(self, engine: Any) -> None:
        snap = measure_world_health(engine)
        self._last_snap = snap
        self.regime = REGIME_SELF_TEST
        self.window_start_tick = int(engine.tick)
        self.baseline_score = snap.eco_score
        self.baseline_fitness = snap.avg_fitness
        self.last_score = snap.eco_score
        self.peak_cells_in_window = snap.live_cells
        self.monoculture_streak = 0
        self.no_predator_streak = 0
        self.stable_crisis_streak = 0
        self.last_verdict_vi = f"Bắt đầu Tự Kiểm Thử tại Tick {engine.tick} (Điểm nền {snap.eco_score}/100)"
        engine.cache.log_event(engine.tick, "SELF_TEST", "INFO", self.last_verdict_vi)

    def _detect_crisis(self, engine: Any, snap: WorldHealthSnapshot) -> str:
        if snap.live_cells > 0 and (engine.tick - self.window_start_tick) <= 5:
            return ""
        if snap.live_cells == 0:
            # Allow extinction forensics tick to log cleanly before auto-revive on next tick
            return "Tuyệt chủng toàn vũ trụ (Dân số = 0)" if self.zero_cells_streak >= 2 else ""
        if snap.live_cells <= 5:
            return f"Nguy cơ tuyệt chủng cận kề ({snap.live_cells} cá thể)"
        if engine.tick < 50 and self.window_start_tick <= 1:
            return ""
        if getattr(engine.guardian, "ice_age_active", False) and (snap.avg_energy < 160 or snap.predators == 0 or snap.food_count < 80):
            return "Biến động cực đoan Kỷ Băng Hà / Hạn Hán (BMR x10)"
        if (
            snap.eco_score < 58
            and self.peak_cells_in_window >= 32
            and snap.live_cells < max(7, int(self.peak_cells_in_window * 0.20))
        ):
            return f"Sụp đổ dân số đột ngột ({self.peak_cells_in_window} -> {snap.live_cells})"
        if self.no_predator_streak >= 165 and (snap.herbivores + snap.scavengers + snap.waste_eaters) >= 18:
            return "Mất hẳn loài ăn thịt kiểm soát kéo dài (khuyết bậc đỉnh)"
        if self.monoculture_streak >= 120:
            return f"Độc chiếm một bậc dinh dưỡng ({round(snap.dominant_share * 100)}%)"
        if snap.avg_energy < 38 and snap.food_count < 12:
            return f"Nạn đói nghiêm trọng (NL TB={snap.avg_energy}, .food={snap.food_count})"
        if snap.eco_score < 35 and engine.tick >= 50:
            return f"Điểm cân bằng suy giảm sâu ({snap.eco_score}/100)"
        return ""

    def on_tick(self, engine: Any) -> None:
        """Observe equilibrium metrics every tick, audit self-test windows, and intervene on crises. # [ALIFE-V3-HOMEO]"""
        eco = engine.settings.ecology
        self.regime_changed = False
        if not eco.governor_enabled or engine.tick <= 0:
            return

        snap = measure_world_health(engine)
        self._last_snap = snap
        self.last_score = snap.eco_score
        self.peak_cells_in_window = max(self.peak_cells_in_window, snap.live_cells)
        self.zero_cells_streak = (self.zero_cells_streak + 1) if snap.live_cells == 0 else 0
        self.monoculture_streak = (self.monoculture_streak + 1) if (snap.live_cells >= 14 and snap.dominant_share >= 0.88) else 0
        self.no_predator_streak = (self.no_predator_streak + 1) if (snap.predators == 0 and snap.live_cells >= 10) else 0

        if engine.tick in (1, 50) and self.regime == REGIME_SELF_TEST and self.passed_self_tests == 0 and self.failed_self_tests == 0:
            self.window_start_tick = int(engine.tick)
            self.baseline_score = snap.eco_score
            self.baseline_fitness = snap.avg_fitness
            self.peak_cells_in_window = snap.live_cells
            self.no_predator_streak = 0
            self.monoculture_streak = 0

        # Periodic Random Evolutionary Branch injection outside frozen crisis-only blocks
        rad_int = max(40, int(eco.mutant_radiation_interval))
        if self.regime == REGIME_SELF_TEST:
            crisis_reason = self._detect_crisis(engine, snap)
            if crisis_reason:
                self.failed_self_tests += 1
                self.regime = REGIME_CRISIS
                self.regime_changed = True
                self.last_crisis_reason = crisis_reason
                self.stable_crisis_streak = 0
                self.last_verdict_vi = f"Phát hiện biến động căng ({crisis_reason}) -> Chuyển Can thiệp"
                self.history_verdicts.append({"tick": engine.tick, "passed": False, "reason": crisis_reason, "score": snap.eco_score})
                engine.cache.log_event(engine.tick, "SELF_TEST", "WARNING", self.last_verdict_vi)
                self._apply_crisis_interventions(engine, snap)
                return

            elapsed = engine.tick - self.window_start_tick
            if elapsed >= max(80, int(eco.self_test_window_ticks)):
                self._finalize_self_test_window(engine, snap)
                # Between self-test windows, allow one gentle random evolutionary branch pulse!
                if engine.tick - self.last_radiation_tick >= rad_int:
                    self.inject_random_branch(engine, reason="Đa dạng hóa sau chu kỳ Tự kiểm thử")
            return

        # REGIME_CRISIS: actively restore missing niches & stabilize
        if engine.tick - self.last_intervention_tick >= 30 or snap.live_cells == 0:
            self._apply_crisis_interventions(engine, snap)
        if engine.tick - self.last_radiation_tick >= rad_int:
            self.inject_random_branch(engine, reason="Thả nhánh tiến hóa ngẫu nhiên tái thiết")

        is_balanced = (
            snap.live_cells >= 12
            and snap.predators >= 1
            and snap.herbivores >= 1
            and (snap.scavengers + snap.waste_eaters) >= 1
            and snap.eco_score >= 50
            and snap.dominant_share < 0.85
        )
        self.stable_crisis_streak = (self.stable_crisis_streak + 1) if is_balanced else 0
        if self.stable_crisis_streak >= 12:
            self.regime_changed = True
            self.start_self_test(engine)

    def _finalize_self_test_window(self, engine: Any, snap: WorldHealthSnapshot) -> None:
        delta_s = snap.eco_score - self.baseline_score
        healthy = (
            snap.live_cells >= 12
            and snap.herbivores >= 1
            and (snap.scavengers + snap.waste_eaters) >= 1
            and snap.dominant_share < 0.86
            and (delta_s >= -8 or snap.eco_score >= 58)
        )
        if healthy:
            self.passed_self_tests += 1
            self.last_verdict_vi = (
                f"ĐẠT Tự Kiểm Thử Cân Bằng: Điểm {self.baseline_score}->{snap.eco_score} "
                f"(Δ{delta_s:+d}), Ăn cỏ {snap.herbivores}/Thịt {snap.predators}/Dọn {snap.scavengers + snap.waste_eaters}"
            )
            self.history_verdicts.append({"tick": engine.tick, "passed": True, "score": snap.eco_score, "delta": delta_s})
            engine.cache.log_event(engine.tick, "SELF_TEST", "INFO", self.last_verdict_vi)
            if snap.predators == 0 and (snap.herbivores + snap.scavengers + snap.waste_eaters) >= 14:
                if not self.revive_best_elite(engine, target_role="predator", count=3):
                    self.inject_random_branch(engine, target_role="predator", count=3, reason="Bổ sung thiên địch sau chu kỳ kiểm thử")
            self.window_start_tick = int(engine.tick)
            self.baseline_score = snap.eco_score
            self.baseline_fitness = snap.avg_fitness
            self.peak_cells_in_window = snap.live_cells
            self.no_predator_streak = 0
            self.monoculture_streak = 0
        else:
            self.failed_self_tests += 1
            self.regime = REGIME_CRISIS
            self.last_crisis_reason = f"Không giữ cân bằng tự nhiên (Thịt={snap.predators}, Điểm={snap.eco_score})"
            self.stable_crisis_streak = 0
            self.last_verdict_vi = f"Chưa đạt Tự Kiểm Thử ({self.last_crisis_reason}) -> Can thiệp tuyển chọn"
            self.history_verdicts.append({"tick": engine.tick, "passed": False, "score": snap.eco_score, "delta": delta_s})
            engine.cache.log_event(engine.tick, "SELF_TEST", "WARNING", self.last_verdict_vi)
            self._apply_crisis_interventions(engine, snap)

    def _apply_crisis_interventions(self, engine: Any, snap: WorldHealthSnapshot) -> None:
        """Execute targeted elite revival, nutrient upwelling & branch injection keeping delta == 0. # [ALIFE-V3-HOMEO]"""
        if len(engine.cache.entities) >= engine.settings.max_files - 50:
            return
        self.last_intervention_tick = int(engine.tick)
        self.interventions_total += 1
        engine.extinction_logged = False
        engine.cache.pending_meta["extinction_info"] = ""

        can_spawn_founders = snap.live_cells <= 140
        non_pred_total = snap.herbivores + snap.scavengers + snap.waste_eaters
        # 1. Selective Elite Revival for any missing trophic niche (maintaining Eltonian pyramid)
        if can_spawn_founders and (snap.herbivores < 8 or (snap.predators > 0 and snap.herbivores < snap.predators * 2)):
            if not self.revive_best_elite(engine, target_role="herbivore", count=4):
                self.inject_random_branch(engine, target_role="herbivore", count=4, reason="Phục hồi bậc Ăn cỏ")
            engine.spawner.god_rain_food(engine.cache, engine.tick, count=14, energy_each=145)
        if can_spawn_founders and snap.predators == 0 and non_pred_total >= 14:
            if not self.revive_best_elite(engine, target_role="predator", count=3):
                self.inject_random_branch(engine, target_role="predator", count=3, reason="Phục hồi thiên địch Ăn thịt")
            self.no_predator_streak = 0
        if can_spawn_founders and snap.scavengers == 0 and (snap.dung_count >= 12 or snap.live_cells == 0):
            if not self.revive_best_elite(engine, target_role="scavenger", count=3):
                self.inject_random_branch(engine, target_role="scavenger", count=3, reason="Phục hồi loài Dọn xác (.dung)")
        if can_spawn_founders and snap.waste_eaters == 0 and snap.inert_count >= 15:
            if not self.revive_best_elite(engine, target_role="waste_eater", count=3):
                self.inject_random_branch(engine, target_role="waste_eater", count=3, reason="Phục hồi loài Lọc cơ chất")

        # 2. Break severe monoculture by bringing top high-fitness predator/counter-guild
        if can_spawn_founders and snap.dominant_share >= 0.84 and snap.predators < 3 and non_pred_total >= 14:
            if not self.revive_best_elite(engine, target_role="predator", count=3):
                self.inject_random_branch(engine, target_role="predator", count=3, reason="Khắc chế độc chiếm")

        # 3. Dynamic Nutrient Upwelling during famine
        if snap.avg_energy < 140 or snap.food_count < max(45, snap.live_cells * 2):
            added = engine.spawner.god_rain_food(engine.cache, engine.tick, count=18, energy_each=140)
            if added > 0:
                engine.cache.log_event(engine.tick, "HOMEOSTASIS", "INFO", f"Bồi bổ dinh dưỡng động: +{added} gói .food đa hệ")

        # 4. Break Wasteland buildup
        if can_spawn_founders and snap.wasteland_count > 0:
            self.inject_random_branch(engine, target_role="waste_eater", count=3, reason="Giải tỏa Vùng Đất Chết")

        refreshed = measure_world_health(engine)
        self._last_snap = refreshed
        self.last_score = refreshed.eco_score

    @staticmethod
    def _pick_role_habitat(engine: Any, role: str) -> str | None:
        folders = [f for f in engine.cache.folders.values() if f.file_count < engine.settings.folder_capacity - 20]
        if not folders:
            return None
        entities = engine.cache.entities
        if role == "predator":
            best_f = max(
                folders,
                key=lambda f: sum(
                    1 for eid in engine.cache.folder_entities.get(f.folder_id, ())
                    if eid in entities and entities[eid].ext == "cell" and ".cell" not in entities[eid].get_dna().get("digest", [])
                ),
            )
            return best_f.folder_id
        safe_folders = [
            f for f in folders
            if not any(
                eid in entities and entities[eid].ext == "cell" and ".cell" in entities[eid].get_dna().get("digest", [])
                for eid in engine.cache.folder_entities.get(f.folder_id, ())
            )
        ] or folders
        if role in ("scavenger", "waste_eater"):
            best_f = max(
                safe_folders,
                key=lambda f: sum(
                    1 for eid in engine.cache.folder_entities.get(f.folder_id, ())
                    if eid in entities and (entities[eid].ext == "dung" or entities[eid].is_inert)
                ),
            )
            return best_f.folder_id
        best_f = max(
            safe_folders,
            key=lambda f: sum(
                1 for eid in engine.cache.folder_entities.get(f.folder_id, ())
                if eid in entities and entities[eid].ext == "food"
            ),
        )
        return best_f.folder_id

    def revive_best_elite(
        self,
        engine: Any,
        *,
        target_role: str = "any",
        count: int = 4,
    ) -> bool:
        """Revive highest evolutionary fitness extinct lineage matching target_role into optimal habitat. # [ALIFE-V3-ELITE]"""
        cooldown = int(engine.settings.ecology.elite_revive_cooldown_ticks)
        params: list[Any] = [int(engine.tick) - cooldown]
        role_clause = ""
        db_role = "scavenger" if target_role in ("scavenger", "waste_eater") else target_role
        if target_role != "any":
            role_clause = "AND diet_role = ?"
            params.append(db_role)
        alive_hashes = {
            e.species_hash for e in engine.cache.entities.values() if e.ext == "cell" and not e.is_dead and e.species_hash
        }
        rows = engine.db.conn.execute(
            f"SELECT * FROM elite_hall WHERE last_revived_tick <= ? {role_clause} ORDER BY fitness_score DESC, peak_population DESC LIMIT 20",
            params,
        ).fetchall()
        chosen = None
        for r in rows:
            if r["species_hash"] in alive_hashes:
                continue
            if target_role in ("scavenger", "waste_eater"):
                if classify_guild(fast_loads(r["sample_dna_json"])) != target_role:
                    continue
            chosen = dict(r)
            break
        if chosen is None:
            return False

        dna = fast_loads(chosen["sample_dna_json"])
        hab_fid = self._pick_role_habitat(engine, chosen.get("diet_role", target_role))
        added = engine.spawner.spawn_founders_in_existing(
            engine.cache, engine.tick, custom_dnas=[dna], count=count, target_folder_id=hab_fid
        )
        if added <= 0:
            return False

        chosen["revival_count"] = int(chosen.get("revival_count", 0)) + 1
        chosen["last_revived_tick"] = int(engine.tick)
        engine.cache.pending_elites.append(chosen)
        self.elites_revived_total += 1
        engine.cache.push_fx({"type": "ELITE_REVIVE", "tick": engine.tick, "species_hash": chosen["species_hash"]})
        engine.cache.log_event(
            engine.tick,
            "ELITE_REVIVAL",
            "INFO",
            f"Hồi sinh giống ưu tú {chosen['species_name']} [{chosen.get('evo_tag','')}] "
            f"(Điểm {chosen['fitness_score']}, +{added} cá thể)",
        )
        return True

    def inject_random_branch(
        self,
        engine: Any,
        *,
        target_role: str = "auto",
        count: int = 3,
        reason: str = "Nhánh tiến hóa ngẫu nhiên",
    ) -> dict[str, Any]:
        """Inject a random viable evolutionary branch + matching substrates so zero branches hit dead ends. # [ALIFE-V3-GENETICS]"""
        self.last_radiation_tick = int(engine.tick)
        self.branches_injected_total += 1
        rng = engine.rng
        folders = list(engine.cache.folders.values())
        if not folders or len(engine.cache.entities) >= engine.settings.max_files - 10:
            return {}

        target_folder = self._pick_branch_folder(engine, folders)
        role = target_role if target_role != "auto" else rng.choice(("predator", "herbivore", "scavenger", "waste_eater"))
        hab_id = self._pick_role_habitat(engine, role)
        if hab_id and hab_id in engine.cache.folders:
            target_folder = engine.cache.folders[hab_id]
        active_sub_exts = sorted({
            engine.cache.entities[eid].ext
            for eid in list(engine.cache.inert_ids)[:48]
            if eid in engine.cache.entities
        })
        sub_ext = rng.choice(active_sub_exts) if active_sub_exts else BIOME_SUBSTRATE_EXT.get(target_folder.biome, rng.choice(tuple(sorted(INERT_SEED_EXTENSIONS))))

        dna, seed_substrate = _build_mutant_branch_dna(rng, role, sub_ext)
        # Ensure matching substrate exists in folder BEFORE spawning specialist -> NO dead-end branch!
        if seed_substrate:
            for _ in range(4):
                engine.spawner._spawn_single_matter(engine.cache, target_folder, seed_substrate, 0, engine.tick, is_init=False, trapped_energy=85, subtype="MUTA")

        added = engine.spawner.spawn_founders_in_existing(
            engine.cache, engine.tick, custom_dnas=[dna], count=count, target_folder_id=target_folder.folder_id
        )
        sh = compute_species_hash(dna)
        tag = derive_evo_tag(dna)
        engine.cache.push_fx({"type": "RADIATION", "tick": engine.tick, "folder_id": target_folder.folder_id, "species_hash": sh})
        engine.cache.log_event(
            engine.tick,
            "MUTANT_BRANCH",
            "INFO",
            f"Thả nhánh tiến hóa {sh} [{tag}] ({reason}): +{added} cá thể tại {target_folder.folder_id}",
        )
        return {"species_hash": sh, "evo_tag": tag, "dna": dna, "added": added, "folder_id": target_folder.folder_id}

    @staticmethod
    def _pick_branch_folder(engine: Any, folders: list[FolderRecord]) -> FolderRecord:
        occupied = [
            f for f in folders
            if f.file_count < engine.settings.folder_capacity - 20
            and any(engine.cache.entities[eid].ext == "cell" for eid in engine.cache.folder_entities.get(f.folder_id, ()) if eid in engine.cache.entities)
        ]
        pool = occupied or [f for f in folders if f.file_count < engine.settings.folder_capacity - 20] or folders
        return engine.rng.choice(pool)


def _build_mutant_branch_dna(rng: Any, role: str, sub_ext: str) -> tuple[dict[str, Any], str]:
    """Construct an evolutionary branch DNA with emergent traits & coupled resource target. # [ALIFE-V3-GENETICS]"""
    trait_keys = list(TRAIT_LIMITS.keys())
    seed_sub = ""
    if role == "predator":
        digest = [".cell"]
        traits = {"ferocity": rng.randint(2, 3), "antitoxin": rng.randint(1, 2), "cold_resist": 1, "keen_sense": 1}
        brain = ["EAT", "EAT", rng.choice(["RANDOM_WALK", "FOLLOW_PHEROMONE", "MOVE_DOWN"]), "EAT", "REPRODUCE"]
        vision = rng.randint(2, 3)
        max_ap = rng.randint(2, 3)
        tox = ""
    elif role == "waste_eater":
        digest = sorted({f".{sub_ext}", ".dfhd", ".alga", ".crys", ".bone", ".spor", ".nect", ".toxn"})
        traits = {"chemosynthesis": rng.randint(2, 3), "armor": 2, "cold_resist": 1}
        brain = ["EAT", "EAT", rng.choice(["DIG", "RANDOM_WALK"]), "EAT", "REPRODUCE"]
        vision = 1
        max_ap = 2
        tox = "" if rng.random() < 0.5 else f"TOX_{rng.randrange(0xFFFF):04X}"
        seed_sub = sub_ext
    elif role == "scavenger":
        digest = [".dung"]
        traits = {"chemosynthesis": rng.randint(2, 3), "armor": 1, "cold_resist": 1}
        brain = ["EAT", "EAT", "RANDOM_WALK", "EAT", "REPRODUCE"]
        vision = 1
        max_ap = 2
        tox = f"TOX_{rng.randrange(0xFFFF):04X}"
        seed_sub = ""
    else:
        t1, t2 = rng.sample(["armor", "cold_resist", "keen_sense"], 2)
        digest = [".food"] if rng.random() < 0.7 else [".food", f".{sub_ext}"]
        traits = {t1: rng.randint(1, 2), t2: 1}
        move_op = rng.choice(["DIG", "MOVE_DOWN", "EMIT_PHEROMONE", "RANDOM_WALK"])
        brain = ["EAT", "EAT", move_op, "EAT", "REPRODUCE"]
        vision = rng.randint(1, 2)
        max_ap = 2
        tox = f"TOX_{rng.randrange(0xFFFF):04X}" if rng.random() < 0.35 else ""
        if f".{sub_ext}" in digest:
            seed_sub = sub_ext

    dna = {
        "vision": vision,
        "max_ap": max_ap,
        "digest": digest,
        "efficiency_pct": rng.randint(68, 80),
        "brain": brain,
        "toxic_hash": tox,
        "traits": normalize_traits(traits),
    }
    return dna, seed_sub
