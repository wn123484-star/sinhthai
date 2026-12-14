"""Persistent Runtime & Environment Controls (Speed, BMR, Food, Virus, Climate, Corridors, HGT). # [ALIFE-V8-CTRL]"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


def _safe_int(val: Any, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(val)))
    except (TypeError, ValueError):
        return default


def _safe_opt_int(val: Any, lo: int, hi: int) -> int | None:
    if val is None or val == "":
        return None
    try:
        return max(lo, min(hi, int(val)))
    except (TypeError, ValueError):
        return None


@dataclass
class RuntimeControls:
    is_paused: bool = False
    speed_multiplier: int = 1
    tick_rate_ms: int | None = None
    mutation_rate_pct: int | None = None
    food_spawn_per_biome: int | None = None
    food_energy_override: int | None = None
    bmr_scale_pct: int = 100
    virx_interval_override: int | None = None
    climate_cycle_override: int | None = None
    max_caves_override: int = 128
    micro_climate_enabled: bool = True
    corridors_enabled: bool = True
    hgt_enabled: bool = True
    auto_reseed_on_extinction: bool = False
    climate_override: str = ""
    climate_until_tick: int = 0
    forced_ice_age: bool = False
    user_locked_speed: bool = False
    user_locked_mutation: bool = False
    user_locked_food: bool = False
    updated_tick: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "RuntimeControls":
        if not isinstance(data, dict):
            return cls()
        return cls(
            is_paused=bool(data.get("is_paused", False)),
            speed_multiplier=_safe_int(data.get("speed_multiplier", 1), 1, 1, 50),
            tick_rate_ms=_safe_opt_int(data.get("tick_rate_ms"), 0, 2000),
            mutation_rate_pct=_safe_opt_int(data.get("mutation_rate_pct"), 1, 40),
            food_spawn_per_biome=_safe_opt_int(data.get("food_spawn_per_biome"), 0, 25),
            food_energy_override=_safe_opt_int(data.get("food_energy_override"), 50, 350),
            bmr_scale_pct=_safe_int(data.get("bmr_scale_pct", 100), 100, 50, 300),
            virx_interval_override=_safe_opt_int(data.get("virx_interval_override"), 0, 500),
            climate_cycle_override=_safe_opt_int(data.get("climate_cycle_override"), 60, 800),
            max_caves_override=_safe_int(data.get("max_caves_override", 128), 128, 24, 160),
            micro_climate_enabled=bool(data.get("micro_climate_enabled", True)),
            corridors_enabled=bool(data.get("corridors_enabled", True)),
            hgt_enabled=bool(data.get("hgt_enabled", True)),
            auto_reseed_on_extinction=bool(data.get("auto_reseed_on_extinction", False)),
            climate_override=str(data.get("climate_override") or ""),
            climate_until_tick=_safe_int(data.get("climate_until_tick", 0), 0, 0, 10**9),
            forced_ice_age=bool(data.get("forced_ice_age", False)),
            user_locked_speed=bool(data.get("user_locked_speed", False)),
            user_locked_mutation=bool(data.get("user_locked_mutation", False)),
            user_locked_food=bool(data.get("user_locked_food", False)),
            updated_tick=_safe_int(data.get("updated_tick", 0), 0, 0, 10**9),
        )


def controls_file_path(backup_dir: Path) -> Path:
    return Path(backup_dir) / "runtime_controls.json"


def load_persisted_controls(backup_dir: Path, meta_json: str = "") -> RuntimeControls:
    """Load controls preferring SQLite meta if newer, falling back to Backup JSON across restarts. # [ALIFE-V7-CTRL]"""
    disk_data: dict[str, Any] | None = None
    fp = controls_file_path(backup_dir)
    if fp.is_file():
        try:
            disk_data = json.loads(fp.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            disk_data = None
    meta_data: dict[str, Any] | None = None
    if meta_json:
        try:
            meta_data = json.loads(meta_json)
        except ValueError:
            meta_data = None
    if meta_data and disk_data:
        mt = int(meta_data.get("updated_tick", 0) or 0)
        dt = int(disk_data.get("updated_tick", 0) or 0)
        return RuntimeControls.from_dict(meta_data if mt >= dt else disk_data)
    return RuntimeControls.from_dict(meta_data or disk_data)


def save_persisted_controls(backup_dir: Path, ctrl: RuntimeControls) -> str:
    """Atomically write runtime_controls.json and return JSON string for SQLite meta. # [ALIFE-V7-CTRL]"""
    raw = json.dumps(ctrl.to_dict(), ensure_ascii=False)
    try:
        fp = controls_file_path(backup_dir)
        fp.parent.mkdir(parents=True, exist_ok=True)
        tmp = fp.with_suffix(".json.tmp")
        tmp.write_text(raw, encoding="utf-8")
        os.replace(tmp, fp)
    except OSError:
        pass
    return raw
