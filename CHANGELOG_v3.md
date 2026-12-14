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

## 6. Nâng Cấp Cân Bằng Sinh Thái, Dòng Năng Lượng & Toàn Bộ 7 Bài Lab (`v3.1.0-alife`)
- **Triệt tiêu tuyệt chủng sớm khi TẮT Governor (`4/4` seed tự sống bền, `0` tuyệt chủng)**:
  - Thiết lập tháp dinh dưỡng Elton chuẩn ngay tại Genesis (`environment/spawner.py`): tách hang `L1` (ăn cỏ + dọn xác thuần `.dung` + lọc cơ chất có giáp/độc) khỏi hang săn `L2` (`~11%` loài ăn thịt có `cold_resist=1` và `antitoxin=1`), mở khóa cuộc chạy đua vũ trang đồng tiến hóa thật giữa giáp `armor`, độc tố `toxic_hash` (`poison > 0`) và kháng độc `antitoxin`.
  - Hỗ trợ kháng độc bán phần ở cấp `antitoxin=1` (`entities/interaction.py`) để loài ăn thịt chịu phạt độc giảm nhẹ mà không chết đói hàng loạt khi gặp con mồi mang độc.
- **Tối ưu Nhiệt động lực học & Dòng Năng lượng (`ΔE = 0` tuyệt đối)**:
  - Chuẩn hóa `compute_dynamic_bmr()` (`entities/creature.py`) để BMR sống thực tế ở `4–6 E/tick`, tăng `default_food_energy` (`125 E`) và `ttl_food/ttl_dung` (`140/110`), giảm `3x` lượng năng lượng quay vòng vô ích và giảm `digest_loss` từ `51%` xuống `~39%`.
  - **Xóa sạch xác `.dung` rỗng `0 E`** (`_convert_cell_to_dung`): tế bào chết đói ở `0 E` không còn tạo vỏ `.dung` vô năng lượng (giảm từ `1.200` tệp xuống `~20–40` tệp giàu năng lượng thật cho loài Dọn xác).
  - **Phân vùng ổ sinh thái bằng pha loãng enzyme (`_apply_digestion_math`)**: dòng ăn tạp trộn `.food` với `.dung`/rác chịu hệ số pha loãng `52%` còn loài chuyên hóa hưởng thưởng `+10%`, chặn đứng hiện tượng ăn tạp độc chiếm; bổ sung `.toxn` và cơ chế đếm trần cơ chất giàu năng lượng (`trapped_energy > 0`) giúp loài Lọc rác tồn tại bền vững.
- **Vá 3 lỗi hệ thống từ Lab Stress & Windows**:
  - Vá lỗi ghép đôi đường dẫn trong `TheWarden.resolve_file()` (`core/warden.py`) và bọc `with os.scandir(cur)` chống rò rỉ handle thư mục Windows.
  - Truyền đầy đủ `is_pioneer=pioneer` và `dst_count=0` ở Pha 3 `MOVE` (`core/engine.py`) cho loài Tiên phong vào Vùng Đất Chết `500/505`.
  - Bổ sung ngưỡng phục hồi bậc Ăn thịt khi khuyết kéo dài (`>= 165` ticks) trong `core/homeostasis.py`.
- **Kết quả Kiểm định Toàn Hệ Thống (`9/9` cổng PASS)**:
  - `audit_alife_core --strict`: **PASS** (`40` tệp, `0` vi phạm).
  - `lab_physics_verify`: **PASS** (`64,2 ms/tick` nhanh hơn `36%`, `total_entities = 184`, `45/45` SHA-256, `ΔE = 0`).
  - `lab_evolution_sim` (`5.000` ticks thuần tự nhiên, KHÔNG Governor): **PASS** (`live_cells_end = 49`, `401` loài xác nhận, đủ 3 nhóm dinh dưỡng, `ΔE = 0`).
  - `lab_catastrophe_stress`: **PASS** (`Ice Age 20.000 -> 11.396`, `SHA Tamper 10/10`, `Buffer 1.000`, `Wasteland`, `Recovery`, `ΔE = 0`).
  - `lab_v2_soak --strict`: **PASS** (`health_score = 99/100`, `max_level = 5`, `326` loài, `0` bóng ma, `deltas = [0, 0, 0, 0]`).
  - `lab_v3_homeostasis --strict`: **PASS** (`seed=2026`: `score=91, passed_self_tests=6`; `seed=777`: đủ cả 4 bậc `32/7/14/28`, `dominant_share=51,9%`, `score=100/100`, `ΔE = 0`).
  - `lab_full_stress` (`10.000` ticks song song): **PASS** (`3.575` lượt đọc GodEye RO với `0` lỗi, `peak_py_mem = 19,46 MB`, `2` snapshot `.zip`, `ΔE = 0`).
  - `audit_godeye --strict`: **PASS** (`0,006 ms` trung bình trên `15.000` dòng, phủ `36/36` hang, `ΔE = 0`).
  - `unittest discover -s tests -v`: **PASS** (`30/30` bài kiểm thử OK).

