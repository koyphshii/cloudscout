let META = null;
let CURRENT = null;

const el = (id) => document.getElementById(id);

function setOptions(selectEl, items, includeAllLabel) {
  const prev = selectEl.value;
  selectEl.innerHTML = "";
  if (includeAllLabel) {
    const opt = document.createElement("option");
    opt.value = includeAllLabel.value;
    opt.textContent = includeAllLabel.label;
    selectEl.appendChild(opt);
  }
  for (const item of items) {
    const opt = document.createElement("option");
    opt.value = item.value;
    opt.textContent = item.label;
    selectEl.appendChild(opt);
  }
  if ([...selectEl.options].some((o) => o.value === prev)) {
    selectEl.value = prev;
  }
}

function updateDependentFilters() {
  if (!META) return;
  const opp = el("f-opponent").value;
  const targetName = opp && opp !== "none" ? opp : el("f-team").value;
  const teamObj = META.teams.find((t) => t.name === targetName) || META.teams[0];
  if (!teamObj) return;

  setOptions(
    el("f-map"),
    teamObj.maps.map((m) => ({ value: m, label: m.toUpperCase() })),
    null
  );
  setOptions(
    el("f-player"),
    teamObj.players.map((p) => ({ value: p, label: p })),
    { value: "all", label: "All Players" }
  );
  setOptions(
    el("f-agent"),
    teamObj.agents.map((a) => ({ value: a, label: a })),
    { value: "all", label: "All Agents" }
  );
}

