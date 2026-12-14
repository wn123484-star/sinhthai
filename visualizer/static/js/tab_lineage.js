// Tab 2: Zero-Jump Unlimited-Depth Vertical Cladogram, Radiant Living Halos, Fullscreen Studio & Clade Inspector [ALIFE-V7-PHYLO]
(function (global) {
  "use strict";

  function escHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function traitInfo(key) {
    return global.GodEyeApi.getTraitInfo(key);
  }

  function traitNameVi(key) {
    return traitInfo(key).name_vi || key;
  }

  function traitDescVi(key) {
    return traitInfo(key).desc_vi || "";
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
      this.minimapCanvas = document.getElementById("lineage-minimap");
      this.treeCard = document.getElementById("lineage-tree-card");
      this.detailDrawer = document.getElementById("tree-detail-drawer");
      this.detailBody = document.getElementById("tree-detail-body");

      this.speciesData = [];
      this.speciesByHash = new Map();
      this.fossilsData = [];
      this.elitesData = [];
      this.liveCellsTotal = 0;
      this.liveSpeciesCount = 0;
      this.totalRecordedSpecies = 0;
      this.maxTreeDepth = 0;
      this.compareList = [];
      this.selectedGeneIds = new Set();

      // Zero-Jump Stable Cladogram State
      this.scale = 1.0;
      this.ox = 90;
      this.oy = 30;
      this.dragging = false;
      this.dragMoved = false;
      this.lastMouse = { x: 0, y: 0 };
      this.layoutNodes = []; // [{x, y, r, sp, depth, rawDepth}]
      this.layoutEdges = []; // [{px, py, cx, cy, sp, alive, skipped}]
      this.hoveredHash = null;
      this.selectedHash = null;
      this._hasFittedOnce = false;
      this._lastTopoKey = "";
      this._haloPhase = 0;
      this._lastHaloDraw = 0;
      this._isFullscreen = false;

      this._bindControls();
      this._bindTreeInteractions();
    }

    _bindControls() {
      const prefs = global.GodEyeApi.loadUiPrefs();
      const search = document.getElementById("lineage-search");
      const filter = document.getElementById("lineage-filter");
      const treeMode = document.getElementById("lineage-tree-mode");
      const guildFilter = document.getElementById("lineage-guild-filter");
      const compactChk = document.getElementById("chk-tree-compact");

      if (treeMode && prefs.lineageTreeMode) treeMode.value = prefs.lineageTreeMode;
      if (filter && prefs.lineageFilter) filter.value = prefs.lineageFilter;
      if (guildFilter && prefs.lineageGuild) guildFilter.value = prefs.lineageGuild;
      if (compactChk && typeof prefs.lineageCompact === "boolean") compactChk.checked = prefs.lineageCompact;

      if (search) search.addEventListener("input", () => { this.renderSpeciesList(); this._rebuildAndDrawTree(false, true); });
      if (filter) {
        filter.addEventListener("change", () => {
          global.GodEyeApi.saveUiPref("lineageFilter", filter.value);
          this.renderSpeciesList();
        });
      }
      if (treeMode) {
        treeMode.addEventListener("change", () => {
          global.GodEyeApi.saveUiPref("lineageTreeMode", treeMode.value);
          this._rebuildAndDrawTree(true, true);
        });
      }
      if (guildFilter) {
        guildFilter.addEventListener("change", () => {
          global.GodEyeApi.saveUiPref("lineageGuild", guildFilter.value);
          this._rebuildAndDrawTree(true, true);
        });
      }
      if (compactChk) {
        compactChk.addEventListener("change", () => {
          global.GodEyeApi.saveUiPref("lineageCompact", compactChk.checked);
          this._rebuildAndDrawTree(true, true);
        });
      }

      document.getElementById("btn-tree-zin")?.addEventListener("click", () => this._zoomTree(1.24));
      document.getElementById("btn-tree-zout")?.addEventListener("click", () => this._zoomTree(0.80));
      document.getElementById("btn-tree-fit")?.addEventListener("click", () => this._fitTreeToCanvas(false));
      document.getElementById("btn-tree-focus-alive")?.addEventListener("click", () => this._fitTreeToCanvas(true));
      document.getElementById("btn-tree-fullscreen")?.addEventListener("click", () => this._setFullscreen(!this._isFullscreen));
      document.getElementById("btn-tree-exit-fs")?.addEventListener("click", () => this._setFullscreen(false));
      document.getElementById("btn-close-tree-drawer")?.addEventListener("click", () => {
        this.detailDrawer?.classList.add("hidden");
      });
      window.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && this._isFullscreen) this._setFullscreen(false);
      });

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

    _setFullscreen(enable) {
      this._isFullscreen = Boolean(enable);
      if (this.treeCard) this.treeCard.classList.toggle("is-fullscreen", this._isFullscreen);
      const exitBtn = document.getElementById("btn-tree-exit-fs");
      if (exitBtn) exitBtn.classList.toggle("hidden", !this._isFullscreen);
      const fsBtn = document.getElementById("btn-tree-fullscreen");
      if (fsBtn) fsBtn.textContent = this._isFullscreen ? "🗗 Thu nhỏ" : "⛶ Toàn màn hình";
      setTimeout(() => this._fitTreeToCanvas(false), 60);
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
            this._openDetailDrawer(hit.sp);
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

      if (this.minimapCanvas) {
        this.minimapCanvas.addEventListener("click", (e) => {
          if (!this.layoutNodes.length || !this.treeCanvas) return;
          const b = this._treeBounds();
          const mRect = this.minimapCanvas.getBoundingClientRect();
          const mx = (e.clientX - mRect.left) / mRect.width;
          const my = (e.clientY - mRect.top) / mRect.height;
          const wx = b.minX + mx * (b.maxX - b.minX);
          const wy = b.minY + my * (b.maxY - b.minY);
          const cRect = this.treeCanvas.getBoundingClientRect();
          this.ox = cRect.width / 2 - wx * this.scale;
          this.oy = cRect.height / 2 - wy * this.scale;
          this._renderTreeCanvas();
        });
      }
    }

    _zoomTree(factor, cx, cy) {
      if (!this.treeCanvas) return;
      const rect = this.treeCanvas.getBoundingClientRect();
      const px = cx !== undefined ? cx : rect.width / 2;
      const py = cy !== undefined ? cy : rect.height / 2;
      const wx = (px - this.ox) / this.scale;
      const wy = (py - this.oy) / this.scale;
      this.scale = Math.max(0.18, Math.min(3.2, this.scale * factor));
      this.ox = px - wx * this.scale;
      this.oy = py - wy * this.scale;
      this._renderTreeCanvas();
    }

    _treeBounds(onlyAlive) {
      let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
      const src = onlyAlive ? this.layoutNodes.filter((n) => (n.sp.population || 0) > 0) : this.layoutNodes;
      const list = src.length ? src : this.layoutNodes;
      for (const n of list) {
        minX = Math.min(minX, n.x - 96);
        maxX = Math.max(maxX, n.x + 96);
        minY = Math.min(minY, n.y - 44);
        maxY = Math.max(maxY, n.y + 62);
      }
      if (!isFinite(minX)) return { minX: 0, maxX: 400, minY: 0, maxY: 300 };
      return { minX, maxX, minY, maxY };
    }

    _fitTreeToCanvas(onlyAlive) {
      if (!this.treeCanvas || !this.layoutNodes.length) return;
      const rect = this.treeCanvas.getBoundingClientRect();
      const cw = Math.max(360, rect.width || 800);
      const ch = Math.max(420, rect.height || 580);
      const b = this._treeBounds(Boolean(onlyAlive));
      const bw = Math.max(240, b.maxX - b.minX);
      const bh = Math.max(180, b.maxY - b.minY);
      this.scale = Math.max(0.24, Math.min(1.15, Math.min((cw - 110) / bw, (ch - 44) / bh)));
      this.ox = 78 + (cw - 92 - bw * this.scale) / 2 - b.minX * this.scale;
      this.oy = 22 + (ch - 44 - bh * this.scale) / 2 - b.minY * this.scale;
      this._renderTreeCanvas();
    }

    _hitTestNode(clientX, clientY) {
      if (!this.treeCanvas) return null;
      const rect = this.treeCanvas.getBoundingClientRect();
      const wx = (clientX - rect.left - this.ox) / this.scale;
      const wy = (clientY - rect.top - this.oy) / this.scale;
      let best = null;
      let bestD = 28 / Math.max(0.45, this.scale);
      for (const n of this.layoutNodes) {
        const d = Math.hypot(wx - n.x, wy - n.y);
        if (d <= Math.max(bestD, n.r + 14)) {
          bestD = d;
          best = n;
        }
      }
      return best;
    }

    tickHalo(nowMs) {
      if (!this.layoutNodes.length) return;
      if (nowMs - this._lastHaloDraw < 45) return; // gentle ~22 FPS breathing halo (low CPU!)
      this._lastHaloDraw = nowMs;
      this._haloPhase = (nowMs * 0.0032) % (Math.PI * 2);
      this._renderTreeCanvas();
    }

    async refresh() {
      try {
        await global.GodEyeApi.loadTraitsCatalog();
        const [tree, gb] = await Promise.all([
          global.GodEyeApi.getLineageTree(),
          global.GodEyeApi.getGeneBank(),
        ]);
        this.speciesData = tree.species || [];
        this.speciesByHash = new Map(this.speciesData.map((s) => [s.species_hash, s]));
        this.fossilsData = tree.fossils || [];
        this.elitesData = tree.elites || [];
        this.liveCellsTotal = Number(tree.live_cells_total ?? 0);
        this.liveSpeciesCount = Number(tree.live_species_count ?? 0);
        this.totalRecordedSpecies = Number(tree.total_recorded_species ?? this.speciesData.length);
        this.maxTreeDepth = Number(tree.max_tree_depth ?? 0);

        const sumEl = document.getElementById("lineage-live-summary");
        if (sumEl) {
          sumEl.innerHTML = `Toàn cục: <strong>${this.liveSpeciesCount} loài đang sống</strong> • <strong>${this.liveCellsTotal.toLocaleString("vi-VN")} cá thể sống</strong> • Chiều sâu không giới hạn: <strong>${this.maxTreeDepth + 1} tầng</strong> • Tổng lịch sử: <strong>${this.totalRecordedSpecies.toLocaleString("vi-VN")} dòng gen</strong>`;
        }

        this._rebuildAndDrawTree(!this._hasFittedOnce, false);
        this._hasFittedOnce = true;
        this.renderSpeciesList();
        this.renderCompare();
        this._renderGeneBank(gb.items || []);
        this._renderElites();
        this._renderFossils();

        if (this.selectedHash && this.speciesByHash.has(this.selectedHash)) {
          const found = this.speciesByHash.get(this.selectedHash);
          this._renderDossier(found);
          if (this.detailDrawer && !this.detailDrawer.classList.contains("hidden")) {
            this._openDetailDrawer(found);
          }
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
      const guildF = document.getElementById("lineage-guild-filter")?.value || "all";
      const q = (document.getElementById("lineage-search")?.value || "").toLowerCase().trim();
      const byHash = this.speciesByHash;

      const addAncestors = (startHash, setObj) => {
        let p = startHash;
        const guard = new Set();
        while (p && byHash.has(p) && !guard.has(p)) {
          guard.add(p);
          setObj.add(p);
          p = byHash.get(p).parent_species_hash;
        }
      };

      let pool = [];
      if (mode === "living_only") {
        pool = this.speciesData.filter((s) => (s.population || 0) > 0);
      } else if (mode === "living_ancestors") {
        const keep = new Set();
        for (const s of this.speciesData) {
          if ((s.population || 0) > 0) addAncestors(s.species_hash, keep);
        }
        pool = this.speciesData.filter((s) => keep.has(s.species_hash));
        if (!pool.length) pool = this.speciesData.slice(0, 80);
      } else {
        pool = this.speciesData.slice(0, 260);
      }

      if (guildF !== "all") {
        const keepG = new Set();
        for (const s of pool) {
          if ((s.guild || s.diet_role) === guildF) addAncestors(s.species_hash, keepG);
        }
        pool = pool.filter((s) => keepG.has(s.species_hash));
      }

      if (q) {
        const keepQ = new Set();
        for (const s of pool) {
          const traitStr = Object.keys(s.traits || {}).map((k) => `${k} ${traitNameVi(k)}`).join(" ");
          const hay = `${s.name} ${s.species_hash} ${s.evo_tag || ""} ${traitStr}`.toLowerCase();
          if (hay.includes(q)) addAncestors(s.species_hash, keepQ);
        }
        pool = pool.filter((s) => keepQ.has(s.species_hash));
      }
      return pool;
    }

    _rebuildAndDrawTree(autoFit, forceLayout) {
      const pool = this._selectTreeNodes();
      const mode = document.getElementById("lineage-tree-mode")?.value || "living_ancestors";
      const guildF = document.getElementById("lineage-guild-filter")?.value || "all";
      const compactOn = document.getElementById("chk-tree-compact")?.checked !== false;
      const topoKey = `${mode}|${guildF}|${compactOn ? 1 : 0}|${pool.map((s) => s.species_hash).sort().join(",")}`;

      // ZERO-JUMP IN-PLACE REFRESH: if exact same species set is visible, update live stats/halos WITHOUT shifting coordinates! # [ALIFE-V7-PHYLO]
      if (!forceLayout && !autoFit && topoKey === this._lastTopoKey && this.layoutNodes.length) {
        for (const n of this.layoutNodes) {
          const latest = this.speciesByHash.get(n.sp.species_hash);
          if (latest) {
            n.sp = latest;
            const pop = Number(latest.population || 0);
            n.r = pop > 0 ? Math.max(13, Math.min(25, 11 + Math.sqrt(pop) * 1.25)) : 8;
          }
        }
        for (const e of this.layoutEdges) {
          const latest = this.speciesByHash.get(e.sp.species_hash);
          if (latest) {
            e.sp = latest;
            e.alive = Number(latest.population || 0) > 0;
          }
        }
        this._renderTreeCanvas();
        return;
      }
      this._lastTopoKey = topoKey;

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

      // Optional Linear Chain Compaction: collapse long dead 1-child chains cleanly (zero empty vertical poles!)
      const visibleChildren = new Map();
      const skippedMap = new Map(); // childHash -> count of compacted intermediate dead ancestors
      const resolveChild = (node) => {
        let cur = node;
        let skipped = 0;
        const guard = new Set();
        while (compactOn && (cur.population || 0) <= 0 && !guard.has(cur.species_hash)) {
          guard.add(cur.species_hash);
          const kids = children.get(cur.species_hash) || [];
          if (kids.length !== 1) break;
          cur = kids[0];
          skipped += 1;
        }
        return { target: cur, skipped };
      };

      const guildOrder = { herbivore: 0, predator: 1, scavenger: 2, waste_eater: 3 };
      // STABLE IMMUTABLE SORT (first_tick + species_hash — NEVER jumps when live population ticks!) # [ALIFE-V7-PHYLO]
      const stableSort = (a, b) => {
        const ga = guildOrder[a.guild || a.diet_role] ?? 9;
        const gb = guildOrder[b.guild || b.diet_role] ?? 9;
        if (ga !== gb) return ga - gb;
        if ((a.first_tick || 0) !== (b.first_tick || 0)) return (a.first_tick || 0) - (b.first_tick || 0);
        return String(a.species_hash).localeCompare(String(b.species_hash));
      };

      const buildCompacted = (sp) => {
        const rawKids = (children.get(sp.species_hash) || []).slice().sort(stableSort);
        const effKids = [];
        for (const rk of rawKids) {
          const { target, skipped } = resolveChild(rk);
          effKids.push(target);
          if (skipped > 0) skippedMap.set(target.species_hash, skipped);
          buildCompacted(target);
        }
        visibleChildren.set(sp.species_hash, effKids);
      };

      roots.sort(stableSort);
      for (const r of roots) buildCompacted(r);

      // TOP-DOWN VERTICAL SUBTREE-WIDTH LAYOUT (0 overlap, balanced horizontal centering)
      const colStep = 160;
      const rowStep = 136;
      let nextLeafCol = 0;
      const nodeMap = new Map();
      const visited = new Set();

      const placeVertical = (sp, visualDepth) => {
        if (visited.has(sp.species_hash)) return nodeMap.get(sp.species_hash)?.x ?? 0;
        visited.add(sp.species_hash);
        const kids = (visibleChildren.get(sp.species_hash) || []).filter((k) => !visited.has(k.species_hash));
        let x;
        if (!kids.length) {
          x = 120 + nextLeafCol * colStep;
          nextLeafCol += 1;
        } else {
          const xs = kids.map((k) => placeVertical(k, visualDepth + 1));
          x = (Math.min(...xs) + Math.max(...xs)) / 2;
        }
        const pop = Number(sp.population || 0);
        const r = pop > 0 ? Math.max(13, Math.min(25, 11 + Math.sqrt(pop) * 1.25)) : 8;
        const y = 64 + visualDepth * rowStep;
        nodeMap.set(sp.species_hash, { x, y, r, sp, depth: visualDepth, rawDepth: Number(sp.tree_depth ?? visualDepth) });
        return x;
      };

      for (const r of roots) {
        placeVertical(r, 0);
        nextLeafCol += 0.45;
      }

      this.layoutNodes = Array.from(nodeMap.values());
      this.layoutEdges = [];
      for (const n of this.layoutNodes) {
        const kids = visibleChildren.get(n.sp.species_hash) || [];
        for (const k of kids) {
          const cn = nodeMap.get(k.species_hash);
          if (!cn) continue;
          this.layoutEdges.push({
            px: n.x, py: n.y + n.r, cx: cn.x, cy: cn.y - cn.r,
            sp: cn.sp,
            alive: (cn.sp.population || 0) > 0,
            skipped: skippedMap.get(k.species_hash) || 0,
          });
        }
      }
      if (autoFit) this._fitTreeToCanvas(false);
      else this._renderTreeCanvas();
    }

    _renderTreeCanvas() {
      const c = this.treeCanvas;
      if (!c) return;
      const rect = c.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = Math.max(360, rect.width || 800);
      const h = Math.max(420, rect.height || 580);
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

      const maxVisDepth = Math.max(0, ...this.layoutNodes.map((n) => n.depth));
      const rowStep = 136;

      // 1. FULL-WIDTH SCREEN-SPACE STRATUM BANDS (never cut off horizontally!) # [ALIFE-V7-PHYLO]
      for (let d = 0; d <= maxVisDepth; d++) {
        const sy = this.oy + (64 + d * rowStep) * this.scale;
        const bandH = rowStep * this.scale;
        if (sy + bandH < 0 || sy - bandH > h) continue;
        ctx.save();
        if (d % 2 === 1) {
          ctx.fillStyle = pal.chartGrid;
          ctx.globalAlpha = 0.14;
          ctx.fillRect(74, sy - bandH / 2, w - 74, bandH);
        }
        ctx.strokeStyle = pal.chartGrid;
        ctx.lineWidth = 1;
        ctx.setLineDash([5, 7]);
        ctx.globalAlpha = 0.35;
        ctx.beginPath();
        ctx.moveTo(74, sy);
        ctx.lineTo(w, sy);
        ctx.stroke();
        ctx.restore();
      }

      // Build ancestor highlight chain for focused node
      const focusHash = this.hoveredHash || this.selectedHash;
      const chain = new Set();
      let cur = focusHash;
      const guard = new Set();
      while (cur && this.speciesByHash.has(cur) && !guard.has(cur)) {
        guard.add(cur);
        chain.add(cur);
        cur = this.speciesByHash.get(cur).parent_species_hash;
      }

      const pulse = 0.5 + 0.5 * Math.sin(this._haloPhase);

      ctx.save();
      ctx.translate(this.ox, this.oy);
      ctx.scale(this.scale, this.scale);

      // 2. Vertical S-Curve Drop Branches + Compacted Bridge & Mutation Pills
      for (const e of this.layoutEdges) {
        const role = e.sp.guild || e.sp.diet_role || "herbivore";
        const col = global.GodEyeApi.ROLE_COLOR[role] || "#38bdf8";
        const inChain = chain.has(e.sp.species_hash);
        const midY = e.py + (e.cy - e.py) * 0.52;
        ctx.save();
        ctx.strokeStyle = col;
        ctx.lineWidth = inChain ? 3.8 : (e.alive ? 2.5 : 1.3);
        ctx.globalAlpha = inChain ? 1.0 : (e.alive ? 0.85 : 0.32);
        if (!e.alive) ctx.setLineDash([5, 4]);
        else if (e.skipped > 0) ctx.setLineDash([9, 3]);
        ctx.beginPath();
        ctx.moveTo(e.px, e.py);
        ctx.bezierCurveTo(e.px, midY, e.cx, midY, e.cx, e.cy);
        ctx.stroke();

        ctx.setLineDash([]);
        ctx.fillStyle = col;
        ctx.beginPath();
        ctx.moveTo(e.cx, e.cy);
        ctx.lineTo(e.cx - 4.5, e.cy - 8);
        ctx.lineTo(e.cx + 4.5, e.cy - 8);
        ctx.closePath();
        ctx.fill();
        ctx.restore();

        // Compacted bridge badge or +trait mutation diff pill
        if (this.scale >= 0.42) {
          const newTr = e.sp.new_traits || [];
          let badgeTxt = "";
          if (e.skipped > 0) badgeTxt = `⋮ +${e.skipped} tầng trung gian`;
          else if (newTr.length) {
            const cleanVi = traitNameVi(newTr[0]).replace(/^[^\w\u00C0-\u1EF9]+/, "").slice(0, 15);
            badgeTxt = `+${cleanVi}${newTr.length > 1 ? ` +${newTr.length - 1}` : ""}`;
          }
          if (badgeTxt) {
            const bx = e.px + (e.cx - e.px) * 0.54;
            const by = e.py + (e.cy - e.py) * 0.50;
            ctx.save();
            ctx.font = "600 9.5px system-ui";
            const tw = ctx.measureText(badgeTxt).width + 10;
            ctx.fillStyle = pal.chartBg;
            ctx.globalAlpha = 0.94;
            ctx.fillRect(bx - tw / 2, by - 7.5, tw, 15);
            ctx.strokeStyle = e.skipped > 0 ? "#94a3b8" : col;
            ctx.lineWidth = 1;
            ctx.strokeRect(bx - tw / 2, by - 7.5, tw, 15);
            ctx.fillStyle = e.skipped > 0 ? pal.chartText : col;
            ctx.fillText(badgeTxt, bx - tw / 2 + 5, by + 3);
            ctx.restore();
          }
        }
      }

      // 3. Clade Nodes with RADIANT LIVING HALO AURA & Crisp 2-Line Captions
      for (const n of this.layoutNodes) {
        const sp = n.sp;
        const pop = Number(sp.population || 0);
        const alive = pop > 0;
        const role = sp.guild || sp.diet_role || "herbivore";
        const col = global.GodEyeApi.ROLE_COLOR[role] || "#34d399";
        const isFocus = sp.species_hash === this.selectedHash || sp.species_hash === this.hoveredHash;
        const inChain = chain.has(sp.species_hash);

        // RADIANT DOUBLE-RING BREATHING HALO FOR EVERY LIVING SPECIES! # [ALIFE-V7-HALO]
        if (alive) {
          const haloR = n.r + 12 + pulse * 8 + (isFocus ? 5 : 0);
          const grad = ctx.createRadialGradient(n.x, n.y, n.r * 0.5, n.x, n.y, haloR);
          grad.addColorStop(0, col);
          grad.addColorStop(0.55, `${col}55`);
          grad.addColorStop(1, "rgba(0,0,0,0)");
          ctx.save();
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(n.x, n.y, haloR, 0, Math.PI * 2);
          ctx.fill();

          // Crisp luminous outer halo ring
          ctx.strokeStyle = isFocus ? "#ffffff" : col;
          ctx.lineWidth = isFocus ? 2.4 : 1.5;
          ctx.globalAlpha = 0.45 + pulse * 0.45;
          ctx.beginPath();
          ctx.arc(n.x, n.y, n.r + 5 + pulse * 3.5, 0, Math.PI * 2);
          ctx.stroke();
          ctx.restore();
        } else if (isFocus) {
          ctx.beginPath();
          ctx.arc(n.x, n.y, n.r + 7, 0, Math.PI * 2);
          ctx.fillStyle = col;
          ctx.globalAlpha = 0.30;
          ctx.fill();
          ctx.globalAlpha = 1.0;
        }

        // Toxic spines ring around node if venomous
        if (sp.dna?.toxic_hash) {
          ctx.save();
          ctx.strokeStyle = "#f43f5e";
          ctx.lineWidth = 1.5;
          ctx.globalAlpha = alive ? 0.9 : 0.35;
          for (let s = 0; s < 6; s++) {
            const ang = (Math.PI * 2 * s) / 6;
            ctx.beginPath();
            ctx.moveTo(n.x + Math.cos(ang) * n.r, n.y + Math.sin(ang) * n.r);
            ctx.lineTo(n.x + Math.cos(ang) * (n.r + 5), n.y + Math.sin(ang) * (n.r + 5));
            ctx.stroke();
          }
          ctx.restore();
        }

        // Core node
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
        ctx.fillStyle = alive ? col : pal.chartBg;
        ctx.globalAlpha = alive ? 0.96 : 0.72;
        ctx.fill();
        ctx.lineWidth = isFocus ? 3.2 : (alive ? 2.4 : (inChain ? 2.0 : 1.4));
        ctx.strokeStyle = isFocus ? "#ffffff" : (alive ? "#ecfdf5" : col);
        ctx.stroke();
        ctx.globalAlpha = 1.0;

        // Population number inside circle
        if (alive) {
          ctx.fillStyle = "#04111c";
          ctx.font = "bold 10.5px system-ui";
          const pStr = String(pop);
          ctx.fillText(pStr, n.x - ctx.measureText(pStr).width / 2, n.y + 3.5);
        } else {
          ctx.fillStyle = col;
          ctx.font = "bold 9px system-ui";
          ctx.fillText("✕", n.x - 3.5, n.y + 3);
        }

        // Centered 2-line caption (readable even at wide zoom!)
        if (this.scale >= 0.32 || alive || isFocus) {
          const shortName = String(sp.name || sp.species_hash).slice(0, 22);
          const trCount = Object.keys(sp.traits || {}).length;
          const subLine = alive
            ? `✨ ${pop} con • IQ ${sp.iq ?? 0} • ${trCount}T`
            : `Tầng ${n.rawDepth} • Đỉnh ${sp.peak_population || 0}`;
          ctx.textAlign = "center";
          ctx.fillStyle = pal.chartText;
          ctx.globalAlpha = alive || isFocus ? 0.99 : 0.45;
          ctx.font = alive || isFocus ? "700 11px system-ui" : "10px system-ui";
          ctx.fillText(shortName, n.x, n.y + n.r + 15);
          ctx.font = alive ? "600 9.5px system-ui" : "9px system-ui";
          ctx.fillStyle = alive ? col : pal.chartText;
          ctx.globalAlpha = alive || isFocus ? 0.92 : 0.38;
          ctx.fillText(subLine, n.x, n.y + n.r + 27);
          ctx.textAlign = "left";
          ctx.globalAlpha = 1.0;
        }
      }
      ctx.restore();

      // 4. Sticky Left-Edge Depth Ruler Overlay
      ctx.save();
      ctx.fillStyle = pal.chartBg;
      ctx.globalAlpha = 0.88;
      ctx.fillRect(0, 0, 74, h);
      ctx.globalAlpha = 1.0;
      ctx.strokeStyle = pal.chartGrid;
      ctx.beginPath();
      ctx.moveTo(74, 0);
      ctx.lineTo(74, h);
      ctx.stroke();
      ctx.font = "700 10px system-ui";
      for (let d = 0; d <= maxVisDepth; d++) {
        const sy = this.oy + (64 + d * rowStep) * this.scale;
        if (sy < 12 || sy > h - 8) continue;
        ctx.fillStyle = d === 0 ? "#38bdf8" : pal.chartText;
        ctx.globalAlpha = 0.88;
        ctx.fillText(d === 0 ? "Tầng 0 (Gốc)" : `↓ Nhánh ${d}`, 6, sy + 3);
      }
      ctx.restore();

      this._renderMinimap(w, h);
    }

    _renderMinimap(cw, ch) {
      const mc = this.minimapCanvas;
      if (!mc || !this.layoutNodes.length) return;
      const mctx = mc.getContext("2d");
      const mw = mc.width, mh = mc.height;
      mctx.clearRect(0, 0, mw, mh);
      mctx.fillStyle = "rgba(6, 13, 26, 0.9)";
      mctx.fillRect(0, 0, mw, mh);

      const b = this._treeBounds(false);
      const bw = Math.max(100, b.maxX - b.minX);
      const bh = Math.max(100, b.maxY - b.minY);
      const toX = (wx) => 6 + ((wx - b.minX) / bw) * (mw - 12);
      const toY = (wy) => 6 + ((wy - b.minY) / bh) * (mh - 12);

      mctx.strokeStyle = "rgba(148, 163, 184, 0.35)";
      mctx.lineWidth = 0.8;
      for (const e of this.layoutEdges) {
        mctx.beginPath();
        mctx.moveTo(toX(e.px), toY(e.py));
        mctx.lineTo(toX(e.cx), toY(e.cy));
        mctx.stroke();
      }
      for (const n of this.layoutNodes) {
        const alive = (n.sp.population || 0) > 0;
        const role = n.sp.guild || n.sp.diet_role || "herbivore";
        mctx.fillStyle = alive ? (global.GodEyeApi.ROLE_COLOR[role] || "#34d399") : "rgba(148,163,184,0.45)";
        mctx.beginPath();
        mctx.arc(toX(n.x), toY(n.y), alive ? 2.6 : 1.4, 0, Math.PI * 2);
        mctx.fill();
      }
      // Viewport rectangle
      const vx0 = (0 - this.ox) / this.scale;
      const vy0 = (0 - this.oy) / this.scale;
      const vx1 = (cw - this.ox) / this.scale;
      const vy1 = (ch - this.oy) / this.scale;
      mctx.strokeStyle = "#38bdf8";
      mctx.lineWidth = 1.3;
      mctx.strokeRect(toX(vx0), toY(vy0), Math.max(8, toX(vx1) - toX(vx0)), Math.max(8, toY(vy1) - toY(vy0)));
    }

    _openDetailDrawer(sp) {
      if (!this.detailDrawer || !this.detailBody || !sp) return;
      this.detailDrawer.classList.remove("hidden");
      const alive = (sp.population || 0) > 0;
      const roleVi = global.GodEyeApi.ROLE_VI[sp.guild || sp.diet_role] || sp.diet_role || "Ăn cỏ";
      const dna = sp.dna || {};
      const traitsObj = sp.traits || dna.traits || {};
      const traitEntries = Object.entries(traitsObj).filter(([, v]) => Number(v) > 0);

      // Build clickable ancestor breadcrumb chain (root -> ... -> current)
      const ancestors = [];
      let cur = sp.parent_species_hash;
      const seen = new Set([sp.species_hash]);
      while (cur && this.speciesByHash.has(cur) && !seen.has(cur) && ancestors.length < 18) {
        seen.add(cur);
        ancestors.push(this.speciesByHash.get(cur));
        cur = this.speciesByHash.get(cur).parent_species_hash;
      }
      ancestors.reverse();
      const crumbHtml = ancestors.length
        ? ancestors.map((a) => `<button class="btn-mini btn-jump-anc" data-hash="${escHtml(a.species_hash)}">${escHtml(a.name)}</button>`).join(" ↓ ")
        : `<span class="muted">Loài Thủy Tổ Gốc (Tầng 0)</span>`;

      const brainHtml = (dna.brain || []).map((op) => {
        const st = String(op).startsWith("IF_") ? "border-color:#38bdf8;color:#38bdf8"
          : (["SHARE_KIN", "TEND_FLORA", "FORAGE_MEMORY", "SIGNAL_ALARM"].includes(op) ? "border-color:#10b981;color:#10b981" : "");
        return `<span class="op-chip" style="${st}">${escHtml(op)}</span>`;
      }).join("");

      this.detailBody.innerHTML = `
        <div class="insp-card">
          <div class="insp-hero">
            <div class="insp-svg-box">${sp.svg || "🧬"}</div>
            <div>
              <strong>${escHtml(sp.name)}</strong>
              <div><span class="op-chip">${escHtml(sp.evo_tag || "BASE")}</span> <span class="op-chip">Tầng sâu ${sp.tree_depth ?? 0}</span></div>
              <div style="margin-top:4px"><span class="pill-ok" style="${alive ? "" : "background:rgba(244,63,94,0.16);color:#fb7185"}">${alive ? `✨ Đang sống: ${sp.population} cá thể` : `🦴 Tuyệt chủng (Đỉnh ${sp.peak_population || 0})`}</span></div>
            </div>
          </div>
          <div class="toolbar">
            <button id="btn-drw-distill" class="btn-ctl primary">🧬 Chắt lọc Gen</button>
            <button id="btn-drw-compare" class="btn-ctl">⚖️ So sánh</button>
            <button id="btn-drw-inject" class="btn-ctl accent">💉 Cấy +4</button>
          </div>
        </div>
        <div class="insp-card">
          <strong>📊 Thông Số Sinh Học &amp; Trí Tuệ</strong>
          <div class="kv-grid">
            <div class="kv-item"><span>Bậc dinh dưỡng</span><strong>${escHtml(roleVi)}</strong></div>
            <div class="kv-item"><span>Trí tuệ IQ</span><strong>🧠 ${sp.iq ?? 0} / 100</strong></div>
            <div class="kv-item"><span>Thị giác / Max AP</span><strong>${dna.vision ?? 0}/3 • ${dna.max_ap ?? 1}/5</strong></div>
            <div class="kv-item"><span>Hiệu suất / Độc tố</span><strong>${dna.efficiency_pct ?? 50}% • ${dna.toxic_hash ? "☣️ Có" : "Không"}</strong></div>
            <div class="kv-item"><span>Điểm thích nghi</span><strong>${sp.fitness_score ?? 0}</strong></div>
            <div class="kv-item"><span>Nhánh con / Thế hệ</span><strong>${sp.direct_children ?? 0} nhánh • Gen ${sp.max_gen ?? 0}</strong></div>
            <div class="kv-item"><span>Xuất hiện → Gần nhất</span><strong>${sp.first_tick} → ${sp.last_seen_tick}</strong></div>
            <div class="kv-item"><span>Tiêu hóa</span><strong>${escHtml((dna.digest || []).join(", "))}</strong></div>
          </div>
        </div>
        <div class="insp-card">
          <strong>🪜 Chuỗi Tổ Tiên Trực Hệ</strong>
          <div class="chip-row">${crumbHtml}</div>
        </div>
        <div class="insp-card">
          <strong>✨ Thuộc Tính Biểu Hiện (${traitEntries.length})</strong>
          <div class="chip-row">${formatTraitChips(traitsObj)}</div>
          <strong>🧠 Chuỗi Bản Năng Brain (${(dna.brain || []).length} lệnh)</strong>
          <div class="chip-row">${brainHtml}</div>
        </div>
      `;

      this.detailBody.querySelectorAll(".btn-jump-anc").forEach((btn) => {
        btn.onclick = () => {
          const h = btn.getAttribute("data-hash");
          const target = this.speciesByHash.get(h);
          if (target) this._focusSpeciesOnTree(target);
        };
      });
      document.getElementById("btn-drw-distill")?.addEventListener("click", async () => {
        try {
          await global.GodEyeApi.saveGene({ species_hash: sp.species_hash, custom_name: sp.name });
          global.GodEyeApi.showToast(`Đã chắt lọc loài "${sp.name}" vào Ngân hàng Gen!`);
          this.refreshGeneBank();
        } catch (err) {
          global.GodEyeApi.showToast(err.message, true);
        }
      });
      document.getElementById("btn-drw-compare")?.addEventListener("click", () => {
        if (!this.compareList.find((x) => x.species_hash === sp.species_hash)) {
          if (this.compareList.length >= 2) this.compareList.shift();
          this.compareList.push(sp);
          this.renderCompare();
          global.GodEyeApi.showToast(`Đã đưa "${sp.name}" vào bảng So sánh (${this.compareList.length}/2)`);
        }
      });
      document.getElementById("btn-drw-inject")?.addEventListener("click", async () => {
        try {
          await global.GodEyeApi.sendCommand("INJECT_LINEAGE", { dna: sp.dna, count: 4 });
          global.GodEyeApi.showToast(`Đã cấy +4 cá thể loài "${sp.name}" vào vũ trụ (ΔE = 0)!`);
        } catch (err) {
          global.GodEyeApi.showToast(err.message, true);
        }
      });
    }

    _focusSpeciesOnTree(sp) {
      this.selectedHash = sp.species_hash;
      this._renderDossier(sp);
      this._openDetailDrawer(sp);
      const n = this.layoutNodes.find((x) => x.sp.species_hash === sp.species_hash);
      if (n && this.treeCanvas) {
        const rect = this.treeCanvas.getBoundingClientRect();
        this.scale = Math.max(this.scale, 0.9);
        this.ox = rect.width / 2 - n.x * this.scale;
        this.oy = rect.height / 2 - n.y * this.scale;
      }
      this._renderTreeCanvas();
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
              <span class="op-chip">Tầng sâu ${sp.tree_depth ?? 0}</span>
              <span class="pill-ok" style="margin-left:4px;${alive ? "" : "background:rgba(244,63,94,0.16);color:#fb7185"}">${alive ? `✨ Đang sống (${sp.population} cá thể)` : `🦴 Tuyệt chủng (Đỉnh ${sp.peak_population || 0})`}</span>
            </div>
            <div class="muted" style="font-size:11px;margin-top:2px">
              Bậc: <b>${escHtml(roleVi)}</b> • 🧠 IQ: <b>${sp.iq ?? 0}</b> • Thế hệ Max: <b>${sp.max_gen ?? 0}</b> • Thị giác: <b>${dna.vision ?? 0}</b> • AP: <b>${dna.max_ap ?? 1}</b> • Thuộc tính: <b>${Object.keys(sp.traits || {}).length}</b> • Điểm ưu tú: <b>${sp.fitness_score ?? 0}</b>
            </div>
            <div class="dossier-metrics">
              ${newTr ? `<span class="muted" style="font-size:11px">Đột biến tách nhánh:</span> ${newTr}` : ""}
              ${formatTraitChips(sp.traits)}
            </div>
          </div>
        </div>
        <div class="toolbar">
          <button id="btn-dos-detail" class="btn-ctl accent">🔬 Chi tiết đầy đủ</button>
          <button id="btn-dos-distill" class="btn-ctl primary">🧬 Chắt lọc lưu Gen</button>
          <button id="btn-dos-compare" class="btn-ctl">⚖️ So sánh</button>
        </div>
      `;
      document.getElementById("btn-dos-detail")?.addEventListener("click", () => this._openDetailDrawer(sp));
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
              <div class="muted">Tầng sâu ${sp.tree_depth ?? 0} • Gen ${sp.max_gen ?? 0} • ${trKeys.length} thuộc tính</div>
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
          this._focusSpeciesOnTree(sp);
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