## 7. Sinh Quyển Sống (`.flor` & `.seed`), Lab 5.000 Ticks `.txt` & Tự Động Dọn Rác Ổ Cứng (`v3.2.0-alife`)
- **Phân hệ Sinh Quyển Sống mới (`entities/biosphere.py`, chuẩn đuôi `^[a-z]{4}$`, `ΔE = 0` tuyệt đối)**:
  - **Thực vật sản xuất sơ cấp (`.flor`)**: Quang hợp theo mùa (`SPRING/SUMMER/WINTER/DROUGHT`), cộng sinh nhận thưởng `+4 E` khi hang có sinh vật phân hủy/xác hữu cơ, hấp thụ `.dung` dư thừa và tự kết trái `.food_<SUBTYPE>` (75%) hoặc lá rụng cơ chất địa hình `.alga`/`.nect`/`.crys`/`.spor` (25%) bằng chuyển giao nội bộ `135 E` (`ΔE = 0`). Khi `.food` sụt dưới `45`, `.flor` giải phóng năng lượng dự trữ sớm (`195 E`) chống nạn đói mùa Hạn/Đông.
  - **Ngân hàng Hạt mầm Ngủ đông (`.seed` — Cryptobiosis)**: Cá thể khỏe mạnh thuộc cả 4 bậc dinh dưỡng tự kết bào tử `.seed` (`BMR = 0`, mang bộ gen tiến hóa thật + `70–85 E` khấu trừ từ mẹ, `ΔE = 0`); tự nảy mầm phục hồi bậc sinh thái khi mật độ bậc đó khan hiếm và hang có nguồn ăn phù hợp (có thể nhận tiếp sức `65 E` nội bộ từ `.flor`).
  - **Trú ẩn Thực vật (Holling Type-III) & Cân bằng Giáp (`entities/creature.py`, `entities/interaction.py`)**: Hang có `.flor >= 120 E` tạo tỷ lệ né tránh tự nhiên `55%` cho `<= 2` con mồi cuối cùng; bổ sung trọng lượng `+2 BMR` cho `armor >= 3` và đòn xuyên giáp khi con mồi suy kiệt (`<= 45 E`), xóa triệt để thế độc tôn xe tăng bất tử từng làm tuyệt chủng loài ăn thịt.
- **Tự động Dọn Rác Ổ Cứng Sau Mọi Bài Lab (`tools/cleanup_lab.py`)**:
  - Tích hợp `cleanup_temp_path()` + `sweep_stale_lab_temps()` (bảo vệ an toàn luồng chạy song song qua ngưỡng tuổi thư mục hoạt động) vào `finally:` của toàn bộ các bài lab (`lab_5000_report.py`, `lab_v3_homeostasis.py`, `lab_v2_soak.py`, `lab_catastrophe_stress.py`, `lab_evolution_sim.py`, `lab_physics_verify.py`, `lab_full_stress.py`), đảm bảo `0` tệp tạm còn sót trên `%TEMP%` sau mỗi lần lab.
- **Nút Chạy Lab 5.000 Ticks (`.txt`) & Dọn Rác Ngay Trong GodEye Studio (`tools/lab_5000_report.py`, `visualizer/server.py`, Tab 5)**:
  - Bổ sung 4 REST endpoint không chặn vòng lặp (`POST /api/lab/run-5000`, `GET /api/lab/status`, `GET /api/lab/report/download`, `POST /api/lab/cleanup`), vẽ `.flor` (hoa lục bảo 5 cánh) & `.seed` (bào tử hổ phách lục giác) trên Canvas/Kính Hiển Vi, và cụm nút `⏩ Chạy Lab 5.000 Ticks (.txt)` / `📄 Tải Báo Cáo .txt` / `🧹 Dọn Rác Lab Ngay` kèm khung xem báo cáo trực tiếp ở Tab 5.
- **Thực đo Kiểm Định 5.000 Ticks & Toàn Hệ Thống (`v3.2.0-alife` — 100% PASS)**:
  - **Lab 5.000 Ticks (Governor BẬT, `reports/lab_5000_report.txt`)**: `0` lần tuyệt chủng (`Min = 30`, `Cuoi = 62` đủ cả 4 bậc `51/6/2/3`, `.flor = 22`, `.seed = 10`, `L5`), điểm sức khỏe `TB = 96,9/100` (`Cuoi = 100/100`), khan hiếm `.food (<15)` chỉ `10,0%`, **Tự Kiểm Thử 0 can thiệp ĐẠT `24/27` chu kỳ** (tăng gấp **6x** từ `4/64`, số lần can thiệp giảm **23x** từ `69 → 3`), `465` loài xác nhận, `ΔE = 0` trên `6.221.552 E`.
  - **Lab 5.000 Ticks Thuần Tự Nhiên (Governor TẮT, `reports/lab_5000_pure_nature.txt`)**: `0` lần tuyệt chủng (`Min = 27`, `TB = 55,0`, `Cuoi = 41`), khan hiếm `.food (<15)` chỉ `4,0%`, loài ăn thịt tự tái sinh từ `.seed` tại Tick 2.250–2.500 mà không cần Governor, điểm `TB = 89,9/100`, `ΔE = 0` trên `5.579.110 E`.
  - **Toàn bộ cổng kiểm định**: `audit_alife_core --strict` (`43` tệp, `0` vi phạm), `unittest` (`31/31` OK), `audit_godeye --strict` (`0,051 ms` trên `15.000` dòng, `0` lock), `lab_v3_homeostasis --strict` (`100/100` mọi mốc kể cả sau cú sốc kép), `lab_v2_soak --strict` (`deltas = [0, 0, 0, 0]`), `lab_catastrophe_stress` (`PASS`, `ΔE = 0`).

