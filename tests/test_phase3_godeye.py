"""Unit tests for GodEye Studio backend & frontend static assets ([ALIFE-T041..T053])."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from core.config import load_settings
from core.engine import SimulationEngine
from tools.lab_evolution_sim import attach_phase2
from visualizer.server import create_godeye_app


class Phase3GodEyeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="alife_p3_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_static_assets_present(self) -> None:
        static_dir = Path("visualizer/static")
        for fname in ("index.html", "styles.css", "app.js", "universe_canvas.js", "morphology_renderer.js"):
            self.assertTrue((static_dir / fname).is_file(), f"Missing {fname}")
        self.assertTrue(Path("run_alife.bat").is_file())

    def test_rest_websocket_and_god_commands(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp)
        eng = SimulationEngine(settings, seed=55)
        attach_phase2(eng)
        eng.run_ticks(35)

        app = create_godeye_app(settings.db_path, ws_interval_ms=50)
        client = TestClient(app)

        for ep in ("/", "/api/health", "/api/state", "/api/universe", "/api/metrics", "/api/lineage", "/api/fossils"):
            r = client.get(ep)
            self.assertEqual(r.status_code, 200, f"Failed {ep}: {r.text}")

        uni = client.get("/api/universe").json()
        self.assertIn("entities", uni)
        self.assertIn("folders", uni)
        self.assertIn("species_palette", uni)

        cells = [e for e in uni["entities"] if e[1] == "cell"]
        if cells:
            cid = cells[0][0]
            detail = client.get(f"/api/creature/{cid}")
            self.assertEqual(detail.status_code, 200)
            self.assertIn("dna", detail.json())
            self.assertIn("morphology", detail.json())

        with client.websocket_connect("/ws/universe") as ws:
            frame = ws.receive_json()
            self.assertIn("metrics", frame)
            self.assertIn("entities", frame)

        # God control: trigger collapse + rain food + winter
        r_food = client.post("/api/god", json={"command": "RAIN_FOOD", "payload": {"count": 10}})
        self.assertEqual(r_food.status_code, 200)
        r_bad = client.post("/api/god", json={"command": "DELETE_UNIVERSE", "payload": {}})
        self.assertEqual(r_bad.status_code, 400)

        before_food = sum(1 for e in eng.cache.entities.values() if e.ext == "food")
        eng.step()
        after_food = sum(1 for e in eng.cache.entities.values() if e.ext == "food")
        self.assertGreater(after_food, before_food)

        app.state.queries.close()
        eng.close()


if __name__ == "__main__":
    unittest.main()
