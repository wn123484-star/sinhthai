"""1,024-Allele Scientific Biological Catalog (32 Domains x 32 Traits), 24 Epistasis Synergies & O(k) Engine. # [ALIFE-V8-GENOME]"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Any

from entities.traits_v8_data import (
    GENE_SYNERGIES,
    V8_EXPAND_EXISTING_16,
    V8_NEW_FAMILIES_VI,
    _V8_NEW_DOMAIN_RAW,
)

METABOLIC_PATHWAYS: tuple[str, ...] = (
    "GLYCOLYSIS",
    "CHEMO_OXIDATIVE",
    "PHOTO_MIXOTROPH",
    "FERMENT_SAPRO",
    "LITHOTROPH",
    "SYMBIO_FLUX",
)
METABOLIC_PATHWAY_VI: dict[str, str] = {
    "GLYCOLYSIS": "Đường phân hiếu khí (Glycolysis)",
    "CHEMO_OXIDATIVE": "Oxy hóa sinh năng (Chemo-Oxidative)",
    "PHOTO_MIXOTROPH": "Quang dưỡng hỗn hợp (Photo-Mixotroph)",
    "FERMENT_SAPRO": "Lên men hoại sinh (Ferment-Sapro)",
    "LITHOTROPH": "Hóa dưỡng khoáng (Lithotroph)",
    "SYMBIO_FLUX": "Cộng sinh dòng chảy (Symbio-Flux)",
}
REGULATORY_CONDITIONS: tuple[str, ...] = ("WINTER", "DROUGHT", "ECOTONE", "DEEP", "LOW_E", "CROWDED")
REGULATORY_RESPONSES: tuple[str, ...] = ("bmr_save", "defense_amp", "forage_amp", "immune_amp", "corridor_amp")


@dataclass(frozen=True, slots=True)
class TraitSpec:
    key: str
    max_level: int
    family: str
    family_vi: str
    name_vi: str
    desc_vi: str
    effect: str
    catalysts: tuple[str, ...] = ()


@dataclass(slots=True)
class TraitEffectProfile:
    """Aggregated pure-integer mechanical modifiers computed once per organism in O(k). # [ALIFE-V7-TRAITS]"""

    armor: int = 0
    spines: int = 0
    evasion: int = 0
    ferocity: int = 0
    armor_pierce: int = 0
    pincer: int = 0
    ambush: int = 0
    pack_hunt: int = 0
    toxin_power: int = 0
    antitoxin: int = 0
    detox: int = 0
    vir_shield: int = 0
    thick_mem: int = 0
    acid_resist: int = 0
    regen: int = 0
    energy_cap_bonus: int = 0
    digest_food: int = 0
    digest_cell: int = 0
    digest_dung: int = 0
    digest_mineral: int = 0
    omni_flex: int = 0
    vision_all: int = 0
    vision_deep: int = 0
    electro_sense: int = 0
    iq_bonus: int = 0
    neural_plast: int = 0
    dna_repair: int = 0
    epigenetic_mem: int = 0
    pher_amp: int = 0
    signal_gram: int = 0
    dig_bonus: int = 0
    kin_altruism: int = 0
    flora_garden: int = 0
    colony_sync: int = 0
    colony_fusion: int = 0
    seed_weaver: int = 0
    apex_meta: int = 0
    bmr_flora: int = 0
    bmr_myco: int = 0
    bmr_vent: int = 0
    bmr_deep: int = 0
    bmr_water: int = 0
    bmr_desert: int = 0
    bmr_forest: int = 0
    bmr_cold: int = 0
    bmr_heat: int = 0
    bmr_low_e: int = 0
    bmr_sparse: int = 0
    cold_shield: int = 0
    corridor_affinity: int = 0
    hgt_affinity: int = 0
    plasmid_yield: int = 0
    epigenetic_adapt: int = 0
    bmr_ecotone: int = 0
    synergy_count: int = 0
    domain_diversity: int = 0
    active_synergies: tuple[str, ...] = ()


TRAIT_FAMILIES_VI: dict[str, str] = {
    "defense": "🛡️ Cấu Trúc Vỏ & Giáp",
    "predation": "⚔️ Vũ Khí & Săn Mồi",
    "sensory": "👁️ Giác Quan & Định Vị",
    "cognition": "🧠 Thần Kinh & Trí Tuệ",
    "digestion": "⚗️ Tiêu Hóa & Enzyme",
    "energetics": "⚡ Năng Lượng & Dự Trữ",
    "immunity": "🧪 Miễn Dịch & Sinh Hóa",
    "toxins": "☢️ Độc Tố & Ngụy Trang",
    "climate": "❄️ Nhiệt & Khí Hậu",
    "aquatic": "🌊 Thủy Sinh & Áp Suất",
    "geology": "⛰️ Địa Chất & Đào Hầm",
    "symbiosis": "🌿 Cộng Sinh Thực Vật & Nấm",
    "social": "🤝 Xã Hội & Bầy Đàn",
    "epigenetics": "🧬 Biểu Sinh & Đa Bào",
    "reproduction": "🥚 Sinh Sản & Bào Tử",
    "communication": "📡 Giao Tiếp & Văn Hóa",
    **V8_NEW_FAMILIES_VI,
}