## 8. Cộng Sinh Địa Hạ (`.myco` & `.vent`), Thức Ăn Dồi Dào, Bộ Tự Điều Chỉnh 24/7 & Triển Khai Docker Linux (`v3.3.0-alife`)
- **2 Phân hệ Sinh Quyển Cộng Sinh mới (`entities/symbiosis.py`, chuẩn `^[a-z]{4}$`, `ΔE = 0` tuyệt đối)**:
  - **Mạng Nấm Cộng Sinh Địa Hạ (`.myco`)**: Phủ các hang ẩm & hang sâu `L2–L5`, phân giải `.dung` dư thừa, **bắc cầu truyền năng lượng qua đường hầm cha–con** cho `.flor` thiếu năng lượng (`MYCO_BRIDGE`) và tạo bào tử thức ăn giàu năng lượng `.food_MYCO` (`130 E`).
  - **Suối Khoáng Địa Nhiệt (`.vent`)**: Mỏ địa nhiệt hoạt động ổn định ngay cả trong Mùa Đông/Hạn Hán, tạo vi khí hậu ấm triệt tiêu phạt lạnh mùa Đông trong hang, đồng thời kết tinh `.food_MINR` (`135 E`) và khoáng `.crys` (`trapped_energy = 135`) cho sinh vật lọc rác.
  - Mở rộng từ 6 lên **8 thuộc tính tiến hóa nổi sinh** (`+photosym` cộng sinh quang hợp giảm BMR cạnh `.flor`/`.myco`, `+burrow` đào địa đạo sâu giảm BMR tại tầng `L3–L5`) và mở rộng lên **8+ hậu tố `.food_<SUBTYPE>`** (`ALGA`, `NECT`, `CRYS`, `SPOR`, `BIOF`, `HERB`, `MYCO`, `MINR`, `FERT`).
- **Tăng tốc độ rơi thức ăn dồi dào**: Nâng `initial_food_per_biome = 20`, `food_spawn_per_biome = 4`, `default_food_energy = 135`, tăng trần `.flor` (`26`), hạ ngưỡng kết trái và mở rộng bộ điều tiết thức ăn động trong `environment/spawner.py` — kéo lượng `.food` trung bình tăng `+43%` (`36,4 → 52,1`, tổng nguồn thực vật `78,1`) và hạ khan hiếm `.food (<15)` xuống còn **`5,0%`**.
- **Bộ Giám Sát & Tự Điều Chỉnh Tự Động 24/7 (`core/autotuner.py`, `tools/server_monitor.py`, `GET /api/health`)**:
  - `AutoTuner` tự động cân bằng nhịp `tick_rate_ms` theo tải CPU (bảo vệ server 1 vCPU), tự chỉnh tốc độ rơi thức ăn trong vùng an toàn trước ngưỡng Kỷ Băng Hà, và tự thở tỷ lệ đột biến theo đa dạng Shannon $H'$ — hiển thị trực tiếp trên Tab 4 của GodEye Studio.
  - `tools/server_monitor.py --docker --auto-restart` chạy định kỳ qua cron/systemd timer giám sát tiến triển Tick (phát hiện đứng máy), HTTP `/api/health`, tự cắt tỉa snapshot `.zip` cũ giữ ổ đĩa sạch và tự khởi động lại container Docker khi cần.
- **Tương thích Đa Nền Tảng Linux Ubuntu 22.04 + Docker Compose (`Dockerfile`, `docker-compose.yml`, `settings.server.json`)**:
  - Chuẩn hóa đường dẫn `os.sep` trong `core/warden.py`, bổ sung bộ đo CPU/RAM Linux `/proc` trong `core/telemetry.py`, xử lý fallback ổ `R:\` trên Linux trong `core/config.py`, thêm `--auto-recover` vào `main.py`.
  - Đóng gói 2 container nhẹ `alife-engine` (`mem_limit: 320m`, `cpus: 0.65`) và `alife-godeye` (`mem_limit: 240m`, `cpus: 0.30`, `HEALTHCHECK` `/api/health`), chạy 24/7 sau Nginx HTTPS/WSS tại `https://garden.castle-tech.cloud`.
- **Thực đo Lab 5.000 Ticks `v3.3` (`reports/lab_5000_report.txt`)**: `0` tuyệt chủng (`Min = 38`, `TB = 75,0`), tỷ lệ sống loài Ăn thịt **`98,0%`**, đủ **8/8 thuộc tính** (`photosym=54, burrow=10`), `730` loài xác nhận (dòng ưu tú sống liền **`752` thế hệ** `Fit = 1278`), `TB = 97,0/100`, **4/4 chu kỳ Tự Kiểm Thử cuối cùng đều ĐẠT 100/100**, `ΔE = 0` trên `11.410.020 E`, `audit_alife_core` `46` tệp / `0` vi phạm, `32/32` unit tests OK.

