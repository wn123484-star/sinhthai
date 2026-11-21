"""Standalone GodEye Studio Dashboard process (Read-Only SQLite WAL observer). # [ALIFE-T041]"""

from __future__ import annotations

import argparse
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn

from core.config import load_settings
from visualizer.server import create_godeye_app


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="A-Life GodEye Studio Dashboard")
    parser.add_argument("--config", default="settings.json")
    parser.add_argument("--db", default=None, help="Explicit path to manifest.sqlite3")
    parser.add_argument("--backup-dir", default=None, help="Explicit path to Ecosystem_Backup")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--open-browser", action="store_true")
    args = parser.parse_args(argv)

    settings = load_settings(args.config)
    db_path = Path(args.db).resolve() if args.db else settings.db_path
    backup_dir = Path(args.backup_dir).resolve() if args.backup_dir else settings.backup_dir
    host = args.host or settings.dashboard.host
    port = args.port or settings.dashboard.port

    app = create_godeye_app(
        db_path,
        backup_dir=backup_dir,
        sliding_window_ticks=settings.dashboard.sliding_window_ticks,
        ws_interval_ms=settings.dashboard.ws_interval_ms,
    )
    if args.open_browser:
        threading.Thread(
            target=lambda: (time.sleep(0.8), webbrowser.open(f"http://{host}:{port}")),
            daemon=True,
        ).start()

    uvicorn.run(app, host=host, port=port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
