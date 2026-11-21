// GodEye Studio WebSocket, REST fetch & Real-Time Analytics Controller [ALIFE-T047]

(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const wsStatusEl = $("ws-status");
  const lodBadgeEl = $("lod-badge");
  const alertStripEl = $("alert-strip");

  let selectedCreatureDetail = null;
  let metricsHistory = [];
  let iceAgeForced = false;
  let lastSlowPollMs = 0;

  const universe = new window.UniverseCanvas(
    $("universe-canvas"),
    (eid) => loadCreatureDetail(eid),
    (mode) => { lodBadgeEl.textContent = `LOD: ${mode}`; }
  );

  // ------------------------------------------------------------------
  // WebSocket Stream + REST Bootstrap
  // ------------------------------------------------------------------
  function connectWebSocket() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws/universe`);
    ws.onopen = () => {
      wsStatusEl.textContent = "LIVE WS";
      wsStatusEl.className = "ws-pill live";
    };
    ws.onmessage = (evt) => {
      try {
        const data = JSON.parse(evt.data);
        if (data.waiting) return;
        handleFrame(data);
      } catch (_err) {
        // Ignore partial frames
      }
    };
    ws.onclose = () => {
      wsStatusEl.textContent = "RECONNECTING";
      wsStatusEl.className = "ws-pill offline";
      setTimeout(connectWebSocket, 1500);
    };
  }

  function handleFrame(frame) {
    universe.setData(frame);
    const m = frame.metrics || {};
    $("kpi-tick").textContent = (m.tick || 0).toLocaleString();
    $("kpi-files").textContent = `${(m.total_files || 0).toLocaleString()} / 20k`;
    $("kpi-herb").textContent = m.herbivores || 0;
    $("kpi-pred").textContent = m.predators || 0;
    $("kpi-scav").textContent = m.scavengers || 0;
    $("kpi-matter").textContent = `${m.food_count || 0} / ${m.dung_count || 0}`;
    $("kpi-energy").textContent = (m.total_energy || 0).toLocaleString();
    $("kpi-season").textContent = m.season || "SPRING";
    $("kpi-ms").textContent = `${m.tick_ms || 0} ms`;

    const alerts = frame.alerts || [];
    if (alerts.length > 0) {
      alertStripEl.classList.remove("hidden");
      alertStripEl.textContent = alerts.map((a) => `⚠ ${a.message}`).join("  |  ");
    } else {
      alertStripEl.classList.add("hidden");
    }

    const now = performance.now();
    if (now - lastSlowPollMs > 1800) {
      lastSlowPollMs = now;
      refreshAnalyticsTabs();
      if (universe.selectedEntityId) {
        loadCreatureDetail(universe.selectedEntityId, true);
      }
    }
  }

  // ------------------------------------------------------------------
  // Creature Microscope Inspector (T047)
  // ------------------------------------------------------------------
  async function loadCreatureDetail(entityId, silent) {
    try {
      const resp = await fetch(`/api/creature/${encodeURIComponent(entityId)}`);
      if (!resp.ok) {
        if (!silent) {
          $("insp-id").textContent = `${entityId} (deceased)`;
        }
        return;
      }
      const detail = await resp.json();
      selectedCreatureDetail = detail;
      renderInspector(detail);
    } catch (_err) {
      // Transient error during shutdown ignored
    }
  }

  function renderInspector(detail) {
    const ent = detail.entity;
    const dna = detail.dna || {};
    const sp = detail.species;
    $("insp-id").textContent = `${ent.entity_id} • Gen ${ent.generation}`;
    $("insp-species-badge").textContent = sp ? `${sp.name} (${sp.species_hash})` : (ent.species_hash || ent.ext.toUpperCase());

    const brainChips = (dna.brain || []).map((b) => `<span class="gene-chip">${b}</span>`).join("");
    const digestChips = (dna.digest || []).map((d) => `<span class="gene-chip digest">${d}</span>`).join("");
    const toxBadge = dna.toxic_hash ? `<span class="gene-chip toxic">TOXIN: ${dna.toxic_hash}</span>` : `<span class="muted">None</span>`;
    const sibs = (detail.siblings || []).slice(0, 8).map(
      (s) => `<button class="sib-btn" data-eid="${s.entity_id}">${s.entity_id} (${s.energy}E)</button>`
    ).join("");

    $("insp-body").innerHTML = `
      <div class="insp-row"><span>Location</span><span class="mono">${ent.folder_id}</span></div>
      <div class="insp-row"><span>Energy / BMR</span><span class="mono">${ent.energy} E / ${ent.bmr} BMR</span></div>
      <div class="insp-row"><span>Parents (M × F)</span><span class="mono">${ent.parent_m || "-"} × ${ent.parent_f || "-"}</span></div>
      <div class="insp-row"><span>Vision / Max AP / Eff</span><span class="mono">V${dna.vision ?? 0} • AP${dna.max_ap ?? 1} • ${dna.efficiency_pct ?? 0}%</span></div>
      <div class="insp-row"><span>Toxicity</span><span>${toxBadge}</span></div>
      <div style="margin-top:6px;"><strong>Digest Enzymes</strong><div class="chip-list">${digestChips || "-"}</div></div>
      <div><strong>Brain Instinct Sequence</strong><div class="chip-list">${brainChips || "-"}</div></div>
      ${sibs ? `<div><strong>Species Siblings</strong><div class="chip-list">${sibs}</div></div>` : ""}
      <details style="margin-top:6px;"><summary>Raw DNA JSON</summary><pre class="dna-raw">${JSON.stringify(dna, null, 2)}</pre></details>
    `;

    $("insp-body").querySelectorAll(".sib-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        universe.selectedEntityId = btn.dataset.eid;
        loadCreatureDetail(btn.dataset.eid);
      });
    });
  }

  function renderInspectorCanvas(timeSec) {
    const c = $("inspector-canvas");
    const ctx = c.getContext("2d");
    ctx.clearRect(0, 0, c.width, c.height);
    if (!selectedCreatureDetail) return;
    const ent = selectedCreatureDetail.entity;
    if (ent.ext === "cell") {
      window.MorphologyRenderer.drawOrganismAnatomy(
        ctx, c.width / 2, c.height / 2, 40, selectedCreatureDetail.morphology, ent.energy, timeSec, false
      );
    } else {
      window.MorphologyRenderer.drawNonCellEntity(
        ctx, c.width / 2, c.height / 2, 26, ent.ext, ent.is_inert, timeSec
      );
    }
  }

  // ------------------------------------------------------------------
  // Charts, Lineage Tree & Fossil Museum (T048 - T050)
  // ------------------------------------------------------------------
  async function refreshAnalyticsTabs() {
    try {
      const [mResp, lResp, fResp] = await Promise.all([
        fetch("/api/metrics?limit=240"),
        fetch("/api/lineage"),
        fetch("/api/fossils?limit=60"),
      ]);
      if (mResp.ok) {
        const mJson = await mResp.json();
        metricsHistory = mJson.items || [];
        drawMetricsChart();
      }
      if (lResp.ok) {
        const lJson = await lResp.json();
        renderLineageCards(lJson);
      }
      if (fResp.ok) {
        const fJson = await fResp.json();
        renderFossilCards(fJson.items || []);
      }
    } catch (_err) {
      // Ignore transient poll errors
    }
  }

  function drawMetricsChart() {
    const canvas = $("metrics-chart");
    const pane = canvas.parentElement;
    if (!pane.classList.contains("active")) return;
    const rect = pane.getBoundingClientRect();
    const w = Math.max(300, rect.width);
    const h = Math.max(120, rect.height);
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, w, h);

    if (metricsHistory.length < 2) {
      ctx.fillStyle = "#94a3b8";
      ctx.font = "12px system-ui";
      ctx.fillText("Collecting thermodynamic telemetry...", 16, 28);
      return;
    }

    const padL = 46, padR = 54, padT = 18, padB = 22;
    const plotW = w - padL - padR;
    const plotH = h - padT - padB;
    const series = [
      { key: "herbivores", color: "#34e89e", label: "Herb" },
      { key: "predators", color: "#ff3b5c", label: "Pred" },
      { key: "scavengers", color: "#d45dff", label: "Scav" },
      { key: "food_count", color: "#38bdf8", label: "Food" },
      { key: "inert_count", color: "#94a3b8", label: "Inert" },
    ];
    let maxPop = 10;
    let maxEnergy = 100;
    for (const row of metricsHistory) {
      for (const s of series) maxPop = Math.max(maxPop, row[s.key] || 0);
      maxEnergy = Math.max(maxEnergy, row.total_energy || 0);
    }

    // Grid lines
    ctx.strokeStyle = "rgba(148,163,184,0.12)";
    ctx.lineWidth = 1;
    for (let g = 0; g <= 3; g++) {
      const y = padT + (plotH * g) / 3;
      ctx.beginPath();
      ctx.moveTo(padL, y);
      ctx.lineTo(w - padR, y);
      ctx.stroke();
    }

    const n = metricsHistory.length;
    for (const s of series) {
      ctx.beginPath();
      ctx.strokeStyle = s.color;
      ctx.lineWidth = 1.8;
      metricsHistory.forEach((row, idx) => {
        const x = padL + (plotW * idx) / (n - 1);
        const y = padT + plotH - (plotH * (row[s.key] || 0)) / maxPop;
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
    }

    // Total Universe Energy line
    ctx.beginPath();
    ctx.strokeStyle = "#5eead4";
    ctx.setLineDash([5, 3]);
    ctx.lineWidth = 1.8;
    metricsHistory.forEach((row, idx) => {
      const x = padL + (plotW * idx) / (n - 1);
      const y = padT + plotH - (plotH * (row.total_energy || 0)) / maxEnergy;
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
    ctx.setLineDash([]);

    // Legend
    ctx.font = "10px system-ui";
    let lx = padL;
    for (const s of [...series, { color: "#5eead4", label: "Total Energy" }]) {
      ctx.fillStyle = s.color;
      ctx.fillText(`● ${s.label}`, lx, 12);
      lx += 74;
    }
    ctx.fillStyle = "#94a3b8";
    ctx.fillText(String(maxPop), 6, padT + 6);
    ctx.fillText(`${Math.round(maxEnergy / 1000)}kE`, w - padR + 6, padT + 6);
  }

  function renderLineageCards(lineage) {
    const box = $("lineage-container");
    const list = lineage.species || [];
    if (!list.length) {
      box.innerHTML = `<div class="muted">No confirmed 3-generation species yet (window ${lineage.window_start_tick}–${lineage.window_end_tick}).</div>`;
      return;
    }
    box.innerHTML = list.map((sp) => `
      <div class="species-card">
        ${sp.svg || ""}
        <div>
          <div class="species-card-title">${sp.name}</div>
          <div class="species-card-meta">
            Role: <strong>${sp.diet_role}</strong> • Pop: ${sp.population} (Peak ${sp.peak_population})<br/>
            Origin: T${sp.first_tick} • Parent: ${sp.parent_species_hash || "Genesis"}
          </div>
        </div>
      </div>
    `).join("");
  }

  function renderFossilCards(fossils) {
    const box = $("fossils-container");
    if (!fossils.length) {
      box.innerHTML = `<div class="muted">Fossil Museum is empty — extinct confirmed species will be preserved here automatically.</div>`;
      return;
    }
    box.innerHTML = fossils.map((f) => `
      <div class="species-card">
        ${f.svg_markup || ""}
        <div>
          <div class="species-card-title">${f.species_name}</div>
          <div class="species-card-meta">
            T${f.first_tick} → T${f.extinct_tick} • Peak Pop: ${f.peak_population}<br/>
            Cause: <strong>${f.cause}</strong>
          </div>
        </div>
      </div>
    `).join("");
  }

  // ------------------------------------------------------------------
  // God Controls & UI Event Wiring (T051)
  // ------------------------------------------------------------------
  async function sendGodCommand(command, payload) {
    await fetch("/api/god", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ command, payload: payload || {} }),
    });
  }

  document.querySelectorAll("[data-cmd]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const cmd = btn.dataset.cmd;
      if (cmd === "TRIGGER_ICE_AGE") {
        iceAgeForced = !iceAgeForced;
        btn.classList.toggle("active", iceAgeForced);
        sendGodCommand(cmd, { active: iceAgeForced });
      } else if (cmd === "RAIN_FOOD") {
        sendGodCommand(cmd, { count: 25, energy: 120 });
      } else {
        sendGodCommand(cmd, {});
      }
    });
  });

  document.querySelectorAll("[data-speed]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("[data-speed]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      sendGodCommand("SET_SPEED", { speed: Number(btn.dataset.speed) });
    });
  });

  document.querySelectorAll("[data-season]").forEach((btn) => {
    btn.addEventListener("click", () => {
      sendGodCommand("SET_CLIMATE", { season: btn.dataset.season, duration: 200 });
    });
  });

  $("chk-heatmap").addEventListener("change", (e) => {
    universe.showHeatmap = e.target.checked;
  });
  $("btn-zoom-in").addEventListener("click", () => universe.zoomBy(1.25));
  $("btn-zoom-out").addEventListener("click", () => universe.zoomBy(0.8));
  $("btn-zoom-reset").addEventListener("click", () => universe.resetView());

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      $(`tab-${btn.dataset.tab}`).classList.add("active");
      if (btn.dataset.tab === "charts") drawMetricsChart();
    });
  });

  $("btn-toggle-deck").addEventListener("click", (e) => {
    const shell = document.querySelector(".app-shell");
    const collapsed = shell.classList.toggle("deck-collapsed");
    e.target.textContent = collapsed ? "Expand" : "Collapse";
    setTimeout(() => universe.resize(), 60);
  });

  // ------------------------------------------------------------------
  // 60 FPS Animation Loop
  // ------------------------------------------------------------------
  function frameLoop(ts) {
    universe.render(ts);
    renderInspectorCanvas(ts * 0.001);
    requestAnimationFrame(frameLoop);
  }

  fetch("/api/universe?limit=3500")
    .then((r) => (r.ok ? r.json() : null))
    .then((data) => { if (data) handleFrame(data); })
    .catch(() => {});
  connectWebSocket();
  refreshAnalyticsTabs();
  requestAnimationFrame(frameLoop);
})();
