"""5,000-Tick Forensic Ecosystem Lab with Rich Vietnamese .txt Report & Auto Disk Cleanup. # [ALIFE-V32-LAB5K]"""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from collections import Counter
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import load_settings
from core.engine import SimulationEngine
from core.homeostasis import measure_world_health
from core.validator import fast_loads
from entities.creature import classify_guild, compute_cognitive_iq
from main import _attach_phase2_plugins
from tools.cleanup_lab import cleanup_temp_path, sweep_stale_lab_temps


def _snapshot_row(eng: SimulationEngine, tick: int) -> dict[str, Any]:
    s = measure_world_health(eng)
    flor_n = sum(1 for e in eng.cache.entities.values() if e.ext == "flor" and not e.is_dead)
    seed_n = sum(1 for e in eng.cache.entities.values() if e.ext == "seed" and not e.is_dead)
    myco_n = sum(1 for e in eng.cache.entities.values() if e.ext == "myco" and not e.is_dead)
    vent_n = sum(1 for e in eng.cache.entities.values() if e.ext == "vent" and not e.is_dead)
    live_dnas = [eng.cache.entities[eid].get_dna() for eid in eng.cache.live_cell_ids if eid in eng.cache.entities]
    iqs = [compute_cognitive_iq(d) for d in live_dnas]
    avg_iq = round(sum(iqs) / max(1, len(iqs)), 1) if iqs else 0.0
    max_iq = max(iqs) if iqs else 0
    avg_vis = round(sum(int(d.get("vision", 0)) for d in live_dnas) / max(1, len(live_dnas)), 2) if live_dnas else 0.0
    avg_blen = round(sum(len(d.get("brain", [])) for d in live_dnas) / max(1, len(live_dnas)), 1) if live_dnas else 0.0
    return {
        "tick": tick,
        "season": eng.climate.current_season[:4],
        "cells": s.live_cells,
        "herb": s.herbivores,
        "pred": s.predators,
        "scav": s.scavengers,
        "waste": s.waste_eaters,
        "flor": flor_n,
        "seed": seed_n,
        "myco": myco_n,
        "vent": vent_n,
        "avg_iq": avg_iq,
        "max_iq": max_iq,
        "avg_vis": avg_vis,
        "avg_blen": avg_blen,
        "food": s.food_count,
        "dung": s.dung_count,
        "inert": s.inert_count,
        "avg_e": s.avg_energy,
        "shannon": s.shannon_h,
        "dom_pct": round(s.dominant_share * 100.0, 1),
        "score": s.eco_score,
        "max_lvl": s.max_level,
        "caves": len(eng.cache.folders),
    }


def _collect_species_summary(eng: SimulationEngine) -> tuple[list[dict[str, Any]], Counter[str], Counter[str]]:
    trait_counts: Counter[str] = Counter()
    subtype_counts: Counter[str] = Counter()
    for ent in eng.cache.entities.values():
        if ent.is_dead:
            continue
        if ent.ext == "food":
            subtype_counts[ent.subtype or "STD"] += 1
        elif ent.ext == "cell":
            for tk, tv in (ent.get_dna().get("traits") or {}).items():
                if int(tv or 0) > 0:
                    trait_counts[tk] += 1

    ranked = sorted(
        eng.cache.species.values(),
        key=lambda r: (int(r.get("fitness_score", 0)), int(r.get("peak_population", 0))),
        reverse=True,
    )[:12]
    top_sp: list[dict[str, Any]] = []
    for rec in ranked:
        dna = fast_loads(rec["sample_dna_json"]) if rec.get("sample_dna_json") else {}
        top_sp.append({
            "name": rec.get("name", rec["species_hash"]),
            "hash": rec["species_hash"],
            "tag": rec.get("evo_tag", ""),
            "role": classify_guild(dna) if dna else rec.get("diet_role", ""),
            "fitness": int(rec.get("fitness_score", 0)),
            "pop_now": int(rec.get("population", 0)),
            "peak": int(rec.get("peak_population", 0)),
            "streak": int(rec.get("generation_streak", 1)),
            "life": max(1, int(rec.get("last_seen_tick", 0)) - int(rec.get("first_tick", 0))),
            "digest": ",".join(dna.get("digest", [])),
            "traits": dna.get("traits") or {},
            "brain": "->".join(dna.get("brain", [])[:6]),
        })
    return top_sp, trait_counts, subtype_counts


