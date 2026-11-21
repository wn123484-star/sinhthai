// Procedural DNA Morphology Renderer (mirrors visualizer/morphology.py) [ALIFE-T045]

(function (global) {
  "use strict";

  function drawOrganismAnatomy(ctx, x, y, radius, morph, energy, timeSec, isSelected) {
    const m = morph || {
      primary_color: "#34e89e",
      secondary_color: "#5eead4",
      glow_color: "#34e89e",
      symmetry: "radial",
      eye_count: 2,
      eye_radius: 2.5,
      radar_radius: 0,
      limb_count: 4,
      limb_length: 10,
      mouth_type: "herbivore_sucker",
      mouth_color: "#34e89e",
      shell_thickness: 2,
      core_brightness: 0.5,
      spike_count: 0,
      warning_spots: false,
    };

    const pulse = 0.92 + 0.08 * Math.sin(timeSec * 3.2 + x * 0.05) + Math.min(0.25, (energy || 100) / 1400);
    const rx = radius * pulse * (m.symmetry === "elongated" ? 1.24 : 1.0);
    const ry = radius * pulse * (m.symmetry === "elongated" ? 0.82 : 1.0);

    ctx.save();
    ctx.translate(x, y);

    // Selection halo
    if (isSelected) {
      ctx.beginPath();
      ctx.arc(0, 0, Math.max(rx, ry) + 9, 0, Math.PI * 2);
      ctx.strokeStyle = "#5eead4";
      ctx.lineWidth = 2;
      ctx.setLineDash([4, 3]);
      ctx.stroke();
      ctx.setLineDash([]);
    }

    // Vision radar aura (vision >= 2)
    if (m.radar_radius > 0) {
      const rr = Math.max(rx, ry) + (m.radar_radius * radius) / 18;
      ctx.beginPath();
      ctx.arc(0, 0, rr, 0, Math.PI * 2);
      ctx.strokeStyle = "rgba(158, 254, 255, 0.16)";
      ctx.lineWidth = 1;
      ctx.stroke();
    }

    // Animated cilia / flagella based on max_ap
    const limbs = m.limb_count || 2;
    const limbLen = (m.limb_length * radius) / 14;
    const swimSpeed = 3.0 + limbs * 0.55;
    ctx.strokeStyle = m.secondary_color;
    ctx.lineWidth = Math.max(1, radius * 0.11);
    ctx.lineCap = "round";
    for (let i = 0; i < limbs; i++) {
      const baseAng = (Math.PI * 2 * i) / limbs;
      const wave = Math.sin(timeSec * swimSpeed + i * 1.1) * 0.28;
      const sx = Math.cos(baseAng) * rx * 0.85;
      const sy = Math.sin(baseAng) * ry * 0.85;
      const ex = Math.cos(baseAng + wave) * (rx + limbLen);
      const ey = Math.sin(baseAng + wave) * (ry + limbLen);
      ctx.beginPath();
      ctx.moveTo(sx, sy);
      ctx.lineTo(ex, ey);
      ctx.stroke();
    }

    // Toxic defensive thorns
    const spikes = m.spike_count || 0;
    if (spikes > 0) {
      ctx.fillStyle = "#ffcf33";
      for (let i = 0; i < spikes; i++) {
        const ang = (Math.PI * 2 * i) / spikes + 0.2;
        const bx1 = Math.cos(ang - 0.15) * rx;
        const by1 = Math.sin(ang - 0.15) * ry;
        const bx2 = Math.cos(ang + 0.15) * rx;
        const by2 = Math.sin(ang + 0.15) * ry;
        const tx = Math.cos(ang) * (rx + radius * 0.52);
        const ty = Math.sin(ang) * (ry + radius * 0.52);
        ctx.beginPath();
        ctx.moveTo(bx1, by1);
        ctx.lineTo(tx, ty);
        ctx.lineTo(bx2, by2);
        ctx.closePath();
        ctx.fill();
      }
    }

    // Cell membrane & body
    ctx.beginPath();
    ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2);
    ctx.fillStyle = m.primary_color;
    ctx.globalAlpha = 0.88;
    ctx.fill();
    ctx.globalAlpha = 1.0;
    ctx.lineWidth = Math.max(1.2, (m.shell_thickness * radius) / 14);
    ctx.strokeStyle = m.secondary_color;
    ctx.stroke();

    // Inner glowing nucleus
    ctx.beginPath();
    ctx.arc(0, 0, Math.min(rx, ry) * 0.42, 0, Math.PI * 2);
    ctx.fillStyle = `rgba(255, 255, 255, ${m.core_brightness || 0.5})`;
    ctx.fill();

    // Toxic warning spots
    if (m.warning_spots) {
      ctx.fillStyle = "#fde047";
      ctx.beginPath();
      ctx.arc(-rx * 0.35, -ry * 0.35, Math.max(1.2, radius * 0.14), 0, Math.PI * 2);
      ctx.arc(-rx * 0.35, ry * 0.35, Math.max(1.2, radius * 0.14), 0, Math.PI * 2);
      ctx.fill();
    }

    // Specialized diet mouth
    const mx = rx * 0.9;
    const ms = Math.max(2, radius * 0.32);
    if (m.mouth_type === "predator_fangs") {
      ctx.fillStyle = "#ff3b5c";
      ctx.beginPath();
      ctx.moveTo(mx, -ms);
      ctx.lineTo(mx + ms * 1.4, -ms * 0.25);
      ctx.lineTo(mx, -ms * 0.1);
      ctx.closePath();
      ctx.fill();
      ctx.beginPath();
      ctx.moveTo(mx, ms);
      ctx.lineTo(mx + ms * 1.4, ms * 0.25);
      ctx.lineTo(mx, ms * 0.1);
      ctx.closePath();
      ctx.fill();
    } else if (m.mouth_type === "waste_tentacles") {
      ctx.strokeStyle = "#d45dff";
      ctx.lineWidth = Math.max(1.2, radius * 0.14);
      const wig = Math.sin(timeSec * 6) * ms * 0.5;
      ctx.beginPath();
      ctx.moveTo(mx, -ms * 0.4);
      ctx.quadraticCurveTo(mx + ms, -ms + wig, mx + ms * 1.6, -ms * 0.3);
      ctx.moveTo(mx, ms * 0.4);
      ctx.quadraticCurveTo(mx + ms, ms - wig, mx + ms * 1.6, ms * 0.3);
      ctx.stroke();
    } else if (m.mouth_type === "dung_cilia") {
      ctx.strokeStyle = "#f5b041";
      ctx.lineWidth = Math.max(1.2, radius * 0.14);
      ctx.beginPath();
      ctx.arc(mx + ms * 0.4, 0, ms * 0.55, 0, Math.PI * 2);
      ctx.stroke();
    } else {
      ctx.fillStyle = "#34e89e";
      ctx.beginPath();
      ctx.arc(mx + ms * 0.3, 0, ms * 0.45, 0, Math.PI * 2);
      ctx.fill();
    }

    // Glowing eyes scaled by vision
    const eyes = m.eye_count || 0;
    const er = Math.max(1.1, (m.eye_radius * radius) / 13);
    ctx.fillStyle = "#a5f3fc";
    for (let i = 0; i < eyes; i++) {
      const spread = (i - (eyes - 1) / 2) * (er * 2.3 + 1);
      ctx.beginPath();
      ctx.arc(rx * 0.46, spread, er, 0, Math.PI * 2);
      ctx.fill();
    }

    ctx.restore();
  }

  function drawNonCellEntity(ctx, x, y, r, ext, isInert, timeSec) {
    ctx.save();
    ctx.translate(x, y);
    if (ext === "food") {
      ctx.rotate(timeSec * 0.8 + x * 0.02);
      ctx.fillStyle = "#38bdf8";
      ctx.beginPath();
      ctx.moveTo(0, -r);
      ctx.lineTo(r * 0.8, 0);
      ctx.lineTo(0, r);
      ctx.lineTo(-r * 0.8, 0);
      ctx.closePath();
      ctx.fill();
    } else if (ext === "dung") {
      ctx.fillStyle = "rgba(180, 138, 90, 0.78)";
      ctx.beginPath();
      ctx.arc(0, 0, r * 0.78, 0, Math.PI * 2);
      ctx.fill();
    } else if (ext === "virx") {
      ctx.strokeStyle = "#f43f5e";
      ctx.fillStyle = "rgba(244, 63, 94, 0.3)";
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const a = (Math.PI / 3) * i + timeSec;
        const px = Math.cos(a) * r * 1.05;
        const py = Math.sin(a) * r * 1.05;
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    } else if (ext === "pher") {
      const pr = r * (1.2 + 0.35 * Math.sin(timeSec * 4));
      ctx.fillStyle = "rgba(94, 234, 212, 0.22)";
      ctx.beginPath();
      ctx.arc(0, 0, pr, 0, Math.PI * 2);
      ctx.fill();
    } else if (isInert) {
      ctx.fillStyle = "rgba(148, 163, 184, 0.75)";
      ctx.fillRect(-r * 0.65, -r * 0.65, r * 1.3, r * 1.3);
    }
    ctx.restore();
  }

  global.MorphologyRenderer = {
    drawOrganismAnatomy,
    drawNonCellEntity,
  };
})(window);
