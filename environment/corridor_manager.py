"""Intelligent Ecotone Transitional Biomes, Cross-Tier Fault Shafts & Bio-Excavated Corridors. # [ALIFE-V8-ECOTONE]"""

from __future__ import annotations

import random
from typing import Any

from core.state_db import CorridorRecord, FolderRecord, WorldMemoryCache
from core.warden import WallDeniedError
from environment.biome_manager import BiomeManager


MAX_ACTIVE_CORRIDORS = 18
ECOTONE_BIOME = "ECOTONE"


class CorridorManager:
    """Manages cross-biome Ecotone chambers & cross-tier tunnels strictly under Warden safety. # [ALIFE-V8-ECOTONE]"""

    def __init__(self, biomes: BiomeManager, rng: random.Random) -> None:
        self.biomes = biomes
        self.rng = rng
        self._cor_seq = 0

    def _next_corridor_id(self) -> str:
        self._cor_seq += 1
        return f"COR_{self._cor_seq:04X}"

    def sync_sequence_from_cache(self, cache: WorldMemoryCache) -> None:
        max_id = self._cor_seq
        for cid in cache.corridors:
            if cid.startswith("COR_"):
                try:
                    max_id = max(max_id, int(cid[4:], 16))
                except ValueError:
                    pass
        self._cor_seq = max_id

    @staticmethod
    def _has_pair(cache: WorldMemoryCache, a_id: str, b_id: str) -> bool:
        pair = {a_id, b_id}
        for cor in cache.corridors.values():
            if cor.is_active and {cor.src_folder_id, cor.dst_folder_id} == pair:
                return True
        return False

    def seed_initial_ecotones(self, cache: WorldMemoryCache, tick: int = 0) -> int:
        """Create 3 natural Ecotone transitional chambers + 2 cross-tier fault tunnels at Genesis. # [ALIFE-V8-ECOTONE]"""
        l1_by_biome: dict[str, FolderRecord] = {}
        l2_by_biome: dict[str, FolderRecord] = {}
        for f in cache.folders.values():
            if f.biome == ECOTONE_BIOME:
                continue
            if f.level == 1 and f.biome not in l1_by_biome:
                l1_by_biome[f.biome] = f
            elif f.level == 2 and f.biome not in l2_by_biome:
                l2_by_biome[f.biome] = f

        created = 0
        ecotone_pairs = (("RUNG", "BIEN"), ("SAMAC", "TUYET"), ("DAM", "HANG"))
        for b1, b2 in ecotone_pairs:
            f1, f2 = l1_by_biome.get(b1), l1_by_biome.get(b2)
            if f1 and f2 and self.open_ecotone_bridge(cache, tick, src_fid=f1.folder_id, dst_fid=f2.folder_id) is not None:
                created += 1

        cross_pairs = (("RUNG", "HANG"), ("BIEN", "SAMAC"))
        for b1, b2 in cross_pairs:
            f1, f2 = l1_by_biome.get(b1), l2_by_biome.get(b2)
            if f1 and f2 and self.open_cross_tier_tunnel(cache, tick, src_fid=f1.folder_id, dst_fid=f2.folder_id) is not None:
                created += 1
        return created

    def open_ecotone_bridge(
        self,
        cache: WorldMemoryCache,
        tick: int,
        *,
        src_fid: str | None = None,
        dst_fid: str | None = None,
    ) -> CorridorRecord | None:
        """Create an intermediate ECOTONE chamber connecting two independent biomes. # [ALIFE-V8-ECOTONE]"""
        active_cnt = sum(1 for c in cache.corridors.values() if c.is_active)
        if active_cnt >= MAX_ACTIVE_CORRIDORS:
            return None

        src, dst = self._pick_cross_biome_pair(cache, src_fid, dst_fid)
        if src is None or dst is None or self._has_pair(cache, src.folder_id, dst.folder_id):
            return None

        try:
            eco_folder = self.biomes.create_folder(
                cache,
                parent_id=None,
                biome=ECOTONE_BIOME,
                pheromone=max(6, (src.pheromone + dst.pheromone) // 2),
                protected=(tick == 0),
                created_tick=tick,
                dug_by_species=f"ECO_{src.biome}_{dst.biome}",
            )
        except WallDeniedError:
            return None

        cid = self._next_corridor_id()
        mix = f"{src.biome}↔{dst.biome}"
        cor = CorridorRecord(
            corridor_id=cid,
            src_folder_id=src.folder_id,
            dst_folder_id=dst.folder_id,
            ecotone_folder_id=eco_folder.folder_id,
            bridge_type="CROSS_BIOME",
            biome_mix=mix,
            stability=100,
            flux_count=0,
            created_tick=tick,
            is_active=1,
        )
        cache.upsert_corridor(cor)
        cache.push_fx({
            "type": "BRIDGE_OPENED",
            "tick": tick,
            "folder_id": eco_folder.folder_id,
            "src_folder": src.folder_id,
            "dst_folder": dst.folder_id,
            "bridge_type": "CROSS_BIOME",
        })
        if tick > 0:
            cache.log_event(
                tick,
                "CORRIDOR",
                "INFO",
                f"Mở vùng chuyển tiếp Ecotone {mix} ({eco_folder.folder_id})",
            )
        return cor

    def open_cross_tier_tunnel(
        self,
        cache: WorldMemoryCache,
        tick: int,
        *,
        src_fid: str | None = None,
        dst_fid: str | None = None,
        bridge_type: str = "CROSS_TIER",
        creator: str = "GEOLOGY",
    ) -> CorridorRecord | None:
        """Open a direct cross-tier or bio-excavated corridor bridging distinct depth layers. # [ALIFE-V8-ECOTONE]"""
        active_cnt = sum(1 for c in cache.corridors.values() if c.is_active)
        if active_cnt >= MAX_ACTIVE_CORRIDORS:
            return None
        src, dst = self._pick_cross_tier_pair(cache, src_fid, dst_fid)
        if src is None or dst is None or src.folder_id == dst.folder_id:
            return None
        if self._has_pair(cache, src.folder_id, dst.folder_id):
            return None

        cid = self._next_corridor_id()
        mix = f"L{src.level} {src.biome}⇄L{dst.level} {dst.biome}"
        cor = CorridorRecord(
            corridor_id=cid,
            src_folder_id=src.folder_id,
            dst_folder_id=dst.folder_id,
            ecotone_folder_id="",
            bridge_type=bridge_type,
            biome_mix=mix,
            stability=95 if bridge_type == "BIO_EXCAVATED" else 100,
            flux_count=0,
            created_tick=tick,
            is_active=1,
        )
        cache.upsert_corridor(cor)
        cache.push_fx({
            "type": "BRIDGE_OPENED",
            "tick": tick,
            "folder_id": src.folder_id,
            "src_folder": src.folder_id,
            "dst_folder": dst.folder_id,
            "bridge_type": bridge_type,
        })
        if tick > 0:
            lbl = "đào thông hầm chéo sinh học" if bridge_type == "BIO_EXCAVATED" else "hình thành hành lang xuyên tầng"
            cache.log_event(tick, "CORRIDOR", "INFO", f"Đã {lbl}: {mix} ({creator})")
        return cor

    def try_bio_excavate_cross_tunnel(
        self,
        cache: WorldMemoryCache,
        src_folder: FolderRecord,
        species_hash: str,
        tick: int,
    ) -> CorridorRecord | None:
        """Allow burrowing creatures in L2-L5 to breach sideways into an independent biome/tier. # [ALIFE-V8-ECOTONE]"""
        if src_folder.level < 2 or len(cache.corridors) >= MAX_ACTIVE_CORRIDORS:
            return None
        cands = [
            f for f in cache.folders.values()
            if f.folder_id != src_folder.folder_id
            and f.parent_id != src_folder.folder_id
            and src_folder.parent_id != f.folder_id
            and (f.biome != src_folder.biome or abs(f.level - src_folder.level) >= 2)
            and not self._has_pair(cache, src_folder.folder_id, f.folder_id)
        ]
        if not cands:
            return None
        target = self.rng.choice(cands)
        return self.open_cross_tier_tunnel(
            cache,
            tick,
            src_fid=src_folder.folder_id,
            dst_fid=target.folder_id,
            bridge_type="BIO_EXCAVATED",
            creator=species_hash or "EXCAVATOR",
        )

    def record_traversal(self, cache: WorldMemoryCache, corridor: CorridorRecord, cell_affinity: int = 0) -> None:
        corridor.flux_count += 1
        corridor.stability = min(100, corridor.stability + 2 + min(3, cell_affinity))
        cache.corridor_flux_total += 1
        cache.dirty_corridors.add(corridor.corridor_id)

    def prune_orphans(self, cache: WorldMemoryCache) -> int:
        removed = 0
        for cid, cor in list(cache.corridors.items()):
            valid = (
                cor.src_folder_id in cache.folders
                and cor.dst_folder_id in cache.folders
                and (not cor.ecotone_folder_id or cor.ecotone_folder_id in cache.folders)
            )
            if not valid:
                cache.remove_corridor(cid)
                removed += 1
        return removed

    def maintain_corridors(self, cache: WorldMemoryCache, tick: int, *, enabled: bool = True) -> dict[str, int]:
        """Diffuse pheromones across corridors, update stability & spawn new geological faults. # [ALIFE-V8-ECOTONE]"""
        pruned = self.prune_orphans(cache)
        if not enabled:
            return {"pruned": pruned, "diffused": 0, "spawned": 0}

        diffused = 0
        for cid, cor in list(cache.corridors.items()):
            if not cor.is_active:
                continue
            f_src = cache.folders.get(cor.src_folder_id)
            f_dst = cache.folders.get(cor.dst_folder_id)
            if f_src is None or f_dst is None:
                cache.remove_corridor(cid)
                pruned += 1
                continue
            # Diffuse pheromone gradients smoothly across linked folders so scents guide migration
            mid = cache.folders.get(cor.ecotone_folder_id) if cor.ecotone_folder_id else None
            nodes = [f_src, mid, f_dst] if mid is not None else [f_src, f_dst]
            max_p = max(n.pheromone for n in nodes)
            if max_p >= 6:
                for n in nodes:
                    if n.pheromone + 3 < max_p:
                        self.biomes.add_pheromone(cache, n.folder_id, 1)
                        diffused += 1

            # Myco roots anchor corridors; totally unused old non-protected tunnels slowly weather
            has_myco = any(
                any(eid in cache.entities and cache.entities[eid].ext == "myco" for eid in cache.folder_entities.get(n.folder_id, ()))
                for n in nodes
            )
            if has_myco:
                cor.stability = min(100, cor.stability + 2)
                cache.upsert_corridor(cor)
            elif cor.flux_count == 0 and (tick - cor.created_tick) > 250 and cor.bridge_type != "CROSS_BIOME":
                cor.stability -= 5
                if cor.stability <= 0:
                    cache.remove_corridor(cid)
                    pruned += 1
                else:
                    cache.upsert_corridor(cor)

        spawned = 0
        active_cnt = sum(1 for c in cache.corridors.values() if c.is_active)
        if tick > 0 and tick % 200 == 0 and active_cnt < 12 and len(cache.folders) >= 12:
            if self.rng.random() < 0.45:
                if self.open_ecotone_bridge(cache, tick) is not None:
                    spawned += 1
            elif self.open_cross_tier_tunnel(cache, tick) is not None:
                spawned += 1
        return {"pruned": pruned, "diffused": diffused, "spawned": spawned}

    def _pick_cross_biome_pair(
        self,
        cache: WorldMemoryCache,
        src_fid: str | None,
        dst_fid: str | None,
    ) -> tuple[FolderRecord | None, FolderRecord | None]:
        if src_fid and dst_fid:
            return cache.folders.get(src_fid), cache.folders.get(dst_fid)
        non_eco = [f for f in cache.folders.values() if f.biome != ECOTONE_BIOME and f.level <= 3]
        if len(non_eco) < 2:
            return None, None
        self.rng.shuffle(non_eco)
        for i, a in enumerate(non_eco):
            for b in non_eco[i + 1 :]:
                if a.biome != b.biome and not self._has_pair(cache, a.folder_id, b.folder_id):
                    return a, b
        return None, None

    def _pick_cross_tier_pair(
        self,
        cache: WorldMemoryCache,
        src_fid: str | None,
        dst_fid: str | None,
    ) -> tuple[FolderRecord | None, FolderRecord | None]:
        if src_fid and dst_fid:
            return cache.folders.get(src_fid), cache.folders.get(dst_fid)
        all_f = [f for f in cache.folders.values() if f.biome != ECOTONE_BIOME]
        if len(all_f) < 2:
            return None, None
        self.rng.shuffle(all_f)
        for i, a in enumerate(all_f):
            for b in all_f[i + 1 :]:
                if abs(a.level - b.level) >= 1 and a.biome != b.biome and not self._has_pair(cache, a.folder_id, b.folder_id):
                    return a, b
        return None, None
