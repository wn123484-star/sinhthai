# ARCHITECTURE.md — KIẾN TRÚC CHUẨN HÓA HỆ SINH THÁI A-LIFE (`v1.0.0-alife`) & GODEYE STUDIO

Tài liệu này hợp nhất bản thiết kế gốc (`01_2026-07-05_TÀI_LIỆU_KIẾN_TRÚC_HỆ_SINH_THÁI_A.docx`), 5 cải tiến đột phá (GodEye Web Material 3 Canvas 60 FPS, Procedural DNA Morphology, bản vá Windows `_Pxx` / 3 chế độ lưu trữ / SQLite WAL cache, Bảo tàng Hóa thạch, Kính hiển vi & God Controls), và **10 chuẩn hóa kỹ thuật bắt buộc**.

## 1. Cấu trúc Dự án Chuẩn hóa
```text
sinhthai/
├── main.py                      # Bộ điều phối vòng đời vũ trụ, CLI & Graceful Shutdown
├── dashboard.py                 # Entry point độc lập cho GodEye Studio (Read-Only WAL)
├── settings.json                # Tham số vật lý, sinh thái, bảo vệ OS & dashboard
├── requirements.txt             # Thư viện Python & fallback an toàn
├── ARCHITECTURE.md / RULES.md / TOKEN_RULES.md / WORKFLOW.md / TODO.md / AUDIT_LOG.md
├── core/
│   ├── config.py                # Tải settings.json & phân giải 3 chế độ lưu trữ
│   ├── validator.py             # Chuẩn đuôi ^[a-z]{4}$, orjson/json fallback, SHA-256 checksum
│   ├── warden.py                # Trọng tài Không gian, Regex traversal, tường L5, Buffer 500->1000
│   ├── state_db.py              # manifest.sqlite3 (WAL, synchronous=NORMAL) & WorldMemoryCache
│   ├── energy_ledger.py         # Sổ cái bảo toàn năng lượng số nguyên tuyệt đối (delta == 0)
│   ├── os_guardian.py           # Kỷ Băng Hà 19.000 / Hard cap 20.000 / Disk <5% / CPU >85%
│   ├── snapshot_mgr.py          # Async Snapshot <0.1s + Atomic zip + Sudden Death Recovery
│   └── engine.py                # Vòng lặp Tick 3 Pha độc lập + Tác vụ 100/500/1000/5000 ticks
├── entities/
│   ├── base_matter.py           # .food, .dung, .pher, .virx & rác trơ (.dfhd, .toxn, .bone)
│   ├── creature.py              # .cell DNA, dynamic integer BMR, species_hash
│   ├── instinct_parser.py       # Trình biên dịch bản năng mù quáng + mệt mỏi 2^(k-1)
│   ├── interaction.py           # 70-30 + efficiency_pct, toxic_hash, .virx, .pher, Wasteland
│   ├── genetics.py              # Lai tạo 50/50 theo species_hash, phân bào & đột biến 1-5%
│   └── speciation.py            # Vector Distance Clustering (>=3 thế hệ) & Fossil Museum
├── environment/
│   ├── biome_manager.py         # Cây thư mục L1-L5, chi phí Topo 1/2 AP, sync _Pxx an toàn, Pruning
│   ├── climate.py               # Chu kỳ 4 mùa (SPRING, SUMMER, WINTER, DROUGHT)
│   └── spawner.py               # Khởi tạo Adam & Eve + rải .food / .virx
├── visualizer/
│   ├── morphology.py            # Bộ giải mã DNA -> thông số hình thái & SVG Hóa thạch
│   ├── queries.py               # Truy vấn Read-Only (?mode=ro) cửa sổ trượt 10.000 ticks
│   ├── server.py                # FastAPI REST + WebSocket (/ws/universe)
│   └── static/                  # Material Design 3 Dark Sci-Fi Canvas 60 FPS + LOD + Inspector
├── tools/
│   ├── audit_alife_core.py      # Kiểm toán AST, luật số nguyên, sandbox & dead code
│   ├── lab_physics_verify.py    # Lab 1: Kiểm chứng vật lý & bảo toàn năng lượng
│   ├── lab_evolution_sim.py     # Lab 2: Tiến hóa 5.000 ticks & cân bằng hệ sinh thái
│   ├── lab_catastrophe_stress.py# Lab 3: Ice Age 19k, SHA-256 tamper, Buffer, Wasteland, Recovery
│   ├── audit_godeye.py          # Lab 4a: Benchmark GodEye <15ms, 0 lock, API/WS
│   └── lab_full_stress.py       # Lab 4b: Soak test 10.000 ticks song song toàn hệ thống
└── tests/                       # Bộ unit test chuẩn unittest
```

