// Tab 3: 8 Deep Ecology Metrics + Gridlined Hover Charts [ALIFE-V2-T033]
(function (global) {
  "use strict";

  function drawLineChart(canvas, series, history, titleFmt) {
    if (!canvas) return;
    const parent = canvas.parentElement;
    const rawW = (parent ? parent.clientWidth - 24 : 0) || canvas.getBoundingClientRect().width || 380;
    const cw = Math.max(240, Math.floor(rawW));
    const ch = Math.max(180, Math.floor(canvas.clientHeight || 220));
    canvas.width = cw;
    canvas.height = ch;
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
      this._domainsPopulated = false;
      const search = document.getElementById("traits-atlas-search");
      const filter = document.getElementById("traits-atlas-filter");
      const domSel = document.getElementById("traits-atlas-domain");
      if (search) search.addEventListener("input", () => { if (this._lastData) this._renderTraitsAtlas(this._lastData); });
      if (filter) filter.addEventListener("change", () => { if (this._lastData) this._renderTraitsAtlas(this._lastData); });
      if (domSel) domSel.addEventListener("change", () => { if (this._lastData) this._renderTraitsAtlas(this._lastData); });
      window.addEventListener("resize", () => { if (this._lastData) this._renderCharts(this._lastData); });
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
        const sh = d.shannon || {}, vr = d.vital_rates_100t || {}, dc = d.depth_and_caves || {}, cx = d.dna_complexity || {}, cs = d.corridors_summary || {};
        kpisEl.innerHTML = `
          <div class="mini-stat"><span>Shannon H'</span><strong>${sh.h_index ?? 0}</strong></div>
          <div class="mini-stat"><span>Phức hợp Hệ Gen (GCI)</span><strong>${cx.avg_gci ?? 0} / ${cx.max_gci ?? 0}</strong></div>
          <div class="mini-stat"><span>Trí tuệ IQ (TB / Max)</span><strong>${cx.avg_iq ?? 0} / ${cx.max_iq ?? 0}</strong></div>
          <div class="mini-stat"><span>Allele sống / Đã khám phá</span><strong>${d.traits_emerged_count ?? 0} / ${d.discovered_traits_count ?? 0} (1.024)</strong></div>
          <div class="mini-stat"><span>Lĩnh vực &amp; Hợp lực Gen</span><strong>${d.active_domains_count ?? 0}/32 • ${Object.keys(d.active_synergies || {}).length}/24</strong></div>
          <div class="mini-stat"><span>Hành lang chéo / Lưu lượng</span><strong>${cs.active_corridors ?? 0} • ${cs.corridor_flux_total ?? 0}</strong></div>
          <div class="mini-stat"><span>HGT Plasmid / Lai Giao Thoa</span><strong>${cs.hgt_transfers_total ?? 0} • ${cs.hybrid_births_total ?? 0}</strong></div>
          <div class="mini-stat"><span>Thế hệ Max / Sinh-Tử (100t)</span><strong>Gen ${dc.max_generation ?? 0} • +${vr.births_net ?? 0}/-${vr.deaths_net ?? 0}</strong></div>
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
        const tr = Object.entries(d.emergent_traits || {}).sort((a, b) => b[1] - a[1]);
        traitBox.innerHTML = tr.length
          ? tr.slice(0, 18).map(([k, v]) => {
              const info = global.GodEyeApi.getTraitInfo(k);
              return `<span class="trait-chip-active" title="${info.desc_vi || ""}">${info.name_vi || k}: <b>${v}</b></span>`;
            }).join("")
          : `<span class="muted">Đang chờ đột biến allele mới...</span>`;
      }

      // Render Ecotone Corridors, HGT & Epistasis Synergies Studio Card [ALIFE-V8-UI]
      const cs = d.corridors_summary || {};
      const synMap = d.active_synergies || {};
      const synCat = d.synergies_catalog || [];
      const synBadge = document.getElementById("synergy-summary-badge");
      if (synBadge) synBadge.textContent = `${Object.keys(synMap).length} / ${synCat.length || 24} phức hệ hợp lực đang hoạt động`;
      const ecoKpis = document.getElementById("ecotone-hgt-kpis");
      if (ecoKpis) {
        ecoKpis.innerHTML = `
          <div class="mini-stat"><span>Vùng Giao Thoa (Ecotone)</span><strong>${cs.ecotone_bridges ?? 0} cầu</strong></div>
          <div class="mini-stat"><span>Liên Kết Chéo Cùng Tầng</span><strong>${cs.same_tier_bridges ?? 0} cầu</strong></div>
          <div class="mini-stat"><span>Hầm Xuyên Tầng / Đào Thông</span><strong>${cs.cross_tier_tunnels ?? 0} • ${cs.bio_excavated_tunnels ?? 0}</strong></div>
          <div class="mini-stat"><span>Tổng Lưu Lượng Vượt Cầu</span><strong>${cs.corridor_flux_total ?? 0} lượt</strong></div>
          <div class="mini-stat"><span>Chuyển Gen Ngang (HGT)</span><strong>${cs.hgt_transfers_total ?? 0} ca</strong></div>
          <div class="mini-stat"><span>Plasmid .plsm Đang Sống</span><strong>${cs.plsm_live_count ?? 0} bào tử</strong></div>
          <div class="mini-stat"><span>Con Lai Chéo Giao Thoa</span><strong>${cs.hybrid_births_total ?? 0} cá thể</strong></div>
          <div class="mini-stat"><span>Lưỡng/Tam bội &amp; GRN</span><strong>${d.dna_complexity?.polyploid_pct ?? 0}% • ${d.dna_complexity?.grn_switch_pct ?? 0}%</strong></div>
        `;
      }
      const synChipsEl = document.getElementById("active-synergies-chips");
      if (synChipsEl) {
        const activeList = synCat.filter((s) => Number(synMap[s.id] || 0) > 0).sort((a, b) => (synMap[b.id] || 0) - (synMap[a.id] || 0));
        synChipsEl.innerHTML = activeList.length
          ? activeList.map((s) => `<span class="synergy-chip" title="${(s.desc_vi || "").replace(/"/g, "&quot;")}">✨ ${s.name_vi} <b>(${synMap[s.id]})</b></span>`).join("")
          : `<span class="muted">Đang tích lũy tổ hợp đa lĩnh vực để mở khóa hợp lực Epistasis...</span>`;
      }
      const pwEl = document.getElementById("pathways-chips");
      if (pwEl) {
        const pws = Object.entries(d.pathways || {}).sort((a, b) => b[1] - a[1]);
        pwEl.innerHTML = pws.length
          ? pws.map(([k, v]) => `<span class="ecotone-pill">${k}: <b>${v}</b></span>`).join("")
          : `<span class="muted">Đang chờ phân hóa con đường chuyển hóa...</span>`;
      }
    }

    _renderTraitsAtlas(d) {
      const grid = document.getElementById("traits-atlas-grid");
      const badge = document.getElementById("traits-atlas-badge");
      if (!grid) return;
      const cached = global.GodEyeApi.getTraitsCatalogCached();
      const rawTraits = (cached && cached.traits && cached.traits.length) ? cached.traits : (Array.isArray(d.trait_catalog) ? d.trait_catalog : []);
      const famMap = (cached && cached.families && !Array.isArray(cached.families)) ? cached.families : {};
      const counts = d.emergent_traits || {};
      const discoveredSet = new Set(d.discovered_traits || Object.keys(counts));
      const total = Number(d.traits_catalog_total || rawTraits.length || 1024);
      const emerged = Object.keys(counts).length;
      const domCnt = Number(d.active_domains_count || 0);
      if (badge) badge.textContent = `${emerged} / ${total} allele đang biểu hiện • ${discoveredSet.size} đã tiến hóa • ${domCnt}/32 lĩnh vực`;

      const domSel = document.getElementById("traits-atlas-domain");
      if (domSel && !this._domainsPopulated && rawTraits.length) {
        const seen = new Map();
        for (const t of rawTraits) {
          if (!seen.has(t.family)) seen.set(t.family, t.family_vi || famMap[t.family] || t.family);
        }
        for (const [fk, fl] of seen.entries()) {
          const opt = document.createElement("option");
          opt.value = fk;
          opt.textContent = fl;
          domSel.appendChild(opt);
        }
        this._domainsPopulated = true;
      }

      const q = (document.getElementById("traits-atlas-search")?.value || "").toLowerCase().trim();
      const mode = document.getElementById("traits-atlas-filter")?.value || "active";
      const domFilter = domSel?.value || "all";

      const byFam = new Map();
      for (const t of rawTraits) {
        if (domFilter !== "all" && t.family !== domFilter) continue;
        if (!byFam.has(t.family)) byFam.set(t.family, { label: t.family_vi || famMap[t.family] || t.family, items: [] });
        byFam.get(t.family).items.push(t);
      }

      const cards = [];
      for (const grp of byFam.values()) {
        const activeInFam = grp.items.filter((t) => Number(counts[t.key] || 0) > 0).length;
        const discInFam = grp.items.filter((t) => discoveredSet.has(t.key)).length;
        const shown = grp.items.filter((t) => {
          const cnt = Number(counts[t.key] || 0);
          const disc = discoveredSet.has(t.key);
          if (mode === "active" && cnt <= 0) return false;
          if (mode === "discovered" && !disc) return false;
          if (mode === "dormant" && disc) return false;
          if (q && !(`${t.name_vi} ${t.key} ${t.desc_vi} ${grp.label}`.toLowerCase().includes(q))) return false;
          return true;
        });
        if (!shown.length) continue;
        const chips = shown.map((t) => {
          const cnt = Number(counts[t.key] || 0);
          const disc = discoveredSet.has(t.key);
          const title = `${t.name_vi} (${t.key}, Lv.${t.max_level || t.max_lvl || 2}): ${t.desc_vi}`;
          if (cnt > 0) {
            return `<span class="trait-chip-active" title="${title.replace(/"/g, "&quot;")}">${t.name_vi} <b>(${cnt})</b></span>`;
          }
          if (disc) {
            return `<span class="trait-chip-history" title="${title.replace(/"/g, "&quot;")}">${t.name_vi}</span>`;
          }
          return `<span class="trait-chip-dormant" title="${title.replace(/"/g, "&quot;")}">${t.name_vi}</span>`;
        }).join("");
        cards.push(`
          <div class="trait-family-box">
            <div class="trait-family-head">
              <span>${grp.label}</span>
              <span class="muted">Sống ${activeInFam} • Đã có ${discInFam}/${grp.items.length}</span>
            </div>
            <div class="chip-row">${chips}</div>
          </div>
        `);
      }
      grid.innerHTML = cards.length ? cards.join("") : `<p class="muted">Không tìm thấy allele khớp bộ lọc hiện tại.</p>`;
    }

    _renderCharts(d) {
      const hist = d.history || [];
      drawLineChart(
        document.getElementById("chart-trophic"),
        [
          { label: "Ăn thực vật", color: "#34d399", get: (r) => r.herbivores },
          { label: "Ăn thịt", color: "#f43f5e", get: (r) => r.predators },
          { label: "Hoại sinh", color: "#f59e0b", get: (r) => r.scavengers },
          { label: "Hóa khoáng", color: "#c084fc", get: (r) => r.waste_eaters },
          { label: "Dưỡng chất", color: "#38bdf8", get: (r) => r.food_count },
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

      // 9-bar Scientific Genome Complexity Index (GCI) & 1,024-Allele Telemetry # [ALIFE-V8-UI]
      const dnaC = document.getElementById("chart-dna");
      if (dnaC) {
        const parent = dnaC.parentElement;
        const cw = Math.max(240, Math.floor((parent ? parent.clientWidth - 24 : 0) || dnaC.getBoundingClientRect().width || 380));
        dnaC.width = cw;
        dnaC.height = Math.max(240, Math.floor(dnaC.clientHeight || 255));
        const ctx = dnaC.getContext("2d");
        const pal = global.GodEyeTheme.palette();
        ctx.fillStyle = pal.chartBg;
        ctx.fillRect(0, 0, dnaC.width, dnaC.height);
        const cx = d.dna_complexity || {};
        const emergedN = Object.keys(d.emergent_traits || {}).length;
        const discN = Number(d.discovered_traits_count || emergedN);
        const totT = Number(d.traits_catalog_total || 1024);
        const domN = Number(d.active_domains_count || 0);
        const bars = [
          { lbl: `Phức hợp Hệ Gen GCI (${cx.avg_gci ?? 0}/100 • Max ${cx.max_gci ?? 0})`, pct: cx.avg_gci || 0, col: "#2dd4bf" },
          { lbl: `Trí tuệ Nhận thức IQ (${cx.avg_iq ?? 0}/100 • Max ${cx.max_iq ?? 0})`, pct: cx.avg_iq || 0, col: "#22d3ee" },
          { lbl: `Thị giác TB (${cx.avg_vision ?? 0}/3) • Max AP (${cx.avg_max_ap ?? 1}/5)`, pct: (((cx.avg_vision || 0) / 3) * 50 + ((cx.avg_max_ap || 0) / 5) * 50), col: "#38bdf8" },
          { lbl: `Đa bội 2n/3n (${cx.polyploid_pct ?? 0}%) • Công tắc GRN (${cx.grn_switch_pct ?? 0}%)`, pct: Math.max(cx.polyploid_pct || 0, cx.grn_switch_pct || 0), col: "#a855f7" },
          { lbl: `Phủ 32 Lĩnh vực (${domN}/32) • Hợp lực TB (${cx.avg_synergies_per_cell ?? 0})`, pct: (domN * 100) / 32, col: "#34d399" },
          { lbl: `Phủ Allele sống/lịch sử (${emergedN} / ${discN} trên ${totT})`, pct: (discN * 100) / Math.max(1, totT), col: "#ec4899" },
          { lbl: `Tư duy điều kiện IF_* (${cx.conditional_brain_pct ?? 0}%)`, pct: cx.conditional_brain_pct || 0, col: "#10b981" },
          { lbl: `Gen Kiến Tạo Địa Đạo DIG (${cx.dig_gene_pct ?? 0}%)`, pct: cx.dig_gene_pct || 0, col: "#f59e0b" },
          { lbl: `Độc tính Sinh hóa (${cx.toxic_pct ?? 0}%)`, pct: cx.toxic_pct || 0, col: "#f43f5e" },
        ];
        const stepY = Math.floor((dnaC.height - 14) / bars.length);
        bars.forEach((b, idx) => {
          const y = 14 + idx * stepY;
          ctx.fillStyle = pal.chartText;
          ctx.font = "10.5px system-ui";
          ctx.fillText(b.lbl, 10, y);
          ctx.fillStyle = pal.chartGrid;
          ctx.fillRect(10, y + 4, dnaC.width - 20, 6);
          ctx.fillStyle = b.col;
          ctx.fillRect(10, y + 4, ((dnaC.width - 20) * Math.min(100, Math.max(0, b.pct))) / 100, 6);
        });
      }

      drawLineChart(
        document.getElementById("chart-waste"),
        [
          { label: "Phân rã .dung", color: "#f59e0b", get: (r) => r.dung_count },
          { label: "Khoáng trơ", color: "#c084fc", get: (r) => r.inert_count },
          { label: "Thực khuẩn .virx (×10)", color: "#f43f5e", get: (r) => Number(r.virx_count || 0) * 10 },
        ],
        hist,
        (row) => `Tick ${row.tick}: .dung=${row.dung_count}, Cơ chất trơ=${row.inert_count}, .virx=${row.virx_count}`
      );
    }
  }

  global.TabAnalytics = TabAnalytics;
})(window);
