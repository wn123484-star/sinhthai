"""FastAPI + WebSocket + REST GodEye Studio v2 Observer Server (strict Read-Only SQLite WAL). # [ALIFE-V2-T019]"""

from __future__ import annotations

import asyncio
import sqlite3
import threading
import time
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
    "RESCUE_STRANDED",
    "SNAPSHOT_NOW",
    "RESET_UNIVERSE",
    "RESEED_GENESIS",
    "INJECT_LINEAGE",
    "RECOVER_SNAPSHOT",
    "UPDATE_LIVE_SETTINGS",
    "CAMBRIAN_BURST",
    "PLANT_FLORA_WAVE",
    "RELEASE_VIRUS_WAVE",
    "OPEN_ECOTONE_BRIDGE",
    "OPEN_CROSS_TIER_TUNNEL",
    "RELEASE_PLASMID_WAVE",
    "RESET_ENV_DEFAULTS",
    "TRIGGER_SELF_TEST",
    "INJECT_MUTANT_BRANCH",
    "REVIVE_BEST_ELITE",
})
STATIC_DIR = Path(__file__).resolve().parent / "static"
REPORT_PATH = Path(__file__).resolve().parent.parent / "reports" / "lab_5000_report.txt"


def _enqueue_command_body(queries: GodEyeQueries, body: dict[str, Any]) -> dict[str, Any]:
    cmd = str(body.get("command", "")).upper().strip()
    if cmd not in ALLOWED_GOD_COMMANDS:
        raise HTTPException(status_code=400, detail=f"Lệnh không hợp lệ: {cmd}")
    payload = body.get("payload", {})
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="payload phải là JSON object")
    cmd_id = queries.send_god_command(cmd, payload)
    return {"queued": True, "cmd_id": cmd_id, "command": cmd}


def _register_v1_routes(app: FastAPI, queries: GodEyeQueries, db_path: Path) -> None:
    @app.get("/")
    def index() -> FileResponse:
        idx = STATIC_DIR / "index.html"
        if not idx.exists():
            raise HTTPException(status_code=404, detail="Chưa có giao diện GodEye Studio")
        return FileResponse(str(idx))

    @app.get("/api/health")
    def api_health() -> dict[str, Any]:
        out: dict[str, Any] = {
            "status": "ok",
            "version": "8.1.0-alife",
            "db_exists": db_path.exists(),
            "mode": "read_only_wal",
        }
        if db_path.exists():
            try:
                tel = queries.get_telemetry(ws_kbps=app.state.ws_kbps)
                out.update({
                    "tick": tel.get("tick", 0),
                    "file_count": tel.get("file_count", 0),
                    "system_cpu_pct": tel.get("system_cpu_pct", 0.0),
                    "engine_ram_mb": tel.get("engine_ram_mb", 0.0),
                    "dashboard_ram_mb": tel.get("dashboard_ram_mb", 0.0),
                    "disk_free_pct": tel.get("disk_free_pct", 100.0),
                    "disk_free_mb": tel.get("disk_free_mb", 0.0),
                    "autotuner": tel.get("autotuner", {}),
                    "watchdog": tel.get("watchdog", {}),
                    "controls": queries.get_runtime_controls(),
                })
            except sqlite3.OperationalError:
                pass
        return out

    @app.get("/api/controls")
    def api_controls() -> dict[str, Any]:
        return {"version": "8.1.0-alife", "controls": _safe_query(queries.get_runtime_controls)}

    @app.get("/api/state")
    def api_state() -> dict[str, Any]:
        st = _safe_query(queries.get_state_summary)
        st["version"] = "8.1.0-alife"
        st["controls"] = _safe_query(queries.get_runtime_controls)
        return st

    @app.get("/api/universe")
    def api_universe(limit: int = Query(4000, ge=50, le=20000)) -> Response:
        raw = _safe_query(lambda: queries.get_universe_frame_json(entity_limit=limit))
        return Response(content=raw, media_type="application/json")

    @app.get("/api/creature/{entity_id}")
    def api_creature(entity_id: str) -> dict[str, Any]:
        detail = _safe_query(lambda: queries.get_creature_detail(entity_id))
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy thực thể {entity_id}")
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
        return _enqueue_command_body(queries, body)