# Compact data-driven definitions: 16 domains x 20 real biological traits = 320 traits! # [ALIFE-V7-TRAITS]
# Tuple format: (key, max_lvl, name_vi, desc_vi, effect_code, catalysts)
_DOMAIN_RAW: dict[str, tuple[tuple[str, int, str, str, str, tuple[str, ...]], ...]] = {
    "defense": (
        ("armor", 3, "Giáp Kitin", "Giảm đòn tấn công thành vết thương nhẹ", "armor", ("CRYS", "BONE", "HANG")),
        ("spines", 3, "Gai Phòng Vệ", "Phản sát thương ngược lại kẻ săn mồi", "spines", ("SAMAC", "CRYS", "HERB")),
        ("thick_membrane", 2, "Màng Kép", "Giảm nguy cơ và thời lượng nhiễm virus .virx", "thick_mem", ("DAM", "BIEN", "TUYET")),
        ("regeneration", 2, "Tái Tạo Mô", "Giảm hao tổn năng lượng khi bị cắn sượt", "regen", ("RUNG", "DAM", "NECT")),
        ("bio_shield", 2, "Khiên Sinh Học", "Tăng sức chống chịu giáp trước vết cắn mạnh", "armor", ("HANG", "CRYS", "MINR")),
        ("calcification", 2, "Vôi Hóa Vỏ", "Tăng trần dự trữ năng lượng & độ cứng tế bào", "energy_cap", ("BIEN", "BONE", "CRYS")),
        ("silica_hull", 2, "Vỏ Silic", "Khung vỏ khoáng chống xuyên giáp", "armor", ("SAMAC", "CRYS", "MINR")),
        ("nacre_layer", 2, "Lớp Xà Cừ", "Hấp thụ lực va đập từ hàm nghiền", "armor", ("BIEN", "BONE")),
        ("keratin_scales", 2, "Vảy Sừng", "Giảm tổn thương sượt và chống mài mòn", "regen", ("SAMAC", "RUNG")),
        ("barbed_cilia", 2, "Tiêm Mao Gai", "Phản đòn gai nhỏ khi kẻ săn áp sát", "spines", ("BIEN", "DAM")),
        ("gel_cushion", 2, "Đệm Gel Đàn Hồi", "Phân tán lực cắn và tăng né tránh", "evasion", ("BIEN", "DAM")),
        ("ossein_frame", 2, "Khung Xương Hữu Cơ", "Gia cố cấu trúc thành tế bào sâu", "armor", ("BONE", "HANG")),
        ("quill_burst", 2, "Lông Nhím Phản Kích", "Phóng gai phòng thủ gây mất năng lượng kẻ săn", "spines", ("RUNG", "SAMAC")),
        ("elastic_pellicle", 2, "Màng Đàn Hồi", "Giúp trượt thoát khi bị ngoạm", "evasion", ("BIEN", "ALGA")),
        ("mineral_crust", 2, "Lớp Kết Tủa Khoáng", "Kết hợp giáp khoáng và mở rộng dự trữ", "energy_cap", ("HANG", "MINR")),
        ("scar_hardening", 2, "Sẹo Hóa Bảo Vệ", "Khôi phục nhanh năng lượng sau va chạm", "regen", ("CELL", "HANG")),
        ("ribbed_carapace", 2, "Mai Gân Nổi", "Chống đòn nghiền hàm từ thú săn đỉnh", "armor", ("CRYS", "BIEN")),
        ("thorn_crown", 2, "Vòng Gai Đỉnh", "Phòng vệ chủ động chống tấn công trực diện", "spines", ("HERB", "SAMAC")),
        ("shock_absorb", 2, "Vách Hấp Thụ Xung", "Giảm sát thương thương tích do va đập", "regen", ("HANG", "TUYET")),
        ("crystalline_wall", 2, "Thành Tinh Thể", "Gia tăng lớp giáp và chống axit ăn mòn", "acid_resist", ("CRYS", "MINR")),
    ),
    "predation": (
        ("ferocity", 3, "Nanh Săn", "Xuyên giáp mục tiêu và tăng đồng hóa thịt", "ferocity", ("CELL", "PRED")),
        ("venom_gland", 3, "Tuyến Nọc Độc", "Làm suy yếu con mồi có giáp khi giao tranh", "armor_pierce", ("CELL", "TOXN", "DAM")),
        ("ambush", 2, "Phục Kích", "Tăng sức xuyên giáp khi săn trong hang sâu L3–L5", "ambush", ("CELL", "HANG", "PRED")),
        ("pack_hunt", 3, "Săn Bầy Đàn", "Tăng sức tấn công khi có >=2 đồng loại cùng hang", "pack_hunt", ("CELL", "PRED")),
        ("jaw_crush", 2, "Hàm Nghiền", "Phá giáp nặng và trích xuất tốt hơn từ mồi cứng", "ferocity", ("CELL", "BONE", "CRYS")),
        ("acid_spit", 2, "Dịch Axit", "Bào mòn lớp giáp và khiên sinh học con mồi", "armor_pierce", ("CELL", "TOXN", "SAMAC")),
        ("pincer", 2, "Càng Kẹp", "Giảm khả năng trốn thoát của con mồi trong bụi .flor", "pincer", ("CELL", "BIEN", "RUNG")),
        ("bloodlust", 2, "Hưng Phấn Săn", "Tăng hiệu suất chuyển hóa năng lượng khi hạ mồi", "digest_cell", ("CELL", "PRED")),
        ("harpoon_lash", 2, "Roi Lao Móc", "Bắt giữ con mồi có độ né tránh cao", "pincer", ("CELL", "BIEN")),
        ("serrated_mandible", 2, "Hàm Răng Cưa", "Tăng khả năng xé nát vỏ giáp dày", "ferocity", ("CELL", "PRED")),
        ("stalker_stride", 2, "Bước Rình Rập", "Tăng sức tập kích tại hang sâu L3–L5", "ambush", ("CELL", "HANG")),
        ("razor_tentacle", 2, "Xúc Tu Sắc", "Xuyên thủng khiên sinh học và màng kép", "armor_pierce", ("CELL", "DAM")),
        ("bone_breaker", 2, "Hàm Bẻ Xương", "Khai thác triệt để năng lượng từ mồi có giáp", "digest_cell", ("CELL", "BONE")),
        ("frenzy_bite", 2, "Cắn Cuồng Nộ", "Tăng mạnh uy lực săn đuổi đơn lẻ", "ferocity", ("CELL", "PRED")),
        ("electro_strike", 2, "Xung Điện Tấn Công", "Xuyên phòng ngự điện sinh học con mồi", "armor_pierce", ("CELL", "BIEN")),
        ("trap_snare", 2, "Lưới Bẫy Săn", "Cản bước con mồi trốn vào bụi thực vật", "pincer", ("CELL", "RUNG")),
        ("wolf_coordination", 2, "Hợp Vây Bầy", "Cộng hưởng tấn công cùng bầy đàn", "pack_hunt", ("CELL", "TUYET")),
        ("siphon_fang", 2, "Nanh Hút Dịch", "Hấp thụ nhanh năng lượng từ tế bào bị hạ", "digest_cell", ("CELL", "DAM")),
        ("shadow_lunge", 2, "Lao Trong Bóng Tối", "Tăng sát thương bất ngờ trong địa đạo sâu", "ambush", ("CELL", "HANG")),
        ("chitin_drill", 2, "Mũi Khoan Vỏ", "Khoan xuyên lớp giáp kitin dày đặc", "armor_pierce", ("CELL", "CRYS")),
    ),
    "sensory": (
        ("keen_sense", 2, "Khứu Giác Bén", "Định vị chính xác mục tiêu giàu năng lượng nhất", "vision_all", ("ALGA", "NECT", "CELL")),
        ("echolocation", 2, "Định Vị Hang Sâu", "Mở rộng +1 tầm quan sát trong hang L2–L5", "vision_deep", ("HANG", "CRYS", "MINR")),
        ("threat_radar", 2, "Radar Cảnh Báo", "Tăng phản xạ né tránh kẻ săn mồi trong hang", "evasion", ("HERB", "ALGA", "BIEN")),
        ("electro_sense", 2, "Cảm Biến Điện", "Phát hiện con mồi ngụy trang & xuyên bóng tối", "electro_sense", ("BIEN", "CELL", "PRED")),
        ("optic_fovea", 2, "Điểm Vàng Thị Giác", "Tăng độ sắc bén săn tìm & hấp thụ khi thị giác >= 2", "vision_all", ("BIEN", "RUNG", "CELL")),
        ("compound_eye", 2, "Mắt Kép Rộng", "Mở rộng góc quét phát hiện nguy hiểm sớm", "evasion", ("RUNG", "HERB")),
        ("infrared_pit", 2, "Hố Cảm Nhiệt", "Phát hiện mồi ấm trong hang sâu lạnh lẽo", "vision_deep", ("HANG", "TUYET", "CELL")),
        ("lateral_line", 2, "Đường Bên Thủy Lực", "Cảm nhận rung động di chuyển trong nước/đầm", "electro_sense", ("BIEN", "DAM")),
        ("magneto_compass", 2, "La Bàn Từ Trường", "Định hướng di cư chính xác giữa các tầng L1–L5", "vision_deep", ("HANG", "BIEN")),
        ("chemo_antenna", 2, "Râu Hóa Cảm", "Đánh hơi nguồn .food và .dung từ xa", "digest_food", ("RUNG", "DAM", "DUNG")),
        ("uv_retina", 2, "Võng Mạc Cực Tím", "Phát hiện lớp ngụy trang quang học của mồi", "electro_sense", ("SAMAC", "BIEN")),
        ("seismic_hairs", 2, "Lông Cảm Địa Chấn", "Nhận biết bước chân săn mồi qua vách hang", "evasion", ("HANG", "SAMAC")),
        ("polarization_eye", 2, "Mắt Phân Cực", "Tăng hiệu suất săn mồi trong môi trường đại dương", "vision_all", ("BIEN", "ALGA")),
        ("pheromone_radar", 2, "Ăng-ten Mùi Xa", "Đọc nhanh mật độ mùi ở các hang lân cận", "pher_amp", ("RUNG", "DAM")),
        ("bio_sonar", 2, "Sóng Âm Sinh Học", "Quét hang sâu không cần ánh sáng", "vision_deep", ("HANG", "BIEN")),
        ("thermal_vision", 2, "Thị Giác Nhiệt", "Tìm nhanh mạch suối khoáng .vent và sinh vật", "bmr_vent", ("HANG", "TUYET")),
        ("prey_lock", 2, "Khóa Mục Tiêu", "Giảm hụt đòn khi mồi cố chạy trốn", "pincer", ("CELL", "PRED")),
        ("nutrient_scanner", 2, "Cảm Biến Dưỡng Chất", "Tối ưu chọn nguồn thức ăn giàu năng lượng", "digest_food", ("HERB", "NECT")),
        ("micro_vibe_sensor", 2, "Cảm Biến Vi Rung", "Cảnh báo sớm virus & thú săn đang tiếp cận", "evasion", ("DAM", "RUNG")),
        ("deep_optic", 2, "Thị Giác Ánh Yếu", "Tăng khả năng định vị ở tầng L3–L5", "vision_deep", ("HANG", "MINR")),
    ),
    "cognition": (
        ("memory_trace", 2, "Ký Ức Nguồn Ăn", "Tăng chỉ số trí tuệ IQ & nhớ hang giàu thức ăn", "epigenetic_mem", ("MYCO", "NECT", "BIOF")),
        ("neural_plasticity", 2, "Khả Biến Thần Kinh", "Thúc đẩy đột biến chuỗi tư duy điều kiện IF_*", "neural_plast", ("ALGA", "MYCO", "BIOF")),
        ("synaptic_boost", 2, "Tăng Tốc Khớp Thần Kinh", "Nâng cao chỉ số IQ nhận thức tổng thể", "iq_bonus", ("BIOF", "ALGA", "NECT")),
        ("working_memory", 2, "Trí Nhớ Làm Việc", "Ghi nhớ vị trí hang giàu dưỡng chất hiệu quả hơn", "epigenetic_mem", ("RUNG", "MYCO")),
        ("pattern_logic", 2, "Logic Nhận Mẫu", "Tăng độ chuẩn xác các nhánh điều kiện IF_*", "iq_bonus", ("BIOF", "CELL")),
        ("tactical_flee", 2, "Chiến Thuật Thoát Hiểm", "Cải thiện phản xạ né tránh kẻ săn mồi", "evasion", ("HERB", "RUNG")),
        ("hunter_calculus", 2, "Tính Toán Săn Đuổi", "Tăng uy lực săn mồi dựa trên trí tuệ", "ferocity", ("CELL", "PRED")),
        ("forage_planner", 2, "Lập Kế Hoạch Kiếm Ăn", "Tối ưu hóa hiệu suất thu nạp năng lượng", "digest_food", ("HERB", "NECT")),
        ("myelin_sheath", 2, "Bao Myelin Dẫn Truyền", "Tăng chỉ số IQ và độ ổn định hành vi", "iq_bonus", ("ALGA", "BIEN")),
        ("risk_assessment", 2, "Đánh Giá Rủi Ro", "Giảm rủi ro va phải độc tố và bẫy săn", "detox", ("HERB", "PRED")),
        ("spatial_map", 2, "Bản Đồ Không Gian", "Ghi nhớ cấu trúc cây hang L1–L5", "epigenetic_mem", ("HANG", "MYCO")),
        ("conditional_reflex", 2, "Phản Xạ Có Điều Kiện", "Thúc đẩy phát sinh motif IF_* thông minh", "neural_plast", ("BIOF", "RUNG")),
        ("cognitive_flex", 2, "Linh Hoạt Nhận Thức", "Tăng IQ và hỗ trợ chuyển đổi chế độ ăn", "iq_bonus", ("OMNI", "BIOF")),
        ("curiosity_drive", 2, "Bản Năng Tò Mò", "Thúc đẩy khám phá hang thưa mới mở", "bmr_sparse", ("HANG", "SAMAC")),
        ("predator_model", 2, "Mô Hình Hóa Thú Săn", "Dự đoán hướng di chuyển kẻ săn để né đòn", "evasion", ("HERB", "BIEN")),
        ("energy_budgeting", 2, "Hoạch Định Năng Lượng", "Giảm tiêu hao BMR khi trữ lượng thấp", "bmr_low_e", ("SAMAC", "TUYET")),
        ("tool_dig_logic", 2, "Tư Duy Khai Khoáng", "Tối ưu khai thác khoáng ẩn qua lệnh DIG", "dig_bonus", ("HANG", "CRYS")),
        ("social_cognition", 2, "Nhận Thức Xã Hội", "Tăng hiệu quả phối hợp và cứu viện đồng loại", "kin_altruism", ("RUNG", "HERB")),
        ("adaptive_learning", 2, "Học Tập Thích Nghi", "Củng cố khả biến thần kinh qua nhiều thế hệ", "neural_plast", ("NECT", "MYCO")),
        ("cortical_fold", 2, "Nếp Nhăn Thần Kinh", "Đẩy mạnh trần chỉ số trí tuệ IQ tối đa", "iq_bonus", ("BIOF", "MINR")),
    ),
    "digestion": (
        ("chemosynthesis", 3, "Hóa Tổng Hợp", "Tăng mạnh hiệu suất tiêu hóa .dung & cơ chất khoáng", "digest_dung", ("DUNG", "INERT", "MINR")),
        ("enzyme_flex", 3, "Đa Enzyme", "Giảm phạt pha loãng enzyme, mở khóa ăn tạp tự do", "omni_flex", ("BIOF", "MYCO", "DUNG")),
        ("mineral_digest", 3, "Tiêu Hóa Khoáng", "Trích xuất tối ưu từ .crys, .bone, .dfhd, .toxn", "digest_mineral", ("CRYS", "BONE", "INERT")),
        ("trophic_plasticity", 2, "Linh Hoạt Dinh Dưỡng", "Chuyển đổi mượt giữa thức ăn, xác & khoáng", "omni_flex", ("DAM", "DUNG", "INERT")),
        ("cellulase_gut", 2, "Enzyme Xenlulozơ", "Tăng hấp thụ năng lượng từ thức ăn thực vật .food", "digest_food", ("RUNG", "HERB", "NECT")),
        ("protease_surge", 2, "Men Phân Giải Đạm", "Tăng chiết xuất năng lượng khi săn tế bào khác", "digest_cell", ("CELL", "PRED")),
        ("chitinase_acid", 2, "Men Hòa Tan Kitin", "Tiêu hóa tốt vỏ cứng và xương trơ .bone", "digest_mineral", ("BONE", "CRYS", "INERT")),
        ("sapro_enzyme", 2, "Men Hoại Sinh", "Tối ưu hóa hấp thụ từ chất phân rã .dung", "digest_dung", ("DUNG", "DAM", "MYCO")),
        ("litho_extract", 2, "Chiết Xuất Thạch Khoáng", "Hấp thu năng lượng bị khóa trong tinh thể .crys", "digest_mineral", ("CRYS", "MINR", "HANG")),
        ("nectar_absorber", 2, "Vòi Hút Mật Hoa", "Tăng mạnh đồng hóa tinh thể .food_nect & .food_alga", "digest_food", ("NECT", "ALGA", "RUNG")),
        ("gut_flora_sym", 2, "Hệ Vi Sinh Đường Ruột", "Giảm tổn thất pha loãng enzyme ở loài ăn tạp", "omni_flex", ("BIOF", "RUNG", "DAM")),
        ("bile_catalyst", 2, "Xúc Tác Dịch Mật", "Tăng hiệu suất tiêu hóa chất thải giàu độc", "digest_dung", ("DUNG", "TOXN")),
        ("acid_stomach", 2, "Dạ Dày Axit Mạnh", "Phân rã nhanh con mồi và trung hòa độc tố nhẹ", "digest_cell", ("CELL", "TOXN")),
        ("mineral_chelate", 2, "Càng Gắp Khoáng", "Tăng hiệu suất lọc cơ chất tại Vùng Đất Chết", "digest_mineral", ("INERT", "DFHD")),
        ("spore_digester", 2, "Men Tiêu Bào Tử", "Hấp thụ tối đa nguồn .food_spor & .food_myco", "digest_food", ("SPOR", "MYCO")),
        ("dual_stomach", 2, "Dạ Dày Kép", "Mở khóa ăn đa dạng không mất hiệu suất", "omni_flex", ("HERB", "DUNG", "INERT")),
        ("sulfur_oxidizer", 2, "Oxy Hóa Lưu Huỳnh", "Khai thác năng lượng hóa học quanh .vent", "bmr_vent", ("MINR", "HANG")),
        ("detritus_filter", 2, "Màng Lọc Mùn Bã", "Tăng thu hoạch năng lượng từ .dung và rác trơ", "digest_dung", ("DUNG", "BIEN", "DAM")),
        ("toxin_recycler", 2, "Tái Chế Độc Chất", "Biến .toxn thành nguồn năng lượng sạch", "digest_mineral", ("TOXN", "INERT")),
        ("hyper_absorption", 2, "Siêu Hấp Thụ Ruột", "Đẩy cao hiệu suất chuyển hóa thức ăn cơ bản", "digest_food", ("HERB", "BIOF")),
    ),
    "energetics": (
        ("fat_reserve", 2, "Mô Mỡ Dự Trữ", "Mở rộng dung lượng tích trữ năng lượng +250/cấp", "energy_cap", ("TUYET", "SAMAC", "BIOF")),
        ("slow_metabolism", 2, "Chuyển Hóa Chậm", "Tự hạ BMR khi năng lượng cơ thể xuống dưới 140", "bmr_low_e", ("SAMAC", "TUYET", "HANG")),
        ("apex_metabolism", 2, "Trao Đổi Đỉnh Cao", "Tăng hiệu suất đồng hóa cho sinh vật tốc độ cao (AP>=4)", "apex_meta", ("CELL", "PRED", "BIOF")),
        ("glycogen_tank", 2, "Kho Glycogen", "Tăng trần dự trữ năng lượng tế bào", "energy_cap", ("RUNG", "HERB")),
        ("atp_recycler", 2, "Tái Chế ATP", "Tiết kiệm tiêu hao BMR khi năng lượng thấp", "bmr_low_e", ("HANG", "MYCO")),
        ("lipid_droplet", 2, "Giọt Dầu Năng Lượng", "Dự trữ năng lượng vượt qua mùa hạn/đông dài", "energy_cap", ("BIEN", "TUYET")),
        ("starvation_brake", 2, "Phanh Đói Sinh Học", "Giảm mạnh BMR khi cơ thể cận kề cạn kiệt", "bmr_low_e", ("SAMAC", "DROUGHT")),
        ("mito_overdrive", 2, "Ti Thể Tăng Áp", "Hỗ trợ hiệu suất cao cho sinh vật hoạt động mạnh", "apex_meta", ("CELL", "ALGA")),
        ("energy_capacitor", 2, "Tụ Năng Sinh Học", "Mở rộng giới hạn tích lũy năng lượng tối đa", "energy_cap", ("MINR", "CRYS")),
        ("basal_thrift", 2, "Tiết Kiệm Nền", "Hạ chi phí duy trì sinh học trong hang thưa", "bmr_sparse", ("SAMAC", "HANG")),
        ("ketone_switch", 2, "Chuyển Hóa Ketone", "Duy trì sống sót lâu hơn trong tình trạng đói", "bmr_low_e", ("TUYET", "SAMAC")),
        ("anaerobic_burst", 2, "Bùng Nổ Kỵ Khí", "Hỗ trợ năng lượng cho sinh vật tốc độ AP cao", "apex_meta", ("DAM", "CELL")),
        ("vacuole_vault", 2, "Không Bào Kho Chứa", "Lưu trữ lượng năng lượng dư thừa lớn", "energy_cap", ("RUNG", "HERB")),
        ("low_idle_burn", 2, "Đốt Nền Thấp", "Tối ưu hóa tồn tại khi nguồn thức ăn khan hiếm", "bmr_low_e", ("HANG", "TUYET")),
        ("thermal_capacitor", 2, "Tích Nhiệt Năng", "Dự trữ năng lượng ổn định quanh nguồn nhiệt", "energy_cap", ("HANG", "MINR")),
        ("stamina_core", 2, "Nhân Bền Bỉ", "Giúp sinh vật AP>=4 hấp thu năng lượng tốt hơn", "apex_meta", ("PRED", "BIEN")),
        ("famine_shield", 2, "Lá Chắn Nạn Đói", "Giảm gánh nặng chuyển hóa khi năng lượng thấp", "bmr_low_e", ("SAMAC", "HERB")),
        ("starch_granule", 2, "Hạt Tinh Bột", "Tăng sức chứa năng lượng ở nhóm ăn cỏ", "energy_cap", ("RUNG", "NECT")),
        ("efficiency_loop", 2, "Vòng Lặp Hiệu Suất", "Tối ưu hóa chiết xuất dưỡng chất tự nhiên", "digest_food", ("HERB", "ALGA")),
        ("turbo_cell_engine", 2, "Động Cơ Tế Bào", "Khuếch đại hiệu suất tiêu hóa khi AP>=4", "apex_meta", ("CELL", "BIOF")),
    ),
    "immunity": (
        ("antitoxin", 3, "Kháng Độc Tố", "Hóa giải độc tính toxic_hash của con mồi", "antitoxin", ("TOXN", "TOX", "CELL")),
        ("vir_immunity", 3, "Miễn Dịch Virus", "Chặn hoặc rút ngắn thời gian nhiễm .virx", "vir_shield", ("DAM", "SPOR", "MYCO")),
        ("acid_resist", 2, "Kháng Axit", "Vô hiệu hóa đòn dịch axit của kẻ săn mồi", "acid_resist", ("SAMAC", "CRYS", "MINR")),
        ("detox_liver", 2, "Gan Giải Độc", "Giảm một nửa sát thương độc tố nhận vào", "detox", ("DUNG", "TOXN", "MYCO")),
        ("mutagen_repair", 2, "Sửa Chữa DNA", "Giảm đột biến phá vỡ bộ gen đã thích nghi tốt", "dna_repair", ("BIOF", "NECT", "ALGA")),
        ("viral_phage_shield", 2, "Lá Chắn Thực Khuẩn", "Trung hòa & tiêu hủy thực khuẩn thể .virx", "vir_shield", ("DAM", "SPOR", "TOXN")),
        ("crispr_memory", 2, "Ký Ức Miễn Dịch CRISPR", "Vô hiệu hóa .virx ngay lần tiếp xúc đầu", "vir_shield", ("DAM", "BIOF")),
        ("mucus_coat", 2, "Lớp Nhầy Kháng Khuẩn", "Giảm thời lượng nhiễm bệnh và chống axit", "thick_mem", ("DAM", "BIEN")),
        ("enzyme_antidote", 2, "Men Trung Hòa Độc", "Tăng khả năng săn mồi mang toxic_hash", "antitoxin", ("CELL", "TOX")),
        ("alkaline_buffer", 2, "Đệm Kiềm Chống Axit", "Vô hiệu hóa dịch axit ăn mòn giáp", "acid_resist", ("BIEN", "BONE")),
        ("telomere_guard", 2, "Bảo Vệ Telomere", "Giữ nguyên vẹn bộ gen ưu tú qua nhiều thế hệ", "dna_repair", ("BIOF", "MYCO")),
        ("liver_filter", 2, "Bộ Lọc Độc Tố", "Giảm mạnh thiệt hại khi tiêu hóa mồi có độc", "detox", ("DUNG", "TOXN")),
        ("interferon_pulse", 2, "Xung Interferon", "Đẩy nhanh quá trình đào thải virus .virx", "vir_shield", ("RUNG", "DAM")),
        ("alkaloid_shield", 2, "Kháng Ancaloit", "Hóa giải độc thực vật và độc phòng thủ", "antitoxin", ("RUNG", "TOX")),
        ("proofread_poly", 2, "Polymerase Hiệu Đính", "Hạn chế đột biến lỗi làm hỏng chuỗi brain", "dna_repair", ("ALGA", "NECT")),
        ("cytokine_surge", 2, "Đáp Ứng Miễn Dịch", "Giảm tác hại khi nhiễm thực khuẩn thể", "thick_mem", ("DAM", "HERB")),
        ("venom_tolerance", 2, "Dung Nạp Nọc Độc", "Giảm tổn thương khi bị cắn bởi loài có nọc", "detox", ("HERB", "SAMAC")),
        ("acid_neutralizer", 2, "Trung Hòa Axit Sâu", "Bảo vệ thành tế bào trong hang khoáng axit", "acid_resist", ("HANG", "MINR")),
        ("phage_lysin", 2, "Enzyme Diệt Virus", "Phá hủy vỏ lục giác của thực khuẩn thể .virx", "vir_shield", ("DAM", "MYCO")),
        ("toxin_immunity", 2, "Miễn Nhiễm Độc Sâu", "Kháng hoàn toàn đòn độc tố cấp cao", "antitoxin", ("CELL", "TOXN")),
    ),
    "toxins": (
        ("toxin_synthesis", 2, "Tổng Hợp Độc", "Tăng mạnh uy lực phòng vệ của toxic_hash", "toxin_power", ("TOXN", "TOX", "DAM")),
        ("camouflage", 3, "Ngụy Trang", "Giảm tỷ lệ bị thú săn phát hiện", "evasion", ("RUNG", "BIEN", "HERB")),
        ("neurotoxin_sac", 2, "Túi Độc Thần Kinh", "Gây phạt năng lượng nặng lên kẻ dám cắn", "toxin_power", ("DAM", "TOX", "BIEN")),
        ("chromatophore", 2, "Tế Bào Sắc Tố", "Đổi màu hòa lẫn sinh cảnh để né thú săn", "evasion", ("BIEN", "RUNG")),
        ("ink_cloud", 2, "Phun Mực Ẩn Thân", "Tăng xác suất thoát thân khi bị rượt đuổi", "evasion", ("BIEN", "DAM")),
        ("cytotoxin_skin", 2, "Da Độc Tế Bào", "Khuếch đại sát thương độc tố phòng vệ", "toxin_power", ("TOXN", "DAM")),
        ("aposematic_glow", 2, "Phát Quang Cảnh Báo", "Phối hợp màu sắc và độc tố răn đe kẻ săn", "toxin_power", ("HANG", "TOX")),
        ("mimicry_coat", 2, "Ngụy Trang Bắt Chước", "Giả dạng loài độc để đánh lừa thú săn", "evasion", ("RUNG", "HERB")),
        ("venom_mist", 2, "Sương Độc Tự Vệ", "Tăng tổn thất cho kẻ tấn công thiếu kháng độc", "toxin_power", ("DAM", "SPOR")),
        ("stealth_membrane", 2, "Màng Tàng Hình", "Giảm dấu vết nhiệt và điện trước thú săn", "evasion", ("HANG", "BIEN")),
        ("bitter_alkaloid", 2, "Vị Đắng Phòng Thủ", "Khiến kẻ săn không có kháng độc phải nhả mồi", "toxin_power", ("RUNG", "HERB")),
        ("sand_cloak", 2, "Áo Choàng Cát", "Ẩn mình trong môi trường Sa mạc trống trải", "evasion", ("SAMAC", "CRYS")),
        ("snow_camo", 2, "Ngụy Trang Tuyết", "Hòa lẫn nền băng tuyết giảm bị phát hiện", "evasion", ("TUYET", "SPOR")),
        ("acid_mucus", 2, "Nhầy Axit Phòng Vệ", "Phản đòn axit nhẹ khi bị săn đuổi", "spines", ("DAM", "TOXN")),
        ("poison_barb", 2, "Ngạnh Độc Phản Đòn", "Kết hợp gai phòng thủ và độc tố", "spines", ("BIEN", "TOX")),
        ("decoy_scent", 2, "Mùi Đánh Lạc Hướng", "Gây nhiễu khứu giác của kẻ săn mồi", "evasion", ("RUNG", "DAM")),
        ("heavy_metal_bio", 2, "Tích Tụ Kim Loại Độc", "Tăng độ độc phòng vệ từ khoáng chất môi trường", "toxin_power", ("MINR", "TOXN")),
        ("ghost_translucence", 2, "Thân Trong Suốt", "Cực khó bị phát hiện trong đại dương & hang sâu", "evasion", ("BIEN", "HANG")),
        ("caustic_blood", 2, "Huyết Dịch Ăn Mòn", "Trả đũa mạnh kẻ ăn thịt thiếu kháng độc", "toxin_power", ("SAMAC", "TOX")),
        ("phantom_shift", 2, "Biến Ảo Di Chuyển", "Tăng khả năng né đòn đột kích", "evasion", ("HERB", "ALGA")),
    ),
    "climate": (
        ("cold_resist", 2, "Chịu Lạnh", "Triệt tiêu hệ số phạt BMR khắc nghiệt Mùa Đông", "cold_shield", ("TUYET", "SPOR")),
        ("heat_resist", 2, "Chịu Hạn Hán", "Giảm tiêu hao BMR trong mùa Hạn Hán & Sa mạc", "bmr_heat", ("SAMAC", "CRYS")),
        ("sand_scale", 2, "Vảy Sa Mạc", "Giảm BMR khi cư trú trong vùng Sa Mạc", "bmr_desert", ("SAMAC", "CRYS")),
        ("canopy_grip", 2, "Bám Tán Rừng", "Giảm BMR khi sống tại sinh cảnh Rừng Rậm", "bmr_forest", ("RUNG", "NECT")),
        ("hibernation", 2, "Ngủ Đông Sinh Học", "Tự hạ BMR sâu khi đói trong Mùa Đông/Hạn Hán", "bmr_low_e", ("TUYET", "SAMAC")),
        ("antifreeze_pro", 2, "Protein Chống Đông", "Bảo vệ màng tế bào trước giá rét Băng Tuyết", "cold_shield", ("TUYET", "BIEN")),
        ("wax_cuticle", 2, "Lớp Sáp Chống Khô", "Chống mất năng lượng trong khí hậu Hạn Hán", "bmr_heat", ("SAMAC", "HERB")),
        ("thermo_fur", 2, "Lông Cách Nhiệt", "Giảm BMR khi sinh sống ở sinh cảnh Băng Tuyết", "bmr_cold", ("TUYET", "SPOR")),
        ("estivation_mode", 2, "Ngủ Hè Chống Hạn", "Tiết kiệm năng lượng cực đại trong mùa khô", "bmr_heat", ("SAMAC", "CRYS")),
        ("solar_reflector", 2, "Màng Phản Nhiệt", "Hạ chi phí sinh học dưới nắng gắt Sa Mạc", "bmr_desert", ("SAMAC", "HERB")),
        ("frost_armor", 2, "Giáp Băng Giá", "Vừa chống lạnh vừa tăng độ bền tế bào", "cold_shield", ("TUYET", "CRYS")),
        ("monsoon_adapt", 2, "Thích Nghi Mưa Rừng", "Giảm tiêu hao sống trong Rừng Rậm ẩm ướt", "bmr_forest", ("RUNG", "DAM")),
        ("polar_lipid", 2, "Mỡ Cực Đới", "Chịu đựng mùa đông khắc nghiệt không tăng BMR", "bmr_cold", ("TUYET", "BIEN")),
        ("dune_runner", 2, "Chạy Cồn Cát", "Hoạt động hiệu quả trong hang Sa Mạc", "bmr_desert", ("SAMAC", "PRED")),
        ("shade_dweller", 2, "Ưa Bóng Rừng", "Giảm BMR khi cư trú dưới tán Rừng Rậm", "bmr_forest", ("RUNG", "MYCO")),
        ("cryo_stasis", 2, "Đình Trệ Băng Giá", "Hạ BMR khi cạn năng lượng lúc lạnh giá", "cold_shield", ("TUYET", "SPOR")),
        ("drought_core", 2, "Nhân Chịu Hạn", "Bền bỉ vượt qua chu kỳ Hạn Hán kéo dài", "bmr_heat", ("SAMAC", "MINR")),
        ("arid_conserver", 2, "Bảo Toàn Độ Ẩm", "Tối ưu sinh tồn trong Sa Mạc khô cằn", "bmr_desert", ("SAMAC", "BONE")),
        ("rainforest_nimble", 2, "Linh Hoạt Rừng Già", "Giảm tiêu hao sinh học tại Rừng Rậm", "bmr_forest", ("RUNG", "NECT")),
        ("season_shift", 2, "Điều Nhiệt Theo Mùa", "Kháng lạnh Mùa Đông và điều hòa nhiệt độ", "cold_shield", ("TUYET", "RUNG")),
    ),
    "aquatic": (
        ("buoyancy", 2, "Khí Bào", "Tăng khả năng né đòn trong môi trường ẩm/nước", "evasion", ("BIEN", "DAM", "ALGA")),
        ("aquatic_fin", 2, "Vây Thủy Sinh", "Giảm BMR khi hoạt động tại Đại Dương & Đầm Lầy", "bmr_water", ("BIEN", "DAM", "ALGA")),
        ("pressure_adapt", 2, "Chịu Áp Suất Sâu", "Thích nghi tối ưu tại tầng địa chất sâu L4–L5", "bmr_deep", ("HANG", "BIEN", "MINR")),
        ("gill_filament", 2, "Mang Sợi Thủy Sinh", "Hạ chi phí chuyển hóa tại vùng Đại Dương", "bmr_water", ("BIEN", "ALGA")),
        ("webbed_cilia", 2, "Tiêm Mao Màng Bơi", "Di chuyển mượt giảm hao hụt trong Đầm Lầy", "bmr_water", ("DAM", "BIEN")),
        ("piezo_membrane", 2, "Màng Chịu Áp Cao", "Hoạt động ổn định tại đáy sâu tầng L4–L5", "bmr_deep", ("BIEN", "HANG")),
        ("current_glider", 2, "Lướt Dòng Hải Lưu", "Tăng né tránh và tiết kiệm BMR ở Đại Dương", "bmr_water", ("BIEN", "ALGA")),
        ("swamp_lungs", 2, "Phổi Đầm Lầy", "Thích nghi khí độc và môi trường nước tù Đầm Lầy", "bmr_water", ("DAM", "MYCO")),
        ("abyssal_core", 2, "Nhân Vực Thẳm", "Sinh tồn mạnh mẽ ở tầng sâu L3–L5", "bmr_deep", ("BIEN", "HANG")),
        ("hydro_jet", 2, "Phản Lực Nước", "Phóng vọt né đòn tấn công trong môi trường nước", "evasion", ("BIEN", "HERB")),
        ("osmo_balance", 2, "Cân Bằng Thẩm Thấu", "Ổn định nội môi giữa Đại Dương và Đầm Lầy", "bmr_water", ("BIEN", "DAM")),
        ("benthic_anchor", 2, "Mỏ Neo Đáy Biển", "Giảm BMR khi bám trụ tầng sâu L3–L5", "bmr_deep", ("BIEN", "MINR")),
        ("kelp_weave", 2, "Ẩn Mình Rừng Tảo", "Tận dụng thực vật thủy sinh giảm BMR", "bmr_flora", ("BIEN", "ALGA")),
        ("marsh_filter", 2, "Lọc Bùn Đầm Lầy", "Tăng hiệu suất ăn chất hữu cơ trong Đầm Lầy", "digest_dung", ("DAM", "DUNG")),
        ("brine_resist", 2, "Chịu Mặn Cao", "Giảm tiêu hao sinh học tại vùng biển sâu", "bmr_water", ("BIEN", "CRYS")),
        ("deep_swim_bladder", 2, "Bóng Hơi Vực Sâu", "Thích nghi áp suất tại hang L4–L5", "bmr_deep", ("BIEN", "HANG")),
        ("tidal_rhythm", 2, "Nhịp Thủy Triều", "Tối ưu kiếm ăn ở vùng nước giàu tảo", "digest_food", ("BIEN", "ALGA")),
        ("bog_immunity", 2, "Kháng Khuẩn Đầm Lầy", "Tăng đề kháng virus tại vùng ẩm ướt", "vir_shield", ("DAM", "SPOR")),
        ("reef_armor", 2, "Vỏ San Hô", "Tăng giáp phòng thủ tại môi trường Đại Dương", "armor", ("BIEN", "BONE")),
        ("pelagic_sprint", 2, "Nước Rút Khơi Xa", "Né tránh kẻ săn mồi trên biển rộng", "evasion", ("BIEN", "HERB")),
    ),
    "geology": (
        ("burrow", 2, "Đào Địa Đạo", "Giảm BMR khi sinh sống tại hầm sâu L3–L5", "bmr_deep", ("HANG", "SAMAC", "CRYS")),
        ("deep_excavator", 2, "Khai Quật Khoáng Sâu", "Lệnh DIG đập vỡ rác trơ/khoáng sâu tạo thức ăn", "dig_bonus", ("HANG", "SAMAC", "CRYS")),
        ("tunnel_engineer", 2, "Kỹ Sư Địa Đạo", "Mở rộng nhánh hang tối đa lên 4 lối & giảm BMR sâu", "dig_bonus", ("HANG", "MINR")),
        ("niche_pioneer", 2, "Thích Nghi Vùng Đệm", "Giảm BMR khi mở rộng vào các hang thưa (<45 tệp)", "bmr_sparse", ("SAMAC", "TUYET", "HANG")),
        ("tungsten_jaw", 2, "Hàm Khoan Vonfram", "Nghiền đá khoáng và rác trơ cực hiệu quả", "digest_mineral", ("HANG", "CRYS", "MINR")),
        ("quartz_cracker", 2, "Phá Tinh Thể Thạch Anh", "Hấp thụ năng lượng từ .crys & tăng hiệu quả DIG", "dig_bonus", ("CRYS", "HANG")),
        ("magma_tap", 2, "Dẫn Nhiệt Địa Chất", "Khai thác năng lượng tại hang có suối khoáng .vent", "bmr_vent", ("HANG", "MINR")),
        ("stalactite_grip", 2, "Bám Nhũ Đá", "Giảm tiêu hao sinh học tại các hang sâu L3–L5", "bmr_deep", ("HANG", "BONE")),
        ("subterranean_scout", 2, "Trinh Sát Lòng Đất", "Mở rộng tầm nhìn sâu trong hang tối L2–L5", "vision_deep", ("HANG", "CRYS")),
        ("ore_sense", 2, "Cảm Biến Quặng Khoáng", "Tìm kiếm nhanh các mảnh khoáng giàu năng lượng", "digest_mineral", ("MINR", "CRYS")),
        ("cavern_echo", 2, "Vang Hang Sâu", "Định vị hang kế cận trong hệ thống địa đạo L2–L5", "vision_deep", ("HANG", "MINR")),
        ("bedrock_claw", 2, "Móng Đá Gốc", "Tăng khả năng khai khoáng khi chạm tường tầng L5", "dig_bonus", ("HANG", "SAMAC")),
        ("geothermal_skin", 2, "Da Địa Nhiệt", "Giảm BMR tối đa khi cư trú cạnh .vent", "bmr_vent", ("HANG", "TUYET")),
        ("dust_filter", 2, "Lọc Bụi Khoáng", "Thích nghi môi trường nhiều mảnh vỡ trơ", "digest_mineral", ("INERT", "SAMAC")),
        ("crevice_hide", 2, "Ẩn Khe Đá", "Tăng né tránh kẻ săn trong hang hẹp", "evasion", ("HANG", "CRYS")),
        ("frontier_spirit", 2, "Tiên Phong Hang Mới", "Hạ BMR khi khai phá hang ít tệp mới đào", "bmr_sparse", ("HANG", "SAMAC")),
        ("basalt_shell", 2, "Vỏ Bazan", "Gia cường lớp giáp bằng khoáng chất hang động", "armor", ("HANG", "MINR")),
        ("mineral_vein", 2, "Mạch Dẫn Khoáng", "Tăng trần tích trữ năng lượng khoáng chất", "energy_cap", ("MINR", "CRYS")),
        ("seismic_dig", 2, "Đào Địa Chấn", "Hỗ trợ khai quật khoáng ẩn hiệu quả", "dig_bonus", ("HANG", "BONE")),
        ("deep_nomad", 2, "Du Mục Lòng Đất", "Tiết kiệm năng lượng khi sống sâu dưới L3–L5", "bmr_deep", ("HANG", "MINR")),
    ),
    "symbiosis": (
        ("photosym", 2, "Cộng Sinh Thực Vật", "Giảm BMR khi cư trú cạnh cụm .flor", "bmr_flora", ("RUNG", "BIEN", "NECT")),
        ("myco_bond", 2, "Cộng Sinh Nấm", "Giảm BMR khi cư trú cạnh mạng nấm .myco", "bmr_myco", ("DAM", "HANG", "MYCO")),
        ("vent_tap", 2, "Hấp Thu Địa Nhiệt", "Giảm BMR khi sống cạnh suối khoáng .vent", "bmr_vent", ("HANG", "BIEN", "MINR")),
        ("flora_gardener", 2, "Làm Vườn Cộng Sinh", "Tăng năng suất chăm bón .flor/.myco qua TEND_FLORA", "flora_garden", ("RUNG", "DAM", "NECT")),
        ("symbiotic_pollen", 2, "Phát Tán Thực Vật", "Giúp .flor và hệ cộng sinh phát triển mạnh hơn", "flora_garden", ("RUNG", "NECT", "HERB")),
        ("chloroplast_host", 2, "Vật Chủ Lục Lạp", "Giảm BMR đáng kể khi ở cạnh thảm thực vật .flor", "bmr_flora", ("RUNG", "ALGA")),
        ("hyphae_bridge", 2, "Cầu Sợi Nấm", "Nhận hỗ trợ trao đổi chất từ mạng nấm .myco", "bmr_myco", ("DAM", "MYCO")),
        ("lichen_cloak", 2, "Áo Địa Y Cộng Sinh", "Giảm BMR tại hang có .flor hoặc vùng lạnh", "bmr_flora", ("TUYET", "RUNG")),
        ("root_nurturer", 2, "Chăm Rễ Cộng Sinh", "Tăng hiệu quả truyền năng lượng chăm cây", "flora_garden", ("RUNG", "MYCO")),
        ("chemo_symbiont", 2, "Vi Khuẩn Hóa Dưỡng", "Cộng sinh khai thác suối khoáng .vent", "bmr_vent", ("HANG", "MINR")),
        ("algae_skin", 2, "Da Tảo Cộng Sinh", "Giảm BMR cạnh thực vật thủy sinh & rừng", "bmr_flora", ("BIEN", "ALGA")),
        ("truffle_partner", 2, "Đối Tác Nấm Ngầm", "Hạ chi phí sống quanh mạng .myco tầng sâu", "bmr_myco", ("HANG", "MYCO")),
        ("compost_helper", 2, "Trợ Thủ Ủ Phân", "Tăng hiệu quả tái chế .dung và chăm bón", "flora_garden", ("DAM", "DUNG")),
        ("vent_bacteria", 2, "Khuẩn Suối Nóng", "Tối ưu sinh tồn cạnh nguồn nhiệt .vent", "bmr_vent", ("MINR", "TUYET")),
        ("pollen_basket", 2, "Giỏ Phấn Hoa", "Tăng năng suất đồng hóa thức ăn thực vật", "digest_food", ("RUNG", "NECT")),
        ("myco_shield", 2, "Kháng Sinh Từ Nấm", "Nhận cơ chế kháng virus từ cộng sinh .myco", "vir_shield", ("DAM", "MYCO")),
        ("canopy_mutualism", 2, "Hỗ Tương Tán Lá", "Tiết kiệm năng lượng khi ở cạnh .flor", "bmr_flora", ("RUNG", "HERB")),
        ("fungal_detox", 2, "Giải Độc Nhờ Nấm", "Phân giải độc tố nhờ hệ nấm cộng sinh", "detox", ("MYCO", "TOXN")),
        ("coral_symbiosis", 2, "Cộng Sinh San Hô", "Tăng phòng thủ và giảm BMR vùng biển", "bmr_water", ("BIEN", "ALGA")),
        ("bio_fertilizer", 2, "Phân Bón Sinh Học", "Thúc đẩy tăng trưởng cụm .flor/.myco khi chăm sóc", "flora_garden", ("RUNG", "DAM")),
    ),
    "social": (
        ("kin_altruism", 2, "Vị Tha Đồng Loại", "Tăng hiệu quả chia năng lượng cứu đồng loại SHARE_KIN", "kin_altruism", ("RUNG", "HERB", "BIOF")),
        ("brood_care", 2, "Chăm Sóc Ấu Trùng", "Tăng độ bền và hỗ trợ thế hệ con non", "kin_altruism", ("RUNG", "BIEN", "HERB")),
        ("colony_sync", 2, "Đồng Bộ Bầy Đàn", "Giảm BMR khi sống tụ tập >=3 đồng loại cùng hang", "colony_sync", ("RUNG", "HANG", "HERB")),
        ("pioneer_drive", 2, "Khát Vọng Tiên Phong", "Tăng sức sống khi khai phá hang thưa & Vùng Đất Chết", "bmr_sparse", ("HANG", "SAMAC", "INERT")),
        ("sentinel_watch", 2, "Lính Canh Bầy Đàn", "Tăng né tránh nhờ cảnh báo chung trong bầy", "evasion", ("HERB", "RUNG")),
        ("hive_warmth", 2, "Sưởi Ấm Bầy Đàn", "Giảm BMR tập thể khi tụ hội đông đồng loại", "colony_sync", ("TUYET", "HANG")),
        ("food_sharing", 2, "Chia Sẻ Nguồn Ăn", "Truyền nhiều năng lượng hơn qua lệnh SHARE_KIN", "kin_altruism", ("RUNG", "HERB")),
        ("pack_shield", 2, "Đội Hình Phòng Thủ", "Tăng giáp khi đứng cạnh đồng loại", "colony_fusion", ("HERB", "BIEN")),
        ("herd_vigilance", 2, "Cảnh Giác Đàn", "Mở rộng phát hiện nguy hiểm khi đi theo đàn", "evasion", ("HERB", "SAMAC")),
        ("nurse_caste", 2, "Đẳng Cấp Nuôi Dưỡng", "Nâng cao sức cứu trợ đồng loại đang đói", "kin_altruism", ("RUNG", "BIOF")),
        ("swarm_cohesion", 2, "Gắn Kết Đàn", "Tiết kiệm năng lượng nền khi hoạt động theo nhóm", "colony_sync", ("BIEN", "RUNG")),
        ("collective_hunt", 2, "Săn Tập Thể", "Cộng hưởng sức mạnh tấn công cùng đồng loại", "pack_hunt", ("CELL", "PRED")),
        ("elder_wisdom", 2, "Kinh Nghiệm Bầy", "Nâng cao chỉ số trí tuệ IQ tập thể", "iq_bonus", ("BIOF", "RUNG")),
        ("cooperative_dig", 2, "Đào Hầm Hợp Tác", "Hỗ trợ khai phá hang và khoáng sâu cùng bầy", "dig_bonus", ("HANG", "SAMAC")),
        ("kin_bond", 2, "Liên Kết Huyết Thống", "Tăng hiệu suất tương trợ đồng loại", "kin_altruism", ("HERB", "NECT")),
        ("defense_circle", 2, "Vòng Tròn Phòng Vệ", "Cộng giáp bảo vệ khi có >=2 đồng loại cùng hang", "colony_fusion", ("HERB", "TUYET")),
        ("quorum_sense", 2, "Cảm Nhận Mật Độ", "Tối ưu giảm BMR khi đạt ngưỡng bầy đàn", "colony_sync", ("DAM", "HANG")),
        ("migratory_flock", 2, "Đàn Di Cư", "Tối ưu sinh tồn khi di chuyển sang hang mới", "bmr_sparse", ("BIEN", "RUNG")),
        ("mutual_grooming", 2, "Chải Chuốt Kháng Bệnh", "Giảm nguy cơ lây nhiễm virus trong bầy", "vir_shield", ("RUNG", "DAM")),
        ("shared_cache", 2, "Kho Dự Trữ Chung", "Mở rộng trần tích trữ năng lượng cho bầy đàn", "energy_cap", ("HANG", "HERB")),
    ),
    "epigenetics": (
        ("epigenetic_memory", 2, "Ký Ức Biểu Sinh", "Ghi nhớ hang giàu thức ăn gần nhất để quay lại khi đói", "epigenetic_mem", ("MYCO", "NECT", "ALGA")),
        ("colony_fusion", 2, "Liên Kết Đa Bào", "Khi >=2 đồng loại cùng hang: cộng giáp & giảm BMR", "colony_fusion", ("RUNG", "BIEN", "HANG")),
        ("soma_shield", 2, "Tế Bào Vỏ Đa Bào", "Chuyên hóa lớp vỏ bảo vệ khi kết cụm đồng loại", "colony_fusion", ("BIEN", "HANG")),
        ("stem_plasticity", 2, "Tế Bào Gốc Đa Năng", "Hồi phục thương tích nhanh khi bị tấn công", "regen", ("RUNG", "BIOF")),
        ("methyl_switch", 2, "Công Tắc Methyl Hóa", "Linh hoạt hạ BMR khi năng lượng tụt thấp", "bmr_low_e", ("SAMAC", "TUYET")),
        ("histone_lock", 2, "Khóa Histone Ổn Định", "Bảo toàn tổ hợp gen ưu tú khỏi đột biến xấu", "dna_repair", ("BIOF", "ALGA")),
        ("tissue_polarity", 2, "Phân Cực Mô Sơ Khai", "Tăng cấu trúc bền vững và phòng thủ tế bào", "armor", ("BIEN", "CRYS")),
        ("gap_junction", 2, "Kênh Liên Kết Tế Bào", "Tăng hiệu suất chia sẻ năng lượng giữa đồng loại", "kin_altruism", ("RUNG", "HERB")),
        ("chromatin_flex", 2, "Chất Nhiễm Sắc Linh Hoạt", "Tăng khả biến thần kinh và thích nghi nhanh", "neural_plast", ("MYCO", "BIOF")),
        ("cell_adhesion", 2, "Keo Kết Dính Đa Bào", "Tạo cụm đa bào cộng giáp phòng thủ", "colony_fusion", ("BIEN", "DAM")),
        ("epigenetic_prime", 2, "Mồi Biểu Sinh Kháng Độc", "Giảm sát thương độc tố qua thích nghi nhanh", "detox", ("DAM", "TOXN")),
        ("morphogen_wave", 2, "Sóng Hình Thái Học", "Nâng cao sức sống và dự trữ năng lượng", "energy_cap", ("ALGA", "NECT")),
        ("transposon_spark", 2, "Gen Nhảy Sáng Tạo", "Thúc đẩy đột biến chuỗi tư duy mới", "neural_plast", ("BIOF", "MYCO")),
        ("biofilm_matrix", 2, "Màng Sinh Học Cộng Đồng", "Bảo vệ bầy đàn khỏi virus và axit", "thick_mem", ("DAM", "BIEN")),
        ("syncytium_core", 2, "Hợp Bào Đa Nhân", "Mở rộng dung lượng năng lượng tối đa", "energy_cap", ("HANG", "MYCO")),
        ("memory_imprint", 2, "Dấu Ấn Ký Ức Môi Trường", "Nhớ chính xác hang có nguồn dưỡng chất", "epigenetic_mem", ("RUNG", "NECT")),
        ("homeobox_order", 2, "Trật Tự Gen Homeobox", "Ổn định cấu trúc DNA và tăng chỉ số IQ", "iq_bonus", ("BIOF", "MINR")),
        ("organelle_merge", 2, "Dung Hợp Bào Quan", "Tăng hiệu suất đồng hóa tổng hợp", "omni_flex", ("MYCO", "BIOF")),
        ("autophagy_heal", 2, "Tự Thực Tái Tạo", "Hạn chế suy kiệt khi năng lượng xuống thấp", "bmr_low_e", ("SAMAC", "HANG")),
        ("proto_nerve_net", 2, "Mạng Thần Kinh Sơ Khai", "Tăng tốc độ phản xạ và điểm IQ", "iq_bonus", ("BIEN", "ALGA")),
    ),
    "reproduction": (
        ("rapid_mitosis", 2, "Phân Bào Nhanh", "Thúc đẩy khả năng phục hồi quần thể nhanh", "seed_weaver", ("NECT", "ALGA", "BIOF")),
        ("seed_weaver", 2, "Dệt Bào Tử", "Dễ dàng kết bào tử .seed dự phòng khi khỏe mạnh", "seed_weaver", ("SPOR", "MYCO", "TUYET")),
        ("spore_coat", 2, "Vỏ Bào Tử Bền", "Giúp bào tử ngủ đông .seed và tế bào bền vững", "seed_weaver", ("TUYET", "SAMAC", "SPOR")),
        ("yolk_sac", 2, "Túi Noãn Hoàng", "Tăng dự trữ năng lượng hỗ trợ sinh sản khỏe", "energy_cap", ("RUNG", "NECT")),
        ("maternal_shield", 2, "Lá Chắn Mẫu Hệ", "Giảm hao tổn khi mang năng lượng sinh sản", "regen", ("HERB", "RUNG")),
        ("cyst_dormancy", 2, "Kén Ngủ Đông", "Hạ ngưỡng kết bào tử .seed dự phòng tuyệt chủng", "seed_weaver", ("TUYET", "SAMAC")),
        ("twin_potential", 2, "Tiềm Năng Phân Đôi", "Tối ưu chuyển hóa chuẩn bị nguyên phân", "digest_food", ("HERB", "ALGA")),
        ("germline_guard", 2, "Bảo Vệ Dòng Mầm", "Giảm lỗi sao chép DNA trong quá trình lai tạo", "dna_repair", ("BIOF", "MYCO")),
        ("spore_dispersal", 2, "Phát Tán Bào Tử Xa", "Kết bào tử thuận lợi ở nhiều tầng sinh cảnh", "seed_weaver", ("SPOR", "RUNG")),
        ("embryo_buffer", 2, "Đệm Phôi Năng Lượng", "Tăng trần năng lượng tích lũy trước phân bào", "energy_cap", ("BIEN", "HERB")),
        ("bloom_trigger", 2, "Kích Hoạt Nở Rộ", "Tối ưu hấp thụ khi tài nguyên dồi dào", "digest_food", ("NECT", "ALGA")),
        ("meiotic_shuffle", 2, "Hoán Vị Giảm Phân", "Tăng sáng tạo chuỗi bản năng khi lai ghép", "neural_plast", ("BIOF", "RUNG")),
        ("hard_egg_shell", 2, "Vỏ Trứng Cứng", "Gia tăng lớp giáp bảo vệ cơ thể", "armor", ("SAMAC", "BONE")),
        ("brood_pouch", 2, "Túi Ấp Bảo Vệ", "Tăng hiệu quả nuôi dưỡng đồng loại non", "kin_altruism", ("BIEN", "RUNG")),
        ("phoenix_cyst", 2, "Kén Phượng Hoàng", "Tạo bào tử .seed dễ dàng trước cú sốc môi trường", "seed_weaver", ("SAMAC", "TUYET")),
        ("mitotic_thrift", 2, "Nguyên Phân Tiết Kiệm", "Giảm chi phí sống khi năng lượng sau đẻ thấp", "bmr_low_e", ("HERB", "HANG")),
        ("hybrid_vigor", 2, "Ưu Thế Lai", "Tăng nhẹ hiệu suất tiêu hóa ở giống lai", "omni_flex", ("BIOF", "NECT")),
        ("longevity_gene", 2, "Gen Trường Thọ", "Củng cố sửa chữa DNA và kéo dài tuổi thọ loài", "dna_repair", ("HANG", "MYCO")),
        ("nursery_instinct", 2, "Bản Năng Vườn Ươm", "Tăng chăm bón .flor tạo vùng an toàn cho con non", "flora_garden", ("RUNG", "HERB")),
        ("fertile_aura", 2, "Hào Quang Sinh Sản", "Ổn định dự trữ năng lượng phục vụ phân bào", "energy_cap", ("NECT", "BIOF")),
    ),
    "communication": (
        ("pheromone_amp", 2, "Khuếch Đại Mùi", "Giảm chi phí năng lượng khi phát tín hiệu .pher", "pher_amp", ("RUNG", "DAM", "NECT")),
        ("biolum", 2, "Phát Quang Sinh Học", "Tăng cường nhận diện & tầm nhìn trong hang tối", "vision_deep", ("HANG", "BIEN", "MYCO")),
        ("signal_grammar", 2, "Ngôn Ngữ Hóa Học", "Giải mã tín hiệu .pher_FOOD và cảnh báo .pher_WARN", "signal_gram", ("RUNG", "DAM", "MYCO")),
        ("alarm_pheromone", 2, "Mùi Báo Động", "Phát tín hiệu cảnh báo tiết kiệm năng lượng", "pher_amp", ("HERB", "RUNG")),
        ("trail_beacon", 2, "Hải Đăng Đường Ăn", "Đánh dấu hang giàu thức ăn bằng mùi bền hơn", "pher_amp", ("HERB", "NECT")),
        ("mating_flash", 2, "Chớp Sáng Giao Phối", "Tăng nhận diện bạn đời và gắn kết bầy", "colony_sync", ("BIEN", "HANG")),
        ("territory_scent", 2, "Mùi Đánh Dấu Lãnh Thổ", "Tiết kiệm năng lượng khi tỏa mùi vùng sống", "pher_amp", ("PRED", "SAMAC")),
        ("acoustic_chirp", 2, "Tiếng Kêu Hang Sâu", "Giao tiếp cảnh báo sớm trong hệ thống hang", "signal_gram", ("HANG", "RUNG")),
        ("chemical_dialect", 2, "Phương Ngữ Hóa Chất", "Nâng cao IQ giao tiếp nội bộ loài", "iq_bonus", ("RUNG", "MYCO")),
        ("danger_siren", 2, "Còi Báo Nguy Hiểm", "Cải thiện phản xạ tránh thú săn cho cá thể", "evasion", ("HERB", "BIEN")),
        ("glow_lure", 2, "Mồi Nhử Phát Quang", "Thu hút con mồi trong bóng tối tầng sâu L3–L5", "ambush", ("CELL", "HANG", "BIEN")),
        ("scent_memory", 2, "Ký Ức Mùi Hương", "Ghi nhớ đường quay lại hang giàu thức ăn", "epigenetic_mem", ("RUNG", "MYCO")),
        ("kin_signature", 2, "Chữ Ký Đồng Loại", "Nâng cao hiệu quả cứu viện đồng loại", "kin_altruism", ("HERB", "BIOF")),
        ("swarm_chorus", 2, "Hợp Xướng Bầy Đàn", "Đồng bộ bầy đàn giảm BMR khi tụ hội", "colony_sync", ("RUNG", "HANG")),
        ("flash_dazzle", 2, "Chớp Lóa Phòng Thủ", "Làm lóa mắt kẻ săn để tăng né tránh", "evasion", ("BIEN", "HANG")),
        ("floral_whisper", 2, "Tín Hiệu Cộng Sinh Cây", "Kích thích năng suất khi chăm sóc .flor/.myco", "flora_garden", ("RUNG", "NECT")),
        ("chemical_map", 2, "Bản Đồ Mùi", "Hỗ trợ định hướng giữa các hang nhiều mùi", "signal_gram", ("DAM", "HANG")),
        ("sonic_pulse", 2, "Xung Âm Định Vị", "Mở rộng khả năng quét hang tối L2–L5", "vision_deep", ("HANG", "BIEN")),
        ("empathy_signal", 2, "Tín Hiệu Đồng Cảm", "Tăng lượng năng lượng truyền khi dùng SHARE_KIN", "kin_altruism", ("RUNG", "HERB")),
        ("cultural_meme", 2, "Tập Tính Văn Hóa", "Tăng chỉ số trí tuệ IQ & lan truyền hành vi tốt", "iq_bonus", ("BIOF", "ALGA")),
    ),
}

