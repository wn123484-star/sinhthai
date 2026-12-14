// GodEye Studio v2.0 Orchestrator (Lazy-Render 5 Tabs + Real-time WS + 60 FPS Loop) [ALIFE-V2-T025]
(function (global) {
  "use strict";

  let activeTab = "universe";
  let isPaused = false;
  let canvasCtrl = null;
  let tabLineage = null;
  let tabAnalytics = null;
  let tabTelemetry = null;
  let tabAdmin = null;
  let lastSlowRefresh = 0;

  function updateHeaderTelemetry(frame) {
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
      rolesEl.textContent = `${m.herbivores ?? 0} cỏ • ${m.predators ?? 0} thịt • ${m.scavengers ?? 0} xác • ${m.waste_eaters ?? 0} lọc`;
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

    // Alerts stack
    const alertBar = document.getElementById("alert-bar");
    if (alertBar) {
      alertBar.innerHTML = (frame.alerts || []).map((a) => `<div class="alert-pill">${a.message}</div>`).join("");
    }

    // Extinction Banner
    const extBox = document.getElementById("extinction-banner");
    const extDesc = document.getElementById("extinction-desc");
    if (extBox) {
      const extInfo = frame.extinction_alert;
      if (extInfo || (Number(m.cells ?? 0) === 0 && Number(m.tick ?? 0) > 0)) {
        extBox.classList.remove("hidden");
        if (extDesc) {
          extDesc.textContent = `Dân số = 0 tại Tick ${extInfo?.tick ?? m.tick}. Còn ${extInfo?.foods_left ?? m.food_count ?? 0} thức ăn.`;
        }
      } else {
        extBox.classList.add("hidden");
      }
    }
  }

  function setupNavigation() {
    const tabs = document.querySelectorAll(".nav-tab");
    const panels = document.querySelectorAll(".tab-panel");
    tabs.forEach((btn) => {
      btn.addEventListener("click", () => {
        activeTab = btn.getAttribute("data-tab") || "universe";
        tabs.forEach((b) => b.classList.toggle("active", b === btn));
        panels.forEach((p) => p.classList.toggle("active", p.id === `tab-${activeTab}`));
        refreshActiveTabData(true);
      });
    });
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
    const pauseBtn = document.getElementById("btn-pause-resume");
    if (pauseBtn) {
      pauseBtn.onclick = async () => {
        try {
          await global.GodEyeApi.sendCommand(isPaused ? "RESUME" : "PAUSE", {});
          isPaused = !isPaused;
          pauseBtn.textContent = isPaused ? "▶️ Tiếp tục" : "⏸️ Tạm dừng";
          global.GodEyeApi.showToast(isPaused ? "Đã tạm dừng mô phỏng" : "Đã tiếp tục mô phỏng");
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
          document.querySelectorAll(".btn-spd").forEach((b) => b.classList.toggle("active", b === btn));
          global.GodEyeApi.showToast(`Đã đổi tốc độ thành ${spd}x`);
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

    // Canvas HUD controls
    const bindChk = (id, prop) => {
      const el = document.getElementById(id);
      if (el && canvasCtrl) el.onchange = () => { canvasCtrl[prop] = el.checked; };
    };
    bindChk("chk-heatmap", "showHeatmap");
    bindChk("chk-tunnels", "showTunnels");
    bindChk("chk-labels", "showLabels");

    document.getElementById("btn-zoom-in")?.addEventListener("click", () => canvasCtrl.zoomBy(1.22));
    document.getElementById("btn-zoom-out")?.addEventListener("click", () => canvasCtrl.zoomBy(0.82));
    document.getElementById("btn-zoom-reset")?.addEventListener("click", () => canvasCtrl.resetView());

    const drawer = document.getElementById("inspector-drawer");
    document.getElementById("btn-toggle-inspector")?.addEventListener("click", () => drawer?.classList.toggle("collapsed"));
    document.getElementById("btn-close-inspector")?.addEventListener("click", () => drawer?.classList.add("collapsed"));
  }

  function connectWebSocket() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const wsDot = document.getElementById("ws-dot");
    const wsTxt = document.getElementById("ws-status");
    const ws = new WebSocket(`${proto}://${location.host}/ws/universe`);

    ws.onopen = () => {
      if (wsDot) { wsDot.classList.remove("offline"); wsDot.classList.add("online"); }
      if (wsTxt) wsTxt.textContent = "Đang kết nối WAL (Read-Only)";
    };
    ws.onmessage = (ev) => {
      try {
        const frame = JSON.parse(ev.data);
        if (frame.waiting) return;
        if (canvasCtrl) canvasCtrl.setData(frame);
        updateHeaderTelemetry(frame);
        refreshActiveTabData(false);
      } catch (_) { /* ignore malformed frame */ }
    };
    ws.onclose = () => {
      if (wsDot) { wsDot.classList.remove("online"); wsDot.classList.add("offline"); }
      if (wsTxt) wsTxt.textContent = "Đang kết nối lại...";
      setTimeout(connectWebSocket, 1400);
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

    setupNavigation();
    setupTopControls();

    // Preload 54-trait Vietnamese scientific catalog & initial REST hydrate (4500 entities)
    global.GodEyeApi.loadTraitsCatalog();
    global.GodEyeApi.getUniverse(4500)
      .then((frame) => {
        canvasCtrl.setData(frame);
        updateHeaderTelemetry(frame);
      })
      .catch(() => { /* wait for WS */ });
    connectWebSocket();

    // Re-render current tab when Light/Night changes
    window.addEventListener("alife:theme-changed", () => refreshActiveTabData(true));

    // Lazy-Render 60 FPS animation loop (only draws Universe Canvas when Tab 1 active!)
    let prevTs = performance.now();
    let fpsCounter = 0;
    let fpsTimer = prevTs;
    const hudFps = document.getElementById("hud-fps");

    function frameLoop(now) {
      const dt = Math.max(1, now - prevTs);
      prevTs = now;
      if (activeTab === "universe" && canvasCtrl) {
        canvasCtrl.render(now);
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
