# A-Life Ecosystem (`v3.0.0-alife` — Self-Balancing & Polymorphic Coevolution Edition) + GodEye Studio v3

Hệ sinh thái Nhân tạo (Artificial Life) dựa trên tệp tin & thư mục thực tế với định luật bảo toàn năng lượng số nguyên tuyệt đối (`ΔE = 0`), trọng tài Sandbox **The Warden**, vật chất đa hình có hậu tố tiến hóa (`.food_alga`, `.food_nect`, `.food_crys`, `.food_spor`, `.food_biof`, `.food_fert`), 6 thuộc tính tiến hóa nổi sinh (`armor`, `ferocity`, `antitoxin`, `chemosynthesis`, `cold_resist`, `keen_sense`), **Bảng Phong Thần Hồi Sinh Tuyển Chọn Giống Ưu Tú**, **Bộ Tự Kiểm Thử Cân Bằng 2 Chế Độ** và giao diện **GodEye Studio v3** (100% Tiếng Việt, Responsive 4 màn hình, Sáng/Tối SVG, Canvas 60 FPS).

---

## 1. Cài đặt nhanh & Khởi chạy

Yêu cầu Python 3.10+ (`FastAPI`, `Uvicorn`, `WebSockets`, `httpx`; tùy chọn `orjson`, `psutil`):

```powershell
pip install -r requirements.txt
```

### Khởi chạy 1 chạm (Engine + GodEye Studio v2 tại `http://127.0.0.1:8765`)
```powershell
.\run_alife.bat
```
Hoặc qua Python CLI:
```powershell
# Chạy thực tế kèm GodEye Studio v2 (ramdisk R:\ tự fallback sang local_sandbox)
python main.py --with-dashboard

# Chạy chế độ memory_lab tốc độ cao
python main.py --mode memory_lab --fast --with-dashboard

# Chỉ bật giao diện GodEye Studio v2 độc lập (Read-Only WAL)
python dashboard.py --db ./Ecosystem_Workspace/manifest.sqlite3 --backup-dir ./Ecosystem_Backup --open-browser

# Khôi phục từ bản Snapshot nguyên tử .zip
python main.py --recover-zip ./Ecosystem_Backup/Ecosystem_Tick_3000.zip --with-dashboard
```

Bấm `Ctrl+C` để **Graceful Shutdown**: Engine hoàn tất Pha 3 hiện tại, đồng bộ đĩa/SQLite WAL và ngủ đông an toàn.

---

## 2. Giao Diện GodEye Studio v2 (5 Tab Thông Minh + Sáng/Tối SVG)

1. **`🌌 Vũ Trụ Trực Tiếp`**:
   - **Cây Đường Hầm Hướng Tâm Không Chồng Đè (`L1–L5`)**: Các hang tầng `L1–L5` tự dàn hàng chống chồng lấn, hiển thị dây đường hầm nối cha–con, hiệu ứng `⛏️ Hang mới L{n}` khi sinh vật `DIG` thành công, và vòng tường đá gốc đứt nét ở tầng `L5`.
   - **Bố Cục Xoắn Vàng Cực + Hình Thái DNA 60 FPS**: Sinh vật bơi nội suy mượt theo `vision`, `max_ap`, `digest`, `efficiency_pct`, `toxic_hash`; thực thể `.food`, `.dung`, `.virx`, `.pher`, rác trơ nằm gọn trong vòng tròn hang.
   - **Kính Hiển Vi Ngữ Cảnh**: Click **Sinh vật** (xem DNA, full `brain`, BMR, **🎯 Bám theo**, **🧬 Chắt lọc lưu Gen**), click **Vật chất** (TTL/độ bền/năng lượng), hoặc click **Hang** (xem mật độ `x/500`, mùi `_Pxx` và **💉 Cấy nhánh Gen**).
   - **Nút Chuyển Sáng / Tối (`Light / Night`)**: Icon Mặt Trời / Mặt Trăng góc phải thanh đỉnh, đổi đồng bộ giao diện Petri Lab nền sáng hoặc Vũ trụ nền tối.
2. **`🌳 Phả Hệ & Chắt Lọc Gen`**: Cây phả hệ Zoom/Pan (lọc Đang sống / Tuyệt chủng), **⚖️ So sánh 2 loài**, **Ngân Hàng Gen Đã Chắt Lọc** (`Ecosystem_Backup/gene_bank.sqlite3` không mất khi Reset — chọn 1–4 nhánh để **Reset & Khởi chạy vũ trụ mới** hoặc **Cấy**, xuất/nhập `.json`), và **Bảo Tàng Hóa Thạch**.
3. **`📊 Sinh Thái & Chỉ Số`**: **Điểm Sức Khỏe Hệ Sinh Thái (0–100)** + chẩn đoán tiếng Việt + huy hiệu `ΔE = 0` + 8 nhóm chỉ số sâu (Shannon $H'$, tháp 4 bậc dinh dưỡng, độ phức tạp DNA & `% DIG`, sinh/tử 100 ticks, độ sâu thế hệ & hang L1–L5, rác/Vùng Đất Chết, Top 5 chuỗi `brain`).
4. **`⚡ Hiệu Năng & FPS`**: Đo FPS trình duyệt thật (Hiện tại / TB / 1% Low), Frame-Time (ms), bộ chọn **Mức Đồ Họa Canvas** (`Tiết kiệm` / `Cân bằng` / `Siêu mượt 60 FPS`), CPU % thật (`GetSystemTimes`/`GetProcessTimes`), RAM MB thật (`GetProcessMemoryInfo`), biểu đồ cột chồng thời gian Pha 1/2/3 (ms), SQLite WAL KB, WS KB/s và ngưỡng Kỷ Băng Hà `19.000/20.000`.
5. **`🛡️ Quản Trị, Reset & Sao Lưu`**: **Reset Vũ Trụ 2 bước** (tự động lưu `.zip`, chọn Thủy tổ ngẫu nhiên hoặc Ngân hàng Gen), quản lý tải/khôi phục nóng Snapshot `.zip`, điều khiển Khí hậu/Thiên tai/Tham số sống và Nhật ký Biến cố Tiếng Việt (`event_timeline`).

---

## 3. Bộ Kiểm Định Khoa Học & Unit Tests (`v1 + v2 + v3`)

```powershell
# Biên dịch kiểm tra cú pháp
python -m compileall -q .

# Unit Tests toàn dự án v1 + v2 + v3 (30/30 test)
python -m unittest discover -s tests -v

# Kiểm toán tĩnh AST, số nguyên năng lượng & Lock-Free Observer
python tools/audit_alife_core.py --strict

# Lab 4a: GodEye v3 Benchmark (<5ms/15k dòng, 36/36 hang) & Static UI Audit
python tools/audit_godeye.py --strict

# Lab Soak v2: 3.000 ticks sống bền + L5 đào hang + GeneBank + Reset + Inject + Recovery
python tools/lab_v2_soak.py --strict

# Lab v3 Homeostasis: 3.200 ticks đa bậc dinh dưỡng, Tự Kiểm Thử 0-can-thiệp, Sốc Biến Động Căng & Hồi Sinh Ưu Tú
python tools/lab_v3_homeostasis.py --ticks 3200 --seed 2026 --strict
```
