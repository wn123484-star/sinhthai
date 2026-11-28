// Tab 2: Phả Hệ, So Sánh 2 Loài, Ngân Hàng Gen & Bảo Tàng Hóa Thạch [ALIFE-V2-T031..T032]
(function (global) {
  "use strict";

  class TabLineage {
    constructor() {
      this.treeCanvas = document.getElementById("lineage-canvas");
      this.speciesData = [];
      this.fossilsData = [];
      this.elitesData = [];
      this.compareList = [];
      this.selectedGeneIds = new Set();
      this.scale = 1.0;
      this.ox = 20;
      this.oy = 20;
      this._bindControls();
    }

    _bindControls() {
      const search = document.getElementById("lineage-search");
      const filter = document.getElementById("lineage-filter");
      if (search) search.addEventListener("input", () => this.renderSpeciesList());
      if (filter) filter.addEventListener("change", () => this.renderSpeciesList());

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

    async refresh() {
      try {
        const [tree, gb] = await Promise.all([
          global.GodEyeApi.getLineageTree(),
          global.GodEyeApi.getGeneBank(),
        ]);
        this.speciesData = tree.species || [];
        this.fossilsData = tree.fossils || [];
        this.elitesData = tree.elites || [];
        this._drawTreeCanvas();
        this.renderSpeciesList();
        this.renderCompare();
        this._renderGeneBank(gb.items || []);
        this._renderElites();
        this._renderFossils();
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

    _drawTreeCanvas() {
      if (!this.treeCanvas) return;
      const c = this.treeCanvas;
      const rect = c.getBoundingClientRect();
      c.width = Math.max(320, rect.width || 600);
      c.height = Math.max(240, rect.height || 290);
      const ctx = c.getContext("2d");
      const pal = global.GodEyeTheme.palette();
      ctx.fillStyle = pal.chartBg;
      ctx.fillRect(0, 0, c.width, c.height);

      const list = this.speciesData.slice(0, 48);
      if (!list.length) {
        ctx.fillStyle = pal.chartText;
        ctx.font = "13px system-ui";
        ctx.fillText("Chưa có loài xác nhận (>=3 thế hệ).", 20, 40);
        return;
      }
      const pos = new Map();
      const maxTick = Math.max(100, ...list.map((s) => s.first_tick || 0));
      list.forEach((sp, i) => {
        const x = 44 + ((sp.first_tick || 0) / maxTick) * (c.width - 110);
        const y = 32 + ((i * 47) % Math.max(80, c.height - 56));
        pos.set(sp.species_hash, { x, y, sp });
      });

      ctx.strokeStyle = pal.tunnelDefault;
      ctx.lineWidth = 1.6;
      for (const n of pos.values()) {
        if (n.sp.parent_species_hash && pos.has(n.sp.parent_species_hash)) {
          const p = pos.get(n.sp.parent_species_hash);
          ctx.beginPath();
          ctx.moveTo(p.x, p.y);
          ctx.bezierCurveTo((p.x + n.x) / 2, p.y, (p.x + n.x) / 2, n.y, n.x, n.y);
          ctx.stroke();
        }
      }

      for (const n of pos.values()) {
        const alive = (n.sp.population || 0) > 0;
        const m = n.sp.morphology || {};
        ctx.beginPath();
        ctx.arc(n.x, n.y, alive ? 10 : 7, 0, Math.PI * 2);
        ctx.fillStyle = m.glow_color || "#34d399";
        ctx.globalAlpha = alive ? 0.95 : 0.4;
        ctx.fill();
        ctx.globalAlpha = 1.0;
        ctx.fillStyle = pal.chartText;
        ctx.font = "10px system-ui";
        ctx.fillText(`${n.sp.name} (${n.sp.population || 0})`, n.x + 13, n.y + 3);
      }
    }

    renderSpeciesList() {
      const grid = document.getElementById("lineage-species-grid");
      if (!grid) return;
      const q = (document.getElementById("lineage-search")?.value || "").toLowerCase().trim();
      const mode = document.getElementById("lineage-filter")?.value || "all";

      const filtered = this.speciesData.filter((s) => {
        if (mode === "alive" && (s.population || 0) <= 0) return false;
        if (mode === "extinct" && (s.population || 0) > 0) return false;
        if (q && !(`${s.name} ${s.species_hash}`.toLowerCase().includes(q))) return false;
        return true;
      });

      grid.innerHTML = "";
      for (const sp of filtered.slice(0, 60)) {
        const card = document.createElement("div");
        card.className = "sp-card";
        const roleVi = global.GodEyeApi.ROLE_VI[sp.diet_role] || sp.diet_role;
        card.innerHTML = `
          <div class="sp-head">
            <div style="width:48px;height:48px;flex-shrink:0">${sp.svg || ""}</div>
            <div>
              <strong>${sp.name}</strong> <span class="op-chip">${sp.evo_tag || "BASE"}</span>
              <div class="muted">${roleVi} • Dân số: <b>${sp.population}</b> (Đỉnh ${sp.peak_population}) • Điểm <b>${sp.fitness_score ?? 0}</b></div>
              <div class="muted">Tick ${sp.first_tick} → ${sp.last_seen_tick}</div>
            </div>
          </div>
          <div class="toolbar">
            <button class="btn-mini btn-distill">🧬 Chắt lọc</button>
            <button class="btn-mini btn-cmp">⚖️ So sánh</button>
          </div>
        `;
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
        box.innerHTML = `<p class="muted">Đã chọn ${this.compareList.length}/2 loài. Nhấn nút "⚖️ So sánh" ở 2 loài bất kỳ để đối chiếu DNA &amp; hình thái.</p>`;
        return;
      }
      const [a, b] = this.compareList;
      const da = a.dna || {}, db = b.dna || {};
      box.innerHTML = `
        <div class="kv-grid">
          <div class="sp-card">
            <div class="sp-head"><div>${a.svg || ""}</div><div><strong>${a.name}</strong><div class="muted">${global.GodEyeApi.ROLE_VI[a.diet_role] || a.diet_role}</div></div></div>
            <div>Thị giác: <b>${da.vision ?? 0}</b> • Max AP: <b>${da.max_ap ?? 1}</b></div>
            <div>Hiệu suất: <b>${da.efficiency_pct ?? 50}%</b> • Độc: <b>${da.toxic_hash ? "Có" : "Không"}</b></div>
            <div>Tiêu hóa: <code>${(da.digest || []).join(", ")}</code></div>
            <div>Bản năng: <code>${(da.brain || []).join(" → ")}</code></div>
          </div>
          <div class="sp-card">
            <div class="sp-head"><div>${b.svg || ""}</div><div><strong>${b.name}</strong><div class="muted">${global.GodEyeApi.ROLE_VI[b.diet_role] || b.diet_role}</div></div></div>
            <div>Thị giác: <b>${db.vision ?? 0}</b> • Max AP: <b>${db.max_ap ?? 1}</b></div>
            <div>Hiệu suất: <b>${db.efficiency_pct ?? 50}%</b> • Độc: <b>${db.toxic_hash ? "Có" : "Không"}</b></div>
            <div>Tiêu hóa: <code>${(db.digest || []).join(", ")}</code></div>
            <div>Bản năng: <code>${(db.brain || []).join(" → ")}</code></div>
          </div>
        </div>
      `;
    }

    _renderGeneBank(items) {
      const list = document.getElementById("gene-bank-list");
      if (!list) return;
      if (!items.length) {
        list.innerHTML = `<p class="muted">Ngân hàng Gen chưa có mẫu nào. Soi sinh vật trên Vũ trụ hoặc chọn loài bên trái để Chắt lọc lưu Gen!</p>`;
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
              <strong>${g.custom_name}</strong>
              <div class="muted">${global.GodEyeApi.ROLE_VI[g.trophic_role] || g.trophic_role} • Tick ${g.source_tick} • ${(g.dna?.brain || []).slice(0, 4).join(" → ")}</div>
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
              <strong>#${i + 1} ${el.species_name}</strong> <span class="op-chip">${el.evo_tag || ""}</span>
              <div class="muted">Điểm ưu tú: <b>${el.fitness_score}</b> • Vai trò: ${global.GodEyeApi.ROLE_VI[el.diet_role] || el.diet_role}</div>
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
              <strong>${f.species_name}</strong>
              <div class="muted">Tồn tại: Tick ${f.first_tick} → ${f.extinct_tick}</div>
              <div class="muted">Đỉnh: ${f.peak_population} • ${f.cause === "Ice Age" ? "Kỷ Băng Hà" : "Tuyệt chủng tự nhiên"}</div>
            </div>
          </div>
        </div>
      `).join("");
    }
  }

  global.TabLineage = TabLineage;
})(window);
