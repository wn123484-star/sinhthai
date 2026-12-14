"""54-Trait Scientific Biological Catalog & Pure-Integer Mechanical Modifiers. # [ALIFE-V5-TRAITS]"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class TraitSpec:
    key: str
    max_level: int
    family: str
    family_vi: str
    name_vi: str
    desc_vi: str
    catalysts: tuple[str, ...] = ()


TRAIT_FAMILIES_VI: dict[str, str] = {
    "defense": "🛡️ Phòng Thủ & Cấu Trúc",
    "predation": "⚔️ Săn Mồi & Vũ Khí",
    "metabolism": "⚗️ Chuyển Hóa & Cộng Sinh",
    "immunity": "🧪 Miễn Dịch & Sinh Hóa",
    "climate": "🌍 Khí Hậu & Địa Hình",
    "cognition": "🧠 Giác Quan & Thần Kinh",
    "social": "🤝 Xã Hội & Sinh Sản",
    "epigenetics": "🧬 Biểu Sinh & Đa Bào",
}

TRAIT_SPECS: tuple[TraitSpec, ...] = (
    # 1. Defense & Cellular Architecture (8)
    TraitSpec("armor", 3, "defense", TRAIT_FAMILIES_VI["defense"], "Giáp Kitin", "Giảm đòn tấn công thành vết thương nhẹ", ("CRYS", "BONE", "HANG", "SAMAC")),
    TraitSpec("spines", 3, "defense", TRAIT_FAMILIES_VI["defense"], "Gai Phòng Vệ", "Phản sát thương ngược lại kẻ săn mồi", ("SAMAC", "CRYS", "HERB")),
    TraitSpec("thick_membrane", 2, "defense", TRAIT_FAMILIES_VI["defense"], "Màng Kép", "Giảm nguy cơ và thời lượng nhiễm virus .virx", ("DAM", "BIEN", "TUYET")),
    TraitSpec("regeneration", 2, "defense", TRAIT_FAMILIES_VI["defense"], "Tái Tạo Mô", "Giảm hao tổn năng lượng khi bị cắn sượt", ("RUNG", "DAM", "NECT")),
    TraitSpec("camouflage", 3, "defense", TRAIT_FAMILIES_VI["defense"], "Ngụy Trang", "Giảm tỷ lệ bị thú săn phát hiện", ("RUNG", "BIEN", "ALGA", "HERB")),
    TraitSpec("bio_shield", 2, "defense", TRAIT_FAMILIES_VI["defense"], "Khiên Sinh Học", "Tăng sức chống chịu giáp trước vết cắn mạnh", ("HANG", "CRYS", "MINR")),
    TraitSpec("buoyancy", 2, "defense", TRAIT_FAMILIES_VI["defense"], "Khí Bào", "Tăng khả năng né đòn trong môi trường ẩm/nước", ("BIEN", "DAM", "ALGA")),
    TraitSpec("calcification", 2, "defense", TRAIT_FAMILIES_VI["defense"], "Vôi Hóa Vỏ", "Tăng trần dự trữ năng lượng tế bào +200/cấp", ("BIEN", "BONE", "CRYS")),
    # 2. Predation & Bio-Weapons (8)
    TraitSpec("ferocity", 3, "predation", TRAIT_FAMILIES_VI["predation"], "Nanh Săn", "Xuyên giáp mục tiêu và tăng đồng hóa thịt", ("CELL", "PRED")),
    TraitSpec("venom_gland", 3, "predation", TRAIT_FAMILIES_VI["predation"], "Tuyến Nọc Độc", "Làm suy yếu con mồi có giáp khi giao tranh", ("CELL", "TOXN", "DAM")),
    TraitSpec("ambush", 2, "predation", TRAIT_FAMILIES_VI["predation"], "Phục Kích", "Tăng sức xuyên giáp khi săn trong hang sâu L3–L5", ("CELL", "HANG", "PRED")),
    TraitSpec("pack_hunt", 3, "predation", TRAIT_FAMILIES_VI["predation"], "Săn Bầy Đàn", "Tăng sức tấn công khi có >=2 đồng loại cùng hang", ("CELL", "PRED")),
    TraitSpec("jaw_crush", 2, "predation", TRAIT_FAMILIES_VI["predation"], "Hàm Nghiền", "Phá giáp nặng và trích xuất tốt hơn từ mồi cứng", ("CELL", "BONE", "CRYS")),
    TraitSpec("acid_spit", 2, "predation", TRAIT_FAMILIES_VI["predation"], "Dịch Axit", "Bào mòn lớp giáp và khiên sinh học con mồi", ("CELL", "TOXN", "SAMAC")),
    TraitSpec("pincer", 2, "predation", TRAIT_FAMILIES_VI["predation"], "Càng Kẹp", "Giảm khả năng trốn thoát của con mồi trong bụi .flor", ("CELL", "BIEN", "RUNG")),
    TraitSpec("bloodlust", 2, "predation", TRAIT_FAMILIES_VI["predation"], "Hưng Phấn Săn", "Tăng hiệu suất chuyển hóa năng lượng khi hạ mồi", ("CELL", "PRED")),
    # 3. Metabolism & Symbiosis (8)
    TraitSpec("chemosynthesis", 3, "metabolism", TRAIT_FAMILIES_VI["metabolism"], "Hóa Tổng Hợp", "Tăng mạnh hiệu suất tiêu hóa .dung & cơ chất khoáng", ("DUNG", "INERT", "MINR", "CRYS")),
    TraitSpec("photosym", 2, "metabolism", TRAIT_FAMILIES_VI["metabolism"], "Cộng Sinh Thực Vật", "Giảm BMR khi cư trú cạnh cụm .flor", ("RUNG", "BIEN", "NECT", "ALGA")),
    TraitSpec("myco_bond", 2, "metabolism", TRAIT_FAMILIES_VI["metabolism"], "Cộng Sinh Nấm", "Giảm BMR khi cư trú cạnh mạng nấm .myco", ("DAM", "HANG", "MYCO", "SPOR")),
    TraitSpec("vent_tap", 2, "metabolism", TRAIT_FAMILIES_VI["metabolism"], "Hấp Thu Địa Nhiệt", "Giảm BMR khi sống cạnh suối khoáng .vent", ("HANG", "BIEN", "TUYET", "MINR")),
    TraitSpec("fat_reserve", 2, "metabolism", TRAIT_FAMILIES_VI["metabolism"], "Mô Mỡ Dự Trữ", "Mở rộng dung lượng tích trữ năng lượng +250/cấp", ("TUYET", "SAMAC", "BIOF")),
    TraitSpec("slow_metabolism", 2, "metabolism", TRAIT_FAMILIES_VI["metabolism"], "Chuyển Hóa Chậm", "Tự hạ BMR khi năng lượng cơ thể xuống dưới 140", ("SAMAC", "TUYET", "HANG")),
    TraitSpec("enzyme_flex", 3, "metabolism", TRAIT_FAMILIES_VI["metabolism"], "Đa Enzyme", "Giảm phạt pha loãng enzyme, mở khóa ăn tạp tự do", ("BIOF", "MYCO", "DUNG", "INERT")),
    TraitSpec("mineral_digest", 3, "metabolism", TRAIT_FAMILIES_VI["metabolism"], "Tiêu Hóa Khoáng", "Trích xuất tối ưu từ .crys, .bone, .dfhd, .toxn", ("CRYS", "BONE", "INERT", "MINR")),
    # 4. Immunity & Biochemistry (7)
    TraitSpec("antitoxin", 3, "immunity", TRAIT_FAMILIES_VI["immunity"], "Kháng Độc Tố", "Hóa giải độc tính toxic_hash của con mồi", ("TOXN", "TOX", "SPOR", "CELL")),
    TraitSpec("vir_immunity", 3, "immunity", TRAIT_FAMILIES_VI["immunity"], "Miễn Dịch Virus", "Chặn hoặc rút ngắn thời gian nhiễm thực khuẩn thể .virx", ("DAM", "SPOR", "MYCO")),
    TraitSpec("toxin_synthesis", 2, "immunity", TRAIT_FAMILIES_VI["immunity"], "Tổng Hợp Độc", "Tăng mạnh uy lực phòng vệ của toxic_hash", ("TOXN", "TOX", "DAM")),
    TraitSpec("acid_resist", 2, "immunity", TRAIT_FAMILIES_VI["immunity"], "Kháng Axit", "Vô hiệu hóa đòn dịch axit của kẻ săn mồi", ("SAMAC", "CRYS", "MINR")),
    TraitSpec("detox_liver", 2, "immunity", TRAIT_FAMILIES_VI["immunity"], "Gan Giải Độc", "Giảm một nửa sát thương độc tố nhận vào", ("DUNG", "TOXN", "MYCO")),
    TraitSpec("spore_coat", 2, "immunity", TRAIT_FAMILIES_VI["immunity"], "Vỏ Bào Tử Bền", "Giúp bào tử ngủ đông .seed giữ ổn định lâu dài", ("TUYET", "SAMAC", "SPOR")),
    TraitSpec("mutagen_repair", 2, "immunity", TRAIT_FAMILIES_VI["immunity"], "Sửa Chữa DNA", "Giảm đột biến phá vỡ bộ gen đã thích nghi tốt", ("BIOF", "NECT", "ALGA")),
    # 5. Climate & Biome Adaptation (8)
    TraitSpec("cold_resist", 2, "climate", TRAIT_FAMILIES_VI["climate"], "Chịu Lạnh", "Triệt tiêu hệ số phạt BMR khắc nghiệt Mùa Đông", ("TUYET", "SPOR")),
    TraitSpec("heat_resist", 2, "climate", TRAIT_FAMILIES_VI["climate"], "Chịu Hạn Hán", "Giảm tiêu hao BMR trong mùa Hạn Hán & Sa mạc", ("SAMAC", "CRYS")),
    TraitSpec("burrow", 2, "climate", TRAIT_FAMILIES_VI["climate"], "Đào Địa Đạo", "Giảm BMR khi sinh sống tại hầm sâu L3–L5", ("HANG", "SAMAC", "CRYS", "MINR")),
    TraitSpec("pressure_adapt", 2, "climate", TRAIT_FAMILIES_VI["climate"], "Chịu Áp Suất Sâu", "Thích nghi tối ưu tại tầng địa chất sâu nhất L4–L5", ("HANG", "BIEN", "MINR")),
    TraitSpec("aquatic_fin", 2, "climate", TRAIT_FAMILIES_VI["climate"], "Vây Thủy Sinh", "Giảm BMR khi hoạt động tại Đại Dương & Đầm Lầy", ("BIEN", "DAM", "ALGA")),
    TraitSpec("sand_scale", 2, "climate", TRAIT_FAMILIES_VI["climate"], "Vảy Sa Mạc", "Giảm BMR khi cư trú trong vùng Sa Mạc", ("SAMAC", "CRYS")),
    TraitSpec("canopy_grip", 2, "climate", TRAIT_FAMILIES_VI["climate"], "Bám Tán Rừng", "Giảm BMR khi sống tại sinh cảnh Rừng Rậm", ("RUNG", "NECT")),
    TraitSpec("hibernation", 2, "climate", TRAIT_FAMILIES_VI["climate"], "Ngủ Đông Sinh Học", "Tự hạ BMR sâu khi đói trong Mùa Đông/Hạn Hán", ("TUYET", "SAMAC")),
    # 6. Sensory, Neural & Cognition (8)
    TraitSpec("keen_sense", 2, "cognition", TRAIT_FAMILIES_VI["cognition"], "Khứu Giác Bén", "Định vị chính xác mục tiêu giàu năng lượng nhất", ("ALGA", "NECT", "CELL")),
    TraitSpec("echolocation", 2, "cognition", TRAIT_FAMILIES_VI["cognition"], "Định Vị Hang Sâu", "Mở rộng +1 tầm quan sát trong hang L2–L5", ("HANG", "CRYS", "MINR")),
    TraitSpec("pheromone_amp", 2, "cognition", TRAIT_FAMILIES_VI["cognition"], "Khuếch Đại Mùi", "Giảm chi phí năng lượng khi phát tín hiệu .pher", ("RUNG", "DAM", "NECT")),
    TraitSpec("threat_radar", 2, "cognition", TRAIT_FAMILIES_VI["cognition"], "Radar Cảnh Báo", "Tăng phản xạ né tránh kẻ săn mồi trong hang", ("HERB", "ALGA", "BIEN")),
    TraitSpec("memory_trace", 2, "cognition", TRAIT_FAMILIES_VI["cognition"], "Ký Ức Nguồn Ăn", "Tăng chỉ số trí tuệ IQ & độ chính xác tìm mồi", ("MYCO", "NECT", "BIOF")),
    TraitSpec("neural_plasticity", 2, "cognition", TRAIT_FAMILIES_VI["cognition"], "Khả Biến Thần Kinh", "Thúc đẩy đột biến chuỗi tư duy điều kiện IF_*", ("ALGA", "MYCO", "BIOF")),
    TraitSpec("biolum", 2, "cognition", TRAIT_FAMILIES_VI["cognition"], "Phát Quang Sinh Học", "Tăng cường nhận diện đồng loại trong hang tối", ("HANG", "BIEN", "MYCO")),
    TraitSpec("electro_sense", 2, "cognition", TRAIT_FAMILIES_VI["cognition"], "Cảm Biến Điện", "Phát hiện con mồi ngụy trang & xuyên bóng tối", ("BIEN", "CELL", "PRED")),
    # 7. Social, Cooperation & Reproduction (7)
    TraitSpec("kin_altruism", 2, "social", TRAIT_FAMILIES_VI["social"], "Vị Tha Đồng Loại", "Tăng hiệu quả chia năng lượng cứu đồng loại SHARE_KIN", ("RUNG", "HERB", "BIOF")),
    TraitSpec("flora_gardener", 2, "social", TRAIT_FAMILIES_VI["social"], "Làm Vườn Cộng Sinh", "Tăng năng suất chăm bón .flor/.myco qua TEND_FLORA", ("RUNG", "DAM", "NECT", "MYCO")),
    TraitSpec("brood_care", 2, "social", TRAIT_FAMILIES_VI["social"], "Chăm Sóc Ấu Trùng", "Tăng độ bền thế hệ con non khi phân bào", ("RUNG", "BIEN", "HERB")),
    TraitSpec("colony_sync", 2, "social", TRAIT_FAMILIES_VI["social"], "Đồng Bộ Bầy Đàn", "Giảm BMR khi sống tụ tập >=3 đồng loại cùng hang", ("RUNG", "HANG", "HERB")),
    TraitSpec("rapid_mitosis", 2, "social", TRAIT_FAMILIES_VI["social"], "Phân Bào Nhanh", "Thúc đẩy khả năng phục hồi quần thể ở mật độ thấp", ("NECT", "ALGA", "BIOF")),
    TraitSpec("seed_weaver", 2, "social", TRAIT_FAMILIES_VI["social"], "Dệt Bào Tử", "Dễ dàng kết bào tử .seed dự phòng khi khỏe mạnh", ("SPOR", "MYCO", "TUYET")),
    TraitSpec("pioneer_drive", 2, "social", TRAIT_FAMILIES_VI["social"], "Khát Vọng Tiên Phong", "Tăng sức sống khi khai phá hang mới & Vùng Đất Chết", ("HANG", "SAMAC", "INERT")),
    # 8. Epigenetics, Multicellularity & Chemical Grammar (10) # [ALIFE-V6-TRAITS]
    TraitSpec("epigenetic_memory", 2, "epigenetics", TRAIT_FAMILIES_VI["epigenetics"], "Ký Ức Biểu Sinh", "Ghi nhớ hang giàu thức ăn gần nhất để quay lại khi đói", ("MYCO", "NECT", "ALGA", "BIOF")),
    TraitSpec("colony_fusion", 2, "epigenetics", TRAIT_FAMILIES_VI["epigenetics"], "Liên Kết Đa Bào", "Khi >=2 đồng loại cùng hang: cộng giáp phòng thủ & giảm BMR", ("RUNG", "BIEN", "HANG", "HERB")),
    TraitSpec("signal_grammar", 2, "epigenetics", TRAIT_FAMILIES_VI["epigenetics"], "Ngôn Ngữ Hóa Học", "Giải mã tín hiệu mùi .pher_FOOD và cảnh báo .pher_WARN", ("RUNG", "DAM", "NECT", "MYCO")),
    TraitSpec("deep_excavator", 2, "epigenetics", TRAIT_FAMILIES_VI["epigenetics"], "Khai Quật Khoáng Sâu", "Lệnh DIG đập vỡ rác trơ/khoáng sâu giải phóng thức ăn", ("HANG", "SAMAC", "CRYS", "MINR")),
    TraitSpec("viral_phage_shield", 2, "epigenetics", TRAIT_FAMILIES_VI["epigenetics"], "Lá Chắn Thực Khuẩn", "Trung hòa & tiêu hủy thực khuẩn thể .virx khi tiếp xúc", ("DAM", "SPOR", "TOXN", "MYCO")),
    TraitSpec("optic_fovea", 2, "epigenetics", TRAIT_FAMILIES_VI["epigenetics"], "Điểm Vàng Thị Giác", "Tăng độ sắc bén săn tìm & hấp thụ khi thị giác >= 2", ("BIEN", "RUNG", "CELL", "ALGA")),
    TraitSpec("niche_pioneer", 2, "epigenetics", TRAIT_FAMILIES_VI["epigenetics"], "Thích Nghi Vùng Đệm", "Giảm BMR khi mở rộng vào các hang thưa (<45 tệp)", ("SAMAC", "TUYET", "HANG")),
    TraitSpec("trophic_plasticity", 2, "epigenetics", TRAIT_FAMILIES_VI["epigenetics"], "Linh Hoạt Dinh Dưỡng", "Chuyển đổi mượt giữa thức ăn, xác hữu cơ & khoáng không hao hụt", ("DAM", "DUNG", "INERT", "BIOF")),
    TraitSpec("symbiotic_pollen", 2, "epigenetics", TRAIT_FAMILIES_VI["epigenetics"], "Phát Tán Thực Vật", "Mang bào tử thực vật giúp .flor lan nhanh sang hang lân cận", ("RUNG", "NECT", "HERB", "BIEN")),
    TraitSpec("apex_metabolism", 2, "epigenetics", TRAIT_FAMILIES_VI["epigenetics"], "Trao Đổi Đỉnh Cao", "Giảm chi phí mệt mỏi AP ở bước hành động thứ 3–5", ("CELL", "PRED", "BIOF", "MINR")),
)

TRAIT_SPEC_MAP: dict[str, TraitSpec] = {s.key: s for s in TRAIT_SPECS}
TRAIT_LIMITS_64: dict[str, int] = {s.key: s.max_level for s in TRAIT_SPECS}
TRAIT_LIMITS_54: dict[str, int] = TRAIT_LIMITS_64


def get_trait_catalog_public() -> list[dict[str, Any]]:
    """Export complete 54-trait catalog for GodEye Studio Trait Atlas & Tooltips. # [ALIFE-V5-TRAITS]"""
    return [
        {
            "key": s.key,
            "max_level": s.max_level,
            "family": s.family,
            "family_vi": s.family_vi,
            "name_vi": s.name_vi,
            "desc_vi": s.desc_vi,
        }
        for s in TRAIT_SPECS
    ]


