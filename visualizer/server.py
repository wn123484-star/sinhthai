"""FastAPI + WebSocket + REST GodEye Observer Server (strict Read-Only SQLite WAL). # [ALIFE-T041]"""

from __future__ import annotations

import asyncio
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import Body, FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from visualizer.queries import GodEyeQueries


ALLOWED_GOD_COMMANDS = frozenset({
    "PAUSE",
    "RESUME",
    "SET_SPEED",
    "RAIN_FOOD",
    "SET_CLIMATE",
    "TRIGGER_ICE_AGE",
    "COLLAPSE_FOLDER",
    "SNAPSHOT_NOW",
})
STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_godeye_app(
    db_path: str | Path,
    *,
    sliding_window_ticks: int = 10000,
    ws_interval_ms: int = 250,
) -> FastAPI:
    """Create configured FastAPI GodEye app connected Read-Only to manifest.sqlite3. # [ALIFE-T041]"""
    queries = GodEyeQueries(db_path, sliding_window_ticks=sliding_window_ticks)

    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            queries.close()

    app = FastAPI(title="A-Life GodEye Studio", version="1.0.0", lifespan=_lifespan)
    app.state.queries = queries

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/")
    def index() -> FileResponse:
        idx = STATIC_DIR / "index.html"
        if not idx.exists():
            raise HTTPException(status_code=404, detail="GodEye UI not built yet")
        return FileResponse(str(idx))

    @app.get("/api/health")
    def api_health() -> dict[str, Any]:
        return {"status": "ok", "db_exists": Path(db_path).exists(), "mode": "read_only_wal"}

    @app.get("/api/state")
    def api_state() -> dict[str, Any]:
        return _safe_query(queries.get_state_summary)

    @app.get("/api/universe")
    def api_universe(limit: int = Query(4000, ge=50, le=20000)) -> Response:
        raw = _safe_query(lambda: queries.get_universe_frame_json(entity_limit=limit))
        return Response(content=raw, media_type="application/json")

    @app.get("/api/creature/{entity_id}")
    def api_creature(entity_id: str) -> dict[str, Any]:
        detail = _safe_query(lambda: queries.get_creature_detail(entity_id))
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found")
        return detail

    @app.get("/api/metrics")
    def api_metrics(limit: int = Query(300, ge=10, le=2000)) -> dict[str, Any]:
        return {"items": _safe_query(lambda: queries.get_metrics_history(limit=limit))}

    @app.get("/api/lineage")
    def api_lineage() -> dict[str, Any]:
        return _safe_query(queries.get_active_lineage)

    @app.get("/api/fossils")
    def api_fossils(limit: int = Query(100, ge=1, le=500)) -> dict[str, Any]:
        return {"items": _safe_query(lambda: queries.get_fossils(limit=limit))}

    @app.post("/api/god")
    def api_god_command(body: dict[str, Any] = Body(...)) -> dict[str, Any]:
        cmd = str(body.get("command", "")).upper().strip()
        if cmd not in ALLOWED_GOD_COMMANDS:
            raise HTTPException(status_code=400, detail=f"Unsupported command: {cmd}")
        payload = body.get("payload", {})
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="payload must be an object")
        cmd_id = queries.send_god_command(cmd, payload)
        return {"queued": True, "cmd_id": cmd_id, "command": cmd}

    @app.websocket("/ws/universe")
    async def ws_universe(websocket: WebSocket) -> None:
        await websocket.accept()
        delay = max(0.08, ws_interval_ms / 1000.0)
        try:
            while True:
                if Path(db_path).exists():
                    try:
                        raw_frame = queries.get_universe_frame_json(entity_limit=3500)
                        await websocket.send_text(raw_frame)
                    except sqlite3.OperationalError as exc:
                        await websocket.send_json({"waiting": True, "detail": str(exc)})
                else:
                    await websocket.send_json({"waiting": True, "detail": "Waiting for manifest.sqlite3"})
                await asyncio.sleep(delay)
        except WebSocketDisconnect:
            return

    return app


def _safe_query(fn: Any) -> Any:
    try:
        return fn()
    except sqlite3.OperationalError as exc:
        raise HTTPException(status_code=503, detail=f"Database warming up: {exc}") from exc