## 9. Tiến Hóa Trí Tuệ (Cognitive Brain & IQ), Siêu Sinh Quyển 200–430+ Cá Thể & Chống Tràn RAM 24/7 (`v4.0.0-alife`)
- **Pháp y trực tiếp mốc Tick 38.270 trên server `garden.castle-tech.cloud` và xử lý triệt để 4 nút cổ chai**:
  1. **Tháo trần nhân tạo quần thể**: Gỡ bỏ cơ chế tự ngắt rơi thức ăn tại `n_herb >= 42/48/68` trong `environment/spawner.py`; mở rộng `.flor` (`44`), `.myco` (`22`), `.vent` (`8`), `.seed` (`36`) lan xuống tận tầng `L3–L5` (biến 40 hang sa mạc trước đây thành thuộc địa sống động), nâng trần đẻ săn mồi mỗi hang (`3 → 8`) và cơ chất khoáng (`120 → 340`).
  2. **Bộ não Tiến hóa Thông minh (100% không AI bảo hộ cứng trong `instinct_parser.py`)**:
     - Bổ sung **6 hành động giác quan/cộng tác** dùng trực tiếp thị giác `vision`: `SEEK_FOOD` (định vị hang giàu thức ăn nhất), `HUNT_PREY` (theo dấu con mồi & tránh trùng bầy), `FLEE_PREDATOR` (thoát sang hang an toàn có `.flor` trú ẩn), `SHARE_KIN` (truyền năng lượng số nguyên nuôi đồng loại đói, `ΔE = 0`), `TEND_FLORA` (ủ `.dung` / bón năng lượng cho `.flor`/`.myco` kết trái nhanh, `ΔE = 0`), `REST` (nghỉ chủ động dừng chuỗi AP, cắt giảm mệt mỏi `2^(k-1)`).
     - Bổ sung **5 cổng điều kiện tiến hóa** (`IF_HUNGRY`, `IF_READY`, `IF_DANGER`, `IF_NO_FOOD`, `IF_CROWDED`) + mở rộng độ dài não lên `18` lệnh + đột biến chuyển vị cặp mô-đun chức năng (`genetics.py`) + **Cuộc chạy đua Trí tuệ** (`interaction.py`, `VISION_BMR_COST = {0:0, 1:0, 2:0, 3:1}`).
     - Đo lường **Chỉ số Trí tuệ Tiến hóa `compute_cognitive_iq(dna)` (`0–100`)** hiển thị trực tiếp trên Kính hiển vi, Tab 3 Analytics và báo cáo Lab 5.000 ticks (loài đạt `IQ >= 65` tự gắn hậu tố `*_IQ`).
  3. **Tối ưu hiệu năng O(1) & Chống tràn RAM 24/7**:
     - Thêm bộ đệm cảm nhận hang mỗi tick `FolderSense` (O(1) cho quét thị giác & mục tiêu ăn), cache `sample_cpu_pct` `0,5s` (`os_guardian.py`), gom nhịp quang hợp `.flor`/`.myco`/`.vent` mỗi 3 ticks (`-67%` lệnh ghi SQLite).
     - Thêm `StateDB.compact_history()` + `SpeciationTracker._prune_ram_species()` tự cắt tỉa bảng lịch sử/loài tuyệt chủng cũ và `PRAGMA wal_checkpoint(PASSIVE)` mỗi 500 ticks — xóa triệt để hiện tượng `alife-engine` phình lên `261 MiB` ở Tick 38.000.
- **Thực đo Kiểm định `v4.0.0-alife` (100% PASS)**:
  - `audit_alife_core --strict`: **PASS** (`46` tệp, `0` vi phạm); `unittest`: **`33/33` OK**; `audit_godeye --strict`: **PASS** (`0,031 ms` / `15.000` thực thể, `ΔE = 0`).
  - **Lab 5.000 Ticks (`reports/lab_5000_report.txt`)**: Dân số tăng gần **3x** (`TB = 195,1`, **đỉnh `431` cá thể**, cuối Tick 5.000 giữa Hạn Hán còn `186` cá thể đủ 4 bậc `115/64/2/5` phủ `61` hang tận `L5`), **khan hiếm `.food` = `0,0%`** (`TB = 142,4`), xuất hiện loài săn mồi thông minh **`APEX_IQ` (`Fit = 1168`, `Max IQ = 65`)**, `1.273` loài xác nhận, điểm `TB = 98,5/100` (`Cuoi = 100/100`), **Tự Kiểm Thử ĐẠT `21/25`**, `ΔE = 0` trên `25.419.769 E`.
  - **Lab v3 Homeostasis 3.200 Ticks + Cú Sốc Kép (`--strict`)**: **PASS** (`final_cells = 281` đủ 4 bậc `195/35/1/50`, `dominant_share = 69,4%`, **`shannon_h = 3,357`**, `final_eco_score = 100/100`, **`passed_self_tests = 14/16`**, `ΔE = 0`).

## 10. Bản Phát Hành `v5.0.0-alife` — Hệ Sinh Thái Tiến Hóa Mở 54 Thuộc Tính, Quần Thể >500 Cá Thể & GodEye Studio Khoa Học
- **Mở rộng 8 → 54 Thuộc Tính Sinh Học Thực Thụ (7 Nhóm Chuyên Sâu)** (`entities/traits_catalog.py`):
  - 7 họ sinh học: Phòng Thủ & Cấu Trúc (8), Săn Mồi & Vũ Khí (8), Chuyển Hóa & Cộng Sinh (8), Miễn Dịch & Sinh Hóa (7), Khí Hậu & Địa Hình (8), Giác Quan & Thần Kinh (8), Xã Hội & Sinh Sản (7).
  - Toàn bộ 54 thuộc tính đều có cơ chế vật lý số nguyên thực (`ΔE = 0`), mở khóa ăn tạp tự do (`enzyme_flex`), cộng tác săn bầy (`pack_hunt`), phục kích hang sâu (`ambush`), định vị siêu âm hang L2–L5 (`echolocation`), phản gai (`spines`), khuếch đại mùi (`pheromone_amp`), tăng trần dự trữ năng lượng (`calcification`/`fat_reserve`), dệt bào tử (`seed_weaver`), tối ưu nguyên phân và bảo vệ DNA (`mutagen_repair`).
- **Hỗ Trợ Quần Thể >500–1.200 Cá Thể Sống Đồng Thời & Tối Ưu Chống Rò Rỉ RAM 24/7**:
  - Tái cân bằng chi phí BMR phức tạp ở thế hệ sâu + nâng sức tải sinh quyển (`.flor` 96, `.myco` 48, `.vent` 18, `.seed` 72, hang sâu 96) + tối ưu O(k) `normalize_traits`, O(1) `compute_dynamic_bmr`, kiểm soát nguyên phân và O(1) `FolderSense` tăng tốc toàn bộ suite kiểm thử **5,3x**.
  - Giới hạn bộ đệm `_morph_cache`/`_svg_cache`/`_guild_cache` (1.500 mục), dọn `cache.species` đã tuyệt chủng, và `PRAGMA wal_checkpoint(TRUNCATE)` + `shrink_memory` giúp RAM chạy 24/7 phẳng ổn định trên máy chủ 1-vCPU / 1,9 GiB.
