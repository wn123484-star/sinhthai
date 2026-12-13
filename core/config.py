"""Configuration loader and storage mode resolver. # [ALIFE-T002]"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


VALID_STORAGE_MODES = frozenset({"ramdisk", "local_sandbox", "memory_lab"})


@dataclass(frozen=True)
class MaintenanceConfig:
    audit_interval: int = 100
    disk_check_interval: int = 500
    evaporate_prune_interval: int = 1000
    snapshot_interval: int = 5000
    tamper_sample_pct: int = 5
    inert_erosion_min_pct: int = 2
    inert_erosion_max_pct: int = 5


@dataclass(frozen=True)
class PhysicsConfig:
    base_bmr: int = 2
    absorption_cap_pct: int = 70
    dung_decay_pct: int = 30
    reproduce_share_pct: int = 40
    reproduce_survival_ticks: int = 5
    pheromone_energy_tax: int = 15
    toxic_poison_penalty: int = 40
    virus_bmr_multiplier: int = 2
    virus_duration_ticks: int = 50
    max_cell_energy: int = 2000
    ttl_food: int = 180
    ttl_dung: int = 240
    ttl_pher: int = 15
    ttl_virx: int = 400
    inert_durability_min: int = 3000
    inert_durability_max: int = 5000
    default_food_energy: int = 120
    mutation_rate_pct: int = 4


@dataclass(frozen=True)
class EcologyConfig:
    initial_biomes: int = 6
    initial_food_per_biome: int = 16
    initial_founders_per_biome: int = 6
    founder_energy: int = 320
    food_spawn_interval: int = 1
    food_spawn_per_biome: int = 3
    virx_spawn_interval: int = 250
    climate_cycle_ticks: int = 180
    auto_reseed_on_extinction: bool = False
    dynamic_food_enabled: bool = True
    mutant_radiation_interval: int = 140
    self_test_window_ticks: int = 180
    elite_revive_cooldown_ticks: int = 80
    governor_enabled: bool = True


@dataclass(frozen=True)
class DashboardConfig:
    host: str = "127.0.0.1"
    port: int = 8765
    sliding_window_ticks: int = 10000
    ws_interval_ms: int = 250


@dataclass(frozen=True)
class Settings:
    storage_mode: str = "local_sandbox"
    requested_storage_mode: str = "ramdisk"
    fallback_used: bool = False
    workspace_root: Path = field(default_factory=lambda: Path("./Ecosystem_Workspace").resolve())
    backup_dir: Path = field(default_factory=lambda: Path("./Ecosystem_Backup").resolve())
    ramdisk_root: str = "R:\\Ecosystem"
    local_sandbox_root: str = "./Ecosystem_Workspace"
    local_sandbox_min_free_mb: int = 1024
    disk_warning_free_pct: int = 10
    disk_critical_free_pct: int = 5
    tick_rate_ms: int = 50
    cpu_throttle_pct: int = 85
    cpu_throttle_tick_ms: int = 200
    max_files: int = 20000
    ice_age_trigger_files: int = 19000
    ice_age_recover_files: int = 15000
    ice_age_bmr_multiplier: int = 10
    folder_capacity: int = 500
    survival_buffer_capacity: int = 1000
    survival_buffer_ticks: int = 10
    wasteland_pioneer_margin: int = 5
    max_depth: int = 5
    max_path_length: int = 240
    batch_size: int = 500
    cell_disk_sync_interval: int = 25
    maintenance: MaintenanceConfig = field(default_factory=MaintenanceConfig)
    physics: PhysicsConfig = field(default_factory=PhysicsConfig)
    ecology: EcologyConfig = field(default_factory=EcologyConfig)
    dashboard: DashboardConfig = field(default_factory=DashboardConfig)

    @property
    def db_path(self) -> Path:
        return self.workspace_root / "manifest.sqlite3"


def _drive_exists(ramdisk_root: str) -> bool:
    if os.name != "nt" and len(ramdisk_root) >= 2 and ramdisk_root[1] == ":":
        return False
    drive, _ = os.path.splitdrive(ramdisk_root)
    if drive:
        return os.path.exists(drive + os.sep)
    return Path(ramdisk_root).parent.exists()


def resolve_storage_mode(
    requested_mode: str,
    ramdisk_root: str,
    local_sandbox_root: str,
    base_dir: Path | None = None,
) -> tuple[str, Path, bool]:
    """Resolve active storage mode, auto-falling back when R:\\ is unavailable. # [ALIFE-T002]"""
    anchor = base_dir if base_dir is not None else Path.cwd()
    if requested_mode not in VALID_STORAGE_MODES:
        raise ValueError(f"Unsupported storage_mode: {requested_mode}")
    local_path = Path(local_sandbox_root)
    if not local_path.is_absolute():
        local_path = (anchor / local_path).resolve()
    if requested_mode == "ramdisk":
        if _drive_exists(ramdisk_root):
            return "ramdisk", Path(ramdisk_root).resolve(), False
        return "local_sandbox", local_path, True
    if requested_mode == "memory_lab":
        return "memory_lab", local_path, False
    return "local_sandbox", local_path, False


