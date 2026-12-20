let META = null;
let STATIC_BUNDLE = null;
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
  const pad = 34;
  const innerW = W - pad * 2;
  const innerH = H - pad * 2;

  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = "#07090b";
  ctx.fillRect(0, 0, W, H);

  const toX = (nx) => pad + nx * innerW;
  const toY = (ny) => pad + (1 - ny) * innerH;

  // Subtle 3x3 tactical sector grid
  ctx.strokeStyle = "rgba(159, 176, 196, 0.13)";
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

  // Real VALORANT map callout zones
  const zones = data.utility.map_zones || [];
  if (zones.length > 0) {
    for (const z of zones) {
      const zx = toX(z.nx);
      const zy = toY(z.ny);
      if (z.kind === "site") {
        ctx.fillStyle = "rgba(56, 214, 255, 0.08)";
        ctx.strokeStyle = "rgba(56, 214, 255, 0.36)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.roundRect(zx - 32, zy - 13, 64, 26, 5);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = "rgba(224, 246, 255, 0.88)";
        ctx.font = "600 10px 'JetBrains Mono', monospace";
        ctx.fillText(z.name, zx - 20, zy + 4);
      } else {
        ctx.fillStyle = "rgba(159, 176, 196, 0.55)";
        ctx.font = "10px 'JetBrains Mono', monospace";
        ctx.fillText(z.name, zx - 24, zy + 3);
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
          ? "rgba(56, 214, 255, 0.6)"
          : pt.category === "smoke"
            ? "rgba(168, 85, 247, 0.5)"
            : "rgba(52, 211, 153, 0.45)";
      ctx.beginPath();
      ctx.arc(px, py, 2.8, 0, Math.PI * 2);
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
      const rad = 14 + ratio * 26;

      const grad = ctx.createRadialGradient(cx, cy, 2, cx, cy, rad);
      grad.addColorStop(0, `rgba(56, 214, 255, ${0.32 + ratio * 0.42})`);
      grad.addColorStop(1, "rgba(56, 214, 255, 0)");
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(cx, cy, rad, 0, Math.PI * 2);
      ctx.fill();

      ctx.strokeStyle = "rgba(56, 214, 255, 0.9)";
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.arc(cx, cy, 7 + ratio * 8, 0, Math.PI * 2);
      ctx.stroke();

      if (showAim) {
        const ax = cx + cl.aim_x * 24;
        const ay = cy - cl.aim_y * 24;
        ctx.strokeStyle = "rgba(241, 245, 249, 0.88)";
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(ax, ay);
        ctx.stroke();
      }

      ctx.fillStyle = "#ffffff";
      ctx.font = "700 10px 'JetBrains Mono', monospace";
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
        ? "rgba(245, 185, 50, 0.92)"
        : "rgba(255, 84, 84, 0.72)";
      ctx.lineWidth = sl.first_kill ? 2.1 : 1.3;
      ctx.beginPath();
      ctx.moveTo(kx, ky);
      ctx.lineTo(vx, vy);
      ctx.stroke();

      ctx.fillStyle = sl.first_kill ? "#f5b932" : "#ff5454";
      ctx.beginPath();
      ctx.arc(kx, ky, sl.first_kill ? 4.4 : 3.2, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // Coordinate bounds footer
  const b = data.utility.bounds;
  ctx.fillStyle = "#68788c";
  ctx.font = "10px 'JetBrains Mono', monospace";
  ctx.fillText(
    `${data.utility.map.toUpperCase()} | X:[${Math.round(b.min_x)}, ${Math.round(b.max_x)}] Y:[${Math.round(b.min_y)}, ${Math.round(b.max_y)}]`,
    pad,
    H - 11
  );
}

function renderReport(data) {
  CURRENT = data;
  const f = data.filters;
  el("map-heading").textContent = `${f.scouted_team} on ${f.map.toUpperCase()}`;
  el("sample-banner").textContent =
    `n=${data.utility.sample_size.casts} casts across ${data.utility.sample_size.rounds} rounds (${data.utility.sample_size.games} maps) | Op kills: ${data.operator.sample_size.op_kills}`;

  drawTacticalCanvas(data);

  // Anti-strat callouts
  const antiList = el("antistrat-list");
  antiList.innerHTML = "";
  const callouts = data.antistrat.callouts || [];
  el("tab-count-anti").textContent = String(callouts.length);
  for (const c of callouts) {
    const div = document.createElement("div");
    div.className = `callout ${c.priority}`;
    div.innerHTML = `
      <div class="callout-head">
        <span class="badge ${c.priority}">${c.priority}</span>
        <span class="badge CAT">${c.category}</span>
        <span class="callout-title">${c.title}</span>
      </div>
      <div class="callout-ev">Evidence: ${c.evidence}</div>
      <div class="callout-counter">Counter: ${c.counter_call}</div>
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
  el("tab-count-op").textContent = String(op.players.length);

  const opBody = el("op-players-body");
  opBody.innerHTML = "";
  if (op.players.length === 0) {
    opBody.innerHTML = `<tr><td colspan="5" class="mono-muted">No Operator rounds in current filter sample.</td></tr>`;
  } else {
    for (const p of op.players) {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${p.player}</td><td>${p.op_rounds}</td><td>${p.op_kills}</td><td>${p.op_first_kills}</td><td>${p.kills_per_op_round}</td>`;
      opBody.appendChild(tr);
    }
  }

  // Utility timing + clusters
  const tp = data.utility.timing_phases;
  el("util-timing-pill").textContent =
    `Early ${tp.early_0_20s} | Mid ${tp.mid_20_55s} | Late ${tp.late_55s_plus}`;
  el("tab-count-util").textContent = String(data.utility.clusters.length);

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
    clBody.innerHTML = `<tr><td colspan="5" class="mono-muted">No utility casts match current filters.</td></tr>`;
  } else {
    for (const cl of data.utility.clusters.slice(0, 8)) {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td>${cl.sector}</td><td>${cl.top_ability}</td><td>${cl.top_player}</td><td>${cl.count} (${cl.rounds_seen}r)</td><td>${cl.avg_elapsed_s}s</td>`;
      clBody.appendChild(tr);
    }
  }
}

async function runScout() {
  const team = el("f-team").value;
  const opponent = el("f-opponent").value;
  const map = el("f-map").value;
  const side = el("f-side").value;
  const category = el("f-category").value;
  const phase = el("f-phase").value;
  const player = el("f-player").value;
  const agent = el("f-agent").value;

  if (STATIC_BUNDLE) {
    const key1 = `${team}|${opponent}|${map}|${side}|${category}|${phase}`;
    const key2 = `${team}|${opponent}|${map}|${side}|all|all`;
    const key3 = `${team}|${opponent}|${map}|all|${category}|${phase}`;
    const key4 = `${team}|${opponent}|${map}|all|all|all`;
    const report =
      STATIC_BUNDLE.reports[key1] ||
      STATIC_BUNDLE.reports[key2] ||
      STATIC_BUNDLE.reports[key3] ||
      STATIC_BUNDLE.reports[key4] ||
      Object.values(STATIC_BUNDLE.reports)[0];
    if (report) renderReport(report);
    return;
  }

  const params = new URLSearchParams({
    team,
    opponent,
    map,
    side,
    category,
    phase,
    player,
    agent,
  });
  const res = await fetch(`/api/scout?${params.toString()}`);
  const data = await res.json();
  renderReport(data);
}

function setupTabs() {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-pane").forEach((p) => {
        p.style.display = "none";
      });
      btn.classList.add("active");
      const target = el(`pane-${btn.dataset.tab}`);
      if (target) target.style.display = "block";
    });
  });
}

async function init() {
  setupTabs();

  // Skip /api/meta probe on static GitHub Pages so console stays 100% error-free
  const isStaticHost = window.location.hostname.endsWith("github.io");
  if (!isStaticHost) {
    try {
      const res = await fetch("/api/meta");
      const ct = res.headers.get("content-type") || "";
      if (res.ok && ct.includes("application/json")) {
        META = await res.json();
      }
    } catch {
      // static mode
    }
  }

  if (!META) {
    const res = await fetch("./demo_bundle.json");
    STATIC_BUNDLE = await res.json();
    META = STATIC_BUNDLE.meta;
  }

  el("dataset-text").textContent =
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

  // Default to Cloud9 self + opponent anti-strat if 2+ teams exist
  const c9 = META.teams.find((t) => t.name === "Cloud9") || META.teams[0];
  if (c9) el("f-team").value = c9.name;
  const oppDefault = META.teams.find((t) => t.name !== el("f-team").value);
  if (oppDefault) el("f-opponent").value = oppDefault.name;

  updateDependentFilters();
  await runScout();

  el("btn-more-filters").addEventListener("click", () => {
    const box = el("extra-filters");
    const open = box.style.display !== "none";
    box.style.display = open ? "none" : "grid";
    el("btn-more-filters").textContent = open ? "More Filters" : "Hide Filters";
  });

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
      el("btn-export").textContent = "Copied Dossier";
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
    const pad = 34;
    const innerW = canvas.width - pad * 2;
    const innerH = canvas.height - pad * 2;
    const toX = (nx) => pad + nx * innerW;
    const toY = (ny) => pad + (1 - ny) * innerH;

    let bestCl = null;
    let bestDist = 26;
    for (const cl of CURRENT.utility.clusters || []) {
      const d = Math.hypot(toX(cl.nx) - mx, toY(cl.ny) - my);
      if (d < bestDist) {
        bestDist = d;
        bestCl = cl;
      }
    }
    if (bestCl) {
      el("hover-readout").textContent =
        `CLUSTER @ ${bestCl.sector} | ${bestCl.top_player} (${bestCl.top_agent}) -> ${bestCl.top_ability} | n=${bestCl.count} casts (${bestCl.rounds_seen}r) | avg ${bestCl.avg_elapsed_s}s`;
      return;
    }

    for (const sl of CURRENT.operator.sightlines || []) {
      const d = Math.hypot(toX(sl.kx) - mx, toY(sl.ky) - my);
      if (d < 16) {
        el("hover-readout").textContent =
          `OP SIGHTLINE @ ${sl.sector} | ${sl.killer} -> ${sl.victim} (R${sl.round}, ${sl.elapsed_s}s${sl.first_kill ? ", FIRST KILL" : ""})`;
        return;
      }
    }
  });
}

init();
