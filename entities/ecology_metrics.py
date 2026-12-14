"""8 Deep Ecology Metrics & Vietnamese Ecosystem Health Assessor. # [ALIFE-V2-T014]"""

from __future__ import annotations

import json
import math
import sqlite3
from collections import Counter
from typing import Any

from core.validator import CORE_EXTENSIONS
from entities.creature import CONDITIONAL_GATES, classify_guild, compute_cognitive_iq
from entities.traits_catalog import TRAIT_SPECS, get_trait_catalog_public


def _shannon_diversity(species_counts: dict[str, int]) -> tuple[float, float]:
    total = sum(c for c in species_counts.values() if c > 0)
    if total <= 0:
        return 0.0, 0.0
    h = 0.0
    active = 0
    for cnt in species_counts.values():
        if cnt <= 0:
            continue
        active += 1
        p = cnt / total
        h -= p * math.log(p)
    evenness = h / math.log(active) if active > 1 else (1.0 if active == 1 else 0.0)
    return round(h, 3), round(evenness, 3)


def _health_diagnosis(
    *,
    live_cells: int,
    shannon_h: float,
    trophic: dict[str, int],
    dig_pct: float,
    dug_tunnels: int,
    wasteland_cnt: int,
    max_gen: int,
) -> tuple[int, str]:
    """Compute overall Ecosystem Health Score (0-100) & Vietnamese verdict. # [ALIFE-V2-T015]"""
    if live_cells <= 0:
        return 0, "Hệ sinh thái đã tuyệt chủng hoàn toàn — hãy bấm Tái khởi sinh hoặc Reset vũ trụ."
    score = 22
    score += min(25, int(shannon_h * 12.0))
    tiers_present = sum(1 for k in ("herbivore", "predator", "scavenger", "waste_eater") if trophic.get(k, 0) > 0)
    score += tiers_present * 8
    score += min(12, int(dig_pct * 0.4) + min(6, dug_tunnels))
    score += min(10, max_gen * 2)
    score -= min(15, wasteland_cnt * 5)
    score = max(5, min(100, score))

    if score >= 80:
        verdict = "Hệ sinh thái rất khỏe mạnh: đa dạng loài cao, đủ chuỗi thức ăn và đào hang sâu."
    elif score >= 55:
        verdict = "Hệ sinh thái ổn định: chọn lọc tự nhiên đang diễn ra và duy trì sinh sản đều."
    elif score >= 30:
        verdict = "Hệ sinh thái đang chịu áp lực tài nguyên hoặc thiếu đa dạng chuỗi dinh dưỡng."
    else:
        verdict = "Cảnh báo mong manh: dân số hoặc đa dạng loài thấp, dễ đối mặt nguy cơ sụp đổ."
    return score, verdict


def _summarize_cells(cell_rows: list[Any]) -> dict[str, Any]:
    trophic = {"herbivore": 0, "predator": 0, "scavenger": 0, "waste_eater": 0}
    species_counts: Counter[str] = Counter()
    brain_counter: Counter[str] = Counter()
    brain_rep_sp: dict[str, str] = {}
    trait_counts: Counter[str] = Counter()
    sum_v = sum_ap = sum_eff = sum_blen = toxic_c = dig_c = sum_gen = max_gen = 0
    sum_iq = max_iq = smart_c = coop_c = 0

    for r in cell_rows:
        sh = r["species_hash"] or "UNKNOWN"
        species_counts[sh] += 1
        gen = int(r["generation"] or 0)
        sum_gen += gen
        max_gen = max(max_gen, gen)
        dna = json.loads(r["dna_json"]) if r["dna_json"] else {}
        guild = classify_guild(dna)
        trophic[guild] = trophic.get(guild, 0) + 1
        sum_v += int(dna.get("vision", 0))
        sum_ap += int(dna.get("max_ap", 1))
        sum_eff += int(dna.get("efficiency_pct", 50))
        brain = [str(x) for x in dna.get("brain", [])]
        sum_blen += len(brain)
        if dna.get("toxic_hash"):
            toxic_c += 1
        if "DIG" in brain:
            dig_c += 1
        iq = compute_cognitive_iq(dna)
        sum_iq += iq
        max_iq = max(max_iq, iq)
        if any(op in CONDITIONAL_GATES for op in brain):
            smart_c += 1
        if "SHARE_KIN" in brain or "TEND_FLORA" in brain:
            coop_c += 1
        for tk, tv in (dna.get("traits") or {}).items():
            if int(tv or 0) > 0:
                trait_counts[tk] += 1
        bkey = " → ".join(brain[:6]) or "RANDOM_WALK"
        brain_counter[bkey] += 1
        brain_rep_sp.setdefault(bkey, sh)

    n = len(cell_rows)
    shannon_h, evenness = _shannon_diversity(dict(species_counts))
    return {
        "n_cells": n,
        "shannon_h": shannon_h,
        "evenness": evenness,
        "active_species": len(species_counts),
        "trophic": trophic,
        "max_gen": max_gen,
        "avg_gen": round(sum_gen / n, 2) if n else 0.0,
        "emergent_traits": dict(trait_counts),
        "traits_catalog_total": len(TRAIT_SPECS),
        "traits_emerged_count": len(trait_counts),
        "trait_catalog": get_trait_catalog_public(),
        "dna_complexity": {
            "avg_vision": round(sum_v / n, 2) if n else 0.0,
            "avg_max_ap": round(sum_ap / n, 2) if n else 0.0,
            "avg_efficiency_pct": round(sum_eff / n, 1) if n else 0.0,
            "avg_brain_len": round(sum_blen / n, 2) if n else 0.0,
            "avg_iq": round(sum_iq / n, 1) if n else 0.0,
            "max_iq": max_iq,
            "conditional_brain_pct": round((smart_c * 100.0) / n, 1) if n else 0.0,
            "cooperative_pct": round((coop_c * 100.0) / n, 1) if n else 0.0,
            "toxic_pct": round((toxic_c * 100.0) / n, 1) if n else 0.0,
            "dig_gene_pct": round((dig_c * 100.0) / n, 1) if n else 0.0,
            "traits_cells_pct": round((sum(trait_counts.values()) * 100.0) / max(1, n), 1) if n else 0.0,
        },
        "top_brains": [
            {
                "sequence": seq,
                "count": cnt,
                "share_pct": round((cnt * 100.0) / max(1, n), 1),
                "species_hash": brain_rep_sp.get(seq, ""),
            }
            for seq, cnt in brain_counter.most_common(5)
        ],
    }


