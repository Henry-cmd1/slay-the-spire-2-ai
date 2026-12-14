"use strict";
const element = id => document.getElementById(id);
const put = (id, value) => element(id).textContent = value;
const statusNames = {running: "Running", victory: "Victory", boss_clear: "Act 1 boss cleared", defeat: "Defeat", error: "Error", capped: "Step limit", stopped: "Stopped"};
const time = seconds => seconds == null ? "—" : `${seconds.toFixed(1)} s`;
const locationText = point => point ? `Act ${point.act} · Floor ${point.floor}` : "—";
let allRuns = [];
const historyPageSize = 50;
let historyPage = 0;
let trainingStatus = null;
let sendingControl = false;

function showTraining(status) {
  trainingStatus = status;
  const canStart = status && !status.running && !sendingControl;
  element("training-start").disabled = !canStart;
  element("training-continuous").disabled = !canStart;
  const stop = element("training-stop");
  stop.hidden = !status?.running || status.external || !status.continuous || status.stop_requested;
  stop.disabled = sendingControl;
  const progress = element("training-progress");
  progress.hidden = !status?.running;
  const recorded = status ? `${status.attempts} training runs · generation ${status.generation}` : "";
  if (status?.running && status.phase === "evaluating") {
    progress.removeAttribute("value");
    put("training-status", `Evaluating the new weights on the fixed seeds… (${recorded})`);
  } else if (status?.running && status.phase === "fitting") {
    progress.removeAttribute("value");
    put("training-status", `Training the value network on the newest self-play runs… (${recorded})`);
  } else if (status?.running && status.phase === "training" && status.batch_target > status.batch_start) {
    const total = status.batch_target - status.batch_start;
    const completed = Math.min(total, Math.max(0, (status.progress_attempts ?? status.attempts) - status.batch_start));
    progress.max = total;
    progress.value = completed;
    put("training-status", `Generation ${status.generation + 1} · ${completed}/${total} training runs finished`
      + (status.external ? " · started outside this page" : ""));
  } else if (status?.running) {
    progress.removeAttribute("value");
    put("training-status", `Starting the trainer… (${recorded})`);
  } else if (status) {
    put("training-status", status.message ? `${status.message} ${recorded}.` : `${recorded}. Ready to start.`);
  }
  showSync(status);
  if (status?.remote) {
    const worker = status.worker;
    const where = worker?.online ? `Compute: ${worker.host} (heartbeat ${worker.age}s ago)` : "Compute machine offline";
    element("training-status").textContent += ` · ${where}${status.stop_requested ? " · stopping after this generation" : ""}`;
  }
}

async function controlTraining(command) {
  if (sendingControl) return;
  sendingControl = true;
  showTraining(trainingStatus);
  const errorNote = element("training-error");
  errorNote.hidden = true;
  try {
    const query = command === "start" && element("training-continuous").checked ? "?continuous=1" : "";
    const response = await fetch(`/api/training/${command}${query}`, {
      method: "POST", headers: {"X-Spire-Training": "1"},
    });
    const status = await response.json();
    if (!response.ok) throw new Error(status.error || `Request failed (${response.status}).`);
    showTraining(status);
  } catch (error) {
    errorNote.textContent = error.message;
    errorNote.hidden = false;
  } finally {
    sendingControl = false;
    showTraining(trainingStatus);
  }
}

function compare(a, b) {
  return Number(b.status === "victory") - Number(a.status === "victory")
    || Number(b.status === "boss_clear") - Number(a.status === "boss_clear")
    || (b.best?.act ?? -1) - (a.best?.act ?? -1)
    || (b.best?.floor ?? -1) - (a.best?.floor ?? -1)
    || (b.best?.hp ?? -1) - (a.best?.hp ?? -1)
    || a.id.localeCompare(b.id);
}