function drawTacticalCanvas(data) {
  const canvas = el("tactical-canvas");
  const ctx = canvas.getContext("2d");
  const W = canvas.width;
  const H = canvas.height;
  const pad = 36;
  const innerW = W - pad * 2;
  const innerH = H - pad * 2;

  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = "#060a10";
  ctx.fillRect(0, 0, W, H);

  const toX = (nx) => pad + nx * innerW;
  const toY = (ny) => pad + (1 - ny) * innerH;

  // Draw 3x3 tactical sector grid
  ctx.strokeStyle = "rgba(56, 189, 248, 0.14)";
  ctx.lineWidth = 1;
  for (let i = 0; i <= 3; i++) {
    const gx = pad + (innerW / 3) * i;
    const gy = pad + (innerH / 3) * i;
    ctx.beginPath();
    ctx.moveTo(gx, pad);
    ctx.lineTo(gx, pad + innerH);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(pad, gy);
    ctx.lineTo(pad + innerW, gy);
    ctx.stroke();
  }

  // Draw real VALORANT map callout zones (sites, lanes, mid)
  const zones = data.utility.map_zones || [];
  if (zones.length > 0) {
    for (const z of zones) {
      const zx = toX(z.nx);
      const zy = toY(z.ny);
      if (z.kind === "site") {
        ctx.fillStyle = "rgba(0, 174, 239, 0.08)";
        ctx.strokeStyle = "rgba(0, 174, 239, 0.4)";
        ctx.lineWidth = 1.2;
        ctx.beginPath();
        ctx.roundRect(zx - 34, zy - 14, 68, 28, 6);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "rgba(186, 230, 253, 0.85)";
        ctx.font = "bold 11px monospace";
        ctx.fillText(z.name, zx - 22, zy + 4);
      } else {
        ctx.fillStyle = "rgba(148, 163, 184, 0.55)";
        ctx.font = "10px monospace";
        ctx.fillText(z.name, zx - 26, zy + 3);
      }
    }
  } else {
    const rows = ["North", "Center", "South"];
    const cols = ["West", "Mid", "East"];
    ctx.fillStyle = "rgba(139, 155, 180, 0.35)";
    ctx.font = "11px monospace";
    for (let r = 0; r < 3; r++) {
      for (let c = 0; c < 3; c++) {
        ctx.fillText(
          `${rows[r]}-${cols[c]}`,
          pad + (innerW / 3) * c + 8,
          pad + (innerH / 3) * r + 18
        );
      }
    }
  }

  const showHeat = el("layer-heat").checked;
  const showAim = el("layer-aim").checked;
  const showOp = el("layer-op").checked;
  const showPoints = el("layer-points").checked;

  // Raw cast scatter
  if (showPoints && data.utility.points) {
    for (const pt of data.utility.points) {
      const px = toX(pt.nx);
      const py = toY(pt.ny);
      ctx.fillStyle =
        pt.category === "placeable"
          ? "rgba(0, 174, 239, 0.55)"
          : pt.category === "smoke"
            ? "rgba(168, 85, 247, 0.45)"
            : "rgba(34, 197, 94, 0.4)";
      ctx.beginPath();
      ctx.arc(px, py, 3, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // Utility cluster heatmap + aim vectors
  if (showHeat && data.utility.clusters.length > 0) {
    const maxCount = Math.max(1, data.utility.clusters[0].count);
    for (const cl of data.utility.clusters) {
      const cx = toX(cl.nx);
      const cy = toY(cl.ny);
      const ratio = cl.count / maxCount;
      const rad = 14 + ratio * 28;

      const grad = ctx.createRadialGradient(cx, cy, 2, cx, cy, rad);
      grad.addColorStop(0, `rgba(0, 174, 239, ${0.35 + ratio * 0.45})`);
      grad.addColorStop(1, "rgba(0, 174, 239, 0)");
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(cx, cy, rad, 0, Math.PI * 2);
      ctx.fill();

      ctx.strokeStyle = "rgba(0, 174, 239, 0.85)";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(cx, cy, 7 + ratio * 8, 0, Math.PI * 2);
      ctx.stroke();

      if (showAim) {
        const ax = cx + cl.aim_x * 26;
        const ay = cy - cl.aim_y * 26;
        ctx.strokeStyle = "rgba(255, 255, 255, 0.85)";
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(ax, ay);
        ctx.stroke();
      }

      ctx.fillStyle = "#ffffff";
      ctx.font = "bold 10px monospace";
      ctx.fillText(String(cl.count), cx - 6, cy + 3);
    }
  }

  // Operator kill sightlines (Killer -> Victim)
  if (showOp && data.operator.sightlines) {
    for (const sl of data.operator.sightlines) {
      const kx = toX(sl.kx);
      const ky = toY(sl.ky);
      const vx = toX(sl.vx);
      const vy = toY(sl.vy);

      ctx.strokeStyle = sl.first_kill
        ? "rgba(245, 158, 11, 0.9)"
        : "rgba(239, 68, 68, 0.65)";
      ctx.lineWidth = sl.first_kill ? 2.2 : 1.3;
      ctx.beginPath();
      ctx.moveTo(kx, ky);
      ctx.lineTo(vx, vy);
      ctx.stroke();

      // Killer origin marker
      ctx.fillStyle = sl.first_kill ? "#f59e0b" : "#ef4444";
      ctx.beginPath();
      ctx.arc(kx, ky, sl.first_kill ? 4.5 : 3.2, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // Coordinate bounds footer
  const b = data.utility.bounds;
  ctx.fillStyle = "#8b9bb4";
  ctx.font = "11px monospace";
  ctx.fillText(
    `${data.utility.map.toUpperCase()} | X:[${Math.round(b.min_x)}, ${Math.round(b.max_x)}] Y:[${Math.round(b.min_y)}, ${Math.round(b.max_y)}]`,
    pad,
    H - 12
  );
}

function renderReport(data) {
  CURRENT = data;
  const f = data.filters;
  el("map-heading").textContent = `${f.scouted_team} on ${f.map.toUpperCase()} (${f.side})`;
  el("sample-banner").textContent =
    `Utility sample: n=${data.utility.sample_size.casts} casts across ${data.utility.sample_size.rounds} rounds (${data.utility.sample_size.games} maps) | Op kills: ${data.operator.sample_size.op_kills}`;

  drawTacticalCanvas(data);

  // Anti-strat callouts
  const antiList = el("antistrat-list");
  antiList.innerHTML = "";
  for (const c of data.antistrat.callouts) {
    const div = document.createElement("div");
    div.className = `callout ${c.priority}`;
    div.innerHTML = `
      <div class="callout-title">[${c.priority}] ${c.category}: ${c.title}</div>
      <div class="callout-ev">Evidence: ${c.evidence}</div>
      <div class="callout-counter">Counter-call: ${c.counter_call}</div>
    `;
    antiList.appendChild(div);
  }

  const cmpEl = el("self-compare");
  if (data.antistrat.comparison) {
    const cmp = data.antistrat.comparison;
    cmpEl.style.display = "block";
    cmpEl.textContent =
      `SELF-SCOUT DELTA | ${cmp.self_team}: Op Buy ${cmp.self.op_buy_rate_full_buy_pct}% (WR ${cmp.self.op_round_win_rate_pct}%), ${cmp.self.placeable_casts} placeables  vs  ${cmp.opponent_team}: Op Buy ${cmp.opponent.op_buy_rate_full_buy_pct}% (WR ${cmp.opponent.op_round_win_rate_pct}%), ${cmp.opponent.placeable_casts} placeables`;
  } else {
    cmpEl.style.display = "none";
  }

  // Operator KPIs
  const op = data.operator;
  el("op-sample-pill").textContent =
    `n=${op.sample_size.op_rounds}/${op.sample_size.full_buy_rounds} full-buy rds`;
  el("kpi-op-buy").textContent = `${op.op_buy_rate_full_buy_pct}%`;
  el("kpi-op-wr").textContent = `${op.op_round_win_rate_pct}%`;
  el("kpi-rifle-wr").textContent = `${op.no_op_full_buy_win_rate_pct}%`;
  el("kpi-op-fk").textContent = `${op.op_opening_duel.win_rate_pct}%`;

  const opBody = el("op-players-body");
  opBody.innerHTML = "";
  if (op.players.length === 0) {
    opBody.innerHTML = `<tr><td colspan="5" class="muted">No Operator rounds in current filter sample.</td></tr>`;
  } else {
    for (const p of op.players) {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${p.player}</td><td>${p.op_rounds}</td><td>${p.op_kills}</td><td>${p.op_first_kills}</td><td>${p.kills_per_op_round}</td>`;
      opBody.appendChild(tr);
    }
  }

  // Clusters table
  const tp = data.utility.timing_phases;
  el("util-timing-pill").textContent =
    `Early ${tp.early_0_20s} | Mid ${tp.mid_20_55s} | Late ${tp.late_55s_plus}`;

  // Timing histogram bars
  const hist = data.utility.timing_histogram || [];
  const maxHist = Math.max(1, ...hist.map((h) => h.count));
  const barsEl = el("timing-bars");
  barsEl.innerHTML = "";
  for (const h of hist) {
    const pct = Math.max(4, Math.round((h.count / maxHist) * 100));
    const col = document.createElement("div");
    col.className = "t-col";
    col.innerHTML = `
      <div class="t-lbl">${h.count}</div>
      <div class="t-bar-wrap"><div class="t-bar" style="height:${pct}%"></div></div>
      <div class="t-lbl">${h.bucket}</div>
    `;
    barsEl.appendChild(col);
  }

  // Default recurring early setups
  const setups = data.utility.default_setups || [];
  el("setups-count").textContent = setups.length ? `${setups.length} recurring early setups` : "";
  const chipsEl = el("default-setups");
  chipsEl.innerHTML = "";
  for (const s of setups.slice(0, 5)) {
    const chip = document.createElement("span");
    chip.className = "setup-chip";
    chip.textContent = `${s.signature} (${s.rounds}r / ${s.rate_pct}%)`;
    chipsEl.appendChild(chip);
  }
  const clBody = el("clusters-body");
  clBody.innerHTML = "";
  if (data.utility.clusters.length === 0) {
    clBody.innerHTML = `<tr><td colspan="5" class="muted">No utility casts match current filters.</td></tr>`;
  } else {
    for (const cl of data.utility.clusters.slice(0, 10)) {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${cl.sector}</td><td>${cl.top_ability}</td><td>${cl.top_player}</td><td>${cl.count} (${cl.rounds_seen}r)</td><td>${cl.avg_elapsed_s}s</td>`;
      clBody.appendChild(tr);
    }
  }
}

async function runScout() {
  const params = new URLSearchParams({
    team: el("f-team").value,
    opponent: el("f-opponent").value,
    map: el("f-map").value,
    side: el("f-side").value,
    category: el("f-category").value,
    phase: el("f-phase").value,
    player: el("f-player").value,
    agent: el("f-agent").value,
  });
  const res = await fetch(`/api/scout?${params.toString()}`);
  const data = await res.json();
  renderReport(data);
}

async function init() {
  const res = await fetch("/api/meta");
  META = await res.json();

  el("dataset-badge").textContent =
    `${META.source === "grid" ? "LIVE GRID PRO DATA" : "SYNTHETIC DEMO"} | ${META.series_loaded} series | ${META.games_loaded} maps | ${META.total_casts.toLocaleString()} casts`;

  setOptions(
    el("f-team"),
    META.teams.map((t) => ({ value: t.name, label: `${t.name} (${t.rounds}r)` })),
    null
  );
  setOptions(
    el("f-opponent"),
    META.teams.map((t) => ({ value: t.name, label: `${t.name} (${t.rounds}r)` })),
    { value: "none", label: "Self-Scout Only" }
  );

  // Default to Cloud9 if present
  const c9 = META.teams.find((t) => t.name === "Cloud9");
  if (c9) el("f-team").value = c9.name;

  updateDependentFilters();
  await runScout();

  for (const id of ["f-team", "f-opponent"]) {
    el(id).addEventListener("change", () => {
      updateDependentFilters();
      runScout();
    });
  }
  for (const id of ["f-map", "f-side", "f-category", "f-phase", "f-player", "f-agent"]) {
    el(id).addEventListener("change", runScout);
  }
  for (const id of ["layer-heat", "layer-aim", "layer-op", "layer-points"]) {
    el(id).addEventListener("change", () => {
      if (CURRENT) drawTacticalCanvas(CURRENT);
    });
  }

  el("btn-export").addEventListener("click", () => {
    if (!CURRENT || !CURRENT.dossier_markdown) return;
    navigator.clipboard.writeText(CURRENT.dossier_markdown).then(() => {
      el("btn-export").textContent = "Copied Dossier!";
      setTimeout(() => {
        el("btn-export").textContent = "Copy Coach Dossier";
      }, 1600);
    });
  });

  // Interactive hover inspector on tactical canvas
  el("tactical-canvas").addEventListener("mousemove", (ev) => {
    if (!CURRENT) return;
    const canvas = el("tactical-canvas");
    const rect = canvas.getBoundingClientRect();
    const mx = ((ev.clientX - rect.left) / rect.width) * canvas.width;
    const my = ((ev.clientY - rect.top) / rect.height) * canvas.height;
    const pad = 36;
    const innerW = canvas.width - pad * 2;
    const innerH = canvas.height - pad * 2;
    const toX = (nx) => pad + nx * innerW;
    const toY = (ny) => pad + (1 - ny) * innerH;

    let bestCl = null;
    let bestDist = 28;
    for (const cl of CURRENT.utility.clusters || []) {
      const d = Math.hypot(toX(cl.nx) - mx, toY(cl.ny) - my);
      if (d < bestDist) {
        bestDist = d;
        bestCl = cl;
      }
    }
    if (bestCl) {
      el("hover-readout").textContent =
        `CLUSTER @ ${bestCl.sector} | ${bestCl.top_player} (${bestCl.top_agent}) -> ${bestCl.top_ability} | n=${bestCl.count} casts in ${bestCl.rounds_seen} rounds | avg ${bestCl.avg_elapsed_s}s`;
      return;
    }

    for (const sl of CURRENT.operator.sightlines || []) {
      const d = Math.hypot(toX(sl.kx) - mx, toY(sl.ky) - my);
      if (d < 16) {
        el("hover-readout").textContent =
          `OP SIGHTLINE @ ${sl.sector} | ${sl.killer} -> ${sl.victim} (Round ${sl.round}, ${sl.elapsed_s}s${sl.first_kill ? ", FIRST KILL" : ""})`;
        return;
      }
    }
  });
}

init();
