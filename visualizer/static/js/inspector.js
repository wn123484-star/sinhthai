// Context-Aware Vietnamese Inspector (Cell DNA / Matter / Cave L1-L5) [ALIFE-V2-T030]
(function (global) {
  "use strict";

  const MATTER_NAMES_VI = {
    food: "Tinh thể Thức ăn (.food)",
    flor: "Cụm Thực vật Tự dưỡng (.flor)",
    myco: "Mạng Nấm Cộng sinh Địa hạ (.myco)",
    vent: "Suối Khoáng Địa nhiệt (.vent)",
    seed: "Bào tử Ngủ đông Cryptobiosis (.seed)",
    dung: "Chất thải Hữu cơ (.dung)",
    virx: "Thực khuẩn thể Virus (.virx)",
    pher: "Đám mây Mùi Pheromone (.pher)",
    dfhd: "Rác trơ Đa hình (.dfhd)",
    toxn: "Muối Độc tố Trơ (.toxn)",
    bone: "Khoáng Xương Trơ (.bone)",
  };

  const TRAIT_NAMES_VI = {
    armor: "🛡️ Giáp sừng",
    ferocity: "⚔️ Nanh săn",
    antitoxin: "🧪 Kháng độc",
    chemosynthesis: "⚗️ Hóa tổng hợp",
    cold_resist: "❄️ Chịu lạnh",
    keen_sense: "🎯 Giác quan bén",
    photosym: "🌿 Cộng sinh quang hợp",
    burrow: "⛏️ Đào địa đạo sâu",
  };

  function escHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function renderInspectorMessage(html) {
    const body = document.getElementById("inspector-body");
    const drawer = document.getElementById("inspector-drawer");
    if (drawer) drawer.classList.remove("collapsed");
    if (body) body.innerHTML = html;
  }

  async function inspectEntity(entityId, canvasCtrl) {
    try {
      await global.GodEyeApi.loadTraitsCatalog();
      const data = await global.GodEyeApi.getCreature(entityId);
      const e = data.entity || {};
      if (e.ext !== "cell") {
        const label = MATTER_NAMES_VI[e.ext] || `Vật chất đột biến (.${e.ext})`;
        const subTag = e.subtype ? `.${e.ext}_${String(e.subtype).toLowerCase()}` : `.${e.ext}`;
        renderInspectorMessage(`
          <div class="insp-card">
            <strong>🧪 ${escHtml(label)}</strong>
            <div class="muted">Định danh hậu tố: <code>${escHtml(subTag)}</code> • Tệp: <code>${escHtml(e.filename || "")}</code></div>
            <div class="kv-grid">
              <div class="kv-item"><span>Mã thực thể</span><strong>${escHtml(e.entity_id)}</strong></div>
              <div class="kv-item"><span>Năng lượng</span><strong>${e.energy} (Kẹt: ${e.trapped_energy})</strong></div>
              <div class="kv-item"><span>Tuổi thọ TTL / Hết hạn</span><strong>${e.ttl > 0 ? `Tick ${e.expires_tick}` : "Trơ dài hạn"}</strong></div>
              <div class="kv-item"><span>Độ bền vật lý</span><strong>${e.durability || 0}</strong></div>
            </div>
            <div class="kv-item"><span>Đang nằm tại hang</span><strong>${escHtml(e.rel_path)}</strong></div>
          </div>
        `);
        return;
      }

      const dna = data.dna || {};
      const sp = data.species || {};
      const roleVi = global.GodEyeApi.ROLE_VI[sp.diet_role] || "Ăn cỏ";
      const brainOps = dna.brain || [];
      const brainChips = brainOps.map((op) => {
        const cls = String(op).startsWith("IF_") ? "op-chip" : ((op === "SHARE_KIN" || op === "TEND_FLORA") ? "op-chip" : "op-chip");
        const st = String(op).startsWith("IF_") ? "border-color:#38bdf8;color:#38bdf8" : ((op === "SHARE_KIN" || op === "TEND_FLORA") ? "border-color:#10b981;color:#10b981" : (op === "FLEE_PREDATOR" || op === "SEEK_FOOD" || op === "HUNT_PREY" || op === "REST" ? "border-color:#fbbf24;color:#fbbf24" : ""));
        return `<span class="${cls}" style="${st}">${escHtml(op)}</span>`;
      }).join("");
      const gatesN = new Set(brainOps.filter((op) => String(op).startsWith("IF_"))).size;
      const smartN = new Set(brainOps.filter((op) => ["SEEK_FOOD", "HUNT_PREY", "FLEE_PREDATOR", "SHARE_KIN", "TEND_FLORA", "REST"].includes(op))).size;
      const iqEst = Math.min(100, (dna.vision ?? 0) * 8 + Math.min(24, gatesN * 8) + Math.min(28, smartN * 7) + (brainOps.includes("SHARE_KIN") ? 6 : 0) + (brainOps.includes("TEND_FLORA") ? 6 : 0));
      const digestChips = (dna.digest || []).map((d) => `<span class="op-chip">${escHtml(d)}</span>`).join("");
      const traitEntries = Object.entries(dna.traits || {}).filter(([, v]) => Number(v) > 0);
      const traitChips = traitEntries.length
        ? traitEntries.map(([k, v]) => {
            const info = global.GodEyeApi.getTraitInfo(k);
            const label = info.name_vi || TRAIT_NAMES_VI[k] || k;
            const tip = info.desc_vi ? ` title="${escHtml(info.desc_vi)}"` : "";
            return `<span class="trait-chip-active"${tip}>${escHtml(label)} Lv.${v}</span>`;
          }).join("")
        : `<span class="muted">Chưa đột biến thuộc tính mới</span>`;
      const toxText = dna.toxic_hash ? `☣️ Có độc (${escHtml(dna.toxic_hash)})` : "Không độc tố";

      renderInspectorMessage(`
        <div class="insp-card">
          <div class="insp-hero">
            <div class="insp-svg-box">${data.svg || "🧬"}</div>
            <div>
              <strong>${escHtml(sp.name || e.species_hash)}</strong>
              <div class="muted">${escHtml(roleVi)} [${escHtml(e.subtype || sp.evo_tag || "BASE")}] • Thế hệ ${e.generation}</div>
              <div class="muted">Mã loài: <code>${escHtml(e.species_hash)}</code> • Điểm ưu tú: <b>${sp.fitness_score ?? 0}</b></div>
            </div>
          </div>
          <div class="toolbar">
            <button id="btn-follow-cell" class="btn-ctl primary">🎯 Bám theo</button>
            <button id="btn-save-cell-gene" class="btn-ctl accent">🧬 Chắt lọc lưu Gen</button>
          </div>
          <div id="gene-save-inline" class="insp-card hidden">
            <input id="inp-gene-name" class="txt-input" value="${escHtml(sp.name || e.entity_id)}" placeholder="Đặt tên nhánh Gen..." />
            <input id="inp-gene-notes" class="txt-input" placeholder="Ghi chú đặc điểm ưu việt..." />
            <button id="btn-confirm-save-gene" class="btn-ctl primary">💾 Lưu vào Ngân hàng Gen</button>
          </div>
        </div>

        <div class="insp-card">
          <strong>📊 Sinh Lý &amp; Gia Phả</strong>
          <div class="kv-grid">
            <div class="kv-item"><span>Năng lượng</span><strong>${e.energy} / 2000</strong></div>
            <div class="kv-item"><span>Chi phí BMR / Tick</span><strong>${e.bmr}</strong></div>
            <div class="kv-item"><span>Thị giác (Vision)</span><strong>${dna.vision ?? 0} • 🧠 IQ ~${iqEst}</strong></div>
            <div class="kv-item"><span>Hành động (Max AP)</span><strong>${dna.max_ap ?? 1}</strong></div>
            <div class="kv-item"><span>Hiệu suất tiêu hóa</span><strong>${dna.efficiency_pct ?? 50}%</strong></div>
            <div class="kv-item"><span>Phòng thủ Độc tố</span><strong>${toxText}</strong></div>
            <div class="kv-item"><span>Cha / Mẹ</span><strong>${escHtml(e.parent_m)} × ${escHtml(e.parent_f)}</strong></div>
            <div class="kv-item"><span>Nhiễm virus</span><strong>${e.infected_until_tick > e.updated_tick ? "Có (BMR x2)" : "Khỏe mạnh"}</strong></div>
          </div>
        </div>

        <div class="insp-card">
          <strong>🥗 Phổ Tiêu Hóa (Digest)</strong>
          <div class="chip-row">${digestChips}</div>
          <strong>✨ Thuộc Tính Tiến Hóa (Traits)</strong>
          <div class="chip-row">${traitChips}</div>
          <strong>🧠 Chuỗi Bản Năng Đầy Đủ (Brain)</strong>
          <div class="chip-row">${brainChips}</div>
          <div class="muted">Tệp: <code>${escHtml(e.filename || "")}</code> • Đồng loại: ${(data.siblings || []).length}</div>
        </div>
      `);

      const followBtn = document.getElementById("btn-follow-cell");
      if (followBtn && canvasCtrl) {
        followBtn.onclick = () => {
          canvasCtrl.followEntityId = canvasCtrl.followEntityId === entityId ? null : entityId;
          followBtn.textContent = canvasCtrl.followEntityId ? "🔓 Bỏ bám theo" : "🎯 Bám theo";
        };
      }
      const saveToggle = document.getElementById("btn-save-cell-gene");
      const saveBox = document.getElementById("gene-save-inline");
      if (saveToggle && saveBox) {
        saveToggle.onclick = () => saveBox.classList.toggle("hidden");
      }
      const confirmBtn = document.getElementById("btn-confirm-save-gene");
      if (confirmBtn) {
        confirmBtn.onclick = async () => {
          try {
            const nameVal = document.getElementById("inp-gene-name").value;
            const notesVal = document.getElementById("inp-gene-notes").value;
            await global.GodEyeApi.saveGene({ entity_id: entityId, custom_name: nameVal, notes: notesVal, is_favorite: true });
            global.GodEyeApi.showToast(`Đã lưu dòng Gen "${nameVal}" vào Ngân hàng Gen!`);
            saveBox.classList.add("hidden");
          } catch (err) {
            global.GodEyeApi.showToast(err.message, true);
          }
        };
      }
    } catch (err) {
      global.GodEyeApi.showToast(`Lỗi soi cá thể: ${err.message}`, true);
    }
  }

  async function inspectFolder(folderId) {
    try {
      const data = await global.GodEyeApi.getFolder(folderId);
      const f = data.folder || {};
      const bd = data.breakdown || {};
      const biomeVi = global.GodEyeApi.BIOME_VI[f.biome] || f.biome;
      const genes = (await global.GodEyeApi.getGeneBank()).items || [];
      const optHtml = genes.map((g) => `<option value="${escHtml(g.gene_id)}">${escHtml(g.custom_name)} (${escHtml(global.GodEyeApi.ROLE_VI[g.trophic_role] || g.trophic_role)})</option>`).join("");

      renderInspectorMessage(`
        <div class="insp-card">
          <strong>🕳️ Thông Tin Hang Tầng L${f.level} — ${escHtml(biomeVi)}</strong>
          <div class="muted">${escHtml(f.rel_path)}</div>
          <div class="kv-grid">
            <div class="kv-item"><span>Sức chứa tệp</span><strong>${f.file_count} / 500</strong></div>
            <div class="kv-item"><span>Mùi Pheromone</span><strong>_P${String(f.pheromone).padStart(2, "0")}</strong></div>
            <div class="kv-item"><span>Đào bởi loài</span><strong>${escHtml(f.dug_by_species || "GENESIS")}</strong></div>
            <div class="kv-item"><span>Khởi tạo tại Tick</span><strong>${f.created_tick || 0}</strong></div>
            <div class="kv-item"><span>Sinh vật / Thức ăn</span><strong>${bd.cell || 0} .cell • ${bd.food || 0} .food</strong></div>
            <div class="kv-item"><span>Sinh quyển (.flor/.myco/.vent/.seed)</span><strong>${bd.flor || 0} • ${bd.myco || 0} • ${bd.vent || 0} • ${bd.seed || 0}</strong></div>
            <div class="kv-item"><span>Phân rã / Virus / Rác</span><strong>${bd.dung || 0} • ${bd.virx || 0} • ${bd.inert || 0}</strong></div>
          </div>
          <div class="kv-item"><span>Tổng năng lượng trong hang</span><strong>${data.total_energy || 0}</strong></div>
        </div>
        <div class="insp-card">
          <strong>💉 Cấy Nhánh Gen Vào Hang Này</strong>
          ${genes.length ? `<select id="sel-cave-inject-gene" class="sel-input">${optHtml}</select>` : `<div class="muted">Chưa có mẫu trong Ngân hàng Gen — sẽ cấy chủng Thủy tổ mặc định.</div>`}
          <button id="btn-cave-inject" class="btn-ctl accent">💉 Cấy 4 cá thể vào ${escHtml(f.folder_id)}</button>
        </div>
      `);

      const injBtn = document.getElementById("btn-cave-inject");
      if (injBtn) {
        injBtn.onclick = async () => {
          const sel = document.getElementById("sel-cave-inject-gene");
          const gid = sel ? sel.value : "";
          try {
            await global.GodEyeApi.sendCommand("INJECT_LINEAGE", { gene_id: gid, folder_id: folderId, count: 4 });
            global.GodEyeApi.showToast(`Đã gửi lệnh cấy 4 cá thể vào hang ${folderId}!`);
          } catch (err) {
            global.GodEyeApi.showToast(err.message, true);
          }
        };
      }
    } catch (err) {
      global.GodEyeApi.showToast(`Lỗi soi hang: ${err.message}`, true);
    }
  }

  global.GodEyeInspector = { inspectEntity, inspectFolder };
})(window);
