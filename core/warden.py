"""The Warden: strict sandbox isolation, path guard, L5 wall, and survival buffer. # [ALIFE-T004]"""

from __future__ import annotations

import os
import re
import shutil
import threading
from pathlib import Path
from typing import Iterable

from core.config import Settings
from core.validator import extract_validated_extension


REL_FOLDER_RE = re.compile(r"^[a-zA-Z0-9_\\]+$")
FILENAME_RE = re.compile(r"^[a-zA-Z0-9_]+\.[a-z]{4}$")


class SandboxViolation(PermissionError):
    """Severe violation (e.g., ../ traversal, illegal chars, escaping root)."""


class WardenDenied(RuntimeError):
    """Physical boundary refusal (e.g., L5 wall or folder capacity full)."""


class WallDeniedError(WardenDenied):
    """Raised when attempting to exceed L5 depth or Windows path limit."""


class CapacityDeniedError(WardenDenied):
    """Raised when target folder exceeds active capacity."""


class TheWarden:
    """Enforces spatial rules and abstracts Disk vs memory_lab Virtual FS. # [ALIFE-T004]"""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.root_path = settings.workspace_root.resolve()
        self._root_str = str(self.root_path)
        self.is_virtual = settings.storage_mode == "memory_lab"
        self._vfs_lock = threading.RLock()
        self._vfs_folders: dict[str, set[str]] = {}
        self._vfs_files: dict[str, bytes] = {}
        self._survival_buffers: dict[str, int] = {}
        self._folder_cache: dict[str, Path] = {}
        self._ensured_folders: set[str] = set()
        self._valid_filenames: set[str] = set()
        self.root_path.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def normalize_rel_folder(rel_folder: str) -> str:
        if not rel_folder or "\\" not in rel_folder and "/" not in rel_folder:
            normalized = rel_folder.strip()
        else:
            normalized = rel_folder.replace("/", "\\").strip()
        if not normalized or ".." in normalized or normalized.startswith("\\") or normalized.endswith("\\"):
            raise SandboxViolation(f"Illegal relative folder path: {rel_folder!r}")
        if "\\\\" in normalized or not REL_FOLDER_RE.fullmatch(normalized):
            raise SandboxViolation(f"Folder path failed strict regex ^[a-zA-Z0-9_\\\\]+$: {rel_folder!r}")
        return normalized

    @staticmethod
    def validate_filename(filename: str) -> str:
        if "/" in filename or "\\" in filename or ".." in filename:
            raise SandboxViolation(f"Illegal path separator in filename: {filename!r}")
        if not FILENAME_RE.fullmatch(filename):
            raise SandboxViolation(f"Filename failed strict regex: {filename!r}")
        extract_validated_extension(filename)
        return filename

    def _validate_filename_fast(self, filename: str) -> str:
        if filename in self._valid_filenames:
            return filename
        clean = self.validate_filename(filename)
        if len(self._valid_filenames) < 50000:
            self._valid_filenames.add(clean)
        return clean

    def folder_depth(self, rel_folder: str) -> int:
        norm = self.normalize_rel_folder(rel_folder)
        return len(norm.split("\\"))

    def resolve_folder(self, rel_folder: str, *, allow_root_parent: bool = False) -> tuple[str, Path]:
        if allow_root_parent and rel_folder == "":
            return "", self.root_path
        norm = self.normalize_rel_folder(rel_folder)
        cached = self._folder_cache.get(norm)
        if cached is not None:
            return norm, cached
        parts = norm.split("\\")
        if len(parts) > self.settings.max_depth:
            raise WallDeniedError(f"Depth {len(parts)} exceeds L{self.settings.max_depth} wall")
        os_rel = norm.replace("\\", os.sep)
        full_str = f"{self._root_str}{os.sep}{os_rel}"
        if len(full_str) > self.settings.max_path_length:
            raise WallDeniedError(f"Folder path exceeds {self.settings.max_path_length} chars")
        if self.is_virtual:
            target = Path(full_str)
        else:
            target = (self.root_path / Path(*parts)).resolve()
            if not target.is_relative_to(self.root_path):
                raise SandboxViolation(f"Path escaped sandbox root: {target}")
            if len(str(target)) > self.settings.max_path_length:
                raise WallDeniedError(f"Folder path exceeds {self.settings.max_path_length} chars")
        self._folder_cache[norm] = target
        return norm, target

    def resolve_file(self, rel_folder: str, filename: str) -> tuple[str, str, Path]:
        norm_folder, rel_key, _folder_abs, full_str = self._resolve_file_fast(rel_folder, filename)
        return norm_folder, rel_key, Path(full_str)

    def _resolve_file_fast(self, rel_folder: str, filename: str) -> tuple[str, str, Path, str]:
        norm_folder, folder_abs = self.resolve_folder(rel_folder)
        clean_name = self._validate_filename_fast(filename)
        full_str = f"{folder_abs}{os.sep}{clean_name}"
        if len(full_str) > self.settings.max_path_length:
            raise WallDeniedError(f"File path exceeds {self.settings.max_path_length} chars")
        rel_key = f"{norm_folder}\\{clean_name}"
        return norm_folder, rel_key, folder_abs, full_str

    def activate_survival_buffer(self, rel_folder: str, current_tick: int) -> None:
        norm = self.normalize_rel_folder(rel_folder)
        with self._vfs_lock:
            self._survival_buffers[norm] = current_tick + self.settings.survival_buffer_ticks

    def get_effective_capacity(self, rel_folder: str, current_tick: int) -> int:
        norm = self.normalize_rel_folder(rel_folder)
        with self._vfs_lock:
            expires = self._survival_buffers.get(norm)
            if expires is not None:
                if current_tick < expires:
                    return self.settings.survival_buffer_capacity
                del self._survival_buffers[norm]
        return self.settings.folder_capacity

    def expire_buffers(self, current_tick: int) -> list[str]:
        with self._vfs_lock:
            expired = [f for f, exp in self._survival_buffers.items() if current_tick >= exp]
            for folder in expired:
                del self._survival_buffers[folder]
            return expired

    def ensure_folder(self, rel_folder: str) -> Path:
        norm, target = self.resolve_folder(rel_folder)
        if norm in self._ensured_folders:
            return target
        if self.is_virtual:
            with self._vfs_lock:
                parts = norm.split("\\")
                for idx in range(len(parts)):
                    sub = "\\".join(parts[: idx + 1])
                    self._vfs_folders.setdefault(sub, set())
                self._ensured_folders.add(norm)
                return target
        target.mkdir(parents=True, exist_ok=True)
        self._ensured_folders.add(norm)
        return target

    def folder_file_count(self, rel_folder: str) -> int:
        norm, target = self.resolve_folder(rel_folder)
        if self.is_virtual:
            with self._vfs_lock:
                return len(self._vfs_folders.get(norm, ()))
        if not target.exists():
            return 0
        with os.scandir(target) as it:
            return sum(1 for entry in it if entry.is_file())

    def check_folder_entry(
        self,
        rel_folder: str,
        current_count: int,
        current_tick: int,
        *,
        is_pioneer_scavenger: bool = False,
    ) -> None:
        cap = self.get_effective_capacity(rel_folder, current_tick)
        limit = cap + self.settings.wasteland_pioneer_margin if is_pioneer_scavenger else cap
        if current_count >= limit:
            raise CapacityDeniedError(f"Folder {rel_folder} full ({current_count}/{limit})")

    def write_file(
        self,
        rel_folder: str,
        filename: str,
        data: bytes,
        *,
        current_tick: int = 0,
        folder_count: int | None = None,
        enforce_capacity: bool = True,
        is_pioneer_scavenger: bool = False,
    ) -> Path:
        norm, rel_key, folder_abs, full_str = self._resolve_file_fast(rel_folder, filename)
        with self._vfs_lock:
            if norm not in self._ensured_folders:
                self.ensure_folder(norm)
            if self.is_virtual:
                if enforce_capacity and rel_key not in self._vfs_files:
                    cnt = folder_count if folder_count is not None else len(self._vfs_folders.get(norm, ()))
                    self.check_folder_entry(norm, cnt, current_tick, is_pioneer_scavenger=is_pioneer_scavenger)
                self._vfs_folders.setdefault(norm, set()).add(filename)
                self._vfs_files[rel_key] = data
                return folder_abs / filename
            if enforce_capacity and not os.path.exists(full_str):
                cnt = folder_count if folder_count is not None else self.folder_file_count(norm)
                self.check_folder_entry(norm, cnt, current_tick, is_pioneer_scavenger=is_pioneer_scavenger)
        with open(full_str, "wb") as fp:
            fp.write(data)
        return Path(full_str)

    def read_file(self, rel_folder: str, filename: str) -> bytes:
        _, rel_key, _, full_str = self._resolve_file_fast(rel_folder, filename)
        if self.is_virtual:
            with self._vfs_lock:
                if rel_key not in self._vfs_files:
                    raise FileNotFoundError(rel_key)
                return self._vfs_files[rel_key]
        with open(full_str, "rb") as fp:
            return fp.read()

    def file_exists(self, rel_folder: str, filename: str) -> bool:
        _, rel_key, _, full_str = self._resolve_file_fast(rel_folder, filename)
        if self.is_virtual:
            with self._vfs_lock:
                return rel_key in self._vfs_files
        return os.path.isfile(full_str)

    def delete_file(self, rel_folder: str, filename: str) -> bool:
        norm, rel_key, _, full_str = self._resolve_file_fast(rel_folder, filename)
        if self.is_virtual:
            with self._vfs_lock:
                removed = self._vfs_files.pop(rel_key, None) is not None
                if norm in self._vfs_folders:
                    self._vfs_folders[norm].discard(filename)
                return removed
        try:
            os.unlink(full_str)
            return True
        except FileNotFoundError:
            return False

    def move_file(
        self,
        src_folder: str,
        src_name: str,
        dst_folder: str,
        dst_name: str,
        *,
        current_tick: int = 0,
        dst_count: int | None = None,
        is_pioneer_scavenger: bool = False,
    ) -> Path:
        src_norm, src_key, _, src_str = self._resolve_file_fast(src_folder, src_name)
        dst_norm, dst_key, dst_abs, dst_str = self._resolve_file_fast(dst_folder, dst_name)
        with self._vfs_lock:
            if dst_norm not in self._ensured_folders:
                self.ensure_folder(dst_norm)
            if src_norm != dst_norm:
                cnt = dst_count if dst_count is not None else self.folder_file_count(dst_norm)
                self.check_folder_entry(dst_norm, cnt, current_tick, is_pioneer_scavenger=is_pioneer_scavenger)
            if self.is_virtual:
                payload = self._vfs_files.pop(src_key)
                self._vfs_folders.get(src_norm, set()).discard(src_name)
                self._vfs_folders.setdefault(dst_norm, set()).add(dst_name)
                self._vfs_files[dst_key] = payload
                return dst_abs / dst_name
        os.replace(src_str, dst_str)
        return Path(dst_str)

    def rename_file(self, rel_folder: str, old_name: str, new_name: str) -> Path:
        return self.move_file(rel_folder, old_name, rel_folder, new_name)

    def safe_rename_folder(self, old_rel: str, new_rel: str) -> bool:
        """Rename folder safely on Windows; catches PermissionError/OSError without crashing. # [ALIFE-T004]"""
        old_norm, old_abs = self.resolve_folder(old_rel)
        new_norm, new_abs = self.resolve_folder(new_rel)
        if old_norm == new_norm:
            return True
        self._folder_cache.clear()
        self._ensured_folders.clear()
        if self.is_virtual:
            return self._vfs_rename_folder(old_norm, new_norm)
        try:
            if not old_abs.exists() or new_abs.exists():
                return False
            os.rename(old_abs, new_abs)
            return True
        except (PermissionError, OSError):
            return False

    def _vfs_rename_folder(self, old_norm: str, new_norm: str) -> bool:
        if old_norm not in self._vfs_folders or new_norm in self._vfs_folders:
            return False
        prefix = old_norm + "\\"
        affected = [f for f in list(self._vfs_folders) if f == old_norm or f.startswith(prefix)]
        for folder in affected:
            suffix = folder[len(old_norm) :]
            new_folder = new_norm + suffix
            files = self._vfs_folders.pop(folder)
            self._vfs_folders[new_folder] = files
            for fname in files:
                data = self._vfs_files.pop(f"{folder}\\{fname}", None)
                if data is not None:
                    self._vfs_files[f"{new_folder}\\{fname}"] = data
        if old_norm in self._survival_buffers:
            self._survival_buffers[new_norm] = self._survival_buffers.pop(old_norm)
        return True

    def prune_empty_folders(self, protected_folders: Iterable[str] = ()) -> list[str]:
        """Remove empty folders bottom-up (L5 -> L1), skipping protected starters. # [ALIFE-T004]"""
        protected = {self.normalize_rel_folder(p) for p in protected_folders}
        self._folder_cache.clear()
        self._ensured_folders.clear()
        removed: list[str] = []
        if self.is_virtual:
            candidates = sorted(self._vfs_folders.keys(), key=lambda s: (-s.count("\\"), s))
            for folder in candidates:
                if folder in protected:
                    continue
                has_files = bool(self._vfs_folders.get(folder))
                has_child = any(other.startswith(folder + "\\") for other in self._vfs_folders)
                if not has_files and not has_child:
                    del self._vfs_folders[folder]
                    removed.append(folder)
            return removed

        all_dirs: list[tuple[int, str, Path]] = []
        for dirpath, dirnames, filenames in os.walk(self.root_path, topdown=False):
            cur = Path(dirpath).resolve()
            if cur == self.root_path:
                continue
            rel = str(cur.relative_to(self.root_path)).replace("/", "\\")
            if rel in protected:
                continue
            try:
                with os.scandir(cur) as it:
                    is_empty = not any(it)
                if is_empty:
                    cur.rmdir()
                    removed.append(rel)
            except OSError:
                continue
        return removed

    def total_files(self) -> int:
        if self.is_virtual:
            return len(self._vfs_files)
        count = 0
        for _, _, filenames in os.walk(self.root_path):
            count += len(filenames)
        return count

    def copy_workspace_snapshot(self, dst_dir: Path) -> None:
        """Copy physical files or materialize virtual FS to temp directory for snapshotting. # [ALIFE-T004]"""
        dst_dir.mkdir(parents=True, exist_ok=True)
        if not self.is_virtual:
            for item in self.root_path.iterdir():
                if item.name.startswith("manifest.sqlite3"):
                    continue
                target = dst_dir / item.name
                if item.is_dir():
                    shutil.copytree(item, target, dirs_exist_ok=True)
                elif item.is_file():
                    shutil.copy2(item, target)
            return
        for rel_key, data in self._vfs_files.items():
            out = dst_dir / Path(*rel_key.split("\\"))
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)

    def clear_virtual_or_disk_entities(self) -> None:
        self._folder_cache.clear()
        self._ensured_folders.clear()
        if self.is_virtual:
            self._vfs_folders.clear()
            self._vfs_files.clear()
            self._survival_buffers.clear()
            return
        for item in self.root_path.iterdir():
            if item.name.startswith("manifest.sqlite3"):
                continue
            if item.is_dir():
                shutil.rmtree(item, ignore_errors=True)
            elif item.is_file():
                item.unlink(missing_ok=True)
