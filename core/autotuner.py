"""Autonomous 24/7 Resource & Ecology Auto-Tuner (CPU, Food Flow, Diversity & Disk Guard). # [ALIFE-V33-AUTO]"""

from __future__ import annotations

import json
from typing import Any

from core.homeostasis import measure_world_health


class AutoTuner:
    """Self-adjusts tick pacing, food replenishment rate, and mutation rate within safe bounds. # [ALIFE-V33-AUTO]"""

    def __init__(self, base_tick_rate_ms: int = 50, base_food_spawn: int = 4, base_mutation_pct: int = 3) -> None:
        self.base_tick_rate_ms = max(0, int(base_tick_rate_ms))
        self.base_food_spawn = max(1, int(base_food_spawn))
        self.base_mutation_pct = max(1, int(base_mutation_pct))
        self.interval_ticks = 40
        self.adjustments_total = 0
        self.last_action = "Ổn định (chưa cần điều chỉnh)"
        self.last_tick = 0
        self.history: list[dict[str, Any]] = []
        self.last_cpu_pct = 0.0
        self.last_food_count = 0
        self.last_shannon = 0.0
        self.status_mode = "BALANCED"

    def evaluate(self, engine: Any, tick: int) -> dict[str, Any]:
        """Run periodic closed-loop self-tuning without violating integer ledger or blind instincts. # [ALIFE-V33-AUTO]"""
        if tick <= 0 or tick % self.interval_ticks != 0:
            return self.snapshot(engine)

        tel_raw = engine.cache.pending_meta.get("telemetry") or "{}"
        try:
            tel = json.loads(tel_raw)
        except Exception:
            tel = {}
        cpu_pct = float(tel.get("system_cpu_pct", 0.0))
        tick_ms = float(tel.get("total_tick_ms", 0.0))
        disk_pct = float(tel.get("disk_free_pct", 100.0))
        snap = measure_world_health(engine)
        food_now = sum(1 for e in engine.cache.entities.values() if e.ext == "food" and not e.is_dead)
        total_files = len(engine.cache.entities)

        self.last_cpu_pct = round(cpu_pct, 1)
        self.last_food_count = food_now
        self.last_shannon = snap.shannon_h
        self.last_tick = tick
        notes: list[str] = []

        # 1. CPU & Tick-Pacing Auto-Balance (respects user-locked speed & tuning; only throttles extreme CPU > 88%) # [ALIFE-V6-CTRL]
        ctrl = getattr(engine, "runtime_controls", None)
        locked_spd = bool(ctrl and ctrl.user_locked_speed)
        cur_rate = int(engine.live_tick_rate_ms if engine.live_tick_rate_ms is not None else self.base_tick_rate_ms)
        if cur_rate > 0 and (not locked_spd or cpu_pct >= 90.0):
            if cpu_pct >= (90.0 if locked_spd else 78.0) or (not locked_spd and tick_ms > max(60.0, cur_rate * 0.85)):
                new_rate = min(500, cur_rate + 25)
                if new_rate != cur_rate:
                    engine.live_tick_rate_ms = new_rate
                    notes.append(f"Giãn nhịp tick {cur_rate}→{new_rate}ms (CPU {cpu_pct:.0f}%)")
            elif not locked_spd and cpu_pct <= 45.0 and cur_rate > self.base_tick_rate_ms and tick_ms < cur_rate * 0.55:
                new_rate = max(self.base_tick_rate_ms, cur_rate - 15)
                if new_rate != cur_rate:
                    engine.live_tick_rate_ms = new_rate
                    notes.append(f"Tăng tốc tick {cur_rate}→{new_rate}ms (CPU rảnh {cpu_pct:.0f}%)")

        # 2. Food-Flow Auto-Balance (respects user-locked food rate unless near Ice Age)
        locked_food = bool(ctrl and ctrl.user_locked_food)
        cur_food_rate = engine.spawner.food_spawn_override
        eff_food_rate = self.base_food_spawn if cur_food_rate is None else int(cur_food_rate)
        low_band = max(260, snap.herbivores + 160)
        high_band = max(1100, snap.herbivores * 3 + 450)
        if not locked_food and food_now < low_band and total_files < int(engine.settings.ice_age_trigger_files * 0.72):
            next_fr = min(12, eff_food_rate + 1)
            if next_fr != eff_food_rate:
                engine.spawner.food_spawn_override = next_fr
                notes.append(f"Tăng rơi thức ăn {eff_food_rate}→{next_fr}/hang (.food={food_now})")
        elif (not locked_food and food_now > high_band or total_files > int(engine.settings.ice_age_trigger_files * 0.80)) and eff_food_rate > 2:
            next_fr = max(2, eff_food_rate - 1)
            if next_fr != eff_food_rate:
                engine.spawner.food_spawn_override = next_fr
                notes.append(f"Giảm rơi thức ăn {eff_food_rate}→{next_fr}/hang (.food={food_now}, files={total_files})")

        # 3. Evolutionary Diversity Auto-Tuner (respects user-locked mutation rate)
        locked_mut = bool(ctrl and ctrl.user_locked_mutation)
        cur_mut = int(engine.live_mutation_rate_pct if engine.live_mutation_rate_pct is not None else self.base_mutation_pct)
        if not locked_mut and snap.live_cells >= 18 and snap.shannon_h < 1.35 and cur_mut < 6:
            engine.live_mutation_rate_pct = cur_mut + 1
            notes.append(f"Tăng đột biến {cur_mut}%→{cur_mut + 1}% (H'={snap.shannon_h:.2f})")
        elif not locked_mut and snap.shannon_h >= 2.25 and cur_mut > self.base_mutation_pct:
            engine.live_mutation_rate_pct = cur_mut - 1
            notes.append(f"Hạ đột biến {cur_mut}%→{cur_mut - 1}% (H'={snap.shannon_h:.2f})")

        # 4. Status classification
        if disk_pct < 12.0 or cpu_pct >= 82.0:
            self.status_mode = "THROTTLING"
        elif notes:
            self.status_mode = "TUNING"
        else:
            self.status_mode = "BALANCED"

        if notes:
            summary = " | ".join(notes)
            self.adjustments_total += len(notes)
            self.last_action = summary
            self.history.append({"tick": tick, "mode": self.status_mode, "summary": summary})
            if len(self.history) > 15:
                self.history = self.history[-15:]
            engine.cache.log_event(tick, "AUTOTUNER", "INFO", f"Tự điều chỉnh: {summary}")

        payload = self.snapshot(engine)
        engine.cache.pending_meta["autotuner_json"] = json.dumps(payload, ensure_ascii=False)
        return payload

    def snapshot(self, engine: Any | None = None) -> dict[str, Any]:
        return {
            "enabled": True,
            "mode": self.status_mode,
            "last_tick": self.last_tick,
            "adjustments_total": self.adjustments_total,
            "last_action": self.last_action,
            "live_tick_rate_ms": int(
                engine.live_tick_rate_ms
                if (engine is not None and engine.live_tick_rate_ms is not None)
                else self.base_tick_rate_ms
            ),
            "live_food_spawn_rate": int(
                engine.spawner.food_spawn_override
                if (engine is not None and engine.spawner.food_spawn_override is not None)
                else self.base_food_spawn
            ),
            "live_mutation_rate_pct": int(
                engine.live_mutation_rate_pct
                if (engine is not None and engine.live_mutation_rate_pct is not None)
                else self.base_mutation_pct
            ),
            "last_cpu_pct": self.last_cpu_pct,
            "last_food_count": self.last_food_count,
            "last_shannon": self.last_shannon,
            "history": self.history[-6:],
        }