function drawCheckpoints(checkpoints) {
  const holder = element("checkpoints");
  holder.replaceChildren();
  if (!checkpoints.length) {
    holder.textContent = "Checkpoint results appear after evaluation finishes.";
    return;
  }
  let previousPolicy;
  const priority = {"ironclad-full-v5": -1, "ironclad-turn-planner-v4": 0, "ironclad-turn-planner-v3": 1, "ironclad-action-policy-v2": 2, "ironclad-boss-bandit-v1": 3};
  const names = {"ironclad-full-v5": "Full game · v5 (128 seeds)", "ironclad-turn-planner-v4": "Act 1 · turn planner v4 tuned weights (64 seeds)", "ironclad-turn-planner-v3": "Turn planner · v3", "ironclad-action-policy-v2": "Action-level policy · v2",
    "ironclad-boss-bandit-v1": "Strategy-selection baseline · v1"};
  for (const result of [...checkpoints].sort((a, b) =>
    (priority[a.policy] ?? 4) - (priority[b.policy] ?? 4)
    || a.training_runs - b.training_runs)) {
    if (result.policy !== previousPolicy) {
      const title = document.createElement("h3");
      title.textContent = names[result.policy] ?? result.policy ?? "Previous model";
      holder.append(title);
      previousPolicy = result.policy;
    }
    const row = document.createElement("div");
    row.className = "checkpoint";
    const label = document.createElement("b");
    label.textContent = result.training_runs === 0 ? "Before training"
      : result.generation != null ? `Gen ${result.generation} · ${result.training_runs} runs` : `${result.training_runs} training runs`;
    if (result.retained) label.textContent += " · Retained";
    const full = result.act1_clears != null;
    const bar = document.createElement("meter");
    bar.min = 0;
    bar.max = full ? 51 : 17;
    bar.value = result.mean_floor;
    bar.setAttribute("aria-label", `${label.textContent}, average floor ${result.mean_floor} out of ${bar.max}`);
    const details = document.createElement("span");
    if (full) {
      const versus = result.vs_champion ? ` · vs champion ${result.vs_champion.mean_diff >= 0 ? "+" : ""}${result.vs_champion.mean_diff.toFixed(3)} (t ${result.vs_champion.t})` : "";
      const spread = result.worst_floor != null ? ` (worst ${result.worst_floor}, 10% ≤ ${result.p10_floor}, median ${result.median_floor}, best ${result.best_floor})` : "";
      const model = (result.policy ?? "").replace("ironclad-full-", "");
      details.textContent = `${model ? model + " · " : ""}Floor ${result.mean_floor.toFixed(1)}/51${spread} · Act 1 boss ${result.act1_clears}/${result.evaluated_runs} · Act 2 boss ${result.act2_clears} · Act 3 wins ${result.victories} · score ${result.score.toFixed(3)}${versus}`;
    } else {
      details.textContent = `Floor ${result.mean_floor.toFixed(2)} · ${result.boss_clears}/${result.evaluated_runs} cleared · ${result.boss_reaches} reached · ${result.interruptions} interrupted`;
    }
    row.append(label, bar, details);
    holder.append(row);
  }
}

function drawChart(runs) {
  const holder = element("chart");
  holder.replaceChildren();
  const series = runs.filter(run => run.best).slice(-200);
  if (!series.length) {
    const note = document.createElement("p");
    note.textContent = "Floor progress appears after the first practice run starts.";
    holder.append(note);
    return;
  }
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 500 176");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", series.map(run => `${run.seed}: ${locationText(run.best)}`).join("; "));
  const plot = (tag, attributes, value) => {
    const item = document.createElementNS(ns, tag);
    for (const [key, content] of Object.entries(attributes)) item.setAttribute(key, content);
    if (value) item.textContent = value;
    svg.append(item);
    return item;
  };
  const coordinate = run => run.best.act * 100 + run.best.floor;
  const low = Math.min(...series.map(coordinate));
  const high = Math.max(...series.map(coordinate), low + 1);
  const points = series.map((run, index) => [
    26 + index * 448 / Math.max(1, series.length - 1),
    137 - 98 * (coordinate(run) - low) / (high - low),
  ]);
  plot("line", {x1: 26, y1: 137, x2: 474, y2: 137, class: "chart-axis"});
  plot("polyline", {points: points.map(point => point.join(",")).join(" "), class: "chart-line"});
  points.forEach(([x, y], index) => {
    const dot = plot("circle", {cx: x, cy: y, r: series.length > 75 ? 1.6 : 4, class: "chart-dot"});
    const tip = document.createElementNS(ns, "title");
    tip.textContent = `${series[index].seed} · ${locationText(series[index].best)}`;
    dot.append(tip);
  });
  const peak = [...series].sort((a, b) => coordinate(b) - coordinate(a))[0];
  plot("text", {x: 26, y: 20, class: "chart-label"}, `Chart peak: ${locationText(peak.best)}`);
  plot("text", {x: 26, y: 161, class: "chart-label"}, `Last ${series.length} runs with observed progress →`);
  holder.append(svg);
}

