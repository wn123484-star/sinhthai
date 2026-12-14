// REST fetch & WebSocket v5 client + Scientific Vietnamese helpers [ALIFE-V5-UI]
(function (global) {
  "use strict";

  const SEASON_VI = {
    SPRING: "🌱 Mùa Xuân",
    SUMMER: "☀️ Mùa Hè",
    WINTER: "❄️ Mùa Đông",
    DROUGHT: "🔥 Hạn Hán",
  };

  const ROLE_VI = {
    herbivore: "Ăn thực vật",
    predator: "Ăn thịt",
    scavenger: "Hoại sinh",
    waste_eater: "Hóa dưỡng khoáng",
  };

  const ROLE_COLOR = {
    herbivore: "#10b981",
    predator: "#f43f5e",
    scavenger: "#f59e0b",
    waste_eater: "#c084fc",
  };

  const BIOME_VI = {
    RUNG: "Rừng Rậm",
    BIEN: "Đại Dương",
    SAMAC: "Sa Mạc",
    HANG: "Hang Động",
    DAM: "Đầm Lầy",
    TUYET: "Băng Tuyết",
    ECOTONE: "Vùng Giao Thoa (Ecotone)",
  };

  let _traitsCatalogCache = null;
  let _traitsByKey = {};

  async function reqJson(url, opts) {
    const res = await fetch(url, opts);
    if (!res.ok) {
      let msg = `HTTP ${res.status}`;
      try {
        const err = await res.json();
        if (err && err.detail) msg = err.detail;
      } catch (_) { /* ignore */ }
      throw new Error(msg);
    }
    return res.json();
  }

  async function loadTraitsCatalog() {
    if (_traitsCatalogCache) return _traitsCatalogCache;
    try {
      const data = await reqJson("/api/traits-catalog");
      _traitsCatalogCache = data;
      _traitsByKey = {};
      for (const t of (data.traits || [])) {
        _traitsByKey[t.key] = t;
      }
      return data;
    } catch (_) {
      return { total: 0, families: [], traits: [] };
    }
  }

  function getTraitInfo(key) {
    return _traitsByKey[key] || { key, name_vi: key, desc_vi: "", family: "other", family_vi: "Khác", max_lvl: 3 };
  }

  function showToast(msg, isError) {
    const box = document.getElementById("toast-box");
    if (!box) return;
    const el = document.createElement("div");
    el.className = "toast-item";
    if (isError) el.style.borderColor = "#f43f5e";
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => el.remove(), 3600);
  }

  function sendCommand(command, payload) {
    return reqJson("/api/commands", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ command, payload: payload || {} }),
    });
  }

  const UI_PREFS_KEY = "alife_godeye_prefs_v6";

  function loadUiPrefs() {
    try {
      const raw = localStorage.getItem(UI_PREFS_KEY);
      return raw ? JSON.parse(raw) : {};
    } catch (_) {
      return {};
    }
  }

  function saveUiPref(key, val) {
    try {
      const cur = loadUiPrefs();
      cur[key] = val;
      localStorage.setItem(UI_PREFS_KEY, JSON.stringify(cur));
    } catch (_) { /* ignore quota/private mode */ }
  }

  global.GodEyeApi = {
    SEASON_VI,
    ROLE_VI,
    ROLE_COLOR,
    BIOME_VI,
    reqJson,
    showToast,
    sendCommand,
    loadUiPrefs,
    saveUiPref,
    loadTraitsCatalog,
    getTraitInfo,
    getTraitsCatalogCached: () => _traitsCatalogCache,
    getControls: () => reqJson("/api/controls"),
    getCorridors: () => reqJson("/api/corridors"),
    getUniverse: (limit) => reqJson(`/api/universe?limit=${limit || 4500}`),
    getCreature: (id) => reqJson(`/api/creature/${encodeURIComponent(id)}`),
    getFolder: (id) => reqJson(`/api/folder/${encodeURIComponent(id)}`),
    getLineageTree: () => reqJson("/api/lineage/tree"),
    getAnalytics: () => reqJson("/api/analytics"),
    getTelemetry: () => reqJson("/api/telemetry"),
    getGeneBank: () => reqJson("/api/gene-bank"),
    saveGene: (body) => reqJson("/api/gene-bank", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    }),
    deleteGene: (id) => reqJson(`/api/gene-bank/${encodeURIComponent(id)}`, { method: "DELETE" }),
    exportGene: (id) => reqJson(`/api/gene-bank/${encodeURIComponent(id)}/export`),
    getSnapshots: () => reqJson("/api/snapshots"),
    createSnapshot: () => reqJson("/api/snapshots", { method: "POST" }),
    getEvents: (category) => reqJson(`/api/events?limit=80${category ? `&category=${encodeURIComponent(category)}` : ""}`),
  };
})(window);
