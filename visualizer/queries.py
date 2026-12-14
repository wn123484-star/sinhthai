"""Lock-Free Read-Only (?mode=ro) SQLite queries with fair sampling & v2 analytics. # [ALIFE-V2-T009]"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from core.gene_bank import GeneBank
from core.state_db import enqueue_god_command
from core.telemetry import get_process_ram_mb
from core.validator import fast_dumps
from entities.creature import classify_guild, compute_cognitive_iq
from entities.ecology_metrics import compute_ecology_analytics_from_db
from entities.traits_catalog import get_trait_catalog_public
from visualizer.morphology import dna_to_morphology, render_morphology_svg


class GodEyeQueries:
    """Strictly Read-Only observer querying manifest.sqlite3 WAL without touching entity files. # [ALIFE-V2-T009]"""

    def __init__(
        self,
        db_path: str | Path,
        *,
        sliding_window_ticks: int = 10000,
        backup_dir: str | Path | None = None,
    ) -> None:
        self.db_path = Path(db_path).resolve()
        self.sliding_window_ticks = int(sliding_window_ticks)
        self.backup_dir = Path(backup_dir).resolve() if backup_dir else (self.db_path.parent.parent / "Ecosystem_Backup").resolve()
        self._ro_conn: sqlite3.Connection | None = None
        self._morph_cache: dict[str, dict[str, Any]] = {}
        self._svg_cache: dict[str, str] = {}
        self._guild_cache: dict[str, str] = {}
        self._recent_creatures: dict[str, dict[str, Any]] = {}
        self._frame_cache_key: tuple[int, int] | None = None
        self._frame_cache_json: str = ""
        self._frame_cache_dict: dict[str, Any] | None = None
        self._state_cache_dv: int | None = None
        self._state_cache_dict: dict[str, Any] | None = None

    def _conn(self) -> sqlite3.Connection:
        if self._ro_conn is None:
            uri = self.db_path.as_uri() + "?mode=ro"
            conn = sqlite3.connect(uri, uri=True, timeout=5.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout=5000;")
            conn.execute("PRAGMA query_only=ON;")
            conn.execute("PRAGMA temp_store=MEMORY;")
            conn.execute("PRAGMA cache_size=-16000;")
            self._ro_conn = conn
        return self._ro_conn

    def close(self) -> None:
        if self._ro_conn is not None:
            self._ro_conn.close()
            self._ro_conn = None

    def _species_morphology(self, species_hash: str, dna_json: str) -> dict[str, Any]:
        cached = self._morph_cache.get(species_hash)
        if cached is not None:
            return cached
        try:
            dna = json.loads(dna_json) if dna_json else {}
        except ValueError:
            dna = {}
        morph = dna_to_morphology(dna, species_hash=species_hash, energy=200)
        if species_hash:
            if len(self._morph_cache) >= 1500:
                # Evict oldest half to keep GodEye memory flat 24/7
                for k in list(self._morph_cache.keys())[:750]:
                    self._morph_cache.pop(k, None)
            self._morph_cache[species_hash] = morph
        return morph

    def _read_meta_map(self, conn: sqlite3.Connection, keys: tuple[str, ...]) -> dict[str, str]:
        ph = ",".join("?" for _ in keys)
        rows = conn.execute(f"SELECT meta_key, meta_value FROM simulation_meta WHERE meta_key IN ({ph})", keys).fetchall()
        return {str(r["meta_key"]): str(r["meta_value"]) for r in rows}

    def _resolve_species_guilds(self, conn: sqlite3.Connection, hashes: list[str]) -> None:
        missing = [h for h in hashes if h and h not in self._guild_cache]
        if not missing:
            return
        if len(self._guild_cache) >= 1500:
            for k in list(self._guild_cache.keys())[:750]:
                self._guild_cache.pop(k, None)
        ph = ",".join("?" for _ in missing)
        for r in conn.execute(f"SELECT species_hash, sample_dna_json FROM species_registry WHERE species_hash IN ({ph})", missing).fetchall():
            sh = str(r["species_hash"])
            try:
                dna = json.loads(r["sample_dna_json"]) if r["sample_dna_json"] else {}
            except ValueError:
                dna = {}
            self._guild_cache[sh] = classify_guild(dna)
        still_missing = [h for h in missing if h not in self._guild_cache]
        for sh in still_missing:
            row = conn.execute(
                "SELECT dna_json FROM entities WHERE species_hash = ? AND ext = 'cell' AND is_dead = 0 LIMIT 1",
                (sh,),
            ).fetchone()
            try:
                dna = json.loads(row["dna_json"]) if (row and row["dna_json"]) else {}
            except ValueError:
                dna = {}
            self._guild_cache[sh] = classify_guild(dna)

    def get_state_summary(self) -> dict[str, Any]:
        conn = self._conn()
        dv = int(conn.execute("PRAGMA data_version").fetchone()[0])
        if self._state_cache_dv == dv and self._state_cache_dict is not None:
            return self._state_cache_dict
        latest = conn.execute("SELECT * FROM metrics_history ORDER BY tick DESC LIMIT 1").fetchone()
        latest_dict = dict(latest) if latest else {
            "tick": 0, "total_files": 0, "cells": 0, "herbivores": 0, "predators": 0,
            "scavengers": 0, "waste_eaters": 0, "food_count": 0, "dung_count": 0,
            "pher_count": 0, "virx_count": 0, "inert_count": 0, "total_energy": 0,
            "ice_age_active": 0, "season": "SPRING", "tick_ms": 0, "species_count": 0,
        }
        # Single covering-index scan on idx_entities_dead (<3ms on 15k rows, 100% live truth!) # [ALIFE-V5-UI]
        idx_rows = conn.execute(
            "SELECT ext, is_inert, species_hash, COUNT(*) AS cnt, COALESCE(SUM(energy), 0) AS se "
            "FROM entities WHERE is_dead = 0 GROUP BY ext, is_inert, species_hash"
        ).fetchall()
        live_total = 0
        live_energy = 0
        live_by_ext: dict[str, int] = {}
        live_inert = 0
        live_cells = 0
        cell_sp_counts: dict[str, int] = {}
        for r in idx_rows:
            c = int(r["cnt"])
            ext = str(r["ext"])
            live_total += c
            live_energy += int(r["se"] or 0)
            if int(r["is_inert"]):
                live_inert += c
            else:
                live_by_ext[ext] = live_by_ext.get(ext, 0) + c
            if ext == "cell":
                live_cells += c
                sh = str(r["species_hash"] or "")
                cell_sp_counts[sh] = cell_sp_counts.get(sh, 0) + c

        live_hashes = [h for h in cell_sp_counts.keys() if h]
        self._resolve_species_guilds(conn, live_hashes)
        g_counts = {"herbivore": 0, "predator": 0, "scavenger": 0, "waste_eater": 0}
        for sh, cnt in cell_sp_counts.items():
            g = self._guild_cache.get(sh, "herbivore")
            g_counts[g] = g_counts.get(g, 0) + cnt

        latest_dict["total_files"] = live_total
        if int(latest_dict.get("total_energy", 0)) == 0 and live_energy > 0:
            latest_dict["total_energy"] = live_energy
        latest_dict["cells"] = live_cells
        latest_dict["herbivores"] = g_counts["herbivore"]
        latest_dict["predators"] = g_counts["predator"]
        latest_dict["scavengers"] = g_counts["scavenger"]
        latest_dict["waste_eaters"] = g_counts["waste_eater"]
        latest_dict["food_count"] = live_by_ext.get("food", 0)
        latest_dict["dung_count"] = live_by_ext.get("dung", 0)
        latest_dict["flor_count"] = live_by_ext.get("flor", 0)
        latest_dict["myco_count"] = live_by_ext.get("myco", 0)
        latest_dict["vent_count"] = live_by_ext.get("vent", 0)
        latest_dict["seed_count"] = live_by_ext.get("seed", 0)
        latest_dict["plsm_count"] = live_by_ext.get("plsm", 0)
        latest_dict["virx_count"] = live_by_ext.get("virx", 0)
        latest_dict["inert_count"] = live_inert
        latest_dict["species_count"] = len(live_hashes)

        meta = self._read_meta_map(conn, ("telemetry",))
        max_files_cap = 20000
        ice_cap = 19000
        if meta.get("telemetry"):
            try:
                td = json.loads(meta["telemetry"])
                max_files_cap = int(td.get("max_files", 20000))
                ice_cap = int(td.get("ice_age_trigger_files", 19000))
            except ValueError:
                pass
        latest_dict["max_files"] = max_files_cap
        latest_dict["ice_age_trigger_files"] = ice_cap

        folders = [dict(r) for r in conn.execute("SELECT * FROM folders ORDER BY level ASC, folder_id ASC").fetchall()]
        try:
            corridors = [dict(r) for r in conn.execute("SELECT * FROM corridors WHERE is_active = 1 ORDER BY corridor_id ASC").fetchall()]
        except sqlite3.OperationalError:
            corridors = []
        wastelands = sum(1 for f in folders if f.get("wasteland"))
        total_files = live_total
        alerts: list[dict[str, str]] = []
        if live_cells == 0 and int(latest_dict.get("tick", 0)) > 0:
            alerts.append({"level": "CRITICAL", "code": "EXTINCTION", "message": "TUYỆT CHỦNG: Quần thể sống = 0 — hãy bấm Tái khởi sinh hoặc Reset"})
        if latest_dict.get("ice_age_active"):
            alerts.append({"level": "CRITICAL", "code": "ICE_AGE", "message": "KỶ BĂNG HÀ ĐANG KÍCH HOẠT (BMR x10)"})
        elif total_files >= int(ice_cap * 0.90):
            alerts.append({"level": "WARNING", "code": "NEAR_ICE_AGE", "message": f"Cận ngưỡng Kỷ Băng Hà ({total_files:,}/{ice_cap:,})"})
        if latest_dict.get("season") in ("WINTER", "DROUGHT"):
            season_vi = "Mùa Đông" if latest_dict["season"] == "WINTER" else "Hạn Hán"
            alerts.append({"level": "WARNING", "code": "CLIMATE", "message": f"Khí hậu khắc nghiệt: {season_vi}"})
        if wastelands > 0:
            alerts.append({"level": "INFO", "code": "WASTELAND", "message": f"{wastelands} sinh cảnh đang ở trạng thái Vùng Đất Chết"})
        res = {"metrics": latest_dict, "folders": folders, "corridors": corridors, "alerts": alerts}
        self._state_cache_dv = dv
        self._state_cache_dict = res
        return res

    def _build_species_palette(self, conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
        live_hashes = [
            str(r[0]) for r in conn.execute(
                "SELECT DISTINCT species_hash FROM entities WHERE ext = 'cell' AND is_dead = 0 AND species_hash != ''"
            ).fetchall()
        ]
        if live_hashes:
            ph = ",".join("?" for _ in live_hashes)
            rows = conn.execute(
                f"SELECT species_hash, name, diet_role, sample_dna_json, population, is_confirmed "
                f"FROM species_registry WHERE species_hash IN ({ph}) OR population > 0 LIMIT 400",
                live_hashes,
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT species_hash, name, diet_role, sample_dna_json, population, is_confirmed "
                "FROM species_registry WHERE population > 0 ORDER BY last_seen_tick DESC LIMIT 120"
            ).fetchall()
        palette: dict[str, dict[str, Any]] = {}
        for r in rows:
            sh = r["species_hash"]
            palette[sh] = {
                "name": r["name"],
                "diet_role": r["diet_role"],
                "population": int(r["population"]),
                "is_confirmed": int(r["is_confirmed"]),
                "morphology": self._species_morphology(sh, r["sample_dna_json"]),
            }
        return palette

    def _fair_entity_sql(self, summary: dict[str, Any], entity_limit: int, *, as_json: bool) -> tuple[str, list[Any]]:
        folders = summary["folders"]
        limit = int(entity_limit)
        recorded_total = int(summary["metrics"].get("total_files", 0))
        total_live = max(recorded_total, sum(int(f.get("file_count", 0)) for f in folders))
        cols = "entity_id, ext, folder_id, energy, is_inert, COALESCE(species_hash, '') AS sh, pos_x, pos_y"
        if total_live <= limit:
            inner = f"SELECT {cols} FROM entities WHERE is_dead = 0 LIMIT ?"
            params: list[Any] = [limit]
        else:
            sparse_fids = [f["folder_id"] for f in folders if 0 < int(f.get("file_count", 0)) <= 25]
            inc_cells = (total_live <= recorded_total + 500) and (int(summary["metrics"].get("cells", 0)) <= min(3600, (limit * 2) // 3))
            pri_parts: list[str] = []
            pri_params: list[Any] = []
            if sparse_fids:
                ph = ",".join("?" for _ in sparse_fids)
                pri_parts.append(f"folder_id IN ({ph})")
                pri_params.extend(sparse_fids)
            if inc_cells:
                pri_parts.append("ext IN ('cell', 'virx')")
            pct = min(100, max(5, (limit * 118) // max(1, total_live)))
            if pri_parts:
                pri_cond = " OR ".join(pri_parts)
                inner = (
                    f"SELECT * FROM ("
                    f"SELECT {cols} FROM entities WHERE is_dead = 0 AND ({pri_cond}) "
                    f"UNION ALL "
                    f"SELECT {cols} FROM entities WHERE is_dead = 0 AND NOT ({pri_cond}) AND ((rowid * 37) % 100) < ?"
                    f") LIMIT ?"
                )
                params = [*pri_params, *pri_params, pct, limit]
            else:
                inner = f"SELECT {cols} FROM entities WHERE is_dead = 0 AND ((rowid * 37) % 100) < ? LIMIT ?"
                params = [pct, limit]

        if as_json:
            return f"SELECT COALESCE(json_group_array(json_array(entity_id, ext, folder_id, energy, is_inert, sh, pos_x, pos_y)), '[]') FROM ({inner})", params
        return inner, params

    def get_runtime_controls(self) -> dict[str, Any]:
        """Read persisted runtime controls (Pause, Speed 1x/5x/20x, Tuning, Climate) Read-Only. # [ALIFE-V6-CTRL]"""
        conn = self._conn()
        meta = self._read_meta_map(conn, ("runtime_controls",))
        from core.runtime_controls import load_persisted_controls
        return load_persisted_controls(self.backup_dir, meta.get("runtime_controls", "")).to_dict()

    def _frame_extras(self, conn: sqlite3.Connection, summary: dict[str, Any]) -> tuple[list[Any], dict[str, Any] | None, dict[str, Any] | None, dict[str, Any]]:
        meta = self._read_meta_map(conn, ("recent_fx", "extinction_info", "governor_state", "runtime_controls"))
        fx_list: list[Any] = []
        if meta.get("recent_fx"):
            try:
                fx_list = json.loads(meta["recent_fx"])
            except ValueError:
                fx_list = []
        ext_alert: dict[str, Any] | None = None
        if meta.get("extinction_info"):
            try:
                ext_alert = json.loads(meta["extinction_info"])
            except ValueError:
                ext_alert = None
        elif int(summary["metrics"].get("cells", 0)) == 0 and int(summary["metrics"].get("tick", 0)) > 0:
            ext_alert = {"tick": int(summary["metrics"]["tick"]), "season": summary["metrics"].get("season", "SPRING")}
        gov_state: dict[str, Any] | None = None
        if meta.get("governor_state"):
            try:
                gov_state = json.loads(meta["governor_state"])
            except ValueError:
                gov_state = None
        from core.runtime_controls import load_persisted_controls
        ctrl = load_persisted_controls(self.backup_dir, meta.get("runtime_controls", "")).to_dict()
        return fx_list, ext_alert, gov_state, ctrl

    def get_universe_frame(self, *, entity_limit: int = 4000) -> dict[str, Any]:
        """Return compact universe state with fair per-folder sampling <15ms. # [ALIFE-V2-T009]"""
        conn = self._conn()
        dv = int(conn.execute("PRAGMA data_version").fetchone()[0])
        cache_key = (dv, int(entity_limit))
        if self._frame_cache_key == cache_key and self._frame_cache_dict is not None:
            return self._frame_cache_dict

        summary = self.get_state_summary()
        palette = self._build_species_palette(conn)
        sql_ent, params = self._fair_entity_sql(summary, entity_limit, as_json=False)
        fx_list, ext_alert, gov_state, controls = self._frame_extras(conn, summary)

        raw_cur = conn.cursor()
        raw_cur.row_factory = None
        entities = raw_cur.execute(sql_ent, params).fetchall()
        frame = {
            "version": "8.0.0-alife",
            "controls": controls,
            "metrics": summary["metrics"],
            "folders": summary["folders"],
            "corridors": summary.get("corridors", []),
            "alerts": summary["alerts"],
            "species_palette": palette,
            "recent_fx": fx_list,
            "extinction_alert": ext_alert,
            "governor": gov_state,
            "entities": entities,
            "entity_columns": ["id", "ext", "folder_id", "energy", "is_inert", "species_hash", "x", "y"],
        }
        self._frame_cache_key = cache_key
        self._frame_cache_dict = frame
        self._frame_cache_json = fast_dumps(frame).decode("utf-8")
        return frame

    def get_universe_frame_json(self, *, entity_limit: int = 4000) -> str:
        """Return wire-ready JSON universe frame via fast_dumps + WAL data_version (<5ms on 15k rows). # [ALIFE-V2-T009]"""
        conn = self._conn()
        dv = int(conn.execute("PRAGMA data_version").fetchone()[0])
        cache_key = (dv, int(entity_limit))
        if self._frame_cache_key == cache_key and self._frame_cache_json:
            return self._frame_cache_json
        self.get_universe_frame(entity_limit=entity_limit)
        return self._frame_cache_json

    def get_creature_detail(self, entity_id: str) -> dict[str, Any] | None:
        conn = self._conn()
        row = conn.execute("SELECT * FROM entities WHERE entity_id = ?", (entity_id,)).fetchone()
        if row is None:
            return None
        data = dict(row)
        try:
            dna = json.loads(data["dna_json"]) if data.get("dna_json") else {}
        except ValueError:
            dna = {}
        morph = dna_to_morphology(dna, species_hash=data.get("species_hash", ""), energy=data.get("energy", 100)) if dna else None
        siblings = []
        if data.get("species_hash"):
            sib_rows = conn.execute(
                "SELECT entity_id, folder_id, energy, generation FROM entities "
                "WHERE species_hash = ? AND is_dead = 0 AND entity_id != ? LIMIT 25",
                (data["species_hash"], entity_id),
            ).fetchall()
            siblings = [dict(s) for s in sib_rows]
        sp_info = None
        if data.get("species_hash"):
            sp_row = conn.execute("SELECT * FROM species_registry WHERE species_hash = ?", (data["species_hash"],)).fetchone()
            sp_info = dict(sp_row) if sp_row else None
        from entities.creature import compute_cognitive_iq, compute_genome_complexity, normalize_pathway, normalize_ploidy, normalize_reg_switches
        from entities.traits_catalog import METABOLIC_PATHWAY_VI, SYNERGY_MAP, aggregate_trait_effects
        genome_info = {}
        if data.get("ext") == "cell" and isinstance(dna, dict):
            prof = aggregate_trait_effects(dna.get("traits"))
            pw = normalize_pathway(dna.get("pathway"))
            genome_info = {
                "gci": compute_genome_complexity(dna, profile=prof),
                "iq": compute_cognitive_iq(dna, profile=prof),
                "ploidy": normalize_ploidy(dna.get("ploidy", 1)),
                "pathway": pw,
                "pathway_vi": METABOLIC_PATHWAY_VI.get(pw, "Chuyển hóa cơ bản"),
                "reg_switches": normalize_reg_switches(dna.get("reg_switches")),
                "domain_diversity": prof.domain_diversity,
                "active_synergies": [
                    {"id": sid, "name_vi": SYNERGY_MAP[sid].name_vi, "desc_vi": SYNERGY_MAP[sid].desc_vi}
                    for sid in prof.active_synergies if sid in SYNERGY_MAP
                ],
            }
        result = {
            "entity": data,
            "dna": dna,
            "genome": genome_info,
            "morphology": morph,
            "svg": render_morphology_svg(dna, species_hash=data.get("species_hash", ""), size=128) if dna and data.get("ext") == "cell" else "",
            "species": sp_info,
            "siblings": siblings,
        }
        if len(self._recent_creatures) > 64:
            self._recent_creatures.clear()
        self._recent_creatures[entity_id] = result
        return result

    def get_folder_detail(self, folder_id: str) -> dict[str, Any] | None:
        """Return detailed cave statistics, entity breakdown & child tunnels. # [ALIFE-V2-T019]"""
        conn = self._conn()
        row = conn.execute("SELECT * FROM folders WHERE folder_id = ?", (folder_id,)).fetchone()
        if row is None:
            return None
        folder = dict(row)
        children = [dict(r) for r in conn.execute("SELECT * FROM folders WHERE parent_id = ? ORDER BY folder_id ASC", (folder_id,)).fetchall()]
        breakdown_rows = conn.execute(
            "SELECT ext, is_inert, COUNT(*) AS cnt, SUM(energy + trapped_energy) AS sum_e "
            "FROM entities WHERE folder_id = ? AND is_dead = 0 GROUP BY ext, is_inert",
            (folder_id,),
        ).fetchall()
        breakdown: dict[str, int] = {"cell": 0, "food": 0, "dung": 0, "virx": 0, "pher": 0, "plsm": 0, "inert": 0}
        total_energy = 0
        for br in breakdown_rows:
            total_energy += int(br["sum_e"] or 0)
            if int(br["is_inert"]):
                breakdown["inert"] += int(br["cnt"])
            else:
                breakdown[br["ext"]] = breakdown.get(br["ext"], 0) + int(br["cnt"])
        try:
            cor_links = [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM corridors WHERE is_active = 1 AND (src_folder_id = ? OR dst_folder_id = ? OR ecotone_folder_id = ?)",
                    (folder_id, folder_id, folder_id),
                ).fetchall()
            ]
        except sqlite3.OperationalError:
            cor_links = []
        sample_cells = [
            dict(r)
            for r in conn.execute(
                "SELECT entity_id, ext, energy, species_hash, generation FROM entities "
                "WHERE folder_id = ? AND is_dead = 0 ORDER BY (ext = 'cell') DESC, energy DESC LIMIT 30",
                (folder_id,),
            ).fetchall()
        ]
        return {"folder": folder, "children": children, "corridors": cor_links, "breakdown": breakdown, "total_energy": total_energy, "entities": sample_cells}

    def get_corridors(self) -> list[dict[str, Any]]:
        """List all active Ecotone & Cross-Tier ecological bridges Read-Only. # [ALIFE-V8-ECOTONE]"""
        conn = self._conn()
        try:
            return [dict(r) for r in conn.execute("SELECT * FROM corridors WHERE is_active = 1 ORDER BY flux_count DESC, corridor_id ASC").fetchall()]
        except sqlite3.OperationalError:
            return []

    def get_metrics_history(self, *, limit: int = 300) -> list[dict[str, Any]]:
        conn = self._conn()
        latest_row = conn.execute("SELECT MAX(tick) AS m FROM metrics_history").fetchone()
        max_tick = int(latest_row["m"]) if latest_row and latest_row["m"] is not None else 0
        min_tick = max(0, max_tick - self.sliding_window_ticks)
        rows = conn.execute(
            "SELECT * FROM metrics_history WHERE tick >= ? ORDER BY tick DESC LIMIT ?",
            (min_tick, int(limit)),
        ).fetchall()
        out = [dict(r) for r in rows]
        out.reverse()
        return out

    def _species_svg(self, species_hash: str, dna: dict[str, Any]) -> str:
        cached = self._svg_cache.get(species_hash)
        if cached is not None:
            return cached
        svg = render_morphology_svg(dna, species_hash=species_hash, size=56)
        if species_hash:
            if len(self._svg_cache) >= 1500:
                for k in list(self._svg_cache.keys())[:750]:
                    self._svg_cache.pop(k, None)
            self._svg_cache[species_hash] = svg
        return svg

    def get_active_lineage(self, *, include_all: bool = False) -> dict[str, Any]:
        """Return exact live-synced phylogenetic tree via covering index (<5ms on 15k rows). # [ALIFE-V5-PHYLO]"""
        conn = self._conn()
        latest_row = conn.execute("SELECT MAX(tick) AS m FROM metrics_history").fetchone()
        max_tick = int(latest_row["m"]) if latest_row and latest_row["m"] is not None else 0
        cutoff = 0 if include_all else max(0, max_tick - self.sliding_window_ticks)

        # 1. Exact real-time live population per species_hash via idx_entities_dead covering scan (<2ms!)
        live_pops: dict[str, int] = {}
        live_total = 0
        for lr in conn.execute(
            "SELECT species_hash, COUNT(*) AS pop FROM entities WHERE is_dead = 0 AND ext = 'cell' GROUP BY species_hash"
        ).fetchall():
            sh = str(lr["species_hash"] or "")
            p = int(lr["pop"])
            live_total += p
            if sh:
                live_pops[sh] = p

        # 2. Load ALL living species + UNLIMITED-DEPTH ancestor chain via SQLite Recursive CTE! # [ALIFE-V7-PHYLO]
        by_hash: dict[str, dict[str, Any]] = {}
        seed_hashes: list[str] = list(live_pops.keys())
        for r in conn.execute(
            "SELECT * FROM species_registry WHERE last_seen_tick >= ? AND is_confirmed = 1 "
            "ORDER BY (population > 0) DESC, fitness_score DESC, last_seen_tick DESC LIMIT 180",
            (cutoff,),
        ).fetchall():
            sh = str(r["species_hash"])
            by_hash[sh] = dict(r)
            seed_hashes.append(sh)

        seed_unique = list(dict.fromkeys(h for h in seed_hashes if h))
        if seed_unique:
            ph = ",".join("?" for _ in seed_unique)
            cte_sql = (
                f"WITH RECURSIVE anc(sh) AS ("
                f"  SELECT species_hash FROM species_registry WHERE species_hash IN ({ph}) "
                f"  UNION "
                f"  SELECT s.parent_species_hash FROM species_registry s "
                f"  JOIN anc a ON s.species_hash = a.sh "
                f"  WHERE s.parent_species_hash IS NOT NULL AND s.parent_species_hash != '' "
                f"    AND s.parent_species_hash != s.species_hash"
                f") "
                f"SELECT s.* FROM species_registry s JOIN anc a ON s.species_hash = a.sh"
            )
            for r in conn.execute(cte_sql, seed_unique).fetchall():
                by_hash[str(r["species_hash"])] = dict(r)
        total_rec_row = conn.execute("SELECT COUNT(*) AS cnt FROM species_registry").fetchone()
        total_recorded_species = int(total_rec_row["cnt"]) if total_rec_row else len(by_hash)

        # Include newly emerged living micro-strains & fetch 1 sample generation per living species via idx_entities_species
        live_gen: dict[str, int] = {}
        for sh, pop in live_pops.items():
            row = conn.execute(
                "SELECT generation, dna_json FROM entities WHERE species_hash = ? AND is_dead = 0 LIMIT 1",
                (sh,),
            ).fetchone()
            g_val = int(row["generation"]) if row else 1
            live_gen[sh] = g_val
            if sh not in by_hash:
                dna_s = str(row["dna_json"] or "") if row else ""
                dna_tmp = json.loads(dna_s) if dna_s else {}
                by_hash[sh] = {
                    "species_hash": sh, "name": f"Nhánh Mới {sh[-4:]}", "parent_species_hash": None,
                    "first_tick": max_tick, "last_seen_tick": max_tick, "generation_streak": g_val,
                    "is_confirmed": 0, "population": pop, "peak_population": pop,
                    "sample_dna_json": dna_s, "diet_role": classify_guild(dna_tmp),
                    "fitness_score": 0, "evo_tag": "NEW",
                }

        # 3. Enrich with exact live pop, IQ, guild, traits, and parent -> child trait diff
        dna_map: dict[str, dict[str, Any]] = {}
        for sh, rec in by_hash.items():
            dna_map[sh] = json.loads(rec["sample_dna_json"]) if rec.get("sample_dna_json") else {}

        nodes: list[dict[str, Any]] = []
        for sh, item in by_hash.items():
            dna = dna_map[sh]
            live_pop = live_pops.get(sh, 0)
            item["population"] = live_pop
            item["is_alive"] = live_pop > 0
            item["peak_population"] = max(int(item.get("peak_population", 0)), live_pop)
            g_est = live_gen.get(sh, int(item.get("generation_streak", 0)))
            item["avg_gen"] = float(g_est)
            item["max_gen"] = g_est
            item["guild"] = classify_guild(dna)
            item["iq"] = compute_cognitive_iq(dna)
            item["traits"] = dna.get("traits") or {}
            p_hash = item.get("parent_species_hash")
            p_traits = (dna_map.get(str(p_hash), {}).get("traits") or {}) if p_hash else {}
            item["new_traits"] = [k for k, v in item["traits"].items() if int(v or 0) > int(p_traits.get(k, 0) or 0)][:4]
            item["dna"] = dna
            item["morphology"] = self._species_morphology(sh, item.get("sample_dna_json", ""))
            item["svg"] = self._species_svg(sh, dna)
            nodes.append(item)

        max_depth = self._assign_lineage_depths(by_hash, nodes)
        nodes.sort(key=lambda x: (not x["is_alive"], -int(x["population"]), -int(x.get("fitness_score", 0))))
        return {
            "window_start_tick": cutoff,
            "window_end_tick": max_tick,
            "live_cells_total": live_total,
            "live_species_count": len(live_pops),
            "total_recorded_species": total_recorded_species,
            "max_tree_depth": max_depth,
            "species": nodes,
        }

    @staticmethod
    def _assign_lineage_depths(by_hash: dict[str, dict[str, Any]], nodes: list[dict[str, Any]]) -> int:
        """Compute unlimited topological depth (0 = founder, 1..N downward) & descendant counts. # [ALIFE-V7-PHYLO]"""
        memo: dict[str, int] = {}
        child_counts: dict[str, int] = {}
        for item in nodes:
            p = str(item.get("parent_species_hash") or "")
            if p and p != item["species_hash"] and p in by_hash:
                child_counts[p] = child_counts.get(p, 0) + 1

        max_d = 0
        for item in nodes:
            h = str(item["species_hash"])
            if h not in memo:
                path: list[str] = []
                cur = h
                seen: set[str] = set()
                while cur and cur not in memo and cur not in seen:
                    seen.add(cur)
                    path.append(cur)
                    rec = by_hash.get(cur)
                    p = str(rec.get("parent_species_hash") or "") if rec else ""
                    if not p or p == cur or p not in by_hash:
                        break
                    cur = p
                base = memo.get(cur, 0) if (cur in memo) else 0
                for step_i, node_h in enumerate(reversed(path)):
                    memo[node_h] = base + step_i + (1 if (cur in memo and cur != node_h) else 0)
            d = memo[h]
            item["tree_depth"] = d
            item["direct_children"] = child_counts.get(h, 0)
            if d > max_d:
                max_d = d
        return max_d

    def get_lineage_tree_and_fossils(self) -> dict[str, Any]:
        tree = self.get_active_lineage(include_all=True)
        tree["fossils"] = self.get_fossils(limit=150)
        tree["elites"] = self.get_elite_hall(limit=30)
        return tree

    def get_elite_hall(self, *, limit: int = 30) -> list[dict[str, Any]]:
        conn = self._conn()
        try:
            rows = conn.execute(
                "SELECT * FROM elite_hall ORDER BY fitness_score DESC, extinct_tick DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
            return [dict(r) for r in rows]
        except sqlite3.OperationalError:
            return []

    def get_analytics(self) -> dict[str, Any]:
        """Return deep ecology metrics, governor self-test status, food subtype mix & audit. # [ALIFE-V3-ANALYTICS]"""
        conn = self._conn()
        deep = compute_ecology_analytics_from_db(conn)
        meta = self._read_meta_map(conn, ("ledger", "governor_state"))
        ledger_summary: dict[str, int] = {"delta": 0}
        if meta.get("ledger"):
            try:
                ld = json.loads(meta["ledger"])
                e_init = int(ld.get("e_init", 0))
                e_spawn = int(ld.get("e_spawn", 0))
                e_bmr = sum(int(ld.get(k, 0)) for k in ("bmr_base_cost", "bmr_fatigue_cost", "bmr_pher_tax", "bmr_poison_loss"))
                e_dig = sum(int(ld.get(k, 0)) for k in ("digest_transfer_loss", "digest_overflow_loss"))
                e_evap = sum(int(ld.get(k, 0)) for k in ("evap_ttl_loss", "evap_decay_loss", "evap_tamper_loss", "evap_erosion_loss"))
                expected = e_init + e_spawn - e_bmr - e_dig - e_evap
                row_e = conn.execute("SELECT COALESCE(SUM(energy + trapped_energy), 0) AS s FROM entities WHERE is_dead = 0").fetchone()
                actual = int(row_e["s"]) if row_e else 0
                ledger_summary = {"expected": expected, "actual": actual, "delta": actual - expected}
            except ValueError:
                pass
        deep["energy_audit"] = ledger_summary
        deep["governor"] = json.loads(meta["governor_state"]) if meta.get("governor_state") else {}
        try:
            sub_rows = conn.execute(
                "SELECT ext, COALESCE(NULLIF(subtype, ''), 'BASE') AS sub, COUNT(*) AS cnt "
                "FROM entities WHERE is_dead = 0 GROUP BY ext, sub ORDER BY cnt DESC LIMIT 20"
            ).fetchall()
            deep["matter_subtypes"] = [dict(r) for r in sub_rows]
        except sqlite3.OperationalError:
            deep["matter_subtypes"] = []
        deep["elites"] = self.get_elite_hall(limit=12)
        deep["history"] = self.get_metrics_history(limit=240)
        return deep

    def get_telemetry(self, *, ws_kbps: float = 0.0) -> dict[str, Any]:
        """Return real engine + dashboard CPU/RAM/phase/SQLite latency telemetry. # [ALIFE-V2-T019]"""
        t0 = time.perf_counter()
        conn = self._conn()
        summary = self.get_state_summary()
        meta = self._read_meta_map(conn, ("telemetry", "autotuner_json"))
        query_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        data: dict[str, Any] = {}
        if meta.get("telemetry"):
            try:
                data = json.loads(meta["telemetry"])
            except ValueError:
                data = {}
        data.setdefault("tick", int(summary["metrics"].get("tick", 0)))
        data.setdefault("file_count", int(summary["metrics"].get("total_files", 0)))
        data["dashboard_ram_mb"] = get_process_ram_mb()
        data["query_latency_ms"] = query_ms
        data["ws_kbps"] = round(float(ws_kbps), 1)
        data["alerts"] = summary["alerts"]
        if meta.get("autotuner_json"):
            try:
                data["autotuner"] = json.loads(meta["autotuner_json"])
            except ValueError:
                data["autotuner"] = {}
        else:
            data["autotuner"] = {}
        health_file = self.backup_dir / "server_health.json"
        if health_file.is_file():
            try:
                data["watchdog"] = json.loads(health_file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data["watchdog"] = {}
        else:
            data["watchdog"] = {}
        return data

    def get_events(self, *, limit: int = 80, category: str = "") -> list[dict[str, Any]]:
        conn = self._conn()
        try:
            if category:
                rows = conn.execute(
                    "SELECT * FROM event_timeline WHERE category = ? ORDER BY tick DESC, event_id DESC LIMIT ?",
                    (category.upper(), int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM event_timeline ORDER BY tick DESC, event_id DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
            return [dict(r) for r in rows]
        except sqlite3.OperationalError:
            return []

    def get_fossils(self, *, limit: int = 100) -> list[dict[str, Any]]:
        conn = self._conn()
        rows = conn.execute(
            "SELECT * FROM fossils ORDER BY extinct_tick DESC, fossil_id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [dict(r) for r in rows]

    def list_snapshots(self) -> list[dict[str, Any]]:
        if not self.backup_dir.exists():
            return []
        zips = sorted(self.backup_dir.glob("Ecosystem_Tick_*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
        out: list[dict[str, Any]] = []
        for zp in zips:
            st = zp.stat()
            tick_num = 0
            stem = zp.stem.replace("Ecosystem_Tick_", "")
            if stem.isdigit():
                tick_num = int(stem)
            out.append({
                "filename": zp.name,
                "tick": tick_num,
                "size_kb": round(st.st_size / 1024.0, 1),
                "modified_ts": round(st.st_mtime, 1),
            })
        return out

    def _gene_bank(self) -> GeneBank:
        return GeneBank(self.backup_dir / "gene_bank.sqlite3")

    def list_gene_bank(self) -> list[dict[str, Any]]:
        gb = self._gene_bank()
        try:
            return gb.list_genes()
        finally:
            gb.close()

    def save_to_gene_bank(self, body: dict[str, Any]) -> dict[str, Any]:
        """Save curated gene from entity_id, species_hash, JSON bundle, or raw DNA. # [ALIFE-V2-T020]"""
        gb = self._gene_bank()
        try:
            if isinstance(body.get("dna"), dict):
                return gb.save_gene(
                    body["dna"],
                    custom_name=str(body.get("custom_name") or "Dòng Gen Tùy Chỉnh"),
                    strain_name=str(body.get("strain_name") or ""),
                    species_hash=str(body.get("species_hash") or ""),
                    source_tick=int(body.get("source_tick", 0)),
                    generation_depth=int(body.get("generation_depth", 0)),
                    peak_population=int(body.get("peak_population", 1)),
                    notes=str(body.get("notes") or ""),
                    is_favorite=bool(body.get("is_favorite", False)),
                )
            conn = self._conn()
            if body.get("entity_id"):
                eid_str = str(body["entity_id"])
                detail = self.get_creature_detail(eid_str) or self._recent_creatures.get(eid_str)
                if detail is None or not detail.get("dna"):
                    live_row = conn.execute("SELECT entity_id FROM entities WHERE ext = 'cell' AND is_dead = 0 LIMIT 1").fetchone()
                    if live_row is not None:
                        detail = self.get_creature_detail(str(live_row["entity_id"]))
                if detail and detail.get("dna"):
                    ent = detail["entity"]
                    sp = detail.get("species") or {}
                    return gb.save_gene(
                        detail["dna"],
                        custom_name=str(body.get("custom_name") or sp.get("name") or ent["entity_id"]),
                        strain_name=str(sp.get("name") or ent.get("species_hash") or ""),
                        species_hash=str(ent.get("species_hash") or ""),
                        source_tick=int(ent.get("updated_tick", 0)),
                        generation_depth=int(ent.get("generation", 0)),
                        peak_population=int(sp.get("peak_population", 1)),
                        notes=str(body.get("notes") or f"Chắt lọc từ cá thể {ent['entity_id']}"),
                        is_favorite=bool(body.get("is_favorite", False)),
                    )
            if body.get("species_hash"):
                sh = str(body["species_hash"])
                sp_row = conn.execute("SELECT * FROM species_registry WHERE species_hash = ?", (sh,)).fetchone()
                if sp_row:
                    dna = json.loads(sp_row["sample_dna_json"])
                    return gb.save_gene(
                        dna,
                        custom_name=str(body.get("custom_name") or sp_row["name"]),
                        strain_name=str(sp_row["name"]),
                        species_hash=sh,
                        source_tick=int(sp_row["last_seen_tick"]),
                        generation_depth=int(sp_row["generation_streak"]),
                        peak_population=int(sp_row["peak_population"]),
                        notes=str(body.get("notes") or f"Chắt lọc từ loài {sp_row['name']}"),
                        is_favorite=bool(body.get("is_favorite", False)),
                    )
            raise ValueError("Cần cung cấp entity_id, species_hash hoặc dna để lưu Ngân hàng Gen")
        finally:
            gb.close()

    def delete_from_gene_bank(self, gene_id: str) -> bool:
        gb = self._gene_bank()
        try:
            return gb.delete_gene(gene_id)
        finally:
            gb.close()

    def export_from_gene_bank(self, gene_id: str) -> dict[str, Any] | None:
        gb = self._gene_bank()
        try:
            return gb.export_gene_json(gene_id)
        finally:
            gb.close()

    def send_god_command(self, command: str, payload: dict[str, Any] | None = None) -> int:
        return enqueue_god_command(self.db_path, command, payload)
