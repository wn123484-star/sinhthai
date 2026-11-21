// Interactive L1-L5 Universe Canvas with Zoom/Pan, Pheromone Heatmap & Automatic LOD [ALIFE-T044]

(function (global) {
  "use strict";

  const BIOME_COLORS = {
    RUNG: "#10b981",
    BIEN: "#0ea5e9",
    SAMAC: "#f59e0b",
    HANG: "#818cf8",
    DAM: "#84cc16",
    TUYET: "#93c5fd",
  };

  class UniverseCanvas {
    constructor(canvas, onSelectEntity, onLodChange) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.onSelectEntity = onSelectEntity;
      this.onLodChange = onLodChange;

      this.scale = 0.62;
      this.offsetX = 0;
      this.offsetY = 0;
      this.showHeatmap = true;
      this.selectedEntityId = null;

      this.frameData = null;
      this.folderPos = new Map(); // folder_id -> {x, y, r, data}
      this.entityScreenHits = []; // [{id, wx, wy, r}]
      this.dragging = false;
      this.dragMoved = false;
      this.lastMouse = { x: 0, y: 0 };
      this._lastLodLabel = "";

      this._bindEvents();
      this.resize();
      window.addEventListener("resize", () => this.resize());
    }

    resize() {
      const rect = this.canvas.parentElement.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      this.width = Math.max(300, rect.width);
      this.height = Math.max(200, rect.height);
      this.canvas.width = Math.floor(this.width * dpr);
      this.canvas.height = Math.floor(this.height * dpr);
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (this.offsetX === 0 && this.offsetY === 0) {
        this.resetView();
      }
    }

    resetView() {
      this.scale = 0.62;
      this.offsetX = this.width / 2;
      this.offsetY = this.height / 2;
      this._emitLod();
    }

    zoomBy(factor, cx, cy) {
      const px = cx !== undefined ? cx : this.width / 2;
      const py = cy !== undefined ? cy : this.height / 2;
      const wx = (px - this.offsetX) / this.scale;
      const wy = (py - this.offsetY) / this.scale;
      this.scale = Math.max(0.18, Math.min(6.5, this.scale * factor));
      this.offsetX = px - wx * this.scale;
      this.offsetY = py - wy * this.scale;
      this._emitLod();
    }

    _emitLod() {
      const mode = this.scale >= 1.15 ? "MICROSCOPE DNA" : "MACRO PARTICLES";
      if (mode !== this._lastLodLabel) {
        this._lastLodLabel = mode;
        if (this.onLodChange) this.onLodChange(mode);
      }
    }

    _bindEvents() {
      this.canvas.addEventListener("mousedown", (e) => {
        this.dragging = true;
        this.dragMoved = false;
        this.lastMouse = { x: e.clientX, y: e.clientY };
      });
      window.addEventListener("mousemove", (e) => {
        if (!this.dragging) return;
        const dx = e.clientX - this.lastMouse.x;
        const dy = e.clientY - this.lastMouse.y;
        if (Math.abs(dx) > 3 || Math.abs(dy) > 3) this.dragMoved = true;
        this.offsetX += dx;
        this.offsetY += dy;
        this.lastMouse = { x: e.clientX, y: e.clientY };
      });
      window.addEventListener("mouseup", (e) => {
        if (this.dragging && !this.dragMoved && e.target === this.canvas) {
          this._handleClick(e);
        }
        this.dragging = false;
      });
      this.canvas.addEventListener("wheel", (e) => {
        e.preventDefault();
        const rect = this.canvas.getBoundingClientRect();
        const factor = e.deltaY < 0 ? 1.15 : 0.87;
        this.zoomBy(factor, e.clientX - rect.left, e.clientY - rect.top);
      }, { passive: false });
      this.canvas.addEventListener("dblclick", (e) => {
        const rect = this.canvas.getBoundingClientRect();
        const wx = (e.clientX - rect.left - this.offsetX) / this.scale;
        const wy = (e.clientY - rect.top - this.offsetY) / this.scale;
        for (const f of this.folderPos.values()) {
          if (Math.hypot(wx - f.x, wy - f.y) <= f.r) {
            this.scale = 1.6;
            this.offsetX = this.width / 2 - f.x * this.scale;
            this.offsetY = this.height / 2 - f.y * this.scale;
            this._emitLod();
            break;
          }
        }
      });
    }

    _handleClick(e) {
      const rect = this.canvas.getBoundingClientRect();
      const wx = (e.clientX - rect.left - this.offsetX) / this.scale;
      const wy = (e.clientY - rect.top - this.offsetY) / this.scale;
      let bestId = null;
      let bestDist = 18 / Math.max(0.4, this.scale);
      for (const hit of this.entityScreenHits) {
        const d = Math.hypot(wx - hit.wx, wy - hit.wy);
        if (d <= bestDist) {
          bestDist = d;
          bestId = hit.id;
        }
      }
      if (bestId) {
        this.selectedEntityId = bestId;
        if (this.onSelectEntity) this.onSelectEntity(bestId);
      }
    }

    setData(frame) {
      this.frameData = frame;
      this._layoutFolders(frame.folders || []);
    }

    _layoutFolders(folders) {
      const byParent = new Map();
      const l1 = [];
      for (const f of folders) {
        if (!f.parent_id) l1.push(f);
        else {
          if (!byParent.has(f.parent_id)) byParent.set(f.parent_id, []);
          byParent.get(f.parent_id).push(f);
        }
      }
      const nextPos = new Map();
      const rootRing = Math.max(290, l1.length * 52);
      l1.forEach((f, idx) => {
        const ang = (Math.PI * 2 * idx) / Math.max(1, l1.length) - Math.PI / 2;
        nextPos.set(f.folder_id, {
          x: Math.cos(ang) * rootRing,
          y: Math.sin(ang) * rootRing,
          r: 132,
          data: f,
          angle: ang,
        });
      });

      const placeChildren = (parentId, depth) => {
        const pPos = nextPos.get(parentId);
        const children = byParent.get(parentId) || [];
        if (!pPos || !children.length) return;
        const orbit = Math.max(85, 210 - depth * 28);
        children.forEach((ch, idx) => {
          const spread = children.length === 1 ? 0 : (idx - (children.length - 1) / 2) * 0.72;
          const ang = pPos.angle + spread;
          nextPos.set(ch.folder_id, {
            x: pPos.x + Math.cos(ang) * orbit,
            y: pPos.y + Math.sin(ang) * orbit,
            r: Math.max(48, 128 - ch.level * 17),
            data: ch,
            angle: ang,
          });
          placeChildren(ch.folder_id, depth + 1);
        });
      };
      for (const f of l1) placeChildren(f.folder_id, 2);
      this.folderPos = nextPos;
    }

    render(timeMs) {
      const timeSec = timeMs * 0.001;
      const ctx = this.ctx;
      ctx.clearRect(0, 0, this.width, this.height);

      // Subtle background grid
      ctx.save();
      ctx.translate(this.offsetX, this.offsetY);
      ctx.scale(this.scale, this.scale);

      if (!this.frameData) {
        ctx.restore();
        return;
      }

      // 1. Topology edges & Pheromone Heatmap Overlay
      for (const node of this.folderPos.values()) {
        const f = node.data;
        if (f.parent_id && this.folderPos.has(f.parent_id)) {
          const p = this.folderPos.get(f.parent_id);
          ctx.beginPath();
          ctx.moveTo(p.x, p.y);
          ctx.lineTo(node.x, node.y);
          ctx.strokeStyle = this.showHeatmap && f.pheromone > 0
            ? `rgba(94, 234, 212, ${Math.min(0.65, 0.14 + f.pheromone / 110)})`
            : "rgba(148, 163, 184, 0.22)";
          ctx.lineWidth = this.showHeatmap && f.pheromone > 5 ? 2.4 : 1.3;
          ctx.stroke();
        }
        if (this.showHeatmap && (f.pheromone > 0 || f.file_count > 100)) {
          const intensity = Math.min(0.42, (f.pheromone / 180) + (f.file_count / 1800));
          const grad = ctx.createRadialGradient(node.x, node.y, node.r * 0.15, node.x, node.y, node.r * 1.45);
          grad.addColorStop(0, f.wasteland ? `rgba(212, 93, 255, ${intensity + 0.12})` : `rgba(94, 234, 212, ${intensity})`);
          grad.addColorStop(1, "rgba(0, 0, 0, 0)");
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(node.x, node.y, node.r * 1.45, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      // 2. Folder Planets (L1-L5)
      for (const node of this.folderPos.values()) {
        const f = node.data;
        const baseColor = BIOME_COLORS[f.biome] || "#38bdf8";
        const nearFull = f.file_count >= 420 || f.wasteland;
        ctx.beginPath();
        ctx.arc(node.x, node.y, node.r, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(12, 20, 36, 0.78)";
        ctx.fill();
        ctx.lineWidth = nearFull ? 3.2 : 1.8;
        ctx.strokeStyle = nearFull ? "#ff4d6d" : baseColor;
        ctx.stroke();

        // Capacity progress arc
        const ratio = Math.min(1, f.file_count / 500);
        if (ratio > 0) {
          ctx.beginPath();
          ctx.arc(node.x, node.y, node.r - 4, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * ratio);
          ctx.strokeStyle = ratio > 0.82 ? "#ff4d6d" : baseColor;
          ctx.lineWidth = 3;
          ctx.stroke();
        }

        // Folder label
        ctx.fillStyle = "#cbd5e1";
        ctx.font = `${Math.max(10, Math.round(11 / Math.sqrt(Math.max(0.35, this.scale))))}px system-ui`;
        ctx.textAlign = "center";
        const label = `L${f.level} ${f.biome} • ${f.file_count}/500 • P${String(f.pheromone).padStart(2, "0")}`;
        ctx.fillText(label, node.x, node.y - node.r - 8);
      }

      // 3. Entities with LOD (Macro Particles vs Microscope Procedural DNA)
      const entities = this.frameData.entities || [];
      const palette = this.frameData.species_palette || {};
      const microscope = this.scale >= 1.15;
      const hits = [];

      for (let i = 0; i < entities.length; i++) {
        const [eid, ext, fid, energy, isInert, sh, nx, ny] = entities[i];
        const fNode = this.folderPos.get(fid);
        if (!fNode) continue;
        const wx = fNode.x + (nx - 0.5) * fNode.r * 1.48;
        const wy = fNode.y + (ny - 0.5) * fNode.r * 1.48;

        if (ext === "cell") {
          hits.push({ id: eid, wx, wy });
          const sp = palette[sh];
          const morph = sp ? sp.morphology : null;
          if (microscope) {
            global.MorphologyRenderer.drawOrganismAnatomy(
              ctx, wx, wy, 9.5, morph, energy, timeSec, eid === this.selectedEntityId
            );
          } else {
            ctx.beginPath();
            ctx.arc(wx, wy, eid === this.selectedEntityId ? 6.5 : 3.8, 0, Math.PI * 2);
            ctx.fillStyle = morph ? morph.glow_color : "#34e89e";
            ctx.fill();
            if (eid === this.selectedEntityId) {
              ctx.strokeStyle = "#ffffff";
              ctx.lineWidth = 1.6;
              ctx.stroke();
            }
          }
        } else {
          if (microscope || ext === "virx" || ext === "food") {
            if (microscope) {
              hits.push({ id: eid, wx, wy });
              global.MorphologyRenderer.drawNonCellEntity(ctx, wx, wy, 4.4, ext, isInert, timeSec);
            } else {
              ctx.fillStyle = ext === "food" ? "#38bdf8" : "#f43f5e";
              ctx.fillRect(wx - 2, wy - 2, 4, 4);
            }
          }
        }
      }
      this.entityScreenHits = hits;
      ctx.restore();
    }
  }

  global.UniverseCanvas = UniverseCanvas;
})(window);
