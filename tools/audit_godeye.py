"""Lab 4a: GodEye Studio Read-Only Benchmark (<15ms on 15k rows), REST/WS & Lock-Free Audit. # [ALIFE-T054]"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import load_settings
from core.engine import SimulationEngine
from entities.base_matter import make_matter_record
from entities.creature import create_cell_record
from tools.lab_evolution_sim import attach_phase2
from visualizer.queries import GodEyeQueries
from visualizer.server import create_godeye_app


def benchmark_15k_queries() -> dict[str, object]:
    tmp = Path(tempfile.mkdtemp(prefix="alife_godeye_15k_"))
    try:
        settings = load_settings(ROOT / "settings.json", storage_mode_override="memory_lab", workspace_override=tmp)
        eng = SimulationEngine(settings, seed=401)
        tracker = attach_phase2(eng)

        # Expand to 36 folders & populate 15,000 entities cleanly
        folders = list(eng.cache.folders.values())
        while len(folders) < 36:
            p = eng.rng.choice([f for f in folders if f.level < 4])
            folders.append(eng.biomes.create_folder(eng.cache, parent_id=p.folder_id, biome=p.biome))

        dna_a = {"vision": 2, "max_ap": 2, "digest": [".food"], "efficiency_pct": 60, "brain": ["EAT", "RANDOM_WALK"], "toxic_hash": ""}
        dna_b = {"vision": 3, "max_ap": 4, "digest": [".cell"], "efficiency_pct": 70, "brain": ["EAT", "MOVE_SIDE"], "toxic_hash": "TOX_A"}
        q = 0
        for f in folders:
            for j in range(420):
                if len(eng.cache.entities) >= 15000:
                    break
                if j % 3 == 0:
                    rec, _ = make_matter_record(eng.cache, f, ext="food", energy=100, tick=1, physics=settings.physics, rng=eng.rng)
                else:
                    q += 1
                    rec, _ = create_cell_record(eng.cache, f, dna=dna_a if j % 2 == 0 else dna_b, energy=200, tick=1, physics=settings.physics, rng=eng.rng, generation=3, queue_index=q)
                eng.cache.upsert_entity(rec)
                eng.ledger.record_init(rec.energy)
        tracker.evaluate_tick(eng, 1)
        eng.db.flush_cache(eng.cache)
        row_count = eng.db.conn.execute("SELECT COUNT(*) FROM entities").fetchone()[0]

        queries = GodEyeQueries(settings.db_path)
        queries.get_universe_frame_json(entity_limit=3500)  # warm up SQLite page cache

        latencies: list[float] = []
        raw_frame = "{}"
        for _ in range(10):
            t0 = time.perf_counter()
            raw_frame = queries.get_universe_frame_json(entity_limit=3500)
            latencies.append((time.perf_counter() - t0) * 1000.0)
        avg_frame_ms = round(sum(latencies) / len(latencies), 3)
        max_frame_ms = round(max(latencies), 3)
        frame = json.loads(raw_frame)
        folders_covered = len({row[2] for row in frame["entities"]})
        total_folders = len(folders)

        t1 = time.perf_counter()
        queries.get_state_summary()
        state_ms = round((time.perf_counter() - t1) * 1000.0, 3)

        t2 = time.perf_counter()
        queries.get_active_lineage()
        lineage_ms = round((time.perf_counter() - t2) * 1000.0, 3)

        queries.close()
        eng.close()
        return {
            "passed": row_count >= 15000 and avg_frame_ms < 15.0 and state_ms < 15.0 and len(frame["entities"]) == 3500 and folders_covered == total_folders,
            "db_entities": int(row_count),
            "avg_frame_ms": avg_frame_ms,
            "max_frame_ms": max_frame_ms,
            "state_ms": state_ms,
            "lineage_ms": lineage_ms,
            "frame_entity_count": len(frame["entities"]),
            "folders_covered": folders_covered,
            "total_folders": total_folders,
            "frame_bytes": len(raw_frame),
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _verify_v1_v2_rest_and_genebank(client: TestClient, eng: SimulationEngine, errors: list[str]) -> tuple[bool, bool, bool]:
    endpoints_ok = True
    v1_v2_paths = (
        "/", "/api/health", "/api/controls", "/api/state", "/api/universe", "/api/metrics", "/api/lineage", "/api/fossils",
        "/api/analytics", "/api/telemetry", "/api/lineage/tree", "/api/traits-catalog", "/api/gene-bank", "/api/snapshots", "/api/events",
    )
    for path in v1_v2_paths:
        r = client.get(path)
        if r.status_code != 200:
            endpoints_ok = False
            errors.append(f"HTTP {r.status_code} on {path}")
    fid = next(iter(eng.cache.folders))
    if client.get(f"/api/folder/{fid}").status_code != 200:
        endpoints_ok = False
        errors.append(f"HTTP failure on /api/folder/{fid}")

    cells = [e.entity_id for e in eng.cache.entities.values() if e.ext == "cell"]
    creature_ok = True
    gene_bank_ok = False
    if cells:
        rc = client.get(f"/api/creature/{cells[0]}")
        creature_ok = rc.status_code == 200 and "dna" in rc.json()
        sg = client.post("/api/gene-bank", json={"entity_id": cells[0], "custom_name": "AuditLineage"})
        if sg.status_code == 200:
            gid = sg.json()["item"]["gene_id"]
            ex = client.get(f"/api/gene-bank/{gid}/export")
            dl = client.delete(f"/api/gene-bank/{gid}")
            gene_bank_ok = ex.status_code == 200 and dl.status_code == 200
    return endpoints_ok, creature_ok, gene_bank_ok


def audit_concurrent_rest_ws_and_god_commands() -> dict[str, object]:
    tmp = Path(tempfile.mkdtemp(prefix="alife_godeye_live_"))
    try:
        settings = load_settings(
            ROOT / "settings.json",
            storage_mode_override="memory_lab",
            workspace_override=tmp / "ws",
            backup_override=tmp / "bk",
        )
        eng = SimulationEngine(settings, seed=402)
        attach_phase2(eng)
        eng.run_ticks(20)

        app = create_godeye_app(settings.db_path, backup_dir=settings.backup_dir, ws_interval_ms=80)
        client = TestClient(app)

        errors: list[str] = []
        stop_flag = threading.Event()

        def writer_loop() -> None:
            try:
                for _ in range(80):
                    if stop_flag.is_set():
                        break
                    eng.step()
                    time.sleep(0.002)
            except Exception as exc:
                errors.append(f"writer:{exc}")

        def ro_reader_worker(wid: int) -> None:
            q = GodEyeQueries(settings.db_path, backup_dir=settings.backup_dir)
            try:
                for _ in range(25):
                    if stop_flag.is_set():
                        break
                    q.get_universe_frame_json(entity_limit=2000)
                    q.get_state_summary()
                    time.sleep(0.003)
            except Exception as exc:
                errors.append(f"ro_{wid}:{exc}")
            finally:
                q.close()

        threads = [threading.Thread(target=writer_loop)]
        threads.extend(threading.Thread(target=ro_reader_worker, args=(i,)) for i in range(12))
        for t in threads:
            t.start()

        endpoints_ok, creature_ok, gene_bank_ok = _verify_v1_v2_rest_and_genebank(client, eng, errors)

        ws_ok = False
        with client.websocket_connect("/ws/universe") as ws:
            msg = ws.receive_json()
            ws_ok = "entities" in msg and "folders" in msg and "recent_fx" in msg and "extinction_alert" in msg

        stop_flag.set()
        for t in threads:
            t.join(timeout=10)

        before_spawn = eng.ledger.e_spawn
        gr = client.post("/api/commands", json={"command": "RAIN_FOOD", "payload": {"count": 15, "energy": 100}})
        eng.step()
        cmd_id = gr.json().get("cmd_id") if gr.status_code == 200 else None
        cmd_row = eng.db.conn.execute("SELECT status FROM god_commands WHERE cmd_id = ?", (cmd_id,)).fetchone() if cmd_id else None
        god_ok = (
            gr.status_code == 200
            and gr.json().get("queued") is True
            and cmd_row is not None
            and cmd_row["status"] == "DONE"
            and eng.ledger.e_spawn >= before_spawn + 1500
        )

        audit = eng.run_energy_audit()
        app.state.queries.close()
        eng.close()
        return {
            "passed": endpoints_ok and creature_ok and gene_bank_ok and ws_ok and god_ok and len(errors) == 0 and audit.delta == 0,
            "endpoints_ok": endpoints_ok,
            "creature_ok": creature_ok,
            "gene_bank_ok": gene_bank_ok,
            "ws_ok": ws_ok,
            "god_roundtrip_ok": god_ok,
            "lock_or_runtime_errors": errors,
            "energy_delta": audit.delta,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def audit_static_frontend_v2() -> dict[str, object]:
    """Verify 5 Vietnamese tabs, 4 Responsive breakpoints, Light/Night SVG & all JS modules. # [ALIFE-V2-T040]"""
    static_dir = ROOT / "visualizer" / "static"
    html = (static_dir / "index.html").read_text(encoding="utf-8")
    css = (static_dir / "styles.css").read_text(encoding="utf-8")

    tabs_ok = all(t in html for t in ('data-tab="universe"', 'data-tab="lineage"', 'data-tab="analytics"', 'data-tab="telemetry"', 'data-tab="admin"'))
    vi_ok = all(lbl in html for lbl in ("Vũ Trụ Trực Tiếp", "Phả Hệ", "Sinh Thái &amp; Chỉ Số", "Hiệu Năng &amp; FPS", "Quản Trị, Reset &amp; Sao Lưu"))
    no_stale_en = ("Active Lineage Tree" not in html) and ("Macro Physics" not in html)
    theme_toggle_ok = all(tok in html for tok in ('id="btn-theme-toggle"', 'id="icon-sun"', 'id="icon-moon"', "<svg"))
    resp_ok = all(bp in css for bp in ("(min-width: 1440px)", "(min-width: 1024px) and (max-width: 1439px)", "(min-width: 768px) and (max-width: 1023px)", "(max-width: 767px)"))
    dual_theme_ok = ':root[data-theme="night"]' in css and ':root[data-theme="light"]' in css

    req_js = (
        "app.js", "universe_canvas.js", "morphology_renderer.js",
        "js/theme.js", "js/api.js", "js/morphology_v2.js", "js/canvas_universe.js",
        "js/inspector.js", "js/tab_lineage.js", "js/tab_analytics.js", "js/tab_telemetry.js", "js/tab_admin.js",
    )
    js_missing = [name for name in req_js if not (static_dir / name).is_file()]
    passed = tabs_ok and vi_ok and no_stale_en and theme_toggle_ok and resp_ok and dual_theme_ok and len(js_missing) == 0
    return {
        "passed": passed,
        "tabs_ok": tabs_ok,
        "vi_ok": vi_ok,
        "no_stale_en": no_stale_en,
        "theme_toggle_ok": theme_toggle_ok,
        "resp_ok": resp_ok,
        "dual_theme_ok": dual_theme_ok,
        "js_count": len(req_js) - len(js_missing),
        "js_missing": js_missing,
    }


