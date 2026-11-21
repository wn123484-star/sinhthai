// REST fetch & WebSocket v2 client + Vietnamese helpers [ALIFE-V2-T025]
(function (global) {
  "use strict";

  const SEASON_VI = {
    SPRING: "🌱 Mùa Xuân",
    SUMMER: "☀️ Mùa Hè",
    WINTER: "❄️ Mùa Đông",
    DROUGHT: "🔥 Hạn Hán",
  };

  const ROLE_VI = {
    herbivore: "Ăn cỏ",
    predator: "Ăn thịt",
    scavenger: "Dọn rác",
    waste_eater: "Ăn rác đột biến",
  };

  const BIOME_VI = {
    RUNG: "Rừng Rậm",
    BIEN: "Đại Dương",
    SAMAC: "Sa Mạc",
    HANG: "Hang Động",
    DAM: "Đầm Lầy",
    TUYET: "Băng Tuyết",
  };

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

  global.GodEyeApi = {
    SEASON_VI,
    ROLE_VI,
    BIOME_VI,
    reqJson,
    showToast,
    sendCommand,
    getUniverse: (limit) => reqJson(`/api/universe?limit=${limit || 3500}`),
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
