"""10-Axis Scientific Phenotype & 12-Organ Anatomical Dossier Analyzer (pure Read-Only). # [ALIFE-V8.1-PHENO]"""

from __future__ import annotations

from typing import Any

from entities.creature import (
    compute_cognitive_iq,
    compute_genome_complexity,
    normalize_pathway,
    normalize_ploidy,
    normalize_reg_switches,
    normalize_traits,
)
from entities.traits_catalog import METABOLIC_PATHWAY_VI, SYNERGY_MAP, aggregate_trait_effects


def _clamp100(val: int) -> int:
    return max(0, min(100, int(val)))


def analyze_organism_phenotype(dna: dict[str, Any] | None) -> dict[str, Any]:
    """Derive 10-axis physiological capability scores & visible anatomical organs from 1,024-allele DNA. # [ALIFE-V8.1-PHENO]"""
    if not isinstance(dna, dict) or not dna:
        return {"axes": {}, "organs_vi": [], "niche_vi": "Chưa xác định"}

    traits = normalize_traits(dna.get("traits"))
    prof = aggregate_trait_effects(traits)
    ploidy = normalize_ploidy(dna.get("ploidy", 1))
    pw = normalize_pathway(dna.get("pathway"))
    reg = normalize_reg_switches(dna.get("reg_switches"))
    vision = max(0, min(3, int(dna.get("vision", 0))))
    max_ap = max(1, min(5, int(dna.get("max_ap", 1))))
    eff = max(10, min(80, int(dna.get("efficiency_pct", 50))))
    iq = compute_cognitive_iq(dna, profile=prof)
    gci = compute_genome_complexity(dna, profile=prof)

    axes = {
        "armor_defense": _clamp100(prof.armor * 14 + prof.spines * 10 + prof.regen * 12 + prof.evasion * 8 + prof.acid_resist * 8),
        "predation_offense": _clamp100(prof.ferocity * 15 + prof.armor_pierce * 14 + prof.ambush * 12 + prof.pack_hunt * 12 + prof.pincer * 10 + (15 if ".cell" in (dna.get("digest") or []) else 0)),
        "sensory_acuity": _clamp100(vision * 18 + prof.vision_all * 12 + prof.vision_deep * 10 + prof.electro_sense * 14 + prof.pher_amp * 8),
        "cognition_gci": _clamp100((gci + iq) // 2),
        "metabolism_efficiency": _clamp100((eff * 70) // 80 + (prof.energy_cap_bonus // 60) + prof.omni_flex * 8 + prof.digest_food * 6 + prof.digest_mineral * 6),
        "immunity_detox": _clamp100(prof.vir_shield * 18 + prof.thick_mem * 12 + prof.antitoxin * 14 + prof.detox * 12 + prof.dna_repair * 10),
        "ecotone_mobility": _clamp100(max_ap * 8 + prof.corridor_affinity * 15 + prof.bmr_ecotone * 14 + prof.dig_bonus * 12),
        "hgt_plasticity": _clamp100(prof.hgt_affinity * 18 + prof.plasmid_yield * 16 + prof.epigenetic_adapt * 14 + len(reg) * 8 + (ploidy - 1) * 10),
        "extremophile_resilience": _clamp100(prof.cold_shield * 16 + prof.bmr_cold * 12 + prof.bmr_heat * 12 + prof.bmr_deep * 12 + prof.bmr_vent * 14 + prof.bmr_low_e * 10),
        "symbiosis_social": _clamp100(prof.bmr_flora * 14 + prof.bmr_myco * 14 + prof.flora_garden * 12 + prof.kin_altruism * 12 + prof.colony_sync * 12 + prof.signal_gram * 10),
    }

    organs: list[str] = []
    if ploidy >= 3:
        organs.append("🧬 Nhân Tam Bội (3n)")
    elif ploidy == 2:
        organs.append("🧬 Nhân Lưỡng Bội (2n)")
    if prof.synergy_count >= 2:
        organs.append(f"⭐ Khung Hợp Lực Epistasis ({prof.synergy_count})")
    if prof.armor >= 2 or prof.digest_mineral >= 2:
        organs.append("💎 Giáp Tinh Thể Khoáng")
    if prof.vir_shield >= 2:
        organs.append("🛡️ Hàng Rào CRISPR Kháng Thực Khuẩn")
    if prof.hgt_affinity >= 1 or prof.plasmid_yield >= 1:
        organs.append("🔁 Vòng Plasmid Chuyển Gen Ngang")
    if prof.electro_sense >= 1 or prof.pher_amp >= 2:
        organs.append("📡 Râu Cảm Biến Điện–Hóa")
    if prof.bmr_water >= 1 or prof.corridor_affinity >= 2:
        organs.append("🌊 Vây Thủy Động & Vượt Hành Lang")
    if prof.vision_all >= 1 or prof.vision_deep >= 1:
        organs.append("✨ Cơ Quan Phát Quang & Định Vị")
    if prof.cold_shield >= 1 or prof.bmr_cold >= 1:
        organs.append("❄️ Màng Ẩn Sinh Chống Băng")
    if prof.bmr_vent >= 1 or prof.bmr_heat >= 1:
        organs.append("🌋 Ty Thể Địa Nhiệt Chịu Nóng")
    if prof.bmr_flora >= 1 or prof.bmr_myco >= 1:
        organs.append("🌿 Lục Lạp & Cầu Nấm Cộng Sinh")
    if dna.get("toxic_hash") or prof.toxin_power >= 1:
        organs.append("☣️ Tuyến Độc Hóa Sinh")

    # Best ecological niche inference
    niche_scores = {
        "Vùng Giao Thoa (Ecotone)": prof.bmr_ecotone * 3 + prof.corridor_affinity * 2 + prof.hgt_affinity,
        "Hang Sâu & Địa Nhiệt (L3–L5)": prof.bmr_deep * 3 + prof.bmr_vent * 3 + prof.dig_bonus * 2,
        "Đại Dương & Đầm Lầy": prof.bmr_water * 3 + prof.electro_sense * 2 + prof.vir_shield,
        "Rừng Rậm Cộng Sinh": prof.bmr_forest * 3 + prof.bmr_flora * 3 + prof.colony_sync,
        "Băng Tuyết Cực Đoan": prof.cold_shield * 3 + prof.bmr_cold * 3 + prof.bmr_low_e,
        "Sa Mạc Khô Hạn": prof.bmr_desert * 3 + prof.bmr_heat * 3 + (prof.energy_cap_bonus // 250),
    }
    best_niche = max(niche_scores.items(), key=lambda kv: kv[1])
    niche_vi = best_niche[0] if best_niche[1] > 0 else "Đa Sinh Cảnh (Tổng quát)"

    return {
        "gci": gci,
        "iq": iq,
        "ploidy": ploidy,
        "pathway": pw,
        "pathway_vi": METABOLIC_PATHWAY_VI.get(pw, "Chuyển hóa cơ bản"),
        "reg_switches": reg,
        "domain_diversity": prof.domain_diversity,
        "synergy_count": prof.synergy_count,
        "active_synergies": [
            {"id": sid, "name_vi": SYNERGY_MAP[sid].name_vi, "desc_vi": SYNERGY_MAP[sid].desc_vi}
            for sid in prof.active_synergies if sid in SYNERGY_MAP
        ],
        "axes": axes,
        "organs_vi": organs,
        "niche_vi": niche_vi,
    }
