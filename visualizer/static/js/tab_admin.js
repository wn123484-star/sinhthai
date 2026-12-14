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
        ["btn-adm-food", "RAIN_FOOD", { count: 60, energy: 140 }, "Đã rải mưa 60 gói .food giàu năng lượng!"],
        ["btn-adm-cambrian", "CAMBRIAN_BURST", { waves: 4 }, "Đã kích hoạt Bùng Nổ Kỷ Cambri (+16 sinh vật đa bậc sinh dưỡng, ΔE=0)!"],
        ["btn-adm-ecotone", "OPEN_ECOTONE_BRIDGE", {}, "Đã mở Vùng Chuyển Tiếp Giao Thoa (Ecotone) nối 2 sinh cảnh độc lập!"],
        ["btn-adm-cross-tier", "OPEN_CROSS_TIER_TUNNEL", {}, "Đã mở Hành Lang Xuyên Tầng kết nối chéo các lớp độ sâu!"],
        ["btn-adm-plasmid-wave", "RELEASE_PLASMID_WAVE", { count: 14 }, "Đã phát tán +14 bào tử Plasmid Di Truyền (.plsm) kích hoạt HGT (ΔE=0)!"],
        ["btn-adm-flora-wave", "PLANT_FLORA_WAVE", { count: 12 }, "Đã gieo Sóng Thực Vật (+12 cụm .flor mới, ΔE=0)!"],
        ["btn-adm-virus-wave", "RELEASE_VIRUS_WAVE", { count: 10 }, "Đã thả Làn Sóng Thực Khuẩn Thể (+10 .virx Red Queen)!"],
        ["btn-adm-selftest", "TRIGGER_SELF_TEST", {}, "Đã kích hoạt chu kỳ Tự Kiểm Thử (0 Can Thiệp)!"],
        ["btn-adm-mutant", "INJECT_MUTANT_BRANCH", { role: "auto", count: 4 }, "Đã thả nhánh tiến hóa ngẫu nhiên mới + cơ chất!"],
        ["btn-adm-revive", "REVIVE_BEST_ELITE", { role: "any", count: 4 }, "Đã hồi sinh giống ưu tú điểm cao nhất!"],
        ["btn-adm-rescue", "RESCUE_STRANDED", {}, "Đã giải cứu cá thể kẹt, thu hồi thức ăn thiu & đồng bộ DB!"],
        ["btn-adm-winter", "SET_CLIMATE", { season: "WINTER", duration: 200 }, "Đã ép Mùa Đông (200 ticks, lưu bền vững)!"],
        ["btn-adm-spring", "SET_CLIMATE", { season: "SPRING", duration: 200 }, "Đã ép Mùa Xuân (200 ticks, lưu bền vững)!"],
        ["btn-adm-drought", "SET_CLIMATE", { season: "DROUGHT", duration: 180 }, "Đã ép Hạn Hán (180 ticks, lưu bền vững)!"],
        ["btn-adm-climate-auto", "SET_CLIMATE", { season: "AUTO" }, "Đã trả Khí hậu về chu kỳ Tự động!"],
        ["btn-adm-ice", "TRIGGER_ICE_AGE", { active: true }, "Đã bật Kỷ Băng Hà thử nghiệm (BMR x10, lưu bền vững)!"],
        ["btn-adm-ice-off", "TRIGGER_ICE_AGE", { active: false }, "Đã tắt Kỷ Băng Hà ép buộc!"],
        ["btn-adm-collapse", "COLLAPSE_FOLDER", {}, "Đã kích hoạt đánh sập 1 hang + Buffer 1.000!"],
        ["btn-adm-reset-env", "RESET_ENV_DEFAULTS", {}, "Đã khôi phục toàn bộ thông số môi trường về mặc định!"],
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
              food_spawn_per_biome: Number(document.getElementById("inp-tune-food").value || 5),
              food_energy_override: Number(document.getElementById("inp-tune-food-e").value || 150),
              bmr_scale_pct: Number(document.getElementById("inp-tune-bmr").value || 100),
              virx_interval_override: Number(document.getElementById("inp-tune-virx").value || 30),
              climate_cycle_override: Number(document.getElementById("inp-tune-season").value || 180),
              max_caves_override: Number(document.getElementById("inp-tune-caves").value || 128),
              micro_climate_enabled: Boolean(document.getElementById("chk-tune-micro")?.checked),
              corridors_enabled: Boolean(document.getElementById("chk-tune-corridors")?.checked),
              hgt_enabled: Boolean(document.getElementById("chk-tune-hgt")?.checked),
              auto_reseed_on_extinction: Boolean(document.getElementById("chk-tune-autoreseed")?.checked),
            });
            global.GodEyeApi.showToast("Đã lưu bền vững toàn bộ thiết lập môi trường v8!");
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
      setIfIdle("inp-tune-food-e", ctrl.food_energy_override);
      setIfIdle("inp-tune-bmr", ctrl.bmr_scale_pct);
      setIfIdle("inp-tune-virx", ctrl.virx_interval_override);
      setIfIdle("inp-tune-season", ctrl.climate_cycle_override);
      setIfIdle("inp-tune-caves", ctrl.max_caves_override);
      const chkMicro = document.getElementById("chk-tune-micro");
      if (chkMicro && document.activeElement !== chkMicro) chkMicro.checked = ctrl.micro_climate_enabled !== false;
      const chkCor = document.getElementById("chk-tune-corridors");
      if (chkCor && document.activeElement !== chkCor) chkCor.checked = ctrl.corridors_enabled !== false;
      const chkHgt = document.getElementById("chk-tune-hgt");
      if (chkHgt && document.activeElement !== chkHgt) chkHgt.checked = ctrl.hgt_enabled !== false;
      const chkAuto = document.getElementById("chk-tune-autoreseed");
      if (chkAuto && document.activeElement !== chkAuto) chkAuto.checked = Boolean(ctrl.auto_reseed_on_extinction);

      const stEl = document.getElementById("admin-controls-status");
      if (stEl) {
        const runStr = ctrl.is_paused ? "⏸️ Đang tạm dừng" : "▶️ Đang chạy nền";
        const spdStr = `⚡ ${ctrl.speed_multiplier || 1}x`;
        const bmrStr = `BMR ${ctrl.bmr_scale_pct || 100}%`;
        const mutStr = ctrl.mutation_rate_pct != null ? `Đột biến ${ctrl.mutation_rate_pct}%` : "Đột biến Auto";
        const foodStr = ctrl.food_spawn_per_biome != null ? `Thức ăn ${ctrl.food_spawn_per_biome}/hang` : "Thức ăn Auto";
        const cavesStr = `Hang ≤${ctrl.max_caves_override || 128}`;
        const climStr = ctrl.climate_override ? `Ép ${ctrl.climate_override}` : "Khí hậu Auto";
        const iceStr = ctrl.forced_ice_age ? " • 🧊 Kỷ Băng Hà" : "";
        stEl.textContent = `🔒 Đang áp dụng bền vững: ${runStr} • ${spdStr} • ${bmrStr} • ${mutStr} • ${foodStr} • ${cavesStr} • ${climStr}${iceStr}`;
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