def _format_txt_report(data: dict[str, Any]) -> str:
    eb = data["energy"]
    gov = data["governor"]
    cl = data["cleanup"]
    lines = [
        "=" * 96,
        f"BAO CAO LAB TIEN HOA & CAN BANG SINH THAI A-LIFE ({data['ticks']} TICKS)",
        f"Thoi gian: {data['timestamp']} | Seed: {data['seed']} | Governor: {'BAT' if data['governor_enabled'] else 'TAT (Thuan tu nhien)'}",
        f"Thoi luong chay: {data['elapsed_s']}s ({data['avg_tick_ms']} ms/tick)",
        "=" * 96,
        "",
        "1. TONG QUAN SINH TON & CAN BANG HE SINH THAI",
        f"   - So lan tuyet chung (cells == 0): {data['extinction_ticks']} (Moc dau tien: {data['first_extinct_tick']})",
        f"   - Dan so song (Min / TB / Max / Cuoi): {data['min_cells']} / {data['avg_cells']} / {data['max_cells']} / {data['final_cells']}",
        f"   - Co cau cuoi: An co={data['final_row']['herb']} | An thit={data['final_row']['pred']} | Don xac={data['final_row']['scav']} | Loc rac={data['final_row']['waste']}",
        f"   - He sinh quyen cuoi: .flor={data['final_row']['flor']} | .myco={data['final_row']['myco']} | .vent={data['final_row']['vent']} | .seed={data['final_row']['seed']} | Hang={data['final_row']['caves']} (Tang sau max: L{data['max_lvl']})",
        f"   - Ty le ton tai tung bac (% so moc 50t): An co={data['guild_alive_pct']['herb']}% | An thit={data['guild_alive_pct']['pred']}% | Don xac={data['guild_alive_pct']['scav']}% | Loc rac={data['guild_alive_pct']['waste']}%",
        f"   - Moc tick dau tien moi bac ve 0: {data['guild_zero_first']}",
        f"   - Diem suc khoe (TB / Cuoi): {data['avg_score']}/100 / {data['final_row']['score']}/100 | Shannon H' cuoi: {data['final_row']['shannon']}",
        f"   - Ty le thoi gian bi doc chiem >=80%: {data['dom_over_80_pct']}% | Doc chiem cuoi: {data['final_row']['dom_pct']}%",
        "",
        "2. DO AN (.food / .flor / .seed) & SO CAI NANG LUONG TUYET DOI (Delta == 0)",
        f"   - Luong .food (Min / TB / Max / Cuoi): {data['min_food']} / {data['avg_food']} / {data['max_food']} / {data['final_row']['food']} | Nguon thuc vat TB (.food + .flor): {round(data['avg_food'] + data['avg_flor'], 1)}",
        f"   - Khan hiem .food (<15): {data['scarce_food_pct']}% | Thieu tong nguon (.food+.flor < An co): {data['bio_shortage_pct']}% | TB .flor={data['avg_flor']} | TB .seed={data['avg_seed']} | TB .dung={data['avg_dung']} | TB inert={data['avg_inert']}",
        f"   - Phan bo hau to .food cuoi: {data['food_subtypes']}",
        f"   - Tong NL nap (E_init + E_spawn): {eb['in_total']} | NL hien tai: {eb['cur_E']} | Sai so Delta: {eb['delta']}",
        f"   - Ty le tieu thu NL (%): BMR={eb['bmr_pct']}% | Met moi AP={eb['fatigue_pct']}% | Hao hut tieu hoa={eb['digest_loss_pct']}% | Doc to={eb['poison_pct']}% | Pher={eb['pher_pct']}% | Tran={eb['overflow_pct']}% | TTL={eb['ttl_evap_pct']}% | Phan ra={eb['decay_evap_pct']}%",
        "",
        "3. TIEN HOA, TRI TUE IQ, GOVERNOR TU KIEM THU & THUOC TINH MOI",
        f"   - Chi so Tri tue IQ cuoi (TB / Max): {data['final_row']['avg_iq']} / {data['final_row']['max_iq']} | Thi giac TB: {data['final_row']['avg_vis']} | Do dai nao TB: {data['final_row']['avg_blen']} lenh",
        f"   - Loai xac nhan: {data['confirmed_species']} / Tong dong gen: {data['total_species']} | Hoa thach: {data['fossils']} | Elite Hall: {data['elites']}",
        f"   - Thuoc tinh noi sinh dang song: {data['live_traits']}",
    ]
    if data["governor_enabled"]:
        lines.append(
            f"   - Tu Kiem Thu (0 can thiep): DAT={gov.get('passed_self_tests', 0)} | CHUA DAT={gov.get('failed_self_tests', 0)} | "
            f"Can thiep={gov.get('interventions_total', 0)} | Hoi sinh uu tu={gov.get('elites_revived_total', 0)} | Tha nhanh moi={gov.get('branches_injected_total', 0)}"
        )
        if gov.get("recent_verdicts"):
            lines.append(f"   - Cac ket luan Tu Kiem Thu gan nhat: {gov['recent_verdicts'][-4:]}")
    lines.extend([
        "",
        "4. TOP 12 LOAI UU TU NHAT (SAP XEP THEO DIEM THICH NGHI FITNESS)",
        "   Ten loai                | Tag      | Vai tro     | Fit | Song/Dinh | Gen | Digest              | Traits",
        "   " + "-" * 92,
    ])
    for sp in data["top_species"]:
        lines.append(
            f"   {sp['name'][:23]:23s} | {sp['tag'][:8]:8s} | {sp['role'][:11]:11s} | {sp['fitness']:3d} | "
            f"{sp['pop_now']:3d}/{sp['peak']:<4d}  | {sp['streak']:3d} | {sp['digest'][:19]:19s} | {sp['traits']}"
        )
    lines.extend([
        "",
        "5. QUY DAO DIEN BIEN MOI 250 TICKS",
        "   Tick | Mua  | Tong | Co  | Thit| Xac | Rac | Flor| Seed| Food| Dung| Inrt| NL_TB|  H'  | Doc% | Diem",
        "   " + "-" * 92,
    ])
    for r in data["trajectory"]:
        lines.append(
            f"   {r['tick']:4d} | {r['season']:4s} | {r['cells']:4d} | {r['herb']:3d} | {r['pred']:3d} | "
            f"{r['scav']:3d} | {r['waste']:3d} | {r['flor']:3d} | {r['seed']:3d} | {r['food']:3d} | "
            f"{r['dung']:3d} | {r['inert']:4d} | {r['avg_e']:5d} | {r['shannon']:4.2f} | {r['dom_pct']:4.1f} | {r['score']:3d}"
        )
    lines.extend([
        "",
        "6. DON RAC O CUNG SAU LAB (AUTO-CLEANUP)",
        f"   - Da xoa sach thu muc tam lab ({cl['lab_temp_freed_mb']} MB) + quet rac %TEMP% ({cl['sweep_removed']} muc, {cl['sweep_freed_mb']} MB).",
        f"   - Dung luong trong hien tai tren o C: {cl['disk_free_gb']} GB.",
        "=" * 96,
    ])
    return "\n".join(lines) + "\n"


