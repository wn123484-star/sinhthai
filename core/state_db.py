"""SQLite WAL Manifest & In-Memory World Cache for O(1) 3-Phase Engine and Lock-Free UI. # [ALIFE-T005]"""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.validator import fast_dumps, fast_loads


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS folders (
    folder_id TEXT PRIMARY KEY,
    parent_id TEXT,
    rel_path TEXT UNIQUE NOT NULL,
    level INTEGER NOT NULL,
    biome TEXT NOT NULL,
    pheromone INTEGER NOT NULL DEFAULT 0,
    buffer_until_tick INTEGER NOT NULL DEFAULT 0,
    file_count INTEGER NOT NULL DEFAULT 0,
    wasteland INTEGER NOT NULL DEFAULT 0,
    created_tick INTEGER NOT NULL DEFAULT 0,
    dug_by_species TEXT NOT NULL DEFAULT 'GENESIS'
);
CREATE TABLE IF NOT EXISTS entities (
    entity_id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    ext TEXT NOT NULL,
    folder_id TEXT NOT NULL,
    rel_path TEXT NOT NULL,
    energy INTEGER NOT NULL,
    trapped_energy INTEGER NOT NULL DEFAULT 0,
    ttl INTEGER NOT NULL,
    expires_tick INTEGER NOT NULL,
    durability INTEGER NOT NULL DEFAULT 0,
    is_dead INTEGER NOT NULL DEFAULT 0,
    is_inert INTEGER NOT NULL DEFAULT 0,
    species_hash TEXT,
    parent_m TEXT,
    parent_f TEXT,
    generation INTEGER NOT NULL DEFAULT 0,
    created_tick INTEGER NOT NULL,
    updated_tick INTEGER NOT NULL,
    bmr INTEGER NOT NULL DEFAULT 0,
    infected_until_tick INTEGER NOT NULL DEFAULT 0,
    dna_json TEXT,
    checksum TEXT,
    pos_x REAL NOT NULL DEFAULT 0.5,
    pos_y REAL NOT NULL DEFAULT 0.5,
    subtype TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS metrics_history (
    tick INTEGER PRIMARY KEY,
    total_files INTEGER NOT NULL,
    cells INTEGER NOT NULL,
    herbivores INTEGER NOT NULL,
    predators INTEGER NOT NULL,
    scavengers INTEGER NOT NULL,
    food_count INTEGER NOT NULL,
    dung_count INTEGER NOT NULL,
    pher_count INTEGER NOT NULL,
    virx_count INTEGER NOT NULL,
    inert_count INTEGER NOT NULL,
    total_energy INTEGER NOT NULL,
    ice_age_active INTEGER NOT NULL,
    season TEXT NOT NULL,
    tick_ms INTEGER NOT NULL,
    species_count INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS species_registry (
    species_hash TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    parent_species_hash TEXT,
    first_tick INTEGER NOT NULL,
    last_seen_tick INTEGER NOT NULL,
    generation_streak INTEGER NOT NULL DEFAULT 1,
    is_confirmed INTEGER NOT NULL DEFAULT 0,
    population INTEGER NOT NULL DEFAULT 0,
    peak_population INTEGER NOT NULL DEFAULT 0,
    sample_dna_json TEXT NOT NULL,
    diet_role TEXT NOT NULL,
    fitness_score INTEGER NOT NULL DEFAULT 0,
    evo_tag TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS fossils (
    fossil_id INTEGER PRIMARY KEY AUTOINCREMENT,
    species_hash TEXT NOT NULL,
    species_name TEXT NOT NULL,
    parent_species_hash TEXT,
    first_tick INTEGER NOT NULL,
    extinct_tick INTEGER NOT NULL,
    peak_population INTEGER NOT NULL,
    cause TEXT NOT NULL,
    sample_dna_json TEXT NOT NULL,
    svg_markup TEXT NOT NULL,
    fitness_score INTEGER NOT NULL DEFAULT 0,
    diet_role TEXT NOT NULL DEFAULT 'herbivore',
    evo_tag TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS elite_hall (
    species_hash TEXT PRIMARY KEY,
    species_name TEXT NOT NULL,
    diet_role TEXT NOT NULL,
    evo_tag TEXT NOT NULL DEFAULT '',
    fitness_score INTEGER NOT NULL DEFAULT 0,
    generation_streak INTEGER NOT NULL DEFAULT 1,
    peak_population INTEGER NOT NULL DEFAULT 1,
    lifespan_ticks INTEGER NOT NULL DEFAULT 0,
    extinct_tick INTEGER NOT NULL DEFAULT 0,
    revival_count INTEGER NOT NULL DEFAULT 0,
    last_revived_tick INTEGER NOT NULL DEFAULT -1000,
    sample_dna_json TEXT NOT NULL,
    svg_markup TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS god_commands (
    cmd_id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_ts REAL NOT NULL,
    command TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    processed_tick INTEGER
);
CREATE TABLE IF NOT EXISTS simulation_meta (
    meta_key TEXT PRIMARY KEY,
    meta_value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS event_timeline (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    tick INTEGER NOT NULL,
    created_ts REAL NOT NULL,
    category TEXT NOT NULL,
    level TEXT NOT NULL,
    title TEXT NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS corridors (
    corridor_id TEXT PRIMARY KEY,
    src_folder_id TEXT NOT NULL,
    dst_folder_id TEXT NOT NULL,
    ecotone_folder_id TEXT NOT NULL DEFAULT '',
    bridge_type TEXT NOT NULL,
    biome_mix TEXT NOT NULL DEFAULT '',
    stability INTEGER NOT NULL DEFAULT 100,
    flux_count INTEGER NOT NULL DEFAULT 0,
    created_tick INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_corridors_active ON corridors(is_active, src_folder_id, dst_folder_id);
CREATE INDEX IF NOT EXISTS idx_events_tick ON event_timeline(tick DESC);
CREATE INDEX IF NOT EXISTS idx_entities_folder ON entities(folder_id);
CREATE INDEX IF NOT EXISTS idx_entities_dead ON entities(is_dead, entity_id, ext, folder_id, energy, is_inert, species_hash, pos_x, pos_y);
CREATE INDEX IF NOT EXISTS idx_entities_species ON entities(species_hash);
CREATE INDEX IF NOT EXISTS idx_species_last ON species_registry(last_seen_tick);
CREATE INDEX IF NOT EXISTS idx_god_status ON god_commands(status);
"""


@dataclass
class CorridorRecord:
    """Directed/undirected cross-biome Ecotone or cross-tier ecological bridge. # [ALIFE-V8-ECOTONE]"""

    corridor_id: str
    src_folder_id: str
    dst_folder_id: str
    ecotone_folder_id: str = ""
    bridge_type: str = "CROSS_BIOME"  # CROSS_BIOME | CROSS_TIER | BIO_EXCAVATED
    biome_mix: str = ""
    stability: int = 100
    flux_count: int = 0
    created_tick: int = 0
    is_active: int = 1


@dataclass
class FolderRecord:
    folder_id: str
    parent_id: str | None
    rel_path: str
    level: int
    biome: str
    pheromone: int = 0
    buffer_until_tick: int = 0
    file_count: int = 0
    wasteland: int = 0
    created_tick: int = 0
    dug_by_species: str = "GENESIS"


@dataclass
class EntityRecord:
    entity_id: str
    filename: str
    ext: str
    folder_id: str
    rel_path: str
    energy: int
    trapped_energy: int
    ttl: int
    expires_tick: int
    durability: int
    is_dead: int
    is_inert: int
    species_hash: str
    parent_m: str
    parent_f: str
    generation: int
    created_tick: int
    updated_tick: int
    bmr: int
    infected_until_tick: int
    dna_json: str
    checksum: str
    pos_x: float = 0.5
    pos_y: float = 0.5
    subtype: str = ""
    dna_cache: dict[str, Any] | None = field(default=None, repr=False, compare=False)
    disk_dirty: bool = field(default=False, repr=False, compare=False)
    in_db: bool = field(default=False, repr=False, compare=False)
    struct_dirty: bool = field(default=True, repr=False, compare=False)
    diet_role: str = field(default="", repr=False, compare=False)
    last_diet_tag: str = field(default="", repr=False, compare=False)
    parent_species_hash: str = field(default="", repr=False, compare=False)
    last_rich_folder_id: str = field(default="", repr=False, compare=False)
    trait_profile_cache: Any = field(default=None, repr=False, compare=False)

    def get_trait_profile(self) -> Any:
        if self.trait_profile_cache is None:
            from entities.traits_catalog import aggregate_trait_effects
            self.trait_profile_cache = aggregate_trait_effects(self.get_dna().get("traits"))
        return self.trait_profile_cache

    def get_dna(self) -> dict[str, Any]:
        if self.dna_cache is None and self.dna_json:
            self.dna_cache = fast_loads(self.dna_json)
        return self.dna_cache if self.dna_cache is not None else {}

    def set_dna(self, dna: dict[str, Any], checksum: str = "") -> None:
        self.dna_cache = dna
        self.trait_profile_cache = None
        self.dna_json = fast_dumps(dna).decode("utf-8")
        if checksum:
            self.checksum = checksum
        self.disk_dirty = True


def generate_cell_filename(tick: int, parent_m: str, parent_f: str, queue_index: int, evo_tag: str = "") -> str:
    """O(1) collision-free cell naming with optional evolutionary suffix tag. # [ALIFE-V3-MATTER]"""
    pm = "".join(ch for ch in (parent_m or "ADAM") if ch.isalnum() or ch == "_")[:10] or "ADAM"
    pf = "".join(ch for ch in (parent_f or "EVE") if ch.isalnum() or ch == "_")[:10] or "EVE"
    tag = "".join(ch for ch in (evo_tag or "").upper() if ch.isalnum() or ch == "_")[:10]
    if tag:
        return f"{int(tick)}_{pm}_{pf}_{int(queue_index)}_{tag}.cell"
    return f"{int(tick)}_{pm}_{pf}_{int(queue_index)}.cell"


class WorldMemoryCache:
    """In-memory state cache flushed to SQLite WAL in one atomic transaction per tick. # [ALIFE-V2-T006]"""

    def __init__(self) -> None:
        self.folders: dict[str, FolderRecord] = {}
        self.folder_by_path: dict[str, str] = {}
        self.children_by_parent: dict[str | None, set[str]] = {}
        self.entities: dict[str, EntityRecord] = {}
        self.entity_folder: dict[str, str] = {}
        self.folder_entities: dict[str, set[str]] = {}
        self.live_cell_ids: set[str] = set()
        self.pher_ids: set[str] = set()
        self.virx_ids: set[str] = set()
        self.plsm_ids: set[str] = set()
        self.inert_ids: set[str] = set()
        self.corridors: dict[str, CorridorRecord] = {}
        self.corridor_adj: dict[str, list[tuple[str, str]]] = {}
        self.dirty_corridors: set[str] = set()
        self.deleted_corridors: set[str] = set()
        self.discovered_traits: set[str] = set()
        self.hgt_transfers_total: int = 0
        self.corridor_flux_total: int = 0
        self.hybrid_births_total: int = 0
        self.species: dict[str, dict[str, Any]] = {}
        self.species_parent_links: dict[str, str] = {}
        self.dirty_folders: set[str] = set()
        self.deleted_folders: set[str] = set()
        self.dirty_entities: set[str] = set()
        self.deleted_entities: set[str] = set()
        self.dirty_species: set[str] = set()
        self.pending_fossils: list[dict[str, Any]] = []
        self.pending_elites: list[dict[str, Any]] = []
        self.pending_metrics: list[tuple[Any, ...]] = []
        self.pending_events: list[tuple[int, float, str, str, str, str]] = []
        self.pending_meta: dict[str, str] = {}
        self.recent_fx: list[dict[str, Any]] = []
        self._id_seq: int = 0

    def push_fx(self, fx: dict[str, Any]) -> None:
        self.recent_fx.append(fx)
        if len(self.recent_fx) > 80:
            self.recent_fx = self.recent_fx[-60:]

    def log_event(self, tick: int, category: str, level: str, title: str, detail_json: str = "{}") -> None:
        self.pending_events.append((int(tick), time.time(), str(category), str(level), str(title), str(detail_json)))

    def next_entity_id(self, prefix: str = "E") -> str:
        self._id_seq += 1
        return f"{prefix}{self._id_seq}"

    def set_id_sequence(self, value: int) -> None:
        self._id_seq = max(self._id_seq, int(value))

    def upsert_folder(self, folder: FolderRecord) -> None:
        old = self.folders.get(folder.folder_id)
        if old is not None:
            if old.rel_path != folder.rel_path:
                self.folder_by_path.pop(old.rel_path, None)
            if old.parent_id != folder.parent_id:
                pset = self.children_by_parent.get(old.parent_id)
                if pset is not None:
                    pset.discard(folder.folder_id)
        self.folders[folder.folder_id] = folder
        self.folder_by_path[folder.rel_path] = folder.folder_id
        self.children_by_parent.setdefault(folder.parent_id, set()).add(folder.folder_id)
        self.folder_entities.setdefault(folder.folder_id, set())
        self.dirty_folders.add(folder.folder_id)
        self.deleted_folders.discard(folder.folder_id)

    def remove_folder(self, folder_id: str) -> None:
        rec = self.folders.pop(folder_id, None)
        if rec is not None:
            self.folder_by_path.pop(rec.rel_path, None)
            pset = self.children_by_parent.get(rec.parent_id)
            if pset is not None:
                pset.discard(folder_id)
        self.children_by_parent.pop(folder_id, None)
        self.folder_entities.pop(folder_id, None)
        self.dirty_folders.discard(folder_id)
        self.deleted_folders.add(folder_id)
        for cid, cor in list(self.corridors.items()):
            if folder_id in (cor.src_folder_id, cor.dst_folder_id, cor.ecotone_folder_id):
                self.remove_corridor(cid)

    def _rebuild_corridor_adj(self) -> None:
        adj: dict[str, list[tuple[str, str]]] = {}
        for cid, cor in self.corridors.items():
            if not cor.is_active:
                continue
            pairs: tuple[tuple[str, str], ...] = (
                ((cor.src_folder_id, cor.ecotone_folder_id), (cor.ecotone_folder_id, cor.dst_folder_id))
                if cor.ecotone_folder_id
                else ((cor.src_folder_id, cor.dst_folder_id),)
            )
            for a, b in pairs:
                if a and b and a != b:
                    adj.setdefault(a, []).append((b, cid))
                    adj.setdefault(b, []).append((a, cid))
        self.corridor_adj = adj

    def upsert_corridor(self, corridor: CorridorRecord, *, rebuild_index: bool = True) -> None:
        is_new = corridor.corridor_id not in self.corridors
        self.corridors[corridor.corridor_id] = corridor
        self.dirty_corridors.add(corridor.corridor_id)
        self.deleted_corridors.discard(corridor.corridor_id)
        if rebuild_index and is_new:
            self._rebuild_corridor_adj()

    def remove_corridor(self, corridor_id: str) -> None:
        if self.corridors.pop(corridor_id, None) is not None:
            self._rebuild_corridor_adj()
        self.dirty_corridors.discard(corridor_id)
        self.deleted_corridors.add(corridor_id)

    def get_corridor_neighbors(self, folder_id: str) -> list[tuple[FolderRecord, CorridorRecord]]:
        """O(degree) lookup of adjacent folders reachable across active Ecotone/Cross-Tier corridors. # [ALIFE-V8-ECOTONE]"""
        edges = self.corridor_adj.get(folder_id)
        if not edges:
            return []
        out: list[tuple[FolderRecord, CorridorRecord]] = []
        seen: set[str] = set()
        for nid, cid in edges:
            if nid not in seen and nid in self.folders and cid in self.corridors:
                seen.add(nid)
                out.append((self.folders[nid], self.corridors[cid]))
        return out

    def upsert_entity(self, ent: EntityRecord) -> None:
        old = self.entities.get(ent.entity_id)
        prev_fid = self.entity_folder.get(ent.entity_id)
        if prev_fid is None and old is not None:
            prev_fid = old.folder_id
        if prev_fid is None or prev_fid != ent.folder_id or old is None or old.rel_path != ent.rel_path or old.ext != ent.ext or old.is_dead != ent.is_dead or old.species_hash != ent.species_hash:
            ent.struct_dirty = True
        if prev_fid is not None and prev_fid != ent.folder_id:
            prev_set = self.folder_entities.get(prev_fid)
            if prev_set is not None and ent.entity_id in prev_set:
                prev_set.discard(ent.entity_id)
                if prev_fid in self.folders:
                    self.folders[prev_fid].file_count = len(prev_set)
                    self.dirty_folders.add(prev_fid)
        self.entities[ent.entity_id] = ent
        self.entity_folder[ent.entity_id] = ent.folder_id
        fset = self.folder_entities.setdefault(ent.folder_id, set())
        fset.add(ent.entity_id)
        if ent.folder_id in self.folders:
            self.folders[ent.folder_id].file_count = len(fset)
            self.dirty_folders.add(ent.folder_id)
        self._sync_type_sets(ent)
        self.dirty_entities.add(ent.entity_id)
        self.deleted_entities.discard(ent.entity_id)

    def _sync_type_sets(self, ent: EntityRecord) -> None:
        eid = ent.entity_id
        if ent.ext == "cell" and not ent.is_dead:
            self.live_cell_ids.add(eid)
        else:
            self.live_cell_ids.discard(eid)
        if ent.ext == "pher":
            self.pher_ids.add(eid)
        else:
            self.pher_ids.discard(eid)
        if ent.ext == "virx":
            self.virx_ids.add(eid)
        else:
            self.virx_ids.discard(eid)
        if ent.ext == "plsm":
            self.plsm_ids.add(eid)
        else:
            self.plsm_ids.discard(eid)
        if ent.is_inert:
            self.inert_ids.add(eid)
        else:
            self.inert_ids.discard(eid)

    def remove_entity(self, entity_id: str) -> EntityRecord | None:
        ent = self.entities.pop(entity_id, None)
        prev_fid = self.entity_folder.pop(entity_id, None)
        for fid in {f for f in (prev_fid, ent.folder_id if ent is not None else None) if f}:
            fset = self.folder_entities.get(fid)
            if fset is not None and entity_id in fset:
                fset.discard(entity_id)
                if fid in self.folders:
                    self.folders[fid].file_count = len(fset)
                    self.dirty_folders.add(fid)
        self.live_cell_ids.discard(entity_id)
        self.pher_ids.discard(entity_id)
        self.virx_ids.discard(entity_id)
        self.plsm_ids.discard(entity_id)
        self.inert_ids.discard(entity_id)
        self.dirty_entities.discard(entity_id)
        self.deleted_entities.add(entity_id)
        return ent

    def mark_entity_dirty(self, entity_id: str) -> None:
        if entity_id in self.entities:
            self.dirty_entities.add(entity_id)

    def mark_folder_dirty(self, folder_id: str) -> None:
        if folder_id in self.folders:
            self.dirty_folders.add(folder_id)

    def folder_entity_list(self, folder_id: str) -> list[EntityRecord]:
        ids = self.folder_entities.get(folder_id)
        if not ids:
            return []
        return [self.entities[eid] for eid in ids if eid in self.entities]

    def total_universe_energy(self) -> int:
        return sum(e.energy + e.trapped_energy for e in self.entities.values())


class StateDB:
    """Manages manifest.sqlite3 in WAL mode with single-transaction tick commits. # [ALIFE-T005]"""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._configure_pragmas()
        self.conn.executescript(SCHEMA_SQL)
        self._ensure_v2_columns()
        self.conn.commit()

    def _ensure_v2_columns(self) -> None:
        cols = {row["name"] for row in self.conn.execute("PRAGMA table_info(folders)").fetchall()}
        if "created_tick" not in cols:
            self.conn.execute("ALTER TABLE folders ADD COLUMN created_tick INTEGER NOT NULL DEFAULT 0")
        if "dug_by_species" not in cols:
            self.conn.execute("ALTER TABLE folders ADD COLUMN dug_by_species TEXT NOT NULL DEFAULT 'GENESIS'")
        ecols = {row["name"] for row in self.conn.execute("PRAGMA table_info(entities)").fetchall()}
        if "subtype" not in ecols:
            self.conn.execute("ALTER TABLE entities ADD COLUMN subtype TEXT NOT NULL DEFAULT ''")
        idx_cols = {row["name"] for row in self.conn.execute("PRAGMA index_info(idx_entities_dead)").fetchall()}
        if "folder_id" not in idx_cols:
            self.conn.execute("DROP INDEX IF EXISTS idx_entities_dead")
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_entities_dead ON entities(is_dead, entity_id, ext, folder_id, energy, is_inert, species_hash, pos_x, pos_y)"
            )
        scols = {row["name"] for row in self.conn.execute("PRAGMA table_info(species_registry)").fetchall()}
        if "fitness_score" not in scols:
            self.conn.execute("ALTER TABLE species_registry ADD COLUMN fitness_score INTEGER NOT NULL DEFAULT 0")
        if "evo_tag" not in scols:
            self.conn.execute("ALTER TABLE species_registry ADD COLUMN evo_tag TEXT NOT NULL DEFAULT ''")
        fcols = {row["name"] for row in self.conn.execute("PRAGMA table_info(fossils)").fetchall()}
        if "fitness_score" not in fcols:
            self.conn.execute("ALTER TABLE fossils ADD COLUMN fitness_score INTEGER NOT NULL DEFAULT 0")
        if "diet_role" not in fcols:
            self.conn.execute("ALTER TABLE fossils ADD COLUMN diet_role TEXT NOT NULL DEFAULT 'herbivore'")
        if "evo_tag" not in fcols:
            self.conn.execute("ALTER TABLE fossils ADD COLUMN evo_tag TEXT NOT NULL DEFAULT ''")

    def reset_all_tables(self) -> None:
        """Atomically wipe universe state tables for RESET_UNIVERSE while preserving god_commands. # [ALIFE-V2-T012]"""
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN IMMEDIATE;")
            for tbl in ("entities", "folders", "corridors", "metrics_history", "species_registry", "fossils", "elite_hall", "simulation_meta", "event_timeline"):
                cur.execute(f"DELETE FROM {tbl}")
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def reconcile_with_cache(self, cache: WorldMemoryCache) -> tuple[int, int]:
        """Purge any orphan/ghost rows in SQLite folders & entities not present in live WorldMemoryCache. # [ALIFE-V3-SYNC]"""
        db_fids = {str(r[0]) for r in self.conn.execute("SELECT folder_id FROM folders").fetchall()}
        db_eids = {str(r[0]) for r in self.conn.execute("SELECT entity_id FROM entities").fetchall()}
        db_cids = {str(r[0]) for r in self.conn.execute("SELECT corridor_id FROM corridors").fetchall()}
        stale_fids = [(fid,) for fid in (db_fids - set(cache.folders.keys()))]
        stale_eids = [(eid,) for eid in (db_eids - set(cache.entities.keys()))]
        stale_cids = [(cid,) for cid in (db_cids - set(cache.corridors.keys()))]
        if not stale_fids and not stale_eids and not stale_cids:
            return 0, 0
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN IMMEDIATE;")
            if stale_eids:
                cur.executemany("DELETE FROM entities WHERE entity_id = ?", stale_eids)
            if stale_fids:
                cur.executemany("DELETE FROM folders WHERE folder_id = ?", stale_fids)
            if stale_cids:
                cur.executemany("DELETE FROM corridors WHERE corridor_id = ?", stale_cids)
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        return len(stale_fids), len(stale_eids)

    def compact_history(self, current_tick: int) -> None:
        """Enforce 24/7 rolling retention + SQLite memory shrink + WAL checkpoint (flat RAM forever). # [ALIFE-V5-247]"""
        import gc
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN IMMEDIATE;")
            cur.execute("DELETE FROM metrics_history WHERE tick < ?", (max(0, int(current_tick) - 8000),))
            cur.execute(
                "DELETE FROM event_timeline WHERE event_id NOT IN "
                "(SELECT event_id FROM event_timeline ORDER BY event_id DESC LIMIT 1500)"
            )
            cur.execute(
                "DELETE FROM fossils WHERE fossil_id NOT IN "
                "(SELECT fossil_id FROM fossils ORDER BY fitness_score DESC, extinct_tick DESC LIMIT 600)"
            )
            cur.execute(
                "DELETE FROM elite_hall WHERE species_hash NOT IN "
                "(SELECT species_hash FROM elite_hall ORDER BY fitness_score DESC LIMIT 300)"
            )
            cur.execute(
                "DELETE FROM species_registry WHERE population = 0 AND last_seen_tick < ? "
                "AND species_hash NOT IN (SELECT species_hash FROM elite_hall)",
                (max(0, int(current_tick) - 4000),),
            )
            self.conn.commit()
            self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            self.conn.execute("PRAGMA shrink_memory;")
            gc.collect()
        except Exception:
            self.conn.rollback()

    def _configure_pragmas(self) -> None:
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA synchronous=NORMAL;")
        self.conn.execute("PRAGMA busy_timeout=5000;")
        self.conn.execute("PRAGMA temp_store=MEMORY;")
        self.conn.execute("PRAGMA cache_size=-8000;")

    def open_readonly_connection(self) -> sqlite3.Connection:
        """Open strict Read-Only (?mode=ro) connection for GodEye and tests. # [ALIFE-T005]"""
        uri = self.db_path.resolve().as_uri() + "?mode=ro"
        ro = sqlite3.connect(uri, uri=True, timeout=5.0, check_same_thread=False)
        ro.row_factory = sqlite3.Row
        ro.execute("PRAGMA busy_timeout=5000;")
        ro.execute("PRAGMA query_only=ON;")
        return ro

    def _flush_entities(self, cur: sqlite3.Cursor, cache: WorldMemoryCache) -> None:
        if cache.deleted_entities:
            cur.executemany("DELETE FROM entities WHERE entity_id = ?", [(eid,) for eid in cache.deleted_entities])
        if not cache.dirty_entities:
            return
        inserts: list[tuple[Any, ...]] = []
        updates: list[tuple[Any, ...]] = []
        flushed_ents: list[EntityRecord] = []
        for eid in cache.dirty_entities:
            ent = cache.entities.get(eid)
            if ent is None:
                continue
            flushed_ents.append(ent)
            if not ent.in_db or ent.struct_dirty:
                inserts.append(self._entity_tuple(ent))
            else:
                updates.append(
                    (
                        int(ent.energy), int(ent.trapped_energy), int(ent.durability),
                        int(ent.updated_tick), int(ent.infected_until_tick),
                        ent.checksum, float(ent.pos_x), float(ent.pos_y), ent.entity_id,
                    )
                )
        if inserts:
            cur.executemany(
                """
                INSERT OR REPLACE INTO entities (
                    entity_id, filename, ext, folder_id, rel_path, energy, trapped_energy,
                    ttl, expires_tick, durability, is_dead, is_inert, species_hash,
                    parent_m, parent_f, generation, created_tick, updated_tick,
                    bmr, infected_until_tick, dna_json, checksum, pos_x, pos_y, subtype
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                inserts,
            )
        if updates:
            cur.executemany(
                """
                UPDATE entities SET
                    energy = ?, trapped_energy = ?, durability = ?, updated_tick = ?,
                    infected_until_tick = ?, checksum = ?, pos_x = ?, pos_y = ?
                WHERE entity_id = ?
                """,
                updates,
            )
        for ent in flushed_ents:
            ent.in_db = True
            ent.struct_dirty = False

    def _flush_species_fossils_elites(self, cur: sqlite3.Cursor, cache: WorldMemoryCache) -> None:
        if cache.dirty_species:
            cur.executemany(
                """
                INSERT OR REPLACE INTO species_registry (
                    species_hash, name, parent_species_hash, first_tick, last_seen_tick,
                    generation_streak, is_confirmed, population, peak_population,
                    sample_dna_json, diet_role, fitness_score, evo_tag
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [self._species_tuple(cache.species[sh]) for sh in cache.dirty_species if sh in cache.species],
            )
        if cache.pending_fossils:
            cur.executemany(
                """
                INSERT INTO fossils (
                    species_hash, species_name, parent_species_hash, first_tick,
                    extinct_tick, peak_population, cause, sample_dna_json, svg_markup,
                    fitness_score, diet_role, evo_tag
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        f["species_hash"], f["species_name"], f.get("parent_species_hash"),
                        int(f["first_tick"]), int(f["extinct_tick"]), int(f["peak_population"]),
                        f["cause"], f["sample_dna_json"], f["svg_markup"],
                        int(f.get("fitness_score", 0)), str(f.get("diet_role", "herbivore")), str(f.get("evo_tag", "")),
                    )
                    for f in cache.pending_fossils
                ],
            )
        if cache.pending_elites:
            cur.executemany(
                """
                INSERT OR REPLACE INTO elite_hall (
                    species_hash, species_name, diet_role, evo_tag, fitness_score,
                    generation_streak, peak_population, lifespan_ticks, extinct_tick,
                    revival_count, last_revived_tick, sample_dna_json, svg_markup
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        el["species_hash"], el["species_name"], el["diet_role"], el.get("evo_tag", ""),
                        int(el.get("fitness_score", 0)), int(el.get("generation_streak", 1)),
                        int(el.get("peak_population", 1)), int(el.get("lifespan_ticks", 0)),
                        int(el.get("extinct_tick", 0)), int(el.get("revival_count", 0)),
                        int(el.get("last_revived_tick", -1000)), el["sample_dna_json"], el.get("svg_markup", ""),
                    )
                    for el in cache.pending_elites
                ],
            )

    def flush_cache(self, cache: WorldMemoryCache) -> None:
        """Persist all dirty cache deltas to SQLite in 1 atomic transaction. # [ALIFE-T006]"""
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN IMMEDIATE;")
            self._flush_entities(cur, cache)
            if cache.deleted_folders:
                cur.executemany("DELETE FROM folders WHERE folder_id = ?", [(fid,) for fid in cache.deleted_folders])
            if cache.dirty_folders:
                cur.executemany(
                    """
                    INSERT OR REPLACE INTO folders (
                        folder_id, parent_id, rel_path, level, biome, pheromone,
                        buffer_until_tick, file_count, wasteland, created_tick, dug_by_species
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [self._folder_tuple(cache.folders[fid]) for fid in cache.dirty_folders if fid in cache.folders],
                )
            if cache.deleted_corridors:
                cur.executemany("DELETE FROM corridors WHERE corridor_id = ?", [(cid,) for cid in cache.deleted_corridors])
            if cache.dirty_corridors:
                cur.executemany(
                    """
                    INSERT OR REPLACE INTO corridors (
                        corridor_id, src_folder_id, dst_folder_id, ecotone_folder_id,
                        bridge_type, biome_mix, stability, flux_count, created_tick, is_active
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [self._corridor_tuple(cache.corridors[cid]) for cid in cache.dirty_corridors if cid in cache.corridors],
                )
            self._flush_species_fossils_elites(cur, cache)
            if cache.pending_metrics:
                cur.executemany(
                    """
                    INSERT OR REPLACE INTO metrics_history (
                        tick, total_files, cells, herbivores, predators, scavengers,
                        food_count, dung_count, pher_count, virx_count, inert_count,
                        total_energy, ice_age_active, season, tick_ms, species_count
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    cache.pending_metrics,
                )
            if cache.pending_meta:
                cur.executemany(
                    "INSERT OR REPLACE INTO simulation_meta (meta_key, meta_value) VALUES (?, ?)",
                    list(cache.pending_meta.items()),
                )
            if cache.pending_events:
                cur.executemany(
                    "INSERT INTO event_timeline (tick, created_ts, category, level, title, detail_json) VALUES (?, ?, ?, ?, ?, ?)",
                    cache.pending_events,
                )
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise
        cache.deleted_entities.clear()
        cache.dirty_entities.clear()
        cache.deleted_folders.clear()
        cache.dirty_folders.clear()
        cache.deleted_corridors.clear()
        cache.dirty_corridors.clear()
        cache.dirty_species.clear()
        cache.pending_fossils.clear()
        cache.pending_elites.clear()
        cache.pending_metrics.clear()
        cache.pending_events.clear()
        cache.pending_meta.clear()

    @staticmethod
    def _entity_tuple(e: EntityRecord) -> tuple[Any, ...]:
        return (
            e.entity_id, e.filename, e.ext, e.folder_id, e.rel_path,
            int(e.energy), int(e.trapped_energy), int(e.ttl), int(e.expires_tick),
            int(e.durability), int(e.is_dead), int(e.is_inert), e.species_hash,
            e.parent_m, e.parent_f, int(e.generation), int(e.created_tick), int(e.updated_tick),
            int(e.bmr), int(e.infected_until_tick), e.dna_json, e.checksum,
            float(e.pos_x), float(e.pos_y), str(e.subtype or ""),
        )

    @staticmethod
    def _folder_tuple(f: FolderRecord) -> tuple[Any, ...]:
        return (
            f.folder_id, f.parent_id, f.rel_path, int(f.level), f.biome,
            int(f.pheromone), int(f.buffer_until_tick), int(f.file_count), int(f.wasteland),
            int(f.created_tick), str(f.dug_by_species),
        )

    @staticmethod
    def _corridor_tuple(c: CorridorRecord) -> tuple[Any, ...]:
        return (
            c.corridor_id, c.src_folder_id, c.dst_folder_id, c.ecotone_folder_id,
            c.bridge_type, c.biome_mix, int(c.stability), int(c.flux_count),
            int(c.created_tick), int(c.is_active),
        )

    @staticmethod
    def _species_tuple(s: dict[str, Any]) -> tuple[Any, ...]:
        return (
            s["species_hash"], s["name"], s.get("parent_species_hash"),
            int(s["first_tick"]), int(s["last_seen_tick"]), int(s.get("generation_streak", 1)),
            int(s.get("is_confirmed", 0)), int(s.get("population", 0)), int(s.get("peak_population", 0)),
            s["sample_dna_json"], s.get("diet_role", "herbivore"),
            int(s.get("fitness_score", 0)), str(s.get("evo_tag", "")),
        )

    def load_into_cache(self, cache: WorldMemoryCache) -> dict[str, str]:
        """Hydrate WorldMemoryCache and simulation metadata from SQLite (recovery). # [ALIFE-T005]"""
        for row in self.conn.execute("SELECT * FROM folders"):
            keys = row.keys()
            rec = FolderRecord(
                folder_id=row["folder_id"],
                parent_id=row["parent_id"],
                rel_path=row["rel_path"],
                level=int(row["level"]),
                biome=row["biome"],
                pheromone=int(row["pheromone"]),
                buffer_until_tick=int(row["buffer_until_tick"]),
                file_count=int(row["file_count"]),
                wasteland=int(row["wasteland"]),
                created_tick=int(row["created_tick"]) if "created_tick" in keys else 0,
                dug_by_species=row["dug_by_species"] if "dug_by_species" in keys else "GENESIS",
            )
            cache.folders[rec.folder_id] = rec
            cache.folder_by_path[rec.rel_path] = rec.folder_id
            cache.children_by_parent.setdefault(rec.parent_id, set()).add(rec.folder_id)
            cache.folder_entities.setdefault(rec.folder_id, set())

        max_seq = 0
        for row in self.conn.execute("SELECT * FROM entities"):
            rkeys = row.keys()
            ent = EntityRecord(
                entity_id=row["entity_id"],
                filename=row["filename"],
                ext=row["ext"],
                folder_id=row["folder_id"],
                rel_path=row["rel_path"],
                energy=int(row["energy"]),
                trapped_energy=int(row["trapped_energy"]),
                ttl=int(row["ttl"]),
                expires_tick=int(row["expires_tick"]),
                durability=int(row["durability"]),
                is_dead=int(row["is_dead"]),
                is_inert=int(row["is_inert"]),
                species_hash=row["species_hash"] or "",
                parent_m=row["parent_m"] or "",
                parent_f=row["parent_f"] or "",
                generation=int(row["generation"]),
                created_tick=int(row["created_tick"]),
                updated_tick=int(row["updated_tick"]),
                bmr=int(row["bmr"]),
                infected_until_tick=int(row["infected_until_tick"]),
                dna_json=row["dna_json"] or "",
                checksum=row["checksum"] or "",
                pos_x=float(row["pos_x"]),
                pos_y=float(row["pos_y"]),
                subtype=str(row["subtype"] or "") if "subtype" in rkeys else "",
                in_db=True,
                struct_dirty=False,
            )
            cache.entities[ent.entity_id] = ent
            cache.entity_folder[ent.entity_id] = ent.folder_id
            cache.folder_entities.setdefault(ent.folder_id, set()).add(ent.entity_id)
            cache._sync_type_sets(ent)
            digits = "".join(ch for ch in ent.entity_id if ch.isdigit())
            if digits:
                max_seq = max(max_seq, int(digits))

        for row in self.conn.execute("SELECT * FROM species_registry"):
            cache.species[row["species_hash"]] = dict(row)

        try:
            for row in self.conn.execute("SELECT * FROM corridors"):
                cor = CorridorRecord(
                    corridor_id=row["corridor_id"],
                    src_folder_id=row["src_folder_id"],
                    dst_folder_id=row["dst_folder_id"],
                    ecotone_folder_id=row["ecotone_folder_id"] or "",
                    bridge_type=row["bridge_type"],
                    biome_mix=row["biome_mix"] or "",
                    stability=int(row["stability"]),
                    flux_count=int(row["flux_count"]),
                    created_tick=int(row["created_tick"]),
                    is_active=int(row["is_active"]),
                )
                if cor.src_folder_id in cache.folders and cor.dst_folder_id in cache.folders:
                    if not cor.ecotone_folder_id or cor.ecotone_folder_id in cache.folders:
                        cache.corridors[cor.corridor_id] = cor
            cache._rebuild_corridor_adj()
        except sqlite3.OperationalError:
            pass

        cache.set_id_sequence(max_seq)
        return {row["meta_key"]: row["meta_value"] for row in self.conn.execute("SELECT meta_key, meta_value FROM simulation_meta")}

    def fetch_pending_god_commands(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT cmd_id, command, payload_json FROM god_commands WHERE status = 'PENDING' ORDER BY cmd_id ASC"
        ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            try:
                payload = json.loads(r["payload_json"]) if r["payload_json"] else {}
                if not isinstance(payload, dict):
                    payload = {}
            except ValueError:
                payload = {}
            out.append({"cmd_id": int(r["cmd_id"]), "command": str(r["command"]), "payload": payload})
        return out

    def mark_god_commands_done(self, cmd_ids: list[int], tick: int) -> None:
        if not cmd_ids:
            return
        self.conn.executemany(
            "UPDATE god_commands SET status = 'DONE', processed_tick = ? WHERE cmd_id = ?",
            [(int(tick), int(cid)) for cid in cmd_ids],
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()


def enqueue_god_command(db_path: str | Path, command: str, payload: dict[str, Any] | None = None) -> int:
    """Safely insert a God Control command from GodEye using isolated WAL connection. # [ALIFE-T036]"""
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    try:
        conn.execute("PRAGMA busy_timeout=5000;")
        cur = conn.execute(
            "INSERT INTO god_commands (created_ts, command, payload_json, status) VALUES (?, ?, ?, 'PENDING')",
            (time.time(), str(command), json.dumps(payload or {}, separators=(",", ":"))),
        )
        conn.commit()
        return int(cur.lastrowid)
    finally:
        conn.close()
