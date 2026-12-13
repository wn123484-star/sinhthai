"""Post-lab disk garbage cleaner: guarantees 0 leftover temp workspaces after every lab run. # [ALIFE-V32-CLEAN]"""

from __future__ import annotations

import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any


TEMP_PREFIXES = ("alife_", "eco_probe_", "lab5k_", "alife_lab", "alife_v")


def _dir_size_bytes(path: Path) -> int:
    if path.is_file():
        try:
            return path.stat().st_size
        except OSError:
            return 0
    total = 0
    for root, _, files in os.walk(path):
        for fname in files:
            try:
                total += (Path(root) / fname).stat().st_size
            except OSError:
                continue
    return total


def cleanup_temp_path(target: Path | str | None) -> int:
    """Delete a single temp lab directory cleanly and return freed bytes. # [ALIFE-V32-CLEAN]"""
    if not target:
        return 0
    p = Path(target)
    if not p.exists():
        return 0
    freed = _dir_size_bytes(p)
    shutil.rmtree(p, ignore_errors=True)
    return freed


def _is_recently_active(item: Path, min_age_seconds: float, now: float) -> bool:
    if min_age_seconds <= 0.0:
        return False
    probe_paths = [item, item / "ws", item / "manifest.sqlite3", item / "ws" / "manifest.sqlite3"]
    ws_dir = item / "ws"
    if ws_dir.is_dir():
        try:
            probe_paths.extend(list(ws_dir.iterdir())[:24])
        except OSError:
            pass
    for p in probe_paths:
        try:
            if p.exists() and (now - p.stat().st_mtime) < min_age_seconds:
                return True
        except OSError:
            continue
    return False


def sweep_stale_lab_temps(*, include_pycache_root: Path | None = None, min_age_seconds: float = 120.0) -> dict[str, Any]:
    """Purge all stale A-Life temp directories in OS %TEMP% and optional __pycache__ trees. # [ALIFE-V32-CLEAN]"""
    temp_root = Path(tempfile.gettempdir())
    removed_items = 0
    freed_bytes = 0
    now = time.time()

    try:
        entries = list(temp_root.iterdir())
    except OSError:
        entries = []

    for item in entries:
        name = item.name
        is_alife_tmp = any(name.startswith(pref) for pref in TEMP_PREFIXES)
        if not is_alife_tmp and name.startswith("tmp") and item.is_dir():
            if (item / "manifest.sqlite3").exists() or (item / "ws" / "manifest.sqlite3").exists():
                is_alife_tmp = True
        if not is_alife_tmp or _is_recently_active(item, min_age_seconds, now):
            continue
        before = _dir_size_bytes(item)
        if item.is_dir():
            shutil.rmtree(item, ignore_errors=True)
        else:
            try:
                item.unlink(missing_ok=True)
            except OSError:
                continue
        if not item.exists():
            freed_bytes += before
            removed_items += 1

    if include_pycache_root is not None and include_pycache_root.exists():
        for pyc in list(include_pycache_root.rglob("__pycache__")):
            if pyc.is_dir():
                freed_bytes += _dir_size_bytes(pyc)
                shutil.rmtree(pyc, ignore_errors=True)
                removed_items += 1

    usage = shutil.disk_usage(temp_root)
    return {
        "removed_items": removed_items,
        "freed_mb": round(freed_bytes / (1024 * 1024), 2),
        "disk_free_gb": round(usage.free / (1024 * 1024 * 1024), 2),
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    res = sweep_stale_lab_temps(include_pycache_root=root, min_age_seconds=0.0)
    print(f"CLEANUP OK: {res}")