def _extract_energy_and_meta(eng: SimulationEngine) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, int], dict[str, int], int, int, int, int]:
    audit = eng.run_energy_audit()
    led = eng.ledger
    tot_in = max(1, led.e_init + led.e_spawn)
    energy = {
        "in_total": tot_in,
        "cur_E": audit.actual,
        "delta": audit.delta,
        "bmr_pct": round(led.bmr_base_cost * 100.0 / tot_in, 1),
        "fatigue_pct": round(led.bmr_fatigue_cost * 100.0 / tot_in, 1),
        "pher_pct": round(led.bmr_pher_tax * 100.0 / tot_in, 2),
        "poison_pct": round(led.bmr_poison_loss * 100.0 / tot_in, 2),
        "digest_loss_pct": round(led.digest_transfer_loss * 100.0 / tot_in, 1),
        "overflow_pct": round(led.digest_overflow_loss * 100.0 / tot_in, 2),
        "ttl_evap_pct": round(led.evap_ttl_loss * 100.0 / tot_in, 1),
        "decay_evap_pct": round(led.evap_decay_loss * 100.0 / tot_in, 2),
    }
    top_sp, live_traits, food_subtypes = _collect_species_summary(eng)
    confirmed_sp = sum(1 for r in eng.cache.species.values() if r.get("is_confirmed"))
    total_sp = len(eng.cache.species)
    fossils = int(eng.db.conn.execute("SELECT COUNT(*) FROM fossils").fetchone()[0])
    elites = int(eng.db.conn.execute("SELECT COUNT(*) FROM elite_hall").fetchone()[0])
    return energy, top_sp, dict(live_traits), dict(food_subtypes), confirmed_sp, total_sp, fossils, elites