function showDeck(run) {
  const bestButton = element("best-replay");
  bestButton.hidden = !run;
  bestButton.onclick = run ? () => openReplay(run) : null;
  const point = run?.best;
  if (!point) {
    put("deck-info", "No deck snapshot yet.");
    element("deck").replaceChildren();
    return;
  }
  const deck = point.deck ?? [];
  put("deck-info", `${run.seed} · ${locationText(point)} · ${deck.length} cards · ${point.hp ?? "—"}/${point.max_hp ?? "—"} HP`);
  renderCards(element("deck"), deck, run.character, true);
}

function render() {
  const filter = element("policy");
  const active = filter.value;
  filter.replaceChildren(new Option("All policies", ""), ...[...new Set(allRuns.map(run => run.policy))].sort().map(policy => new Option(policy, policy)));
  filter.value = [...filter.options].some(option => option.value === active) ? active : "";
  const runs = allRuns.filter(run => !filter.value || run.policy === filter.value);
  const best = runs.filter(run => run.best).sort(compare)[0];
  const completed = runs.filter(run => ["defeat", "victory", "boss_clear"].includes(run.status));
  const fullRuns = completed.filter(run => !run.phase || run.policy === "ironclad-full-v5");
  const wins = fullRuns.filter(run => run.status === "victory").length;
  const finished = runs.filter(run => run.status !== "running" && Number.isFinite(run.duration_sec));
  const activeCount = runs.filter(run => run.status === "running").length;
  put("runs", runs.length);
  put("run-detail", `${completed.length} completed · ${activeCount} active · ${runs.length - completed.length - activeCount} interrupted`);
  put("best", locationText(best?.best));
  put("best-detail", best ? `${best.seed} · ${statusNames[best.status] || best.status}` : "Waiting for practice");
  put("win-rate", fullRuns.length ? `${(100 * wins / fullRuns.length).toFixed(0)}%` : "—");
  put("win-detail", `${wins} wins / ${fullRuns.length} completed full runs`);
  put("elapsed", finished.length ? time(finished.reduce((total, run) => total + run.duration_sec, 0) / finished.length) : "—");
  showDeck(best);
  drawChart(runs);
  renderHistory(runs);
}

function renderHistory(runs) {
  const history = element("history");
  history.replaceChildren();
  const lastPage = Math.max(0, Math.ceil(runs.length / historyPageSize) - 1);
  historyPage = Math.min(historyPage, lastPage);
  const first = historyPage * historyPageSize;
  const last = Math.min(first + historyPageSize, runs.length);
  put("history-note", runs.length ? `${first + 1}–${last} of ${runs.length}, newest first.` : "Start a baseline batch to populate the monitor.");
  for (const [id, offset] of [["history-newer", -1], ["history-older", 1]]) {
    const button = element(id);
    const destination = historyPage + offset;
    button.disabled = destination < 0 || destination > lastPage;
    button.onclick = () => { historyPage = destination; renderHistory(runs); };
  }
  for (const run of [...runs].reverse().slice(first, last)) {
    const row = history.insertRow();
    const result = statusNames[run.status] || run.status;
    for (const value of [run.seed, run.phase ? `${run.policy} · ${run.phase}` : run.policy, result,
      locationText(run.best), run.steps ?? 0, time(run.duration_sec)]) row.insertCell().textContent = value;
    if (run.error) {
      row.cells[2].className = "error-note";
      row.cells[2].title = run.error;
      row.cells[2].textContent += `: ${run.error.slice(0, 72)}`;
    }
    const button = document.createElement("button");
    button.textContent = "Replay";
    button.setAttribute("aria-label", `Open replay for ${run.seed}`);
    button.onclick = () => openReplay(run);
    if (run.trace === false) {
      button.disabled = true;
      button.title = "Only some evaluation runs keep a turn-by-turn replay.";
    }
    row.insertCell().append(button);
  }
}

