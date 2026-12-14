"""Spatial-Proximity & Same-Tier Ecotone Corridors, Cross-Tier Faults & Bio-Excavated Links. # [ALIFE-V8.1-ECOTONE]"""

from __future__ import annotations

import random

from core.state_db import CorridorRecord, FolderRecord, WorldMemoryCache
from core.warden import WallDeniedError
from environment.biome_manager import BIOMES, BiomeManager


MAX_ACTIVE_CORRIDORS = 36
ECOTONE_BIOME = "ECOTONE"
BIOME_RING_INDEX: dict[str, int] = {b: i for i, b in enumerate(BIOMES)}


def biome_ring_distance(b1: str, b2: str) -> int:
    """Cyclic angular distance (0..3) between two biomes on the 6-sector spatial ring. # [ALIFE-V8.1-ECOTONE]"""
    if b1 == b2:
        return 0
    if b1 == ECOTONE_BIOME or b2 == ECOTONE_BIOME:
        return 1
    i1 = BIOME_RING_INDEX.get(b1, 0)
    i2 = BIOME_RING_INDEX.get(b2, 0)
    n = len(BIOMES)
    diff = abs(i1 - i2)
    return min(diff, n - diff)


def compute_proximity_weight(a: FolderRecord, b: FolderRecord) -> float:
    """Higher cross-link probability for spatially adjacent biomes AND same-level caves. # [ALIFE-V8.1-ECOTONE]"""
    r_dist = biome_ring_distance(a.biome, b.biome)
    l_diff = abs(int(a.level) - int(b.level))
    biome_w = 4.8 if r_dist == 1 else (1.4 if r_dist == 2 else (0.55 if r_dist == 3 else 0.9))
    tier_w = 3.8 if l_diff == 0 else (1.5 if l_diff == 1 else 0.55)
    return round(biome_w * tier_w, 3)


