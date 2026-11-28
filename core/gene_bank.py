"""Persistent Gene Bank (Ecosystem_Backup/gene_bank.sqlite3) surviving universe resets. # [ALIFE-V2-T010]"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

from entities.creature import classify_diet_role, compute_species_hash, derive_evo_tag, normalize_digest, normalize_traits
from visualizer.morphology import dna_to_morphology, render_morphology_svg

GENE_BANK_SCHEMA = """
CREATE TABLE IF NOT EXISTS saved_genes (
    gene_id TEXT PRIMARY KEY,
    custom_name TEXT NOT NULL,
    species_hash TEXT NOT NULL,
    strain_name TEXT NOT NULL,
    dna_json TEXT NOT NULL,
    morphology_json TEXT NOT NULL,
    svg_preview TEXT NOT NULL,
    source_tick INTEGER NOT NULL DEFAULT 0,
    generation_depth INTEGER NOT NULL DEFAULT 0,
    peak_population INTEGER NOT NULL DEFAULT 1,
    trophic_role TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    is_favorite INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_gene_fav ON saved_genes(is_favorite DESC, created_at DESC);
"""


class GeneBank:
    """Stores curated evolutionary lineages in independent SQLite storage across resets. # [ALIFE-V2-T010]"""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), timeout=10.0, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA synchronous=NORMAL;")
        self.conn.execute("PRAGMA busy_timeout=5000;")
        self.conn.executescript(GENE_BANK_SCHEMA)
        self.conn.commit()

    def save_gene(
        self,
        dna: dict[str, Any],
        *,
        custom_name: str,
        strain_name: str = "",
        species_hash: str = "",
        source_tick: int = 0,
        generation_depth: int = 0,
        peak_population: int = 1,
        notes: str = "",
        is_favorite: bool = False,
        gene_id: str | None = None,
    ) -> dict[str, Any]:
        """Distill and persist a lineage DNA + morphology SVG into Gene Bank. # [ALIFE-V2-T010]"""
        traits = normalize_traits(dna.get("traits"))
        clean_dna: dict[str, Any] = {
            "vision": max(0, min(3, int(dna.get("vision", 1)))),
            "max_ap": max(1, min(5, int(dna.get("max_ap", 2)))),
            "digest": normalize_digest(list(dna.get("digest", [".food"]))),
            "efficiency_pct": max(10, min(80, int(dna.get("efficiency_pct", 60)))),
            "brain": [str(op) for op in (dna.get("brain") or ["EAT", "RANDOM_WALK"])][:12],
            "toxic_hash": str(dna.get("toxic_hash", "")),
        }
        if traits:
            clean_dna["traits"] = traits
        sh = species_hash or compute_species_hash(clean_dna)
        role = classify_diet_role(clean_dna["digest"])
        evo_tag = derive_evo_tag(clean_dna)
        morph = dna_to_morphology(clean_dna, species_hash=sh, energy=320)
        svg = render_morphology_svg(clean_dna, species_hash=sh, size=96)
        gid = gene_id or f"GENE_{uuid.uuid4().hex[:8].upper()}"
        now = time.time()
        name_clean = str(custom_name or strain_name or f"{sh}_{evo_tag}").strip() or sh
        strain = str(strain_name or name_clean)

        self.conn.execute(
            """
            INSERT OR REPLACE INTO saved_genes (
                gene_id, custom_name, species_hash, strain_name, dna_json, morphology_json,
                svg_preview, source_tick, generation_depth, peak_population, trophic_role,
                notes, is_favorite, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                gid,
                name_clean,
                sh,
                strain,
                json.dumps(clean_dna, separators=(",", ":")),
                json.dumps(morph, separators=(",", ":")),
                svg,
                int(source_tick),
                int(generation_depth),
                int(peak_population),
                role,
                str(notes or ""),
                1 if is_favorite else 0,
                now,
            ),
        )
        self.conn.commit()
        saved = self.get_gene(gid)
        assert saved is not None
        return saved

    def _row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["dna"] = json.loads(item["dna_json"])
        item["morphology"] = json.loads(item["morphology_json"])
        item["is_favorite"] = bool(item["is_favorite"])
        return item

    def list_genes(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM saved_genes ORDER BY is_favorite DESC, created_at DESC"
        ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_gene(self, gene_id: str) -> dict[str, Any] | None:
        row = self.conn.execute("SELECT * FROM saved_genes WHERE gene_id = ?", (gene_id,)).fetchone()
        return self._row_to_dict(row) if row is not None else None

    def delete_gene(self, gene_id: str) -> bool:
        cur = self.conn.execute("DELETE FROM saved_genes WHERE gene_id = ?", (gene_id,))
        self.conn.commit()
        return cur.rowcount > 0

    def toggle_favorite(self, gene_id: str, fav: bool) -> bool:
        cur = self.conn.execute("UPDATE saved_genes SET is_favorite = ? WHERE gene_id = ?", (1 if fav else 0, gene_id))
        self.conn.commit()
        return cur.rowcount > 0

    def export_gene_json(self, gene_id: str) -> dict[str, Any] | None:
        """Export portable JSON bundle for a saved gene lineage. # [ALIFE-V2-T011]"""
        g = self.get_gene(gene_id)
        if g is None:
            return None
        return {
            "format": "alife-v2-gene",
            "gene_id": g["gene_id"],
            "custom_name": g["custom_name"],
            "species_hash": g["species_hash"],
            "strain_name": g["strain_name"],
            "dna": g["dna"],
            "source_tick": g["source_tick"],
            "generation_depth": g["generation_depth"],
            "peak_population": g["peak_population"],
            "notes": g["notes"],
        }

    def import_gene_json(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Import a portable JSON gene bundle safely into Gene Bank. # [ALIFE-V2-T011]"""
        dna = payload.get("dna")
        if not isinstance(dna, dict):
            raise ValueError("Invalid gene export payload: missing dna object")
        return self.save_gene(
            dna,
            custom_name=str(payload.get("custom_name") or "Imported Lineage"),
            strain_name=str(payload.get("strain_name") or ""),
            species_hash=str(payload.get("species_hash") or ""),
            source_tick=int(payload.get("source_tick", 0)),
            generation_depth=int(payload.get("generation_depth", 0)),
            peak_population=int(payload.get("peak_population", 1)),
            notes=str(payload.get("notes") or "Imported via JSON"),
        )

    def close(self) -> None:
        self.conn.close()
