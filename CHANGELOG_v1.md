# CHANGELOG — A-Life Ecosystem `v1.0.0-alife` & GodEye Studio

Ngày phát hành: `2026-11-21`  
Tag: `v1.0.0-alife` | Nhánh chính: `main` | Nhánh đóng băng: `backup/v1.0.0-final`

---

## 1. Tổng quan Kiến trúc & 5 Đột phá Đã Triển khai

1. **Web GodEye Studio (`dashboard.py`, `visualizer/server.py`, `visualizer/queries.py`, `visualizer/static/`)**:
   - Giao diện Material Design 3 Dark Sci-Fi Glassmorphism chạy độc lập tại `http://127.0.0.1:8765` (FastAPI + WebSocket `/ws/universe` + REST `fetch`), kết nối Read-Only (`?mode=ro`, `PRAGMA query_only=ON`) tới `manifest.sqlite3` WAL.
   - Tối ưu **SQLite JSON1 Zero-Copy Frame** (`get_universe_frame_json()` + `WHERE +is_dead = 0`) đạt **`9.446 ms` trung bình** (`max 13.395 ms < 15.0 ms`) cho `3.500` thực thể trên DB `15.000` bản ghi (`216.268 bytes`/frame).
   - HTML5 Canvas 2D hỗ trợ Zoom/Pan, LOD (Macro particles ↔ Microscope DNA khi zoom `>= 1.15x`), Pheromone `_Pxx` & Density Heatmap overlay, và biểu đồ nhiệt động lực học thời gian thực.

2. **Động cơ Hình thái Học Tiến hóa từ DNA (`visualizer/morphology.py`, `visualizer/static/morphology_renderer.js`)**:
   - Giải mã trực tiếp `species_hash`, `vision` (`0–3`), `max_ap` (`1–5`), `digest`, `efficiency_pct` (`10–80`) và `toxic_hash` thành hình hài sinh vật trên Canvas và SVG Hóa thạch (ăn cỏ có miệng hút xanh lục, ăn thịt có răng nanh đỏ rực, dọn rác có tua/xúc tu tím neon/nâu vàng, loài độc có gai phòng thủ & chấm cảnh báo).

3. **3 Bản vá Thực chiến trên Windows (`core/warden.py`, `core/config.py`, `core/state_db.py`, `environment/biome_manager.py`)**:
   - Khóa chính `folder_id` bất biến trong SQLite + sync hậu tố `_Pxx` từ L5 → L1 mỗi 100 ticks kèm bắt an toàn `PermissionError`/`OSError`, kết hợp `_folder_cache` tránh nghẽn syscall `resolve()`.
   - Hỗ trợ 3 chế độ lưu trữ: `ramdisk` (ưu tiên `R:\Ecosystem`, tự fallback về `local_sandbox`), `local_sandbox` (`./Ecosystem_Workspace/`, bảo vệ disk `< 5%` kết hợp ngưỡng `local_sandbox_min_free_mb = 1024`), và `memory_lab`.
   - `WorldMemoryCache` đồng bộ 1 transaction SQLite WAL/tick, tách `INSERT OR REPLACE` khỏi `UPDATE` không đụng chỉ mục, dùng `orjson` với fallback `json` chuẩn.

4. **Bảo tàng Hóa thạch & Cây Gia Phả Loài (`entities/speciation.py`)**:
   - Phân loại loài theo `species_hash` & vector Gen, chỉ công nhận loài mới khi bền vững qua `>= 3` thế hệ, xuất SVG hóa thạch khi loài tuyệt chủng hoặc đạt đỉnh trong cửa sổ trượt `10.000` ticks.

5. **Kính Hiển Vi Tương tác & Bảng God Controls (`god_commands`)**:
   - Click sinh vật trên Canvas xem DNA JSON, `brain`, BMR, năng lượng, bố–mẹ và đồng loại qua `fetch('/api/creature/{id}')`.
   - Nút Pause/Resume, tốc độ `1x/5x/20x`, rải `.food`, ép khí hậu, kích hoạt Kỷ Băng Hà và Snapshot thủ công ghi vào bảng `god_commands` tách biệt để UI không bao giờ chạm tệp vật lý.

