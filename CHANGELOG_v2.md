# CHANGELOG — A-Life Ecosystem `v2.0.0-alife` (Genesis & Darwin Edition)

Ngày phát hành: `2026-11-21`  
Tag: `v2.0.0-alife` | Nhánh chính: `main` | Nhánh đóng băng: `backup/v2.0.0-final`  
Mốc đóng băng trước nâng cấp: `backup/pre-v2` (`v1.0.0-alife`)

---

## 1. Bảng Đối Chiếu Chẩn Đoán & Sửa Tận Gốc 3 Lỗi Từ `v1.0.0-alife`

| Lỗi thực tế trên v1 | Nguyên nhân gốc rễ đo được (`lab_v2_diagnose.py`) | Giải pháp triệt để ở v2 | Kết quả thực đo sau nâng cấp |
| :--- | :--- | :--- | :--- |
| **1. Tuyệt chủng sớm quanh Tick 950–1.486 dù còn >1.200 `.food`** | `_resolve_move` đổi `src.folder_id` trực tiếp trước khi gọi `WorldMemoryCache.upsert_entity(src)` → `old is src` nên `folder_entities[old_fid]` không bao giờ xóa ID cũ. Toàn bộ hang L1 phình giả lên `490–500/500` (`4.117` ghost IDs), khóa hết thức ăn & sinh sản L1. | Tách bản đồ `entity_folder` bất biến trong `core/state_db.py`, giữ nguyên `instinct_parser.py` mù 100%, nới nhẹ mùa `DROUGHT`/`WINTER`, miễn `.virx` 80 ticks đầu, thêm Pháp y Tuyệt chủng + `auto_reseed_on_extinction`. | `extinct_tick = None`, **`live_cells = 73` tại Tick 3.000**, **`ghosts_3k = 0`**, `deltas = [0, 0, 0, 0]` |
| **2. Không có hang mới được đào (`DIG`) sâu xuống L2–L5** | `STARTER_GENOMES` v1 có `0/4` chủng mang `DIG` (`dig_count=2` ngẫu nhiên sau 1.500t ở `seed=42`); thiếu metadata đào hang & luồng sự kiện `recent_fx`. | Bổ sung 2 chủng Thủy tổ mang gen `DIG + MOVE_DOWN`, lưu `created_tick` & `dug_by_species` trong `folders`, phát sự kiện `DIG_SUCCESS` & `DIG_L5_WALL` qua `recent_fx`. | **`dig_success = 52` hang mới đào**, **`max_level = 5`** (xuống tận tầng đá gốc L5) |
| **3. Hang `L1 TUYET` báo `485–490/500` tệp nhưng trống trơn trên Canvas** | Do `486` ghost IDs đẩy `L1_TUYET` lên `490/500` khi thực chất chỉ còn `4` thực thể; truy vấn `LIMIT` thiếu `UNION ALL` ưu tiên hang ít tệp và bố cục `(nx-0.5)` xếp ô vuông thô. | Dọn `0` ghost IDs, viết `_fair_entity_sql()` dùng `UNION ALL` SQLite JSON1 phân bổ đều mọi hang `< 15 ms`, và nâng cấp Canvas dùng Xoắn Vàng Cực trong cây hướng tâm chống chồng lấn. | **`36/36` hang có mặt** trên frame 15.000 dòng, **`avg_frame_ms = 5.523 ms`**, 0 hang trống ảo |

---

## 2. Tính Năng Mới Nổi Bật Ở `v2.0.0-alife`

- **Ngân Hàng Gen Bền Vững (`core/gene_bank.py`, `Ecosystem_Backup/gene_bank.sqlite3`)**: Chắt lọc lưu nhánh Gen trực tiếp từ cá thể hoặc loài kèm SVG xem trước, gắn yêu thích, xuất/nhập `.json`, **bền vững qua mọi lần `RESET_UNIVERSE`**.
- **Điều Khiển Vũ Trụ Toàn Diện (`god_commands`)**: Bổ sung `RESET_UNIVERSE` (tùy chọn tự động backup `.zip`, chọn khởi tạo ngẫu nhiên hoặc từ 1–4 nhánh Ngân hàng Gen), `RESEED_GENESIS`, `INJECT_LINEAGE`, `RECOVER_SNAPSHOT` nóng (an toàn cả khi `dashboard.py` đang giữ kết nối `?mode=ro` trên Windows), và `UPDATE_LIVE_SETTINGS` — tất cả bảo toàn **`delta == 0`**.
- **8 Chỉ Số Sinh Thái Chuyên Sâu (`entities/ecology_metrics.py`)**: Shannon $H'$, tháp dinh dưỡng 4 bậc (kèm *Ăn rác đột biến*), độ phức tạp DNA TB & `% gen DIG`, tỷ lệ Sinh/Tử 100 ticks, độ sâu thế hệ & hang `L1–L5`, rác & Vùng Đất Chết, Top 5 `brain`, và Điểm Sức Khỏe 0–100 + nhận định tiếng Việt.
- **Telemetry Thật Không Fake 0% (`core/telemetry.py`)**: Dùng Windows `WinDLL("kernel32")` / `WinDLL("psapi")` đo CPU hệ thống (`GetSystemTimes`), CPU Engine (`GetProcessTimes`), RAM WorkingSet MB (`GetProcessMemoryInfo`), `phase1_ms` / `phase2_ms` / `phase3_ms`, TPS, WAL KB và WS KB/s.
- **GodEye Studio v2 (`visualizer/server.py`, `visualizer/static/`)**: 100% Tiếng Việt, Responsive 4 màn hình (`>=1440px`, `1024–1439px`, `768–1023px`, `<768px` chạm Pan/Pinch), nút **Sáng / Tối (`Light / Night`) Icon SVG**, 5 Tab Lazy-Render (`Vũ Trụ Trực Tiếp`, `Phả Hệ & Chắt Lọc Gen`, `Sinh Thái & Chỉ Số`, `Hiệu Năng & FPS`, `Quản Trị, Reset & Sao Lưu`).

---

## 3. So Sánh Số Liệu Thực Đo (`v1.0.0` → `v2.0.0`)

| Cổng Kiểm Định | `v1.0.0-alife` | `v2.0.0-alife` |
| :--- | :--- | :--- |
| **AST & Code Audit (`audit_alife_core.py --strict`)** | `33` tệp, `0` vi phạm | **`38` tệp, `0` vi phạm** |
| **Unit Tests (`unittest discover -s tests -v`)** | `21/21` OK (`164.63s`) | **`27/27` OK (`362.69s`)** |
| **GodEye 15k Query (`audit_godeye.py --strict`)** | `avg = 9.446 ms`, `max = 13.395 ms` | **`avg = 5.523 ms`, `max = 7.095 ms`, `36/36` hang** |
| **Sống bền mặc định & Đào hang (`lab_v2_soak.py`)** | `extinct_tick = 950`, `dig = 2`, `4.117` ghost IDs | **Tick `3.000` còn `73` tế bào, `dig = 52`, `max_level = 5`, `232` loài, `0` ghost** |
| **RAM / Bảo toàn Năng lượng** | Chưa đo Engine RAM (`psutil` thiếu) | **Engine RAM `33.72 MB` thật, `deltas = [0, 0, 0, 0]` qua Reset/Inject/Recover** |
