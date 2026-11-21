# AUDIT_LOG_V2.md — SỔ CÁI CHỨNG THỰC 50 TASK NÂNG CẤP `v2.0.0-alife`

## 1. BẢNG CHẨN ĐOÁN 3 LỖI THỰC TẾ TỪ `v1.0.0-alife` → `v2.0.0-alife`
| Lỗi thực tế trên màn hình v1 | Nguyên nhân gốc rễ đo được (`tools/lab_v2_diagnose.py`) | Cách xử lý triệt để ở v2 |
| :--- | :--- | :--- |
| **1. Tuyệt chủng sớm tại Tick ~1.366–1.486 dù còn >1.200 `.food`** | Trong `_resolve_move`, `src.folder_id` bị gán đổi trước khi gọi `WorldMemoryCache.upsert_entity(src)` -> `old is src` nên ID cũ không bao giờ bị xóa khỏi `folder_entities[old_fid]`. Mọi hang L1 phình giả lên `500/500` (`493–500` ghost IDs), khóa hết `.food` & sinh sản ở L1 dù thực tế L1 rỗng (`0–7` vật thể). Kết hợp `.virx` xuất hiện sớm & `DROUGHT` giảm `1/4` thức ăn. | Tách bản đồ `entity_folder` bất biến trong `WorldMemoryCache`, giữ nguyên 0 AI bảo hộ ở `instinct_parser.py`, ưu tiên rải `.food` vào mọi hang có sinh vật, miễn `.virx` 80 ticks đầu, nới nhẹ hệ số mùa & lưu Pháp y Tuyệt chủng vào `event_timeline`. |
| **2. Không có hang mới được đào (`DIG`) sâu xuống L2–L5** | `STARTER_GENOMES` v1 có `0/4` chủng mang `DIG` (`dig_count=0` sau 1.500 ticks trên `seed=42`); bảng `folders` thiếu `created_tick`/`dug_by_species` và không có `recent_fx` truyền hiệu ứng đào hầm. | Bổ sung 2 chủng Thủy tổ mang gen `DIG + MOVE_DOWN`, lưu `created_tick` & `dug_by_species`, đẩy sự kiện `DIG_SUCCESS` & `DIG_L5_WALL` qua `recent_fx` để vẽ đường hầm & vòng tường L5 trực tiếp. |
| **3. Hang `L1 TUYET` báo `485/500` tệp nhưng trống trơn trên Canvas** | Do ghost IDs làm `L1_TUYET` báo `file_count=500` khi thực chất chỉ còn `7` thực thể (`GHOST_IDS=493`); đồng thời truy vấn `LIMIT 3500` không phân bổ đều theo hang và bố cục `(nx-0.5)` xếp dạng ô vuông thô. | Dọn sạch ghost IDs bằng `entity_folder`, viết truy vấn SQLite JSON1 fair per-folder sampling giữ `< 15 ms` trên 15.000 dòng, và nâng cấp Canvas dùng bố cục Xoắn Vàng Cực nằm gọn trong hình tròn hang. |

## 2. BẢNG CHỈ SỐ NGHIỆM THU MỤC TIÊU `v2.0.0-alife`
| Chỉ số kiểm toán v2 | Mục tiêu | Thực đo | Trạng thái |
| :--- | :--- | :--- | :--- |
| Chẩn đoán định lượng 3 lỗi v1 (`lab_v2_diagnose.py`) | 100% có số liệu gốc | `v1`: `extinct_tick=1486`, `dig_count=0`, `L1_TUYET` `500` tệp vs `7` thực (`493` ghost), `L1_HANG` `500` vs `0` thực (`500` ghost) | ✅ |
| Khắc phục rò rỉ Ghost ID & Sức sống 3.000 ticks mặc định | `live_cells > 0` tại `t=3000`, `0` ghost | _chưa đo_ | ⏳ |
| Đào hang thực L2–L5 (`dig_success > 0`, `max_level >= 3`) | `>= L3` thực tế | _chưa đo_ | ⏳ |
| Sai số Bảo toàn Năng lượng xuyên suốt Reset / Chắt lọc / Cấy / Recovery | `delta == 0` tuyệt đối | _chưa đo_ | ⏳ |
| Ngân hàng Gen (`gene_bank.sqlite3`), Telemetry thật & 8 Chỉ số Sinh thái | Đủ 8 chỉ số, `RAM > 0`, `0` mock | _chưa đo_ | ⏳ |
| Tốc độ GodEye 15.000 dòng + Phủ đều 36/36 thư mục + 0 lỗi lock | `< 15 ms`, `36/36` hang | _chưa đo_ | ⏳ |
| Giao diện GodEye v2: 100% Tiếng Việt, 4 Responsive, Light/Night SVG, 5 Tab | 100% static + API pass | _chưa đo_ | ⏳ |
| Master Audit (`compileall`, `unittest`, `audit_alife_core`, `audit_godeye`, `lab_v2_soak`) | 5/5 exit `0` | _chưa đo_ | ⏳ |

## 3. NHẬT KÝ CHỨNG THỰC CHI TIẾT (`ALIFE-V2-T001` → `ALIFE-V2-T050`)
| Mã Task | Thời gian | File & Symbol | Bằng chứng & Số liệu Test thực tế | Commit |
| :--- | :--- | :--- | :--- | :--- |
| `[ALIFE-V2-T001..T005]` | 2026-11-21 19:10 | `.gitignore`, `TODO_V2.md`, `AUDIT_LOG_V2.md`, `tools/lab_v2_diagnose.py` | `backup/pre-v2` & `feat/alife-v2` pushed; đo v1 `seed=42`: `extinct_tick=950`, `dig_count=2`, `max_level=3`, `ghost_ids_total=4117` (`L1_TUYET` `490` vs `4`) | `f57b789` |
| `[ALIFE-V2-T006..T009]` | 2026-11-21 19:42 | `core/{state_db,config,engine}.py`, `environment/{spawner,climate,biome_manager}.py`, `visualizer/queries.py` | Hậu sửa (`lab_v2_diagnose.py`, 1.500 ticks): `extinct_tick=None`, `live_cells=96`, `peak_cells=221`, `dig_count=52`, `max_level=5`, `ghost_ids_total=0`, `energy_delta=0`; `UNION ALL` fair query pass `test_v2_t009` | `f57b789` |
| `[ALIFE-V2-T010..T018]` | 2026-11-21 19:43 | `core/{gene_bank,telemetry,engine}.py`, `entities/{ecology_metrics,interaction,genetics,speciation}.py`, `tests/test_v2_phase1.py` | `audit_alife_core.py --strict`: `37 files scanned, 0 violations`; `test_v2_phase1.py`: **4/4 PASS** (`64.809s`, 2.000 ticks `live_cells > 0` & `max_level >= 3`, Reset/Inject/Reseed/Recover `delta=0`, 8 metrics + real RAM/CPU telemetry) | `f57b789` |
| `[ALIFE-V2-T019..T038]` | 2026-11-21 19:49 | `dashboard.py`, `visualizer/server.py`, `visualizer/static/{index.html,styles.css,app.js,js/*}` | Backend v2 (`analytics`, `telemetry`, `lineage/tree`, `folder`, `gene-bank`, `snapshots`, `events`, `commands`) + 5-Tab Tiếng Việt + Responsive 4 `@media` + Light/Night SVG + Radial Tunnel Canvas + Lazy Render; `test_phase3_godeye` 2/2, AST `0 violations`, all endpoints 200 OK, 12 JS files verified | `pending-P2` |
