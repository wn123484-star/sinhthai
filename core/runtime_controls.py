"""Persistent Runtime & Environment Controls (Speed 1x/5x/20x/50x, BMR, Food, Virus, Climate). # [ALIFE-V7-CTRL]"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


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
        tr = data.get("tick_rate_ms")
        mr = data.get("mutation_rate_pct")
        fs = data.get("food_spawn_per_biome")
        fe = data.get("food_energy_override")
        vi = data.get("virx_interval_override")
        cc = data.get("climate_cycle_override")
        return cls(
            is_paused=bool(data.get("is_paused", False)),
            speed_multiplier=max(1, min(50, int(data.get("speed_multiplier", 1) or 1))),
            tick_rate_ms=max(0, min(2000, int(tr))) if tr is not None else None,
            mutation_rate_pct=max(1, min(40, int(mr))) if mr is not None else None,
            food_spawn_per_biome=max(0, min(25, int(fs))) if fs is not None else None,
            food_energy_override=max(50, min(350, int(fe))) if fe is not None else None,
            bmr_scale_pct=max(50, min(300, int(data.get("bmr_scale_pct", 100) or 100))),
            virx_interval_override=max(0, min(500, int(vi))) if vi is not None else None,
            climate_cycle_override=max(60, min(800, int(cc))) if cc is not None else None,
            max_caves_override=max(24, min(160, int(data.get("max_caves_override", 128) or 128))),
            micro_climate_enabled=bool(data.get("micro_climate_enabled", True)),
            auto_reseed_on_extinction=bool(data.get("auto_reseed_on_extinction", False)),
            climate_override=str(data.get("climate_override") or ""),
            climate_until_tick=max(0, int(data.get("climate_until_tick", 0) or 0)),
            forced_ice_age=bool(data.get("forced_ice_age", False)),
            user_locked_speed=bool(data.get("user_locked_speed", False)),
            user_locked_mutation=bool(data.get("user_locked_mutation", False)),
            user_locked_food=bool(data.get("user_locked_food", False)),
            updated_tick=max(0, int(data.get("updated_tick", 0) or 0)),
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