---

## 2. 10 Chuẩn hóa Kỹ thuật Bất khả Xâm phạm

- **Đuôi tệp `^[a-z]{4}$`**: Chuẩn hóa `.vir` thành `.virx`; toàn bộ nhóm lõi (`.cell`, `.food`, `.dung`, `.pher`, `.virx`) và vật chất trơ (`.dfhd`, `.toxn`, `.bone`) tuân thủ 4 ký tự thường.
- **Bảo toàn Năng lượng Số nguyên Tuyệt đối (`core/energy_ledger.py`)**: Phương trình `E_cur == E_init + E_spawn - E_bmr - E_digest - E_evap` dùng chia nguyên `//` (0 float) đạt `delta == 0` xuyên suốt mọi Lab và Snapshot Recovery.
- **Độc lập 3 Pha (`core/engine.py`)**: Pha 1 không I/O đĩa; Pha 2 `random.shuffle` + ưu tiên `max_ap` + cờ `IS_DEAD` chống Zombie; Pha 3 gom lô 500 I/O + 1 transaction SQLite WAL.
- **Kiểm soát Tiến hóa Tự nhiên & An toàn Hệ điều hành**: Không AI bảo hộ bẫy bản năng; trần cứng `20.000` tệp, Kỷ Băng Hà `BMR x 10` ở `19.000` tệp, Vùng đệm Sinh tồn `500 → 1.000` (10 ticks), mở khóa Vùng Đất Chết (`500` rác) cho loài đột biến `digest`, Snapshot nguyên tử `.zip` mỗi `5.000` ticks và Graceful Shutdown `SIGINT`/`SIGTERM`.

---

## 3. Kết quả Kiểm định Thực đo (`v1.0.0-alife`)

| Hạng mục Kiểm định | Kết quả Thực đo | Trạng thái |
| :--- | :--- | :--- |
| **AST & Code Rules (`tools/audit_alife_core.py --strict`)** | `33` tệp kiểm tra, `0` vi phạm (0 hàm `>120` dòng, 0 `elif >15`, 0 float ledger, 0 `except Exception: pass`) | PASS |
| **Unit Tests (`python -m unittest discover -s tests -v`)** | `21/21` test pass (`164.631s`, bao gồm Phase 1–3) | PASS |
| **Lab 1: Vật lý 1.000 ticks (`local_sandbox`)** | `avg = 32.532 ms/tick`, `delta = 0`, `26/26` SHA-256 hợp lệ tại `t50`, chặn traversal & tường L5 | PASS |
| **Lab 2: Tiến hóa 5.000 ticks (`memory_lab`)** | Sống trọn `5.000` ticks (`peak_cells = 107`), `21` loài xác nhận, `21` hóa thạch, đủ 3 bậc dinh dưỡng (`herbivore`, `predator`, `scavenger`), `avg = 12.504 ms/tick`, `delta = 0` | PASS |
| **Lab 3: Thảm họa & Khôi phục** | Kỷ Băng Hà: `peak = 20.000 → 11.370`; Tamper SHA-256: `10/10 → .dung` (`delta = 0`); Survival Buffer: `434` (`1000 → 500`); Wasteland: `499 < 500`; Recovery: `t3 → t18` (`delta = 0`) | PASS |
| **Lab 4a: GodEye Audit (`tools/audit_godeye.py --strict`)** | DB `15.000` dòng: `avg_frame_ms = 9.446 ms` (`max = 13.395 ms < 15 ms`), `state_ms = 0.411 ms`, `lineage_ms = 0.636 ms`, `0` lỗi lock trên `12` luồng RO + REST/WS + `RAIN_FOOD` (`delta = 0`), dual launcher exit `0` | PASS |
| **Lab 4b: Stress 10.000 ticks (`tools/lab_full_stress.py`)** | `10.000` ticks trong `169.24s` (`avg = 16.924 ms/tick`), `peak_files = 2.382`, `968` lượt đọc RO (`0` lỗi), `2` snapshot nguyên tử (`Tick_5000.zip`, `Tick_10000.zip`), `peak_py_mem = 5.63 MB`, `delta = 0` | PASS |
