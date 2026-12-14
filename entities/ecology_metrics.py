"""8 Deep Ecology Metrics & Vietnamese Ecosystem Health Assessor. # [ALIFE-V2-T014]"""

from __future__ import annotations

import json
import math
import sqlite3
from collections import Counter
from typing import Any

from core.validator import CORE_EXTENSIONS
from entities.creature import (
    CONDITIONAL_GATES,
    classify_guild,
    compute_cognitive_iq,
    compute_genome_complexity,
    normalize_pathway,
    normalize_ploidy,
    normalize_reg_switches,
    normalize_traits,
)
from entities.traits_catalog import (
    TRAIT_FAMILIES_VI,
    TRAIT_SPECS,
    aggregate_trait_effects,
    get_gene_synergies_public,
    get_trait_catalog_public,
)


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
        verdict = "Hệ sinh thái tối ưu: đa dạng sinh học cao, cấu trúc lưới dinh dưỡng cân bằng và hệ gen tiến hóa sâu."
    elif score >= 55:
        verdict = "Hệ sinh thái ổn định: chọn lọc tự nhiên vận hành tích cực, tái tổ hợp gen và sinh sản đều."
    elif score >= 30:
        verdict = "Hệ sinh thái chịu áp lực tài nguyên hoặc thiếu cân đối giữa các bậc sinh dưỡng."
    else:
        verdict = "Cảnh báo mong manh: mật độ quần thể hoặc đa dạng loài thấp, cần theo dõi nguy cơ suy giảm."
    return score, verdict


