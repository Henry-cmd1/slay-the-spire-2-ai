"use strict";
// Spire AI monitor. Reads the training computer's snapshot from the repo's `live` branch.
// Works as a private claude.ai page (project files), from `python dashboard/serve.py`, or any static server.

const REPO = "Henry-cmd1/slay-the-spire-2-ai";
const RAW = `https://raw.githubusercontent.com/${REPO}`;
// ?live=<url> reads another copy of the live branch (for testing); default is GitHub.
const LIVE = new URLSearchParams(location.search).get("live") || `${RAW}/live/`;
const BROKEN_ERRORS = 20;      // a round with more crashed test games than this is not comparable
const BIN = 0.25;              // histogram bin width (score points)
const STEPS = [
  ["generation", "Practice and learn", "Play 1,000 practice games, retrain the card-choice networks on the GPU, then test on 128 fixed games"],
  ["seed search", "Seed search", "Replay seeds that died in Act 2 with other card picks, to learn which picks would have won"],
  ["matchup data", "Matchup games", "Play games to measure how each deck does against each monster"],
  ["matchup fit", "Matchup model (GPU)", "Train the deck-vs-monster model"],
  ["combat imitation fit (GPU)", "Combat model (GPU)", "Train a combat network to copy the planner's moves"],
];

const $ = id => document.getElementById(id);
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const fmt = (value, digits = 2) => value == null || Number.isNaN(value) ? "–" : Number(value).toFixed(digits);
const pct = (part, whole) => whole ? Math.round(100 * part / whole) : 0;
const gameScore = run => (run.total_floor || 0) / 17 + (run.acts_cleared || 0) + 3 * (run.status === "victory");
window.Monitor = {RAW, LIVE, esc, fmt};

// Game art: monitor-art/index.json (in the project files, or art/ next to the page when served
// statically) maps a normalized name to a small .webp cached from the Slay the Spire wiki. The
// pictures live outside the public repo. art() returns a file name; img tags carry it in data-art
// and hydrateArt() fills in the picture. Missing art leaves the text label.
const ART = {map: {}, blobs: new Map()};
const norm = name => String(name || "").toLowerCase().replace(/\+$/, "").replace(/[^a-z0-9]/g, "");
window.Monitor.art = (name, upgraded = false) => {
  const key = norm(name);
  if (!key) return null;
  return (upgraded && ART.map[key + "plus"]) || ART.map[key] || ART.map[norm(String(name).replace(/\s*\(.*\)\s*/g, ""))] || null;
};
async function artBlob(file) {
  if (!ART.blobs.has(file)) {
    ART.blobs.set(file, (async () => {
      const files = await projectFiles();
      if (files) {
        const result = await files.read(`monitor-art/${file}`);
        return URL.createObjectURL(new Blob([result.bytes], {type: "image/webp"}));
      }
      return `art/${encodeURIComponent(file)}`;
    })().catch(() => null));
  }
  return ART.blobs.get(file);
}
function hydrateArt(root = document) {
  for (const image of root.querySelectorAll("img[data-art]:not([data-art-done])")) {
    image.dataset.artDone = "1";
    artBlob(image.dataset.art).then(url => {
      if (url) { image.src = url; } else { image.parentElement?.classList.add("noart"); image.remove(); }
    });
  }
}
new MutationObserver(() => hydrateArt()).observe(document.documentElement, {childList: true, subtree: true});
const artReady = (async () => {
  try {
    const files = await projectFiles();
    ART.map = files ? JSON.parse(new TextDecoder().decode((await files.read("monitor-art/index.json")).bytes))
      : await fetch("art/index.json").then(r => (r.ok ? r.json() : {}));
  } catch { ART.map = {}; }
})();

function ago(iso) {
  if (!iso) return null;
  const minutes = (Date.now() - new Date(iso).getTime()) / 60000;
  return minutes;
}
function agoText(minutes) {
  if (minutes == null) return "unknown";
  if (minutes < 1.5) return "just now";
  if (minutes < 90) return `${Math.round(minutes)} min ago`;
  if (minutes < 48 * 60) return `${(minutes / 60).toFixed(1)} hours ago`;
  return `${Math.round(minutes / 1440)} days ago`;
}

// Inside a private claude.ai page, the data comes from the project's files (copied from the
// live branch by scripts/sync_monitor_files.sh), because such a page cannot fetch GitHub.
const FILES_ROOT = "monitor-data/";
var filesApi;
async function projectFiles() {
  if (filesApi !== undefined) return filesApi;
  filesApi = typeof window.claude?.use === "function" ? await window.claude.use("files").catch(() => null) : null;
  return filesApi;
}
async function readFile(path) {
  const files = await projectFiles();
  const result = await files.read(FILES_ROOT + path);
  return JSON.parse(new TextDecoder().decode(result.bytes));
}
window.Monitor.liveJSON = async path => (await projectFiles()) ? readFile(path) : getJSON(LIVE + path);

