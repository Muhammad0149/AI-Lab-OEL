// OEL frontend: draws the city top-down and talks to webapp.py. No search runs in the browser.
"use strict";

const TERRAIN = { "-1": "#1b1e26", 0: "#565c6a", 1: "#2f6e52", 2: "#82583a", 3: "#3b84a8" };
const TERRAIN_NAME = { "-1": "blocked", 0: "road", 1: "grass", 2: "mud", 3: "ford" };
const ROUTE_COLORS = ["#29c6e0", "#ea4b4b", "#16b67f", "#b07cf0", "#f2a31b", "#ff7ab6", "#9fd36b", "#ffffff"];

const S = { defaults: null, algos: {}, city: null, result: null, run: null, frame: 0, timer: null,
            compare: null, busy: false };
const $ = (id) => document.getElementById(id);

// ------------------------------------------------------------------ panel <-> parameters
function cellsToText(cells) { return cells.map((c) => `${c[0]},${c[1]}`).join("; "); }
function parseCell(t) {
  const p = t.replace(/[()]/g, " ").split(/[\s,]+/).filter(Boolean).map(Number);
  if (p.length !== 2 || p.some((x) => !Number.isInteger(x))) throw new Error(`"${t.trim()}" is not a cell: write row,col`);
  return p;
}
function parseCells(t) { return t.split(";").filter((x) => x.trim()).map(parseCell); }

function fillPanel(d) {
  $("pStart").value = `${d.start[0]},${d.start[1]}`;
  $("pStops").value = cellsToText(d.stops);
  $("pOneway").checked = d.oneway; $("pTolls").checked = d.tolls; $("pDrag").checked = d.drag;
  $("pSeed").value = d.seed; $("pTimer").value = d.timer; $("pSlip").value = d.slip; $("pWeight").value = d.weight;
  $("pOnewayFrac").value = d.oneway_frac; $("pTollFrac").value = d.toll_frac; $("pAlpha").value = d.alpha;
  $("pBudget").value = d.budget; $("pExecSeed").value = d.exec_seed; $("pNodeLimit").value = d.node_limit;
  $("tRoad").value = d.terrain.road; $("tGrass").value = d.terrain.grass;
  $("tMud").value = d.terrain.mud; $("tFord").value = d.terrain.ford;
  $("algo").value = d.algo;
  showSliders();
}

function showSliders() {
  $("vSlip").textContent = (+$("pSlip").value).toFixed(2);
  $("vWeight").textContent = (+$("pWeight").value).toFixed(1);
  $("vOneway").textContent = (+$("pOnewayFrac").value).toFixed(2);
  $("vToll").textContent = (+$("pTollFrac").value).toFixed(3);
  $("vAlpha").textContent = (+$("pAlpha").value).toFixed(2);
  $("timerText").textContent = `${(+$("pTimer").value || 0).toFixed(2)}s`;
}

function readPanel() {
  return {
    start: parseCell($("pStart").value), stops: parseCells($("pStops").value),
    oneway: $("pOneway").checked, tolls: $("pTolls").checked, drag: $("pDrag").checked,
    seed: $("pSeed").value.trim(), timer: +$("pTimer").value || 0, slip: +$("pSlip").value,
    weight: +$("pWeight").value, oneway_frac: +$("pOnewayFrac").value, toll_frac: +$("pTollFrac").value,
    alpha: +$("pAlpha").value, budget: $("pBudget").value.trim(), exec_seed: +$("pExecSeed").value || 0,
    node_limit: +$("pNodeLimit").value || 0, algo: $("algo").value,
    terrain: { road: +$("tRoad").value, grass: +$("tGrass").value, mud: +$("tMud").value, ford: +$("tFord").value },
  };
}

function setEvent(text, error = false) {
  const e = $("event");
  e.textContent = text;
  e.classList.toggle("error", error);
}

// ------------------------------------------------------------------ server calls
async function post(path, body) {
  const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json();
  if (!r.ok || j.error) throw new Error(j.error || r.statusText);
  return j;
}

function setBusy(b) {
  S.busy = b;
  for (const id of ["btnApply", "btnReroll", "btnCompare", "btnStep", "btnPlay", "btnReset"]) $(id).disabled = b;
}

