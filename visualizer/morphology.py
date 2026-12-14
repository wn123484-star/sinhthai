"""Deterministic 12-Organ Procedural DNA Morphology Engine for Canvas 2D & SVG Badges. # [ALIFE-V8.1-MORPH]"""

from __future__ import annotations

import hashlib
import math
from typing import Any

from entities.creature import normalize_pathway, normalize_ploidy, normalize_traits
from entities.traits_catalog import aggregate_trait_effects


_PATHWAY_ORGANELLE_COLOR: dict[str, str] = {
    "PHOTO_MIXOTROPH": "#10b981",
    "LITHOTROPH": "#f59e0b",
    "CHEMO_OXIDATIVE": "#f43f5e",
    "FERMENT_SAPRO": "#d97706",
    "SYMBIO_FLUX": "#2dd4bf",
    "GLYCOLYSIS": "#38bdf8",
}


def _species_hue(species_hash: str, dna: dict[str, Any]) -> int:
    seed = species_hash or str(dna.get("digest", [])) + str(dna.get("brain", []))
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return int((digest[0] * 360) // 256)


def _classify_mouth(digest: list[str]) -> tuple[str, str]:
    exts = {d.lstrip(".") for d in digest}
    if "cell" in exts:
        return "predator_fangs", "#ff3b5c"
    if any(ext not in {"food", "cell", "dung", "pher", "virx", "flor", "seed", "myco", "vent", "plsm"} for ext in exts):
        return "waste_tentacles", "#d45dff"
    if "dung" in exts:
        return "dung_cilia", "#f5b041"
    return "herbivore_sucker", "#34e89e"


def dna_to_morphology(dna: dict[str, Any], species_hash: str = "", energy: int = 100) -> dict[str, Any]:
    """Translate 1,024-allele DNA + ploidy + pathway + epistasis into 12-organ visual anatomy. # [ALIFE-V8.1-MORPH]"""
    vision = max(0, min(3, int(dna.get("vision", 0))))
    max_ap = max(1, min(5, int(dna.get("max_ap", 1))))
    eff_pct = max(10, min(80, int(dna.get("efficiency_pct", 50))))
    digest = list(dna.get("digest", [".food"]))
    toxic = str(dna.get("toxic_hash", ""))
    traits = normalize_traits(dna.get("traits"))
    prof = aggregate_trait_effects(traits)
    ploidy = normalize_ploidy(dna.get("ploidy", 1))
    pw = normalize_pathway(dna.get("pathway"))

    armor = min(4, prof.armor)
    ferocity = min(4, prof.ferocity)
    antitoxin = min(3, prof.antitoxin)
    chemo = min(3, prof.digest_dung + prof.digest_mineral)

    hue = _species_hue(species_hash, dna)
    mouth_type, mouth_color = _classify_mouth(digest)
    symmetry = "radial" if max_ap <= 2 else "elongated"
    pattern_idx = int(hashlib.md5((species_hash or "ALIFE").encode("utf-8")).hexdigest()[:2], 16) % 4
    patterns = ("rings", "stripes", "spots", "spiral")

    eye_count = {0: 0, 1: 2, 2: 2, 3: 4}.get(vision, 2)
    eye_radius = 0.0 if vision == 0 else (2.0 + vision * 0.9)
    radar_radius = 0 if vision < 2 else (18 + vision * 10)

    spike_count = 0
    if toxic or prof.spines > 0:
        base_s = 6 + (sum(ord(c) for c in toxic) % 6) if toxic else 4
        spike_count = min(12, base_s + min(4, prof.spines))

    thermal_aura = ""
    if prof.bmr_ecotone >= 1 or prof.corridor_affinity >= 2:
        thermal_aura = "ecotone"
    elif prof.cold_shield >= 1 or prof.bmr_cold >= 1:
        thermal_aura = "frost"
    elif prof.bmr_vent >= 1 or prof.bmr_heat >= 1:
        thermal_aura = "ember"

    pulse_scale = round(max(0.72, min(1.35, 0.78 + (int(energy) / 600.0))), 3)

    return {
        "primary_color": f"hsl({hue}, 78%, 54%)",
        "secondary_color": f"hsl({(hue + 48) % 360}, 84%, 66%)",
        "glow_color": mouth_color,
        "pattern": patterns[pattern_idx],
        "symmetry": symmetry,
        "eye_count": eye_count,
        "eye_radius": eye_radius,
        "radar_radius": radar_radius,
        "limb_count": max_ap * 2,
        "limb_length": 6 + max_ap * 3,
        "mouth_type": mouth_type,
        "mouth_color": mouth_color,
        "shell_thickness": round(1.2 + (eff_pct / 25.0) + armor * 0.65, 2),
        "core_brightness": round(min(0.98, 0.25 + (eff_pct / 110.0) + chemo * 0.06), 2),
        "spike_count": spike_count,
        "warning_spots": bool(toxic),
        "armor_rings": armor,
        "ferocity_level": ferocity,
        "antitoxin_halo": antitoxin >= 1,
        "pulse_scale": pulse_scale,
        # v8.1 12-organ micro-anatomy channels
        "nuclei_count": ploidy,
        "organelle_color": _PATHWAY_ORGANELLE_COLOR.get(pw, "#e2e8f0"),
        "photophores": min(6, prof.vision_all + prof.vision_deep + prof.signal_gram),
        "has_fins": (prof.bmr_water >= 1 or prof.corridor_affinity >= 2),
        "crystal_facets": (prof.armor >= 2 or prof.digest_mineral >= 2),
        "antennae": (prof.electro_sense >= 1 or prof.pher_amp >= 2),
        "crispr_shield": prof.vir_shield >= 2,
        "plasmid_rings": min(3, prof.hgt_affinity + prof.plasmid_yield),
        "epistasis_star": prof.synergy_count >= 2,
        "thermal_aura": thermal_aura,
    }


def _svg_outer_organs(parts: list[str], m: dict[str, Any], cx: float, cy: float, rx: float, ry: float) -> None:
    if m.get("crispr_shield"):
        hex_pts = " ".join(
            f"{cx + math.cos(math.pi / 3 * i) * (max(rx, ry) + 7.5):.1f},{cy + math.sin(math.pi / 3 * i) * (max(rx, ry) + 7.5):.1f}"
            for i in range(6)
        )
        parts.append(f'<polygon points="{hex_pts}" fill="none" stroke="#22d3ee" stroke-width="1.3" stroke-dasharray="3,2"/>')
    if m.get("has_fins"):
        parts.append(f'<path d="M {cx-rx*0.3:.1f} {cy-ry:.1f} Q {cx-rx*0.9:.1f} {cy-ry*1.65:.1f} {cx-rx*0.85:.1f} {cy-ry*0.7:.1f}" fill="{m["secondary_color"]}" fill-opacity="0.6"/>')
        parts.append(f'<path d="M {cx-rx*0.3:.1f} {cy+ry:.1f} Q {cx-rx*0.9:.1f} {cy+ry*1.65:.1f} {cx-rx*0.85:.1f} {cy+ry*0.7:.1f}" fill="{m["secondary_color"]}" fill-opacity="0.6"/>')
    if m.get("antennae"):
        parts.append(f'<path d="M {cx+rx*0.6:.1f} {cy-ry*0.6:.1f} Q {cx+rx*1.2:.1f} {cy-ry*1.4:.1f} {cx+rx*1.45:.1f} {cy-ry*1.1:.1f}" stroke="#38bdf8" stroke-width="1.3" fill="none"/>')
        parts.append(f'<path d="M {cx+rx*0.6:.1f} {cy+ry*0.6:.1f} Q {cx+rx*1.2:.1f} {cy+ry*1.4:.1f} {cx+rx*1.45:.1f} {cy+ry*1.1:.1f}" stroke="#38bdf8" stroke-width="1.3" fill="none"/>')
    if int(m.get("plasmid_rings", 0)) > 0:
        parts.append(f'<circle cx="{cx-rx*0.95:.1f}" cy="{cy-ry*0.9:.1f}" r="3.2" fill="none" stroke="#e879f9" stroke-width="1.4"/>')
        parts.append(f'<circle cx="{cx+rx*0.85:.1f}" cy="{cy+ry*0.95:.1f}" r="2.6" fill="none" stroke="#22d3ee" stroke-width="1.3"/>')


def render_morphology_svg(dna: dict[str, Any], species_hash: str = "", size: int = 96) -> str:
    """Render deterministic standalone 12-organ SVG anatomy badge for Fossils, Tree & Inspector. # [ALIFE-V8.1-MORPH]"""
    m = dna_to_morphology(dna, species_hash=species_hash, energy=250)
    cx = cy = size / 2.0
    rx = size * (0.24 if m["symmetry"] == "radial" else 0.29)
    ry = size * (0.24 if m["symmetry"] == "radial" else 0.20)
    aura_col = "#2dd4bf" if m.get("thermal_aura") == "ecotone" else ("#38bdf8" if m.get("thermal_aura") == "frost" else ("#f97316" if m.get("thermal_aura") == "ember" else m["glow_color"]))
    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}">',
        f'<circle cx="{cx}" cy="{cy}" r="{size * 0.44:.1f}" fill="{aura_col}" fill-opacity="0.11"/>',
    ]
    _svg_outer_organs(parts, m, cx, cy, rx, ry)

    limbs = int(m["limb_count"])
    for i in range(limbs):
        ang = (2.0 * math.pi * i) / max(1, limbs)
        x1, y1 = cx + math.cos(ang) * rx * 0.9, cy + math.sin(ang) * ry * 0.9
        x2, y2 = cx + math.cos(ang) * (rx + m["limb_length"] * 0.68), cy + math.sin(ang) * (ry + m["limb_length"] * 0.68)
        parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{m["secondary_color"]}" stroke-width="1.5" stroke-linecap="round"/>')

    spikes = int(m["spike_count"])
    for i in range(spikes):
        ang = (2.0 * math.pi * i) / max(1, spikes) + 0.25
        bx1, by1 = cx + math.cos(ang - 0.14) * rx, cy + math.sin(ang - 0.14) * ry
        bx2, by2 = cx + math.cos(ang + 0.14) * rx, cy + math.sin(ang + 0.14) * ry
        tx, ty = cx + math.cos(ang) * (rx + 8.5), cy + math.sin(ang) * (ry + 8.5)
        parts.append(f'<polygon points="{bx1:.1f},{by1:.1f} {tx:.1f},{ty:.1f} {bx2:.1f},{by2:.1f}" fill="#ffcf33"/>')

    if m.get("antitoxin_halo"):
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{max(rx, ry) + 5.5:.1f}" fill="none" stroke="#38bdf8" stroke-width="1.4" stroke-dasharray="3,2"/>')
    if int(m.get("armor_rings", 0)) > 0:
        parts.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx + 3.0:.1f}" ry="{ry + 3.0:.1f}" fill="none" stroke="#cbd5e1" stroke-width="{1.1 + int(m["armor_rings"]) * 0.45:.1f}"/>')

    parts.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{m["primary_color"]}" fill-opacity="0.86" stroke="{m["secondary_color"]}" stroke-width="{m["shell_thickness"]}"/>')

    # Ploidy nuclei (1n / 2n / 3n) + pathway organelle glow
    nuc = int(m.get("nuclei_count", 1))
    org_col = m.get("organelle_color", "#ffffff")
    if nuc == 1:
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{rx * 0.40:.1f}" fill="{org_col}" fill-opacity="{m["core_brightness"]}"/>')
    else:
        for ni in range(nuc):
            a = (2.0 * math.pi * ni) / nuc
            nx = cx + math.cos(a) * rx * 0.26
            ny = cy + math.sin(a) * ry * 0.26
            parts.append(f'<circle cx="{nx:.1f}" cy="{ny:.1f}" r="{rx * 0.24:.1f}" fill="{org_col}" fill-opacity="0.88" stroke="#ffffff" stroke-width="0.7"/>')

    if m.get("epistasis_star"):
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="2.6" fill="#fde047"/>')

    mx = cx + rx * 0.88
    if m["mouth_type"] == "predator_fangs":
        parts.append(f'<polygon points="{mx:.1f},{cy-6:.1f} {mx+10:.1f},{cy-2:.1f} {mx:.1f},{cy-1:.1f}" fill="#ff3b5c"/>')
        parts.append(f'<polygon points="{mx:.1f},{cy+6:.1f} {mx+10:.1f},{cy+2:.1f} {mx:.1f},{cy+1:.1f}" fill="#ff3b5c"/>')
    elif m["mouth_type"] == "waste_tentacles":
        parts.append(f'<path d="M {mx:.1f} {cy-4:.1f} Q {mx+8:.1f} {cy-10:.1f} {mx+13:.1f} {cy-3:.1f}" stroke="#d45dff" stroke-width="2" fill="none"/>')
        parts.append(f'<path d="M {mx:.1f} {cy+4:.1f} Q {mx+8:.1f} {cy+10:.1f} {mx+13:.1f} {cy+3:.1f}" stroke="#d45dff" stroke-width="2" fill="none"/>')
    elif m["mouth_type"] == "dung_cilia":
        parts.append(f'<circle cx="{mx+3:.1f}" cy="{cy:.1f}" r="4.2" fill="none" stroke="#f5b041" stroke-width="2"/>')
    else:
        parts.append(f'<circle cx="{mx+2:.1f}" cy="{cy:.1f}" r="3.8" fill="#34e89e"/>')

    eyes = int(m["eye_count"])
    er = float(m["eye_radius"])
    for idx in range(eyes):
        spread = (idx - (eyes - 1) / 2.0) * (er * 2.4 + 2.0)
        parts.append(f'<circle cx="{cx + rx * 0.45:.1f}" cy="{cy + spread:.1f}" r="{er:.1f}" fill="#9efeff"/>')

    parts.append("</svg>")
    return "".join(parts)