_ALL_DOMAIN_RAW: dict[str, tuple[tuple[str, int, str, str, str, tuple[str, ...]], ...]] = {
    fam: _DOMAIN_RAW[fam] + V8_EXPAND_EXISTING_16[fam] for fam in _DOMAIN_RAW
}
_ALL_DOMAIN_RAW.update(_V8_NEW_DOMAIN_RAW)

TRAIT_SPECS: tuple[TraitSpec, ...] = tuple(
    TraitSpec(key=k, max_level=ml, family=fam, family_vi=TRAIT_FAMILIES_VI[fam], name_vi=nv, desc_vi=dv, effect=eff, catalysts=cats)
    for fam, items in _ALL_DOMAIN_RAW.items()
    for (k, ml, nv, dv, eff, cats) in items
)

TRAIT_SPEC_MAP: dict[str, TraitSpec] = {s.key: s for s in TRAIT_SPECS}
TRAIT_LIMITS_1024: dict[str, int] = {s.key: s.max_level for s in TRAIT_SPECS}
TRAIT_LIMITS_320: dict[str, int] = TRAIT_LIMITS_1024
TRAIT_LIMITS_64: dict[str, int] = TRAIT_LIMITS_1024
TRAIT_LIMITS_54: dict[str, int] = TRAIT_LIMITS_1024
SYNERGY_MAP = {s.synergy_id: s for s in GENE_SYNERGIES}

