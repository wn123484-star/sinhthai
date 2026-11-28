# Nhật ký Nâng cấp `v3.0.0-alife` — Polymorphic Matter, Coevolution & Autonomous Self-Test Governor

## 1. Hệ Vật Chất Đa Hình Có Hậu Tố & Chuỗi Nhân Quả Không Nhánh Cụt
- **Định danh hậu tố vật chất (`.food_<hậu tố>`, `.dung_<hậu tố>`, cơ chất địa hình)**:
  - Giữ nguyên chuẩn bảo mật 4 ký tự mở rộng `^[a-z]{4}$` của `TheWarden`, đồng thời gắn hậu tố sinh thái trực tiếp vào tên tệp (`[Tick]_[ID]_[SUBTYPE].food`), payload ký SHA-256 (`matter_tag`: `.food_alga`, `.food_nect`, `.food_crys`, `.food_spor`, `.food_biof`, `.food_fert`) và cột `subtype` trên SQLite WAL.
  - Rác đột biến sinh ra từ sinh sản (`_try_shed_inert_waste`) mang `trapped_energy` số nguyên trích trực tiếp từ cá thể mẹ (`ΔE = 0`) thay vì `0`, xóa bỏ hoàn toàn nhánh cụt ăn rác vô năng lượng.
  - **Vòng tuần hoàn khép kín (`_maybe_mineralize_waste_to_food`)**: Loài dọn rác và lọc chất thải khi tiêu hóa `.dung` / cơ chất trơ (`.dfhd`, `.toxn`, `.bone`, `.alga`, `.nect`, `.crys`, `.spor`) sẽ khoáng hóa một phần năng lượng dư thành `.food_fert` bón ngược lại hang cho loài ăn cỏ (`ΔE = 0` tuyệt đối).
  - Đột biến `digest` luôn lấy từ tập cơ chất thực sự tồn tại trong vũ trụ + địa hình thay vì sinh chuỗi 4 ký tự ngẫu nhiên vô định hướng.

## 2. Sáu Thuộc Tính Tiến Hóa Nổi Sinh (`traits`) & Hậu Tố Tên Loài (`.cell`)
- Bổ sung khối `traits` số nguyên tự tiến hóa qua đột biến xúc tác bởi loại thức ăn & quần xã địa hình:
  - `armor` (`1..3` — Giáp sừng kitin giảm sát thương bị cắn thành vết thương không chí mạng `ARMOR_DEFLECT`).
  - `ferocity` (`1..3` — Nanh săn xuyên giáp & tăng hiệu suất đồng hóa `.cell`).
  - `antitoxin` (`1..3` — Kháng độc tố `toxic_hash`, hóa giải hoàn toàn ở cấp `>= 2`).
  - `chemosynthesis` (`1..3` — Hóa tổng hợp tăng hiệu suất tiêu hóa `.dung`/rác trơ và tăng lượng phân bón `.food_fert`).
  - `cold_resist` (`1..2` — Chịu lạnh giảm hệ số phạt BMR mùa Đông).
  - `keen_sense` (`1..2` — Khứu giác nhạy bén định vị mục tiêu giàu năng lượng nhất trong hang).
- Mọi tệp `.cell` và loài xác nhận tự gắn hậu tố tiến hóa rõ nghĩa (`HERB_DIG`, `HERB_ARM`, `HERB_TOX`, `PRED`, `APEX_ATX`, `APEX_FER`, `SCAV_CHM`, `PURI_CHM`).

## 3. Cân Bằng Chuỗi Thức Ăn 4 Bậc & Thức Ăn Động Thích Nghi
- **Nhận diện đồng loại (`species_hash` + thế hệ cha–con trực tiếp)** trong `instinct_parser.py` và `interaction.py` (vẫn giữ `instinct_parser.py` mù 100% không AI bảo hộ sinh vật), ngăn loài ăn thịt tự ăn con non mới đẻ.
- **Đối kháng enzyme tiêu hóa & Tháp năng lượng Elton**: Chặn dòng siêu tạp `[".cell", ".food"]` độc chiếm toàn chuỗi; áp ngưỡng tích lũy năng lượng và mật độ lãnh thổ trước khi loài ăn thịt phân bào, kết hợp vùng trú ẩn tự nhiên cho con mồi.
- **Rải thức ăn động (`_dynamic_food_plan`)**: Tự co giãn mật độ và năng lượng gói `.food_<SUBTYPE>` theo sinh khối sống và áp lực đói mà không gây tràn tệp.

