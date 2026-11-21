"""Atomic Snapshot Manager & Sudden Death Recovery for A-Life Ecosystem. # [ALIFE-T027]"""

from __future__ import annotations

import hashlib
import os
import shutil
import sqlite3
import threading
import zipfile
from pathlib import Path

from core.config import Settings
from core.state_db import StateDB, WorldMemoryCache
from core.warden import TheWarden


class SnapshotManager:
    """Captures <0.1s staging snapshots, compresses atomically in background, and recovers cleanly. # [ALIFE-T027]"""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.backup_dir = settings.backup_dir.resolve()
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self._threads: list[threading.Thread] = []

    def cleanup_stale_temps(self) -> int:
        """Remove any interrupted temp_backup*.zip or staging dirs left after power loss. # [ALIFE-T028]"""
        cleaned = 0
        for item in self.backup_dir.iterdir():
            if item.name.startswith("temp_backup") or item.name.startswith("tmp_snap_"):
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    item.unlink(missing_ok=True)
                cleaned += 1
        return cleaned

    def capture_async(
        self,
        warden: TheWarden,
        db: StateDB,
        cache: WorldMemoryCache,
        tick: int,
        *,
        block: bool = False,
    ) -> str:
        """Freeze briefly to copy workspace + SQLite online backup, then zip atomically off-thread. # [ALIFE-T027]"""
        stage_dir = self.backup_dir / f"tmp_snap_{tick}"
        shutil.rmtree(stage_dir, ignore_errors=True)
        stage_dir.mkdir(parents=True, exist_ok=True)

        # Step 1: Ultra-fast staging copy of entity files & SQLite WAL backup
        files_stage = stage_dir / "files"
        warden.copy_workspace_snapshot(files_stage)
        stage_db = stage_dir / "manifest.sqlite3"
        b_conn = sqlite3.connect(str(stage_db))
        try:
            db.conn.backup(b_conn)
        finally:
            b_conn.close()

        final_zip = self.backup_dir / f"Ecosystem_Tick_{tick}.zip"
        temp_zip = self.backup_dir / f"temp_backup_{tick}.zip"

        # Step 2 & 3: Release universe immediately and compress/verify/rename off-thread
        t = threading.Thread(
            target=self._compress_and_seal,
            args=(stage_dir, temp_zip, final_zip),
            daemon=True,
            name=f"snapshot-{tick}",
        )
        t.start()
        self._threads = [th for th in self._threads if th.is_alive()]
        self._threads.append(t)
        if block:
            t.join()
        return str(final_zip)

    @staticmethod
    def _compress_and_seal(stage_dir: Path, temp_zip: Path, final_zip: Path) -> None:
        try:
            with zipfile.ZipFile(temp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                for path in sorted(stage_dir.rglob("*")):
                    if path.is_file():
                        rel = path.relative_to(stage_dir)
                        zf.write(path, arcname=str(rel))
            with zipfile.ZipFile(temp_zip, "r") as zf:
                bad = zf.testzip()
                if bad is not None:
                    raise zipfile.BadZipFile(f"Corrupted zip entry: {bad}")
            sha_hex = hashlib.sha256(temp_zip.read_bytes()).hexdigest()
            os.replace(temp_zip, final_zip)
            final_zip.with_suffix(".zip.sha256").write_text(f"{sha_hex}  {final_zip.name}\n", encoding="utf-8")
        finally:
            shutil.rmtree(stage_dir, ignore_errors=True)
            if temp_zip.exists():
                temp_zip.unlink(missing_ok=True)

    def wait_all(self, timeout: float = 30.0) -> None:
        for t in list(self._threads):
            if t.is_alive():
                t.join(timeout=timeout)

    @staticmethod
    def _restore_sqlite_file(zf: zipfile.ZipFile, member: zipfile.ZipInfo, out_db: Path) -> None:
        """Restore manifest.sqlite3 cleanly, falling back to online backup if locked by ?mode=ro reader. # [ALIFE-V2-T013]"""
        if not out_db.exists():
            try:
                with zf.open(member, "r") as src, open(out_db, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                return
            except PermissionError:
                pass
        tmp_db = out_db.parent / f"_restore_stage_{os.getpid()}.sqlite3"
        try:
            with zf.open(member, "r") as src, open(tmp_db, "wb") as dst:
                shutil.copyfileobj(src, dst)
            src_c = sqlite3.connect(str(tmp_db))
            dst_c = sqlite3.connect(str(out_db), timeout=10.0)
            try:
                dst_c.execute("PRAGMA busy_timeout=5000;")
                src_c.backup(dst_c)
            finally:
                dst_c.close()
                src_c.close()
        finally:
            tmp_db.unlink(missing_ok=True)

    def restore_from_zip(self, zip_path: Path) -> Path:
        """Restore workspace & manifest.sqlite3 from atomic snapshot zip ignoring Windows ctime. # [ALIFE-T028]"""
        zpath = Path(zip_path).resolve()
        if not zpath.is_file():
            raise FileNotFoundError(f"Snapshot not found: {zpath}")
        self.cleanup_stale_temps()

        sha_sidecar = zpath.with_suffix(".zip.sha256")
        if sha_sidecar.exists():
            expected_hash = sha_sidecar.read_text(encoding="utf-8").split()[0].strip()
            actual_hash = hashlib.sha256(zpath.read_bytes()).hexdigest()
            if expected_hash != actual_hash:
                raise ValueError("Snapshot SHA-256 verification failed")

        ws = self.settings.workspace_root.resolve()
        ws.mkdir(parents=True, exist_ok=True)
        locked_files = 0
        for item in ws.iterdir():
            if item.is_dir():
                shutil.rmtree(item, ignore_errors=True)
            else:
                try:
                    item.unlink(missing_ok=True)
                except PermissionError:
                    locked_files += 1

        with zipfile.ZipFile(zpath, "r") as zf:
            bad = zf.testzip()
            if bad is not None:
                raise zipfile.BadZipFile(f"Corrupted snapshot entry: {bad}")
            for member in zf.infolist():
                if member.is_dir():
                    continue
                norm = member.filename.replace("\\", "/")
                if norm == "manifest.sqlite3":
                    self._restore_sqlite_file(zf, member, ws / "manifest.sqlite3")
                    continue
                if norm.startswith("files/"):
                    sub = norm[len("files/") :]
                    out = (ws / sub).resolve()
                    if not out.is_relative_to(ws):
                        raise PermissionError(f"Unsafe zip member path: {member.filename}")
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(member, "r") as src, open(out, "wb") as dst:
                        shutil.copyfileobj(src, dst)
        return ws