async function replan() {
  if (S.busy) return;
  let prm;
  try { prm = readPanel(); } catch (e) { setEvent(e.message, true); return; }
  stop();
  setBusy(true);
  setEvent("Building the city and planning ...");
  try {
    const j = await post("/api/plan", prm);
    S.city = j.city; S.result = j.result; S.run = j.run || null; S.frame = 0; S.compare = null;
    updateLegend();
    const r = j.result;
    if (r.algo === S.algos.reflex) {
      setEvent(`Simple reflex agent: ${r.status} after ${r.steps} moves ${r.note ? "(" + r.note + ")" : ""}`);
    } else if (r.cost !== null) {
      setEvent(`${r.algo}: plan cost ${r.cost} in ${r.steps} moves, ${r.expanded.toLocaleString()} nodes expanded. Press Step +1 or Auto-Play.`);
    } else {
      setEvent(`${r.algo}: ${r.status}${r.status === "node_limit" ? " (raise the node limit)" : ""}`, true);
    }
    renderLive();
    draw();
  } catch (e) {
    setEvent(e.message, true);
  }
  setBusy(false);
}

async function compareAll() {
  if (S.busy) return;
  let prm;
  try { prm = readPanel(); } catch (e) { setEvent(e.message, true); return; }
  stop();
  setBusy(true);
  setEvent("Running every algorithm on the same city ...");
  try {
    const j = await post("/api/compare", prm);
    S.city = j.city; S.compare = j.results;
    updateLegend();
    renderCompare();
    setEvent("Compared every algorithm on the same city.");
    draw();
  } catch (e) {
    setEvent(e.message, true);
  }
  setBusy(false);
}

// ------------------------------------------------------------------ live trip
function frames() { return S.run ? S.run.frames : []; }

function renderLive() {
  const fr = frames();
  const K = S.city ? S.city.stops.length : 0;
  const f = fr[S.frame];
  const r = S.result;
  $("mStep").textContent = S.frame;
  $("mCost").textContent = f ? f.cost.toFixed(1) : "0";
  $("mDelivered").textContent = `${f ? f.delivered.length : 0} / ${K}`;
  $("mBudget").textContent = f && f.budget !== null && f.budget !== undefined ? f.budget : "no budget";
  $("mSlips").textContent = fr.slice(1, S.frame + 1).filter((x) => x.slip).length;
  $("mReplans").textContent = fr.slice(1, S.frame + 1).filter((x) => x.replan).length;
  $("mPlanCost").textContent = r && r.cost !== null ? r.cost : "-";
  $("mNodes").textContent = r && r.expanded !== null ? r.expanded.toLocaleString() : "-";
  let note = "-";
  if (r && r.cost !== null) {
    note = `${r.algo}: depot → ${r.order.map((k) => "stop " + k).join(" → ")}. Generated ${r.generated.toLocaleString()}, ` +
      `max stored ${r.max_stored.toLocaleString()}, ${r.runtime_ms} ms. Tolls on the plan: ${r.tolls}.`;
    if (S.run) {
      const s = S.run.summary;
      note += ` Driven with slip ${(+$("pSlip").value).toFixed(2)}: ${s.status}, cost ${s.cost} in ${s.moves} moves, ` +
        `${s.slips} slips, ${s.replans} replans.`;
    }
  } else if (r) {
    note = `${r.algo}: ${r.status}. ${r.note || ""}`;
  }
  $("planNote").innerHTML = `<strong>Plan</strong>${note}`;
  const lines = fr.slice(0, S.frame + 1).map((x, i) => ({ i, x })).filter(({ x, i }) => x.event || i === S.frame);
  $("log").innerHTML = lines.slice(-40).map(({ i, x }) =>
    `<div class="${i === S.frame ? "cur" : x.slip ? "slip" : ""}">t=${i} (${x.pos[0]},${x.pos[1]}) cost ${x.cost.toFixed(1)}` +
    `${x.event ? " - " + x.event : ""}</div>`).join("");
  $("log").scrollTop = $("log").scrollHeight;
}

function step() {
  const fr = frames();
  if (!fr.length) return false;
  if (S.frame >= fr.length - 1) { stop(); setEvent(`Finished: ${S.run.summary.status}, cost ${S.run.summary.cost}.`); return false; }
  S.frame += 1;
  const f = fr[S.frame];
  if (f.event) setEvent(`t=${S.frame}: ${f.event}`);
  S.compare = null;
  renderLive();
  draw();
  return true;
}

function play() {
  if (S.timer) { stop(); return; }
  if (!frames().length) return;
  if (S.frame >= frames().length - 1) S.frame = 0;
  $("btnPlay").textContent = "Pause";
  $("timerPill").classList.add("running");
  const tick = () => {
    if (!step()) return;
    S.timer = setTimeout(tick, Math.max(20, (+$("pTimer").value || 0) * 1000));
  };
  S.timer = setTimeout(tick, 10);
}