async function getJSON(url, bust = true) {
  const response = await fetch(bust ? `${url}${url.includes("?") ? "&" : "?"}t=${Date.now()}` : url, {cache: "no-store"});
  if (!response.ok) throw new Error(`${response.status} ${url}`);
  return response.json();
}

// When the training computer has not yet published monitor/index.json (older publish script),
// rebuild the same data from the raw files on the live branch.
async function fallbackIndex() {
  const tree = await getJSON(`https://api.github.com/repos/${REPO}/git/trees/live?recursive=1`, false);
  const paths = tree.tree.map(item => item.path);
  const get = path => getJSON(LIVE + path).catch(() => null);
  const [worker, progress, champion, model] = await Promise.all(
    ["jobs/worker.json", "v6/progress.json", "v6/champion.json", "v6/model.json"].map(get));
  const checkpoints = (await Promise.all(paths.filter(p => /^v6\/checkpoints\/\d+\.json$/.test(p)).sort().map(get))).filter(Boolean);
  const summaries = (await Promise.all(paths.filter(p => /^training\/[^/]+\/summary\.json$/.test(p)).map(get))).filter(Boolean);
  const championRuns = champion?.result?.training_runs;
  const rows = checkpoints.map((row, i) => ({...row, value_net: row.fit?.kind, vs_champion: row.vs_champion?.mean_diff,
    t: row.vs_champion?.t, champion: row.training_runs === championRuns,
    seed_scores: i >= checkpoints.length - 5 ? row.seed_scores : undefined}));
  const evals = summaries.filter(r => r.phase === "evaluation");
  const latest = Math.max(...evals.map(r => r.checkpoint ?? -1));
  const latestRuns = evals.filter(r => r.checkpoint === latest).map(r => ({
    id: r.id, seed: r.seed, score: gameScore(r), status: r.status, acts_cleared: r.acts_cleared || 0,
    total_floor: r.total_floor || 0, checkpoint: r.checkpoint, died_act: r.last_fight?.act,
    died_floor: r.last_fight?.floor, died_room: r.last_fight?.room, died_to: (r.last_fight?.enemies || []).join(", ") || null,
    error: r.error})).sort((a, b) => b.score - a.score);
  return {
    generated: null, fallback: true,
    status: {state: worker?.state, step: worker?.step, loop: worker?.model, heartbeat: worker?.updated,
      extra: Object.fromEntries(Object.entries(worker || {}).filter(([k, v]) => !["state", "updated", "sync", "model", "step", "host", "platform"].includes(k) && ["number", "string", "boolean"].includes(typeof v))),
      phase: progress?.phase, generation: progress?.generation, games_done: progress?.attempts,
      batch_start: progress?.batch_start, batch_target: progress?.batch_target, progress_updated: progress?.updated},
    checkpoints: rows, champion: champion?.result || null,
    self_play: (model?.history || []).map(h => ({generation: h.generation, mean_floor: h.self_play?.mean_floor})),
    latest_runs: latestRuns, health: null, best_replays: [],
  };
}

let data = null, versions = [], versionsNote = null;

async function load() {
  $("updated").textContent = "Loading…";
  $("load-error").hidden = true;
  try {
    const versionFile = await getJSON("versions.json", false).catch(() => getJSON(`${RAW}/main/dashboard/versions.json`));
    versions = versionFile.versions || [];
    versionsNote = versionFile.status_note || null;
  } catch { versions = []; }
  try {
    data = (await projectFiles())
      ? await readFile("monitor/index.json")
      : await getJSON(`${LIVE}monitor/index.json`).catch(() => fallbackIndex());
  } catch (error) {
    $("load-error").hidden = false;
    $("load-error").textContent = `Could not load the training data from GitHub (${error.message}). Check your connection and press Refresh.`;
    $("updated").textContent = "Not loaded";
    return;
  }
  render();
}

function versionOf(generation) {
  return versions.find(v => v.generations && generation >= v.generations[0]
    && (v.generations[1] == null || generation <= v.generations[1]))?.name;
}

async function render() {
  await artReady;
  const sections = [renderNow, renderNext, renderHealth, renderBest, renderModels, renderGenerations, renderHistogram, renderReplays, renderDeaths];
  for (const section of sections) {
    try { section(); } catch (error) { console.error(section.name, error); }
  }
  const published = data.generated || data.status?.heartbeat;
  $("updated").textContent = `Data published ${agoText(ago(published))}`;
}

