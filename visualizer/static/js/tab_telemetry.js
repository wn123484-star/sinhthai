// Tab 4: Real Browser FPS/Frame-Time + Backend CPU/RAM/Phase Timings/WAL/IceAge [ALIFE-V2-T034..T035]
(function (global) {
  "use strict";

  class TabTelemetry {
    constructor(canvasCtrl) {
      this.canvasCtrl = canvasCtrl;
      this.frameHistory = [];
      this.phaseHistory = [];
      this._bindQualityControls();
    }

    _bindQualityControls() {
      const prefs = global.GodEyeApi.loadUiPrefs();
      const sel = document.getElementById("sel-gfx-quality");
      const trails = document.getElementById("chk-fx-trails");
      const dig = document.getElementById("chk-fx-dig");
      const glow = document.getElementById("chk-fx-glow");
      if (sel && this.canvasCtrl) {
        if (prefs.gfxQuality) {
          sel.value = prefs.gfxQuality;
          this.canvasCtrl.gfxQuality = prefs.gfxQuality;
          this.canvasCtrl._emitLod();
        }
        sel.onchange = () => {
          this.canvasCtrl.gfxQuality = sel.value;
          global.GodEyeApi.saveUiPref("gfxQuality", sel.value);
          this.canvasCtrl._emitLod();
        };
      }
      const bindFx = (el, key, prop) => {
        if (!el || !this.canvasCtrl) return;
        if (typeof prefs[key] === "boolean") {
          el.checked = prefs[key];
          this.canvasCtrl.fxFlags[prop] = prefs[key];
        }
        el.onchange = () => {
          this.canvasCtrl.fxFlags[prop] = el.checked;
          global.GodEyeApi.saveUiPref(key, el.checked);
        };
      };
      bindFx(trails, "fxTrails", "trails");
      bindFx(dig, "fxDig", "dig");
      bindFx(glow, "fxGlow", "glow");
    }

    pushBrowserFrame(dtMs, entCount) {
      this.frameHistory.push({ dtMs, entCount });
      if (this.frameHistory.length > 90) this.frameHistory.shift();
    }

    async refresh() {
      try {
        const t = await global.GodEyeApi.getTelemetry();
        this.phaseHistory.push(t);
        if (this.phaseHistory.length > 40) this.phaseHistory.shift();
        this._renderBrowserStats();
        this._renderBackendStats(t);
        this._renderStorageBars(t);
        this._renderAutoTuner(t);
      } catch (err) {
        global.GodEyeApi.showToast(`Lỗi tải thông số hiệu năng: ${err.message}`, true);
      }
    }

    _renderBrowserStats() {
      const kpis = document.getElementById("tele-browser-kpis");
      const list = this.frameHistory.map((x) => x.dtMs).filter((d) => d > 0);
      const curDt = list.length ? list[list.length - 1] : 16.6;
      const curFps = Math.round(1000 / curDt);
      const avgDt = list.length ? list.reduce((a, b) => a + b, 0) / list.length : 16.6;
      const avgFps = Math.round(1000 / avgDt);
      const sorted = [...list].sort((a, b) => b - a);
      const p99Dt = sorted.length ? sorted[0] : curDt;
      const low1Fps = Math.round(1000 / Math.max(1, p99Dt));
      const entN = this.frameHistory.length ? this.frameHistory[this.frameHistory.length - 1].entCount : 0;

      if (kpis) {
        kpis.innerHTML = `
          <div class="mini-stat"><span>FPS Hiện tại / TB</span><strong>${curFps} / ${avgFps} FPS</strong></div>
          <div class="mini-stat"><span>1% Low FPS</span><strong>${low1Fps} FPS</strong></div>
          <div class="mini-stat"><span>Frame-Time</span><strong>${curDt.toFixed(1)} ms</strong></div>
          <div class="mini-stat"><span>Thực thể đang vẽ</span><strong>${entN}</strong></div>
        `;
      }

      const c = document.getElementById("chart-fps");
      if (!c) return;
      const rect = c.getBoundingClientRect();
      c.width = Math.max(280, rect.width || 380);
      c.height = Math.max(170, rect.height || 220);
      const ctx = c.getContext("2d");
      const pal = global.GodEyeTheme.palette();
      ctx.fillStyle = pal.chartBg;
      ctx.fillRect(0, 0, c.width, c.height);
      if (list.length < 2) return;

      const pad = 28;
      const maxDt = Math.max(35, ...list);
      ctx.strokeStyle = pal.chartGrid;
      const y16 = c.height - pad - (16.6 / maxDt) * (c.height - pad * 1.4);
      ctx.beginPath();
      ctx.moveTo(pad, y16);
      ctx.lineTo(c.width - 10, y16);
      ctx.stroke();
      ctx.fillStyle = pal.chartText;
      ctx.font = "10px system-ui";
      ctx.fillText("Mục tiêu 60 FPS (16.6ms)", pad + 4, Math.max(12, y16 - 4));

      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 2;
      ctx.beginPath();
      list.forEach((dt, i) => {
        const x = pad + (i / (list.length - 1)) * (c.width - pad - 12);
        const y = c.height - pad - (dt / maxDt) * (c.height - pad * 1.4);
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
    }

    _renderBackendStats(t) {
      const kpis = document.getElementById("tele-backend-kpis");
      if (kpis) {
        kpis.innerHTML = `
          <div class="mini-stat"><span>CPU Hệ thống / Engine</span><strong>${t.system_cpu_pct ?? 0}% / ${t.engine_cpu_pct ?? 0}%</strong></div>
          <div class="mini-stat"><span>RAM Engine / GodEye</span><strong>${t.engine_ram_mb ?? 0} / ${t.dashboard_ram_mb ?? 0} MB</strong></div>
          <div class="mini-stat"><span>Tốc độ Tick (TPS)</span><strong>${t.actual_tps ?? 0} TPS (${t.total_tick_ms ?? 0} ms)</strong></div>
          <div class="mini-stat"><span>Truy vấn SQLite / WS</span><strong>${t.query_latency_ms ?? 0} ms • ${t.ws_kbps ?? 0} KB/s</strong></div>
        `;
      }

      const c = document.getElementById("chart-phases");
      if (!c) return;
      const rect = c.getBoundingClientRect();
      c.width = Math.max(280, rect.width || 380);
      c.height = Math.max(170, rect.height || 220);
      const ctx = c.getContext("2d");
      const pal = global.GodEyeTheme.palette();
      ctx.fillStyle = pal.chartBg;
      ctx.fillRect(0, 0, c.width, c.height);

      const h = this.phaseHistory;
      if (!h.length) return;
      const padL = 36, padB = 22, barW = Math.max(6, Math.floor((c.width - padL - 14) / h.length) - 2);
      const maxMs = Math.max(5, ...h.map((r) => (r.phase1_ms || 0) + (r.phase2_ms || 0) + (r.phase3_ms || 0)));

      ctx.font = "10px system-ui";
      ctx.fillStyle = pal.chartText;
      ctx.fillText("Pha 1 (Scan)", 40, 14);
      ctx.fillStyle = "#34d399"; ctx.fillRect(28, 7, 8, 8);
      ctx.fillStyle = pal.chartText;
      ctx.fillText("Pha 2 (Resolve)", 126, 14);
      ctx.fillStyle = "#f59e0b"; ctx.fillRect(114, 7, 8, 8);
      ctx.fillStyle = pal.chartText;
      ctx.fillText("Pha 3 (I/O+WAL)", 226, 14);
      ctx.fillStyle = "#38bdf8"; ctx.fillRect(214, 7, 8, 8);

      const usableH = c.height - padB - 24;
      h.forEach((r, i) => {
        const x = padL + i * (barW + 2);
        let yBot = c.height - padB;
        for (const [val, col] of [[r.phase1_ms || 0, "#34d399"], [r.phase2_ms || 0, "#f59e0b"], [r.phase3_ms || 0, "#38bdf8"]]) {
          const bh = (val / maxMs) * usableH;
          ctx.fillStyle = col;
          ctx.fillRect(x, yBot - bh, barW, bh);
          yBot -= bh;
        }
      });
    }

    _renderStorageBars(t) {
      const box = document.getElementById("tele-storage-bars");
      if (!box) return;
      const files = t.file_count || 0;
      const maxF = t.max_files || 20000;
      const ice = t.ice_age_trigger_files || 19000;
      const fPct = Math.min(100, (files * 100) / maxF);
      const diskPct = t.disk_free_pct ?? 100;
      box.innerHTML = `
        <div class="kv-grid">
          <div class="kv-item"><span>SQLite WAL Buffer</span><strong>${t.wal_size_kb ?? 0} KB</strong></div>
          <div class="kv-item"><span>I/O Disk Ops / Tick</span><strong>${t.io_ops_per_tick ?? 0} lệnh/tick</strong></div>
          <div class="kv-item"><span>Ổ đĩa trống Sandbox</span><strong>${diskPct}% (${t.disk_free_mb ?? 0} MB)</strong></div>
          <div class="kv-item"><span>Trạng thái Kỷ Băng Hà</span><strong>${t.ice_age_active ? "❄️ ĐANG BẬT (BMR x10)" : "Bình thường"}</strong></div>
        </div>
        <div>
          <div class="muted" style="margin-bottom:4px">Tải thực thể: <b>${files}</b> / Kỷ Băng Hà <b>${ice}</b> / Trần cứng <b>${maxF}</b> (${fPct.toFixed(1)}%)</div>
          <div class="prog-track"><div class="prog-fill ${files >= Math.floor(ice * 0.9) ? "danger" : ""}" style="width:${fPct}%"></div></div>
        </div>
      `;
    }

    _renderAutoTuner(t) {
      const box = document.getElementById("tele-autotuner-box");
      if (!box) return;
      const at = t.autotuner || {};
      const wd = t.watchdog || {};
      const modeMap = { BALANCED: "🟢 Cân bằng ổn định", TUNING: "🟡 Đang tự điều chỉnh", THROTTLING: "🔴 Đang tiết lưu tài nguyên" };
      const modeVi = modeMap[at.mode] || "🟢 Đang giám sát";
      const hist = (at.history || []).slice().reverse().map((h) => `<div class="muted">• Tick ${h.tick}: ${h.summary}</div>`).join("");
      const wdLine = wd.checked_at
        ? `Watchdog 24/7: <b>${wd.ok ? "Ổn định" : "Cần kiểm tra"}</b> (${wd.checked_at}) • Ổ đĩa trống: <b>${wd.disk_free_gb ?? "?"} GB</b> (${wd.disk_used_pct ?? "?"}% dùng)`
        : "Watchdog 24/7: Hoạt động khi triển khai dịch vụ nền trên server.";
      box.innerHTML = `
        <div class="kv-grid">
          <div class="kv-item"><span>Trạng thái Auto-Tuner</span><strong>${modeVi}</strong></div>
          <div class="kv-item"><span>Tổng lượt tự chỉnh</span><strong>${at.adjustments_total ?? 0} lượt</strong></div>
          <div class="kv-item"><span>Nhịp Tick / Rơi thức ăn / Đột biến</span><strong>${at.live_tick_rate_ms ?? 50} ms • ${at.live_food_spawn_rate ?? 4}/hang • ${at.live_mutation_rate_pct ?? 3}%</strong></div>
          <div class="kv-item"><span>Hành động gần nhất</span><strong>${at.last_action || "Ổn định"}</strong></div>
        </div>
        <div class="muted">${wdLine}</div>
        ${hist ? `<div style="margin-top:6px">${hist}</div>` : ""}
      `;
    }
  }

  global.TabTelemetry = TabTelemetry;
})(window);
