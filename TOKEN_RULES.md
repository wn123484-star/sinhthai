# TOKEN_RULES.md — GIAO THỨC TỐI ƯU TOKEN & KIỂM TOÁN

1. **ĐỌC CÓ MỤC TIÊU:** Trước khi đọc file > 200 dòng, dùng tìm kiếm symbol/grep xác định dòng rồi chỉ đọc đúng vùng cần sửa (±40 dòng). Với `TODO.md` và `AUDIT_LOG.md`, chỉ đọc vùng cuối hoặc đúng mục task hiện tại.
2. **GOM LỆNH & NÉN OUTPUT:** Gom nhiều sửa đổi trên cùng file trong 1 lượt tool; nối lệnh kiểm tra trong 1 lệnh shell duy nhất và giữ output tóm tắt gọn.
3. **KIỂM TOÁN PHÂN TẦNG:**
   - Sau từng task/module: chạy `python -m compileall -q .` + unit test riêng của module vừa tạo/sửa.
   - Stress-test lớn (Lab 1–4: 19.000 tệp Ice Age, 5.000–10.000 ticks Energy Audit, UI load test): chạy đầy đủ tại cổng cuối mỗi Phase.
4. **NHẬT KÝ SẠCH & ĐẦY ĐỦ BẰNG CHỨNG:** Commit đều đặn theo checkpoint 10 task & cổng Phase; ghi đúng số liệu đo thực tế + commit hash vào `AUDIT_LOG.md` trước khi đánh dấu `[x]` trong `TODO.md`.
5. **KHÔNG LẶP LẠI TÀI LIỆU:** Không chép lại toàn bộ nội dung file cấu hình hay báo cáo cũ vào câu trả lời.