_CATALYST_INDEX: dict[str, tuple[str, ...]] = {}
for _tag in {t for s in TRAIT_SPECS for t in s.catalysts}:
    _CATALYST_INDEX[_tag] = tuple(s.key for s in TRAIT_SPECS if _tag in s.catalysts)

_PUBLIC_CATALOG_CACHE: list[dict[str, Any]] | None = None
_PUBLIC_SYNERGIES_CACHE: list[dict[str, Any]] | None = None


def get_trait_catalog_public() -> list[dict[str, Any]]:
    """Export complete 1,024-allele catalog (32 domains) cached for <1ms API reads. # [ALIFE-V8-GENOME]"""
    global _PUBLIC_CATALOG_CACHE
    if _PUBLIC_CATALOG_CACHE is None:
        _PUBLIC_CATALOG_CACHE = [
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
    return _PUBLIC_CATALOG_CACHE


def get_gene_synergies_public() -> list[dict[str, Any]]:
    """Export all 24 epistasis gene synergies for GodEye Genome Studio. # [ALIFE-V8-GENOME]"""
    global _PUBLIC_SYNERGIES_CACHE
    if _PUBLIC_SYNERGIES_CACHE is None:
        _PUBLIC_SYNERGIES_CACHE = [
            {
                "id": s.synergy_id,
                "name_vi": s.name_vi,
                "desc_vi": s.desc_vi,
                "req_domains": [TRAIT_FAMILIES_VI.get(d, d) for d in s.req_domains],
                "req_domain_keys": list(s.req_domains),
            }
            for s in GENE_SYNERGIES
        ]
    return _PUBLIC_SYNERGIES_CACHE


def aggregate_trait_effects(traits: dict[str, Any] | None) -> TraitEffectProfile:
    """Aggregate active organism traits + evaluate 24 epistasis synergies in O(k). # [ALIFE-V8-GENOME]"""
    prof = TraitEffectProfile()
    if not traits:
        return prof
    domains: set[str] = set()
    for k, raw_v in traits.items():
        if not raw_v:
            continue
        spec = TRAIT_SPEC_MAP.get(k)
        if spec is None:
            continue
        lvl = int(raw_v)
        domains.add(spec.family)
        eff = spec.effect
        if eff == "energy_cap":
            prof.energy_cap_bonus += lvl * 180
        else:
            setattr(prof, eff, getattr(prof, eff) + lvl)
    prof.domain_diversity = len(domains)
    if prof.domain_diversity >= 2:
        active: list[str] = []
        for syn in GENE_SYNERGIES:
            if syn.req_domains[0] in domains and syn.req_domains[1] in domains:
                active.append(syn.synergy_id)
                setattr(prof, syn.bonus_field, getattr(prof, syn.bonus_field) + syn.bonus_amount)
        if active:
            prof.synergy_count = len(active)
            prof.active_synergies = tuple(active)
    return prof


def pick_catalyst_trait(
    digest: list[str],
    rng: random.Random,
    diet_catalyst: str = "",
    folder_biome: str = "",
) -> str:
    """Select an evolvable trait from all 1,024 alleles (48% open-ended + 52% ecological niche). # [ALIFE-V8-GENOME]"""
    if rng.random() < 0.48:
        return rng.choice(TRAIT_SPECS).key
    tags: list[str] = []
    if folder_biome:
        tags.append(folder_biome.upper())
    if diet_catalyst:
        tags.append(diet_catalyst.upper())
    exts = {d.lstrip(".") for d in digest}
    if "cell" in exts:
        tags.extend(("CELL", "PRED"))
    elif "dung" in exts:
        tags.append("DUNG")
    elif any(x not in {"food", "cell", "dung", "pher", "virx", "flor", "seed", "myco", "vent", "plsm"} for x in exts):
        tags.append("INERT")
    else:
        tags.append("HERB")

    rng.shuffle(tags)
    for t in tags:
        pool = _CATALYST_INDEX.get(t)
        if pool:
            return rng.choice(pool)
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
    micro_climate_enabled: bool = True,
    profile: TraitEffectProfile | None = None,
    pathway: str = "",
    reg_switches: dict[str, str] | None = None,
) -> tuple[int, int]:
    """Compute BMR discount & cold shield via 1,024-allele profile, pathway & GRN switches. # [ALIFE-V8-GENOME]"""
    p = profile if profile is not None else aggregate_trait_effects(traits)
    discount = 0
    if p.bmr_flora > 0 and in_flora:
        discount += 1
    if p.bmr_myco > 0 and in_myco:
        discount += 1
    if p.bmr_vent > 0 and in_vent:
        discount += 1
    if p.bmr_deep > 0 and level >= 3:
        discount += 1
    if p.bmr_water > 0 and biome in ("BIEN", "DAM"):
        discount += 1
    if p.bmr_desert > 0 and biome == "SAMAC":
        discount += 1
    if p.bmr_forest > 0 and biome == "RUNG":
        discount += 1
    if p.bmr_cold > 0 and biome == "TUYET":
        discount += 1
    if p.bmr_ecotone > 0 and biome == "ECOTONE":
        discount += 1
    if p.bmr_low_e > 0 and energy < 140:
        discount += 1
    if p.colony_sync > 0 and kin_here >= 3:
        discount += 1
    if p.colony_fusion > 0 and kin_here >= 2:
        discount += 1
    if p.bmr_sparse > 0 and folder_files < 45:
        discount += 1
    if p.bmr_heat > 0 and season == "DROUGHT":
        discount += 1
    if p.epigenetic_adapt > 0 and (season in ("WINTER", "DROUGHT") or biome == "ECOTONE"):
        discount += 1
    if pathway == "PHOTO_MIXOTROPH" and (in_flora or biome in ("RUNG", "BIEN")):
        discount += 1
    elif pathway == "LITHOTROPH" and (level >= 3 or biome == "HANG"):
        discount += 1
    elif pathway == "SYMBIO_FLUX" and (in_myco or biome == "ECOTONE"):
        discount += 1
    if reg_switches:
        if reg_switches.get(season) == "bmr_save" or (biome == "ECOTONE" and reg_switches.get("ECOTONE") == "bmr_save"):
            discount += 1
        elif (level >= 3 and reg_switches.get("DEEP") == "bmr_save") or (energy < 140 and reg_switches.get("LOW_E") == "bmr_save"):
            discount += 1

    micro_tax = 0
    if micro_climate_enabled:
        if biome == "TUYET" and p.cold_shield == 0 and p.bmr_cold == 0 and p.bmr_low_e == 0 and not in_vent:
            micro_tax = 1
        elif biome == "SAMAC" and p.bmr_heat == 0 and p.bmr_desert == 0 and p.energy_cap_bonus == 0:
            micro_tax = 1
        elif level >= 4 and p.bmr_deep == 0 and p.dig_bonus == 0:
            micro_tax = 1

    eff_raw = max(1, raw_bmr + micro_tax - min(3, discount))
    cold_shield = 1 if (season == "WINTER" and (p.cold_shield > 0 or p.bmr_cold > 0 or in_vent)) else 0
    return eff_raw, cold_shield


def compute_max_energy_cap(base_cap: int, traits: dict[str, Any], profile: TraitEffectProfile | None = None) -> int:
    """Expand cellular energy ceiling from all energy-storage traits cleanly. # [ALIFE-V8-GENOME]"""
    p = profile if profile is not None else aggregate_trait_effects(traits)
    return int(base_cap) + min(1800, int(p.energy_cap_bonus))