// ---------- right now ----------
function renderNow() {
  const s = data.status || {};
  const age = ago(s.heartbeat);
  const light = $("light");
  let text, detail = "";
  if (s.state === "training") {
    const step = STEPS.find(([key]) => key === s.step);
    text = step ? `Training is running: ${step[1].toLowerCase()}.` : "Training is running.";
    if (age > 30) {
      light.className = "light bad";
      text = `No news from the training computer for ${agoText(age).replace(" ago", "")}.`;
      detail = "It normally reports every 5 minutes. It may be asleep, offline or stuck: check it.";
    } else if (age > 12) {
      light.className = "light warn";
      detail = `Last report ${agoText(age)}; reports come every 5 minutes, so this may just be a slow upload.`;
    } else {
      light.className = "light ok";
      detail = `Last report from the training computer ${agoText(age)}.`;
    }
  } else {
    light.className = "light bad";
    text = s.state ? `Training is not running (state: ${s.state}).` : "No training status published yet.";
    detail = s.heartbeat ? `Last report ${agoText(age)}.` : "";
  }
  if (s.sync_failing_since) detail += ` Copying results has been failing since ${new Date(s.sync_failing_since).toLocaleTimeString()}.`;
  const note = versionsNote;
  if (note && s.state !== "training") {
    light.className = "light warn";
    text = note.text.split(". ")[0] + ".";
    detail = note.text.split(". ").slice(1).join(". ");
  }
  $("now-text").textContent = text;
  $("now-detail").textContent = detail;

  const bar = $("now-bar");
  if (s.step === "generation" && s.batch_target > s.batch_start) {
    const done = Math.max(0, (s.games_done || 0) - s.batch_start), total = s.batch_target - s.batch_start;
    const round = (s.generation ?? 0) + 1;
    bar.hidden = false;
    bar.firstElementChild.style.width = `${Math.min(100, pct(done, total))}%`;
    $("now-bar-label").textContent = s.phase === "evaluating"
      ? `Round ${round - 1}: practice finished, now testing on the 128 fixed games.`
      : `Round ${round}: ${done.toLocaleString()} of ${total.toLocaleString()} practice games played. Then the GPU retrains and the 128-game test runs.`;
  } else {
    bar.hidden = true;
    $("now-bar-label").textContent = s.generation != null ? `Last finished round: ${s.generation}.` : "";
  }
  $("cycle").hidden = !STEPS.some(([key]) => key === s.step);
  $("cycle").innerHTML = STEPS.map(([key, name, what]) =>
    `<li class="${key === s.step ? "on" : ""}"><b>${esc(name)}</b> · ${esc(what)}</li>`).join("");
}

// ---------- new model progress (v10/v11 fields published by the training computer) ----------
// Every field is optional: tiles appear only for fields that exist, so older data just hides the panel.
const NEXT_FIELDS = {
  round: ["Round", v => v, "How many learn-and-label rounds the new model has finished or is in."],
  pairs_labelled: ["Labelled pairs", v => Number(v).toLocaleString(), "Choices where the planner replayed both options and found which was better. More pairs means better teaching data."],
  heldout_hp_delta: ["Held-out HP gain", v => (v > 0 ? "+" : "") + Number(v).toFixed(1), "Average HP saved per fight versus the old model on fights it never trained on. Above 0 means better."],
  bc_top1: ["Copies planner", v => (v <= 1 ? Math.round(v * 100) : Math.round(v)) + "%", "How often the combat net picks the same move as the planner."],
  bc_top1_heldout: ["Copies planner (unseen)", v => (v <= 1 ? Math.round(v * 100) : Math.round(v)) + "%", "Same, measured on fights it did not train on."],
  gate4a_arms: ["Elite gate: arms", v => String(v), "Settings of the elite-readiness test (gate 4a) being compared right now."],
  gate4a_best: ["Elite gate: best arm", v => String(v), "Which gate 4a setting is ahead so far."],
  macro_agreement: ["Copies top players", v => (v <= 1 ? Math.round(v * 100) : Math.round(v)) + "%", "How often the macro (card pick, path, shop) student chooses what the top human players chose."],
  rollout_bench_delta: ["Search bench gain", v => (v > 0 ? "+" : "") + Number(v).toFixed(2), "Score change on the fight bench when rollout search is switched on at play. Above 0 means search helps."],
  design: ["Design", v => String(v), "The kind of model being tried."],
};
function renderNext() {
  const s = data.status || {}, extra = s.extra || {}, keys = Object.keys(extra);
  const section = $("next");
  const isNew = /^v1\d/.test(s.loop || "") || keys.some(k => k in NEXT_FIELDS);
  section.hidden = !isNew || (!keys.length && !s.step);
  if (section.hidden) return;
  $("next-name").textContent = s.loop || "";
  $("next-step").textContent = s.step ? `Doing now: ${s.step}.` : "";
  const known = Object.keys(NEXT_FIELDS).filter(k => extra[k] != null);
  const other = keys.filter(k => !(k in NEXT_FIELDS));
  const tile = (name, value, tip) => `<div class="tile" title="${esc(tip || "")}"><span>${esc(name)}</span><b>${esc(value)}</b><small>${esc(tip || "")}</small></div>`;
  $("next-tiles").innerHTML = known.map(k => { const [n, f, tip] = NEXT_FIELDS[k]; return tile(n, f(extra[k]), tip); }).join("")
    + other.map(k => tile(k.replace(/_/g, " ").replace(/^\w/, c => c.toUpperCase()), extra[k], "")).join("");
}

