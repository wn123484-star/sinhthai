# WORKFLOW.md — QUY TRÌNH TỰ HÀNH 3 PHASE (60 TASK + 4 LAB)

## THIẾT LẬP PHIÊN (SESSION RESUME — 15 GIÂY)
1. Kiểm tra nhánh làm việc `feat/alife-v1` (`git branch --show-current`).
2. Đọc cuối `AUDIT_LOG.md` và tìm task `[ ]` đầu tiên trong `TODO.md`.
3. Tuân thủ nghiêm ngặt `RULES.md`, `ARCHITECTURE.md` và `TOKEN_RULES.md`.

## VÒNG LẶP THỰC THI (`ALIFE-T001` → `ALIFE-T060`)
1. **PLAN:** Đọc đúng phần liên quan trong kiến trúc & file mục tiêu.
2. **BUILD:** Viết code sạch modular (`< 100` dòng/hàm, Dispatch Dict), gắn thẻ `# [ALIFE-Txxx]`.
3. **VERIFY:** Chạy `python -m compileall -q .` + test mục tiêu trong trường `QA:` của `TODO.md` (bắt buộc exit code `0`).
4. **LOG:** Đánh dấu `[x]` vào `TODO.md` và ghi số liệu thực đo vào `AUDIT_LOG.md`.
5. **CHECKPOINT & GITHUB BACKUP:** Mỗi 10 task (`T010`, `T020`, `T030`, `T040`, `T050`, `T060`) kiểm tra `git status` (chặn `Ecosystem_Backup/`, `Ecosystem_Workspace/`, `*.sqlite3*`, `__pycache__/`, `~$*`) -> commit -> push lên `origin`; cuối mỗi Phase tạo nhánh backup & tag mốc.

## BẢN ĐỒ 3 PHASE & 4 LAB KHOA HỌC
| Phase | Task | Trọng tâm | Cổng kiểm định & Backup GitHub |
| :--- | :--- | :--- | :--- |
| **Phase 1** | `T001–T020` | Lõi Core (Config, Validator, Warden, SQLite WAL, Ledger, OS Guardian, Engine 3 Pha, Biome/Climate/Spawner, CLI) | **Lab 1** (`lab_physics_verify.py` 1.000 ticks `delta == 0`) + `audit_alife_core.py --strict` + branch `backup/phase1-core` & tag `backup-alife-P1` |
| **Phase 2** | `T021–T040` | Sinh học & Tiến hóa (Instinct, Interaction, Genetics, Speciation, Morphology, Snapshot nguyên tử, God Queue) | **Lab 2** (`lab_evolution_sim.py` 5.000 ticks) + **Lab 3** (`lab_catastrophe_stress.py` Ice Age 19k, SHA Tamper, Buffer, Wasteland, Recovery) + branch `backup/phase2-biology` & tag `backup-alife-P2` |
| **Phase 3** | `T041–T060` | GodEye Web Studio (FastAPI/WS Read-Only, Material 3 Dark Sci-Fi, Canvas 60 FPS + LOD + DNA Morphology, Inspector, Charts, Lineage, Fossils, God Controls) | **Lab 4** (`audit_godeye.py` + `lab_full_stress.py` 10.000 ticks song song) + Master Audit + merge `main`, tag `v1.0.0-alife` & branch `backup/v1.0.0-final` |
