# RULES.md — LUẬT SẮT VẬN HÀNH BẮT BUỘC (A-LIFE ECOSYSTEM)

## 1. BẤT KHẢ XÂM PHẠM ĐỊNH LUẬT VẬT LÝ & TOÁN HỌC
- **SỐ NGUYÊN TUYỆT ĐỐI (NO FLOATS IN ENERGY):** Mọi phép tính năng lượng, BMR, tiêu hóa (quy tắc 70-30 và `efficiency_pct`), thuế phân rã `.dung` (30%), sinh sản (40%), bay hơi TTL PHẢI dùng số nguyên và chia lấy nguyên `//`. Cấm để sai số dấu phẩy động làm lệch phương trình bảo toàn năng lượng (`delta == 0`).
- **ĐUÔI TỆP CHUẨN 4 KÝ TỰ THƯỜNG:** Mọi thực thể trên đĩa phải vượt qua regex cứng `^[a-z]{4}$` (nhóm cốt lõi: `.cell`, `.food`, `.dung`, `.pher`, `.virx`; rác trơ: `.dfhd`, `.toxn`, `.bone` hoặc bất kỳ chuỗi 4 chữ cái thường đột biến).
- **KHÔNG AI BẢO HỘ SINH VẬT:** `instinct_parser.py` chỉ dịch tuần tự mảng `brain` một cách mù quáng (không chặn ăn khi đầy năng lượng, không chặn đâm tường L5, không chặn bẫy pheromone). Tiến hóa phải hoàn toàn tự nhiên.
- **MỆT MỎI LŨY THỪA & KÍCH HOẠT SINH SẢN:** Chi phí bước AP thứ `k` là `2^(k-1)` (`1, 2, 4, 8, 16`). Phân bào chỉ thành công khi `40%` năng lượng mẹ `>= 5 * child_BMR`; thất bại vẫn mất AP.
- **ĐỘC LẬP 3 PHA TRONG 1 TICK:**
  - Pha 1 (Scan/Plan): Chỉ đọc RAM Cache / SQLite, 0 I/O tệp vật lý, xuất Tuple `(action, src_id, dst_id)`.
  - Pha 2 (Resolve): `random.shuffle` hàng đợi (Quantum Entropy), phân xử tranh chấp bằng `max_ap`, gắn cờ `IS_DEAD` chống Zombie 100%.
  - Pha 3 (Commit): Gom lô thực thi I/O (batching) + ghi đồng bộ 1 transaction SQLite WAL.

## 2. BẢO VỆ HỆ ĐIỀU HÀNH & SANDBOX (THE WARDEN)
- **KHÓA ĐƯỜNG DẪN TUYỆT ĐỐI:** Mọi thao tác I/O phải đi qua `core/warden.py`. Cấm tuyệt đối `../`, `..\`, ký tự lạ ngoài `^[a-zA-Z0-9_\\]+$`, độ sâu vượt `L5`, độ dài đường dẫn vượt `240` ký tự (an toàn dưới mức 260 của Windows).
- **BẢO VỆ 3 TẦNG:** File Cap cứng `20.000` tệp; `os_guardian.py` kích hoạt Kỷ Băng Hà (`BMR x 10`) tại `19.000` tệp; Hard Stop đóng băng khẩn cấp khi dung lượng trống phân vùng `< 5%` (ở `local_sandbox` kết hợp kiểm ngưỡng trống tối thiểu `local_sandbox_min_free_mb` để không kẹt nhầm ổ OS dung lượng lớn); Dynamic Tick Governor giãn tick khi CPU `> 85%`.
- **LOCK-FREE OBSERVER:** `dashboard.py` và các module trong `visualizer/` CHỈ ĐƯỢC mở `manifest.sqlite3` ở chế độ Read-Only (`?mode=ro`, ngoại trừ ghi hàng đợi `god_commands`). Cấm tuyệt đối đọc/mở trực tiếp tệp `.cell`, `.food`, `.dung` từ tiến trình giao diện.
- **ATOMIC SNAPSHOT & GRACEFUL SHUTDOWN:** Sao lưu định kỳ 5000 ticks qua thư mục tạm -> luồng nền nén `temp_backup.zip` -> kiểm hash -> đổi tên nguyên tử; bắt `SIGINT`/`SIGTERM` hoàn tất Pha 3 trước khi ngủ đông.

## 3. CHẤT LƯỢNG MÃ NGUỒN, GIT & CHỨNG THỰC
- **GIT BACKUP:** Tạo nhánh gốc `backup/v0-init` trước khi code, phát triển trên `feat/alife-v1`. Commit & push checkpoint lên `origin` sau mỗi cụm task/mỗi Phase, tạo nhánh & tag mốc (`backup-alife-P1`, `backup-alife-P2`, `v1.0.0-alife`, `backup/v1.0.0-final`).
- **KIẾN TRÚC MODULAR SẠCH:** Mỗi hàm `< 100` dòng (cứng `<= 120`), chuỗi `elif <= 15` nhánh (dùng Dispatch Dict), không `except Exception: pass` nuốt lỗi mù.
- **MÃ NHẬN DIỆN:** Gắn 1 dòng mã truy vết `# [ALIFE-Txxx]` tại điểm chạm chính trong code; ghi đầy đủ số liệu test thực đo và commit hash vào `AUDIT_LOG.md` trước khi đánh dấu `[x]` trong `TODO.md`.