function stop() {
  if (S.timer) clearTimeout(S.timer);
  S.timer = null;
  $("btnPlay").textContent = "Auto-Play";
  $("timerPill").classList.remove("running");
}

function resetTrip() { stop(); S.frame = 0; S.compare = null; renderLive(); draw(); setEvent("Back at the depot."); }

// ------------------------------------------------------------------ compare and summary tables
function renderCompare() {
  const rows = S.compare || [];
  const costs = rows.map((r) => r.cost).filter((c) => c !== null);
  const best = costs.length ? Math.min(...costs) : null;
  const fmt = (x) => (x === null || x === undefined ? "-" : typeof x === "number" ? x.toLocaleString() : x);
  let h = "<tr><th>algorithm</th><th>status</th><th>cost</th><th>moves</th><th>expanded</th><th>stored</th><th>ms</th></tr>";
  rows.forEach((r, i) => {
    const isBest = r.cost !== null && Math.abs(r.cost - best) < 1e-6;
    const sw = r.cells.length && r.algo !== S.algos.reflex ? `<span class="swatch" style="background:${ROUTE_COLORS[i % ROUTE_COLORS.length]}"></span>` : "";
    h += `<tr><td>${sw}${r.algo}</td><td>${r.status}</td><td class="${isBest ? "best" : ""}">${fmt(r.cost)}${isBest ? "*" : ""}</td>` +
      `<td>${fmt(r.steps)}</td><td>${fmt(r.expanded)}</td><td>${fmt(r.max_stored)}</td><td>${fmt(r.runtime_ms)}</td></tr>`;
  });
  $("cmpTable").innerHTML = h;
}

function table(rows, cols) {
  if (!rows || !rows.length) return "";
  cols = cols || Object.keys(rows[0]);
  return `<table class="table"><tr>${cols.map((c) => `<th>${c}</th>`).join("")}</tr>` +
    rows.map((r) => `<tr>${cols.map((c) => `<td>${r[c] === null || r[c] === undefined ? "-" : r[c]}</td>`).join("")}</tr>`).join("") + "</table>";
}

async function loadSummary() {
  try {
    const R = await (await fetch("/api/summary")).json();
    if (!R.instance) { $("summary").textContent = "No results yet: run python run_all.py first."; return; }
    const cards = [
      ["Instance", `${R.instance.instance_id}: ${R.city.grid_size}x${R.city.grid_size}, stops ${JSON.stringify(R.city.stops)}, ` +
        `${R.city.toll_gates} toll gates, budget ${R.city.budget}, one-way rows/cols ${R.city.oneway_rows}/${R.city.oneway_cols}, ` +
        `optimal cost ${(+R.optimal_cost).toFixed(1)}. Full pipeline ran in ${R.total_runtime_s} s.`],
      ["Algorithms on the instance", table(R.instance_algorithms, ["algo", "cost", "steps", "expanded", "max_stored", "runtime_s"])],
      ["Heuristics (A*)", table(R.heuristics_instance, ["heuristic", "h(start)/C*", "cost", "expanded"])],
      ["Consistency and admissibility", table(R.consistency, ["heuristic", "edges_checked", "consistency_violations", "h>h*_cases"])],
      ["Ablation of the own heuristic", table(R.ablation_instance, ["variant", "h(start)/C*", "expanded", "cost"])],
      ["Effect of each twist", table(R.twist_effect, ["variant", "cost", "steps", "tolls_paid", "stop_order"])],
      [`Scenarios (${R.n_cities} cities, mean ± 95% CI)`, table(R.scenario_algorithms, ["algorithm", "solved", "cost/optimal", "nodes_expanded"])],
    ];
    $("summary").innerHTML = cards.map(([t, b]) => `<div class="sum-card"><h3>${t}</h3>${b}</div>`).join("");
  } catch (e) {
    $("summary").textContent = "Could not load results: " + e.message;
  }
}

// ------------------------------------------------------------------ drawing
function updateLegend() {
  const t = S.city.terrain;
  $("lgRoad").textContent = `Road (${t.road})`; $("lgGrass").textContent = `Grass (${t.grass})`;
  $("lgMud").textContent = `Mud (${t.mud})`; $("lgFord").textContent = `Ford (${t.ford})`;
}

function geom() {
  const cv = $("map");
  const dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth, h = cv.clientHeight;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) {
    cv.width = Math.round(w * dpr); cv.height = Math.round(h * dpr);
  }
  const n = S.city.n;
  const cs = Math.floor(Math.min(w - 40, h - 30) / n);
  const ox = Math.floor((w - cs * n) / 2) + 8, oy = Math.floor((h - cs * n) / 2) + 6;
  return { cv, dpr, cs, ox, oy, n };
}

