"""OS Guardian: 19k Ice Age, 20k hard cap, <5% disk hibernate, >85% CPU governor. # [ALIFE-T007]"""

from __future__ import annotations

import ctypes
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from core.config import Settings

try:
    import psutil  # type: ignore
    HAVE_PSUTIL = True
except ImportError:
    psutil = None
    HAVE_PSUTIL = False


class _FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]


@dataclass
class GuardianStatus:
    total_files: int
    ice_age_active: bool
    hard_cap_reached: bool
    disk_free_pct: float
    disk_free_mb: int
    disk_warning: bool
    emergency_hibernate: bool
    cpu_pct: float
    tick_delay_ms: int


class OSGuardian:
    """Protects RAM/Disk/CPU from ecosystem runaway without external killer AI. # [ALIFE-T007]"""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.ice_age_active = False
        self.forced_ice_age = False
        self.emergency_hibernate = False
        self.disk_warning = False
        self._last_cpu_times: tuple[int, int, int] | None = None
        self._last_cpu_pct: float = 0.0
        self._last_cpu_ts: float = 0.0

    def evaluate_population(self, total_files: int) -> tuple[bool, bool]:
        """Apply Ice Age hysteresis (trigger >= 19k, recover < 15k) and 20k hard cap. # [ALIFE-T007]"""
        if self.forced_ice_age or total_files >= self.settings.ice_age_trigger_files:
            self.ice_age_active = True
        elif self.ice_age_active and total_files < self.settings.ice_age_recover_files:
            self.ice_age_active = False
        hard_cap = total_files >= self.settings.max_files
        return self.ice_age_active, hard_cap

    def current_bmr_multiplier(self) -> int:
        return self.settings.ice_age_bmr_multiplier if self.ice_age_active else 1

    def check_disk_space(
        self,
        *,
        override_free_pct: float | None = None,
        override_free_mb: int | None = None,
        strict_pct_only: bool | None = None,
    ) -> tuple[float, int, bool, bool]:
        """Inspect partition space; guard <5% cleanly across ramdisk vs local_sandbox. # [ALIFE-T007]"""
        if override_free_pct is not None:
            free_pct = float(override_free_pct)
            free_mb = int(override_free_mb if override_free_mb is not None else 500)
        else:
            target = self.settings.workspace_root if self.settings.workspace_root.exists() else Path.cwd()
            usage = shutil.disk_usage(target)
            free_pct = (usage.free * 100.0) / max(1, usage.total)
            free_mb = int(usage.free // (1024 * 1024))

        warn = free_pct < float(self.settings.disk_warning_free_pct)
        critical_pct = free_pct < float(self.settings.disk_critical_free_pct)
        if strict_pct_only is None:
            strict = self.settings.storage_mode == "ramdisk"
        else:
            strict = strict_pct_only

        if self.settings.storage_mode == "memory_lab" and override_free_pct is None:
            hibernate = False
        elif strict:
            hibernate = critical_pct
        else:
            hibernate = critical_pct and (free_mb < self.settings.local_sandbox_min_free_mb)

        self.disk_warning = warn
        self.emergency_hibernate = hibernate
        return round(free_pct, 2), free_mb, warn, hibernate

    def sample_cpu_pct(self) -> float:
        """Read system CPU % via psutil or Windows GetSystemTimes fallback (cached 0.5s). # [ALIFE-T007]"""
        now = time.perf_counter()
        if self._last_cpu_ts > 0.0 and (now - self._last_cpu_ts) < 0.5:
            return self._last_cpu_pct
        self._last_cpu_ts = now
        if HAVE_PSUTIL and psutil is not None:
            self._last_cpu_pct = float(psutil.cpu_percent(interval=None))
            return self._last_cpu_pct
        if os.name == "nt":
            idle, kernel, user = _FILETIME(), _FILETIME(), _FILETIME()
            if ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
                i = (idle.dwHighDateTime << 32) | idle.dwLowDateTime
                k = (kernel.dwHighDateTime << 32) | kernel.dwLowDateTime
                u = (user.dwHighDateTime << 32) | user.dwLowDateTime
                if self._last_cpu_times is not None:
                    pi, pk, pu = self._last_cpu_times
                    di, dk, du = i - pi, k - pk, u - pu
                    total = dk + du
                    if total > 0:
                        busy = total - di
                        self._last_cpu_pct = max(0.0, min(100.0, (busy * 100.0) / total))
                self._last_cpu_times = (i, k, u)
        return self._last_cpu_pct

    def govern_tick_delay_ms(self, *, cpu_override: float | None = None) -> tuple[float, int]:
        cpu = float(cpu_override) if cpu_override is not None else self.sample_cpu_pct()
        if cpu > float(self.settings.cpu_throttle_pct):
            return cpu, self.settings.cpu_throttle_tick_ms
        return cpu, self.settings.tick_rate_ms

    def inspect(
        self,
        total_files: int,
        *,
        check_disk: bool = True,
        cpu_override: float | None = None,
    ) -> GuardianStatus:
        ice, cap = self.evaluate_population(total_files)
        if check_disk:
            free_pct, free_mb, warn, hib = self.check_disk_space()
        else:
            free_pct, free_mb, warn, hib = 100.0, 0, self.disk_warning, self.emergency_hibernate
        cpu, delay = self.govern_tick_delay_ms(cpu_override=cpu_override)
        return GuardianStatus(
            total_files=total_files,
            ice_age_active=ice,
            hard_cap_reached=cap,
            disk_free_pct=free_pct,
            disk_free_mb=free_mb,
            disk_warning=warn,
            emergency_hibernate=hib,
            cpu_pct=round(cpu, 2),
            tick_delay_ms=delay,
        )
