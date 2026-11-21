"""Unit tests for GodEye Studio v2 endpoints, Gene Bank REST, Folder Inspector & UI assets. # [ALIFE-V2-T045]"""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from core.config import load_settings
from core.engine import SimulationEngine
from main import _attach_phase2_plugins
from visualizer.server import create_godeye_app


class V2GodEyeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="alife_v2ge_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_v2_rest_endpoints_gene_bank_and_folder_inspector(self) -> None:
        settings = load_settings(
            "settings.json",
            storage_mode_override="memory_lab",
            workspace_override=self.tmp / "ws",
            backup_override=self.tmp / "bk",
        )
        eng = SimulationEngine(settings, seed=108)
        _attach_phase2_plugins(eng)
        eng.run_ticks(35)

        app = create_godeye_app(settings.db_path, backup_dir=settings.backup_dir, ws_interval_ms=60)
        client = TestClient(app)

        for ep in ("/api/analytics", "/api/telemetry", "/api/lineage/tree", "/api/gene-bank", "/api/snapshots", "/api/events"):
            r = client.get(ep)
            self.assertEqual(r.status_code, 200, f"{ep}: {r.text}")

        analytics = client.get("/api/analytics").json()
        self.assertEqual(analytics["energy_audit"]["delta"], 0)
        self.assertIn("shannon", analytics)

        tele = client.get("/api/telemetry").json()
        self.assertGreater(tele["engine_ram_mb"], 0)
        self.assertGreater(tele["dashboard_ram_mb"], 0)

        fid = next(iter(eng.cache.folders))
        fr = client.get(f"/api/folder/{fid}")
        self.assertEqual(fr.status_code, 200)
        self.assertIn("breakdown", fr.json())

        # Save, export, list, and delete gene via REST
        cell_id = next(iter(eng.cache.live_cell_ids))
        save_res = client.post("/api/gene-bank", json={"entity_id": cell_id, "custom_name": "Dong Test REST"})
        self.assertEqual(save_res.status_code, 200)
        gid = save_res.json()["item"]["gene_id"]
        self.assertEqual(client.get(f"/api/gene-bank/{gid}/export").status_code, 200)
        self.assertEqual(client.delete(f"/api/gene-bank/{gid}").json()["deleted"], True)

        # Commands endpoint check
        cmd_res = client.post("/api/commands", json={"command": "UPDATE_LIVE_SETTINGS", "payload": {"mutation_rate_pct": 4}})
        self.assertEqual(cmd_res.status_code, 200)

        app.state.queries.close()
        eng.close()

    def test_v2_static_responsive_theme_and_vietnamese_assets(self) -> None:
        html = Path("visualizer/static/index.html").read_text(encoding="utf-8")
        css = Path("visualizer/static/styles.css").read_text(encoding="utf-8")
        for tab in ('data-tab="universe"', 'data-tab="lineage"', 'data-tab="analytics"', 'data-tab="telemetry"', 'data-tab="admin"'):
            self.assertIn(tab, html)
        self.assertIn("btn-theme-toggle", html)
        self.assertIn("Vũ Trụ Trực Tiếp", html)
        for bp in ("(min-width: 1440px)", "(min-width: 1024px) and (max-width: 1439px)", "(min-width: 768px) and (max-width: 1023px)", "(max-width: 767px)"):
            self.assertIn(bp, css)
        for th in ('[data-theme="night"]', '[data-theme="light"]'):
            self.assertIn(th, css)


if __name__ == "__main__":
    unittest.main()
