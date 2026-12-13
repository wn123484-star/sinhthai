"""Lab 2: 5,000-Tick Evolutionary Ecosystem Lab & Ecology Balance Telemetry. # [ALIFE-T032]"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import load_settings
from core.engine import SimulationEngine
from entities.creature import classify_diet_role
from entities.genetics import handle_reproduction
from entities.instinct_parser import parse_creature_instincts
from entities.interaction import apply_virx_exposure, handle_eat_interaction
from entities.speciation import SpeciationTracker


def attach_phase2(engine: SimulationEngine) -> SpeciationTracker:
    engine.instinct_hook = parse_creature_instincts
    engine.interaction_hook = handle_eat_interaction
    engine.reproduce_hook = handle_reproduction
    tracker = SpeciationTracker(engine.settings)
    engine.speciation_hook = tracker.evaluate_tick
    engine.maintenance_hooks.append(apply_virx_exposure)
    return tracker


def run_evolution_lab(ticks: int = 5000, seed: int = 2026) -> dict[str, object]:
    tmp = Path(tempfile.mkdtemp(prefix="alife_lab2_"))
    try:
        settings = load_settings(ROOT / "settings.json", storage_mode_override="memory_lab", workspace_override=tmp)
        engine = SimulationEngine(settings, seed=seed)
        tracker = attach_phase2(engine)

        t0 = time.perf_counter()
        peak_cells = 0
        last_alive_tick = 0
        roles_ever_seen: set[str] = set()

        for _ in range(ticks):
            engine.step()
            cells = [e for e in engine.cache.entities.values() if e.ext == "cell" and not e.is_dead]
            if cells:
                last_alive_tick = engine.tick
                peak_cells = max(peak_cells, len(cells))
                for c in cells:
                    roles_ever_seen.add(classify_diet_role(c.get_dna().get("digest", [".food"])))

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        audit = engine.run_energy_audit()
        tracker.evaluate_tick(engine, engine.tick)

        confirmed_species = sum(1 for s in engine.cache.species.values() if s.get("is_confirmed"))
        total_species_seen = len(engine.cache.species)
        fossils_count = engine.db.conn.execute("SELECT COUNT(*) FROM fossils").fetchone()[0] + len(engine.cache.pending_fossils)
        live_cells_end = sum(1 for e in engine.cache.entities.values() if e.ext == "cell" and not e.is_dead)
        engine.close()

        passed = (
            audit.delta == 0
            and last_alive_tick >= min(ticks, 3000)
            and confirmed_species >= 3
            and len(roles_ever_seen) >= 2
        )
        return {
            "passed": passed,
            "ticks": ticks,
            "elapsed_ms": round(elapsed_ms, 2),
            "avg_tick_ms": round(elapsed_ms / max(1, ticks), 3),
            "last_alive_tick": last_alive_tick,
            "live_cells_end": live_cells_end,
            "peak_cells": peak_cells,
            "confirmed_species": confirmed_species,
            "total_strains_seen": total_species_seen,
            "roles_seen": sorted(roles_ever_seen),
            "fossils_archived": int(fossils_count),
            "energy_delta": audit.delta,
            "energy_expected": audit.expected,
            "energy_actual": audit.actual,
        }
    finally:
        from tools.cleanup_lab import cleanup_temp_path, sweep_stale_lab_temps
        cleanup_temp_path(tmp)
        sweep_stale_lab_temps()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Lab 2: 5000-tick Evolutionary Simulation")
    parser.add_argument("--ticks", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()
    res = run_evolution_lab(ticks=args.ticks, seed=args.seed)
    tag = "PASS" if res["passed"] else "FAIL"
    print(f"{tag} Lab2 Evolution: {res}")
    raise SystemExit(0 if res["passed"] else 1)