- **Đại Tu Toàn Diện GodEye Studio v5.0 (100% Đồng Bộ Số Liệu & Cây Phát Sinh Cladogram)**:
  - Sửa triệt để lỗi đếm trùng `waste_eater` và lệch số liệu giữa Header / Tab 1 / Tab 2 / Tab 3 bằng truy vấn chỉ mục phủ đơn (`idx_entities_dead`, `< 13ms` trên 15.000 dòng), hiển thị đủ 4 bậc dinh dưỡng độc lập (`Ăn cỏ • Ăn thịt • Dọn xác • Lọc cơ chất`) và trần sức chứa tệp động.
  - Viết lại hoàn toàn **Cây Phát Sinh Chủng Loại Tương Tác (`tab_lineage.js`)**: bố cục Cladogram phân tầng không chồng lấn (kéo Pan, cuộn Zoom, `+`/`−`/`Fit`, 3 chế độ xem gồm `Loài đang sống + Tổ tiên trực hệ`, nhãn đột biến `+thuộc tính` ngay trên nhánh, bảng Hồ Sơ Phân Loại khi nhấp/rê chuột).
  - Bổ sung **Bản Đồ 54 Thuộc Tính (7 Nhóm Sinh Học)** trên Tab 3 (`GET /api/traits-catalog`) và Kính Hiển Vi Việt hóa toàn bộ 54 thuộc tính kèm mô tả cơ chế.
- **Kết Quả Kiểm Định Toàn Diện `v5.0.0-alife` (100% Thực Đo)**:
  - `compileall` + `audit_alife_core.py --strict`: **PASS** (`47` tệp, `0` vi phạm AST/Sandbox/Năng lượng).
  - Toàn bộ **34/34 Unit Tests (v1–v5)**: **PASS**.
  - `audit_godeye.py --strict`: **PASS** (`avg_frame = 0,010 ms`, `state = 12,551 ms`, `lineage = 4,467 ms`, `36/36` hang phủ đầy, `0` lỗi lock SQLite trên 12 luồng đọc song song, `ΔE = 0`).
  - **Lab 5.000 Ticks (`reports/lab_5000_report.txt`)**: **0 lần tuyệt chủng**, dân số **TB `602,1` / Đỉnh `1.206` / Cuối `686`** (`408` cỏ • `167` thịt • `7` xác • `104` lọc), **49/54 thuộc tính** biểu hiện đồng thời, **IQ TB `51,8` / Max `84`**, **Shannon `H' = 3,894`**, **94 hang (L5)**, Tự Kiểm Thử **Đạt 22/24** (`100/100`), **`ΔE = 0`** trên `56.466.083` năng lượng.
  - **Lab Homeostasis 3.200 Ticks + Cú Sốc Kép (`--strict`)**: **PASS** (`100/100` điểm ở mọi mốc, **`54/54` thuộc tính đều đã bùng phát tự nhiên**, `dominant_share = 47,0%`, `shannon_h = 3,470`, `passed_self_tests = 15/16`, `ΔE = 0`).

## 11. Bản Phát Hành `v6.0.0-alife` — Lưu Bền Vững Nút Điều Khiển, Phả Hệ Chiều Sâu Dọc & Sinh Quyển 64 Thuộc Tính Biểu Sinh
- **Lưu Bền Vững 100% Mọi Nút Điều Khiển & Chống Cache Trình Duyệt (`core/runtime_controls.py`, `visualizer/server.py`, `app.js`, `tab_admin.js`)**:
  - Lưu nguyên tử mọi thiết lập (`Tốc độ 1x/5x/20x`, `Tạm dừng/Tiếp tục`, `Nhịp tick`, `Tỷ lệ đột biến`, `Mật độ thức ăn`, `Khí hậu ép/Tự động`, `Kỷ Băng Hà`) vào đồng thời SQLite `simulation_meta["runtime_controls"]` và `Ecosystem_Backup/runtime_controls.json`; tự động nạp lại khi chạy ngầm hoặc khởi động lại container; `AutoTuner` tôn trọng các thông số đã được người dùng khóa.
  - Tự động lưu các nút giao diện phía trình duyệt (`localStorage`) gồm tab đang mở, công tắc `Mùi _Pxx`/`Đường hầm`/`Nhãn hang`, mức đồ họa/hiệu ứng, chế độ cây phả hệ và giao diện Sáng/Tối.
  - Gắn HTTP header `Cache-Control: no-store, no-cache, must-revalidate` trên `/` & `/static/*` cùng query `?v=6.0.0` và đồng bộ động badge phiên bản `#brand-ver` từ máy chủ — chấm dứt hoàn toàn hiện tượng hiển thị nhầm phiên bản cũ khi tải lại trang.
- **Cây Phát Sinh Chủng Loại Chiều Sâu Dọc (`entities/speciation.py`, `entities/genetics.py`, `visualizer/queries.py`, `tab_lineage.js`)**:
  - Ghi nhận trực tiếp `parent_species_hash` ngay lúc phân bào vào `EntityRecord` + `species_parent_links` và truy ngược tổ tiên tới `16` bước, nâng tỷ lệ liên kết tổ tiên lên **`98,1–99,2%`** và đạt chiều sâu thật **`27–35` tầng**.
  - Đại tu giao diện sang **Cladogram Dọc Từ Trên Xuống (`Thủy tổ ↓ Tầng tiến hóa`)** có thước tầng bên trái, đường cong Bezier có mũi tên phân màu theo bậc dinh dưỡng, nhãn đột biến `+thuộc tính` ngay trên nhánh rơi, nút mở rộng chiều cao `560px ↔ 820px` và thanh Hồ Sơ Phân Loại chi tiết.