function drawFitness(history, labels) {
  const holder = element("fitness");
  holder.replaceChildren();
  if (!history?.length) {
    holder.textContent = "The tuner's progress appears after its first generation.";
    return;
  }
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 500 190");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", history.map(row => `Generation ${row.generation}: current ${row.mean_fitness}, best ${row.best_fitness}`).join("; "));
  const add = (tag, attributes, text) => {
    const item = document.createElementNS(ns, tag);
    for (const [key, value] of Object.entries(attributes)) item.setAttribute(key, value);
    if (text) item.textContent = text;
    svg.append(item);
  };
  const values = history.flatMap(row => [row.mean_fitness, row.best_fitness]);
  const low = Math.min(...values), high = Math.max(...values, low + 0.01);
  const x = index => 30 + index * 440 / Math.max(1, history.length - 1);
  const y = value => 145 - 110 * (value - low) / (high - low);
  add("line", {x1: 30, y1: 145, x2: 470, y2: 145, class: "chart-axis"});
  const [bestLabel, meanLabel] = labels ?? ["Best candidate", "Current weights"];
  for (const [key, color, label] of [["best_fitness", "#93d2b0", bestLabel], ["mean_fitness", "#efc384", meanLabel]]) {
    add("polyline", {points: history.map((row, i) => `${x(i)},${y(row[key])}`).join(" "), fill: "none", stroke: color, "stroke-width": 2});
    history.forEach((row, i) => add("circle", {cx: x(i), cy: y(row[key]), r: history.length > 40 ? 1.5 : 3.5, fill: color}));
    add("text", {x: key === "best_fitness" ? 30 : 160, y: 18, fill: color, "font-size": 12}, `● ${label}`);
  }
  add("text", {x: 30, y: 168, class: "chart-label"}, `Score ${low.toFixed(2)}–${high.toFixed(2)} · ${history.length} generations →`);
  holder.append(svg);
}

function drawWeights(model) {
  const body = element("weights");
  body.replaceChildren();
  if (!model?.defaults) return;
  const names = Object.keys(model.current ?? model.defaults);
  const format = value => value == null ? "—" : Number.isInteger(value) ? String(value) : value.toFixed(2);
  for (const name of names) {
    const row = body.insertRow();
    row.insertCell().textContent = name.replaceAll("_", " ");
    const start = model.defaults[name];
    for (const value of [start, model.current?.[name], model.champion?.[name]]) {
      const cell = row.insertCell();
      cell.textContent = format(value);
      if (value != null && start != null && Math.abs(value - start) > 1e-9 && cell !== row.cells[1]) cell.className = "changed";
    }
  }
  const champ = model.champion_result;
  put("weights-note", champ
    ? `Champion (${champ.label ?? `${champ.training_runs} runs`}): Act 1 boss ${champ.act1_clears}/${champ.evaluated_runs}, Act 2 boss ${champ.act2_clears}, wins ${champ.victories}, average floor ${champ.mean_floor}/51. Highlighted values differ from the start.`
    : "The tuner adjusts these values.");
  const cards = element("cards");
  cards.replaceChildren();
  for (const row of model.cards ?? []) {
    const line = cards.insertRow();
    line.insertCell().textContent = row.name;
    const value = line.insertCell();
    value.textContent = `${row.learned >= 0 ? "+" : ""}${row.learned.toFixed(2)}`;
    value.className = row.learned >= 0 ? "changed" : "error-note";
    line.insertCell().textContent = row.samples;
  }
  if (model.model === "v6") {
    put("training-heading", "Full-game training · v6 (deck-aware value network) · goal: beat the Act 3 boss");
    put("cards-col2", "Floors added (Act 1 deck)");
    put("cards-col3", "Floors added (Act 2 deck)");
    const fit = model.fit ?? {};
    put("cards-note", fit.samples
      ? `How many floors the champion network expects one more copy of each card to add, to a starter deck in Act 1 and a slightly built deck in Act 2. Its last fit used ${fit.samples} states from ${fit.runs} runs (prediction error ${fit.held_out_mse} vs ${fit.held_out_var} for guessing the average).`
      : "Appears once the first value network is trained.");
    put("weights-note", champ
      ? `Champion (${champ.label ?? `${champ.training_runs} runs`}): average floor ${champ.mean_floor}/51 (worst ${champ.worst_floor ?? "—"}, median ${champ.median_floor ?? "—"}, best ${champ.best_floor ?? "—"}), Act 1 boss ${champ.act1_clears}/${champ.evaluated_runs}, Act 2 boss ${champ.act2_clears}, wins ${champ.victories}. v6 settings below; combat and map weights come from the v5 champion.`
      : "v6 settings; combat and map weights come from the v5 champion.");
  } else {
    put("training-heading", `Full-game training · ${model.model ?? "v5"} · goal: beat the Act 3 boss`);
  }
  const notes = element("notes");
  notes.replaceChildren();
  for (const note of model.notes ?? []) {
    const line = notes.insertRow();
    for (const key of ["version", "what", "ceiling", "next"]) {
      line.insertCell().textContent = key === "version" ? `${note.version} (${note.status})` : note[key];
    }
  }
  if (model.model === "v6") return;
  put("cards-note", `Training measures how much each card pick changes the final result, from ${model.card_samples ?? 0} random exploratory picks. Shown: most and least valuable cards with 20+ samples. Positive values make the agent take the card more often.`);
}