def _summarize_cells(cell_rows: list[Any]) -> dict[str, Any]:
    trophic = {"herbivore": 0, "predator": 0, "scavenger": 0, "waste_eater": 0}
    species_counts: Counter[str] = Counter()
    brain_counter: Counter[str] = Counter()
    brain_rep_sp: dict[str, str] = {}
    trait_counts: Counter[str] = Counter()
    synergy_counts: Counter[str] = Counter()
    pathway_counts: Counter[str] = Counter()
    active_domains: set[str] = set()
    sum_v = sum_ap = sum_eff = sum_blen = toxic_c = dig_c = sum_gen = max_gen = 0
    sum_iq = max_iq = sum_gci = max_gci = smart_c = coop_c = poly_c = grn_c = sum_dom = sum_syn = 0

    for r in cell_rows:
        sh = r["species_hash"] or "UNKNOWN"
        species_counts[sh] += 1
        gen = int(r["generation"] or 0)
        sum_gen += gen
        max_gen = max(max_gen, gen)
        try:
            dna = json.loads(r["dna_json"]) if r["dna_json"] else {}
        except ValueError:
            dna = {}
        trophic[classify_guild(dna)] = trophic.get(classify_guild(dna), 0) + 1
        sum_v += int(dna.get("vision", 0))
        sum_ap += int(dna.get("max_ap", 1))
        sum_eff += int(dna.get("efficiency_pct", 50))
        brain = [str(x) for x in dna.get("brain", [])]
        sum_blen += len(brain)
        toxic_c += 1 if dna.get("toxic_hash") else 0
        dig_c += 1 if "DIG" in brain else 0
        traits = normalize_traits(dna.get("traits"))
        prof = aggregate_trait_effects(traits)
        iq = compute_cognitive_iq(dna, profile=prof)
        gci = compute_genome_complexity(dna, profile=prof)
        sum_iq += iq
        max_iq = max(max_iq, iq)
        sum_gci += gci
        max_gci = max(max_gci, gci)
        sum_dom += prof.domain_diversity
        sum_syn += prof.synergy_count
        smart_c += 1 if any(op in CONDITIONAL_GATES for op in brain) else 0
        coop_c += 1 if ("SHARE_KIN" in brain or "TEND_FLORA" in brain or "CROSS_BRIDGE" in brain) else 0
        poly_c += 1 if normalize_ploidy(dna.get("ploidy", 1)) >= 2 else 0
        grn_c += 1 if normalize_reg_switches(dna.get("reg_switches")) else 0
        pw = normalize_pathway(dna.get("pathway"))
        if pw:
            pathway_counts[pw] += 1
        for syn_id in prof.active_synergies:
            synergy_counts[syn_id] += 1
        for tk, tv in traits.items():
            if tv > 0:
                trait_counts[tk] += 1
        bkey = " → ".join(brain[:6]) or "RANDOM_WALK"
        brain_counter[bkey] += 1
        brain_rep_sp.setdefault(bkey, sh)

    from entities.traits_catalog import TRAIT_SPEC_MAP
    for tk in trait_counts:
        sp = TRAIT_SPEC_MAP.get(tk)
        if sp is not None:
            active_domains.add(sp.family)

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
        "active_domains_count": len(active_domains),
        "domains_total": len(TRAIT_FAMILIES_VI),
        "active_synergies": dict(synergy_counts),
        "synergies_catalog": get_gene_synergies_public(),
        "pathways": dict(pathway_counts),
        "trait_catalog": get_trait_catalog_public(),
        "dna_complexity": {
            "avg_vision": round(sum_v / n, 2) if n else 0.0,
            "avg_max_ap": round(sum_ap / n, 2) if n else 0.0,
            "avg_efficiency_pct": round(sum_eff / n, 1) if n else 0.0,
            "avg_brain_len": round(sum_blen / n, 2) if n else 0.0,
            "avg_iq": round(sum_iq / n, 1) if n else 0.0,
            "max_iq": max_iq,
            "avg_gci": round(sum_gci / n, 1) if n else 0.0,
            "max_gci": max_gci,
            "avg_domains_per_cell": round(sum_dom / n, 2) if n else 0.0,
            "avg_synergies_per_cell": round(sum_syn / n, 2) if n else 0.0,
            "polyploid_pct": round((poly_c * 100.0) / n, 1) if n else 0.0,
            "grn_switch_pct": round((grn_c * 100.0) / n, 1) if n else 0.0,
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


def _read_v8_corridor_and_hgt_summary(conn: sqlite3.Connection, live_traits: dict[str, int]) -> dict[str, Any]:
    """Read Ecotone corridor topology, HGT transfers & historical allelic discovery Read-Only. # [ALIFE-V8-GENOME]"""
    discovered: set[str] = set(live_traits.keys())
    v8_stats: dict[str, int] = {"hgt_transfers_total": 0, "corridor_flux_total": 0, "hybrid_births_total": 0}
    try:
        rows = conn.execute(
            "SELECT meta_key, meta_value FROM simulation_meta WHERE meta_key IN ('discovered_traits', 'v8_stats')"
        ).fetchall()
        for r in rows:
            if r["meta_key"] == "discovered_traits" and r["meta_value"]:
                parsed = json.loads(r["meta_value"])
                if isinstance(parsed, list):
                    discovered.update(str(x) for x in parsed)
            elif r["meta_key"] == "v8_stats" and r["meta_value"]:
                parsed = json.loads(r["meta_value"])
                if isinstance(parsed, dict):
                    v8_stats["hgt_transfers_total"] = int(parsed.get("hgt_transfers_total", 0))
                    v8_stats["corridor_flux_total"] = int(parsed.get("corridor_flux_total", 0))
                    v8_stats["hybrid_births_total"] = int(parsed.get("hybrid_births_total", 0))
    except (sqlite3.OperationalError, ValueError):
        pass

    cor_total = eco_c = same_c = tier_c = bio_c = 0
    try:
        for cr in conn.execute("SELECT bridge_type FROM corridors WHERE is_active = 1").fetchall():
            cor_total += 1
            bt = str(cr["bridge_type"])
            if bt == "CROSS_BIOME":
                eco_c += 1
            elif bt == "SAME_TIER":
                same_c += 1
            elif bt == "BIO_EXCAVATED":
                bio_c += 1
            else:
                tier_c += 1
    except sqlite3.OperationalError:
        pass
    plsm_c = 0
    try:
        row_p = conn.execute("SELECT COUNT(*) FROM entities WHERE ext = 'plsm' AND is_dead = 0").fetchone()
        plsm_c = int(row_p[0]) if row_p else 0
    except sqlite3.OperationalError:
        pass
    return {
        "discovered_traits_list": sorted(discovered),
        "discovered_traits_count": len(discovered),
        "active_corridors": cor_total,
        "ecotone_bridges": eco_c,
        "same_tier_bridges": same_c,
        "cross_tier_tunnels": tier_c,
        "bio_excavated_tunnels": bio_c,
        "plsm_live_count": plsm_c,
        **v8_stats,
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
    v8_net = _read_v8_corridor_and_hgt_summary(conn, cell_info["emergent_traits"])
    return {
        "shannon": {"h_index": cell_info["shannon_h"], "evenness": cell_info["evenness"], "active_species": cell_info["active_species"]},
        "trophic_pyramid": cell_info["trophic"],
        "dna_complexity": cell_info["dna_complexity"],
        "emergent_traits": cell_info["emergent_traits"],
        "discovered_traits": v8_net["discovered_traits_list"],
        "discovered_traits_count": v8_net["discovered_traits_count"],
        "traits_catalog_total": cell_info["traits_catalog_total"],
        "traits_emerged_count": cell_info["traits_emerged_count"],
        "active_domains_count": cell_info["active_domains_count"],
        "domains_total": cell_info["domains_total"],
        "active_synergies": cell_info["active_synergies"],
        "synergies_catalog": cell_info["synergies_catalog"],
        "pathways": cell_info["pathways"],
        "corridors_summary": {k: v for k, v in v8_net.items() if k != "discovered_traits_list"},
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
