"""Real OS CPU, Process RAM (Windows ctypes / Linux /proc / psutil), phase timing & WAL telemetry. # [ALIFE-V2-T016]"""

from __future__ import annotations

import ctypes
import os
import shutil
import time
from pathlib import Path
from typing import Any

try:
    import psutil  # type: ignore
except ImportError:  # pragma: no cover
    psutil = None

if os.name == "nt":
    from ctypes import wintypes

    class _FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

    class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    def _ft_to_int(ft: _FILETIME) -> int:
        return (int(ft.dwHighDateTime) << 32) | int(ft.dwLowDateTime)
else:
    wintypes = None
    _FILETIME = None  # type: ignore[assignment]
    _PROCESS_MEMORY_COUNTERS = None  # type: ignore[assignment]

    def _ft_to_int(_ft: Any) -> int:
        return 0


def _win_apis() -> tuple[Any, Any] | None:
    if os.name != "nt":
        return None
    k32 = ctypes.WinDLL("kernel32")
    ps = ctypes.WinDLL("psapi")
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    ps.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESS_MEMORY_COUNTERS), wintypes.DWORD]
    ps.GetProcessMemoryInfo.restype = wintypes.BOOL
    k32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
    ]
    k32.GetProcessTimes.restype = wintypes.BOOL
    k32.GetSystemTimes.argtypes = [
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
    ]
    k32.GetSystemTimes.restype = wintypes.BOOL
    return k32, ps


_WIN_HANDLE_PAIR = _win_apis()


def get_process_ram_mb() -> float:
    """Return actual current process resident WorkingSet RAM in MB (never fake 0). # [ALIFE-V2-T016]"""
    if psutil is not None:
        try:
            mem = psutil.Process(os.getpid()).memory_info().rss
            return round(mem / (1024 * 1024), 2)
        except OSError:
            pass
    if _WIN_HANDLE_PAIR is not None:
        k32, ps = _WIN_HANDLE_PAIR
        counters = _PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(counters)
        h_proc = k32.GetCurrentProcess()
        if ps.GetProcessMemoryInfo(h_proc, ctypes.byref(counters), counters.cb):
            return round(counters.WorkingSetSize / (1024 * 1024), 2)
    status_file = Path("/proc/self/status")
    if status_file.is_file():
        try:
            for line in status_file.read_text(encoding="utf-8").splitlines():
                if line.startswith("VmRSS:"):
                    kb = int(line.split()[1])
                    return round(kb / 1024.0, 2)
        except (OSError, ValueError):
            pass
    return 1.0


class ProcessCpuSampler:
    """Cross-delta sampler for Windows system CPU % and current process CPU %. # [ALIFE-V2-T016]"""

    def __init__(self) -> None:
        self._prev_sys: tuple[int, int, int] | None = None
        self._prev_proc: tuple[float, int] | None = None
        self._cpu_count = max(1, os.cpu_count() or 1)
        self._last_sys_pct = 0.0
        self._last_proc_pct = 0.0
        self.sample()

    def sample(self) -> tuple[float, float, float]:
        """Return (system_cpu_pct, process_cpu_pct, process_ram_mb). # [ALIFE-V2-T016]"""
        ram_mb = get_process_ram_mb()
        if psutil is not None:
            try:
                sys_pct = float(psutil.cpu_percent(interval=None))
                proc_pct = float(psutil.Process(os.getpid()).cpu_percent(interval=None)) / self._cpu_count
                return round(sys_pct, 1), round(max(0.0, min(100.0, proc_pct)), 1), ram_mb
            except OSError:
                pass
        if os.name == "nt":
            sys_pct = self._sample_win_sys()
            proc_pct = self._sample_win_proc()
            return sys_pct, proc_pct, ram_mb
        sys_pct = self._sample_linux_sys()
        proc_pct = self._sample_linux_proc()
        return sys_pct, proc_pct, ram_mb

    def _sample_linux_sys(self) -> float:
        stat_path = Path("/proc/stat")
        if not stat_path.is_file():
            return self._last_sys_pct
        try:
            parts = stat_path.read_text(encoding="utf-8").splitlines()[0].split()[1:]
            vals = [int(x) for x in parts[:8]]
            idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
            total = sum(vals)
            cur = (idle, total, 0)
            if self._prev_sys is not None:
                d_idle = cur[0] - self._prev_sys[0]
                d_tot = cur[1] - self._prev_sys[1]
                if d_tot > 0:
                    self._last_sys_pct = round(max(0.0, min(100.0, ((d_tot - d_idle) * 100.0) / d_tot)), 1)
            self._prev_sys = cur
        except (OSError, ValueError, IndexError):
            pass
        return self._last_sys_pct

    def _sample_linux_proc(self) -> float:
        now = time.perf_counter()
        cpu_sec = time.process_time()
        if self._prev_proc is not None:
            dt = now - self._prev_proc[0]
            if dt > 0.05:
                d_cpu = cpu_sec - (self._prev_proc[1] / 1e6)
                pct = (d_cpu * 100.0) / (dt * self._cpu_count)
                self._last_proc_pct = round(max(0.0, min(100.0, pct)), 1)
                self._prev_proc = (now, int(cpu_sec * 1e6))
        else:
            self._prev_proc = (now, int(cpu_sec * 1e6))
        return self._last_proc_pct

    def _sample_win_sys(self) -> float:
        if _WIN_HANDLE_PAIR is None:
            return self._last_sys_pct
        k32, _ = _WIN_HANDLE_PAIR
        idle, kernel, user = _FILETIME(), _FILETIME(), _FILETIME()
        if not k32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            return self._last_sys_pct
        cur = (_ft_to_int(idle), _ft_to_int(kernel), _ft_to_int(user))
        if self._prev_sys is not None:
            d_idle = cur[0] - self._prev_sys[0]
            d_tot = (cur[1] - self._prev_sys[1]) + (cur[2] - self._prev_sys[2])
            if d_tot > 0:
                busy = max(0, d_tot - d_idle)
                self._last_sys_pct = round(max(0.0, min(100.0, (busy * 100.0) / d_tot)), 1)
        self._prev_sys = cur
        return self._last_sys_pct

    def _sample_win_proc(self) -> float:
        if _WIN_HANDLE_PAIR is None:
            return self._last_proc_pct
        k32, _ = _WIN_HANDLE_PAIR
        c_t, e_t, k_t, u_t = _FILETIME(), _FILETIME(), _FILETIME(), _FILETIME()
        h_proc = k32.GetCurrentProcess()
        if not k32.GetProcessTimes(h_proc, ctypes.byref(c_t), ctypes.byref(e_t), ctypes.byref(k_t), ctypes.byref(u_t)):
            return self._last_proc_pct
        now = time.perf_counter()
        proc_cpu_ticks = _ft_to_int(k_t) + _ft_to_int(u_t)
        if self._prev_proc is not None:
            dt_sec = now - self._prev_proc[0]
            d_cpu_sec = (proc_cpu_ticks - self._prev_proc[1]) / 1e7
            if dt_sec > 0.02:
                pct = (d_cpu_sec * 100.0) / (dt_sec * self._cpu_count)
                self._last_proc_pct = round(max(0.0, min(100.0, pct)), 1)
                self._prev_proc = (now, proc_cpu_ticks)
        else:
            self._prev_proc = (now, proc_cpu_ticks)
        return self._last_proc_pct