async function refreshExtras() {
  try {
    const [model, log] = await Promise.all([fetch("/api/model", {cache: "no-store"}), fetch("/api/log", {cache: "no-store"})]);
    if (model.ok) {
      const data = await model.json();
      drawFitness(data.history, data.fitness_labels);
      drawWeights(data);
    }
    if (log.ok) {
      const {lines} = await log.json();
      const box = element("training-log");
      const atBottom = box.scrollTop + box.clientHeight >= box.scrollHeight - 8;
      box.textContent = lines.length ? lines.join("\n") : "No training output yet.";
      if (atBottom) box.scrollTop = box.scrollHeight;
    }
  } catch {
    // The main refresh reports connection problems.
  }
}

async function refresh() {
  try {
    const [response, checkpoints, training] = await Promise.all([
      fetch("/api/runs", {cache: "no-store"}),
      fetch("/api/checkpoints", {cache: "no-store"}),
      fetch("/api/training", {cache: "no-store"}),
    ]);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const next = (await response.json()).sort((a, b) => a.id.localeCompare(b.id));
    if (checkpoints.ok) drawCheckpoints(await checkpoints.json());
    refreshExtras();
    if (training.ok && !sendingControl) showTraining(await training.json());
    if (JSON.stringify(next) !== JSON.stringify(allRuns) || !element("runs").textContent.match(/^\d+$/)) {
      allRuns = next;
      render();
    }
    put("connection", "● Live · refreshes every 3 seconds");
    element("connection").className = "";
  } catch {
    put("connection", "Dashboard server disconnected");
    element("connection").className = "error";
    showTraining(null);
    put("training-status", "Trainer connection lost.");
  } finally {
    setTimeout(refresh, 3000);
  }
}
element("policy").onchange = () => { historyPage = 0; render(); };
document.addEventListener("DOMContentLoaded", () => {
  if (Array.isArray(window.EMBEDDED_RUNS)) {
    allRuns = window.EMBEDDED_RUNS.sort((a, b) => a.id.localeCompare(b.id));
    render();
    drawCheckpoints(window.EMBEDDED_CHECKPOINTS ?? []);
    drawFitness(window.EMBEDDED_MODEL?.history);
    drawWeights(window.EMBEDDED_MODEL);
    put("training-log", "Training output is available on the live dashboard.");
    put("connection", "Saved snapshot");
    put("training-status", "Open the live dashboard at http://127.0.0.1:8765 to start training.");
  } else {
    element("training-start").onclick = () => controlTraining("start");
    element("training-stop").onclick = () => controlTraining("stop");
    refresh();
  }
}, {once: true});

function ago(iso) {
  if (!iso) return "never";
  const seconds = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 1000));
  return seconds < 120 ? `${seconds}s ago` : seconds < 7200 ? `${Math.round(seconds / 60)} min ago` : `${Math.round(seconds / 3600)} h ago`;
}

function showSync(status) {
  const box = element("sync-health");
  box.hidden = !status?.remote;
  if (!status?.remote) return;
  const worker = status.worker;
  const sync = worker?.sync ?? {};
  const failingFor = sync.failing_since ? (Date.now() - Date.parse(sync.failing_since)) / 1000 : 0;
  const stale = !worker || worker.age > 120;
  const bad = stale || failingFor > 300;
  const parts = [
    `Google Drive sync: ${bad ? "PROBLEM" : sync.failing_since ? "retrying" : "healthy"}`,
    `ROG heartbeat ${worker ? `${worker.age}s ago` : "never seen"}`,
    `last result copy ${ago(sync.last_ok)}`,
    `${sync.failed ?? 0} copies pending`,
  ];
  if (sync.last_error) parts.push(`last error: ${sync.last_error}`);
  box.textContent = parts.join(" · ");
  box.className = bad ? "error-note" : "";
}