// ---------- machine health ----------
function spark(values, max, color) {
  const points = values.map((v, i) => v == null ? null : [i / Math.max(1, values.length - 1) * 100, 40 - 38 * Math.min(1, v / max)]);
  const d = points.filter(Boolean).map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join("");
  return `<svg viewBox="0 0 100 42" preserveAspectRatio="none"><path d="${d}" fill="none" stroke="${color}" stroke-width="1.6" vector-effect="non-scaling-stroke"/></svg>`;
}

function renderHealth() {
  const samples = data.health?.samples || [];
  const tiles = $("health-tiles");
  if (!samples.length) {
    $("health-empty").hidden = false;
    $("health-empty").textContent = "No machine readings yet. They appear once the health sampler (scripts/health_sampler.py) runs on the ROG.";
    tiles.innerHTML = "";
    $("health-age").textContent = "";
    return;
  }
  $("health-empty").hidden = true;
  const last = samples[samples.length - 1];
  const minutes = Math.round(samples.length * (data.health.interval_sec || 10) / 60);
  $("health-age").textContent = `Last ${minutes} min, newest reading ${agoText(ago(last.t))}`;
  const series = key => samples.map(s => s[key] ?? null);
  const avg = key => { const v = series(key).filter(x => x != null); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; };
  const peak = key => Math.max(...series(key).filter(x => x != null));
  const fan = samples.map(s => s.fans ? Math.max(...s.fans) : null);
  const metrics = [
    ["CPU use", "cpu", "%", 100, "#5aa7e8", v => v > 97 ? "" : ""],
    ["CPU temperature", "cpu_temp", "°C", 105, "#f08c3a", v => v >= 95 ? "hot" : v >= 85 ? "warm" : "", "Needs LibreHardwareMonitor on the ROG"],
    ["Memory use", "mem", "%", 100, "#a98be6", v => v >= 92 ? "hot" : v >= 85 ? "warm" : "", null, s => s.mem_gb != null ? `${s.mem_gb} of ${s.mem_total_gb} GB` : ""],
    ["GPU use (RTX 4060)", "gpu", "%", 100, "#5fc28a"],
    ["GPU temperature", "gpu_temp", "°C", 95, "#f08c3a", v => v >= 87 ? "hot" : v >= 80 ? "warm" : ""],
    ["GPU memory", "gpu_mem", "%", 100, "#a98be6", v => v >= 95 ? "warm" : "", null, s => s.gpu_mem_gb != null ? `${s.gpu_mem_gb} of 8 GB` : ""],
    ["GPU power", "gpu_watts", " W", 140, "#f0b94a"],
  ];
  let html = metrics.map(([label, key, unit, max, color, warn, missing, extra]) => {
    const now = last[key];
    if (now == null && avg(key) == null) {
      return `<div class="tile"><span>${esc(label)}</span><b>–</b><small>${esc(missing || "Not reported")}</small></div>`;
    }
    const level = warn && now != null ? warn(now) : "";
    return `<div class="tile ${level}"><span>${esc(label)}</span><b>${now == null ? "–" : Math.round(now)}${unit}</b>
      <small>${extra ? esc(extra(last)) + " · " : ""}average ${Math.round(avg(key))}${unit}, peak ${Math.round(peak(key))}${unit}</small>
      ${spark(series(key), max, color)}</div>`;
  }).join("");
  const fanValues = fan.filter(v => v != null);
  html += fanValues.length
    ? `<div class="tile ${fanValues.at(-1) > 3500 ? "hot" : ""}"><span>Fan speed (fastest fan)</span><b>${Math.round(fan.at(-1) ?? fanValues.at(-1))} RPM</b>
       <small>limit 3,500 · peak ${Math.round(Math.max(...fanValues))} RPM</small>${spark(fan, 6000, "#9fb0c2")}</div>`
    : `<div class="tile"><span>Fan speed</span><b>–</b><small>Needs LibreHardwareMonitor on the ROG</small></div>`;
  tiles.innerHTML = html;
}