def test_dual_process_launcher() -> dict[str, object]:
    """Run main.py --with-dashboard --ticks 20 --no-browser --fast and verify clean exit. # [ALIFE-T053]"""
    tmp = Path(tempfile.mkdtemp(prefix="alife_dual_"))
    try:
        cfg_text = (ROOT / "settings.json").read_text(encoding="utf-8")
        cfg_text = cfg_text.replace("8765", "18765")
        cfg_file = tmp / "settings_dual.json"
        cfg_file.write_text(cfg_text, encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(ROOT / "main.py"), "--config", str(cfg_file), "--mode", "memory_lab", "--ticks", "20", "--with-dashboard", "--no-browser", "--fast"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
        return {
            "passed": proc.returncode == 0 and "ngu dong an toan" in proc.stdout,
            "returncode": proc.returncode,
            "stdout_tail": proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else "",
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run_all_godeye_audits() -> dict[str, object]:
    bench = benchmark_15k_queries()
    live = audit_concurrent_rest_ws_and_god_commands()
    static_ui = audit_static_frontend_v2()
    dual = test_dual_process_launcher()
    passed = bool(bench["passed"] and live["passed"] and static_ui["passed"] and dual["passed"])
    return {"passed": passed, "bench_15k": bench, "live_rest_ws": live, "static_ui_v2": static_ui, "dual_launcher": dual}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Lab 4a: GodEye Studio Audit")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    res = run_all_godeye_audits()
    tag = "PASS" if res["passed"] else "FAIL"
    print(f"{tag} Lab4a GodEye Audit: {res}")
    raise SystemExit(0 if res["passed"] or not args.strict else 1)
