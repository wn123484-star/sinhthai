// GodEye Studio v6.0 Orchestrator (Persistent Controls + Cache-Safe Version Sync + 60 FPS Loop) [ALIFE-V6-UI]
(function (global) {
  "use strict";

  let activeTab = "universe";
  let isPaused = false;
  let activeSpeed = 1;
  let canvasCtrl = null;
  let tabLineage = null;
  let tabAnalytics = null;
  let tabTelemetry = null;
  let tabAdmin = null;
  let lastSlowRefresh = 0;
  let lastControlsSig = "";

  function applyControlsState(ctrl, versionStr) {
    if (versionStr) {
      const verEl = document.getElementById("brand-ver");
      const shortV = `v${String(versionStr).split("-")[0].split(".").slice(0, 2).join(".")}`;
      if (verEl && verEl.textContent !== shortV) verEl.textContent = shortV;
    }
    if (!ctrl || typeof ctrl !== "object") return;
    const sig = JSON.stringify(ctrl);
    if (sig === lastControlsSig) return;
    lastControlsSig = sig;

    isPaused = Boolean(ctrl.is_paused);
    activeSpeed = Number(ctrl.speed_multiplier || 1);

    const pauseBtn = document.getElementById("btn-pause-resume");
    if (pauseBtn) {
      pauseBtn.textContent = isPaused ? "▶️ Tiếp tục" : "⏸️ Tạm dừng";
      pauseBtn.classList.toggle("warn", isPaused);
      pauseBtn.classList.toggle("primary", !isPaused);
    }

    document.querySelectorAll(".btn-spd").forEach((b) => {
      const spd = Number(b.getAttribute("data-speed") || 1);
      b.classList.toggle("active", spd === activeSpeed);
    });

    if (tabAdmin && typeof tabAdmin.syncServerControls === "function") {
      tabAdmin.syncServerControls(ctrl);
    }
  }

  function updateHeaderTelemetry(frame) {
    applyControlsState(frame.controls, frame.version);

    const m = frame.metrics || {};
    const tickEl = document.getElementById("kpi-tick");
    const seasonEl = document.getElementById("kpi-season");
    const cellsEl = document.getElementById("kpi-cells");
    const rolesEl = document.getElementById("kpi-roles");
    const filesEl = document.getElementById("kpi-files");
    const eEl = document.getElementById("kpi-energy");
    const eBadge = document.getElementById("kpi-energy-badge");
    const hudCells = document.getElementById("hud-cells");

    if (tickEl) tickEl.textContent = Number(m.tick ?? 0).toLocaleString("vi-VN");
    if (seasonEl) seasonEl.textContent = global.GodEyeApi.SEASON_VI[m.season] || m.season || "🌱 Mùa Xuân";
    const liveCells = Number(m.cells ?? 0);
    const liveSp = Number(m.species_count ?? 0);
    if (cellsEl) cellsEl.textContent = liveCells.toLocaleString("vi-VN");
    if (rolesEl) {
      rolesEl.textContent = `${m.herbivores ?? 0} thực vật • ${m.predators ?? 0} thịt • ${m.scavengers ?? 0} hoại sinh • ${m.waste_eaters ?? 0} khoáng`;
    }
    if (hudCells) hudCells.textContent = `Sinh vật: ${liveCells.toLocaleString("vi-VN")} • Loài: ${liveSp}`;
    const maxCap = Number(m.max_files ?? 20000);
    if (filesEl) filesEl.textContent = `${Number(m.total_files ?? 0).toLocaleString("vi-VN")} / ${maxCap.toLocaleString("vi-VN")}`;
    if (eEl) eEl.textContent = `${Number(m.total_energy ?? 0).toLocaleString("vi-VN")} (ΔE=0)`;
    if (eBadge) eBadge.classList.toggle("energy-err", false);

    const g = frame.governor || {};
    const govReg = document.getElementById("kpi-gov-regime");
    const govSub = document.getElementById("kpi-gov-sub");
    if (govReg && g.regime_vi) govReg.textContent = g.regime_vi;
    if (govSub && g.regime) {
      govSub.textContent = `Đạt: ${g.passed_self_tests ?? 0} • Hồi sinh: ${g.elites_revived_total ?? 0}`;
    }

    const alertBar = document.getElementById("alert-bar");
    if (alertBar) {
      alertBar.innerHTML = (frame.alerts || []).map((a) => `<div class="alert-pill">${a.message}</div>`).join("");
    }

    const extBox = document.getElementById("extinction-banner");
    const extDesc = document.getElementById("extinction-desc");
    if (extBox) {
      const extInfo = frame.extinction_alert;
      if (extInfo || (liveCells === 0 && Number(m.tick ?? 0) > 0)) {
        extBox.classList.remove("hidden");
        if (extDesc) {
          extDesc.textContent = `Dân số = 0 tại Tick ${extInfo?.tick ?? m.tick}. Còn ${extInfo?.foods_left ?? m.food_count ?? 0} thức ăn.`;
        }
      } else {
        extBox.classList.add("hidden");
      }
    }
  }

  function switchTab(tabName) {
    activeTab = tabName || "universe";
    document.querySelectorAll(".nav-tab").forEach((b) => b.classList.toggle("active", b.getAttribute("data-tab") === activeTab));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${activeTab}`));
    global.GodEyeApi.saveUiPref("activeTab", activeTab);
    refreshActiveTabData(true);
  }

  function setupNavigation() {
    const prefs = global.GodEyeApi.loadUiPrefs();
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.getAttribute("data-tab") || "universe"));
    });
    if (prefs.activeTab && document.getElementById(`tab-${prefs.activeTab}`)) {
      switchTab(prefs.activeTab);
    }
  }

  function refreshActiveTabData(force) {
    const now = performance.now();
    if (!force && now - lastSlowRefresh < 1200) return;
    lastSlowRefresh = now;
    if (activeTab === "lineage" && tabLineage) tabLineage.refresh();
    else if (activeTab === "analytics" && tabAnalytics) tabAnalytics.refresh();
    else if (activeTab === "telemetry" && tabTelemetry) tabTelemetry.refresh();
    else if (activeTab === "admin" && tabAdmin) tabAdmin.refresh();
  }

  function setupTopControls() {
    const prefs = global.GodEyeApi.loadUiPrefs();
    const pauseBtn = document.getElementById("btn-pause-resume");
    if (pauseBtn) {
      pauseBtn.onclick = async () => {
        try {
          const nextPaused = !isPaused;
          await global.GodEyeApi.sendCommand(nextPaused ? "PAUSE" : "RESUME", {});
          isPaused = nextPaused;
          pauseBtn.textContent = isPaused ? "▶️ Tiếp tục" : "⏸️ Tạm dừng";
          pauseBtn.classList.toggle("warn", isPaused);
          pauseBtn.classList.toggle("primary", !isPaused);
          lastControlsSig = "";
          global.GodEyeApi.showToast(isPaused ? "Đã tạm dừng mô phỏng (lưu bền vững)" : "Đã tiếp tục mô phỏng (lưu bền vững)");
        } catch (err) {
          global.GodEyeApi.showToast(err.message, true);
        }
      };
    }

    document.querySelectorAll(".btn-spd").forEach((btn) => {
      btn.onclick = async () => {
        const spd = Number(btn.getAttribute("data-speed") || 1);
        try {
          await global.GodEyeApi.sendCommand("SET_SPEED", { speed: spd });
          activeSpeed = spd;
          document.querySelectorAll(".btn-spd").forEach((b) => b.classList.toggle("active", b === btn));
          lastControlsSig = "";
          global.GodEyeApi.showToast(`Đã khóa tốc độ ${spd}x (giữ nguyên khi tải lại trang & chạy ngầm)`);
        } catch (err) {
          global.GodEyeApi.showToast(err.message, true);
        }
      };
    });

    const quickFood = document.getElementById("btn-quick-food");
    if (quickFood) {
      quickFood.onclick = async () => {
        try {
          await global.GodEyeApi.sendCommand("RAIN_FOOD", { count: 35, energy: 100 });
          global.GodEyeApi.showToast("Đã rải thêm 35 gói thức ăn .food xuống các hang!");
        } catch (err) {
          global.GodEyeApi.showToast(err.message, true);
        }
      };
    }

    const reseedBtn = document.getElementById("btn-reseed-now");
    if (reseedBtn) {
      reseedBtn.onclick = async () => {
        try {
          await global.GodEyeApi.sendCommand("RESEED_GENESIS", { count: 16 });
          global.GodEyeApi.showToast("Đã tái khởi sinh 16 Thủy tổ mới vào vũ trụ!");
        } catch (err) {
          global.GodEyeApi.showToast(err.message, true);
        }
      };
    }

    // Persistent Canvas HUD toggles
    const bindChk = (id, prop) => {
      const el = document.getElementById(id);
      if (!el || !canvasCtrl) return;
      if (typeof prefs[id] === "boolean") {
        el.checked = prefs[id];
        canvasCtrl[prop] = prefs[id];
      }
      el.onchange = () => {
        canvasCtrl[prop] = el.checked;
        global.GodEyeApi.saveUiPref(id, el.checked);
      };
    };
    bindChk("chk-heatmap", "showHeatmap");
    bindChk("chk-tunnels", "showTunnels");
    bindChk("chk-corridors", "showCorridors");
    bindChk("chk-labels", "showLabels");

    document.getElementById("btn-zoom-in")?.addEventListener("click", () => canvasCtrl.zoomBy(1.22));
    document.getElementById("btn-zoom-out")?.addEventListener("click", () => canvasCtrl.zoomBy(0.82));
    document.getElementById("btn-zoom-reset")?.addEventListener("click", () => canvasCtrl.resetView());

    const drawer = document.getElementById("inspector-drawer");
    if (drawer && prefs.inspectorCollapsed === true) drawer.classList.add("collapsed");
    document.getElementById("btn-toggle-inspector")?.addEventListener("click", () => {
      const collapsed = drawer?.classList.toggle("collapsed");
      global.GodEyeApi.saveUiPref("inspectorCollapsed", Boolean(collapsed));
    });
    document.getElementById("btn-close-inspector")?.addEventListener("click", () => {
      drawer?.classList.add("collapsed");
      global.GodEyeApi.saveUiPref("inspectorCollapsed", true);
    });
  }

  let wsRetryMs = 1200;

  function connectWebSocket() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const wsDot = document.getElementById("ws-dot");
    const wsTxt = document.getElementById("ws-status");
    let ws;
    try {
      ws = new WebSocket(`${proto}://${location.host}/ws/universe`);
    } catch (_) {
      setTimeout(connectWebSocket, wsRetryMs);
      return;
    }

    ws.onopen = () => {
      wsRetryMs = 1200;
      if (wsDot) { wsDot.classList.remove("offline"); wsDot.classList.add("online"); }
      if (wsTxt) wsTxt.textContent = "Đang kết nối WAL (Read-Only)";
    };
    ws.onmessage = (ev) => {
      try {
        const frame = JSON.parse(ev.data);
        if (!frame || frame.waiting) return;
        if (canvasCtrl) canvasCtrl.setData(frame);
        updateHeaderTelemetry(frame);
        refreshActiveTabData(false);
      } catch (_) { /* ignore malformed frame */ }
    };
    ws.onerror = () => {
      try { ws.close(); } catch (_) { /* ignore */ }
    };
    ws.onclose = () => {
      if (wsDot) { wsDot.classList.remove("online"); wsDot.classList.add("offline"); }
      if (wsTxt) wsTxt.textContent = "Đang kết nối lại...";
      const wait = wsRetryMs;
      wsRetryMs = Math.min(8000, Math.round(wsRetryMs * 1.4));
      setTimeout(connectWebSocket, wait);
    };
  }

  function boot() {
    global.GodEyeTheme.init();
    canvasCtrl = new global.UniverseCanvasV2(
      document.getElementById("universe-canvas"),
      document.getElementById("minimap-canvas"),
      {
        onSelectEntity: (id) => global.GodEyeInspector.inspectEntity(id, canvasCtrl),
        onSelectFolder: (fid) => global.GodEyeInspector.inspectFolder(fid),
      }
    );

    tabLineage = new global.TabLineage();
    tabAnalytics = new global.TabAnalytics();
    tabTelemetry = new global.TabTelemetry(canvasCtrl);
    tabAdmin = new global.TabAdmin(tabLineage);

    setupTopControls();
    setupNavigation();

    // Preload 64-trait Vietnamese scientific catalog, persisted server controls & universe state
    global.GodEyeApi.loadTraitsCatalog();
    global.GodEyeApi.getControls()
      .then((res) => applyControlsState(res.controls, res.version))
      .catch(() => {});
    global.GodEyeApi.getUniverse(6000)
      .then((frame) => {
        canvasCtrl.setData(frame);
        updateHeaderTelemetry(frame);
      })
      .catch(() => { /* wait for WS */ });
    connectWebSocket();

    window.addEventListener("alife:theme-changed", () => refreshActiveTabData(true));

    // Lazy-Render 60 FPS animation loop
    let prevTs = performance.now();
    let fpsCounter = 0;
    let fpsTimer = prevTs;
    const hudFps = document.getElementById("hud-fps");

    function frameLoop(now) {
      const dt = Math.max(1, now - prevTs);
      prevTs = now;
      if (activeTab === "universe" && canvasCtrl) {
        canvasCtrl.render(now);
      } else if (activeTab === "lineage" && tabLineage && typeof tabLineage.tickHalo === "function") {
        tabLineage.tickHalo(now);
      }
      if (tabTelemetry) {
        tabTelemetry.pushBrowserFrame(dt, canvasCtrl?.frameData?.entities?.length || 0);
      }
      fpsCounter += 1;
      if (now - fpsTimer >= 500) {
        const fps = Math.round((fpsCounter * 1000) / (now - fpsTimer));
        if (hudFps) hudFps.textContent = `FPS: ${fps}`;
        fpsCounter = 0;
        fpsTimer = now;
        if (activeTab === "telemetry" && tabTelemetry) tabTelemetry.refresh();
      }
      requestAnimationFrame(frameLoop);
    }
    requestAnimationFrame(frameLoop);
  }

  window.addEventListener("DOMContentLoaded", boot);
})(window);