def pick_catalyst_trait(
    digest: list[str],
    rng: random.Random,
    diet_catalyst: str = "",
    folder_biome: str = "",
) -> str:
    """Select an evolvable trait from all 54 traits weighted by biome, diet & trophic niche. # [ALIFE-V5-TRAITS]"""
    exts = {d.lstrip(".") for d in digest}
    tags: set[str] = set()
    if folder_biome:
        tags.add(folder_biome.upper())
    if diet_catalyst:
        tags.add(diet_catalyst.upper())
    if "cell" in exts:
        tags.update(("CELL", "PRED"))
    elif "dung" in exts:
        tags.add("DUNG")
    elif any(x not in {"food", "cell", "dung", "pher", "virx", "flor", "seed", "myco", "vent"} for x in exts):
        tags.add("INERT")
    else:
        tags.add("HERB")

    # 30% pure open-ended exploration across all 54 traits; 70% ecologically catalyzed radiation
    if rng.random() < 0.30:
        return rng.choice(TRAIT_SPECS).key
    matched = [s.key for s in TRAIT_SPECS if tags.intersection(s.catalysts)]
    if matched:
        return rng.choice(matched)
    return rng.choice(TRAIT_SPECS).key


def compute_effective_bmr_adjustment(
    raw_bmr: int,
    *,
    traits: dict[str, Any],
    energy: int,
    season: str,
    biome: str,
    level: int,
    in_flora: bool,
    in_myco: bool,
    in_vent: bool,
    kin_here: int,
    folder_files: int = 50,
) -> tuple[int, int]:
    """Return (adjusted_raw_bmr, adjusted_clim_mult_override_or_0) using all metabolic/climate/epigenetic traits. # [ALIFE-V6-TRAITS]"""
    discount = 0
    if int(traits.get("photosym", 0)) >= 1 and in_flora:
        discount += 1
    if int(traits.get("myco_bond", 0)) >= 1 and in_myco:
        discount += 1
    if int(traits.get("vent_tap", 0)) >= 1 and in_vent:
        discount += 1
    if int(traits.get("burrow", 0)) >= 1 and level >= 3:
        discount += 1
    if int(traits.get("pressure_adapt", 0)) >= 1 and level >= 4:
        discount += 1
    if int(traits.get("aquatic_fin", 0)) >= 1 and biome in ("BIEN", "DAM"):
        discount += 1
    if int(traits.get("sand_scale", 0)) >= 1 and biome == "SAMAC":
        discount += 1
    if int(traits.get("canopy_grip", 0)) >= 1 and biome == "RUNG":
        discount += 1
    if int(traits.get("slow_metabolism", 0)) >= 1 and energy < 140:
        discount += 1
    if int(traits.get("hibernation", 0)) >= 1 and energy < 120 and season in ("WINTER", "DROUGHT"):
        discount += 1
    if int(traits.get("colony_sync", 0)) >= 1 and kin_here >= 3:
        discount += 1
    if int(traits.get("colony_fusion", 0)) >= 1 and kin_here >= 2:
        discount += 1
    if int(traits.get("niche_pioneer", 0)) >= 1 and folder_files < 45:
        discount += 1
    if int(traits.get("heat_resist", 0)) >= 1 and season == "DROUGHT":
        discount += 1
    # Micro-climate local pressure: extreme biomes tax unadapted generalists gently (+1 BMR -> allopatric speciation!)
    micro_tax = 0
    if biome == "TUYET" and int(traits.get("cold_resist", 0)) == 0 and int(traits.get("hibernation", 0)) == 0 and not in_vent:
        micro_tax = 1
    elif biome == "SAMAC" and int(traits.get("heat_resist", 0)) == 0 and int(traits.get("sand_scale", 0)) == 0 and int(traits.get("fat_reserve", 0)) == 0:
        micro_tax = 1
    elif level >= 4 and int(traits.get("pressure_adapt", 0)) == 0 and int(traits.get("burrow", 0)) == 0 and int(traits.get("deep_excavator", 0)) == 0:
        micro_tax = 1
    eff_raw = max(1, raw_bmr + micro_tax - min(2, discount))
    cold_shield = 1 if (season == "WINTER" and (int(traits.get("cold_resist", 0)) >= 1 or in_vent)) else 0
    return eff_raw, cold_shield


def compute_max_energy_cap(base_cap: int, traits: dict[str, Any]) -> int:
    """Allow calcification & fat_reserve traits to expand cellular energy storage. # [ALIFE-V5-TRAITS]"""
    bonus = int(traits.get("calcification", 0)) * 200 + int(traits.get("fat_reserve", 0)) * 250
    return int(base_cap) + min(900, bonus)