function draw() {
  if (!S.city) return;
  const { cv, dpr, cs, ox, oy, n } = geom();
  const g = cv.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, cv.clientWidth, cv.clientHeight);
  const X = (c) => ox + c * cs + cs / 2, Y = (r) => oy + r * cs + cs / 2;
  const grid = S.city.grid;
  for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) {
    g.fillStyle = TERRAIN[grid[r][c]];
    g.fillRect(ox + c * cs, oy + r * cs, cs - 1, cs - 1);
  }
  // axis numbers
  g.fillStyle = "#6f7280"; g.font = `${Math.max(9, cs * 0.45)}px Consolas, monospace`; g.textAlign = "center";
  for (let k = 0; k < n; k += 5) {
    g.fillText(k, X(k), oy - 4);
    g.textAlign = "right"; g.fillText(k, ox - 4, Y(k) + 4); g.textAlign = "center";
  }
  // one-way streets: small arrows along the row / column
  g.fillStyle = "rgba(176,124,240,0.85)";
  const arrow = (x, y, dx, dy) => {
    const s = cs * 0.32;
    g.beginPath();
    g.moveTo(x + dx * s, y + dy * s);
    g.lineTo(x - dx * s + dy * s * 0.8, y - dy * s + dx * s * 0.8);
    g.lineTo(x - dx * s - dy * s * 0.8, y - dy * s - dx * s * 0.8);
    g.fill();
  };
  for (const [r, d] of Object.entries(S.city.oneway_rows)) for (let c = 2; c < n; c += 6) if (grid[r][c] >= 0) arrow(X(c), Y(+r), d, 0);
  for (const [c, d] of Object.entries(S.city.oneway_cols)) for (let r = 2; r < n; r += 6) if (grid[r][c] >= 0) arrow(X(+c), Y(r), 0, d);
  // toll gates
  for (const [r, c] of S.city.tolls) {
    g.fillStyle = "#f5c518"; g.strokeStyle = "#111"; g.lineWidth = 1;
    g.fillRect(X(c) - cs * 0.22, Y(r) - cs * 0.22, cs * 0.44, cs * 0.44);
    g.strokeRect(X(c) - cs * 0.22, Y(r) - cs * 0.22, cs * 0.44, cs * 0.44);
  }
  const path = (cells, color, width, dash = [], offset = 0) => {
    if (!cells || cells.length < 2) return;
    g.strokeStyle = color; g.lineWidth = width; g.setLineDash(dash); g.lineJoin = "round"; g.lineCap = "round";
    g.beginPath();
    cells.forEach(([r, c], i) => (i ? g.lineTo(X(c) + offset, Y(r) + offset) : g.moveTo(X(c) + offset, Y(r) + offset)));
    g.stroke();
    g.setLineDash([]);
  };
  if (S.compare) {
    S.compare.forEach((r, i) => {
      if (r.cells.length && r.algo !== S.algos.reflex) path(r.cells, ROUTE_COLORS[i % ROUTE_COLORS.length], 2, [], (i - 3) * cs * 0.07);
    });
  } else if (S.run && S.run.frames.length) {
    const fr = S.run.frames;
    const f = fr[S.frame];
    path(f.plan, "#29c6e0", Math.max(2, cs * 0.12), [cs * 0.35, cs * 0.25]);
    path(fr.slice(0, S.frame + 1).map((x) => x.pos), "#ff7a1a", Math.max(2.5, cs * 0.16));
    for (let i = 1; i <= S.frame; i++) if (fr[i].slip) {
      const [r, c] = fr[i].pos;
      g.beginPath(); g.arc(X(c), Y(r), cs * 0.42, 0, Math.PI * 2);
      g.fillStyle = "rgba(234,75,75,0.35)"; g.fill();
      g.strokeStyle = "#ff5c5c"; g.lineWidth = 2.5;
      const s = cs * 0.3;
      g.beginPath(); g.moveTo(X(c) - s, Y(r) - s); g.lineTo(X(c) + s, Y(r) + s);
      g.moveTo(X(c) + s, Y(r) - s); g.lineTo(X(c) - s, Y(r) + s); g.stroke();
    }
  } else if (S.result && S.result.cells.length) {
    path(S.result.cells, S.result.status === "found" ? "#29c6e0" : "#ea4b4b", Math.max(2, cs * 0.14));
  }
  // depot and stops
  const [sr, sc] = S.city.start;
  g.fillStyle = "#f2a31b"; g.strokeStyle = "#111"; g.lineWidth = 1.5;
  g.fillRect(X(sc) - cs * 0.42, Y(sr) - cs * 0.42, cs * 0.84, cs * 0.84);
  g.strokeRect(X(sc) - cs * 0.42, Y(sr) - cs * 0.42, cs * 0.84, cs * 0.84);
  g.fillStyle = "#121317"; g.font = `bold ${Math.max(9, cs * 0.55)}px Segoe UI`; g.textBaseline = "middle";
  g.fillText("D", X(sc), Y(sr) + 1);
  const done = S.run && S.run.frames.length && !S.compare ? S.run.frames[S.frame].delivered : [];
  S.city.stops.forEach(([r, c], k) => {
    g.beginPath(); g.arc(X(c), Y(r), cs * 0.46, 0, Math.PI * 2);
    g.fillStyle = done.includes(k) ? "#0b3d2b" : "#16b67f"; g.fill();
    g.strokeStyle = "#e5e5e8"; g.lineWidth = 1.5; g.stroke();
    g.fillStyle = done.includes(k) ? "#16b67f" : "#062a1b";
    g.fillText(done.includes(k) ? "✓" : k, X(c), Y(r) + 1);
  });
  // vehicle
  if (S.run && S.run.frames.length && !S.compare) {
    const [r, c] = S.run.frames[S.frame].pos;
    g.beginPath(); g.arc(X(c), Y(r), cs * 0.36, 0, Math.PI * 2);
    g.fillStyle = "#ff7a1a"; g.fill(); g.strokeStyle = "#111"; g.lineWidth = 2; g.stroke();
  }
  g.textBaseline = "alphabetic";
}

