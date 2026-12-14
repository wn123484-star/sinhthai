"""Vector Distance Speciation (>=3 gen), Evolutionary Fitness Scoring & Elite Hall. # [ALIFE-V3-ELITE]"""

from __future__ import annotations

import math
from typing import Any

from core.config import Settings
from core.engine import SimulationEngine
from core.state_db import EntityRecord
from core.validator import fast_loads
from entities.creature import classify_diet_role, compute_cognitive_iq, derive_evo_tag, normalize_traits
from visualizer.morphology import render_morphology_svg


NAME_PREFIXES = ("Alpha", "Cinder", "Nova", "Void", "Aegis", "Helios", "Prism", "Kestrel", "Vortex", "Nautilus")
ROLE_TITLES = {"herbivore": "Grazer", "predator": "Stalker", "scavenger": "Purifier"}


def compute_species_fitness(rec: dict[str, Any], dna: dict[str, Any], current_tick: int) -> int:
    """Compute evolutionary fitness score (0-1000+) from lifespan, generations, peak pop, efficiency & traits. # [ALIFE-V3-ELITE]"""
    first_t = int(rec.get("first_tick", current_tick))
    last_t = max(first_t, int(rec.get("last_seen_tick", current_tick)))
    lifespan = max(1, last_t - first_t)
    streak = max(1, int(rec.get("generation_streak", 1)))
    peak_pop = max(1, int(rec.get("peak_population", 1)))
    traits = normalize_traits(dna.get("traits"))
    eff_pct = int(dna.get("efficiency_pct", 50))
    brain = dna.get("brain") or []

    score = 0
    score += min(280, lifespan // 3)
    score += min(240, streak * 18)
    score += min(220, peak_pop * 7)
    score += len(traits) * 35 + sum(traits.values()) * 14
    score += compute_cognitive_iq(dna) * 2
    score += eff_pct // 2
    if "DIG" in brain:
        score += 34
    if dna.get("toxic_hash"):
        score += 18
    if int(rec.get("is_confirmed", 0)):
        score += 35
    else:
        score = max(10, score - 35)
    return max(10, score)


def dna_to_vector(dna: dict[str, Any]) -> tuple[float, ...]:
    digest = {d.lstrip(".") for d in dna.get("digest", [".food"])}
    return (
        int(dna.get("vision", 0)) / 3.0,
        int(dna.get("max_ap", 1)) / 5.0,
        int(dna.get("efficiency_pct", 50)) / 80.0,
        1.0 if dna.get("toxic_hash") else 0.0,
        1.0 if "cell" in digest else 0.0,
        1.0 if any(x not in {"food", "cell", "dung", "pher", "virx"} for x in digest) else 0.0,
        min(1.0, len(dna.get("brain", [])) / 10.0),
    )


def genetic_distance(dna_a: dict[str, Any], dna_b: dict[str, Any]) -> float:
    va = dna_to_vector(dna_a)
    vb = dna_to_vector(dna_b)
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(va, vb)))


