"""24/7 Linux Server Health Watchdog, Stall Detector & Snapshot/Disk Auto-Pruner. # [ALIFE-V33-MON]"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.cleanup_lab import sweep_stale_lab_temps


def _read_db_tick(db_path: Path) -> int | None:
    if not db_path.is_file():
        return None
    try:
        conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=3.0)
        try:
            row = conn.execute("SELECT value FROM simulation_meta WHERE key = 'tick'").fetchone()
            return int(row[0]) if row else None
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def _probe_http(url: str) -> tuple[bool, int, int | None]:
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            body = resp.read().decode("utf-8", "ignore")
            api_tick: int | None = None
            try:
                parsed = json.loads(body)
                if isinstance(parsed, dict) and parsed.get("tick") is not None:
                    api_tick = int(parsed["tick"])
            except Exception:
                api_tick = None
            return resp.status == 200, int(resp.status), api_tick
    except Exception:
        return False, 0, None


def _prune_old_snapshots(backup_dir: Path, keep_last: int = 5) -> int:
    if not backup_dir.is_dir():
        return 0
    zips = sorted(backup_dir.glob("Ecosystem_Tick_*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    removed = 0
    for old in zips[keep_last:]:
        try:
            old.unlink()
            removed += 1
        except OSError:
            continue
    return removed


def _restart_service(name: str, *, use_docker: bool = False) -> bool:
    cmd = ["docker", "restart", name] if use_docker else ["systemctl", "restart", name]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return res.returncode == 0
    except Exception:
        return False


def _is_service_active(name: str, *, use_docker: bool = False) -> bool:
    cmd = ["docker", "inspect", "-f", "{{.State.Running}}", name] if use_docker else ["systemctl", "is-active", "--quiet", name]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        if use_docker:
            return res.returncode == 0 and res.stdout.strip().lower() == "true"
        return res.returncode == 0
    except Exception:
        return False


def run_watchdog_check(
    *,
    db_path: Path,
    backup_dir: Path,
    health_url: str = "http://127.0.0.1:8765/api/health",
    max_snapshots: int = 5,
    auto_restart: bool = False,
    use_docker: bool = False,
) -> dict[str, Any]:
    """Check engine tick progress, GodEye HTTP health, disk usage & prune excess snapshots. # [ALIFE-V33-MON]"""
    backup_dir.mkdir(parents=True, exist_ok=True)
    state_file = backup_dir / "server_health.json"
    prev: dict[str, Any] = {}
    if state_file.is_file():
        try:
            prev = json.loads(state_file.read_text(encoding="utf-8"))
        except Exception:
            prev = {}

    http_ok, http_code, api_tick = _probe_http(health_url)
    tick_now = _read_db_tick(db_path)
    if tick_now is None and api_tick is not None:
        tick_now = api_tick
    prev_tick = prev.get("tick")
    prev_ts = float(prev.get("ts", 0.0))
    now_ts = time.time()
    stalled = False
    if tick_now is not None and prev_tick is not None and (now_ts - prev_ts) >= 45.0:
        if int(tick_now) == int(prev_tick):
            stalled = True
    usage = shutil.disk_usage(str(backup_dir))
    disk_free_gb = round(usage.free / (1024 * 1024 * 1024), 2)
    disk_used_pct = round((usage.used * 100.0) / max(1, usage.total), 1)

    keep = 3 if disk_used_pct >= 80.0 else max_snapshots
    pruned_zips = _prune_old_snapshots(backup_dir, keep_last=keep)
    clean_res = sweep_stale_lab_temps(min_age_seconds=180.0) if disk_used_pct >= 72.0 else {"removed_items": 0, "freed_mb": 0.0}

    actions: list[str] = []
    eng_target = "alife-engine" if use_docker else "alife-engine.service"
    web_target = "alife-godeye" if use_docker else "alife-godeye.service"
    engine_active = _is_service_active(eng_target, use_docker=use_docker) if auto_restart else True
    godeye_active = _is_service_active(web_target, use_docker=use_docker) if auto_restart else True

    if auto_restart:
        if not engine_active or stalled:
            if _restart_service(eng_target, use_docker=use_docker):
                actions.append(f"restarted {eng_target}" + (" (stalled)" if stalled else " (down)"))
                engine_active = True
        if not godeye_active or not http_ok:
            if _restart_service(web_target, use_docker=use_docker):
                actions.append(f"restarted {web_target}")
                godeye_active = True

    report = {
        "checked_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "ts": round(now_ts, 2),
        "ok": bool(http_ok and not stalled and disk_used_pct < 92.0),
        "tick": tick_now,
        "stalled": stalled,
        "http_ok": http_ok,
        "http_code": http_code,
        "engine_service_active": engine_active,
        "godeye_service_active": godeye_active,
        "disk_used_pct": disk_used_pct,
        "disk_free_gb": disk_free_gb,
        "pruned_snapshots": pruned_zips,
        "temp_cleaned_mb": clean_res.get("freed_mb", 0.0),
        "actions": actions,
    }
    state_file.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="A-Life 24/7 Server Watchdog & Health Monitor")
    parser.add_argument("--db", default=str(ROOT / "Ecosystem_Workspace" / "manifest.sqlite3"))
    parser.add_argument("--backup-dir", default=str(ROOT / "Ecosystem_Backup"))
    parser.add_argument("--health-url", default="http://127.0.0.1:8765/api/health")
    parser.add_argument("--max-snapshots", type=int, default=5)
    parser.add_argument("--auto-restart", action="store_true")
    parser.add_argument("--docker", action="store_true", help="Monitor/restart Docker containers instead of systemd units")
    args = parser.parse_args()
    res = run_watchdog_check(
        db_path=Path(args.db),
        backup_dir=Path(args.backup_dir),
        health_url=args.health_url,
        max_snapshots=args.max_snapshots,
        auto_restart=args.auto_restart,
        use_docker=args.docker,
    )
    print(f"WATCHDOG: {json.dumps(res, ensure_ascii=False)}")
