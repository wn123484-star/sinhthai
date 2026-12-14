// Context-Aware Vietnamese Inspector (Cell DNA / Matter / Cave L1-L5) [ALIFE-V2-T030]
(function (global) {
  "use strict";

  const MATTER_NAMES_VI = {
    food: "Tinh thể Dưỡng chất (.food)",
    plsm: "Bào tử Plasmid Di truyền HGT (.plsm)",
    flor: "Quần thể Thực vật Tự dưỡng (.flor)",
    myco: "Mạng Sợi Nấm Cộng sinh (.myco)",
    vent: "Miệng Phun Địa nhiệt (.vent)",
    seed: "Bào tử Ẩn sinh Cryptobiosis (.seed)",
    dung: "Chất hữu cơ Phân rã (.dung)",
    virx: "Thực khuẩn thể Bacteriophage (.virx)",
    pher: "Đám mây Tín hiệu Pheromone (.pher)",
    dfhd: "Cơ chất Khoáng Đa hình (.dfhd)",
    toxn: "Muối Độc chất Sinh hóa (.toxn)",
    bone: "Khoáng Xương Hóa thạch (.bone)",
    biof: "Màng Sinh học Giao Thoa (.biof)",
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
      if (e.ext === "plsm") {
        const pd = data.dna || {};
        const pTraits = Object.entries(pd.traits || {}).map(([k, v]) => {
          const info = global.GodEyeApi.getTraitInfo(k);
          return `<span class="trait-chip-active" title="${escHtml(info.desc_vi || "")}">${escHtml(info.name_vi || k)} Lv.${v}</span>`;
        }).join("") || `<span class="muted">Không có allele</span>`;
        const pMotif = (pd.motif || []).map((m) => `<span class="op-chip">${escHtml(m)}</span>`).join("") || `<span class="muted">Không có</span>`;
        renderInspectorMessage(`
          <div class="insp-card">
            <strong>🧬 ${escHtml(MATTER_NAMES_VI.plsm)}</strong>
            <div class="muted">Nguồn loài: <code>${escHtml(pd.source_species || e.species_hash || "PLASMID")}</code></div>
            <div class="kv-grid">
              <div class="kv-item"><span>Mã bào tử</span><strong>${escHtml(e.entity_id)}</strong></div>
              <div class="kv-item"><span>Năng lượng</span><strong>${e.energy}</strong></div>
              <div class="kv-item"><span>Hết hạn TTL</span><strong>Tick ${e.expires_tick}</strong></div>
              <div class="kv-item"><span>Con đường chuyển hóa</span><strong>${escHtml(pd.pathway || "Trung lập")}</strong></div>
            </div>
            <strong>✨ Allele Chuyển Gen Ngang (HGT)</strong>
            <div class="chip-row">${pTraits}</div>
            <strong>🧠 Mô-típ Bản Năng Kèm Theo</strong>
            <div class="chip-row">${pMotif}</div>
            <div class="kv-item"><span>Sinh cảnh hiện tại</span><strong>${escHtml(e.rel_path)}</strong></div>
          </div>
        `);
        return;
      }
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
      const genInfo = data.genome || {};
      const sp = data.species || {};
      const roleVi = global.GodEyeApi.ROLE_VI[sp.diet_role] || "Ăn thực vật";
      const brainOps = dna.brain || [];
      const brainChips = brainOps.map((op) => {
        const st = String(op).startsWith("IF_") ? "border-color:#38bdf8;color:#38bdf8" : ((op === "SHARE_KIN" || op === "TEND_FLORA" || op === "CROSS_BRIDGE" || op === "ABSORB_PLASMID") ? "border-color:#10b981;color:#10b981" : (op === "FLEE_PREDATOR" || op === "SEEK_FOOD" || op === "HUNT_PREY" || op === "REST" ? "border-color:#fbbf24;color:#fbbf24" : ""));
        return `<span class="op-chip" style="${st}">${escHtml(op)}</span>`;
      }).join("");
      const iqEst = genInfo.iq ?? 0;
      const gciVal = genInfo.gci ?? 0;
      const ploidyLbl = genInfo.ploidy === 3 ? "Tam bội (3n)" : (genInfo.ploidy === 2 ? "Lưỡng bội (2n)" : "Đơn bội (1n)");
      const regChips = Object.entries(genInfo.reg_switches || dna.reg_switches || {}).map(([rk, rv]) => `<span class="op-chip">${escHtml(rk)} → ${escHtml(rv)}</span>`).join("") || `<span class="muted">Chưa kích hoạt công tắc GRN</span>`;
      const synChips = (genInfo.active_synergies || []).map((s) => `<span class="synergy-chip" title="${escHtml(s.desc_vi || "")}">✨ ${escHtml(s.name_vi)}</span>`).join("") || `<span class="muted">Chưa đạt tổ hợp hợp lực Epistasis</span>`;
      const organChips = (genInfo.organs_vi || []).map((o) => `<span class="ecotone-pill">${escHtml(o)}</span>`).join("") || `<span class="muted">Tế bào sơ cấp</span>`;
      const AXIS_LABELS = [
        ["armor_defense", "🛡️ Phòng thủ & Giáp"],
        ["predation_offense", "⚔️ Khí giới Săn mồi"],
        ["sensory_acuity", "👁️ Giác quan & Định vị"],
        ["cognition_gci", "🧠 Thần kinh & GCI"],
        ["metabolism_efficiency", "⚡ Chuyển hóa & Dự trữ"],
        ["immunity_detox", "🧪 Miễn dịch & Khử độc"],
        ["ecotone_mobility", "🌐 Vượt Hành lang & Đào"],
        ["hgt_plasticity", "🧬 HGT Plasmid & Biểu sinh"],
        ["extremophile_resilience", "❄️ Kháng Khắc nghiệt"],
        ["symbiosis_social", "🌿 Cộng sinh & Xã hội"],
      ];
      const axesObj = genInfo.axes || {};
      const axisBars = AXIS_LABELS.map(([ak, lbl]) => {
        const v = Number(axesObj[ak] || 0);
        return `<div style="display:flex;flex-direction:column;gap:2px;font-size:11px"><div style="display:flex;justify-content:space-between"><span>${lbl}</span><b>${v}/100</b></div><div class="prog-track" style="height:5px"><div class="prog-fill" style="width:${Math.min(100, v)}%"></div></div></div>`;
      }).join("");
      const digestChips = (dna.digest || []).map((d) => `<span class="op-chip">${escHtml(d)}</span>`).join("");
      const traitEntries = Object.entries(dna.traits || {}).filter(([, v]) => Number(v) > 0);
      const traitChips = traitEntries.length
        ? traitEntries.map(([k, v]) => {
            const info = global.GodEyeApi.getTraitInfo(k);
            const label = info.name_vi || TRAIT_NAMES_VI[k] || k;
            const tip = info.desc_vi ? ` title="${escHtml(info.desc_vi)}"` : "";
            return `<span class="trait-chip-active"${tip}>${escHtml(label)} Lv.${v}</span>`;
          }).join("")
        : `<span class="muted">Chưa đột biến allele chuyên hóa</span>`;
      const toxText = dna.toxic_hash ? `☣️ Độc sinh học (${escHtml(dna.toxic_hash)})` : "Không độc tố";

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
          <strong>📊 Sinh Lý, Kiến Trúc Hệ Gen &amp; Gia Phả</strong>
          <div class="kv-grid">
            <div class="kv-item"><span>Phức hợp Hệ Gen (GCI)</span><strong>🧬 ${gciVal} / 100</strong></div>
            <div class="kv-item"><span>Thị giác &amp; Trí tuệ IQ</span><strong>Vis ${dna.vision ?? 0}/3 • 🧠 ${iqEst}/100</strong></div>
            <div class="kv-item"><span>Độ bội NST &amp; Số lĩnh vực</span><strong>${ploidyLbl} • ${genInfo.domain_diversity ?? 0}/32</strong></div>
            <div class="kv-item"><span>Con đường chuyển hóa</span><strong>${escHtml(genInfo.pathway_vi || "Cơ bản")}</strong></div>
            <div class="kv-item"><span>Năng lượng / Chi phí BMR</span><strong>${e.energy} • BMR ${e.bmr}/t</strong></div>
            <div class="kv-item"><span>Hành động (Max AP) / Hiệu suất</span><strong>${dna.max_ap ?? 1} AP • ${dna.efficiency_pct ?? 50}%</strong></div>
            <div class="kv-item"><span>Phòng thủ Hóa sinh</span><strong>${toxText}</strong></div>
            <div class="kv-item"><span>Cha × Mẹ / Miễn dịch</span><strong>${escHtml(e.parent_m)} × ${escHtml(e.parent_f)} • ${e.infected_until_tick > e.updated_tick ? "Nhiễm .virx" : "Khỏe"}</strong></div>
          </div>
        </div>

        <div class="insp-card">
          <strong>🔬 10 Trục Sinh Lý &amp; Giải Phẫu Cơ Quan</strong>
          <div class="muted">Ổ sinh thái tối ưu: <strong>${escHtml(genInfo.niche_vi || "Đa sinh cảnh")}</strong></div>
          <div class="chip-row">${organChips}</div>
          <div style="display:flex;flex-direction:column;gap:5px;margin-top:4px">${axisBars}</div>
        </div>

        <div class="insp-card">
          <strong>✨ Hợp Lực Gen (Epistasis)</strong>
          <div class="chip-row">${synChips}</div>
          <strong>🎛️ Mạng Điều Hòa Biểu Sinh (GRN)</strong>
          <div class="chip-row">${regChips}</div>
          <strong>🥗 Phổ Sinh Dưỡng (Digest)</strong>
          <div class="chip-row">${digestChips}</div>
          <strong>🧬 Các Allele Đang Biểu Hiện (${traitEntries.length})</strong>
          <div class="chip-row">${traitChips}</div>
          <strong>🧠 Chuỗi Bản Năng Hành Vi (Brain)</strong>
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

      const corList = data.corridors || [];
      const chem = data.chemistry || {};
      const corTypeVi = (t) => t === "CROSS_BIOME" ? "Giao Thoa" : (t === "SAME_TIER" ? "Cùng tầng" : (t === "BIO_EXCAVATED" ? "Đào thông" : "Xuyên tầng"));
      const corHtml = corList.length
        ? corList.map((c) => `<span class="ecotone-pill">🌐 ${corTypeVi(c.bridge_type)} • ${escHtml(c.biome_mix)} • Ổn định ${c.stability}% • Lưu lượng ${c.flux_count}</span>`).join("")
        : `<span class="muted">Chưa nối hành lang chéo nào</span>`;

      renderInspectorMessage(`
        <div class="insp-card">
          <strong>${f.biome === "ECOTONE" ? "🌐 Vùng Chuyển Tiếp Giao Thoa (Ecotone)" : `🕳️ Sinh Cảnh Tầng L${f.level} — ${escHtml(biomeVi)}`}</strong>
          <div class="muted">${escHtml(f.rel_path)}</div>
          <div class="kv-grid">
            <div class="kv-item"><span>Sức chứa tệp</span><strong>${f.file_count} / 500</strong></div>
            <div class="kv-item"><span>Tín hiệu Pheromone</span><strong>_P${String(f.pheromone).padStart(2, "0")}</strong></div>
            <div class="kv-item"><span>Nhiệt độ / Độ pH</span><strong>${chem.temp_c ?? 20}°C • pH ${((chem.ph_x10 ?? 70) / 10).toFixed(1)}</strong></div>
            <div class="kv-item"><span>Độ mặn / Khoáng / Oxy</span><strong>${chem.salinity ?? 30}% • M${chem.mineral ?? 50} • O₂ ${chem.oxygen ?? 70}%</strong></div>
            <div class="kv-item"><span>Kiến tạo bởi</span><strong>${escHtml(f.dug_by_species || "GENESIS")}</strong></div>
            <div class="kv-item"><span>Khởi tạo tại Tick</span><strong>${f.created_tick || 0}</strong></div>
            <div class="kv-item"><span>Sinh vật / Dưỡng chất / Plasmid</span><strong>${bd.cell || 0} .cell • ${bd.food || 0} .food • ${bd.plsm || 0} .plsm</strong></div>
            <div class="kv-item"><span>Sinh quyển (.flor/.myco/.vent/.seed)</span><strong>${bd.flor || 0} • ${bd.myco || 0} • ${bd.vent || 0} • ${bd.seed || 0}</strong></div>
            <div class="kv-item"><span>Phân rã / Thực khuẩn / Khoáng trơ</span><strong>${bd.dung || 0} • ${bd.virx || 0} • ${bd.inert || 0}</strong></div>
            <div class="kv-item"><span>Tổng năng lượng sinh cảnh</span><strong>${data.total_energy || 0}</strong></div>
          </div>
          <strong>🌐 Hành Lang Giao Thoa, Cùng Tầng &amp; Xuyên Tầng Đang Kết Nối</strong>
          <div class="chip-row">${corHtml}</div>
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
