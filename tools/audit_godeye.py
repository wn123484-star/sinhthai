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

        t1 = time.perf_counter()
        queries.get_state_summary()
        state_ms = round((time.perf_counter() - t1) * 1000.0, 3)

        t2 = time.perf_counter()
        queries.get_active_lineage()
        lineage_ms = round((time.perf_counter() - t2) * 1000.0, 3)

        queries.close()
        eng.close()
        return {
            "passed": row_count >= 15000 and avg_frame_ms < 15.0 and state_ms < 15.0 and len(frame["entities"]) == 3500,
            "db_entities": int(row_count),
            "avg_frame_ms": avg_frame_ms,
            "max_frame_ms": max_frame_ms,
            "state_ms": state_ms,
            "lineage_ms": lineage_ms,
            "frame_entity_count": len(frame["entities"]),
            "frame_bytes": len(raw_frame),
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def audit_concurrent_rest_ws_and_god_commands() -> dict[str, object]:
    tmp = Path(tempfile.mkdtemp(prefix="alife_godeye_live_"))
    try:
        settings = load_settings(ROOT / "settings.json", storage_mode_override="memory_lab", workspace_override=tmp)
        eng = SimulationEngine(settings, seed=402)
        attach_phase2(eng)
        eng.run_ticks(20)

        app = create_godeye_app(settings.db_path, ws_interval_ms=80)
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
            q = GodEyeQueries(settings.db_path)
            try:
                for _ in range(25):
                    if stop_flag.is_set():
                        break
                    q.get_universe_frame(entity_limit=2000)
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

        # Hit all REST endpoints concurrently while writer + 12 RO threads hammer SQLite
        endpoints_ok = True
        for path in ("/", "/api/health", "/api/state", "/api/universe", "/api/metrics", "/api/lineage", "/api/fossils"):
            r = client.get(path)
            if r.status_code != 200:
                endpoints_ok = False
                errors.append(f"HTTP {r.status_code} on {path}")

        cells = [e.entity_id for e in eng.cache.entities.values() if e.ext == "cell"]
        creature_ok = True
        if cells:
            rc = client.get(f"/api/creature/{cells[0]}")
            creature_ok = rc.status_code == 200 and "dna" in rc.json()

        # WebSocket frame check
        ws_ok = False
        with client.websocket_connect("/ws/universe") as ws:
            msg = ws.receive_json()
            ws_ok = "entities" in msg and "folders" in msg and "metrics" in msg

        stop_flag.set()
        for t in threads:
            t.join(timeout=10)

        # God command round-trip: RAIN_FOOD (verified via god_commands DONE status + ledger spawn delta)
        before_spawn = eng.ledger.e_spawn
        gr = client.post("/api/god", json={"command": "RAIN_FOOD", "payload": {"count": 15, "energy": 100}})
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
            "passed": endpoints_ok and creature_ok and ws_ok and god_ok and len(errors) == 0 and audit.delta == 0,
            "endpoints_ok": endpoints_ok,
            "creature_ok": creature_ok,
            "ws_ok": ws_ok,
            "god_roundtrip_ok": god_ok,
            "lock_or_runtime_errors": errors,
            "energy_delta": audit.delta,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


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
    dual = test_dual_process_launcher()
    passed = bool(bench["passed"] and live["passed"] and dual["passed"])
    return {"passed": passed, "bench_15k": bench, "live_rest_ws": live, "dual_launcher": dual}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Lab 4a: GodEye Studio Audit")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    res = run_all_godeye_audits()
    tag = "PASS" if res["passed"] else "FAIL"
    print(f"{tag} Lab4a GodEye Audit: {res}")
    raise SystemExit(0 if res["passed"] or not args.strict else 1)
