"""Spatial L1-L5 biome manager, Topo costs, safe Windows _Pxx sync, and pruning. # [ALIFE-T015]"""

from __future__ import annotations

import random
import re

from core.config import Settings
from core.state_db import FolderRecord, WorldMemoryCache
from core.warden import TheWarden, WallDeniedError


BIOMES = ("RUNG", "BIEN", "SAMAC", "HANG", "DAM", "TUYET")
PHER_SUFFIX_RE = re.compile(r"_P(\d{2})$")
TOPO_COST_VERTICAL = 1
TOPO_COST_HORIZONTAL = 2

# Base micro-chemistry per biome: (temp_c, ph_x10, salinity_pct, mineral_idx, oxygen_idx) # [ALIFE-V8.1-CHEM]
BIOME_BASE_CHEM: dict[str, tuple[int, int, int, int, int]] = {
    "RUNG": (24, 68, 8, 48, 88),
    "BIEN": (14, 79, 86, 62, 76),
    "SAMAC": (43, 74, 42, 72, 64),
    "HANG": (11, 61, 18, 92, 48),
    "DAM": (22, 54, 34, 58, 56),
    "TUYET": (-11, 70, 22, 36, 72),
    "ECOTONE": (20, 70, 44, 70, 82),
}


def compute_cave_chemistry(
    biome: str,
    level: int,
    *,
    flora_cnt: int = 0,
    vent_cnt: int = 0,
    dung_cnt: int = 0,
    inert_cnt: int = 0,
    dug_by: str = "",
) -> dict[str, int]:
    """Pure-integer cave geochemistry profile shaped by biome, depth, Ecotone blend & biota. # [ALIFE-V8.1-CHEM]"""
    t, ph, sal, minr, oxy = BIOME_BASE_CHEM.get(biome, (20, 70, 30, 50, 70))
    if biome == "ECOTONE" and dug_by.startswith("ECO_"):
        parts = dug_by.split("_")
        if len(parts) >= 3 and parts[1] in BIOME_BASE_CHEM and parts[2] in BIOME_BASE_CHEM:
            a, b = BIOME_BASE_CHEM[parts[1]], BIOME_BASE_CHEM[parts[2]]
            t = (a[0] + b[0]) // 2
            ph = (a[1] + b[1]) // 2
            sal = (a[2] + b[2]) // 2
            minr = max(a[3], b[3])
            oxy = (a[4] + b[4]) // 2 + 4
    depth_shift = max(0, int(level) - 1)
    temp_c = max(-25, min(68, t + (depth_shift * 3 if biome == "HANG" else -depth_shift * 2) + min(18, vent_cnt * 6)))
    ph_x10 = max(35, min(95, ph + min(6, flora_cnt * 2) - min(12, (dung_cnt // 8) + (inert_cnt // 12))))
    salinity = max(0, min(100, sal + (depth_shift * 2 if biome == "BIEN" else 0)))
    mineral = max(10, min(100, minr + depth_shift * 6 + min(15, vent_cnt * 5 + inert_cnt // 5)))
    oxygen = max(15, min(100, oxy - depth_shift * 7 + min(18, flora_cnt * 5) - min(15, dung_cnt // 10)))
    return {
        "temp_c": int(temp_c),
        "ph_x10": int(ph_x10),
        "salinity": int(salinity),
        "mineral": int(mineral),
        "oxygen": int(oxygen),
    }


class BiomeManager:
    """Manages hierarchical L1-L5 directories, pheromone suffixes, collapse, and pruning. # [ALIFE-T015]"""

    def __init__(self, settings: Settings, warden: TheWarden, rng: random.Random) -> None:
        self.settings = settings
        self.warden = warden
        self.rng = rng
        self._folder_seq = 0
        self.protected_folder_ids: set[str] = set()

    def _next_token(self) -> str:
        self._folder_seq += 1
        return f"F{self._folder_seq:04X}"

    @staticmethod
    def format_folder_name(level: int, biome: str, token: str, pheromone: int = 0) -> str:
        clamped = max(0, min(99, int(pheromone)))
        return f"L{level}_{biome}_{token}_P{clamped:02d}"

    def create_folder(
        self,
        cache: WorldMemoryCache,
        *,
        parent_id: str | None = None,
        biome: str | None = None,
        pheromone: int = 0,
        protected: bool = False,
        created_tick: int = 0,
        dug_by_species: str = "GENESIS",
    ) -> FolderRecord:
        """Create an L1..L5 folder enforced through Warden L5 & 240-char guard. # [ALIFE-V2-T007]"""
        if parent_id is None:
            level = 1
            chosen_biome = biome or self.rng.choice(BIOMES)
            parent_rel = ""
        else:
            parent = cache.folders[parent_id]
            level = parent.level + 1
            if level > self.settings.max_depth:
                raise WallDeniedError(f"Cannot dig below L{self.settings.max_depth}")
            chosen_biome = biome or parent.biome
            parent_rel = parent.rel_path

        token = self._next_token()
        name = self.format_folder_name(level, chosen_biome, token, pheromone)
        rel_path = f"{parent_rel}\\{name}" if parent_rel else name
        self.warden.ensure_folder(rel_path)

        fid = f"FLD_{token}"
        rec = FolderRecord(
            folder_id=fid,
            parent_id=parent_id,
            rel_path=rel_path,
            level=level,
            biome=chosen_biome,
            pheromone=max(0, min(99, int(pheromone))),
            created_tick=int(created_tick),
            dug_by_species=str(dug_by_species or "GENESIS"),
        )
        cache.upsert_folder(rec)
        if protected:
            self.protected_folder_ids.add(fid)
        return rec

    def get_children(self, cache: WorldMemoryCache, folder_id: str) -> list[FolderRecord]:
        cids = cache.children_by_parent.get(folder_id)
        if not cids:
            return []
        return [cache.folders[cid] for cid in cids if cid in cache.folders]

    def get_siblings(self, cache: WorldMemoryCache, folder_id: str) -> list[FolderRecord]:
        cur = cache.folders.get(folder_id)
        if cur is None:
            return []
        sids = cache.children_by_parent.get(cur.parent_id)
        if not sids:
            return []
        return [cache.folders[sid] for sid in sids if sid != folder_id and sid in cache.folders]

    def visible_folders(self, cache: WorldMemoryCache, folder_id: str, vision: int) -> list[FolderRecord]:
        """Return folders perceivable according to creature vision (0..3) including Ecotone corridors. # [ALIFE-V8-ECOTONE]"""
        cur = cache.folders.get(folder_id)
        if cur is None:
            return []
        result = [cur]
        seen = {folder_id}
        if vision >= 1:
            for f in self.get_children(cache, folder_id):
                if f.folder_id not in seen:
                    seen.add(f.folder_id)
                    result.append(f)
            for cf, _cor in cache.get_corridor_neighbors(folder_id):
                if cf.folder_id not in seen:
                    seen.add(cf.folder_id)
                    result.append(cf)
        if vision >= 2 and cur.parent_id and cur.parent_id in cache.folders and cur.parent_id not in seen:
            seen.add(cur.parent_id)
            result.append(cache.folders[cur.parent_id])
        if vision >= 3:
            for f in self.get_siblings(cache, folder_id):
                if f.folder_id not in seen:
                    seen.add(f.folder_id)
                    result.append(f)
        return result

    def add_pheromone(self, cache: WorldMemoryCache, folder_id: str, delta: int) -> None:
        rec = cache.folders.get(folder_id)
        if rec is None:
            return
        new_val = max(0, min(99, rec.pheromone + int(delta)))
        if new_val != rec.pheromone:
            rec.pheromone = new_val
            cache.mark_folder_dirty(folder_id)

    def decay_and_sync_pheromones(self, cache: WorldMemoryCache) -> tuple[int, int]:
        """Decay pheromone by 1 every 100 ticks and safely sync _Pxx bottom-up. # [ALIFE-T015]"""
        decayed = 0
        renamed_ok = 0
        # Sort deepest L5 -> L1 so child renames happen before parent path changes
        ordered = sorted(cache.folders.values(), key=lambda f: (-f.level, f.folder_id))
        for rec in ordered:
            if rec.pheromone > 0:
                rec.pheromone -= 1
                decayed += 1
                cache.mark_folder_dirty(rec.folder_id)
            leaf = rec.rel_path.split("\\")[-1]
            new_leaf = PHER_SUFFIX_RE.sub(f"_P{rec.pheromone:02d}", leaf)
            if new_leaf == leaf:
                continue
            parent_prefix = rec.rel_path[: -(len(leaf) + 1)] if "\\" in rec.rel_path else ""
            new_rel = f"{parent_prefix}\\{new_leaf}" if parent_prefix else new_leaf
            if self.warden.safe_rename_folder(rec.rel_path, new_rel):
                self._apply_subtree_rename(cache, rec.rel_path, new_rel)
                renamed_ok += 1
        return decayed, renamed_ok

    @staticmethod
    def _apply_subtree_rename(cache: WorldMemoryCache, old_rel: str, new_rel: str) -> None:
        prefix = old_rel + "\\"
        for folder in list(cache.folders.values()):
            if folder.rel_path == old_rel or folder.rel_path.startswith(prefix):
                cache.folder_by_path.pop(folder.rel_path, None)
                updated = new_rel + folder.rel_path[len(old_rel) :]
                folder.rel_path = updated
                cache.folder_by_path[updated] = folder.folder_id
                cache.mark_folder_dirty(folder.folder_id)
        for ent in cache.entities.values():
            if ent.rel_path == old_rel or ent.rel_path.startswith(prefix):
                ent.rel_path = new_rel + ent.rel_path[len(old_rel) :]
                cache.mark_entity_dirty(ent.entity_id)

    def collapse_folder(
        self,
        cache: WorldMemoryCache,
        folder_id: str,
        current_tick: int,
    ) -> int:
        """Collapse child folder upward into parent, activating 10-tick 1000-file buffer. # [ALIFE-T015]"""
        target = cache.folders.get(folder_id)
        if target is None or not target.parent_id or target.parent_id not in cache.folders:
            return 0
        # Collapse descendants first if any
        for child in self.get_children(cache, folder_id):
            self.collapse_folder(cache, child.folder_id, current_tick)

        parent = cache.folders[target.parent_id]
        self.warden.activate_survival_buffer(parent.rel_path, current_tick)
        parent.buffer_until_tick = current_tick + self.settings.survival_buffer_ticks
        cache.mark_folder_dirty(parent.folder_id)

        moved = 0
        # Evacuate living .cell organisms FIRST bypassing cap so no creature is ever trapped in a collapsing cave
        folder_ents = sorted(cache.folder_entity_list(folder_id), key=lambda e: 0 if e.ext == "cell" else 1)
        for ent in folder_ents:
            try:
                self.warden.move_file(
                    ent.rel_path,
                    ent.filename,
                    parent.rel_path,
                    ent.filename,
                    current_tick=current_tick,
                    dst_count=0 if ent.ext == "cell" else parent.file_count,
                )
            except Exception as exc:
                if not isinstance(exc, Exception):
                    raise
                continue
            ent.folder_id = parent.folder_id
            ent.rel_path = parent.rel_path
            ent.updated_tick = current_tick
            cache.upsert_entity(ent)
            moved += 1

        if not cache.folder_entity_list(folder_id) and not any(e.folder_id == folder_id for e in cache.entities.values()):
            self.warden.prune_empty_folders(
                [cache.folders[pid].rel_path for pid in self.protected_folder_ids if pid in cache.folders]
            )
            cache.remove_folder(folder_id)
        return moved

    def rescue_stranded_entities(self, cache: WorldMemoryCache, current_tick: int, serialize_cell_fn: object | None = None) -> int:
        """Evacuate any creature/matter whose folder_id is missing or broken into a safe L1 root cave (delta == 0). # [ALIFE-V3-RESCUE]"""
        l1_roots = [f for f in cache.folders.values() if f.parent_id is None]
        if not l1_roots:
            return 0
        for rec in list(cache.folders.values()):
            if rec.parent_id is not None and rec.parent_id not in cache.folders:
                fallback = next((r for r in l1_roots if r.biome == rec.biome), l1_roots[0])
                rec.parent_id = fallback.folder_id
                cache.mark_folder_dirty(rec.folder_id)

        rescued = 0
        for idx, ent in enumerate(list(cache.entities.values())):
            if ent.folder_id in cache.folders:
                continue
            dst = min(l1_roots, key=lambda f: f.file_count)
            old_rel = ent.rel_path
            moved_ok = False
            if old_rel and self.warden.file_exists(old_rel, ent.filename):
                try:
                    self.warden.move_file(old_rel, ent.filename, dst.rel_path, ent.filename, current_tick=current_tick, dst_count=0)
                    moved_ok = True
                except Exception as exc:
                    if not isinstance(exc, Exception):
                        raise
            if not moved_ok and ent.ext == "cell" and callable(serialize_cell_fn):
                raw, _ = serialize_cell_fn(ent)
                self.warden.write_file(dst.rel_path, ent.filename, raw, current_tick=current_tick, enforce_capacity=False)
                moved_ok = True
            if moved_ok:
                ent.folder_id = dst.folder_id
                ent.rel_path = dst.rel_path
                ent.pos_x = round(0.25 + (idx % 7) * 0.08, 4)
                ent.pos_y = round(0.25 + ((idx // 7) % 7) * 0.08, 4)
                ent.updated_tick = current_tick
                cache.upsert_entity(ent)
                rescued += 1
        return rescued

    def update_wasteland_flags(self, cache: WorldMemoryCache) -> None:
        cap = self.settings.folder_capacity
        for fid, rec in cache.folders.items():
            ents = cache.folder_entity_list(fid)
            inert_cnt = sum(1 for e in ents if e.is_inert)
            new_flag = 1 if (len(ents) >= cap and inert_cnt * 2 >= cap) else 0
            if new_flag != rec.wasteland:
                rec.wasteland = new_flag
                cache.mark_folder_dirty(fid)

    def reclaim_abandoned_caves(self, cache: WorldMemoryCache, current_tick: int) -> int:
        """Roll stranded matter from orphan or unvisited deep caves (L3..L5) back into reachable parents (delta == 0). # [ALIFE-V3-RECLAIM]"""
        l1_roots = [f for f in cache.folders.values() if f.parent_id is None]
        if not l1_roots:
            return 0
        # 1. Heal any broken parent link so zero caves are unreachable
        for rec in list(cache.folders.values()):
            if rec.parent_id is not None and rec.parent_id not in cache.folders:
                fallback = next((r for r in l1_roots if r.biome == rec.biome), l1_roots[0])
                rec.parent_id = fallback.folder_id
                cache.mark_folder_dirty(rec.folder_id)

        # 2. Mark folders whose subtree has >= 1 living .cell
        active_subtree: set[str] = set()
        for eid in cache.live_cell_ids:
            ent = cache.entities.get(eid)
            cur = cache.folders.get(ent.folder_id) if ent is not None else None
            hops = 0
            while cur is not None and hops < 8:
                active_subtree.add(cur.folder_id)
                cur = cache.folders.get(cur.parent_id) if cur.parent_id else None
                hops += 1

        # 3. Drain stranded matter from abandoned deep caves (L3..L5) upward into reachable parents
        reclaimed = 0
        cap_limit = self.settings.folder_capacity - 20
        ordered = sorted(cache.folders.values(), key=lambda f: (-f.level, f.folder_id))
        for rec in ordered:
            if rec.level < 3 or rec.folder_id in self.protected_folder_ids or rec.folder_id in active_subtree:
                continue
            if current_tick - rec.created_tick < 450 or not rec.parent_id or rec.parent_id not in cache.folders:
                continue
            parent = cache.folders[rec.parent_id]
            for ent in list(cache.folder_entity_list(rec.folder_id)):
                if ent.ext == "cell" or parent.file_count >= cap_limit:
                    continue
                try:
                    self.warden.move_file(ent.rel_path, ent.filename, parent.rel_path, ent.filename, current_tick=current_tick, dst_count=parent.file_count)
                except Exception as exc:
                    if not isinstance(exc, Exception):
                        raise
                    break
                ent.folder_id = parent.folder_id
                ent.rel_path = parent.rel_path
                ent.updated_tick = current_tick
                cache.upsert_entity(ent)
                reclaimed += 1
        if reclaimed > 0:
            self.prune_empty(cache)
        return reclaimed

    def prune_empty(self, cache: WorldMemoryCache) -> list[str]:
        """Prune empty folders L5->L1 from both cache and Warden, strictly protecting occupied caves. # [ALIFE-T015]"""
        occupied_fids = {e.folder_id for e in cache.entities.values() if not e.is_dead}
        protected_paths = [
            cache.folders[pid].rel_path
            for pid in (self.protected_folder_ids | occupied_fids)
            if pid in cache.folders
        ]
        self.warden.prune_empty_folders(protected_paths)
        removed: list[str] = []
        ordered = sorted(cache.folders.values(), key=lambda f: (-f.level, f.folder_id))
        for rec in ordered:
            if rec.folder_id in self.protected_folder_ids or rec.folder_id in occupied_fids:
                continue
            has_ents = bool(cache.folder_entities.get(rec.folder_id))
            has_children = any(other.parent_id == rec.folder_id for other in cache.folders.values())
            if not has_ents and not has_children:
                cache.remove_folder(rec.folder_id)
                removed.append(rec.rel_path)
        return removed