// ---------- best model ----------
function renderBest() {
  const c = data.champion;
  if (!c) { $("best-line").textContent = "No tested model yet."; return; }
  const n = c.evaluated_runs || 128;
  const name = versionOf(c.generation) || "";
  $("best-line").innerHTML = `<b>${esc(name)}</b>, training round ${esc(c.generation)}: average score <b>${fmt(c.score)}</b> on the 128 test games.`;
  const box = (label, value, note) => `<div class="stat-box"><span>${esc(label)}</span><b>${value}</b>${note ? `<small>${esc(note)}</small>` : ""}</div>`;
  $("best-stats").innerHTML = [
    box("Act 1 boss beaten", `${c.act1_clears} / ${n}`, `${pct(c.act1_clears, n)}% of games`),
    box("Act 2 boss beaten", `${c.act2_clears} / ${n}`, `${pct(c.act2_clears, n)}% of games`),
    box("Act 3 boss beaten (win)", `${c.victories ?? 0} / ${n}`, "the goal"),
    box("Average floor reached", fmt(c.mean_floor, 1), "floors counted across all acts, about 51 in total"),
    box("Worst game", `floor ${c.worst_floor}`, `${c.early_deaths ?? "–"} games died before floor 10`),
    box("Bottom 10% of games", `floor ≤ ${c.p10_floor}`, "the weakest games end by here"),
    box("Best game", `floor ${c.best_floor}`, `typical (middle) game: floor ${c.median_floor}`),
    box("Crashed test games", `${c.errors ?? 0}`, "game engine errors, counted as losses"),
  ].join("");
  const seedScores = c.seed_scores || data.checkpoints?.find(r => r.champion)?.seed_scores || [];
  drawScale(c.score, seedScores.length ? Math.max(...seedScores) : null);
}

function drawScale(average, best) {
  const max = 7;
  const x = v => `${Math.min(100, v / max * 100)}%`;
  const zones = [[0, 1, "#3d6b4a", "Act 1"], [1, 2, "#f0b94a", "boss +1"], [2, 3, "#3d5f7a", "Act 2"],
    [3, 4, "#f0b94a", "boss +1"], [4, 5, "#5d4c86", "Act 3"], [5, 6, "#f0b94a", "boss +1"], [6, 7, "#e05a4f", "win +3 →"]];
  const ticks = [[0, "start"], [1, "Act 1 boss"], [2, ""], [3, "Act 2 boss"], [4, ""], [5, "Act 3 boss"], [6, ""], [7, "9 = win"]];
  $("scale").innerHTML = zones.map(([a, b, color, label]) =>
      `<div class="zone" style="left:${x(a)};width:calc(${x(b - a)} - 2px);background:${color}">${label}</div>`).join("")
    + ticks.map(([v, label]) => `<div class="tick" style="left:${x(v)}">${v}${label ? `<br>${label}` : ""}</div>`).join("")
    + (average != null ? `<div class="dot" style="left:${x(average)}">average ${fmt(average)}</div>` : "")
    + (best != null ? `<div class="dot alt" style="left:${x(best)}">best ${fmt(best)}</div>` : "");
}

// ---------- model versions ----------
function versionStats(version) {
  if (!version.generations) return version.summary || null;
  const [first, last] = version.generations;
  const rows = (data.checkpoints || []).filter(r => r.generation >= first && (last == null || r.generation <= last));
  const valid = rows.filter(r => (r.errors || 0) <= BROKEN_ERRORS);
  if (!valid.length) return null;
  const best = valid.reduce((a, b) => (b.score > a.score ? b : a));
  return {average: valid.reduce((a, r) => a + r.score, 0) / valid.length, best: best.score, rounds: rows.length,
    mean_floor: best.mean_floor, act1_boss: `${best.act1_clears} of ${best.evaluated_runs}`,
    act2_boss: `${best.act2_clears} of ${best.evaluated_runs}`};
}