- **Độ Phức Tạp Sinh Học & Đa Dạng Tự Duy Trì (`64` Thuộc Tính — `8` Họ Sinh Học)**:
  - Bổ sung họ thứ 8 **`🧬 Biểu Sinh & Đa Bào` (+10 thuộc tính mới → `64` thuộc tính thực, tối đa `18` thuộc tính/cá thể)**: `epigenetic_memory` (ký ức hang giàu thức ăn), `colony_fusion` (liên kết đa bào cộng giáp/giảm BMR), `signal_grammar` (pheromone đa kênh `FOOD`/`WARN` + cổng `IF_PHER_FOOD`/`IF_PHER_WARN`), `deep_excavator` (khai quật khoáng sâu & mạch địa nhiệt `.vent`/`.myco` bằng `DIG`, `ΔE = 0`), `viral_phage_shield`, `optic_fovea`, `niche_pioneer`, `trophic_plasticity`, `symbiotic_pollen`, `apex_metabolism`.
  - Vá lỗi đóng băng thám hiểm ở sinh vật có thị giác `>= 1` trong `instinct_parser.py` (tăng Thị giác TB từ `0,51` → **`1,92/3`**), kích hoạt Red Queen `.virx` theo quy luật Kill-the-Winner (`virx_spawn_interval = 30`, hoạt động `96,1%` thời gian), và thêm áp lực vi khí hậu cục bộ cho `TUYET`/`SAMAC`/`L4–L5`.
- **Kết Quả Kiểm Định `v6.0.0-alife`**:
  - `audit_alife_core.py --strict`: **PASS** (`48` tệp, `0` vi phạm).
  - Unit tests v3–v6 (gồm `test_v60_persistent_controls_64_traits_deep_phylogeny_and_nocache`): **8/8 PASS** (tổng **35/35** toàn dự án).
  - `audit_godeye.py --strict`: **PASS** (`avg_frame = 0,016 ms`, **`state = 0,056 ms`**, `lineage = 4,683 ms`, `36/36` hang, `0` lock, `ΔE = 0`).
  - Đo thực tế 1.000–1.500 ticks: **chiều sâu phả hệ `27–35` tầng (`98,1–99,2%` liên kết)**, **Thị giác `1,92/3`**, **`DIG 13,0%`**, **`.virx` hoạt động `96,1%`**, **`43/64` thuộc tính bùng phát ở Tick 1.000**, **IQ Max `100/100`**, **Shannon `H' = 3,937`**, **`ΔE = 0`**.

## 12. Bản Phát Hành `v7.0.0-alife` — Siêu Tiến Hóa 320 Thuộc Tính, Quần Thể Hàng Nghìn Cá Thể, Phả Hệ Toàn Màn Hình & Trung Tâm Môi Trường
- **Mở Rộng 64 → 320 Thuộc Tính Sinh Học Thực Thụ (16 Họ Chuyên Sâu × 20 Thuộc Tính)** (`entities/traits_catalog.py`, `core/state_db.py`, `entities/interaction.py`, `core/engine.py`):
  - 16 họ sinh học: *Cấu Trúc Vỏ & Giáp, Vũ Khí & Săn Mồi, Giác Quan & Định Vị, Thần Kinh & Trí Tuệ, Tiêu Hóa & Enzyme, Năng Lượng & Dự Trữ, Miễn Dịch & Sinh Hóa, Độc Tố & Ngụy Trang, Nhiệt & Khí Hậu, Thủy Sinh & Áp Suất, Địa Chất & Đào Hầm, Cộng Sinh Thực Vật & Nấm, Xã Hội & Bầy Đàn, Biểu Sinh & Đa Bào, Sinh Sản & Bào Tử, Giao Tiếp & Văn Hóa*.
  - Kiến trúc tổng hợp `TraitEffectProfile` hướng dữ liệu `O(k)` lưu đệm trên từng `EntityRecord` giúp đánh giá toàn bộ 320 thuộc tính trong ~2 micro-giây (`ΔE = 0` tuyệt đối), hỗ trợ tới **28 thuộc tính/cá thể** và **28 lệnh não AI tự nhiên** (`FORAGE_MEMORY`, `SIGNAL_ALARM`, `IF_INJURED`, `IF_RICH_CAVE`, `IF_ALONE`, `IF_DEEP`).
- **Mở Rộng Sức Tải Cho Quần Thể Hàng Nghìn Cá Thể (1.000–4.000+ Cá Thể Sống)**:
  - Nâng sinh khối nền (`.flor` 140, `.myco` 72, `.vent` 28, `.seed` 110, nguồn `.food` động tối đa 3.000, trần hang cấu hình tới 160, server `20.000` tệp / `19.000` Kỷ Băng Hà, WS stream 6.000 thực thể với ưu tiên 3.600 `.cell`).
- **Phả Hệ Không Giới Hạn Chiều Sâu, Chống Nhảy Vị Trí, Hào Quang Loài Sống & Toàn Màn Hình Thông Minh (`visualizer/queries.py`, `tab_lineage.js`, `styles.css`)**:
  - Truy vấn tổ tiên bằng **SQLite Recursive CTE (`WITH RECURSIVE`)** không giới hạn số tầng, bổ sung `total_recorded_species` và `direct_children`.
  - Chống nhảy vị trí tuyệt đối (sắp xếp bất biến theo `first_tick + species_hash`, cập nhật số liệu tại chỗ khi cấu trúc cây không đổi), sửa lỗi cắt dải tầng ngang bằng vẽ toàn chiều rộng màn hình, thêm công tắc **`Gộp chuỗi đơn`** thu gọn nhánh trung gian tuyệt chủng.
  - Bật **vòng hào quang nhịp thở phát sáng** cho mọi loài đang sống, tích hợp **Chế Độ Toàn Màn Hình Phả Hệ (`⛶ Toàn màn hình`, phím `Esc` thoát)** kèm **Mini-Map tương tác** và **Ngăn Kéo Hồ Sơ Chi Tiết Loài** (chuỗi tổ tiên nhấp nhảy nhanh, 320 thuộc tính, não Brain, Chắt lọc / So sánh / Cấy +4 trực tiếp).
