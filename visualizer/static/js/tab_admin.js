// Tab 5: Safe 2-Step Reset, Snapshot .zip Manager, Climate/Disaster & Event Timeline [ALIFE-V2-T036..T037]
(function (global) {
  "use strict";

  class TabAdmin {
    constructor(lineageTab) {
      this.lineageTab = lineageTab;
      this._bindControls();
    }

    _bindControls() {
      const armBtn = document.getElementById("btn-reset-arm");
      const step1 = document.getElementById("reset-step1");
      const step2 = document.getElementById("reset-step2");
      const confirmBtn = document.getElementById("btn-reset-confirm");
      const cancelBtn = document.getElementById("btn-reset-cancel");

      if (armBtn && step1 && step2) {
        armBtn.onclick = () => {
          step1.classList.add("hidden");
          step2.classList.remove("hidden");
        };
      }
      if (cancelBtn && step1 && step2) {
        cancelBtn.onclick = () => {
          step2.classList.add("hidden");
          step1.classList.remove("hidden");
        };
      }
      if (confirmBtn && step1 && step2) {
        confirmBtn.onclick = async () => {
          step2.classList.add("hidden");
          step1.classList.remove("hidden");
          const autoBk = document.getElementById("chk-reset-backup")?.checked !== false;
          const mode = document.getElementById("sel-reset-mode")?.value || "random";
          const count = Number(document.getElementById("inp-reset-count")?.value || 24);
          const geneIds = this.lineageTab ? Array.from(this.lineageTab.selectedGeneIds).slice(0, 4) : [];
          if (mode === "gene_bank" && !geneIds.length) {
            global.GodEyeApi.showToast("Chưa chọn nhánh Gen ở Tab 2 — sẽ dùng Thủy tổ ngẫu nhiên!", false);
          }
          try {
            await global.GodEyeApi.sendCommand("RESET_UNIVERSE", {
              auto_backup: autoBk,
              seed_mode: geneIds.length && mode === "gene_bank" ? "gene_bank" : "random",
              gene_ids: geneIds,
              seed_count: count,
            });
            global.GodEyeApi.showToast("Đã thực hiện Reset Vũ Trụ (Tick = 0, ΔE = 0)!");
            setTimeout(() => this.refresh(), 500);
          } catch (err) {
            global.GodEyeApi.showToast(err.message, true);
          }
        };
      }

      const cmdMap = [
        ["btn-adm-food", "RAIN_FOOD", { count: 40, energy: 100 }, "Đã rải mưa 40 gói .food!"],
        ["btn-adm-selftest", "TRIGGER_SELF_TEST", {}, "Đã kích hoạt chu kỳ Tự Kiểm Thử (0 Can Thiệp)!"],
        ["btn-adm-mutant", "INJECT_MUTANT_BRANCH", { role: "auto", count: 3 }, "Đã thả nhánh tiến hóa ngẫu nhiên mới + cơ chất!"],
        ["btn-adm-revive", "REVIVE_BEST_ELITE", { role: "any", count: 4 }, "Đã hồi sinh giống ưu tú điểm cao nhất!"],
        ["btn-adm-rescue", "RESCUE_STRANDED", {}, "Đã giải cứu cá thể kẹt, thu hồi thức ăn thiu & đồng bộ DB!"],
        ["btn-adm-winter", "SET_CLIMATE", { season: "WINTER", duration: 200 }, "Đã ép Mùa Đông (200 ticks, lưu bền vững)!"],
        ["btn-adm-spring", "SET_CLIMATE", { season: "SPRING", duration: 200 }, "Đã ép Mùa Xuân (200 ticks, lưu bền vững)!"],
        ["btn-adm-drought", "SET_CLIMATE", { season: "DROUGHT", duration: 180 }, "Đã ép Hạn Hán (180 ticks, lưu bền vững)!"],
        ["btn-adm-climate-auto", "SET_CLIMATE", { season: "AUTO" }, "Đã trả Khí hậu về chu kỳ Tự động!"],
        ["btn-adm-ice", "TRIGGER_ICE_AGE", { active: true }, "Đã bật Kỷ Băng Hà thử nghiệm (BMR x10, lưu bền vững)!"],
        ["btn-adm-ice-off", "TRIGGER_ICE_AGE", { active: false }, "Đã tắt Kỷ Băng Hà ép buộc!"],
        ["btn-adm-collapse", "COLLAPSE_FOLDER", {}, "Đã kích hoạt đánh sập 1 hang + Buffer 1.000!"],
      ];
      for (const [id, cmd, payload, msg] of cmdMap) {
        const el = document.getElementById(id);
        if (el) {
          el.onclick = async () => {
            try {
              await global.GodEyeApi.sendCommand(cmd, payload);
              global.GodEyeApi.showToast(msg);
            } catch (err) {
              global.GodEyeApi.showToast(err.message, true);
            }
          };
        }
      }

      const applyTune = document.getElementById("btn-apply-tuning");
      if (applyTune) {
        applyTune.onclick = async () => {
          try {
            await global.GodEyeApi.sendCommand("UPDATE_LIVE_SETTINGS", {
              tick_rate_ms: Number(document.getElementById("inp-tune-delay").value || 50),
              mutation_rate_pct: Number(document.getElementById("inp-tune-mut").value || 3),
              food_spawn_per_biome: Number(document.getElementById("inp-tune-food").value || 3),
            });
            global.GodEyeApi.showToast("Đã cập nhật tham số sống theo thời gian thực!");
          } catch (err) {
            global.GodEyeApi.showToast(err.message, true);
          }
        };
      }

      const snapBtn = document.getElementById("btn-snap-now");
      if (snapBtn) {
        snapBtn.onclick = async () => {
          try {
            await global.GodEyeApi.createSnapshot();
            global.GodEyeApi.showToast("Đã gửi lệnh tạo Snapshot .zip nguyên tử!");
            setTimeout(() => this.refresh(), 600);
          } catch (err) {
            global.GodEyeApi.showToast(err.message, true);
          }
        };
      }

      const evFilter = document.getElementById("sel-event-filter");
      if (evFilter) evFilter.onchange = () => this.refreshEvents();

      this._bindLab5000Controls();
    }

    _bindLab5000Controls() {
      const runBtn = document.getElementById("btn-run-lab5000");
      const cleanBtn = document.getElementById("btn-lab-cleanup");
      if (cleanBtn) {
        cleanBtn.onclick = async () => {
          try {
            const res = await fetch("/api/lab/cleanup", { method: "POST" }).then((r) => r.json());
            global.GodEyeApi.showToast(`Đã dọn ${res.removed_items} mục tạm (${res.freed_mb} MB) • Ổ C còn ${res.disk_free_gb} GB`);
          } catch (err) {
            global.GodEyeApi.showToast(err.message, true);
          }
        };
      }
      if (runBtn) {
        runBtn.onclick = async () => {
          const govOn = document.getElementById("chk-lab-gov")?.checked !== false;
          const seedVal = Number(document.getElementById("inp-lab-seed")?.value || 2026);
          try {
            const res = await fetch("/api/lab/run-5000", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ ticks: 5000, seed: seedVal, governor_enabled: govOn }),
            }).then((r) => r.json());
            global.GodEyeApi.showToast(res.started ? "Đang chạy Lab 5.000 ticks + tự dọn rác sau khi xong..." : (res.detail || "Lab đang chạy"));
            this._pollLab5000();
          } catch (err) {
            global.GodEyeApi.showToast(err.message, true);
          }
        };
      }
    }

    async _pollLab5000() {
      try {
        const st = await fetch("/api/lab/status").then((r) => r.json());
        const statusEl = document.getElementById("lab5k-status");
        const preEl = document.getElementById("lab5k-preview");
        if (statusEl) {
          statusEl.textContent = st.running
            ? `⏳ Đang chạy ${st.ticks} ticks (${st.elapsed_s}s)...`
            : (st.error ? `❌ Lỗi: ${st.error}` : (st.report_exists ? "✅ Đã có báo cáo .txt mới nhất" : "Sẵn sàng"));
        }
        if (preEl && st.report_text) preEl.textContent = st.report_text;
        if (st.running) setTimeout(() => this._pollLab5000(), 1800);
      } catch (_err) {
        // Ignore transient poll errors
      }
    }

    syncServerControls(ctrl) {
      if (!ctrl || typeof ctrl !== "object") return;
      const setIfIdle = (id, val) => {
        const el = document.getElementById(id);
        if (el && val !== null && val !== undefined && document.activeElement !== el) {
          el.value = String(val);
        }
      };
      setIfIdle("inp-tune-delay", ctrl.tick_rate_ms);
      setIfIdle("inp-tune-mut", ctrl.mutation_rate_pct);
      setIfIdle("inp-tune-food", ctrl.food_spawn_per_biome);

      const stEl = document.getElementById("admin-controls-status");
      if (stEl) {
        const runStr = ctrl.is_paused ? "⏸️ Đang tạm dừng" : "▶️ Đang chạy nền";
        const spdStr = `⚡ Tốc độ ${ctrl.speed_multiplier || 1}x`;
        const delayStr = ctrl.tick_rate_ms != null ? `${ctrl.tick_rate_ms}ms` : "Mặc định";
        const mutStr = ctrl.mutation_rate_pct != null ? `${ctrl.mutation_rate_pct}%` : "Tự động";
        const foodStr = ctrl.food_spawn_per_biome != null ? `${ctrl.food_spawn_per_biome}/hang` : "Tự động";
        const climStr = ctrl.climate_override ? `Ép ${ctrl.climate_override}` : "Tự động";
        const iceStr = ctrl.forced_ice_age ? " • 🧊 Kỷ Băng Hà BẬT" : "";
        stEl.textContent = `🔒 Trạng thái lưu máy chủ: ${runStr} • ${spdStr} • Nhịp ${delayStr} • Đột biến ${mutStr} • Thức ăn ${foodStr} • Khí hậu ${climStr}${iceStr}`;
      }
    }

    async refresh() {
      await Promise.all([
        this.refreshSnapshots(),
        this.refreshEvents(),
        this._pollLab5000(),
        global.GodEyeApi.getControls().then((r) => this.syncServerControls(r.controls)).catch(() => {}),
      ]);
    }

    async refreshSnapshots() {
      const list = document.getElementById("snapshots-list");
      if (!list) return;
      try {
        const res = await global.GodEyeApi.getSnapshots();
        const items = res.items || [];
        if (!items.length) {
          list.innerHTML = `<p class="muted">Chưa có bản sao lưu .zip nào trong Ecosystem_Backup/.</p>`;
          return;
        }
        list.innerHTML = "";
        for (const s of items) {
          const row = document.createElement("div");
          row.className = "snap-row";
          row.innerHTML = `
            <div>
              <strong>📦 ${s.filename}</strong>
              <div class="muted">Tick ${s.tick} • ${s.size_kb} KB</div>
            </div>
            <div class="toolbar">
              <a class="btn-mini" href="/api/snapshots/${encodeURIComponent(s.filename)}/download">⬇️ Tải về</a>
              <button class="btn-mini btn-rest">♻️ Khôi phục nóng</button>
            </div>
          `;
          row.querySelector(".btn-rest").onclick = async () => {
            try {
              await global.GodEyeApi.sendCommand("RECOVER_SNAPSHOT", { zip_filename: s.filename });
              global.GodEyeApi.showToast(`Đã gửi lệnh khôi phục nóng từ ${s.filename}!`);
            } catch (err) {
              global.GodEyeApi.showToast(err.message, true);
            }
          };
          list.appendChild(row);
        }
      } catch (err) {
        global.GodEyeApi.showToast(err.message, true);
      }
    }

    async refreshEvents() {
      const box = document.getElementById("events-list");
      if (!box) return;
      try {
        const cat = document.getElementById("sel-event-filter")?.value || "";
        const res = await global.GodEyeApi.getEvents(cat);
        const items = res.items || [];
        if (!items.length) {
          box.innerHTML = `<p class="muted">Chưa có biến cố nào theo bộ lọc.</p>`;
          return;
        }
        box.innerHTML = items.map((ev) => `
          <div class="ev-row">
            <div><strong>[Tick ${ev.tick}] ${ev.category}</strong> — ${ev.title}</div>
          </div>
        `).join("");
      } catch (err) {
        global.GodEyeApi.showToast(err.message, true);
      }
    }
  }

  global.TabAdmin = TabAdmin;
})(window);