def compute_ecology_analytics_from_db(conn: sqlite3.Connection) -> dict[str, Any]:
    """Compute all 8 deep ecology metrics strictly from Read-Only SQLite connection. # [ALIFE-V2-T014]"""
    cell_rows = conn.execute(
        "SELECT species_hash, generation, dna_json FROM entities WHERE ext = 'cell' AND is_dead = 0"
    ).fetchall()
    cell_info = _summarize_cells(cell_rows)
    folder_rows = conn.execute("SELECT level, wasteland FROM folders").fetchall()
    waste_row = conn.execute(
        "SELECT SUM(CASE WHEN ext = 'dung' THEN 1 ELSE 0 END) AS dung_c, "
        "SUM(CASE WHEN is_inert = 1 THEN 1 ELSE 0 END) AS inert_c, COUNT(*) AS total_c "
        "FROM entities WHERE is_dead = 0"
    ).fetchone()
    latest_rows = conn.execute("SELECT tick, cells FROM metrics_history ORDER BY tick DESC LIMIT 100").fetchall()
    extinct_row = conn.execute(
        "SELECT COUNT(*) AS ext_c FROM species_registry WHERE is_confirmed = 1 AND population = 0"
    ).fetchone()

    levels = {f"L{lvl}": 0 for lvl in range(1, 6)}
    wasteland_cnt = 0
    for f in folder_rows:
        lvl = int(f["level"])
        levels[f"L{lvl}"] = levels.get(f"L{lvl}", 0) + 1
        wasteland_cnt += 1 if f["wasteland"] else 0
    dug_tunnels = sum(v for k, v in levels.items() if k != "L1")

    births_100 = deaths_100 = 0
    if len(latest_rows) >= 2:
        chron = list(reversed(latest_rows))
        for i in range(1, len(chron)):
            d = int(chron[i]["cells"]) - int(chron[i - 1]["cells"])
            if d > 0:
                births_100 += d
            elif d < 0:
                deaths_100 += -d

    inert_c = int(waste_row["inert_c"] or 0) if waste_row else 0
    dung_c = int(waste_row["dung_c"] or 0) if waste_row else 0
    total_c = int(waste_row["total_c"] or 0) if waste_row else 0
    score, verdict = _health_diagnosis(
        live_cells=cell_info["n_cells"],
        shannon_h=cell_info["shannon_h"],
        trophic=cell_info["trophic"],
        dig_pct=cell_info["dna_complexity"]["dig_gene_pct"],
        dug_tunnels=dug_tunnels,
        wasteland_cnt=wasteland_cnt,
        max_gen=cell_info["max_gen"],
    )
    return {
        "shannon": {"h_index": cell_info["shannon_h"], "evenness": cell_info["evenness"], "active_species": cell_info["active_species"]},
        "trophic_pyramid": cell_info["trophic"],
        "dna_complexity": cell_info["dna_complexity"],
        "emergent_traits": cell_info["emergent_traits"],
        "traits_catalog_total": cell_info["traits_catalog_total"],
        "traits_emerged_count": cell_info["traits_emerged_count"],
        "trait_catalog": get_trait_catalog_public(),
        "vital_rates_100t": {
            "births_net": births_100,
            "deaths_net": deaths_100,
            "net_change": births_100 - deaths_100,
            "extinct_species_total": int(extinct_row["ext_c"] or 0) if extinct_row else 0,
        },
        "depth_and_caves": {
            "max_generation": cell_info["max_gen"],
            "avg_generation": cell_info["avg_gen"],
            "levels": levels,
            "dug_tunnels": dug_tunnels,
        },
        "waste_and_wasteland": {
            "inert_count": inert_c,
            "dung_count": dung_c,
            "wasteland_folders": wasteland_cnt,
            "inert_ratio_pct": round((inert_c * 100.0) / max(1, total_c), 1),
        },
        "top_brains": cell_info["top_brains"],
        "health": {"score": score, "verdict_vi": verdict},
    }
