"""Lock-Free Read-Only (?mode=ro) SQLite queries with 10,000-tick Sliding Window. # [ALIFE-T042]"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from core.state_db import enqueue_god_command
from visualizer.morphology import dna_to_morphology, render_morphology_svg


class GodEyeQueries:
    """Strictly Read-Only observer querying manifest.sqlite3 WAL without touching entity files. # [ALIFE-T042]"""

    def __init__(self, db_path: str | Path, *, sliding_window_ticks: int = 10000) -> None:
        self.db_path = Path(db_path).resolve()
        self.sliding_window_ticks = int(sliding_window_ticks)
        self._ro_conn: sqlite3.Connection | None = None
        self._morph_cache: dict[str, dict[str, Any]] = {}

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
            self._morph_cache[species_hash] = morph
        return morph

    def get_state_summary(self) -> dict[str, Any]:
        conn = self._conn()
        latest = conn.execute("SELECT * FROM metrics_history ORDER BY tick DESC LIMIT 1").fetchone()
        latest_dict = dict(latest) if latest else {
            "tick": 0, "total_files": 0, "cells": 0, "herbivores": 0, "predators": 0,
            "scavengers": 0, "food_count": 0, "dung_count": 0, "pher_count": 0,
            "virx_count": 0, "inert_count": 0, "total_energy": 0,
            "ice_age_active": 0, "season": "SPRING", "tick_ms": 0, "species_count": 0,
        }
        folders = [
            dict(r)
            for r in conn.execute(
                "SELECT folder_id, parent_id, rel_path, level, biome, pheromone, "
                "buffer_until_tick, file_count, wasteland FROM folders ORDER BY level ASC, folder_id ASC"
            ).fetchall()
        ]
        wastelands = sum(1 for f in folders if f["wasteland"])
        total_files = int(latest_dict.get("total_files", 0))
        alerts: list[dict[str, str]] = []
        if latest_dict.get("ice_age_active"):
            alerts.append({"level": "CRITICAL", "code": "ICE_AGE", "message": "ICE AGE ACTIVE (BMR x10)"})
        elif total_files >= 17000:
            alerts.append({"level": "WARNING", "code": "NEAR_ICE_AGE", "message": f"Near Ice Age threshold ({total_files}/19000)"})
        if latest_dict.get("season") in ("WINTER", "DROUGHT"):
            alerts.append({"level": "WARNING", "code": "CLIMATE", "message": f"Harsh Climate: {latest_dict['season']}"})
        if wastelands > 0:
            alerts.append({"level": "INFO", "code": "WASTELAND", "message": f"{wastelands} Wasteland folder(s) active"})
        return {"metrics": latest_dict, "folders": folders, "alerts": alerts}

    def _build_species_palette(self, conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
        species_rows = conn.execute(
            "SELECT species_hash, name, diet_role, sample_dna_json, population, is_confirmed "
            "FROM species_registry WHERE population > 0 OR is_confirmed = 1"
        ).fetchall()
        species_palette: dict[str, dict[str, Any]] = {}
        for r in species_rows:
            sh = r["species_hash"]
            species_palette[sh] = {
                "name": r["name"],
                "diet_role": r["diet_role"],
                "population": int(r["population"]),
                "is_confirmed": int(r["is_confirmed"]),
                "morphology": self._species_morphology(sh, r["sample_dna_json"]),
            }
        return species_palette

    def get_universe_frame(self, *, entity_limit: int = 4000) -> dict[str, Any]:
        """Return compact universe state (folders + species morph palette + live entities) <15ms. # [ALIFE-T042]"""
        conn = self._conn()
        summary = self.get_state_summary()
        species_palette = self._build_species_palette(conn)

        raw_cur = conn.cursor()
        raw_cur.row_factory = None
        entities = raw_cur.execute(
            "SELECT entity_id, ext, folder_id, energy, is_inert, COALESCE(species_hash, ''), pos_x, pos_y "
            "FROM entities WHERE +is_dead = 0 LIMIT ?",
            (int(entity_limit),),
        ).fetchall()
        return {
            "metrics": summary["metrics"],
            "folders": summary["folders"],
            "alerts": summary["alerts"],
            "species_palette": species_palette,
            "entities": entities,
            "entity_columns": ["id", "ext", "folder_id", "energy", "is_inert", "species_hash", "x", "y"],
        }

    def get_universe_frame_json(self, *, entity_limit: int = 4000) -> str:
        """Return wire-ready JSON universe frame via SQLite JSON1 (<15ms on 15k rows). # [ALIFE-T042]"""
        conn = self._conn()
        summary = self.get_state_summary()
        species_palette = self._build_species_palette(conn)
        sql_ent = (
            "SELECT COALESCE(json_group_array(json_array("
            "entity_id, ext, folder_id, energy, is_inert, COALESCE(species_hash, ''), pos_x, pos_y"
            ")), '[]') FROM ("
            "SELECT entity_id, ext, folder_id, energy, is_inert, species_hash, pos_x, pos_y "
            "FROM entities WHERE +is_dead = 0 LIMIT ?)"
        )
        ent_json = conn.execute(sql_ent, (int(entity_limit),)).fetchone()[0]
        header = json.dumps(
            {
                "metrics": summary["metrics"],
                "folders": summary["folders"],
                "alerts": summary["alerts"],
                "species_palette": species_palette,
                "entity_columns": ["id", "ext", "folder_id", "energy", "is_inert", "species_hash", "x", "y"],
            },
            separators=(",", ":"),
        )
        return header[:-1] + ',"entities":' + ent_json + "}"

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
        morph = dna_to_morphology(dna, species_hash=data.get("species_hash", ""), energy=data.get("energy", 100))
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
        return {
            "entity": data,
            "dna": dna,
            "morphology": morph,
            "svg": render_morphology_svg(dna, species_hash=data.get("species_hash", ""), size=128) if dna else "",
            "species": sp_info,
            "siblings": siblings,
        }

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

    def get_active_lineage(self) -> dict[str, Any]:
        """Return confirmed active species tree in 10,000-tick sliding window with SVG badges. # [ALIFE-T042]"""
        conn = self._conn()
        latest_row = conn.execute("SELECT MAX(tick) AS m FROM metrics_history").fetchone()
        max_tick = int(latest_row["m"]) if latest_row and latest_row["m"] is not None else 0
        cutoff = max(0, max_tick - self.sliding_window_ticks)
        rows = conn.execute(
            "SELECT * FROM species_registry WHERE last_seen_tick >= ? AND is_confirmed = 1 "
            "ORDER BY first_tick ASC LIMIT 200",
            (cutoff,),
        ).fetchall()
        nodes: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            dna = json.loads(item["sample_dna_json"]) if item.get("sample_dna_json") else {}
            item["morphology"] = dna_to_morphology(dna, species_hash=item["species_hash"], energy=200)
            item["svg"] = render_morphology_svg(dna, species_hash=item["species_hash"], size=56)
            nodes.append(item)
        return {"window_start_tick": cutoff, "window_end_tick": max_tick, "species": nodes}

    def get_fossils(self, *, limit: int = 100) -> list[dict[str, Any]]:
        conn = self._conn()
        rows = conn.execute(
            "SELECT * FROM fossils ORDER BY extinct_tick DESC, fossil_id DESC LIMIT ?",
            (int(limit),),
        ).fetchall()
        return [dict(r) for r in rows]

    def send_god_command(self, command: str, payload: dict[str, Any] | None = None) -> int:
        return enqueue_god_command(self.db_path, command, payload)
