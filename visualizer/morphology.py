"""Deterministic Procedural DNA Morphology Engine for Canvas 2D & SVG Fossils. # [ALIFE-T029]"""

from __future__ import annotations

import hashlib
from typing import Any


def _species_hue(species_hash: str, dna: dict[str, Any]) -> int:
    seed = species_hash or str(dna.get("digest", [])) + str(dna.get("brain", []))
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    return int((digest[0] * 360) // 256)


def _classify_mouth(digest: list[str]) -> tuple[str, str]:
    exts = {d.lstrip(".") for d in digest}
    if "cell" in exts:
        return "predator_fangs", "#ff3b5c"
    if any(ext not in {"food", "cell", "dung", "pher", "virx"} for ext in exts):
        return "waste_tentacles", "#d45dff"
    if "dung" in exts:
        return "dung_cilia", "#f5b041"
    return "herbivore_sucker", "#34e89e"


def dna_to_morphology(dna: dict[str, Any], species_hash: str = "", energy: int = 100) -> dict[str, Any]:
    """Translate raw .cell DNA JSON into deterministic visual anatomy metadata. # [ALIFE-T029]"""
    vision = max(0, min(3, int(dna.get("vision", 0))))
    max_ap = max(1, min(5, int(dna.get("max_ap", 1))))
    eff_pct = max(10, min(80, int(dna.get("efficiency_pct", 50))))
    digest = list(dna.get("digest", [".food"]))
    toxic = str(dna.get("toxic_hash", ""))
    traits = dna.get("traits") if isinstance(dna.get("traits"), dict) else {}
    armor = int(traits.get("armor", 0))
    ferocity = int(traits.get("ferocity", 0))
    antitoxin = int(traits.get("antitoxin", 0))
    chemo = int(traits.get("chemosynthesis", 0))

    hue = _species_hue(species_hash, dna)
    mouth_type, mouth_color = _classify_mouth(digest)
    symmetry = "radial" if max_ap <= 2 else "elongated"
    pattern_idx = int(hashlib.md5((species_hash or "ALIFE").encode("utf-8")).hexdigest()[:2], 16) % 4
    patterns = ("rings", "stripes", "spots", "spiral")

    eye_count = {0: 0, 1: 2, 2: 2, 3: 4}.get(vision, 2)
    eye_radius = 0.0 if vision == 0 else (2.0 + vision * 0.9)
    radar_radius = 0 if vision < 2 else (18 + vision * 10)

    spike_count = 0
    if toxic:
        spike_count = 6 + (sum(ord(c) for c in toxic) % 6)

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
        "shell_thickness": round(1.2 + (eff_pct / 25.0) + armor * 0.9, 2),
        "core_brightness": round(min(0.98, 0.25 + (eff_pct / 110.0) + chemo * 0.08), 2),
        "spike_count": spike_count,
        "warning_spots": bool(toxic),
        "armor_rings": armor,
        "ferocity_level": ferocity,
        "antitoxin_halo": antitoxin >= 1,
        "pulse_scale": pulse_scale,
    }


def render_morphology_svg(dna: dict[str, Any], species_hash: str = "", size: int = 96) -> str:
    """Render deterministic standalone SVG anatomy badge for Fossil Museum & Lineage Tree. # [ALIFE-T029]"""
    m = dna_to_morphology(dna, species_hash=species_hash, energy=250)
    cx = cy = size / 2.0
    rx = size * (0.24 if m["symmetry"] == "radial" else 0.29)
    ry = size * (0.24 if m["symmetry"] == "radial" else 0.20)
    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}">',
        f'<circle cx="{cx}" cy="{cy}" r="{size * 0.44:.1f}" fill="{m["glow_color"]}" fill-opacity="0.09"/>',
    ]

    # Cilia / limbs behind body
    import math
    limbs = int(m["limb_count"])
    for i in range(limbs):
        ang = (2.0 * math.pi * i) / max(1, limbs)
        x1 = cx + math.cos(ang) * rx * 0.9
        y1 = cy + math.sin(ang) * ry * 0.9
        x2 = cx + math.cos(ang) * (rx + m["limb_length"] * 0.7)
        y2 = cy + math.sin(ang) * (ry + m["limb_length"] * 0.7)
        parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{m["secondary_color"]}" stroke-width="1.6" stroke-linecap="round"/>')

    # Toxic spikes
    spikes = int(m["spike_count"])
    for i in range(spikes):
        ang = (2.0 * math.pi * i) / max(1, spikes) + 0.25
        bx1 = cx + math.cos(ang - 0.14) * rx
        by1 = cy + math.sin(ang - 0.14) * ry
        bx2 = cx + math.cos(ang + 0.14) * rx
        by2 = cy + math.sin(ang + 0.14) * ry
        tx = cx + math.cos(ang) * (rx + 9)
        ty = cy + math.sin(ang) * (ry + 9)
        parts.append(f'<polygon points="{bx1:.1f},{by1:.1f} {tx:.1f},{ty:.1f} {bx2:.1f},{by2:.1f}" fill="#ffcf33"/>')

    # Main cell membrane + emergent armor ring + antitoxin halo + bright core
    if m.get("antitoxin_halo"):
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="{max(rx, ry) + 6:.1f}" fill="none" stroke="#38bdf8" stroke-width="1.5" stroke-dasharray="3,2"/>')
    if int(m.get("armor_rings", 0)) > 0:
        parts.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx + 3.2:.1f}" ry="{ry + 3.2:.1f}" fill="none" stroke="#cbd5e1" stroke-width="{1.2 + int(m["armor_rings"]) * 0.6:.1f}"/>')
    parts.append(
        f'<ellipse cx="{cx}" cy="{cy}" rx="{rx:.1f}" ry="{ry:.1f}" '
        f'fill="{m["primary_color"]}" fill-opacity="0.86" '
        f'stroke="{m["secondary_color"]}" stroke-width="{m["shell_thickness"]}"/>'
    )
    parts.append(
        f'<circle cx="{cx}" cy="{cy}" r="{rx * 0.42:.1f}" fill="#ffffff" fill-opacity="{m["core_brightness"]}"/>'
    )

    # Mouth structures on the right (+X front)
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

    # Eyes on front quadrant
    eyes = int(m["eye_count"])
    er = float(m["eye_radius"])
    for idx in range(eyes):
        spread = (idx - (eyes - 1) / 2.0) * (er * 2.4 + 2.0)
        ex = cx + rx * 0.45
        ey = cy + spread
        parts.append(f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="{er:.1f}" fill="#9efeff"/>')

    parts.append("</svg>")
    return "".join(parts)