function renderModels() {
  const stats = versions.map(v => [v, versionStats(v)]);
  const top = Math.max(3, ...stats.map(([, s]) => s?.best || 0)) * 1.08;
  $("model-chart").innerHTML = stats.map(([v, s]) => {
    if (!s || s.average == null) {
      return `<div class="mrow"><span class="name">${esc(v.name)}</span><span class="none">${esc(s?.note || (v.status === "planned" ? "not built yet" : "no test score yet"))}</span><span></span></div>`;
    }
    return `<div class="mrow"><span class="name">${esc(v.name)}</span>
      <div class="mtrack" title="average ${fmt(s.average)}, best ${fmt(s.best)}">
        <div class="mfill ${v.status === "champion" ? "champion" : ""}" style="width:${s.average / top * 100}%"></div>
        <div class="mbest" style="left:${s.best / top * 100}%"></div></div>
      <span class="val">average <b>${fmt(s.average)}</b><br>best ${fmt(s.best)}</span></div>`;
  }).join("");
  $("model-list").innerHTML = stats.map(([v, s]) => {
    const nums = s && s.best != null ? `Best: score ${fmt(s.best)} · Act 1 boss ${esc(s.act1_boss)} · Act 2 boss ${esc(s.act2_boss)}${s.rounds ? ` · ${s.rounds} training rounds` : ""}`
      : s?.act1_boss ? `Act 1 boss beaten ${esc(s.act1_boss)}` : "";
    return `<article class="mcard"><h3>${esc(v.name)} <span class="badge ${esc(v.status)}">${esc(v.status)}</span></h3>
      <p>${esc(v.what)}</p><p class="limit">${v.status === "planned" ? "" : "Holds it back: "}${esc(v.limit)}</p>
      ${nums ? `<p class="nums">${nums}</p>` : ""}</article>`;
  }).join("");
}

// ---------- current model by round ----------
function renderGenerations() {
  const current = [...versions].reverse().find(v => v.generations);
  const rows = (data.checkpoints || []).filter(r => !current || r.generation >= current.generations[0]);
  if (!rows.length) { $("gen-chart").innerHTML = "<p class='muted'>No test results yet.</p>"; return; }
  const holder = $("gen-chart");
  const width = Math.max(320, holder.clientWidth || 800), height = 230, left = 38, right = 12, top = 14, bottom = 30;
  const valid = rows.filter(r => (r.errors || 0) <= BROKEN_ERRORS);
  const lo = Math.floor((Math.min(...valid.map(r => r.score)) - 0.1) * 10) / 10;
  const hi = Math.ceil((Math.max(...valid.map(r => r.score)) + 0.05) * 10) / 10;
  const gens = rows.map(r => r.generation);
  const gx = g => left + (g - gens[0]) / Math.max(1, gens.at(-1) - gens[0]) * (width - left - right);
  const gy = s => top + (1 - (Math.max(lo, Math.min(hi, s)) - lo) / (hi - lo)) * (height - top - bottom);
  let svg = "";
  for (let v = lo; v <= hi + 1e-9; v += (hi - lo) > 0.8 ? 0.2 : 0.1) {
    svg += `<line class="grid" x1="${left}" x2="${width - right}" y1="${gy(v)}" y2="${gy(v)}"/><text x="4" y="${gy(v) + 4}">${v.toFixed(1)}</text>`;
  }
  let bestSoFar = -Infinity, path = "", line = "";
  const champions = [];
  valid.forEach((r, i) => {
    path += `${i ? "L" : "M"}${gx(r.generation).toFixed(1)},${gy(r.score).toFixed(1)}`;
    if (r.score > bestSoFar) { bestSoFar = r.score; champions.push(r); }
    line += `${i ? "L" : "M"}${gx(r.generation).toFixed(1)},${gy(bestSoFar).toFixed(1)}`;
  });
  svg += `<path d="${line}" fill="none" stroke="#f0b94a" stroke-width="1.5" stroke-dasharray="4 3"/>`;
  svg += `<path d="${path}" fill="none" stroke="#5aa7e8" stroke-width="2"/>`;
  for (const r of rows) {
    const broken = (r.errors || 0) > BROKEN_ERRORS;
    const isChamp = r.champion;
    const color = broken ? "#56606c" : isChamp ? "#f0b94a" : "#5aa7e8";
    svg += `<circle cx="${gx(r.generation)}" cy="${broken ? height - bottom - 4 : gy(r.score)}" r="${isChamp ? 6 : 3.5}" fill="${color}">
      <title>Round ${r.generation}: score ${fmt(r.score)}, Act 1 boss ${r.act1_clears}/${r.evaluated_runs}, Act 2 boss ${r.act2_clears}${broken ? `, ${r.errors} crashed games` : ""}</title></circle>`;
  }
  const step = Math.max(1, Math.ceil(gens.length / 12));
  gens.forEach((g, i) => { if (i % step === 0 || i === gens.length - 1) svg += `<text x="${gx(g) - 6}" y="${height - 8}">${g}</text>`; });
  holder.innerHTML = `<svg viewBox="0 0 ${width} ${height}" height="${height}">${svg}</svg>
    <div class="legend"><span><i style="background:#5aa7e8"></i>test score of each round</span><span><i style="background:#f0b94a"></i>best so far (dashed) / best model</span><span><i style="background:#56606c"></i>many crashed games</span><span>x axis: training round</span></div>`;
  // plateau check
  const champion = rows.find(r => r.champion);
  const newest = rows.at(-1);
  const latest = valid.at(-1);
  const since = champion ? newest.generation - champion.generation : 0;
  const lastDiff = latest.vs_champion;
  const brokenNote = (newest.errors || 0) > BROKEN_ERRORS
    ? ` The newest round (${newest.generation}) had ${newest.errors} crashed test games, so it is ignored here: the game runner had a problem during that test.` : "";
  $("plateau").textContent = since >= 5
    ? `No new best for ${since} rounds (best was round ${champion.generation}). The newest usable round (${latest.generation}) scored ${fmt(latest.score)}${lastDiff != null ? ` (${lastDiff >= 0 ? "+" : ""}${fmt(lastDiff)} vs the best)` : ""}. With 128 test games, differences under about 0.1 are just luck, so more of the same training is unlikely to help: this is the point to change the model.${brokenNote}`
    : since > 0 ? `Newest round ${latest.generation} scored ${fmt(latest.score)}; the best is still round ${champion.generation}. Differences under about 0.1 are within luck.${brokenNote}` : brokenNote.trim();
}

