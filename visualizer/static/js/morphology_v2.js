// 60 FPS Procedural DNA Morphology Renderer v2 (Night + Light Lab friendly) [ALIFE-V2-T029]
(function (global) {
  "use strict";

  function drawOrganismAnatomy(ctx, x, y, radius, morph, energy, timeSec, isSelected, fxFlags) {
    const m = morph || {
      primary_color: "#34d399",
      secondary_color: "#5eead4",
      glow_color: "#34d399",
      symmetry: "radial",
      eye_count: 2,
      eye_radius: 2.5,
      radar_radius: 0,
      limb_count: 4,
      limb_length: 10,
      mouth_type: "herbivore_sucker",
      mouth_color: "#34d399",
      shell_thickness: 2,
      core_brightness: 0.5,
      spike_count: 0,
      warning_spots: false,
    };
    const showGlow = !fxFlags || fxFlags.glow !== false;
    const pulse = 0.92 + 0.08 * Math.sin(timeSec * 3.4 + x * 0.04) + Math.min(0.24, (energy || 100) / 1500);
    const rx = radius * pulse * (m.symmetry === "elongated" ? 1.25 : 1.0);
    const ry = radius * pulse * (m.symmetry === "elongated" ? 0.80 : 1.0);

    ctx.save();
    ctx.translate(x, y);

    if (isSelected) {
      ctx.beginPath();
      ctx.arc(0, 0, Math.max(rx, ry) + 9, 0, Math.PI * 2);
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 2.2;
      ctx.setLineDash([4, 3]);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    if (showGlow && m.radar_radius > 0) {
      const rr = Math.max(rx, ry) + (m.radar_radius * radius) / 18;
      ctx.beginPath();
      ctx.arc(0, 0, rr, 0, Math.PI * 2);
      ctx.strokeStyle = "rgba(56, 189, 248, 0.20)";
      ctx.lineWidth = 1;
      ctx.stroke();
    }

    // Waving cilia / flagella matching max_ap
    const limbs = m.limb_count || 2;
    const limbLen = (m.limb_length * radius) / 14;
    const swimSpeed = 3.2 + limbs * 0.5;
    ctx.strokeStyle = m.secondary_color;
    ctx.lineWidth = Math.max(1, radius * 0.11);
    ctx.lineCap = "round";
    for (let i = 0; i < limbs; i++) {
      const ang = (Math.PI * 2 * i) / limbs;
      const wave = Math.sin(timeSec * swimSpeed + i * 1.15) * 0.30;
      ctx.beginPath();
      ctx.moveTo(Math.cos(ang) * rx * 0.82, Math.sin(ang) * ry * 0.82);
      ctx.lineTo(Math.cos(ang + wave) * (rx + limbLen), Math.sin(ang + wave) * (ry + limbLen));
      ctx.stroke();
    }

    // Toxic spikes
    const spikes = m.spike_count || 0;
    if (spikes > 0) {
      ctx.fillStyle = "#f59e0b";
      for (let i = 0; i < spikes; i++) {
        const ang = (Math.PI * 2 * i) / spikes + 0.25;
        ctx.beginPath();
        ctx.moveTo(Math.cos(ang - 0.16) * rx, Math.sin(ang - 0.16) * ry);
        ctx.lineTo(Math.cos(ang) * (rx + radius * 0.52), Math.sin(ang) * (ry + radius * 0.52));
        ctx.lineTo(Math.cos(ang + 0.16) * rx, Math.sin(ang + 0.16) * ry);
        ctx.closePath();
        ctx.fill();
      }
    }

    // v8.1 12-Organ Micro-Anatomy: CRISPR Hex Shield, Fins, Antennae, Orbiting Plasmids # [ALIFE-V8.1-MORPH]
    if (m.crispr_shield) {
      const hr = Math.max(rx, ry) + 6.2;
      ctx.beginPath();
      for (let h = 0; h < 6; h++) {
        const ha = (Math.PI / 3) * h + timeSec * 0.4;
        const hx = Math.cos(ha) * hr, hy = Math.sin(ha) * hr;
        if (h === 0) ctx.moveTo(hx, hy);
        else ctx.lineTo(hx, hy);
      }
      ctx.closePath();
      ctx.strokeStyle = "rgba(34, 211, 238, 0.58)";
      ctx.lineWidth = 1.1;
      ctx.stroke();
    }
    if (m.has_fins) {
      ctx.fillStyle = m.secondary_color;
      ctx.globalAlpha = 0.55;
      const finWave = Math.sin(timeSec * 5.2 + x * 0.05) * ry * 0.22;
      ctx.beginPath();
      ctx.moveTo(-rx * 0.2, -ry * 0.85);
      ctx.quadraticCurveTo(-rx * 0.9, -ry * 1.55 + finWave, -rx * 0.8, -ry * 0.6);
      ctx.fill();
      ctx.beginPath();
      ctx.moveTo(-rx * 0.2, ry * 0.85);
      ctx.quadraticCurveTo(-rx * 0.9, ry * 1.55 - finWave, -rx * 0.8, ry * 0.6);
      ctx.fill();
      ctx.globalAlpha = 1.0;
    }
    if (m.antennae) {
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 1.0;
      const aw = Math.sin(timeSec * 4.2) * 1.6;
      ctx.beginPath();
      ctx.moveTo(rx * 0.55, -ry * 0.55);
      ctx.quadraticCurveTo(rx * 1.1, -ry * 1.35, rx * 1.35, -ry * 1.0 + aw);
      ctx.moveTo(rx * 0.55, ry * 0.55);
      ctx.quadraticCurveTo(rx * 1.1, ry * 1.35, rx * 1.35, ry * 1.0 - aw);
      ctx.stroke();
    }
    if ((m.plasmid_rings || 0) > 0 && showGlow) {
      const pa = timeSec * 1.8 + x * 0.03;
      const pr = Math.max(rx, ry) + 4.5;
      ctx.beginPath();
      ctx.arc(Math.cos(pa) * pr, Math.sin(pa) * pr, 2.0, 0, Math.PI * 2);
      ctx.strokeStyle = "#e879f9";
      ctx.lineWidth = 1.1;
      ctx.stroke();
    }

    // Armor ring + antitoxin halo (emergent attributes)
    if (m.antitoxin_halo) {
      ctx.beginPath();
      ctx.arc(0, 0, Math.max(rx, ry) + 4.5, 0, Math.PI * 2);
      ctx.strokeStyle = "rgba(56, 189, 248, 0.55)";
      ctx.lineWidth = 1.2;
      ctx.setLineDash([3, 2]);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    if ((m.armor_rings || 0) > 0) {
      ctx.beginPath();
      ctx.ellipse(0, 0, rx + 2.5, ry + 2.5, 0, 0, Math.PI * 2);
      ctx.strokeStyle = "#cbd5e1";
      ctx.lineWidth = 1 + m.armor_rings * 0.45;
      ctx.stroke();
    }

    // Bilayer cell body + luminous energy nucleus
    ctx.beginPath();
    ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2);
    ctx.fillStyle = m.primary_color;
    ctx.globalAlpha = 0.88;
    ctx.fill();
    ctx.globalAlpha = 1.0;
    ctx.lineWidth = Math.max(1.2, (m.shell_thickness * radius) / 12);
    ctx.strokeStyle = m.secondary_color;
    ctx.stroke();

    // Ploidy multi-nuclei (1n / 2n / 3n) + Pathway organelle color + Epistasis Star # [ALIFE-V8.1-MORPH]
    const nuc = Math.max(1, Math.min(3, m.nuclei_count || 1));
    const orgCol = m.organelle_color || "#ffffff";
    if (nuc === 1) {
      ctx.beginPath();
      ctx.arc(0, 0, Math.max(2, radius * 0.34), 0, Math.PI * 2);
      ctx.fillStyle = orgCol;
      ctx.globalAlpha = 0.45 + (m.core_brightness || 0.5) * 0.45;
      ctx.fill();
      ctx.globalAlpha = 1.0;
    } else {
      for (let ni = 0; ni < nuc; ni++) {
        const na = (Math.PI * 2 * ni) / nuc + timeSec * 0.4;
        ctx.beginPath();
        ctx.arc(Math.cos(na) * rx * 0.25, Math.sin(na) * ry * 0.25, Math.max(1.5, radius * 0.21), 0, Math.PI * 2);
        ctx.fillStyle = orgCol;
        ctx.globalAlpha = 0.85;
        ctx.fill();
      }
      ctx.globalAlpha = 1.0;
    }
    if (m.epistasis_star) {
      ctx.beginPath();
      ctx.arc(0, 0, Math.max(1.4, radius * 0.16), 0, Math.PI * 2);
      ctx.fillStyle = "#fde047";
      ctx.fill();
    }
    if ((m.photophores || 0) >= 2 && showGlow) {
      ctx.fillStyle = "#9efeff";
      const phN = Math.min(4, m.photophores);
      for (let pi = 0; pi < phN; pi++) {
        const pa = (Math.PI * 2 * pi) / phN + 0.5;
        ctx.beginPath();
        ctx.arc(Math.cos(pa) * rx * 0.62, Math.sin(pa) * ry * 0.62, 1.1, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // Trophic mouthpart
    if (m.mouth_type === "predator_fangs") {
      ctx.strokeStyle = "#f43f5e";
      ctx.lineWidth = Math.max(1.6, radius * 0.16);
      ctx.beginPath();
      ctx.moveTo(rx * 0.72, -ry * 0.34);
      ctx.lineTo(rx * 1.24, -ry * 0.08);
      ctx.moveTo(rx * 0.72, ry * 0.34);
      ctx.lineTo(rx * 1.24, ry * 0.08);
      ctx.stroke();
    } else if (m.mouth_type === "mutant_tentacles") {
      ctx.strokeStyle = "#c084fc";
      ctx.lineWidth = Math.max(1.3, radius * 0.13);
      for (const dy of [-0.3, 0, 0.3]) {
        ctx.beginPath();
        ctx.moveTo(rx * 0.8, ry * dy);
        ctx.lineTo(rx * 1.28, ry * dy + Math.sin(timeSec * 5 + dy * 4) * 2);
        ctx.stroke();
      }
    } else {
      ctx.beginPath();
      ctx.arc(rx * 0.86, 0, Math.max(1.6, radius * 0.2), 0, Math.PI * 2);
      ctx.fillStyle = m.mouth_color || m.secondary_color;
      ctx.fill();
    }

    // Compound glowing eyes
    const eyes = m.eye_count || 0;
    const er = Math.max(1.2, (m.eye_radius * radius) / 13);
    ctx.fillStyle = "#ffffff";
    for (let i = 0; i < eyes; i++) {
      const side = i % 2 === 0 ? -1 : 1;
      const tier = Math.floor(i / 2);
      const ex = rx * (0.42 - tier * 0.24);
      const ey = side * ry * (0.34 + tier * 0.14);
      ctx.beginPath();
      ctx.arc(ex, ey, er, 0, Math.PI * 2);
      ctx.fill();
      ctx.beginPath();
      ctx.arc(ex + er * 0.25, ey, er * 0.45, 0, Math.PI * 2);
      ctx.fillStyle = "#0f172a";
      ctx.fill();
      ctx.fillStyle = "#ffffff";
    }
    ctx.restore();
  }

  function drawNonCellEntity(ctx, x, y, r, ext, isInert, timeSec, isSelected) {
    ctx.save();
    ctx.translate(x, y);
    if (isSelected) {
      ctx.beginPath();
      ctx.arc(0, 0, r + 4, 0, Math.PI * 2);
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 1.6;
      ctx.stroke();
    }
    if (ext === "plsm") {
      // Rotating luminous double-helix Plasmid (.plsm) spore [ALIFE-V8-HGT]
      ctx.rotate(timeSec * 2.2 + x * 0.05);
      ctx.beginPath();
      ctx.arc(0, 0, r * 1.15, 0, Math.PI * 2);
      ctx.strokeStyle = "#e879f9";
      ctx.lineWidth = 1.6;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(0, 0, r * 0.65, 0, Math.PI * 1.4);
      ctx.strokeStyle = "#22d3ee";
      ctx.lineWidth = 1.4;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(0, 0, r * 0.32, 0, Math.PI * 2);
      ctx.fillStyle = "#f0abfc";
      ctx.fill();
    } else if (ext === "food") {
      ctx.rotate(timeSec * 0.8 + x * 0.02);
      ctx.fillStyle = "#38bdf8";
      ctx.beginPath();
      ctx.moveTo(0, -r * 1.1);
      ctx.lineTo(r * 0.9, 0);
      ctx.lineTo(0, r * 1.1);
      ctx.lineTo(-r * 0.9, 0);
      ctx.closePath();
      ctx.fill();
    } else if (ext === "dung") {
      ctx.fillStyle = "#a16207";
      ctx.beginPath();
      ctx.arc(0, 0, r * 0.78, 0, Math.PI * 2);
      ctx.fill();
    } else if (ext === "virx") {
      ctx.strokeStyle = "#f43f5e";
      ctx.fillStyle = "rgba(244, 63, 94, 0.35)";
      ctx.lineWidth = 1.3;
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const a = (Math.PI * i) / 3 + timeSec * 1.4;
        if (i === 0) ctx.moveTo(Math.cos(a) * r * 1.1, Math.sin(a) * r * 1.1);
        else ctx.lineTo(Math.cos(a) * r * 1.1, Math.sin(a) * r * 1.1);
      }
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    } else if (ext === "flor") {
      // Living Primary Producer Flora patch (pulsing 5-petal emerald flora)
      const pulse = 0.9 + 0.14 * Math.sin(timeSec * 2.2 + x * 0.05);
      const fr = r * 1.35 * pulse;
      ctx.fillStyle = "rgba(16, 185, 129, 0.28)";
      ctx.beginPath();
      ctx.arc(0, 0, fr * 1.35, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#10b981";
      for (let i = 0; i < 5; i++) {
        const a = (Math.PI * 2 * i) / 5 + timeSec * 0.25;
        ctx.beginPath();
        ctx.ellipse(Math.cos(a) * fr * 0.55, Math.sin(a) * fr * 0.55, fr * 0.52, fr * 0.30, a, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.fillStyle = "#a7f3d0";
      ctx.beginPath();
      ctx.arc(0, 0, fr * 0.32, 0, Math.PI * 2);
      ctx.fill();
    } else if (ext === "seed") {
      // Cryptobiosis Dormant Seed Bank cyst (amber glowing hexagon)
      ctx.fillStyle = "rgba(251, 191, 36, 0.85)";
      ctx.strokeStyle = "#fef3c7";
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const a = (Math.PI * i) / 3;
        const sr = r * 1.05;
        if (i === 0) ctx.moveTo(Math.cos(a) * sr, Math.sin(a) * sr);
        else ctx.lineTo(Math.cos(a) * sr, Math.sin(a) * sr);
      }
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    } else if (ext === "myco") {
      // Underground Mycorrhizal Fungal Network (violet-cyan glowing hyphae star)
      const pulse = 0.92 + 0.12 * Math.sin(timeSec * 1.9 + y * 0.04);
      const mr = r * 1.3 * pulse;
      ctx.strokeStyle = "#a78bfa";
      ctx.lineWidth = 1.4;
      for (let i = 0; i < 6; i++) {
        const a = (Math.PI * i) / 3 + 0.2;
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.lineTo(Math.cos(a) * mr * 1.25, Math.sin(a) * mr * 1.25);
        ctx.stroke();
      }
      ctx.fillStyle = "rgba(139, 92, 246, 0.78)";
      ctx.beginPath();
      ctx.arc(0, 0, mr * 0.55, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#67e8f9";
      ctx.beginPath();
      ctx.arc(0, 0, mr * 0.24, 0, Math.PI * 2);
      ctx.fill();
    } else if (ext === "vent") {
      // Hydrothermal Mineral Vent (amber-crimson pulsing thermal ring & crystal core)
      const ring = ((timeSec * 0.9) % 1);
      ctx.strokeStyle = `rgba(251, 146, 60, ${0.75 * (1 - ring)})`;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(0, 0, r * (0.9 + ring * 1.5), 0, Math.PI * 2);
      ctx.stroke();
      ctx.fillStyle = "#f97316";
      ctx.beginPath();
      ctx.moveTo(0, -r * 1.25);
      ctx.lineTo(r * 1.05, r * 0.85);
      ctx.lineTo(-r * 1.05, r * 0.85);
      ctx.closePath();
      ctx.fill();
      ctx.fillStyle = "#fef08a";
      ctx.beginPath();
      ctx.arc(0, r * 0.15, r * 0.35, 0, Math.PI * 2);
      ctx.fill();
    } else if (ext === "pher") {
      ctx.fillStyle = "rgba(45, 212, 191, 0.32)";
      ctx.beginPath();
      ctx.arc(0, 0, r * 1.35, 0, Math.PI * 2);
      ctx.fill();
    } else if (isInert) {
      ctx.fillStyle = "#c084fc";
      ctx.fillRect(-r * 0.65, -r * 0.65, r * 1.3, r * 1.3);
    }
    ctx.restore();
  }

  global.MorphologyV2 = { drawOrganismAnatomy, drawNonCellEntity };
})(window);
