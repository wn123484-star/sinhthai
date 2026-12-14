// Tab 2: Interactive Hierarchical Cladogram (Phylogenetic Tree), Comparison, Gene Bank & Fossils [ALIFE-V5-UI]
(function (global) {
  "use strict";

  function escHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function traitNameVi(key) {
    return global.GodEyeApi.getTraitInfo(key).name_vi || key;
  }

  function traitDescVi(key) {
    return global.GodEyeApi.getTraitInfo(key).desc_vi || "";
  }

  function formatTraitChips(traitsObj) {
    const entries = Object.entries(traitsObj || {}).filter(([, v]) => Number(v) > 0);
    if (!entries.length) return `<span class="muted">Chưa biểu hiện thuộc tính đột biến</span>`;
    return entries.map(([k, v]) =>
      `<span class="op-chip" title="${escHtml(traitDescVi(k))}">${escHtml(traitNameVi(k))} Lv.${v}</span>`
    ).join("");
  }

  class TabLineage {
    constructor() {
      this.treeCanvas = document.getElementById("lineage-canvas");
      this.speciesData = [];
      this.fossilsData = [];
      this.elitesData = [];
      this.liveCellsTotal = 0;
      this.liveSpeciesCount = 0;
      this.compareList = [];
      this.selectedGeneIds = new Set();

      // Interactive Cladogram viewport & node hit map
      this.scale = 1.0;
      this.ox = 36;
      this.oy = 26;
      this.dragging = false;
      this.dragMoved = false;
      this.lastMouse = { x: 0, y: 0 };
      this.layoutNodes = []; // [{x, y, r, sp, depth}]
      this.layoutEdges = []; // [{px, py, cx, cy, sp, alive}]
      this.hoveredHash = null;
      this.selectedHash = null;
      this._hasFittedOnce = false;

      this._bindControls();
      this._bindTreeInteractions();
    }

    _bindControls() {
      const search = document.getElementById("lineage-search");
      const filter = document.getElementById("lineage-filter");
      const treeMode = document.getElementById("lineage-tree-mode");
      if (search) search.addEventListener("input", () => { this.renderSpeciesList(); this._rebuildAndDrawTree(false); });
      if (filter) filter.addEventListener("change", () => this.renderSpeciesList());
      if (treeMode) treeMode.addEventListener("change", () => this._rebuildAndDrawTree(true));

      document.getElementById("btn-tree-zin")?.addEventListener("click", () => this._zoomTree(1.22));
      document.getElementById("btn-tree-zout")?.addEventListener("click", () => this._zoomTree(0.82));
      document.getElementById("btn-tree-fit")?.addEventListener("click", () => this._fitTreeToCanvas());

      const clearBtn = document.getElementById("btn-compare-clear");
      if (clearBtn) {
        clearBtn.addEventListener("click", () => {
          this.compareList = [];
          this.renderCompare();
        });
      }

      const resetSeedBtn = document.getElementById("btn-gb-reset-seed");
      if (resetSeedBtn) {
        resetSeedBtn.addEventListener("click", async () => {
          if (this.selectedGeneIds.size === 0) {
            global.GodEyeApi.showToast("Hãy tích chọn 1–4 nhánh trong Ngân hàng Gen trước!", true);
            return;
          }
          try {
            await global.GodEyeApi.sendCommand("RESET_UNIVERSE", {
              auto_backup: true,
              seed_mode: "gene_bank",
              gene_ids: Array.from(this.selectedGeneIds).slice(0, 4),
              seed_count: 24,
            });
            global.GodEyeApi.showToast("Đã gửi lệnh Reset & khởi chạy vũ trụ mới từ nhánh Gen đã chọn!");
          } catch (err) {
            global.GodEyeApi.showToast(err.message, true);
          }
        });
      }

      const injectSeedBtn = document.getElementById("btn-gb-inject-seed");
      if (injectSeedBtn) {
        injectSeedBtn.addEventListener("click", async () => {
          const ids = Array.from(this.selectedGeneIds);
          if (!ids.length) {
            global.GodEyeApi.showToast("Hãy tích chọn ít nhất 1 nhánh Gen để cấy!", true);
            return;
          }
          try {
            for (const gid of ids.slice(0, 4)) {
              await global.GodEyeApi.sendCommand("INJECT_LINEAGE", { gene_id: gid, count: 4 });
            }
            global.GodEyeApi.showToast(`Đã gửi lệnh cấy ${Math.min(4, ids.length)} nhánh vào vũ trụ hiện tại!`);
          } catch (err) {
            global.GodEyeApi.showToast(err.message, true);
          }
        });
      }

      const reviveTop = document.getElementById("btn-revive-top-elite");
      if (reviveTop) {
        reviveTop.onclick = async () => {
          try {
            await global.GodEyeApi.sendCommand("REVIVE_BEST_ELITE", { role: "any", count: 4 });
            global.GodEyeApi.showToast("Đã gửi lệnh Hồi sinh giống ưu tú điểm cao nhất!");
          } catch (err) {
            global.GodEyeApi.showToast(err.message, true);
          }
        };
      }

      const impBtn = document.getElementById("btn-gb-import");
      const impFile = document.getElementById("file-gb-import");
      if (impBtn && impFile) {
        impBtn.onclick = () => impFile.click();
        impFile.onchange = async () => {
          const f = impFile.files[0];
          if (!f) return;
          try {
            const parsed = JSON.parse(await f.text());
            await global.GodEyeApi.saveGene(parsed);
            global.GodEyeApi.showToast(`Đã nhập mẫu Gen "${parsed.custom_name || "Imported"}"!`);
            this.refreshGeneBank();
          } catch (err) {
            global.GodEyeApi.showToast(`Lỗi nhập Gen: ${err.message}`, true);
          } finally {
            impFile.value = "";
          }
        };
      }
    }

    _bindTreeInteractions() {
      const c = this.treeCanvas;
      if (!c) return;
      c.addEventListener("mousedown", (e) => {
        this.dragging = true;
        this.dragMoved = false;
        this.lastMouse = { x: e.clientX, y: e.clientY };
      });
      window.addEventListener("mousemove", (e) => {
        if (this.dragging) {
          const dx = e.clientX - this.lastMouse.x;
          const dy = e.clientY - this.lastMouse.y;
          if (Math.abs(dx) > 3 || Math.abs(dy) > 3) this.dragMoved = true;
          this.ox += dx;
          this.oy += dy;
          this.lastMouse = { x: e.clientX, y: e.clientY };
          this._renderTreeCanvas();
        } else if (e.target === c) {
          const hit = this._hitTestNode(e.clientX, e.clientY);
          const nextHash = hit ? hit.sp.species_hash : null;
          if (nextHash !== this.hoveredHash) {
            this.hoveredHash = nextHash;
            c.style.cursor = hit ? "pointer" : "grab";
            this._renderTreeCanvas();
            if (!this.selectedHash && hit) this._renderDossier(hit.sp);
          }
        }
      });
      window.addEventListener("mouseup", (e) => {
        if (this.dragging && !this.dragMoved && e.target === c) {
          const hit = this._hitTestNode(e.clientX, e.clientY);
          if (hit) {
            this.selectedHash = hit.sp.species_hash;
            this._renderDossier(hit.sp);
            this._renderTreeCanvas();
          }
        }
        this.dragging = false;
      });
      c.addEventListener("wheel", (e) => {
        e.preventDefault();
        const rect = c.getBoundingClientRect();
        this._zoomTree(e.deltaY < 0 ? 1.15 : 0.87, e.clientX - rect.left, e.clientY - rect.top);
      }, { passive: false });
    }

    _zoomTree(factor, cx, cy) {
      if (!this.treeCanvas) return;
      const rect = this.treeCanvas.getBoundingClientRect();
      const px = cx !== undefined ? cx : rect.width / 2;
      const py = cy !== undefined ? cy : rect.height / 2;
      const wx = (px - this.ox) / this.scale;
      const wy = (py - this.oy) / this.scale;
      this.scale = Math.max(0.28, Math.min(2.8, this.scale * factor));
      this.ox = px - wx * this.scale;
      this.oy = py - wy * this.scale;
      this._renderTreeCanvas();
    }

    _fitTreeToCanvas() {
      if (!this.treeCanvas || !this.layoutNodes.length) return;
      const rect = this.treeCanvas.getBoundingClientRect();
      const cw = Math.max(320, rect.width || 700);
      const ch = Math.max(340, rect.height || 430);
      let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
      for (const n of this.layoutNodes) {
        minX = Math.min(minX, n.x - 24);
        maxX = Math.max(maxX, n.x + 210);
        minY = Math.min(minY, n.y - 24);
        maxY = Math.max(maxY, n.y + 24);
      }
      const bw = Math.max(120, maxX - minX);
      const bh = Math.max(120, maxY - minY);
      this.scale = Math.max(0.35, Math.min(1.25, Math.min((cw - 32) / bw, (ch - 32) / bh)));
      this.ox = (cw - bw * this.scale) / 2 - minX * this.scale;
      this.oy = (ch - bh * this.scale) / 2 - minY * this.scale;
      this._renderTreeCanvas();
    }

    _hitTestNode(clientX, clientY) {
      if (!this.treeCanvas) return null;
      const rect = this.treeCanvas.getBoundingClientRect();
      const wx = (clientX - rect.left - this.ox) / this.scale;
      const wy = (clientY - rect.top - this.oy) / this.scale;
      let best = null;
      let bestD = 22 / Math.max(0.45, this.scale);
      for (const n of this.layoutNodes) {
        const d = Math.hypot(wx - n.x, wy - n.y);
        if (d <= Math.max(bestD, n.r + 8)) {
          bestD = d;
          best = n;
        }
      }
      return best;
    }

    async refresh() {
      try {
        await global.GodEyeApi.loadTraitsCatalog();
        const [tree, gb] = await Promise.all([
          global.GodEyeApi.getLineageTree(),
          global.GodEyeApi.getGeneBank(),
        ]);
        this.speciesData = tree.species || [];
        this.fossilsData = tree.fossils || [];
        this.elitesData = tree.elites || [];
        this.liveCellsTotal = Number(tree.live_cells_total ?? 0);
        this.liveSpeciesCount = Number(tree.live_species_count ?? 0);

        const sumEl = document.getElementById("lineage-live-summary");
        if (sumEl) {
          const histTotal = this.speciesData.length;
          sumEl.innerHTML = `Đồng bộ thời gian thực: <strong>${this.liveSpeciesCount} loài đang sống</strong> • <strong>${this.liveCellsTotal.toLocaleString("vi-VN")} cá thể sống</strong> (đang nạp ${histTotal} nút phát sinh &amp; tổ tiên)`;
        }

        this._rebuildAndDrawTree(!this._hasFittedOnce);
        this._hasFittedOnce = true;
        this.renderSpeciesList();
        this.renderCompare();
        this._renderGeneBank(gb.items || []);
        this._renderElites();
        this._renderFossils();

        if (this.selectedHash) {
          const found = this.speciesData.find((s) => s.species_hash === this.selectedHash);
          if (found) this._renderDossier(found);
        } else if (this.speciesData.length) {
          const topAlive = this.speciesData.find((s) => (s.population || 0) > 0) || this.speciesData[0];
          this._renderDossier(topAlive);
        }
      } catch (err) {
        global.GodEyeApi.showToast(`Lỗi tải phả hệ: ${err.message}`, true);
      }
    }

    async refreshGeneBank() {
      try {
        const gb = await global.GodEyeApi.getGeneBank();
        this._renderGeneBank(gb.items || []);
      } catch (_) { /* ignore */ }
    }

    _selectTreeNodes() {
      const mode = document.getElementById("lineage-tree-mode")?.value || "living_ancestors";
      const q = (document.getElementById("lineage-search")?.value || "").toLowerCase().trim();
      const byHash = new Map(this.speciesData.map((s) => [s.species_hash, s]));

      let pool = [];
      if (mode === "living_only") {
        pool = this.speciesData.filter((s) => (s.population || 0) > 0);
      } else if (mode === "living_ancestors") {
        const keep = new Set();
        for (const s of this.speciesData) {
          if ((s.population || 0) > 0) {
            keep.add(s.species_hash);
            let p = s.parent_species_hash;
            let hops = 0;
            while (p && byHash.has(p) && !keep.has(p) && hops < 8) {
              keep.add(p);
              p = byHash.get(p).parent_species_hash;
              hops += 1;
            }
          }
        }
        pool = this.speciesData.filter((s) => keep.has(s.species_hash));
        if (!pool.length) pool = this.speciesData.slice(0, 60);
      } else {
        pool = this.speciesData.slice(0, 140);
      }

      if (q) {
        const keepQ = new Set();
        for (const s of pool) {
          const traitStr = Object.keys(s.traits || {}).map((k) => `${k} ${traitNameVi(k)}`).join(" ");
          const hay = `${s.name} ${s.species_hash} ${s.evo_tag || ""} ${traitStr}`.toLowerCase();
          if (hay.includes(q)) {
            keepQ.add(s.species_hash);
            let p = s.parent_species_hash;
            let hops = 0;
            while (p && byHash.has(p) && hops < 6) {
              keepQ.add(p);
              p = byHash.get(p).parent_species_hash;
              hops += 1;
            }
          }
        }
        pool = pool.filter((s) => keepQ.has(s.species_hash));
      }
      return pool;
    }

    _rebuildAndDrawTree(autoFit) {
      const pool = this._selectTreeNodes();
      const byHash = new Map(pool.map((s) => [s.species_hash, s]));
      const children = new Map();
      const roots = [];

      for (const s of pool) {
        const p = s.parent_species_hash;
        if (p && p !== s.species_hash && byHash.has(p)) {
          if (!children.has(p)) children.set(p, []);
          children.get(p).push(s);
        } else {
          roots.push(s);
        }
      }

      const guildOrder = { herbivore: 0, predator: 1, scavenger: 2, waste_eater: 3 };
      const sortFn = (a, b) => {
        const ga = guildOrder[a.guild || a.diet_role] ?? 9;
        const gb = guildOrder[b.guild || b.diet_role] ?? 9;
        if (ga !== gb) return ga - gb;
        if ((b.population || 0) !== (a.population || 0)) return (b.population || 0) - (a.population || 0);
        return (a.first_tick || 0) - (b.first_tick || 0);
      };
      roots.sort(sortFn);
      for (const list of children.values()) list.sort(sortFn);

      // DFS Leaf-Order Cladogram layout (zero overlap, clean branch spacing)
      const colStep = 220;
      const rowStep = 40;
      let nextLeafRow = 0;
      const nodeMap = new Map();
      const visited = new Set();

      const placeSubtree = (sp, depth) => {
        if (visited.has(sp.species_hash)) return nodeMap.get(sp.species_hash)?.y ?? 0;
        visited.add(sp.species_hash);
        const kids = (children.get(sp.species_hash) || []).filter((k) => !visited.has(k.species_hash));
        let y;
        if (!kids.length) {
          y = 32 + nextLeafRow * rowStep;
          nextLeafRow += 1;
        } else {
          const ys = kids.map((k) => placeSubtree(k, depth + 1));
          y = (Math.min(...ys) + Math.max(...ys)) / 2;
        }
        const pop = Number(sp.population || 0);
        const r = pop > 0 ? Math.max(8, Math.min(18, 7 + Math.sqrt(pop) * 1.1)) : 6;
        const node = { x: 48 + depth * colStep, y, r, sp, depth };
        nodeMap.set(sp.species_hash, node);
        return y;
      };

      for (const r of roots) {
        placeSubtree(r, 0);
        nextLeafRow += 0.35; // gentle clade separation between distinct roots
      }

      this.layoutNodes = Array.from(nodeMap.values());
      this.layoutEdges = [];
      for (const n of this.layoutNodes) {
        const pHash = n.sp.parent_species_hash;
        if (pHash && nodeMap.has(pHash)) {
          const p = nodeMap.get(pHash);
          this.layoutEdges.push({
            px: p.x, py: p.y, cx: n.x, cy: n.y,
            sp: n.sp,
            alive: (n.sp.population || 0) > 0,
          });
        }
      }
      if (autoFit) this._fitTreeToCanvas();
      else this._renderTreeCanvas();
    }

    _renderTreeCanvas() {
      const c = this.treeCanvas;
      if (!c) return;
      const rect = c.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = Math.max(320, rect.width || 700);
      const h = Math.max(340, rect.height || 430);
      if (c.width !== Math.floor(w * dpr) || c.height !== Math.floor(h * dpr)) {
        c.width = Math.floor(w * dpr);
        c.height = Math.floor(h * dpr);
      }
      const ctx = c.getContext("2d");
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const pal = global.GodEyeTheme.palette();
      ctx.fillStyle = pal.chartBg;
      ctx.fillRect(0, 0, w, h);

      if (!this.layoutNodes.length) {
        ctx.fillStyle = pal.chartText;
        ctx.font = "13px system-ui";
        ctx.fillText("Chưa có dữ liệu nhánh phát sinh khớp bộ lọc hiện tại.", 24, 48);
        return;
      }

      // Compute ancestor chain for highlighted node
      const focusHash = this.hoveredHash || this.selectedHash;
      const byHash = new Map(this.layoutNodes.map((n) => [n.sp.species_hash, n.sp]));
      const chain = new Set();
      let cur = focusHash;
      let guard = 0;
      while (cur && byHash.has(cur) && guard < 12) {
        chain.add(cur);
        cur = byHash.get(cur).parent_species_hash;
        guard += 1;
      }

      ctx.save();
      ctx.translate(this.ox, this.oy);
      ctx.scale(this.scale, this.scale);

      // Subtle vertical generation-depth column guides
      const maxDepth = Math.max(0, ...this.layoutNodes.map((n) => n.depth));
      ctx.strokeStyle = pal.chartGrid;
      ctx.lineWidth = 1 / this.scale;
      ctx.font = "10px system-ui";
      ctx.fillStyle = pal.chartText;
      for (let d = 0; d <= maxDepth; d++) {
        const gx = 48 + d * 220;
        ctx.save();
        ctx.setLineDash([4, 6]);
        ctx.globalAlpha = 0.35;
        ctx.beginPath();
        ctx.moveTo(gx, -400);
        ctx.lineTo(gx, 4000);
        ctx.stroke();
        ctx.restore();
        ctx.globalAlpha = 0.65;
        ctx.fillText(d === 0 ? "Gốc phả hệ" : `Nhánh cấp ${d}`, gx - 24, 14);
      }
      ctx.globalAlpha = 1.0;

      // Draw Cladogram Branches + inline mutation diff badges
      for (const e of this.layoutEdges) {
        const role = e.sp.guild || e.sp.diet_role || "herbivore";
        const col = global.GodEyeApi.ROLE_COLOR[role] || "#38bdf8";
        const inChain = chain.has(e.sp.species_hash);
        const midX = e.px + (e.cx - e.px) * 0.52;
        ctx.save();
        ctx.strokeStyle = col;
        ctx.lineWidth = inChain ? 3.2 : (e.alive ? 2.1 : 1.2);
        ctx.globalAlpha = inChain ? 1.0 : (e.alive ? 0.78 : 0.30);
        if (!e.alive) ctx.setLineDash([5, 4]);
        ctx.beginPath();
        ctx.moveTo(e.px, e.py);
        ctx.bezierCurveTo(midX, e.py, midX, e.cy, e.cx, e.cy);
        ctx.stroke();
        ctx.restore();

        // Inline +trait mutation pill along branch
        const newTr = e.sp.new_traits || [];
        if (newTr.length && this.scale >= 0.52) {
          const badgeTxt = `+${traitNameVi(newTr[0]).replace(/^[^\w\u00C0-\u1EF9]+/, "").slice(0, 14)}${newTr.length > 1 ? ` +${newTr.length - 1}` : ""}`;
          const bx = e.px + (e.cx - e.px) * 0.54;
          const by = e.cy - 6;
          ctx.save();
          ctx.font = "9px system-ui";
          const tw = ctx.measureText(badgeTxt).width + 8;
          ctx.fillStyle = pal.chartBg;
          ctx.globalAlpha = 0.9;
          ctx.fillRect(bx - tw / 2, by - 9, tw, 12);
          ctx.strokeStyle = col;
          ctx.lineWidth = 0.9;
          ctx.strokeRect(bx - tw / 2, by - 9, tw, 12);
          ctx.fillStyle = col;
          ctx.fillText(badgeTxt, bx - tw / 2 + 4, by);
          ctx.restore();
        }
      }

      // Draw Clade Nodes + crisp non-overlapping labels
      for (const n of this.layoutNodes) {
        const sp = n.sp;
        const pop = Number(sp.population || 0);
        const alive = pop > 0;
        const role = sp.guild || sp.diet_role || "herbivore";
        const col = global.GodEyeApi.ROLE_COLOR[role] || (sp.morphology?.glow_color || "#34d399");
        const isFocus = sp.species_hash === this.selectedHash || sp.species_hash === this.hoveredHash;

        // Outer halo for living clades or selected clade
        if (alive || isFocus) {
          ctx.beginPath();
          ctx.arc(n.x, n.y, n.r + (isFocus ? 7 : 4.5), 0, Math.PI * 2);
          ctx.fillStyle = col;
          ctx.globalAlpha = isFocus ? 0.34 : 0.16;
          ctx.fill();
          ctx.globalAlpha = 1.0;
        }

        // Core node
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
        ctx.fillStyle = alive ? col : pal.chartBg;
        ctx.globalAlpha = alive ? 0.95 : 0.72;
        ctx.fill();
        ctx.lineWidth = isFocus ? 2.6 : 1.6;
        ctx.strokeStyle = isFocus ? "#ffffff" : col;
        ctx.stroke();
        ctx.globalAlpha = 1.0;

        // Population number inside large living circles
        if (alive && n.r >= 10) {
          ctx.fillStyle = "#06111c";
          ctx.font = "bold 9px system-ui";
          const pStr = String(pop);
          ctx.fillText(pStr, n.x - ctx.measureText(pStr).width / 2, n.y + 3);
        }

        // Clade label
        const lbl = alive
          ? `${sp.name} (${pop} • IQ ${sp.iq ?? 0})`
          : `${sp.name} [Tuyệt chủng • Đỉnh ${sp.peak_population || 0}]`;
        ctx.fillStyle = alive ? pal.chartText : pal.chartText;
        ctx.globalAlpha = alive || isFocus ? 0.98 : 0.48;
        ctx.font = alive || isFocus ? "600 11px system-ui" : "10px system-ui";
        ctx.fillText(lbl, n.x + n.r + 7, n.y + 4);
        ctx.globalAlpha = 1.0;
      }

      ctx.restore();
    }

    _renderDossier(sp) {
      const box = document.getElementById("lineage-dossier");
      if (!box || !sp) return;
      const alive = (sp.population || 0) > 0;
      const roleVi = global.GodEyeApi.ROLE_VI[sp.guild || sp.diet_role] || sp.diet_role || "Ăn cỏ";
      const newTr = (sp.new_traits || []).map((k) => `<span class="trait-chip-active" title="${escHtml(traitDescVi(k))}">+${escHtml(traitNameVi(k))}</span>`).join(" ");
      const dna = sp.dna || {};
      box.innerHTML = `
        <div class="dossier-main">
          <div class="insp-svg-box" style="width:62px;height:62px">${sp.svg || "🧬"}</div>
          <div>
            <div>
              <strong>${escHtml(sp.name)}</strong>
              <span class="op-chip">${escHtml(sp.evo_tag || "BASE")}</span>
              <span class="pill-ok" style="margin-left:4px;${alive ? "" : "background:rgba(244,63,94,0.16);color:#fb7185"}">${alive ? `🟢 Đang sống (${sp.population} cá thể)` : `🦴 Tuyệt chủng (Đỉnh ${sp.peak_population || 0})`}</span>
            </div>
            <div class="muted" style="font-size:11px;margin-top:2px">
              Bậc: <b>${escHtml(roleVi)}</b> • 🧠 IQ: <b>${sp.iq ?? 0}</b> • Thế hệ TB/Max: <b>${sp.avg_gen ?? 0} / ${sp.max_gen ?? 0}</b> • Thị giác: <b>${dna.vision ?? 0}</b> • AP: <b>${dna.max_ap ?? 1}</b> • Hiệu suất: <b>${dna.efficiency_pct ?? 50}%</b> • Điểm ưu tú: <b>${sp.fitness_score ?? 0}</b>
            </div>
            <div class="dossier-metrics">
              ${newTr ? `<span class="muted" style="font-size:11px">Đột biến tách nhánh:</span> ${newTr}` : ""}
              ${formatTraitChips(sp.traits)}
            </div>
          </div>
        </div>
        <div class="toolbar">
          <button id="btn-dos-distill" class="btn-ctl primary">🧬 Chắt lọc lưu Gen</button>
          <button id="btn-dos-compare" class="btn-ctl">⚖️ Đưa vào So sánh</button>
        </div>
      `;
      document.getElementById("btn-dos-distill")?.addEventListener("click", async () => {
        try {
          await global.GodEyeApi.saveGene({ species_hash: sp.species_hash, custom_name: sp.name });
          global.GodEyeApi.showToast(`Đã chắt lọc loài "${sp.name}" vào Ngân hàng Gen!`);
          this.refreshGeneBank();
        } catch (err) {
          global.GodEyeApi.showToast(err.message, true);
        }
      });
      document.getElementById("btn-dos-compare")?.addEventListener("click", () => {
        if (!this.compareList.find((x) => x.species_hash === sp.species_hash)) {
          if (this.compareList.length >= 2) this.compareList.shift();
          this.compareList.push(sp);
          this.renderCompare();
        }
      });
    }

    renderSpeciesList() {
      const grid = document.getElementById("lineage-species-grid");
      if (!grid) return;
      const q = (document.getElementById("lineage-search")?.value || "").toLowerCase().trim();
      const mode = document.getElementById("lineage-filter")?.value || "alive";

      const filtered = this.speciesData.filter((s) => {
        if (mode === "alive" && (s.population || 0) <= 0) return false;
        if (mode === "extinct" && (s.population || 0) > 0) return false;
        if (q) {
          const traitStr = Object.keys(s.traits || {}).map((k) => `${k} ${traitNameVi(k)}`).join(" ");
          if (!(`${s.name} ${s.species_hash} ${s.evo_tag || ""} ${traitStr}`.toLowerCase().includes(q))) return false;
        }
        return true;
      });

      grid.innerHTML = "";
      if (!filtered.length) {
        grid.innerHTML = `<p class="muted">Không có loài nào phù hợp bộ lọc hiện tại.</p>`;
        return;
      }
      for (const sp of filtered.slice(0, 64)) {
        const alive = (sp.population || 0) > 0;
        const card = document.createElement("div");
        card.className = `sp-card ${alive ? "alive-card" : "extinct-card"}`;
        const roleVi = global.GodEyeApi.ROLE_VI[sp.guild || sp.diet_role] || sp.diet_role;
        const trKeys = Object.keys(sp.traits || {});
        const trPreview = trKeys.slice(0, 3).map((k) => `<span class="op-chip" title="${escHtml(traitDescVi(k))}">${escHtml(traitNameVi(k))}</span>`).join("");
        card.innerHTML = `
          <div class="sp-head">
            <div style="width:48px;height:48px;flex-shrink:0">${sp.svg || ""}</div>
            <div>
              <strong>${escHtml(sp.name)}</strong> <span class="op-chip">${escHtml(sp.evo_tag || "BASE")}</span>
              <div class="muted">${escHtml(roleVi)} • Sống: <b>${sp.population}</b> (Đỉnh ${sp.peak_population}) • 🧠 IQ <b>${sp.iq ?? 0}</b></div>
              <div class="muted">Thế hệ Max ${sp.max_gen ?? 0} • Điểm <b>${sp.fitness_score ?? 0}</b> • Tick ${sp.first_tick} → ${sp.last_seen_tick}</div>
            </div>
          </div>
          ${trPreview ? `<div class="chip-row">${trPreview}${trKeys.length > 3 ? `<span class="op-chip">+${trKeys.length - 3}</span>` : ""}</div>` : ""}
          <div class="toolbar">
            <button class="btn-mini btn-focus">🔍 Định vị</button>
            <button class="btn-mini btn-distill">🧬 Chắt lọc</button>
            <button class="btn-mini btn-cmp">⚖️ So sánh</button>
          </div>
        `;
        card.querySelector(".btn-focus").onclick = (ev) => {
          ev.stopPropagation();
          this.selectedHash = sp.species_hash;
          this._renderDossier(sp);
          this._renderTreeCanvas();
        };
        card.querySelector(".btn-distill").onclick = async (ev) => {
          ev.stopPropagation();
          try {
            await global.GodEyeApi.saveGene({ species_hash: sp.species_hash, custom_name: sp.name });
            global.GodEyeApi.showToast(`Đã chắt lọc loài "${sp.name}" vào Ngân hàng Gen!`);
            this.refreshGeneBank();
          } catch (err) {
            global.GodEyeApi.showToast(err.message, true);
          }
        };
        card.querySelector(".btn-cmp").onclick = (ev) => {
          ev.stopPropagation();
          if (!this.compareList.find((x) => x.species_hash === sp.species_hash)) {
            if (this.compareList.length >= 2) this.compareList.shift();
            this.compareList.push(sp);
            this.renderCompare();
          }
        };
        grid.appendChild(card);
      }
    }

    renderCompare() {
      const box = document.getElementById("compare-body");
      if (!box) return;
      if (this.compareList.length < 2) {
        box.innerHTML = `<p class="muted">Đã chọn ${this.compareList.length}/2 loài. Nhấn nút "⚖️ So sánh" ở 2 loài bất kỳ để đối chiếu DNA, chỉ số IQ và tổ hợp thuộc tính.</p>`;
        return;
      }
      const [a, b] = this.compareList;
      const renderSide = (sp) => {
        const d = sp.dna || {};
        return `
          <div class="sp-card">
            <div class="sp-head">
              <div style="width:48px;height:48px;flex-shrink:0">${sp.svg || ""}</div>
              <div>
                <strong>${escHtml(sp.name)}</strong>
                <div class="muted">${escHtml(global.GodEyeApi.ROLE_VI[sp.guild || sp.diet_role] || sp.diet_role)} • Sống: <b>${sp.population || 0}</b></div>
              </div>
            </div>
            <div>🧠 IQ: <b>${sp.iq ?? 0}</b> • Thị giác: <b>${d.vision ?? 0}</b> • Max AP: <b>${d.max_ap ?? 1}</b></div>
            <div>Hiệu suất: <b>${d.efficiency_pct ?? 50}%</b> • Độc tố: <b>${d.toxic_hash ? "Có" : "Không"}</b> • Điểm: <b>${sp.fitness_score ?? 0}</b></div>
            <div>Tiêu hóa: <code>${escHtml((d.digest || []).join(", "))}</code></div>
            <div class="chip-row">${formatTraitChips(sp.traits || d.traits)}</div>
            <div>Bản năng: <code>${escHtml((d.brain || []).join(" → "))}</code></div>
          </div>
        `;
      };
      box.innerHTML = `<div class="kv-grid">${renderSide(a)}${renderSide(b)}</div>`;
    }

    _renderGeneBank(items) {
      const list = document.getElementById("gene-bank-list");
      if (!list) return;
      if (!items.length) {
        list.innerHTML = `<p class="muted">Ngân hàng Gen chưa có mẫu nào. Soi sinh vật trên Vũ trụ hoặc chọn loài bên trên để Chắt lọc lưu Gen!</p>`;
        return;
      }
      list.innerHTML = "";
      for (const g of items) {
        const row = document.createElement("div");
        row.className = "gb-item";
        const checked = this.selectedGeneIds.has(g.gene_id) ? "checked" : "";
        row.innerHTML = `
          <label class="sp-head" style="cursor:pointer">
            <input type="checkbox" class="chk-gb" ${checked} />
            <div style="width:42px;height:42px">${g.svg_preview || ""}</div>
            <div>
              <strong>${escHtml(g.custom_name)}</strong>
              <div class="muted">${escHtml(global.GodEyeApi.ROLE_VI[g.trophic_role] || g.trophic_role)} • Tick ${g.source_tick} • ${escHtml((g.dna?.brain || []).slice(0, 4).join(" → "))}</div>
            </div>
          </label>
          <div class="toolbar">
            <button class="btn-mini btn-exp">📤 Xuất</button>
            <button class="btn-mini btn-del">🗑️</button>
          </div>
        `;
        row.querySelector(".chk-gb").onchange = (ev) => {
          if (ev.target.checked) this.selectedGeneIds.add(g.gene_id);
          else this.selectedGeneIds.delete(g.gene_id);
        };
        row.querySelector(".btn-exp").onclick = async () => {
          const data = await global.GodEyeApi.exportGene(g.gene_id);
          const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
          const a = document.createElement("a");
          a.href = URL.createObjectURL(blob);
          a.download = `${g.gene_id}.json`;
          a.click();
        };
        row.querySelector(".btn-del").onclick = async () => {
          await global.GodEyeApi.deleteGene(g.gene_id);
          this.selectedGeneIds.delete(g.gene_id);
          this.refreshGeneBank();
        };
        list.appendChild(row);
      }
    }

    _renderElites() {
      const grid = document.getElementById("elites-grid");
      if (!grid) return;
      if (!this.elitesData.length) {
        grid.innerHTML = `<p class="muted">Chưa có giống ưu tú hóa thạch nào được xếp hạng — hệ thống tự ghi nhận khi loài có điểm ưu tú cao tuyệt chủng.</p>`;
        return;
      }
      grid.innerHTML = this.elitesData.slice(0, 24).map((el, i) => `
        <div class="fossil-card">
          <div class="sp-head">
            <div style="width:46px;height:46px">${el.svg_markup || ""}</div>
            <div>
              <strong>#${i + 1} ${escHtml(el.species_name)}</strong> <span class="op-chip">${escHtml(el.evo_tag || "")}</span>
              <div class="muted">Điểm ưu tú: <b>${el.fitness_score}</b> • Vai trò: ${escHtml(global.GodEyeApi.ROLE_VI[el.diet_role] || el.diet_role)}</div>
              <div class="muted">Sống ${el.lifespan_ticks} ticks • Đỉnh ${el.peak_population} • Đã hồi sinh: ${el.revival_count} lần</div>
            </div>
          </div>
        </div>
      `).join("");
    }

    _renderFossils() {
      const grid = document.getElementById("fossils-grid");
      if (!grid) return;
      if (!this.fossilsData.length) {
        grid.innerHTML = `<p class="muted">Chưa có mẫu hóa thạch nào — hệ sinh thái đang bảo tồn các loài rất tốt!</p>`;
        return;
      }
      grid.innerHTML = this.fossilsData.slice(0, 40).map((f) => `
        <div class="fossil-card">
          <div class="sp-head">
            <div style="width:48px;height:48px">${f.svg_markup || ""}</div>
            <div>
              <strong>${escHtml(f.species_name)}</strong>
              <div class="muted">Tồn tại: Tick ${f.first_tick} → ${f.extinct_tick}</div>
              <div class="muted">Đỉnh: ${f.peak_population} • Nguyên nhân: ${escHtml(f.extinction_cause)}</div>
            </div>
          </div>
        </div>
      `).join("");
    }
  }

  global.TabLineage = TabLineage;
})(window);