def run_5000_tick_lab(
    *,
    ticks: int = 5000,
    seed: int = 2026,
    governor_enabled: bool = True,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run N-tick forensic lab in memory_lab, write .txt report, and purge 100% temp files. # [ALIFE-V32-LAB5K]"""
    tmp = Path(tempfile.mkdtemp(prefix="lab5k_"))
    t0 = time.perf_counter()
    try:
        settings = load_settings(
            ROOT / "settings.json",
            storage_mode_override="memory_lab",
            workspace_override=tmp / "ws",
            backup_override=tmp / "bk",
        )
        settings = replace(settings, ecology=replace(settings.ecology, governor_enabled=governor_enabled))
        eng = SimulationEngine(settings, seed=seed)
        _attach_phase2_plugins(eng)
        eng.snapshot_hook = None  # Pure RAM forensic run: never spawn async disk zip threads that race cleanup

        trajectory: list[dict[str, Any]] = []
        guild_alive: Counter[str] = Counter()
        guild_zero_first: dict[str, int] = {}
        acc = {"samples": 0, "extinct": 0, "first_ext": None, "min_c": 999999, "max_c": 0, "min_f": 999999, "max_f": 0,
               "sum_c": 0, "sum_f": 0, "sum_fl": 0, "sum_sd": 0, "sum_d": 0, "sum_i": 0, "sum_s": 0,
               "short": 0, "short_scarce": 0, "short_bio": 0, "dom80": 0, "max_lvl": 1}

        for t in range(1, ticks + 1):
            eng.step()
            if len(eng.cache.live_cell_ids) == 0:
                acc["extinct"] += 1
                if acc["first_ext"] is None:
                    acc["first_ext"] = t
            if t % 50 == 0 or t == ticks:
                row = _snapshot_row(eng, t)
                acc["samples"] += 1
                acc["min_c"], acc["max_c"] = min(acc["min_c"], row["cells"]), max(acc["max_c"], row["cells"])
                acc["min_f"], acc["max_f"] = min(acc["min_f"], row["food"]), max(acc["max_f"], row["food"])
                acc["max_lvl"] = max(acc["max_lvl"], row["max_lvl"])
                acc["sum_c"] += row["cells"]
                acc["sum_f"] += row["food"]
                acc["sum_fl"] += row["flor"]
                acc["sum_sd"] += row["seed"]
                acc["sum_d"] += row["dung"]
                acc["sum_i"] += row["inert"]
                acc["sum_s"] += row["score"]
                if row["food"] < max(15, row["herb"]):
                    acc["short"] += 1
                if row["food"] < 15:
                    acc["short_scarce"] += 1
                if (row["food"] + row["flor"]) < max(15, row["herb"]):
                    acc["short_bio"] += 1
                if row["dom_pct"] >= 80.0:
                    acc["dom80"] += 1
                for gk in ("herb", "pred", "scav", "waste"):
                    if row[gk] > 0:
                        guild_alive[gk] += 1
                    elif gk not in guild_zero_first:
                        guild_zero_first[gk] = t
                if t % 250 == 0 or t == ticks:
                    trajectory.append(row)

        final_row = _snapshot_row(eng, ticks)
        energy, top_sp, live_traits, food_subtypes, confirmed_sp, total_sp, fossils, elites = _extract_energy_and_meta(eng)
        gov_snap = eng.governor.snapshot_status() if eng.governor else {}
        eng.close()
    finally:
        freed_self = cleanup_temp_path(tmp)
        sweep = sweep_stale_lab_temps()

    s_n = max(1, int(acc["samples"]))
    elapsed_s = round(time.perf_counter() - t0, 2)
    data: dict[str, Any] = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "ticks": ticks, "seed": seed, "governor_enabled": governor_enabled,
        "elapsed_s": elapsed_s, "avg_tick_ms": round((elapsed_s * 1000.0) / max(1, ticks), 2),
        "extinction_ticks": acc["extinct"], "first_extinct_tick": acc["first_ext"],
        "min_cells": acc["min_c"] if acc["samples"] else 0, "avg_cells": round(acc["sum_c"] / s_n, 1),
        "max_cells": acc["max_c"], "final_cells": final_row["cells"],
        "min_food": acc["min_f"] if acc["samples"] else 0, "avg_food": round(acc["sum_f"] / s_n, 1), "max_food": acc["max_f"],
        "avg_flor": round(acc["sum_fl"] / s_n, 1), "avg_seed": round(acc["sum_sd"] / s_n, 1),
        "avg_dung": round(acc["sum_d"] / s_n, 1), "avg_inert": round(acc["sum_i"] / s_n, 1),
        "food_shortage_pct": round(acc["short"] * 100.0 / s_n, 1),
        "scarce_food_pct": round(acc["short_scarce"] * 100.0 / s_n, 1),
        "bio_shortage_pct": round(acc["short_bio"] * 100.0 / s_n, 1),
        "dom_over_80_pct": round(acc["dom80"] * 100.0 / s_n, 1),
        "avg_score": round(acc["sum_s"] / s_n, 1), "max_lvl": acc["max_lvl"],
        "guild_alive_pct": {k: round(guild_alive[k] * 100.0 / s_n, 1) for k in ("herb", "pred", "scav", "waste")},
        "guild_zero_first": guild_zero_first, "final_row": final_row, "energy": energy,
        "confirmed_species": confirmed_sp, "total_species": total_sp, "fossils": fossils, "elites": elites,
        "live_traits": live_traits, "food_subtypes": food_subtypes, "top_species": top_sp,
        "governor": gov_snap, "trajectory": trajectory,
        "cleanup": {
            "lab_temp_freed_mb": round(freed_self / (1024 * 1024), 2),
            "sweep_removed": sweep["removed_items"], "sweep_freed_mb": sweep["freed_mb"], "disk_free_gb": sweep["disk_free_gb"],
        },
    }
    txt = _format_txt_report(data)
    out_file = Path(output_path) if output_path else (ROOT / "reports" / "lab_5000_report.txt")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(txt, encoding="utf-8")
    data["report_path"] = str(out_file)
    data["report_text"] = txt
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="5,000-Tick Forensic Lab with .txt Report & Auto Cleanup")
    parser.add_argument("--ticks", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--no-governor", action="store_true", help="Run pure nature without Governor")
    parser.add_argument("--output", default=str(ROOT / "reports" / "lab_5000_report.txt"))
    args = parser.parse_args()
    res = run_5000_tick_lab(
        ticks=args.ticks,
        seed=args.seed,
        governor_enabled=not args.no_governor,
        output_path=args.output,
    )
    print(f"REPORT SAVED: {res['report_path']} | cells={res['final_cells']} | avg_food={res['avg_food']} | scarce={res['scarce_food_pct']}% | bio_short={res['bio_shortage_pct']}% | delta={res['energy']['delta']} | free={res['cleanup']['disk_free_gb']}GB")