// ---------- histogram ----------
function renderHistogram() {
  const champion = data.checkpoints?.find(r => r.champion)?.seed_scores || data.champion?.seed_scores;
  const latestRow = [...(data.checkpoints || [])].reverse().find(r => r.seed_scores && (r.errors || 0) <= BROKEN_ERRORS);
  const latest = latestRow?.seed_scores;
  const sets = [champion && ["best model", champion, "#f0b94a"], latest && !latestRow.champion && [`round ${latestRow.generation}`, latest, "#5aa7e8"]].filter(Boolean);
  const holder = $("histogram");
  if (!sets.length) { holder.innerHTML = "<p class='muted'>Per-game scores are not published yet.</p>"; return; }
  const maxScore = Math.max(6, ...sets.flatMap(([, s]) => s)) + BIN;
  const bins = Math.ceil(maxScore / BIN);
  const counts = sets.map(([, scores]) => {
    const c = new Array(bins).fill(0);
    scores.forEach(s => c[Math.min(bins - 1, Math.floor(s / BIN))]++);
    return c;
  });
  const width = Math.max(320, holder.clientWidth || 800), height = 230, left = 30, bottom = 46, top = 10;
  const peak = Math.max(...counts.flat());
  const bw = (width - left - 8) / bins;
  const y = v => top + (1 - v / peak) * (height - top - bottom);
  let svg = "";
  for (let v = 0; v <= peak; v += Math.max(5, Math.ceil(peak / 5 / 5) * 5)) {
    svg += `<line class="grid" x1="${left}" x2="${width - 8}" y1="${y(v)}" y2="${y(v)}"/><text x="2" y="${y(v) + 4}">${v}</text>`;
  }
  counts.forEach((c, k) => c.forEach((v, i) => {
    if (!v) return;
    const x = left + i * bw + 1, h = height - bottom - y(v);
    svg += k === 0
      ? `<rect x="${x}" y="${y(v)}" width="${bw - 2}" height="${h}" fill="${sets[k][2]}" opacity=".85"><title>${v} games scored ${(i * BIN).toFixed(2)}–${((i + 1) * BIN).toFixed(2)}</title></rect>`
      : `<rect x="${x + 2}" y="${y(v)}" width="${bw - 6}" height="${h}" fill="none" stroke="${sets[k][2]}" stroke-width="2"><title>${sets[k][0]}: ${v} games scored ${(i * BIN).toFixed(2)}–${((i + 1) * BIN).toFixed(2)}</title></rect>`;
  }));
  const sx = s => left + s / BIN * bw;
  for (let s = 0; s <= maxScore; s++) svg += `<text x="${sx(s) - 3}" y="${height - bottom + 14}">${s}</text>`;
  [[0, 1, "dies in Act 1"], [2, 3, "dies in Act 2"], [4, 5, "dies in Act 3"]].forEach(([a, b, label]) => {
    svg += `<line x1="${sx(a)}" x2="${sx(b)}" y1="${height - 18}" y2="${height - 18}" stroke="#9fb0c2"/><text x="${sx(a)}" y="${height - 4}">${label}</text>`;
  });
  const summary = sets.map(([name, scores]) => {
    const sorted = [...scores].sort((a, b) => a - b);
    return `${name}: lowest ${fmt(sorted[0])}, typical ${fmt(sorted[Math.floor(sorted.length / 2)])}, highest ${fmt(sorted.at(-1))}`;
  }).join(" · ");
  holder.innerHTML = `<svg viewBox="0 0 ${width} ${height}" height="${height}">${svg}</svg>
    <div class="legend">${sets.map(([name, , color], k) => `<span><i style="${k ? `border:2px solid ${color}` : `background:${color}`}"></i>${esc(name)}</span>`).join("")}<span>x axis: score of one game</span></div>
    <p class="muted small">${esc(summary)}. A big pile at exactly 1 means many games die at the Act 1 boss.</p>`;
}