- **Trung Tâm Thiết Lập Môi Trường Mở Rộng (`core/runtime_controls.py`, `tab_admin.js`)**:
  - Bổ sung tốc độ **`50x`**, 12+ tham số sống lưu bền vững (`nhịp tick`, `đột biến 1–40%`, `rơi thức ăn`, `năng lượng .food`, `hệ số BMR toàn cầu 50–300%`, `chu kỳ dịch .virx`, `chu kỳ mùa`, `trần hang 24–160`, `áp lực vi khí hậu`, `tự tái khởi sinh`) cùng 4 lệnh sự kiện lớn (`🌋 Bùng Nổ Kỷ Cambri`, `🌿 Sóng Thực Vật .flor`, `🦠 Xả Dịch .virx`, `♻️ Mặc định môi trường`).
- **Kết Quả Kiểm Định `v7.0.0-alife`**:
  - `audit_alife_core.py --strict`: **PASS** (`48` tệp, `0` vi phạm).
  - Unit tests v3–v7: **9/9 PASS** (gồm `test_v70_320_traits_env_controls_and_cambrian_commands`).
  - `audit_godeye.py --strict`: **PASS** (`avg_frame = 0,038 ms`, `state = 0,088 ms`, `36/36` hang, `0` lock, `ΔE = 0`).
  - Bài đo thực tế 1.200 ticks: **đỉnh `1.451` cá thể (cuối `868`)**, **`219` loài sống đồng thời** (`5.488` dòng gen lịch sử), **`126` hang**, **chiều sâu phả hệ `44` tầng**, **`148/320` thuộc tính bùng phát đồng thời**, Thị giác **`1,64/3`**, Tư duy `IF_*` **`95,4%`**, `DIG` **`94,9%`**, **Shannon `H' = 4,728`**, điểm **`100/100`**, **`ΔE = 0`**.

## 13. Đột Phá `v8.0.0-alife` — Hệ Gen 1.024 Allele (32 Lĩnh Vực × 24 Hợp Lực Epistasis), Mạng Hành Lang Giao Thoa (Ecotone & Xuyên Tầng), Chuyển Gen Ngang HGT (`.plsm`) & Chuẩn Hóa UI Khoa Học
- **Hệ Gen Đa Tầng & 1.024 Allele Sinh Học Có Thật (`entities/traits_catalog.py`, `entities/traits_v8_data.py`, `entities/creature.py`, `entities/genetics.py`)**:
  - Mở rộng từ 320 lên đúng **`1.024` allele cơ học duy nhất** chia trên **`32` lĩnh vực sinh học × `32` allele/lĩnh vực** cùng **`24` Phức Hệ Hợp Lực Gen (Epistasis Synergies)** mang lại thưởng số nguyên thật khi sinh vật tổ hợp đa lĩnh vực (`ΔE = 0`).
  - Nâng cấp cấu trúc ADN đa tầng: **Độ bội nhiễm sắc thể (`ploidy 1n–3n`)**, **6 Con đường chuyển hóa (`METABOLIC_PATHWAYS`)**, **Mạng Điều Hòa Biểu Sinh (`reg_switches` GRN)**, mở rộng não bản năng lên **32 toán tử tiến hóa** (`CROSS_BRIDGE`, `ABSORB_PLASMID`, `IF_BRIDGE`, `IF_PLASMID`) và chỉ số **Phức Hợp Hệ Gen (`GCI 0–100`)**.
  - Tối ưu O(1) chỉ mục kề cây thư mục (`children_by_parent`) và đồ thị hành lang (`corridor_adj`) trong `core/state_db.py`, giúp tốc độ truy vấn GodEye trên 15.000 thực thể đạt **`0.011 ms`**.
- **Mạng Môi Trường Trung Gian & Hành Lang Nối Chéo (`environment/corridor_manager.py`)**:
  - Bảng `corridors` chuyên biệt trong SQLite WAL kết nối 3 loại cầu sinh thái: **Vùng Chuyển Tiếp Giao Thoa (`CROSS_BIOME` — sinh cảnh trung gian `ECOTONE` giữa 2 biome độc lập)**, **Hầm Đứt Gãy Xuyên Tầng (`CROSS_TIER` — nối chéo giữa các tầng L1–L5 khác nhánh)**, và **Hầm Chéo Sinh Học Do Sinh Vật Đào Thông (`BIO_EXCAVATED`)**, kèm khuếch tán Pheromone qua cầu, lai chéo liên loài tại `ECOTONE` và dọn sạch tự động hành lang mồ côi khi sập/xóa hang.
- **Phân Hệ Chuyển Gen Ngang HGT Qua Plasmid (`.plsm`) (`entities/epigenetics_hgt.py`)**:
  - Sinh vật phức hợp hoặc sống tại `ECOTONE` kết tinh bào tử di truyền **`.plsm`** (trích hoàn toàn từ ngân sách năng lượng hiện có — **`ΔE = 0`**) mang 1–3 allele thích nghi + mô-típ tư duy; sinh vật khác hấp thụ qua `ABSORB_PLASMID` hoặc tiếp nhận tự nhiên để tích hợp gen ngang.