def _build_subconfig(cls: type[Any], raw: dict[str, Any] | None) -> Any:
    if not raw:
        return cls()
    valid_keys = set(cls.__dataclass_fields__.keys())
    filtered: dict[str, Any] = {}
    for k, v in raw.items():
        if k not in valid_keys:
            continue
        default_val = getattr(cls, k, None)
        if isinstance(default_val, bool):
            filtered[k] = bool(v)
        elif isinstance(default_val, int):
            filtered[k] = int(v)
        else:
            filtered[k] = v
    return cls(**filtered)


def load_settings(
    config_path: str | Path = "settings.json",
    storage_mode_override: str | None = None,
    workspace_override: str | Path | None = None,
    backup_override: str | Path | None = None,
) -> Settings:
    """Load settings.json into immutable Settings with safe defaults. # [ALIFE-T002]"""
    cfg_file = Path(config_path).resolve()
    base_dir = cfg_file.parent if cfg_file.exists() else Path.cwd()
    raw: dict[str, Any] = {}
    if cfg_file.exists():
        raw = json.loads(cfg_file.read_text(encoding="utf-8"))

    requested_mode = storage_mode_override or str(raw.get("storage_mode", "ramdisk"))
    ramdisk_root = str(raw.get("ramdisk_root", "R:\\Ecosystem"))
    local_root = str(raw.get("local_sandbox_root", "./Ecosystem_Workspace"))
    resolved_mode, workspace_root, fallback = resolve_storage_mode(
        requested_mode, ramdisk_root, local_root, base_dir=base_dir
    )
    if workspace_override is not None:
        workspace_root = Path(workspace_override).resolve()

    raw_backup = backup_override if backup_override is not None else raw.get("backup_dir", "./Ecosystem_Backup")
    backup_path = Path(str(raw_backup))
    if not backup_path.is_absolute():
        backup_path = (base_dir / backup_path).resolve()

    return Settings(
        storage_mode=resolved_mode,
        requested_storage_mode=requested_mode,
        fallback_used=fallback,
        workspace_root=workspace_root,
        backup_dir=backup_path,
        ramdisk_root=ramdisk_root,
        local_sandbox_root=local_root,
        local_sandbox_min_free_mb=int(raw.get("local_sandbox_min_free_mb", 1024)),
        disk_warning_free_pct=int(raw.get("disk_warning_free_pct", 10)),
        disk_critical_free_pct=int(raw.get("disk_critical_free_pct", 5)),
        tick_rate_ms=int(raw.get("tick_rate_ms", 50)),
        cpu_throttle_pct=int(raw.get("cpu_throttle_pct", 85)),
        cpu_throttle_tick_ms=int(raw.get("cpu_throttle_tick_ms", 200)),
        max_files=int(raw.get("max_files", 20000)),
        ice_age_trigger_files=int(raw.get("ice_age_trigger_files", 19000)),
        ice_age_recover_files=int(raw.get("ice_age_recover_files", 15000)),
        ice_age_bmr_multiplier=int(raw.get("ice_age_bmr_multiplier", 10)),
        folder_capacity=int(raw.get("folder_capacity", 500)),
        survival_buffer_capacity=int(raw.get("survival_buffer_capacity", 1000)),
        survival_buffer_ticks=int(raw.get("survival_buffer_ticks", 10)),
        wasteland_pioneer_margin=int(raw.get("wasteland_pioneer_margin", 5)),
        max_depth=int(raw.get("max_depth", 5)),
        max_path_length=int(raw.get("max_path_length", 240)),
        batch_size=int(raw.get("batch_size", 500)),
        cell_disk_sync_interval=int(raw.get("cell_disk_sync_interval", 25)),
        maintenance=_build_subconfig(MaintenanceConfig, raw.get("maintenance")),
        physics=_build_subconfig(PhysicsConfig, raw.get("physics")),
        ecology=_build_subconfig(EcologyConfig, raw.get("ecology")),
        dashboard=_build_subconfig(DashboardConfig, raw.get("dashboard")),
    )
