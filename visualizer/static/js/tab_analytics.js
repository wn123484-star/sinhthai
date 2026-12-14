// Tab 3: 8 Deep Ecology Metrics + Gridlined Hover Charts [ALIFE-V2-T033]
(function (global) {
  "use strict";

  function drawLineChart(canvas, series, history, titleFmt) {
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(280, rect.width || 400);
    canvas.height = Math.max(180, rect.height || 220);
    const ctx = canvas.getContext("2d");
    const pal = global.GodEyeTheme.palette();
    ctx.fillStyle = pal.chartBg;
    ctx.fillRect(0, 0, canvas.width, canvas.height);

    const padL = 46, padR = 14, padT = 22, padB = 24;
    const w = canvas.width - padL - padR;
    const h = canvas.height - padT - padB;
    if (!history || history.length < 2) {
      ctx.fillStyle = pal.chartText;
      ctx.font = "12px system-ui";
      ctx.fillText("Đang tích lũy chuỗi dữ liệu...", padL, padT + 25);
      return;
    }

    let maxVal = 1;
    for (const row of history) {
      for (const s of series) maxVal = Math.max(maxVal, Number(s.get(row) || 0));
    }

    // Coordinate Grid
    ctx.strokeStyle = pal.chartGrid;
    ctx.fillStyle = pal.chartText;
    ctx.font = "10px system-ui";
    ctx.lineWidth = 1;
    for (let g = 0; g <= 4; g++) {
      const y = padT + (h * g) / 4;
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(padL + w, y);
      ctx.stroke();
      const val = Math.round(maxVal * (1 - g / 4));
      ctx.fillText(String(val), 4, y + 3);
    }

    // Legend top
    let lx = padL;
    for (const s of series) {
      ctx.fillStyle = s.color;
      ctx.fillRect(lx, 7, 10, 7);
      ctx.fillStyle = pal.chartText;
      ctx.fillText(s.label, lx + 14, 14);
      lx += ctx.measureText(s.label).width + 26;
    }

    // Series curves
    for (const s of series) {
      ctx.strokeStyle = s.color;
      ctx.lineWidth = 2;
      ctx.beginPath();
      history.forEach((row, i) => {
        const x = padL + (i / (history.length - 1)) * w;
        const y = padT + h - (Number(s.get(row) || 0) / maxVal) * h;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
    }

    // Interactive hover tooltip
    canvas.onmousemove = (ev) => {
      const r = canvas.getBoundingClientRect();
      const mx = ev.clientX - r.left - padL;
      const idx = Math.max(0, Math.min(history.length - 1, Math.round((mx / w) * (history.length - 1))));
      const row = history[idx];
      canvas.title = titleFmt ? titleFmt(row) : `Tick ${row.tick}: ${series.map((s) => `${s.label}=${s.get(row)}`).join(", ")}`;
    };
  }

  class TabAnalytics {
    constructor() {
      this._lastData = null;
      const search = document.getElementById("traits-atlas-search");
      const filter = document.getElementById("traits-atlas-filter");
      if (search) search.addEventListener("input", () => { if (this._lastData) this._renderTraitsAtlas(this._lastData); });
      if (filter) filter.addEventListener("change", () => { if (this._lastData) this._renderTraitsAtlas(this._lastData); });
    }

    async refresh() {
      try {
        await global.GodEyeApi.loadTraitsCatalog();
        const data = await global.GodEyeApi.getAnalytics();
        this._lastData = data;
        this._renderSummary(data);
        this._renderTraitsAtlas(data);
        this._renderCharts(data);
      } catch (err) {
        global.GodEyeApi.showToast(`Lỗi tải phân tích sinh thái: ${err.message}`, true);
      }
    }

    _renderSummary(d) {
      const scoreEl = document.getElementById("health-score-val");
      const verdictEl = document.getElementById("health-verdict-text");
      const ledgerEl = document.getElementById("analytics-ledger-badge");
      const kpisEl = document.getElementById("analytics-mini-kpis");

      if (scoreEl) scoreEl.textContent = `${d.health?.score ?? 0} / 100`;
      if (verdictEl) verdictEl.textContent = d.health?.verdict_vi || "";
      if (ledgerEl) {
        const delta = d.energy_audit?.delta ?? 0;
        ledgerEl.textContent = delta === 0 ? "⚖️ Bảo toàn ΔE = 0 (Tuyệt đối)" : `⚠️ Sai lệch ΔE = ${delta}`;
      }
      if (kpisEl) {
        const sh = d.shannon || {}, vr = d.vital_rates_100t || {}, dc = d.depth_and_caves || {};
        kpisEl.innerHTML = `
          <div class="mini-stat"><span>Shannon H'</span><strong>${sh.h_index ?? 0}</strong></div>
          <div class="mini-stat"><span>Loài đang sống</span><strong>${sh.active_species ?? 0}</strong></div>
          <div class="mini-stat"><span>Sinh / Tử (100t)</span><strong>+${vr.births_net ?? 0} / -${vr.deaths_net ?? 0}</strong></div>
          <div class="mini-stat"><span>Thế hệ Max</span><strong>Gen ${dc.max_generation ?? 0}</strong></div>
          <div class="mini-stat"><span>Hang đào (L2–L5)</span><strong>${dc.dug_tunnels ?? 0} hang</strong></div>
          <div class="mini-stat"><span>Tỷ lệ có gen DIG</span><strong>${d.dna_complexity?.dig_gene_pct ?? 0}%</strong></div>
          <div class="mini-stat"><span>🧠 IQ Tiến Hóa (TB / Max)</span><strong>${d.dna_complexity?.avg_iq ?? 0} / ${d.dna_complexity?.max_iq ?? 0}</strong></div>
          <div class="mini-stat"><span>Tư duy IF_* / Cộng tác</span><strong>${d.dna_complexity?.conditional_brain_pct ?? 0}% • ${d.dna_complexity?.cooperative_pct ?? 0}%</strong></div>
        `;
      }

      const brainsEl = document.getElementById("top-brains-list");
      if (brainsEl) {
        const list = d.top_brains || [];
        brainsEl.innerHTML = list.length
          ? list.map((b, i) => `
              <div class="ev-row">
                <strong>#${i + 1} (${b.share_pct}% • ${b.count} cá thể)</strong>
                <div class="muted"><code>${b.sequence}</code></div>
              </div>
            `).join("")
          : `<p class="muted">Chưa có sinh vật sống để thống kê bản năng.</p>`;
      }

      const gov = d.governor || {};
      const govPill = document.getElementById("gov-verdict-pill");
      const govKpis = document.getElementById("gov-detail-kpis");
      const subBox = document.getElementById("subtypes-chips");
      const traitBox = document.getElementById("traits-chips");
      if (govPill) govPill.textContent = gov.regime_vi || "🔬 Bộ Tự Cân Bằng Sẵn Sàng";
      if (govKpis) {
        govKpis.innerHTML = `
          <div class="mini-stat"><span>Điểm nền → Hiện tại</span><strong>${gov.baseline_score ?? 0} → ${gov.current_score ?? 0} (${(gov.score_delta ?? 0) >= 0 ? "+" : ""}${gov.score_delta ?? 0})</strong></div>
          <div class="mini-stat"><span>Tự kiểm thử Đạt / Lỗi</span><strong>${gov.passed_self_tests ?? 0} / ${gov.failed_self_tests ?? 0}</strong></div>
          <div class="mini-stat"><span>Lần can thiệp căng</span><strong>${gov.interventions_total ?? 0} lần</strong></div>
          <div class="mini-stat"><span>Hồi sinh giống ưu tú</span><strong>${gov.elites_revived_total ?? 0} đợt</strong></div>
          <div class="mini-stat"><span>Nhánh ngẫu nhiên đã thả</span><strong>${gov.branches_injected_total ?? 0} nhánh</strong></div>
          <div class="mini-stat"><span>Tỷ lệ loài thống trị</span><strong>${gov.dominant_share_pct ?? 0}%</strong></div>
        `;
      }
      if (subBox) {
        const subs = d.matter_subtypes || [];
        subBox.innerHTML = subs.length
          ? subs.map((s) => `<span class="op-chip">.${s.ext}${s.sub !== "BASE" ? `_${String(s.sub).toLowerCase()}` : ""}: ${s.cnt}</span>`).join("")
          : `<span class="muted">Chưa có dữ liệu hậu tố</span>`;
      }
      if (traitBox) {
        const tr = Object.entries(d.emergent_traits || {});
        traitBox.innerHTML = tr.length
          ? tr.slice(0, 18).map(([k, v]) => {
              const info = global.GodEyeApi.getTraitInfo(k);
              return `<span class="trait-chip-active" title="${info.desc_vi || ""}">${info.name_vi || k}: <b>${v}</b></span>`;
            }).join("")
          : `<span class="muted">Đang chờ đột biến thuộc tính mới...</span>`;
      }
    }

    _renderTraitsAtlas(d) {
      const grid = document.getElementById("traits-atlas-grid");
      const badge = document.getElementById("traits-atlas-badge");
      if (!grid) return;
      const catalog = d.trait_catalog || global.GodEyeApi.getTraitsCatalogCached() || { total: 320, families: [], traits: [] };
      const counts = d.emergent_traits || {};
      const total = Number(d.traits_catalog_total || catalog.total || 320);
      const emerged = Object.keys(counts).length;
      if (badge) badge.textContent = `${emerged} / ${total} thuộc tính đang biểu hiện`;

      const q = (document.getElementById("traits-atlas-search")?.value || "").toLowerCase().trim();
      const mode = document.getElementById("traits-atlas-filter")?.value || "all";

      const byFam = new Map();
      for (const fam of (catalog.families || [])) {
        byFam.set(fam.key, { label: fam.label_vi, items: [] });
      }
      for (const t of (catalog.traits || [])) {
        if (!byFam.has(t.family)) byFam.set(t.family, { label: t.family_vi || t.family, items: [] });
        byFam.get(t.family).items.push(t);
      }

      const cards = [];
      for (const grp of byFam.values()) {
        const activeInFam = grp.items.filter((t) => Number(counts[t.key] || 0) > 0).length;
        const shown = grp.items.filter((t) => {
          const cnt = Number(counts[t.key] || 0);
          if (mode === "active" && cnt <= 0) return false;
          if (mode === "dormant" && cnt > 0) return false;
          if (q && !(`${t.name_vi} ${t.key} ${t.desc_vi} ${grp.label}`.toLowerCase().includes(q))) return false;
          return true;
        });
        if (!shown.length) continue;
        const chips = shown.map((t) => {
          const cnt = Number(counts[t.key] || 0);
          const title = `${t.name_vi} (${t.key}, tối đa Lv.${t.max_lvl}): ${t.desc_vi}`;
          if (cnt > 0) {
            return `<span class="trait-chip-active" title="${title.replace(/"/g, "&quot;")}">${t.name_vi} <b>(${cnt})</b></span>`;
          }
          return `<span class="trait-chip-dormant" title="${title.replace(/"/g, "&quot;")}">${t.name_vi}</span>`;
        }).join("");
        cards.push(`
          <div class="trait-family-box">
            <div class="trait-family-head">
              <span>${grp.label}</span>
              <span class="muted">${activeInFam}/${grp.items.length}</span>
            </div>
            <div class="chip-row">${chips}</div>
          </div>
        `);
      }
      grid.innerHTML = cards.length ? cards.join("") : `<p class="muted">Không tìm thấy thuộc tính khớp bộ lọc hiện tại.</p>`;
    }

    _renderCharts(d) {
      const hist = d.history || [];
      drawLineChart(
        document.getElementById("chart-trophic"),
        [
          { label: "Ăn cỏ", color: "#34d399", get: (r) => r.herbivores },
          { label: "Ăn thịt", color: "#f43f5e", get: (r) => r.predators },
          { label: "Dọn xác", color: "#f59e0b", get: (r) => r.scavengers },
          { label: "Lọc cơ chất", color: "#c084fc", get: (r) => r.waste_eaters },
          { label: "Thức ăn", color: "#38bdf8", get: (r) => r.food_count },
        ],
        hist
      );
      drawLineChart(
        document.getElementById("chart-energy"),
        [{ label: "Tổng Năng Lượng", color: "#38bdf8", get: (r) => r.total_energy }],
        hist
      );
      drawLineChart(
        document.getElementById("chart-shannon"),
        [
          { label: "Số loài", color: "#c084fc", get: (r) => r.species_count },
          { label: "Số tế bào", color: "#34d399", get: (r) => r.cells },
        ],
        hist
      );

      // Rich 8-bar Evolutionary & Cognitive Complexity summary on chart-dna # [ALIFE-V6-UI]
      const dnaC = document.getElementById("chart-dna");
      if (dnaC) {
        const rect = dnaC.getBoundingClientRect();
        dnaC.width = Math.max(280, rect.width || 380);
        dnaC.height = Math.max(220, rect.height || 235);
        const ctx = dnaC.getContext("2d");
        const pal = global.GodEyeTheme.palette();
        ctx.fillStyle = pal.chartBg;
        ctx.fillRect(0, 0, dnaC.width, dnaC.height);
        const cx = d.dna_complexity || {};
        const emergedN = Object.keys(d.emergent_traits || {}).length;
        const totT = Number(d.traits_catalog_total || 320);
        const bars = [
          { lbl: `Thị giác TB (${cx.avg_vision ?? 0}/3)`, pct: ((cx.avg_vision || 0) / 3) * 100, col: "#38bdf8" },
          { lbl: `Max AP TB (${cx.avg_max_ap ?? 1}/5)`, pct: ((cx.avg_max_ap || 0) / 5) * 100, col: "#34d399" },
          { lbl: `Hiệu suất TB (${cx.avg_efficiency_pct ?? 0}%)`, pct: cx.avg_efficiency_pct || 0, col: "#a855f7" },
          { lbl: `Trí tuệ IQ TB (${cx.avg_iq ?? 0}/100 • Max ${cx.max_iq ?? 0})`, pct: cx.avg_iq || 0, col: "#22d3ee" },
          { lbl: `Tư duy điều kiện IF_* (${cx.conditional_brain_pct ?? 0}%)`, pct: cx.conditional_brain_pct || 0, col: "#10b981" },
          { lbl: `Độ phủ Thuộc tính (${emergedN}/${totT})`, pct: (emergedN * 100) / Math.max(1, totT), col: "#ec4899" },
          { lbl: `Có gen DIG (${cx.dig_gene_pct ?? 0}%)`, pct: cx.dig_gene_pct || 0, col: "#f59e0b" },
          { lbl: `Có độc Toxic (${cx.toxic_pct ?? 0}%)`, pct: cx.toxic_pct || 0, col: "#f43f5e" },
        ];
        const stepY = Math.floor((dnaC.height - 14) / bars.length);
        bars.forEach((b, idx) => {
          const y = 14 + idx * stepY;
          ctx.fillStyle = pal.chartText;
          ctx.font = "10.5px system-ui";
          ctx.fillText(b.lbl, 12, y);
          ctx.fillStyle = pal.chartGrid;
          ctx.fillRect(12, y + 4, dnaC.width - 24, 7);
          ctx.fillStyle = b.col;
          ctx.fillRect(12, y + 4, ((dnaC.width - 24) * Math.min(100, b.pct)) / 100, 7);
        });
      }

      drawLineChart(
        document.getElementById("chart-waste"),
        [
          { label: ".dung", color: "#f59e0b", get: (r) => r.dung_count },
          { label: "Rác trơ", color: "#c084fc", get: (r) => r.inert_count },
          { label: ".virx (×10)", color: "#f43f5e", get: (r) => Number(r.virx_count || 0) * 10 },
        ],
        hist,
        (row) => `Tick ${row.tick}: .dung=${row.dung_count}, Rác trơ=${row.inert_count}, .virx=${row.virx_count}`
      );
    }
  }

  global.TabAnalytics = TabAnalytics;
})(window);