- **Giao Diện GodEye Studio v8.0 Đồng Bộ, Sửa Lỗi Tràn Mép & Chuẩn Hóa Thuật Ngữ Học Thuật (`visualizer/static/`)**:
  - Khắc phục triệt để lỗi tràn mép phải ở Tab 3 (`.glass-card { min-width: 0; overflow: hidden; }`, `.span-full`, lưới 2 cột gọn tới `1679px` và 3 cột ở `>=1680px`).
  - Chuẩn hóa toàn bộ thuật ngữ sinh học Việt hóa chuyên nghiệp; vẽ trực quan **Vùng Giao Thoa hình lục giác phát quang**, **Hành Lang Nối Chéo Bezier chuyển động** và **Plasmid `.plsm` xoắn kép** trên Canvas + Mini-Map; nâng cấp **Atlas 1.024 Allele (32 lĩnh vực)** có bộ lọc 3 chiều + bảng **24 Hợp Lực Gen (Epistasis)**; gia cố bắt ngoại lệ SQLite retry, tự phục hồi cấu hình lỗi và exponential-backoff WebSocket.
- **Kiểm Định Thực Đo `v8.0.0-alife`**:
  - `audit_alife_core.py --strict`: **`51` tệp, `0` vi phạm**; `JS_SYNTAX_CHECK: ALL PASS`; **`10/10` unit tests PASS**; `audit_godeye.py --strict`: **PASS (`avg_frame=0.011 ms`, `state=0.031 ms`, `lineage=9.903 ms`, `0` lock, `ΔE=0`)**.
  - Bài Lab 600 ticks thực tế: **đỉnh `1.798` cá thể**, **`231` loài sống** (`6.833` lịch sử, sâu **`28` tầng**), **Shannon `H' = 5.156`**, **`GCI TB = 97.3/100`**, **`IQ TB = 98.9/100`**, **Thị giác `2.63/3`**, **`294` allele biểu hiện đồng thời / `1.022/1.024` (99.8%) đã tiến hóa trên `32/32` lĩnh vực**, **`23/24` hợp lực Epistasis**, **`18` hành lang (`54.716` lượt di cư)**, **`2.883` ca HGT `.plsm`**, **`7.952` cá thể lai giao thoa**, **điểm `100/100`**, **`ΔE = 0`**.

## 14. Nâng Cấp `v8.1.0-alife` — Liên Kết Chéo Theo Độ Gần Không Gian & Ưu Tiên Cùng Tầng, Địa Hóa Vi Sinh Cảnh & Giải Phẫu 12 Cơ Quan
- **Động Cơ Liên Kết Chéo Thông Minh Theo Độ Gần & Cùng Tầng (`environment/corridor_manager.py`)**:
  - Hàm trọng số không gian `compute_proximity_weight(a, b)`: 2 sinh cảnh liền kề trên vòng địa lý (`RUNG–BIEN–SAMAC–HANG–DAM–TUYET`) tăng xác suất **`×4,8`** và **cùng cấp độ sâu (`L2↔L2`, `L3↔L3`, `L4↔L4`, `L5↔L5`)** tăng **`×3,8`** (tổng ưu tiên **`×18,2`** so với cặp xa khác tầng), nâng trần lên **`36` hành lang** và khởi tạo sẵn **12 liên kết** (toàn bộ 6 cặp `ECOTONE` liền kề L1 + 4 cầu chéo cùng tầng L2 + 2 hầm đứt gãy xuyên tầng).
  - Bố cục hình học thông minh trên `canvas_universe.js`: tự động đặt 6 sinh cảnh L1 đúng thứ tự vòng địa lý và đặt từng buồng `ECOTONE` ngay tại **trung điểm phân giác giữa 2 sinh cảnh được nối**, phân biệt màu trực quan cầu **Giao Thoa (`CROSS_BIOME`)**, **Cùng Tầng (`SAME_TIER`)**, **Đào Thông (`BIO_EXCAVATED`)** và **Xuyên Tầng (`CROSS_TIER`)**.
- **Chi Tiết Sinh Học Khổng Lồ Sau Mốc 1.024 Allele**:
  - **Giải Phẫu 12 Hệ Cơ Quan Động (`visualizer/morphology.py` + `morphology_v2.js`)**: dịch trực tiếp 1.024 allele + độ bội `1n/2n/3n` + con đường chuyển hóa + hợp lực Epistasis thành hình ảnh thực trên Canvas 60 FPS & SVG: nhân đa bội (`1n/2n/3n`), bào quan màu theo chuyển hóa, lá chắn lục giác CRISPR, vây thủy động lực, râu cảm biến điện–hóa, vòng Plasmid xoay quanh tế bào, điểm phát quang photophore và ngôi sao Hợp lực Epistasis.
  - **Hồ Sơ Kiểu Hình 10 Trục Sinh Lý (`entities/phenotype.py` + `inspector.js`)**: hiển thị 10 thanh năng lực sinh học (Phòng thủ, Săn mồi, Giác quan, Thần kinh/GCI, Chuyển hóa, Miễn dịch, Giao thoa, HGT, Ẩn sinh, Cộng sinh), danh sách cơ quan giải phẫu và ổ sinh thái tối ưu ngay trong Kính Hiển Vi.
  - **Địa Hóa Vi Sinh Cảnh (`environment/biome_manager.py`) & 14 Hậu Tố Dưỡng Chất (`core/validator.py`, `environment/spawner.py`)**: mỗi hang có hồ sơ vi hóa học 5 chiều (`Nhiệt độ °C`, `pH`, `Độ mặn %`, `Khoáng chất`, `Oxy hòa tan`) phản hồi theo `.flor`/`.vent`/`.dung` và pha trộn thực sự tại `ECOTONE`, cùng `14` loại dưỡng chất `.food_<hậu tố>`.