// ---------- replays ----------
function where(row) {
  if (row.status === "victory") return "Won the game";
  if (row.died_act) return `Reached Act ${row.died_act}, floor ${row.died_floor}`;
  return `${row.acts_cleared} act bosses beaten`;
}

function renderReplays() {
  const rows = data.best_replays || [];
  if (!rows.length) {
    $("replay-list").innerHTML = `<p class="muted">${data.fallback
      ? "Replays appear after the training computer runs the updated publish script (it adds them to the live branch)."
      : "No recorded games yet."}</p>`;
    return;
  }
  $("replay-list").innerHTML = rows.map((row, i) => `<article class="rcard">
      <span class="rank">#${i + 1}</span>
      <span class="big">Score <b>${fmt(row.score)}</b> · ${esc(where(row))}</span>
      ${row.died_to && window.Monitor.art(row.died_to.split(", ")[0]) ? `<img class="portrait" data-art="${window.Monitor.art(row.died_to.split(", ")[0])}" alt="">` : ""}
      <span class="muted">${row.died_to ? `Lost to ${esc(row.died_to)} (${esc(row.died_room || "fight")})` : esc(row.status)}</span>
      <span class="muted small">Seed ${esc(row.seed)} · ${esc(versionOf((row.checkpoint || 0) / 1000) || "")} round ${(row.checkpoint || 0) / 1000} · deck of ${row.deck_size} cards · ${row.fights} fights · ${row.hp_lost} HP lost in fights</span>
      <button type="button" data-replay="${esc(row.id)}">Watch replay</button></article>`).join("");
  for (const button of $("replay-list").querySelectorAll("button[data-replay]")) {
    button.onclick = () => window.openReplay(rows.find(r => r.id === button.dataset.replay));
  }
}

// ---------- deaths ----------
function renderDeaths() {
  const runs = data.latest_runs || [];
  if (!runs.length) { $("deaths-note").textContent = "No recorded test games yet."; $("death-list").innerHTML = ""; return; }
  const round = (runs[0].checkpoint || 0) / 1000;
  $("deaths-note").textContent = `${runs.length} recorded test games from round ${round}. Grouped by what the AI was fighting when the game ended.`;
  const groups = new Map(), firstEnemy = new Map();
  for (const r of runs) {
    const key = r.status === "error" ? "Game engine error (not the AI's fault)"
      : r.status === "victory" ? "Won" : r.died_to ? `Act ${r.died_act} ${r.died_room === "Monster" ? "fight" : (r.died_room || "").toLowerCase()}: ${r.died_to}` : r.status;
    groups.set(key, (groups.get(key) || 0) + 1);
    if (r.died_to) firstEnemy.set(key, r.died_to.split(", ")[0]);
  }
  const sorted = [...groups].sort((a, b) => b[1] - a[1]);
  const most = sorted[0][1];
  $("death-list").innerHTML = sorted.map(([key, n]) =>
    `<div class="drow"><div>${firstEnemy.has(key) && window.Monitor.art(firstEnemy.get(key)) ? `<img class="eimg" data-art="${window.Monitor.art(firstEnemy.get(key))}" alt="">` : ""}${esc(key)}<div class="dbar" style="width:${n / most * 100}%"></div></div><span>${n} game${n > 1 ? "s" : ""}</span></div>`).join("");
}

$("reload").onclick = load;
let resizeTimer;
window.addEventListener("resize", () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => data && render(), 200); });
setInterval(load, 5 * 60 * 1000);
load();
