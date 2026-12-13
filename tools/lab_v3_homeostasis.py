"""Lab v3: Long-Horizon Self-Balancing, Self-Test Windows & Extreme Crisis Shock Audit. # [ALIFE-V3-LAB]"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import load_settings
from core.engine import SimulationEngine
from core.homeostasis import REGIME_CRISIS, REGIME_SELF_TEST, measure_world_health
from main import _attach_phase2_plugins
from tools.cleanup_lab import cleanup_temp_path, sweep_stale_lab_temps


def _apply_lab_shock(eng: SimulationEngine, t: int) -> None:
    if t == 1300:
        eng.climate.set_forced_season("DROUGHT", t, duration_ticks=140)
        eng.guardian.forced_ice_age = True
        preds = [eid for eid in list(eng.cache.live_cell_ids) if ".cell" in eng.cache.entities[eid].get_dna().get("digest", [])]
        foods = [e.entity_id for e in eng.cache.entities.values() if e.ext == "food"]
        for eid in preds + foods[: len(foods) // 2]:
            ent = eng.cache.remove_entity(eid)
            if ent:
                eng.ledger.record_decay_evap(ent.energy)
    elif t == 1380:
        eng.guardian.forced_ice_age = False


def run_v3_homeostasis_lab(total_ticks: int = 3200, *, seed: int = 2026) -> dict[str, object]:
    tmp = Path(tempfile.mkdtemp(prefix="alife_v3_lab_"))
    try:
        settings = load_settings(
            ROOT / "settings.json",
            storage_mode_override="memory_lab",
            workspace_override=tmp / "ws",
            backup_override=tmp / "bk",
        )
        eng = SimulationEngine(settings, seed=seed)
        _attach_phase2_plugins(eng)

        extinctions = 0
        saw_crisis_on_shock = False
        delta_nonzero_ticks = 0
        food_subtypes_seen: set[str] = set()
        traits_seen: set[str] = set()
        guild_snapshots: list[dict[str, int]] = []

        for t in range(1, total_ticks + 1):
            _apply_lab_shock(eng, t)
            eng.step()

            if eng.governor and eng.governor.regime == REGIME_CRISIS and t >= 1300:
                saw_crisis_on_shock = True

            if t % 100 == 0:
                audit = eng.run_energy_audit()
                if audit.delta != 0:
                    delta_nonzero_ticks += 1
                snap = measure_world_health(eng)
                if snap.live_cells == 0:
                    extinctions += 1
                guild_snapshots.append({
                    "tick": t,
                    "cells": snap.live_cells,
                    "herb": snap.herbivores,
                    "pred": snap.predators,
                    "scav_waste": snap.scavengers + snap.waste_eaters,
                    "eco_score": snap.eco_score,
                })
                for e in eng.cache.entities.values():
                    if e.ext == "food" and e.subtype:
                        food_subtypes_seen.add(e.subtype)
                    elif e.ext == "cell":
                        for tk, tv in (e.get_dna().get("traits") or {}).items():
                            if int(tv or 0) > 0:
                                traits_seen.add(tk)

        final_snap = measure_world_health(eng)
        audit = eng.run_energy_audit()
        gov = eng.governor.snapshot_status() if eng.governor else {}
        elites_count = eng.db.conn.execute("SELECT COUNT(*) FROM elite_hall").fetchone()[0]
        max_level = max((f.level for f in eng.cache.folders.values()), default=1)
        eng.close()

        coexisting_tiers = (
            final_snap.herbivores > 0
            and final_snap.predators > 0
            and (final_snap.scavengers + final_snap.waste_eaters) > 0
        )
        no_monoculture = final_snap.dominant_share < 0.85
        passed = (
            audit.delta == 0
            and delta_nonzero_ticks == 0
            and final_snap.live_cells >= 15
            and coexisting_tiers
            and no_monoculture
            and extinctions == 0
            and gov.get("passed_self_tests", 0) >= 1
            and saw_crisis_on_shock
            and gov.get("interventions_total", 0) >= 1
            and len(food_subtypes_seen) >= 4
            and len(traits_seen) >= 4
            and elites_count >= 1
        )
        return {
            "passed": passed,
            "ticks": total_ticks,
            "final_cells": final_snap.live_cells,
            "final_guilds": {
                "herbivores": final_snap.herbivores,
                "predators": final_snap.predators,
                "scavengers": final_snap.scavengers,
                "waste_eaters": final_snap.waste_eaters,
            },
            "dominant_share_pct": round(final_snap.dominant_share * 100.0, 1),
            "final_eco_score": final_snap.eco_score,
            "shannon_h": final_snap.shannon_h,
            "energy_delta": audit.delta,
            "extinctions_at_100t": extinctions,
            "passed_self_tests": gov.get("passed_self_tests", 0),
            "failed_self_tests": gov.get("failed_self_tests", 0),
            "interventions_total": gov.get("interventions_total", 0),
            "elites_revived_total": gov.get("elites_revived_total", 0),
            "branches_injected_total": gov.get("branches_injected_total", 0),
            "elites_archived": elites_count,
            "food_subtypes_seen": sorted(food_subtypes_seen),
            "traits_seen": sorted(traits_seen),
            "max_cave_level": max_level,
            "saw_crisis_on_shock": saw_crisis_on_shock,
            "sample_checkpoints": [g for g in guild_snapshots if g["tick"] in (500, 1000, 1400, 2000, 2600, total_ticks)],
        }
    finally:
        cleanup_temp_path(tmp)
        sweep_stale_lab_temps()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Lab v3: Self-Balancing & Extreme Perturbation Verification")
    parser.add_argument("--ticks", type=int, default=3200)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    res = run_v3_homeostasis_lab(total_ticks=args.ticks, seed=args.seed)
    tag = "PASS" if res["passed"] else "FAIL"
    print(f"{tag} Lab v3 Homeostasis: {res}")
    raise SystemExit(0 if res["passed"] or not args.strict else 1)