class SpeciationTracker:
    """Labels confirmed species (>=3 generation stability) and archives fossils. # [ALIFE-T026]"""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._species_counter = 0
        self._min_gen_seen: dict[str, int] = {}
        self._max_gen_seen: dict[str, int] = {}
        self._archived_fossils: set[str] = set()

    def reset(self) -> None:
        """Reset speciation state cleanly on universe RESET_UNIVERSE. # [ALIFE-V2-T012]"""
        self._species_counter = 0
        self._min_gen_seen.clear()
        self._max_gen_seen.clear()
        self._archived_fossils.clear()

    def _next_species_name(self, dna: dict[str, Any]) -> tuple[str, str]:
        self._species_counter += 1
        role = classify_diet_role(list(dna.get("digest", [".food"])))
        prefix = NAME_PREFIXES[(self._species_counter - 1) % len(NAME_PREFIXES)]
        if dna.get("toxic_hash"):
            prefix = f"Venom-{prefix}"
        title = ROLE_TITLES.get(role, "Organism")
        return f"{prefix}-{title}-{self._species_counter:02d}", role

    def _find_parent_species(self, engine: SimulationEngine, cell: EntityRecord) -> str | None:
        """Trace exact birth-recorded parent species across generations (zero orphan chains!). # [ALIFE-V6-PHYLO]"""
        cand = cell.parent_species_hash or engine.cache.species_parent_links.get(cell.species_hash, "")
        if not cand:
            for pid in (cell.parent_m, cell.parent_f):
                if pid in engine.cache.entities:
                    cand = engine.cache.entities[pid].species_hash
                    break
        if not cand or cand == cell.species_hash:
            return None
        # If intermediate transitional mutant wasn't registered, bridge smoothly up to 4 hops to registered ancestor
        seen = {cell.species_hash}
        cur = cand
        for _ in range(4):
            if cur in engine.cache.species:
                return cur
            nxt = engine.cache.species_parent_links.get(cur, "")
            if not nxt or nxt in seen:
                break
            seen.add(nxt)
            cur = nxt
        return cand

    def evaluate_tick(self, engine: SimulationEngine, tick: int) -> int:
        """Update living species stats, confirm >=3 gen strains, archive extinctions. # [ALIFE-T026]"""
        counts: dict[str, int] = {}
        samples: dict[str, EntityRecord] = {}
        for ent in engine.cache.entities.values():
            if ent.ext != "cell" or ent.is_dead:
                continue
            sh = ent.species_hash
            counts[sh] = counts.get(sh, 0) + 1
            samples.setdefault(sh, ent)
            g = int(ent.generation)
            self._min_gen_seen[sh] = min(self._min_gen_seen.get(sh, g), g)
            self._max_gen_seen[sh] = max(self._max_gen_seen.get(sh, g), g)

        for sh, pop in counts.items():
            sample = samples[sh]
            dna = sample.get_dna()
            gen_span = self._max_gen_seen[sh] - self._min_gen_seen[sh] + 1
            evo_tag = derive_evo_tag(dna)
            rec = engine.cache.species.get(sh)
            if rec is None:
                role = classify_diet_role(list(dna.get("digest", [".food"])))
                parent_sh = self._find_parent_species(engine, sample)
                is_founder = sample.generation == 0
                confirmed = 1 if (is_founder or gen_span >= 3) else 0
                name = self._next_species_name(dna)[0] if confirmed else f"Proto-{sh[3:7]}"
                rec = {
                    "species_hash": sh,
                    "name": name,
                    "parent_species_hash": parent_sh,
                    "first_tick": tick,
                    "last_seen_tick": tick,
                    "generation_streak": gen_span,
                    "is_confirmed": confirmed,
                    "population": pop,
                    "peak_population": pop,
                    "sample_dna_json": sample.dna_json,
                    "diet_role": role,
                    "evo_tag": evo_tag,
                    "fitness_score": 0,
                }
                rec["fitness_score"] = compute_species_fitness(rec, dna, tick)
                engine.cache.species[sh] = rec
                if confirmed and sh in self._archived_fossils:
                    self._archived_fossils.discard(sh)
            else:
                rec["last_seen_tick"] = tick
                rec["population"] = pop
                rec["peak_population"] = max(int(rec["peak_population"]), pop)
                rec["generation_streak"] = max(int(rec["generation_streak"]), gen_span)
                rec["evo_tag"] = evo_tag
                if not rec["is_confirmed"] and rec["generation_streak"] >= 3:
                    rec["is_confirmed"] = 1
                    rec["name"], rec["diet_role"] = self._next_species_name(dna)
                    engine.cache.log_event(
                        tick,
                        "SPECIES",
                        "INFO",
                        f"Hình thành loài mới: {rec['name']} [{evo_tag}] ({rec['diet_role']})",
                    )
                rec["fitness_score"] = compute_species_fitness(rec, dna, tick)
                if sh in self._archived_fossils:
                    self._archived_fossils.discard(sh)
            engine.cache.dirty_species.add(sh)

        confirmed_alive = 0
        for sh, rec in engine.cache.species.items():
            if sh in counts:
                if rec.get("is_confirmed"):
                    confirmed_alive += 1
                continue
            if int(rec.get("population", 0)) > 0:
                rec["population"] = 0
                engine.cache.dirty_species.add(sh)
                if rec.get("is_confirmed") and sh not in self._archived_fossils:
                    self._archive_fossil(engine, rec, tick, cause="Ice Age" if engine.guardian.ice_age_active else "Natural Extinction")

        if tick > 0 and tick % 250 == 0 and len(engine.cache.species) > 450:
            self._prune_ram_species(engine.cache, tick)
        return confirmed_alive

    def _prune_ram_species(self, cache: Any, tick: int) -> None:
        """Bound dead species in RAM (<250 unreferenced dead entries) while keeping active ancestor chains intact. # [ALIFE-V6-PHYLO]"""
        protected: set[str] = set()
        for sh, rec in cache.species.items():
            if int(rec.get("population", 0)) > 0:
                cur = rec.get("parent_species_hash")
                hops = 0
                while cur and cur in cache.species and cur not in protected and hops < 16:
                    protected.add(str(cur))
                    cur = cache.species[cur].get("parent_species_hash")
                    hops += 1
        dead_items = [
            (int(rec.get("last_seen_tick", 0)), sh)
            for sh, rec in cache.species.items()
            if int(rec.get("population", 0)) <= 0 and sh not in protected
        ]
        if len(dead_items) <= 250:
            return
        dead_items.sort(reverse=True)
        for _, sh in dead_items[250:]:
            cache.species.pop(sh, None)
            self._min_gen_seen.pop(sh, None)
            self._max_gen_seen.pop(sh, None)
            self._archived_fossils.discard(sh)

    def _archive_fossil(self, engine: SimulationEngine, rec: dict[str, Any], tick: int, *, cause: str) -> None:
        self._archived_fossils.add(rec["species_hash"])
        dna = fast_loads(rec["sample_dna_json"])
        fitness = compute_species_fitness(rec, dna, tick)
        rec["fitness_score"] = fitness
        evo_tag = rec.get("evo_tag") or derive_evo_tag(dna)
        role = rec.get("diet_role") or classify_diet_role(list(dna.get("digest", [".food"])))
        svg = render_morphology_svg(dna, species_hash=rec["species_hash"], size=96)
        cause_vi = "Kỷ Băng Hà (BMR x10)" if cause == "Ice Age" else "Tuyệt chủng tự nhiên"
        engine.cache.log_event(
            tick,
            "FOSSIL",
            "WARNING",
            f"Loài {rec['name']} [{evo_tag}] hóa thạch ({cause_vi}, Điểm ưu tú {fitness}, đỉnh {rec['peak_population']})",
        )
        engine.cache.pending_fossils.append(
            {
                "species_hash": rec["species_hash"],
                "species_name": rec["name"],
                "parent_species_hash": rec.get("parent_species_hash"),
                "first_tick": rec["first_tick"],
                "extinct_tick": tick,
                "peak_population": rec["peak_population"],
                "cause": cause,
                "sample_dna_json": rec["sample_dna_json"],
                "svg_markup": svg,
                "fitness_score": fitness,
                "diet_role": role,
                "evo_tag": evo_tag,
            }
        )
        engine.cache.pending_elites.append(
            {
                "species_hash": rec["species_hash"],
                "species_name": rec["name"],
                "diet_role": role,
                "evo_tag": evo_tag,
                "fitness_score": fitness,
                "generation_streak": rec.get("generation_streak", 1),
                "peak_population": rec.get("peak_population", 1),
                "lifespan_ticks": max(1, int(tick) - int(rec.get("first_tick", tick))),
                "extinct_tick": int(tick),
                "revival_count": 0,
                "last_revived_tick": -1000,
                "sample_dna_json": rec["sample_dna_json"],
                "svg_markup": svg,
            }
        )