## 4. Điểm Số Ưu Tú, Hồi Sinh Tuyển Chọn & Bộ Tự Kiểm Thử Cân Bằng (`core/homeostasis.py`)
- **Chấm điểm Thích Nghi Ưu Tú (`compute_species_fitness`) & Bảng Phong Thần (`elite_hall`)**: Xếp hạng các loài hóa thạch theo tuổi thọ tồn tại, chuỗi thế hệ, đỉnh dân số, hiệu suất và độ đa dạng `traits`.
- **Hồi sinh tuyển chọn (`revive_best_elite`)**: Khi khuyết bậc dinh dưỡng hoặc suy giảm sâu, tự động hồi sinh giống tuyệt chủng có điểm số cao nhất của đúng bậc đang thiếu vào hang có nguồn thức ăn/con mồi phù hợp (`ΔE = 0`).
- **Thả nhánh tiến hóa ngẫu nhiên định kỳ (`inject_random_branch`)**: Bơm nhánh biến dị mới kèm cơ chất tương ứng để thử thách tiến hóa liên tục mà không rẽ nhánh cụt.
- **Bộ Điều Phối 2 Chế Độ Tự Động (`HomeostasisGovernor`)**:
  - `SELF_TEST_HANDS_OFF` (**Giai đoạn Tự Kiểm Thử — 0 Can Thiệp**): Khóa can thiệp trong cửa sổ mùa tự nhiên để đo lường xem hệ sinh thái có tự duy trì và giữ/tăng điểm cân bằng hay không.
  - `CRISIS_INTERVENTION` (**Can Thiệp Biến Động Căng**): Tự động kích hoạt ngay khi xảy ra sốc lớn (sụp đổ dân số, hạn hán/băng hà cực đoan, mất bậc dinh dưỡng), thực thi hồi sinh ưu tú + bồi bổ dinh dưỡng + thả nhánh mới, rồi tự quay lại `SELF_TEST_HANDS_OFF` sau khi ổn định.

## 5. Nâng Cấp Giao Diện GodEye Studio `v3.0` & Thực Đo Kiểm Định 3.200 Ticks
- Bổ sung chỉ báo **Tự Cân Bằng** trên thanh đỉnh, **Bảng Phong Thần Giống Ưu Tú & Hồi Sinh** ở Tab 2, bảng **Tự Kiểm Thử, Phân Bổ `.food_<hậu tố>` & Thuộc Tính Mới** ở Tab 3, soi chi tiết `traits` & hậu tố ở Kính Hiển Vi, và các nút điều khiển trực tiếp ở Tab 5.
- Tối ưu đa luồng `phase3_commit`, fast-path `TheWarden._resolve_file_fast`, `fast_dumps` + `PRAGMA data_version` memoization và Covering Index SQLite (`< 2 ms` trung bình trên `15.000` thực thể, phủ `36/36` hang).
- **Thực đo `tools/lab_v3_homeostasis.py --ticks 3200 --seed 2026 --strict` (`PASS`)**:
  - `final_eco_score = 100/100`, `shannon_h = 2.125`, `dominant_share = 77.1% < 85%`, `extinctions = 0`, `energy_delta = 0` tuyệt đối xuyên suốt 3.200 ticks.
  - `passed_self_tests = 3` (3 chu kỳ Tự Kiểm Thử 180 ticks hoàn toàn không can thiệp tự giữ cân bằng), `saw_crisis_on_shock = True` (tự động kích hoạt `CRISIS_INTERVENTION` khi chịu cú sốc kép Hạn Hán + Kỷ Băng Hà `BMR x10` + quét sạch loài ăn thịt tại Tick 1.300, hồi sinh `69` lượt giống ưu tú từ `270` hồ sơ `elite_hall`, tiêm `23` nhánh tiến hóa mới và phục hồi lại điểm `100/100`), đào hang sâu tới `L5`, xuất hiện đủ 6 hậu tố `.food` (`ALGA`, `BIOF`, `CRYS`, `FERT`, `NECT`, `SPOR`) và đủ 6 thuộc tính tiến hóa nổi sinh (`antitoxin`, `armor`, `chemosynthesis`, `cold_resist`, `ferocity`, `keen_sense`).
