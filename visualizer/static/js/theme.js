// Dual Theme Manager (Night Universe <-> Light Petri Microscope) [ALIFE-V2-T024]
(function (global) {
  "use strict";

  const STORAGE_KEY = "alife_godeye_theme";

  const PALETTES = {
    night: {
      canvasBg: "#070e1d",
      gridLine: "rgba(148, 163, 184, 0.08)",
      tunnelDefault: "rgba(148, 163, 184, 0.34)",
      caveFill: "rgba(11, 20, 38, 0.84)",
      caveText: "#dbeafe",
      l5Wall: "rgba(244, 63, 94, 0.55)",
      chartBg: "#0f1c34",
      chartGrid: "rgba(148, 163, 184, 0.14)",
      chartText: "#cbd5e1",
    },
    light: {
      canvasBg: "#f5f8fc",
      gridLine: "rgba(15, 23, 42, 0.07)",
      tunnelDefault: "rgba(71, 85, 105, 0.36)",
      caveFill: "rgba(255, 255, 255, 0.90)",
      caveText: "#0f172a",
      l5Wall: "rgba(225, 29, 72, 0.72)",
      chartBg: "#ffffff",
      chartGrid: "rgba(15, 23, 42, 0.10)",
      chartText: "#334155",
    },
  };

  function currentTheme() {
    return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "night";
  }

  function applyTheme(mode) {
    const clean = mode === "light" ? "light" : "night";
    document.documentElement.setAttribute("data-theme", clean);
    try { localStorage.setItem(STORAGE_KEY, clean); } catch (_) { /* ignore */ }
    const sun = document.getElementById("icon-sun");
    const moon = document.getElementById("icon-moon");
    if (sun && moon) {
      sun.classList.toggle("hidden", clean === "light");
      moon.classList.toggle("hidden", clean === "night");
    }
    window.dispatchEvent(new CustomEvent("alife:theme-changed", { detail: clean }));
  }

  function initTheme() {
    let saved = "night";
    try { saved = localStorage.getItem(STORAGE_KEY) || "night"; } catch (_) { saved = "night"; }
    applyTheme(saved);
    const btn = document.getElementById("btn-theme-toggle");
    if (btn) {
      btn.addEventListener("click", () => applyTheme(currentTheme() === "night" ? "light" : "night"));
    }
  }

  global.GodEyeTheme = {
    init: initTheme,
    current: currentTheme,
    apply: applyTheme,
    palette: () => PALETTES[currentTheme()],
  };
})(window);