function cellAt(ev) {
  if (!S.city) return null;
  const { cs, ox, oy, n } = geom();
  const rect = $("map").getBoundingClientRect();
  const c = Math.floor((ev.clientX - rect.left - ox) / cs), r = Math.floor((ev.clientY - rect.top - oy) / cs);
  return r >= 0 && r < n && c >= 0 && c < n ? [r, c] : null;
}

// ------------------------------------------------------------------ wiring
function bind() {
  document.querySelectorAll(".tab").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x === b));
    document.querySelectorAll(".pane").forEach((p) => p.classList.toggle("active", p.id === "pane-" + b.dataset.tab));
  }));
  document.querySelectorAll("input[type=range], #pTimer").forEach((el) => el.addEventListener("input", showSliders));
  $("btnApply").onclick = replan;
  $("btnReroll").onclick = () => { $("pExecSeed").value = (+$("pExecSeed").value || 0) + 1; replan(); };
  $("btnDefaults").onclick = () => { fillPanel(S.defaults); replan(); };
  $("btnCompare").onclick = compareAll;
  $("btnStep").onclick = () => { stop(); step(); };
  $("btnPlay").onclick = play;
  $("btnReset").onclick = resetTrip;
  $("algo").onchange = replan;
  const cv = $("map");
  cv.addEventListener("mousemove", (ev) => {
    const p = cellAt(ev);
    if (!p) { $("hover").textContent = "hover a cell"; return; }
    const t = S.city.grid[p[0]][p[1]];
    const toll = S.city.tolls.find(([r, c]) => r === p[0] && c === p[1]);
    $("hover").textContent = `(${p[0]},${p[1]}) ${TERRAIN_NAME[t]}${t >= 0 ? " " + S.city.terrain[TERRAIN_NAME[t]] : ""}${toll ? ", toll " + toll[2] : ""}`;
  });
  cv.addEventListener("click", (ev) => {
    const p = cellAt(ev);
    if (!p || !ev.shiftKey) return;
    const box = $("pStops");
    box.value = (box.value.trim() ? box.value.trim() + "; " : "") + `${p[0]},${p[1]}`;
    setEvent(`Added (${p[0]},${p[1]}) to the stops box: press Apply & Replan in the Viva tab.`);
  });
  new ResizeObserver(() => draw()).observe(document.querySelector(".canvas-wrap"));
}

async function init() {
  bind();
  const j = await (await fetch("/api/defaults")).json();
  S.defaults = j.defaults; S.algos = j.algos; S.city = j.city;
  $("stamp").textContent = j.stamp;
  $("instBadge").textContent = `Instance ${j.defaults.instance_id}`;
  document.title = `OEL Autonomous Delivery Agent - instance ${j.defaults.instance_id}`;
  $("algo").innerHTML = Object.entries(j.algos).map(([k, v]) => `<option value="${k}">${v}</option>`).join("");
  fillPanel(S.defaults);
  updateLegend();
  draw();
  loadSummary();
  replan();
}

init();