## 2. 10 Chuẩn hóa Kỹ thuật Bắt buộc
1. **Đuôi tệp chuẩn 4 ký tự thường (`^[a-z]{4}$`)**: Chuẩn hóa `.vir` thành `.virx`. Nhóm lõi gồm `.cell`, `.food`, `.dung`, `.pher`, `.virx`. Rác trơ gồm `.dfhd`, `.toxn`, `.bone` và các đuôi 4 ký tự đột biến.
2. **Bảo toàn Năng lượng Số nguyên Tuyệt đối (`delta == 0`)**: `core/energy_ledger.py` tính hoàn toàn bằng số nguyên (`//`, 0 float):
   - `E_cur == E_init + E_spawn - E_bmr - E_digest - E_evap`
   - Trong đó `E_cur` = tổng năng lượng trên `.cell`, `.food`, `.dung` và năng lượng hữu cơ bị kẹt trong vật chất trơ.
   - Tiêu hóa: `max_extractable = (E_t * 70) // 100`, `gained_raw = (max_extractable * efficiency_pct) // 100`. Nếu ăn `.cell`, xác `.dung` giữ `(E_t * 30) // 100`; phần chênh lệch không hấp thụ (kể cả phần tràn `max_energy`) hạch toán vào `E_digest`.
   - Sổ cái được lưu vào bảng `simulation_meta` của SQLite để giữ `delta == 0` xuyên suốt Snapshot & Sudden Death Recovery.
3. **3 Chế độ Lưu trữ & Bảo vệ Phân vùng Thực tế trên Windows**:
   - `ramdisk` (`R:\Ecosystem`, tự fallback về `local_sandbox` nếu chưa gắn `R:\`).
   - `local_sandbox` (`./Ecosystem_Workspace/`, phù hợp chạy thực tế có file trên ổ đĩa).
   - `memory_lab` (Virtual File System giữ nguyên mọi kiểm tra Warden + SQLite để kiểm thử 5.000–10.000 ticks không mòn SSD).
   - Bảo vệ ổ đĩa `< 5%`: Kích hoạt Emergency Hibernate ngay nếu `< 5%` ở chế độ `ramdisk`; ở chế độ `local_sandbox` trên ổ OS lớn (như `C:\` còn > 10 GB nhưng < 5%), phát `DISK_LOW_WARNING` dưới 10% và chỉ cưỡng chế Hibernate khi `< 5%` ĐỒNG THỜI dung lượng trống `< local_sandbox_min_free_mb` (mặc định `1024` MB).
4. **Khóa đường dẫn Windows (`core/warden.py`)**: Đường dẫn thư mục tương đối `^[a-zA-Z0-9_\\]+$`, tên file `^[a-zA-Z0-9_]+\.[a-z]{4}$`, kiểm `resolve().is_relative_to(root)`, độ dài `<= 240`, độ sâu `<= 5` (`L1..L5`). Sức chứa thư mục `500`, Survival Buffer `1.000` trong `10` ticks khi sập thư mục mẹ, và cho phép đột biến ăn rác đi vào Vùng Đất Chết (`capacity + 5`) để giải phóng không gian.
5. **Bản vá Pheromone Windows (`_Pxx`)**: Khóa chính thư mục là `folder_id` bất biến trong SQLite. Cột `pheromone` (`0..99`) là nguồn chân lý tốc độ cao; mỗi 100 ticks giảm 1 bậc và đồng bộ hậu tố `_Pxx` từ L5 lên L1, bắt an toàn `PermissionError`/`OSError` nếu Windows Explorer/Defender khóa tạm.
6. **TTL & Chu kỳ Bảo trì**: `expires_tick = created_tick + ttl`. `.pher` (`TTL = 15`) bay hơi chính xác theo từng tick; định kỳ mỗi `100` ticks (kiểm toán năng lượng, giảm pheromone & sync `_Pxx`, bào mòn 2–5% rác, bốc mẫu 5% kiểm tra SHA-256), `500` ticks (kiểm tra dung lượng đĩa), `1.000` ticks (quét TTL diện rộng, xóa rác `durability == 0`, Pruning thư mục rỗng L1–L5).
7. **Species Hash, Lai tạo & Phân bào**: `species_hash` băm kiểu gen (`vision`, `max_ap`, `sorted(digest)`, `efficiency_pct // 10`, `bool(toxic_hash)`, `brain`). Sinh sản kiểm `40% >= 5 * child_bmr`, ưu tiên lai 50/50 cùng `species_hash` trong cùng thư mục (hoặc nguyên phân vô tính nếu đơn độc), kèm 1–5% đột biến.
8. **Hiệu năng 3 Pha & Đồng bộ I/O**: Pha 1 không I/O đĩa; Pha 2 `shuffle` + ưu tiên `max_ap` + cờ `IS_DEAD`; Pha 3 gom lô 500 lệnh I/O + 1 transaction SQLite WAL/tick, flush đầy đủ `.cell` JSON+SHA-256 định kỳ và trước mọi đợt Audit 5%, Snapshot, Shutdown.
9. **GodEye Lock-Free (`?mode=ro`) & `god_commands`**: Mọi truy vấn đọc của `visualizer/queries.py` dùng SQLite URI `?mode=ro` và `PRAGMA query_only=ON`. Nút God Controls ghi vào bảng `god_commands` qua kết nối WAL tách biệt để Engine rút ở đầu Tick.
10. **Kỷ luật Code & Backup GitHub**: Hàm `<= 120` dòng (mục tiêu `< 100`), `if/elif <= 15`, dùng Dispatch Dict, không nuốt lỗi mù, gắn thẻ `# [ALIFE-Txxx]`, đồng bộ nhánh/tag lên GitHub sau từng giai đoạn.
