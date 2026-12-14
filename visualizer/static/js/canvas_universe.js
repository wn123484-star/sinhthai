// Non-Overlapping Radial Tree L1-L5, Tunnels, Polar Entity Layout, FX & Minimap [ALIFE-V2-T026..T029]
(function (global) {
  "use strict";

  const BIOME_COLORS = {
    RUNG: "#10b981",
    BIEN: "#0ea5e9",
    SAMAC: "#f59e0b",
    HANG: "#818cf8",
    DAM: "#84cc16",
    TUYET: "#38bdf8",
    ECOTONE: "#2dd4bf",
  };
  const GOLDEN_ANGLE = 2.399963229728653;

  class UniverseCanvasV2 {
    constructor(canvas, minimap, callbacks) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.minimap = minimap;
      this.mctx = minimap ? minimap.getContext("2d") : null;
      this.callbacks = callbacks || {};

      this.scale = 0.60;
      this.offsetX = 0;
      this.offsetY = 0;
      this.showHeatmap = true;
      this.showTunnels = true;
      this.showCorridors = true;
      this.showLabels = true;
      this.gfxQuality = "high"; // low | balanced | high
      this.fxFlags = { trails: true, dig: true, glow: true };

      this.selectedEntityId = null;
      this.selectedFolderId = null;
      this.followEntityId = null;
      this.frameData = null;

      this.folderPos = new Map();
      this.entityPosCache = new Map(); // eid -> {x, y, tx, ty, trail: []}
      this.entityHits = [];
      this.activeFx = []; // fading transient FX pulled from recent_fx
      this._seenFxKeys = new Set();

      this.dragging = false;
      this.dragMoved = false;
      this.lastMouse = { x: 0, y: 0 };
      this._pinchDist = 0;
      this._lastLodLabel = "";

      this._bindPointerAndTouch();
      this.resize();
      window.addEventListener("resize", () => this.resize());
    }

    resize() {
      const rect = this.canvas.parentElement.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      this.width = Math.max(300, rect.width);
      this.height = Math.max(220, rect.height);
      this.canvas.width = Math.floor(this.width * dpr);
      this.canvas.height = Math.floor(this.height * dpr);
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (this.offsetX === 0 && this.offsetY === 0) this.resetView();
    }

    resetView() {
      this.scale = 0.58;
      this.offsetX = this.width / 2;
      this.offsetY = this.height / 2;
      this._emitLod();
    }

    zoomBy(factor, cx, cy) {
      const px = cx !== undefined ? cx : this.width / 2;
      const py = cy !== undefined ? cy : this.height / 2;
      const wx = (px - this.offsetX) / this.scale;
      const wy = (py - this.offsetY) / this.scale;
      this.scale = Math.max(0.16, Math.min(7.0, this.scale * factor));
      this.offsetX = px - wx * this.scale;
      this.offsetY = py - wy * this.scale;
      this._emitLod();
    }

    focusWorldPoint(wx, wy, targetScale) {
      if (targetScale) this.scale = targetScale;
      this.offsetX = this.width / 2 - wx * this.scale;
      this.offsetY = this.height / 2 - wy * this.scale;
      this._emitLod();
    }

    _emitLod() {
      const mode = this.gfxQuality === "low"
        ? "Hạt tiết kiệm LOD"
        : (this.scale >= 1.10 ? "Kính hiển vi DNA" : "Toàn cảnh L1–L5");
      if (mode !== this._lastLodLabel) {
        this._lastLodLabel = mode;
        const el = document.getElementById("hud-lod");
        if (el) el.textContent = `Góc nhìn: ${mode}`;
      }
    }

    _bindPointerAndTouch() {
      this.canvas.addEventListener("mousedown", (e) => {
        this.dragging = true;
        this.dragMoved = false;
        this.lastMouse = { x: e.clientX, y: e.clientY };
      });
      window.addEventListener("mousemove", (e) => {
        if (!this.dragging) return;
        const dx = e.clientX - this.lastMouse.x;
        const dy = e.clientY - this.lastMouse.y;
        if (Math.abs(dx) > 3 || Math.abs(dy) > 3) {
          this.dragMoved = true;
          this.followEntityId = null;
        }
        this.offsetX += dx;
        this.offsetY += dy;
        this.lastMouse = { x: e.clientX, y: e.clientY };
      });
      window.addEventListener("mouseup", (e) => {
        if (this.dragging && !this.dragMoved && e.target === this.canvas) this._handleClick(e.clientX, e.clientY);
        this.dragging = false;
      });
      this.canvas.addEventListener("wheel", (e) => {
        e.preventDefault();
        const rect = this.canvas.getBoundingClientRect();
        this.zoomBy(e.deltaY < 0 ? 1.15 : 0.87, e.clientX - rect.left, e.clientY - rect.top);
      }, { passive: false });
      this.canvas.addEventListener("dblclick", (e) => {
        const rect = this.canvas.getBoundingClientRect();
        const wx = (e.clientX - rect.left - this.offsetX) / this.scale;
        const wy = (e.clientY - rect.top - this.offsetY) / this.scale;
        for (const node of this.folderPos.values()) {
          if (Math.hypot(wx - node.x, wy - node.y) <= node.r) {
            this.focusWorldPoint(node.x, node.y, 1.55);
            break;
          }
        }
      });

      // Touch support: 1 finger Pan + 2 fingers Pinch Zoom
      this.canvas.addEventListener("touchstart", (e) => {
        if (e.touches.length === 1) {
          this.dragging = true;
          this.dragMoved = false;
          this.lastMouse = { x: e.touches[0].clientX, y: e.touches[0].clientY };
        } else if (e.touches.length === 2) {
          this.dragging = false;
          this._pinchDist = Math.hypot(
            e.touches[0].clientX - e.touches[1].clientX,
            e.touches[0].clientY - e.touches[1].clientY
          );
        }
      }, { passive: true });
      this.canvas.addEventListener("touchmove", (e) => {
        e.preventDefault();
        if (e.touches.length === 1 && this.dragging) {
          const dx = e.touches[0].clientX - this.lastMouse.x;
          const dy = e.touches[0].clientY - this.lastMouse.y;
          if (Math.abs(dx) > 3 || Math.abs(dy) > 3) this.dragMoved = true;
          this.offsetX += dx;
          this.offsetY += dy;
          this.lastMouse = { x: e.touches[0].clientX, y: e.touches[0].clientY };
        } else if (e.touches.length === 2) {
          const d = Math.hypot(e.touches[0].clientX - e.touches[1].clientX, e.touches[0].clientY - e.touches[1].clientY);
          if (this._pinchDist > 10) {
            const cx = (e.touches[0].clientX + e.touches[1].clientX) / 2;
            const cy = (e.touches[0].clientY + e.touches[1].clientY) / 2;
            const rect = this.canvas.getBoundingClientRect();
            this.zoomBy(d / this._pinchDist, cx - rect.left, cy - rect.top);
          }
          this._pinchDist = d;
        }
      }, { passive: false });
      this.canvas.addEventListener("touchend", (e) => {
        if (e.changedTouches.length === 1 && this.dragging && !this.dragMoved) {
          this._handleClick(e.changedTouches[0].clientX, e.changedTouches[0].clientY);
        }
        this.dragging = false;
        if (e.touches.length < 2) this._pinchDist = 0;
      });

      if (this.minimap) {
        this.minimap.addEventListener("click", (e) => {
          const rect = this.minimap.getBoundingClientRect();
          const b = this._worldBounds();
          const mx = (e.clientX - rect.left) / this.minimap.width;
          const my = (e.clientY - rect.top) / this.minimap.height;
          const wx = b.minX + mx * (b.maxX - b.minX);
          const wy = b.minY + my * (b.maxY - b.minY);
          this.followEntityId = null;
          this.focusWorldPoint(wx, wy, this.scale);
        });
      }
    }

    _handleClick(clientX, clientY) {
      const rect = this.canvas.getBoundingClientRect();
      const wx = (clientX - rect.left - this.offsetX) / this.scale;
      const wy = (clientY - rect.top - this.offsetY) / this.scale;

      let bestEnt = null;
      let bestDist = 18 / Math.max(0.4, this.scale);
      for (const hit of this.entityHits) {
        const d = Math.hypot(wx - hit.wx, wy - hit.wy);
        if (d <= bestDist) {
          bestDist = d;
          bestEnt = hit;
        }
      }
      if (bestEnt) {
        this.selectedEntityId = bestEnt.id;
        this.selectedFolderId = null;
        if (this.callbacks.onSelectEntity) this.callbacks.onSelectEntity(bestEnt.id, bestEnt.ext);
        return;
      }

      // Otherwise check cave selection (deepest level matched first)
      const matched = [];
      for (const node of this.folderPos.values()) {
        if (Math.hypot(wx - node.x, wy - node.y) <= node.r) matched.push(node);
      }
      if (matched.length) {
        matched.sort((a, b) => b.data.level - a.data.level);
        this.selectedFolderId = matched[0].data.folder_id;
        this.selectedEntityId = null;
        if (this.callbacks.onSelectFolder) this.callbacks.onSelectFolder(matched[0].data.folder_id);
      }
    }

    setData(frame) {
      this.frameData = frame;
      this._layoutFoldersNonOverlapping(frame.folders || []);
      this._updateEntityTargets(frame.entities || []);
      this._ingestRecentFx(frame.recent_fx || []);
      const caveEl = document.getElementById("hud-caves");
      if (caveEl) {
        const fLen = (frame.folders || []).length;
        const cLen = (frame.corridors || []).length;
        caveEl.textContent = `Sinh cảnh: ${fLen} • Hành lang: ${cLen}`;
      }
    }

    _ingestRecentFx(list) {
      const now = performance.now();
      for (const fx of list) {
        const key = `${fx.type}_${fx.tick}_${fx.src_id || ""}_${fx.folder_id || ""}_${fx.dst_folder || ""}`;
        if (this._seenFxKeys.has(key)) continue;
        this._seenFxKeys.add(key);
        this.activeFx.push({ fx, bornMs: now, ttlMs: fx.type === "DIG_SUCCESS" ? 2600 : 1200 });
      }
      if (this._seenFxKeys.size > 400) {
        this._seenFxKeys = new Set(Array.from(this._seenFxKeys).slice(-160));
      }
    }

    _layoutFoldersNonOverlapping(folders) {
      const idSet = new Set(folders.map((f) => f.folder_id));
      const byParent = new Map();
      const l1Primary = [];
      const l1Ecotones = [];
      const RING_ORDER = ["RUNG", "BIEN", "SAMAC", "HANG", "DAM", "TUYET"];
      for (const f of folders) {
        if (!f.parent_id || !idSet.has(f.parent_id)) {
          if (f.biome === "ECOTONE") l1Ecotones.push(f);
          else l1Primary.push(f);
        } else {
          if (!byParent.has(f.parent_id)) byParent.set(f.parent_id, []);
          byParent.get(f.parent_id).push(f);
        }
      }
      // Sort primary L1 biomes into exact canonical clockwise spatial ring so neighbors sit physically adjacent!
      l1Primary.sort((a, b) => {
        const ia = RING_ORDER.indexOf(a.biome);
        const ib = RING_ORDER.indexOf(b.biome);
        return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || String(a.folder_id).localeCompare(String(b.folder_id));
      });
      const next = new Map();
      const ring1 = Math.max(270, l1Primary.length * 52);
      l1Primary.forEach((f, idx) => {
        const ang = (Math.PI * 2 * idx) / Math.max(1, l1Primary.length) - Math.PI / 2;
        next.set(f.folder_id, {
          x: Math.cos(ang) * ring1,
          y: Math.sin(ang) * ring1,
          r: 108,
          data: f,
          angle: ang,
        });
      });

      // Place each ECOTONE chamber at the geometric bisector midpoint between its two bridged biomes! [ALIFE-V8.1-ECOTONE]
      const corList = (this.frameData && this.frameData.corridors) || [];
      const ecoLinkMap = new Map();
      for (const cor of corList) {
        if (cor.ecotone_folder_id) ecoLinkMap.set(cor.ecotone_folder_id, cor);
      }
      l1Ecotones.forEach((f, idx) => {
        const cor = ecoLinkMap.get(f.folder_id);
        const sa = cor ? next.get(cor.src_folder_id) : null;
        const sb = cor ? next.get(cor.dst_folder_id) : null;
        if (sa && sb) {
          const mx = (sa.x + sb.x) * 0.5;
          const my = (sa.y + sb.y) * 0.5;
          const ang = Math.atan2(my, mx);
          const dist = Math.max(ring1 * 1.12, Math.hypot(mx, my) + 76);
          next.set(f.folder_id, { x: Math.cos(ang) * dist, y: Math.sin(ang) * dist, r: 78, data: f, angle: ang });
        } else {
          const ang = (Math.PI * 2 * (idx + 0.5)) / Math.max(1, l1Ecotones.length) - Math.PI / 2;
          next.set(f.folder_id, { x: Math.cos(ang) * (ring1 * 1.15), y: Math.sin(ang) * (ring1 * 1.15), r: 78, data: f, angle: ang });
        }
      });

      const placeChildren = (pid, depth) => {
        const p = next.get(pid);
        const kids = byParent.get(pid) || [];
        if (!p || !kids.length) return;
        const rChild = Math.max(46, 112 - depth * 14);
        const dist = p.r + rChild + Math.max(70, 125 - depth * 14);
        const span = Math.min(1.55, 0.56 * Math.max(1, kids.length - 1));
        kids.forEach((ch, idx) => {
          const offset = kids.length === 1 ? 0 : -span / 2 + (idx * span) / Math.max(1, kids.length - 1);
          const ang = p.angle + offset;
          next.set(ch.folder_id, {
            x: p.x + Math.cos(ang) * dist,
            y: p.y + Math.sin(ang) * dist,
            r: rChild,
            data: ch,
            angle: ang,
          });
          placeChildren(ch.folder_id, depth + 1);
        });
      };
      for (const f of l1Primary) placeChildren(f.folder_id, 2);
      for (const f of l1Ecotones) placeChildren(f.folder_id, 2);

      // Iterative repulsion pass so NO two caves ever overlap (even at 96 caves)! # [ALIFE-V5-UI]
      const nodes = Array.from(next.values());
      for (let pass = 0; pass < 18; pass++) {
        for (let i = 0; i < nodes.length; i++) {
          for (let j = i + 1; j < nodes.length; j++) {
            const a = nodes[i], b = nodes[j];
            const dx = b.x - a.x;
            const dy = b.y - a.y;
            const d = Math.hypot(dx, dy) || 0.01;
            const minGap = a.r + b.r + 42;
            if (d < minGap) {
              const push = (minGap - d) * 0.52;
              const ux = dx / d, uy = dy / d;
              a.x -= ux * push; a.y -= uy * push;
              b.x += ux * push; b.y += uy * push;
            }
          }
        }
      }
      this.folderPos = next;
    }

    _updateEntityTargets(entities) {
      // Group entities per folder to distribute cleanly with Golden-Angle Polar coordinates
      const byFolder = new Map();
      const aliveIds = new Set();
      for (let i = 0; i < entities.length; i++) {
        const row = entities[i];
        aliveIds.add(row[0]);
        if (!byFolder.has(row[2])) byFolder.set(row[2], []);
        byFolder.get(row[2]).push(row);
      }
      for (const key of this.entityPosCache.keys()) {
        if (!aliveIds.has(key)) this.entityPosCache.delete(key);
      }

      for (const [fid, list] of byFolder.entries()) {
        const fNode = this.folderPos.get(fid);
        if (!fNode) {
          for (let k = 0; k < list.length; k++) this.entityPosCache.delete(list[k][0]);
          continue;
        }
        const n = list.length;
        for (let k = 0; k < n; k++) {
          const [eid, ext, _fid, _e, _in, _sh, nx, ny] = list[k];
          let tx, ty;
          if (ext === "cell") {
            const rPolar = Math.min(fNode.r * 0.72, Math.hypot((nx - 0.5), (ny - 0.5)) * fNode.r * 1.45);
            const ang = Math.atan2(ny - 0.5, nx - 0.5);
            tx = fNode.x + Math.cos(ang) * rPolar;
            ty = fNode.y + Math.sin(ang) * rPolar;
          } else {
            const frac = Math.sqrt((k + 0.6) / Math.max(1, n));
            const r = frac * fNode.r * 0.78;
            const ang = k * GOLDEN_ANGLE;
            tx = fNode.x + Math.cos(ang) * r;
            ty = fNode.y + Math.sin(ang) * r;
          }
          const prev = this.entityPosCache.get(eid);
          if (!prev || prev.fid !== fid || ext !== "cell") {
            this.entityPosCache.set(eid, { x: tx, y: ty, tx, ty, fid, trail: prev && prev.fid === fid ? prev.trail : [] });
          } else {
            prev.tx = tx;
            prev.ty = ty;
          }
        }
      }
    }

    _worldBounds() {
      let minX = -450, maxX = 450, minY = -450, maxY = 450;
      for (const n of this.folderPos.values()) {
        minX = Math.min(minX, n.x - n.r - 40);
        maxX = Math.max(maxX, n.x + n.r + 40);
        minY = Math.min(minY, n.y - n.r - 40);
        maxY = Math.max(maxY, n.y + n.r + 40);
      }
      return { minX, maxX, minY, maxY };
    }

    render(timeMs) {
      const timeSec = timeMs * 0.001;
      const ctx = this.ctx;
      const pal = global.GodEyeTheme.palette();
      ctx.clearRect(0, 0, this.width, this.height);

      // Follow camera interpolation
      if (this.followEntityId && this.entityPosCache.has(this.followEntityId)) {
        const fPos = this.entityPosCache.get(this.followEntityId);
        const targetOx = this.width / 2 - fPos.x * this.scale;
        const targetOy = this.height / 2 - fPos.y * this.scale;
        this.offsetX += (targetOx - this.offsetX) * 0.16;
        this.offsetY += (targetOy - this.offsetY) * 0.16;
      }

      ctx.save();
      ctx.translate(this.offsetX, this.offsetY);
      ctx.scale(this.scale, this.scale);

      if (!this.frameData) {
        ctx.restore();
        return;
      }

      // 1. Root Hub + Biological Tunnels L1..L5 + Ecotone/Cross-Tier Corridors + Heatmap
      this._drawTunnelsAndHeat(ctx, pal);
      if (this.showCorridors) this._drawCorridors(ctx, pal, timeSec);

      // 2. Folder Caves + Ecotone Hex Halo + L5 Bedrock Ring + Density Progress
      this._drawCaves(ctx, pal);

      // 3. Interpolate & draw Entities inside Caves
      this._drawEntities(ctx, timeSec);

      // 4. Transient live animation FX (DIG, L5_WALL, MIGRATE, EAT_LINK, SPLIT, TOXIC)
      this._drawTransientFx(ctx, timeMs);

      ctx.restore();
      this._drawMinimap(pal);
    }

    _drawTunnelsAndHeat(ctx, pal) {
      // Hub center connecting L1 biomes
      ctx.beginPath();
      ctx.arc(0, 0, 20, 0, Math.PI * 2);
      ctx.fillStyle = pal.caveFill;
      ctx.fill();
      ctx.strokeStyle = pal.tunnelDefault;
      ctx.lineWidth = 2;
      ctx.stroke();

      for (const node of this.folderPos.values()) {
        const f = node.data;
        if (this.showTunnels) {
          const p = f.parent_id ? this.folderPos.get(f.parent_id) : { x: 0, y: 0 };
          if (p) {
            ctx.beginPath();
            ctx.moveTo(p.x, p.y);
            ctx.lineTo(node.x, node.y);
            const depthAlpha = Math.max(0.24, 0.72 - f.level * 0.08);
            ctx.strokeStyle = this.showHeatmap && f.pheromone > 4
              ? `rgba(45, 212, 191, ${Math.min(0.85, 0.25 + f.pheromone / 95)})`
              : (BIOME_COLORS[f.biome] ? `${BIOME_COLORS[f.biome]}55` : pal.tunnelDefault);
            ctx.lineWidth = Math.max(1.6, 5 - f.level * 0.6);
            if (f.level >= 2) ctx.setLineDash([8, 4]);
            ctx.stroke();
            ctx.setLineDash([]);
            if (depthAlpha > 0 && f.dug_by_species && f.dug_by_species !== "GENESIS" && this.scale > 0.45) {
              ctx.fillStyle = pal.caveText;
              ctx.font = "9px system-ui";
              ctx.textAlign = "center";
              ctx.fillText(`⛏️ L${f.level}`, (p.x + node.x) / 2, (p.y + node.y) / 2 - 4);
            }
          }
        }
        if (this.showHeatmap && (f.pheromone > 0 || f.file_count > 120)) {
          const intensity = Math.min(0.36, f.pheromone / 190 + f.file_count / 2000);
          const grad = ctx.createRadialGradient(node.x, node.y, node.r * 0.15, node.x, node.y, node.r * 1.42);
          grad.addColorStop(0, f.wasteland ? `rgba(192, 132, 252, ${intensity + 0.14})` : `rgba(45, 212, 191, ${intensity})`);
          grad.addColorStop(1, "rgba(0,0,0,0)");
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(node.x, node.y, node.r * 1.42, 0, Math.PI * 2);
          ctx.fill();
        }
      }
    }

    _drawCorridors(ctx, pal, timeSec) {
      const corridors = (this.frameData && this.frameData.corridors) || [];
      if (!corridors.length) return;
      for (let i = 0; i < corridors.length; i++) {
        const cor = corridors[i];
        const a = this.folderPos.get(cor.src_folder_id);
        const b = this.folderPos.get(cor.dst_folder_id);
        if (!a || !b) continue;
        const mid = cor.ecotone_folder_id ? this.folderPos.get(cor.ecotone_folder_id) : null;
        const isEco = cor.bridge_type === "CROSS_BIOME";
        const isSame = cor.bridge_type === "SAME_TIER";
        const isBio = cor.bridge_type === "BIO_EXCAVATED";
        const strokeCol = isEco ? "rgba(45, 212, 191, 0.78)" : (isSame ? "rgba(56, 189, 248, 0.72)" : (isBio ? "rgba(251, 191, 36, 0.72)" : "rgba(232, 121, 249, 0.62)"));
        const beadCol = isEco ? "#2dd4bf" : (isSame ? "#38bdf8" : (isBio ? "#fbbf24" : "#e879f9"));

        const segs = mid ? [[a, mid], [mid, b]] : [[a, b]];
        for (const [p1, p2] of segs) {
          const mx = (p1.x + p2.x) * 0.5;
          const my = (p1.y + p2.y) * 0.5;
          const dx = p2.x - p1.x, dy = p2.y - p1.y;
          const len = Math.hypot(dx, dy) || 1;
          const curve = isEco ? 18 : Math.min(72, len * 0.14);
          const cx = mx - (dy / len) * curve;
          const cy = my + (dx / len) * curve;

          ctx.save();
          ctx.beginPath();
          ctx.moveTo(p1.x, p1.y);
          ctx.quadraticCurveTo(cx, cy, p2.x, p2.y);
          ctx.strokeStyle = strokeCol;
          ctx.lineWidth = isEco ? 3.2 : 2.3;
          ctx.setLineDash(isEco ? [10, 5] : (isBio ? [6, 5] : [12, 6]));
          ctx.lineDashOffset = -timeSec * (isEco ? 18 : 14);
          ctx.stroke();
          ctx.setLineDash([]);

          // Flowing directional energy pulse along active corridors
          if (this.gfxQuality !== "low") {
            const t = (timeSec * 0.35 + i * 0.27) % 1;
            const omt = 1 - t;
            const bx = omt * omt * p1.x + 2 * omt * t * cx + t * t * p2.x;
            const by = omt * omt * p1.y + 2 * omt * t * cy + t * t * p2.y;
            ctx.beginPath();
            ctx.arc(bx, by, 3.2, 0, Math.PI * 2);
            ctx.fillStyle = beadCol;
            ctx.fill();
          }
          ctx.restore();
        }
      }
    }

    _drawCaves(ctx, pal) {
      for (const node of this.folderPos.values()) {
        const f = node.data;
        const baseColor = BIOME_COLORS[f.biome] || "#38bdf8";
        const isEcotone = f.biome === "ECOTONE";
        const nearFull = f.file_count >= 400 || f.wasteland;
        const isSel = f.folder_id === this.selectedFolderId;

        if (isEcotone) {
          // Crystalline double-hexagon aura for Ecotone Transitional Biomes [ALIFE-V8-ECOTONE]
          ctx.beginPath();
          for (let h = 0; h < 6; h++) {
            const ang = (Math.PI / 3) * h - Math.PI / 6;
            const hx = node.x + Math.cos(ang) * (node.r + 10);
            const hy = node.y + Math.sin(ang) * (node.r + 10);
            if (h === 0) ctx.moveTo(hx, hy);
            else ctx.lineTo(hx, hy);
          }
          ctx.closePath();
          ctx.strokeStyle = "rgba(45, 212, 191, 0.78)";
          ctx.lineWidth = 2.2;
          ctx.setLineDash([7, 4]);
          ctx.stroke();
          ctx.setLineDash([]);
        } else if (f.level >= 5) {
          ctx.beginPath();
          ctx.arc(node.x, node.y, node.r + 7, 0, Math.PI * 2);
          ctx.setLineDash([5, 4]);
          ctx.strokeStyle = pal.l5Wall;
          ctx.lineWidth = 2;
          ctx.stroke();
          ctx.setLineDash([]);
        }

        ctx.beginPath();
        ctx.arc(node.x, node.y, node.r, 0, Math.PI * 2);
        ctx.fillStyle = pal.caveFill;
        ctx.fill();
        ctx.lineWidth = isSel ? 4 : (nearFull ? 3 : (isEcotone ? 2.6 : 2));
        ctx.strokeStyle = isSel ? "#ffffff" : (nearFull ? "#f43f5e" : baseColor);
        ctx.stroke();

        const ratio = Math.min(1, f.file_count / 500);
        if (ratio > 0) {
          ctx.beginPath();
          ctx.arc(node.x, node.y, node.r - 4, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * ratio);
          ctx.strokeStyle = ratio > 0.8 ? "#f43f5e" : baseColor;
          ctx.lineWidth = 3;
          ctx.stroke();
        }

        if (this.showLabels) {
          ctx.fillStyle = isEcotone ? "#2dd4bf" : pal.caveText;
          ctx.font = `600 ${Math.max(10, Math.round(11 / Math.sqrt(Math.max(0.38, this.scale))))}px system-ui`;
          ctx.textAlign = "center";
          const prefix = isEcotone ? "🌐 Giao Thoa" : `Tầng L${f.level} • ${f.biome}`;
          ctx.fillText(`${prefix} • ${f.file_count}/500 • P${String(f.pheromone).padStart(2, "0")}`, node.x, node.y - node.r - 9);
        }
      }
    }

    _drawEntities(ctx, timeSec) {
      const entities = this.frameData.entities || [];
      const palette = this.frameData.species_palette || {};
      const micro = this.gfxQuality !== "low" && (this.scale >= 1.05 || (this.gfxQuality === "high" && this.scale >= 0.72 && entities.length < 700));
      const hits = [];

      for (let i = 0; i < entities.length; i++) {
        const [eid, ext, _fid, energy, isInert, sh] = entities[i];
        const fNode = this.folderPos.get(_fid);
        const pos = this.entityPosCache.get(eid);
        if (!fNode || !pos) continue;

        if (ext === "cell") {
          pos.x += (pos.tx - pos.x) * 0.22;
          pos.y += (pos.ty - pos.y) * 0.22;
          const dx = pos.x - fNode.x, dy = pos.y - fNode.y;
          const dist = Math.hypot(dx, dy);
          const maxR = fNode.r * 0.82;
          if (dist > maxR && dist > 0.001) {
            pos.x = fNode.x + (dx / dist) * maxR;
            pos.y = fNode.y + (dy / dist) * maxR;
          }
          if (this.fxFlags.trails && this.gfxQuality !== "low") {
            const last = pos.trail[pos.trail.length - 1];
            if (!last || Math.hypot(pos.x - last[0], pos.y - last[1]) > 2.5) {
              pos.trail.push([pos.x, pos.y]);
              if (pos.trail.length > 6) pos.trail.shift();
            }
          }
          const sp = palette[sh];
          const morph = sp ? sp.morphology : null;
          if (this.fxFlags.trails && pos.trail.length > 1 && this.gfxQuality !== "low") {
            ctx.beginPath();
            ctx.moveTo(pos.trail[0][0], pos.trail[0][1]);
            for (let t = 1; t < pos.trail.length; t++) ctx.lineTo(pos.trail[t][0], pos.trail[t][1]);
            ctx.strokeStyle = morph ? `${morph.glow_color}44` : "rgba(52,211,153,0.28)";
            ctx.lineWidth = 1.5;
            ctx.stroke();
          }
          hits.push({ id: eid, ext, wx: pos.x, wy: pos.y });
          if (micro) {
            global.MorphologyV2.drawOrganismAnatomy(ctx, pos.x, pos.y, 9.0, morph, energy, timeSec, eid === this.selectedEntityId, this.fxFlags);
          } else {
            ctx.beginPath();
            ctx.arc(pos.x, pos.y, eid === this.selectedEntityId ? 6.5 : 4.1, 0, Math.PI * 2);
            ctx.fillStyle = morph ? morph.glow_color : "#34d399";
            ctx.fill();
            if (eid === this.selectedEntityId) {
              ctx.strokeStyle = "#ffffff";
              ctx.lineWidth = 1.6;
              ctx.stroke();
            }
          }
        } else {
          pos.x = pos.tx;
          pos.y = pos.ty;
          hits.push({ id: eid, ext, wx: pos.x, wy: pos.y });
          if (micro) {
            global.MorphologyV2.drawNonCellEntity(ctx, pos.x, pos.y, 4.2, ext, isInert, timeSec, eid === this.selectedEntityId);
          } else {
            ctx.beginPath();
            ctx.arc(pos.x, pos.y, (ext === "flor" || ext === "vent") ? 4.4 : ((ext === "seed" || ext === "myco" || ext === "plsm") ? 3.8 : (ext === "virx" ? 3.2 : 2.3)), 0, Math.PI * 2);
            ctx.fillStyle = ext === "food" ? "#38bdf8" : (ext === "plsm" ? "#e879f9" : (ext === "flor" ? "#10b981" : (ext === "myco" ? "#a78bfa" : (ext === "vent" ? "#f97316" : (ext === "seed" ? "#fbbf24" : (ext === "dung" ? "#a16207" : (ext === "virx" ? "#f43f5e" : (isInert ? "#c084fc" : "#2dd4bf"))))))));
            ctx.fill();
          }
        }
      }
      this.entityHits = hits;
    }

    _drawTransientFx(ctx, nowMs) {
      if (!this.fxFlags.dig || this.gfxQuality === "low") return;
      const alive = [];
      for (const item of this.activeFx) {
        const age = nowMs - item.bornMs;
        if (age > item.ttlMs) continue;
        alive.push(item);
        const alpha = Math.max(0, 1 - age / item.ttlMs);
        const prog = Math.min(1, age / item.ttlMs);
        const fx = item.fx;

        if (fx.type === "DIG_SUCCESS") {
          const p = this.folderPos.get(fx.parent_id);
          const c = this.folderPos.get(fx.folder_id);
          if (p && c) {
            ctx.strokeStyle = `rgba(56, 189, 248, ${alpha})`;
            ctx.lineWidth = 4;
            ctx.beginPath();
            ctx.moveTo(p.x, p.y);
            ctx.lineTo(p.x + (c.x - p.x) * prog, p.y + (c.y - p.y) * prog);
            ctx.stroke();
            ctx.fillStyle = `rgba(56, 189, 248, ${alpha})`;
            ctx.font = "bold 12px system-ui";
            ctx.textAlign = "center";
            ctx.fillText(`⛏️ Hang mới L${fx.level}!`, c.x, c.y);
          }
        } else if (fx.type === "DIG_L5_WALL") {
          const f = this.folderPos.get(fx.folder_id);
          if (f) {
            ctx.beginPath();
            ctx.arc(f.x, f.y, f.r + 8 + prog * 16, 0, Math.PI * 2);
            ctx.strokeStyle = `rgba(245, 158, 11, ${alpha})`;
            ctx.lineWidth = 3;
            ctx.stroke();
          }
        } else if (fx.type === "MIGRATE" || fx.type === "MYCO_BRIDGE" || fx.type === "BRIDGE_MIGRATE") {
          const s = this.folderPos.get(fx.src_folder);
          const d = this.folderPos.get(fx.dst_folder);
          if (s && d) {
            const px = s.x + (d.x - s.x) * prog;
            const py = s.y + (d.y - s.y) * prog;
            ctx.beginPath();
            ctx.arc(px, py, fx.type === "BRIDGE_MIGRATE" ? 5.5 : 4.5, 0, Math.PI * 2);
            ctx.fillStyle = fx.type === "BRIDGE_MIGRATE"
              ? `rgba(45, 212, 191, ${alpha})`
              : (fx.type === "MYCO_BRIDGE" ? `rgba(167, 139, 250, ${alpha})` : `rgba(52, 211, 153, ${alpha})`);
            ctx.fill();
          }
        } else if (fx.type === "HGT_TRANSFER" || fx.type === "BRIDGE_OPENED") {
          const f = this.folderPos.get(fx.folder_id);
          if (f) {
            ctx.beginPath();
            ctx.arc(f.x, f.y, f.r * (0.28 + prog * 0.65), 0, Math.PI * 2);
            ctx.strokeStyle = fx.type === "HGT_TRANSFER" ? `rgba(232, 121, 249, ${alpha})` : `rgba(45, 212, 191, ${alpha})`;
            ctx.lineWidth = 2.8;
            ctx.stroke();
          }
        } else if (fx.type === "SHARE_KIN" || fx.type === "TEND_FLORA") {
          const f = this.folderPos.get(fx.folder_id);
          if (f) {
            ctx.beginPath();
            ctx.arc(f.x, f.y, f.r * (0.35 + prog * 0.45), 0, Math.PI * 2);
            ctx.strokeStyle = fx.type === "SHARE_KIN" ? `rgba(251, 191, 36, ${alpha * 0.85})` : `rgba(16, 185, 129, ${alpha * 0.85})`;
            ctx.lineWidth = 2.2;
            ctx.stroke();
          }
        }
      }
      this.activeFx = alive;
    }

    _drawMinimap(pal) {
      if (!this.mctx || !this.minimap) return;
      const mc = this.mctx;
      const w = this.minimap.width, h = this.minimap.height;
      mc.clearRect(0, 0, w, h);
      mc.fillStyle = pal.canvasBg;
      mc.fillRect(0, 0, w, h);
      const b = this._worldBounds();
      const spanX = Math.max(1, b.maxX - b.minX);
      const spanY = Math.max(1, b.maxY - b.minY);
      const mapX = (wx) => ((wx - b.minX) / spanX) * (w - 14) + 7;
      const mapY = (wy) => ((wy - b.minY) / spanY) * (h - 14) + 7;

      for (const n of this.folderPos.values()) {
        if (n.data.parent_id && this.folderPos.has(n.data.parent_id)) {
          const p = this.folderPos.get(n.data.parent_id);
          mc.strokeStyle = pal.tunnelDefault;
          mc.lineWidth = 1;
          mc.beginPath();
          mc.moveTo(mapX(p.x), mapY(p.y));
          mc.lineTo(mapX(n.x), mapY(n.y));
          mc.stroke();
        }
      }
      if (this.showCorridors && this.frameData && this.frameData.corridors) {
        mc.strokeStyle = "rgba(45, 212, 191, 0.72)";
        mc.lineWidth = 1.1;
        for (const cor of this.frameData.corridors) {
          const a = this.folderPos.get(cor.src_folder_id);
          const b = this.folderPos.get(cor.dst_folder_id);
          if (a && b) {
            mc.beginPath();
            mc.moveTo(mapX(a.x), mapY(a.y));
            mc.lineTo(mapX(b.x), mapY(b.y));
            mc.stroke();
          }
        }
      }
      for (const n of this.folderPos.values()) {
        mc.beginPath();
        mc.arc(mapX(n.x), mapY(n.y), Math.max(2.4, 5.5 - n.data.level * 0.6), 0, Math.PI * 2);
        mc.fillStyle = BIOME_COLORS[n.data.biome] || "#38bdf8";
        mc.fill();
      }
      // Viewport rectangle
      const vx1 = mapX((0 - this.offsetX) / this.scale);
      const vy1 = mapY((0 - this.offsetY) / this.scale);
      const vx2 = mapX((this.width - this.offsetX) / this.scale);
      const vy2 = mapY((this.height - this.offsetY) / this.scale);
      mc.strokeStyle = "#38bdf8";
      mc.lineWidth = 1.2;
      mc.strokeRect(vx1, vy1, vx2 - vx1, vy2 - vy1);
    }
  }

  global.UniverseCanvasV2 = UniverseCanvasV2;
})(window);