def _register_v2_routes(app: FastAPI, queries: GodEyeQueries) -> None:
    @app.get("/api/analytics")
    def api_analytics() -> dict[str, Any]:
        return _safe_query(queries.get_analytics)

    @app.get("/api/telemetry")
    def api_telemetry() -> dict[str, Any]:
        return _safe_query(lambda: queries.get_telemetry(ws_kbps=float(getattr(app.state, "ws_kbps", 0.0))))

    @app.get("/api/lineage/tree")
    def api_lineage_tree() -> dict[str, Any]:
        return _safe_query(queries.get_lineage_tree_and_fossils)

    @app.get("/api/elites")
    def api_elites(limit: int = Query(30, ge=1, le=100)) -> dict[str, Any]:
        return {"items": _safe_query(lambda: queries.get_elite_hall(limit=limit))}

    @app.get("/api/folder/{folder_id}")
    def api_folder_detail(folder_id: str) -> dict[str, Any]:
        detail = _safe_query(lambda: queries.get_folder_detail(folder_id))
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy hang {folder_id}")
        return detail

    @app.get("/api/gene-bank")
    def api_gene_bank_list() -> dict[str, Any]:
        return {"items": queries.list_gene_bank()}

    @app.post("/api/gene-bank")
    def api_gene_bank_save(body: dict[str, Any] = Body(...)) -> dict[str, Any]:
        try:
            saved = _safe_query(lambda: queries.save_to_gene_bank(body))
            return {"saved": True, "item": saved}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.delete("/api/gene-bank/{gene_id}")
    def api_gene_bank_delete(gene_id: str) -> dict[str, Any]:
        return {"deleted": queries.delete_from_gene_bank(gene_id)}

    @app.get("/api/gene-bank/{gene_id}/export")
    def api_gene_bank_export(gene_id: str) -> dict[str, Any]:
        bundle = queries.export_from_gene_bank(gene_id)
        if bundle is None:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy mẫu Gen {gene_id}")
        return bundle

    @app.get("/api/snapshots")
    def api_snapshots_list() -> dict[str, Any]:
        return {"items": queries.list_snapshots()}

    @app.post("/api/snapshots")
    def api_snapshots_create() -> dict[str, Any]:
        cmd_id = queries.send_god_command("SNAPSHOT_NOW", {})
        return {"queued": True, "cmd_id": cmd_id}

    @app.get("/api/snapshots/{filename}/download")
    def api_snapshots_download(filename: str) -> FileResponse:
        if Path(filename).name != filename or not filename.endswith(".zip"):
            raise HTTPException(status_code=400, detail="Tên tệp snapshot không hợp lệ")
        target = (queries.backup_dir / filename).resolve()
        if not target.is_file() or not target.is_relative_to(queries.backup_dir.resolve()):
            raise HTTPException(status_code=404, detail="Không tìm thấy bản sao lưu")
        return FileResponse(str(target), filename=filename, media_type="application/zip")

    @app.get("/api/events")
    def api_events(limit: int = Query(80, ge=5, le=400), category: str = Query("")) -> dict[str, Any]:
        return {"items": _safe_query(lambda: queries.get_events(limit=limit, category=category))}

    @app.get("/api/corridors")
    def api_corridors() -> dict[str, Any]:
        items = _safe_query(queries.get_corridors)
        return {"total": len(items), "items": items}

    @app.get("/api/traits-catalog")
    def api_traits_catalog() -> dict[str, Any]:
        from entities.traits_catalog import TRAIT_FAMILIES_VI, get_gene_synergies_public, get_trait_catalog_public
        items = get_trait_catalog_public()
        return {
            "total": len(items),
            "families": TRAIT_FAMILIES_VI,
            "traits": items,
            "synergies": get_gene_synergies_public(),
        }

    @app.post("/api/commands")
    def api_commands(body: dict[str, Any] = Body(...)) -> dict[str, Any]:
        return _enqueue_command_body(queries, body)

    _register_lab_routes(app)


