# A-Life Ecosystem (`v1.0.0-alife`) + GodEye Studio

Hệ sinh thái Nhân tạo (Artificial Life) dựa trên tệp tin & thư mục thực tế với các định luật vật lý số nguyên bất khả xâm phạm (`delta == 0`), trọng tài Sandbox **The Warden**, SQLite WAL Lock-Free, Kỷ Băng Hà 19.000 tệp, và giao diện **GodEye Studio** (FastAPI + WebSocket + HTML5 Canvas 60 FPS có Động cơ Vẽ Hình Dạng Loài Tiến Hóa trực tiếp từ DNA).

---

## 1. Cài đặt nhanh

Yêu cầu Python 3.10+ (đã kiểm chứng trên Windows với Python 3.10.11 & FastAPI/Uvicorn/WebSockets/httpx):

```powershell
pip install -r requirements.txt
```

*(Tùy chọn tăng tốc: `pip install orjson psutil` — nếu chưa cài, hệ thống tự fallback mượt sang `json` chuẩn và Windows `GetSystemTimes`.)*

---

## 2. Chế độ Lưu trữ & Cách Chạy

Hệ thống hỗ trợ 3 chế độ lưu trữ trong `settings.json` hoặc qua cờ `--mode`:

1. **`ramdisk` (Mặc định):** Ưu tiên ổ đĩa ảo `R:\Ecosystem`. Nếu máy chưa gắn ổ `R:\`, hệ thống tự động fallback an toàn về `local_sandbox` mà không sập.
2. **`local_sandbox`:** Chạy trực tiếp với tệp vật lý trong `./Ecosystem_Workspace/`.
3. **`memory_lab`:** Giữ nguyên 100% kiểm tra đường dẫn The Warden & SQLite WAL nhưng ảo hóa thư mục thực thể trong RAM — lý tưởng cho kiểm thử hàng nghìn ticks tốc độ cao mà không mòn SSD.

### Khởi chạy 1 chạm (Engine + GodEye Studio)
```powershell
.\run_alife.bat
```
Hoặc qua Python CLI:
```powershell
# Chạy vũ trụ kèm giao diện web GodEye tại http://127.0.0.1:8765
python main.py --with-dashboard

# Chạy chế độ memory_lab tốc độ cao
python main.py --mode memory_lab --fast --with-dashboard

# Chỉ bật trình quan sát GodEye độc lập (Read-Only WAL)
python dashboard.py --db ./Ecosystem_Workspace/manifest.sqlite3 --open-browser

# Khôi phục vũ trụ từ bản Snapshot nguyên tử .zip
python main.py --recover-zip ./Ecosystem_Backup/Ecosystem_Tick_5000.zip --with-dashboard
```

Bấm `Ctrl+C` để thực hiện **Graceful Shutdown**: Engine hoàn tất Pha 3 hiện tại, đồng bộ đĩa/SQLite WAL và ngủ đông an toàn.

---

## 3. Đọc Hình Dạng Sinh Vật Tiến Hóa trên GodEye

Mỗi sinh vật `.cell` được **Procedural Morphology Engine** (`visualizer/morphology.py` & `morphology_renderer.js`) vẽ tự động từ DNA JSON:

| Gen / Trạng thái | Đặc điểm Hình thái trên Canvas |
| :--- | :--- |
| **`species_hash`** | Bảng màu HSL đặc trưng loài & đối xứng cơ thể (`radial` hoặc `elongated`) |
| **`vision` (`0–3`)** | `0`: tế bào mù trơn nhẵn • `1–2`: 2 mắt phát sáng • `3`: cụm 4 mắt kép + vòng radar quét |
| **`max_ap` (`1–5`)** | Số lượng tiêm mao / đuôi roi vẫy theo tốc độ (`2` đến `10` chi) |
| **`digest`** | `.food`: miệng hút xanh lục • `.cell`: cặp răng nanh đỏ rực • `.dung`: vòng tua nâu vàng • rác đột biến (`.dfhd`, `.toxn`): xúc tu phát quang tím neon |
| **`efficiency_pct`** | Độ dày thành tế bào & độ sáng nhân năng lượng bên trong |
| **`toxic_hash`** | Mọc gai nhọn phòng thủ quanh thân + chấm cảnh báo vàng sinh học |
| **Vật chất khác** | `.food`: tinh thể lam xoay • `.dung`: mảnh hữu cơ • `.virx`: thực khuẩn thể lục giác đỏ có gai • `.pher`: vầng sương & lớp phủ nhiệt `_Pxx` |

*Mẹo sử dụng Canvas:* Cuộn chuột để **Zoom** vào bất kỳ thư mục L1–L5 nào — khi phóng gần (`>= 1.15x`), GodEye tự chuyển từ chế độ hạt năng lượng (**Macro LOD**) sang chế độ **Kính Hiển Vi DNA**. Click vào từng sinh vật để soi bảng giải phẫu DNA, mảng `brain`, bố–mẹ và đồng loại.

---

## 4. Bộ Kiểm Định Khoa Học & Unit Tests

```powershell
# Unit Tests (Phase 1 & Phase 2)
python -m unittest discover -s tests -v

# Kiểm toán tĩnh AST, số nguyên năng lượng & Lock-Free Observer
python tools/audit_alife_core.py --strict

# Lab 1: Vật lý & Bảo toàn năng lượng 1.000 ticks
python tools/lab_physics_verify.py

# Lab 2: Tiến hóa 5.000 ticks
python tools/lab_evolution_sim.py --ticks 5000

# Lab 3: Kỷ Băng Hà 19k, SHA-256 Tamper, Buffer 10 ticks, Wasteland & Recovery
python tools/lab_catastrophe_stress.py

# Lab 4a & 4b: GodEye Read-Only Benchmark (<15ms/15k dòng) & Stress 10.000 ticks
python tools/audit_godeye.py --strict
python tools/lab_full_stress.py
```