class CorridorManager:
    """Manages proximity-weighted Ecotone bridges, same-tier cross-links & cross-tier shafts. # [ALIFE-V8.1-ECOTONE]"""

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
        """Seed all 6 adjacent L1 Ecotone chambers + 4 same-tier L2 cross-links + 2 cross-tier faults. # [ALIFE-V8.1-ECOTONE]"""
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
        # 6 adjacent L1 pairs around the spatial ring -> 6 intermediate Ecotone transitional chambers
        ring = list(BIOMES)
        for idx, b1 in enumerate(ring):
            b2 = ring[(idx + 1) % len(ring)]
            f1, f2 = l1_by_biome.get(b1), l1_by_biome.get(b2)
            if f1 and f2 and self.open_ecotone_bridge(cache, tick, src_fid=f1.folder_id, dst_fid=f2.folder_id) is not None:
                created += 1

        # 4 same-tier L2↔L2 adjacent cross-biome bridges
        for b1, b2 in (("RUNG", "BIEN"), ("BIEN", "SAMAC"), ("SAMAC", "HANG"), ("DAM", "TUYET")):
            f1, f2 = l2_by_biome.get(b1), l2_by_biome.get(b2)
            if f1 and f2 and self.open_cross_tier_tunnel(
                cache, tick, src_fid=f1.folder_id, dst_fid=f2.folder_id, bridge_type="SAME_TIER", creator="GEOLOGY"
            ) is not None:
                created += 1

        # 2 long-range cross-tier geological fault shafts
        for b1, b2 in (("RUNG", "HANG"), ("BIEN", "TUYET")):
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
        """Create an intermediate ECOTONE chamber prioritizing spatially adjacent & same-tier biomes. # [ALIFE-V8.1-ECOTONE]"""
        if sum(1 for c in cache.corridors.values() if c.is_active) >= MAX_ACTIVE_CORRIDORS:
            return None

        src, dst = self._pick_weighted_pair(cache, src_fid, dst_fid, require_diff_biome=True, max_level=3, prefer_same_tier=True)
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
        tier_tag = f"L{src.level}↔L{dst.level} " if src.level == dst.level else f"L{src.level}⇄L{dst.level} "
        mix = f"{tier_tag}{src.biome}↔{dst.biome}"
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
            cache.log_event(tick, "CORRIDOR", "INFO", f"Mở vùng giao thoa Ecotone liền kề {mix} ({eco_folder.folder_id})")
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
        """Open a direct same-tier cross-biome link or cross-tier geological/bio-excavated tunnel. # [ALIFE-V8.1-ECOTONE]"""
        if sum(1 for c in cache.corridors.values() if c.is_active) >= MAX_ACTIVE_CORRIDORS:
            return None
        prefer_same = bridge_type in ("SAME_TIER", "BIO_EXCAVATED")
        src, dst = self._pick_weighted_pair(cache, src_fid, dst_fid, require_diff_biome=True, max_level=5, prefer_same_tier=prefer_same)
        if src is None or dst is None or src.folder_id == dst.folder_id:
            return None
        if self._has_pair(cache, src.folder_id, dst.folder_id):
            return None

        eff_type = "SAME_TIER" if (bridge_type == "CROSS_TIER" and src.level == dst.level) else bridge_type
        cid = self._next_corridor_id()
        arrow = "↔" if src.level == dst.level else "⇄"
        mix = f"L{src.level} {src.biome}{arrow}L{dst.level} {dst.biome}"
        cor = CorridorRecord(
            corridor_id=cid,
            src_folder_id=src.folder_id,
            dst_folder_id=dst.folder_id,
            ecotone_folder_id="",
            bridge_type=eff_type,
            biome_mix=mix,
            stability=96 if eff_type in ("SAME_TIER", "BIO_EXCAVATED") else 100,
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
            "bridge_type": eff_type,
        })
        if tick > 0:
            if eff_type == "SAME_TIER":
                lbl = "hình thành liên kết chéo cùng tầng"
            elif eff_type == "BIO_EXCAVATED":
                lbl = "đào thông hầm chéo sinh học"
            else:
                lbl = "hình thành hành lang xuyên tầng"
            cache.log_event(tick, "CORRIDOR", "INFO", f"Đã {lbl}: {mix} ({creator})")
        return cor

    def try_bio_excavate_cross_tunnel(
        self,
        cache: WorldMemoryCache,
        src_folder: FolderRecord,
        species_hash: str,
        tick: int,
    ) -> CorridorRecord | None:
        """Weighted breach prioritizing spatially adjacent & SAME-LEVEL caves (16x affinity!). # [ALIFE-V8.1-ECOTONE]"""
        if src_folder.level < 2 or len(cache.corridors) >= MAX_ACTIVE_CORRIDORS:
            return None
        cands: list[FolderRecord] = []
        weights: list[float] = []
        for f in cache.folders.values():
            if f.folder_id == src_folder.folder_id or f.biome == ECOTONE_BIOME:
                continue
            if f.parent_id == src_folder.folder_id or src_folder.parent_id == f.folder_id:
                continue
            if f.biome == src_folder.biome and abs(f.level - src_folder.level) < 2:
                continue
            if self._has_pair(cache, src_folder.folder_id, f.folder_id):
                continue
            cands.append(f)
            weights.append(compute_proximity_weight(src_folder, f))
        if not cands:
            return None
        target = self.rng.choices(cands, weights=weights, k=1)[0]
        btype = "SAME_TIER" if target.level == src_folder.level else "BIO_EXCAVATED"
        return self.open_cross_tier_tunnel(
            cache,
            tick,
            src_fid=src_folder.folder_id,
            dst_fid=target.folder_id,
            bridge_type=btype,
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
        """Diffuse pheromones across bridges & organically sprout proximity/same-tier cross-links. # [ALIFE-V8.1-ECOTONE]"""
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
            mid = cache.folders.get(cor.ecotone_folder_id) if cor.ecotone_folder_id else None
            nodes = [f_src, mid, f_dst] if mid is not None else [f_src, f_dst]
            max_p = max(n.pheromone for n in nodes)
            if max_p >= 6:
                for n in nodes:
                    if n.pheromone + 3 < max_p:
                        self.biomes.add_pheromone(cache, n.folder_id, 1)
                        diffused += 1

            has_myco = any(
                any(eid in cache.entities and cache.entities[eid].ext == "myco" for eid in cache.folder_entities.get(n.folder_id, ()))
                for n in nodes
            )
            if has_myco:
                cor.stability = min(100, cor.stability + 2)
                cache.dirty_corridors.add(cid)
            elif cor.flux_count == 0 and (tick - cor.created_tick) > 260 and cor.bridge_type not in ("CROSS_BIOME", "SAME_TIER"):
                cor.stability -= 5
                if cor.stability <= 0:
                    cache.remove_corridor(cid)
                    pruned += 1
                else:
                    cache.dirty_corridors.add(cid)

        spawned = 0
        active_cnt = sum(1 for c in cache.corridors.values() if c.is_active)
        if tick > 0 and tick % 60 == 0 and active_cnt < 26 and len(cache.folders) >= 14:
            roll = self.rng.random()
            if roll < 0.58:
                if self.open_cross_tier_tunnel(cache, tick, bridge_type="SAME_TIER", creator="PROXIMITY_RESONANCE") is not None:
                    spawned += 1
            elif roll < 0.82:
                if self.open_ecotone_bridge(cache, tick) is not None:
                    spawned += 1
            elif self.open_cross_tier_tunnel(cache, tick, bridge_type="CROSS_TIER", creator="GEOLOGY") is not None:
                spawned += 1
        return {"pruned": pruned, "diffused": diffused, "spawned": spawned}

    def _pick_weighted_pair(
        self,
        cache: WorldMemoryCache,
        src_fid: str | None,
        dst_fid: str | None,
        *,
        require_diff_biome: bool,
        max_level: int,
        prefer_same_tier: bool,
    ) -> tuple[FolderRecord | None, FolderRecord | None]:
        if src_fid and dst_fid:
            return cache.folders.get(src_fid), cache.folders.get(dst_fid)
        pool = [f for f in cache.folders.values() if f.biome != ECOTONE_BIOME and f.level <= max_level]
        if len(pool) < 2:
            return None, None
        # Sample up to 24 folders to keep O(1) fast even at 160 caves
        if len(pool) > 24:
            pool = self.rng.sample(pool, 24)
        pairs: list[tuple[FolderRecord, FolderRecord]] = []
        weights: list[float] = []
        for i, a in enumerate(pool):
            for b in pool[i + 1 :]:
                if require_diff_biome and a.biome == b.biome:
                    continue
                if self._has_pair(cache, a.folder_id, b.folder_id):
                    continue
                w = compute_proximity_weight(a, b)
                if not prefer_same_tier and a.level != b.level:
                    w *= 1.8
                pairs.append((a, b))
                weights.append(w)
        if not pairs:
            return None, None
        return self.rng.choices(pairs, weights=weights, k=1)[0]