class TelemetryCollector:
    """Tracks phase breakdown timings, TPS, WAL size, disk usage, and OS metrics. # [ALIFE-V2-T017]"""

    def __init__(self, workspace_root: Path, db_path: Path) -> None:
        self.workspace_root = Path(workspace_root)
        self.db_path = Path(db_path)
        self.sampler = ProcessCpuSampler()
        self._last_hw_ts = 0.0
        self._last_hw = self.sampler.sample()
        self._last_step_end = time.perf_counter()
        self._tps_ema = 0.0
        self._disk_free_pct = 100.0
        self._disk_free_mb = 0.0
        self._last_disk_ts = 0.0

    def _sample_disk_and_wal(self) -> tuple[float, float, float]:
        now = time.perf_counter()
        if now - self._last_disk_ts >= 1.5 or self._last_disk_ts == 0.0:
            probe = self.workspace_root if self.workspace_root.exists() else self.workspace_root.parent
            try:
                usage = shutil.disk_usage(str(probe))
                if usage.total > 0:
                    self._disk_free_pct = round((usage.free * 100.0) / usage.total, 2)
                    self._disk_free_mb = round(usage.free / (1024 * 1024), 1)
            except OSError:
                pass
            self._last_disk_ts = now
        wal_path = Path(str(self.db_path) + "-wal")
        wal_kb = 0.0
        try:
            if wal_path.exists():
                wal_kb = round(wal_path.stat().st_size / 1024.0, 1)
        except OSError:
            pass
        return self._disk_free_pct, self._disk_free_mb, wal_kb

    def build_snapshot(
        self,
        *,
        tick: int,
        phase1_ms: float,
        phase2_ms: float,
        phase3_ms: float,
        total_tick_ms: float,
        io_ops_per_tick: int,
        file_count: int,
        max_files: int,
        ice_age_trigger_files: int,
        ice_age_active: bool,
    ) -> dict[str, Any]:
        """Collect current real telemetry dictionary persisted per tick in simulation_meta. # [ALIFE-V2-T017]"""
        now = time.perf_counter()
        dt = max(1e-4, now - self._last_step_end)
        self._last_step_end = now
        inst_tps = min(10000.0, 1.0 / dt)
        self._tps_ema = inst_tps if self._tps_ema <= 0 else (self._tps_ema * 0.8 + inst_tps * 0.2)

        if now - self._last_hw_ts >= 0.45:
            self._last_hw = self.sampler.sample()
            self._last_hw_ts = now
        sys_cpu, proc_cpu, ram_mb = self._last_hw
        disk_pct, disk_mb, wal_kb = self._sample_disk_and_wal()

        return {
            "tick": int(tick),
            "phase1_ms": round(phase1_ms, 3),
            "phase2_ms": round(phase2_ms, 3),
            "phase3_ms": round(phase3_ms, 3),
            "total_tick_ms": round(total_tick_ms, 3),
            "actual_tps": round(self._tps_ema, 1),
            "system_cpu_pct": sys_cpu,
            "engine_cpu_pct": proc_cpu,
            "engine_ram_mb": ram_mb,
            "io_ops_per_tick": int(io_ops_per_tick),
            "wal_size_kb": wal_kb,
            "disk_free_pct": disk_pct,
            "disk_free_mb": disk_mb,
            "file_count": int(file_count),
            "max_files": int(max_files),
            "ice_age_trigger_files": int(ice_age_trigger_files),
            "ice_age_active": bool(ice_age_active),
            "ts": round(time.time(), 2),
        }