def _register_lab_routes(app: FastAPI) -> None:
    """Register non-blocking 5,000-tick .txt lab runner & post-lab disk cleanup routes. # [ALIFE-V32-LAB5K]"""
    app.state.lab_state = {"running": False, "started_at": 0.0, "ticks": 5000, "error": "", "summary": None}

    @app.post("/api/lab/run-5000")
    def api_lab_run_5000(body: dict[str, Any] = Body(default_factory=dict)) -> dict[str, Any]:
        st = app.state.lab_state
        if st["running"]:
            return {"started": False, "running": True, "detail": "Lab 5.000 ticks đang chạy nền..."}
        ticks = max(250, min(10000, int(body.get("ticks", 5000))))
        seed = int(body.get("seed", 2026))
        gov_on = bool(body.get("governor_enabled", True))
        st.update({"running": True, "started_at": time.perf_counter(), "ticks": ticks, "error": "", "summary": None})

        def _worker() -> None:
            try:
                from tools.lab_5000_report import run_5000_tick_lab
                res = run_5000_tick_lab(ticks=ticks, seed=seed, governor_enabled=gov_on, output_path=REPORT_PATH)
                st["summary"] = {
                    "ticks": res["ticks"], "final_cells": res["final_cells"], "avg_food": res["avg_food"],
                    "food_shortage_pct": res["food_shortage_pct"], "scarce_food_pct": res["scarce_food_pct"],
                    "bio_shortage_pct": res["bio_shortage_pct"], "avg_score": res["avg_score"],
                    "delta": res["energy"]["delta"], "cleanup": res["cleanup"],
                }
            except Exception as exc:
                st["error"] = str(exc)
            finally:
                st["running"] = False

        threading.Thread(target=_worker, name="lab-5000-worker", daemon=True).start()
        return {"started": True, "running": True, "ticks": ticks, "seed": seed, "governor_enabled": gov_on}

    @app.get("/api/lab/status")
    def api_lab_status() -> dict[str, Any]:
        st = app.state.lab_state
        elapsed = round(time.perf_counter() - st["started_at"], 1) if st["running"] and st["started_at"] else 0.0
        text = REPORT_PATH.read_text(encoding="utf-8") if REPORT_PATH.is_file() else ""
        return {
            "running": st["running"], "elapsed_s": elapsed, "ticks": st["ticks"], "error": st["error"],
            "summary": st["summary"], "report_exists": bool(text), "report_path": str(REPORT_PATH), "report_text": text,
        }

    @app.get("/api/lab/report/download")
    def api_lab_download() -> FileResponse:
        if not REPORT_PATH.is_file():
            raise HTTPException(status_code=404, detail="Chưa có tệp báo cáo Lab 5.000 ticks (.txt)")
        return FileResponse(str(REPORT_PATH), filename="lab_5000_report.txt", media_type="text/plain; charset=utf-8")

    @app.post("/api/lab/cleanup")
    def api_lab_cleanup() -> dict[str, Any]:
        from tools.cleanup_lab import sweep_stale_lab_temps
        return sweep_stale_lab_temps()


def _register_ws_route(app: FastAPI, queries: GodEyeQueries, db_path: Path, ws_interval_ms: int) -> None:
    @app.websocket("/ws/universe")
    async def ws_universe(websocket: WebSocket) -> None:
        await websocket.accept()
        delay = max(0.08, ws_interval_ms / 1000.0)
        window_start = time.perf_counter()
        bytes_sent = 0
        try:
            while True:
                if db_path.exists():
                    try:
                        raw_frame = queries.get_universe_frame_json(entity_limit=6000)
                        await websocket.send_text(raw_frame)
                        bytes_sent += len(raw_frame)
                        elapsed = time.perf_counter() - window_start
                        if elapsed >= 1.0:
                            app.state.ws_kbps = round((bytes_sent / 1024.0) / elapsed, 2)
                            window_start = time.perf_counter()
                            bytes_sent = 0
                    except sqlite3.OperationalError as exc:
                        await websocket.send_json({"waiting": True, "detail": str(exc)})
                else:
                    await websocket.send_json({"waiting": True, "detail": "Đang chờ manifest.sqlite3"})
                await asyncio.sleep(delay)
        except WebSocketDisconnect:
            return


def create_godeye_app(
    db_path: str | Path,
    *,
    backup_dir: str | Path | None = None,
    sliding_window_ticks: int = 10000,
    ws_interval_ms: int = 250,
) -> FastAPI:
    """Create configured FastAPI GodEye v2 app connected Read-Only to manifest.sqlite3. # [ALIFE-V2-T019]"""
    resolved_db = Path(db_path)
    queries = GodEyeQueries(resolved_db, sliding_window_ticks=sliding_window_ticks, backup_dir=backup_dir)

    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            queries.close()

    app = FastAPI(title="A-Life GodEye Studio v8.1", version="8.1.0", lifespan=_lifespan)
    app.state.queries = queries
    app.state.ws_kbps = 0.0

    @app.middleware("http")
    async def _no_stale_static_cache(request: Any, call_next: Any) -> Any:
        response = await call_next(request)
        path = request.url.path
        if path == "/" or path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    _register_v1_routes(app, queries, resolved_db)
    _register_v2_routes(app, queries)
    _register_ws_route(app, queries, resolved_db, ws_interval_ms)
    return app


def _safe_query(fn: Any) -> Any:
    for attempt in range(3):
        try:
            return fn()
        except sqlite3.OperationalError as exc:
            if attempt < 2 and "locked" in str(exc).lower():
                time.sleep(0.03 * (attempt + 1))
                continue
            raise HTTPException(status_code=503, detail=f"Cơ sở dữ liệu đang bận hoặc khởi tạo: {exc}") from exc
        except sqlite3.DatabaseError as exc:
            raise HTTPException(status_code=503, detail=f"Lỗi truy vấn SQLite WAL: {exc}") from exc
