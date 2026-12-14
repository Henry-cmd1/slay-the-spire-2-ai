"use strict";

const dialog = element("replay");
let replay = null;
let requestVersion = 0;

function node(tag, value, className) {
  const item = document.createElement(tag);
  if (value != null) item.textContent = value;
  if (className) item.className = className;
  return item;
}

const humanize = value => String(value ?? "").replaceAll("_", " ").replace(/([a-z])([A-Z])/g, "$1 $2");

function itemDetails(item) {
  const values = {...item.stats, ...item.vars};
  return (item.description || "").replace(/\{([^}:]+)(?::[^}]+)?\}/g,
    (match, key) => values[key] ?? values[key.toLowerCase()] ?? match);
}

function renderCards(holder, cards, character, grouped = false) {
  holder.replaceChildren();
  const groups = new Map();
  for (const [index, card] of cards.entries()) {
    const key = grouped ? JSON.stringify([card.id ?? card.name, card.upgraded, card.enchantment, card.affliction, card.stats]) : index;
    const copies = (groups.get(key)?.copies ?? 0) + 1;
    groups.set(key, {card, copies});
  }
  for (const {card, copies} of groups.values()) {
    const tile = node("article", null, "card");
    const upgraded = card.upgraded || card.name?.endsWith("+");
    const name = (card.name ?? card.id ?? "Card").replace(/\+$/, "");
    const title = `${grouped ? `${copies}× ` : ""}${name}${upgraded ? "+" : ""}`;
    const modifiers = [card.enchantment, card.affliction].filter(Boolean);
    const stats = Object.entries(card.stats || {}).map(([key, value]) => `${humanize(key)} ${value}`);
    tile.append(picture({...card, name, upgraded}, "card", character), node("b", title),
      node("small", [card.type, card.cost == null ? "" : `${card.cost} energy`, ...modifiers,
        card.can_play === false ? "Unavailable" : ""].filter(Boolean).join(" · ")),
      node("small", stats.join(" · ")));
    tile.title = [title, itemDetails(card)].filter(Boolean).join("\n");
    holder.append(tile);
  }
}

function renderInventory(holder, items, kind) {
  holder.replaceChildren();
  if (items == null) {
    holder.append(node("p", "Inventory unavailable at this step."));
    return;
  }
  if (!items.length) holder.append(node("p", "None held at this step."));
  for (const item of items) {
    const card = node("article", null, "item");
    const details = node("div");
    details.append(node("b", item.name), node("small", itemDetails(item)));
    card.append(picture(item, kind), details);
    holder.append(card);
  }
}

function actionLabel(request, preceding, lookup) {
  if (request.cmd === "start_run") return `Started ${request.character} · Ascension ${request.ascension}`;
  const args = request.args || {};
  const select = (items, index) => lookup(items).find(item => item.index === index);
  if (request.action === "play_card") {
    const card = select(preceding.hand, args.card_index);
    const enemy = preceding.enemies?.find(item => item.index === args.target_index);
    return `Played ${card?.name || `card ${args.card_index}`}${enemy ? ` → ${enemy.name}` : ""}`;
  }
  if (request.action === "choose_option") {
    const option = select(preceding.options, args.option_index);
    return `Chose ${option?.title || option?.name || `option ${args.option_index}`}`;
  }
  if (request.action === "select_map_node") {
    const room = lookup(preceding.choices).find(item => item.col === args.col && item.row === args.row);
    return `Entered ${humanize(room?.type || "map node")} · Row ${args.row}, column ${args.col}`;
  }
  if (request.action === "select_card_reward") {
    return `Picked ${select(preceding.cards, args.card_index)?.name || `reward ${args.card_index}`}`;
  }
  return humanize(request.action || request.cmd).replace(/^./, initial => initial.toUpperCase());
}

function renderBoard(state, lookup, character) {
  const board = element("replay-board");
  board.replaceChildren();
  if (state.enemies?.length) {
    const section = node("section");
    const enemies = node("div", null, "inventory");
    for (const enemy of state.enemies) {
      const tile = node("article", null, "enemy");
      const health = node("progress");
      health.max = enemy.max_hp || 1;
      health.value = enemy.hp;
      health.setAttribute("aria-label", `${enemy.name} health`);
      const intents = (enemy.intents || []).map(intent => [humanize(intent.type),
        intent.total_damage ?? intent.damage].filter(value => value != null).join(" "));
      const effects = (enemy.powers || []).map(power => `${power.name} ${power.amount ?? ""}`.trim());
      tile.append(node("b", enemy.name), health, node("small", `${enemy.hp}/${enemy.max_hp} HP · ${enemy.block} block`),
        node("small", [...intents, ...effects].join(" · ")));
      enemies.append(tile);
    }
    section.append(node("h3", "Enemies"), enemies);
    board.append(section);
  }
  for (const [key, label] of [["hand", "Hand"], ["cards", "Cards offered"]]) {
    const cards = lookup(state[key]);
    if (!cards.length) continue;
    const section = node("section");
    const holder = node("div", null, "tiles");
    renderCards(holder, cards, character);
    section.append(node("h3", label), holder);
    board.append(section);
  }
  const options = lookup(state.options).map(option => option.title || option.name)
    .concat(lookup(state.choices).map(choice => `${humanize(choice.type)} · ${choice.col},${choice.row}`))
    .filter(Boolean);
  if (options.length) {
    const section = node("section");
    const list = node("div", null, "stat-strip");
    list.append(...options.map(option => node("span", option)));
    section.append(node("h3", state.event_name || "Available choices"), list);
    board.append(section);
  }
}

function showReplayStep(index) {
  if (!replay) return;
  const {frames, collections} = replay.data;
  const lookup = key => collections[key] ?? [];
  const [request, state] = frames[index];
  const preceding = frames[index - 1]?.[1] || {};
  const context = state.context || {};
  const player = state.player || {};
  const character = replay.run.character;
  const deck = lookup(player.deck);
  element("replay-step").value = index;
  element("replay-prev").disabled = index === 0;
  element("replay-next").disabled = index === frames.length - 1;
  if (context.floor != null) element("replay-floor").value = `${context.act}:${context.floor}`;
  put("replay-status", `${index + 1} / ${frames.length} · ${context.floor == null ? "Runner response" : locationText(context)}${context.room_type ? ` · ${humanize(context.room_type)}` : ""}`);
  put("replay-action", state.type === "error" ? `${actionLabel(request, preceding, lookup)} — ${state.message}`
    : `Action · ${actionLabel(request, preceding, lookup)}`);
  const stats = [
    player.hp == null ? null : `${player.hp}/${player.max_hp} HP`,
    player.block == null ? null : `${player.block} block`,
    player.gold == null ? null : `${player.gold} gold`,
    state.round == null ? null : `Turn ${state.round}`,
    state.energy == null ? null : `${state.energy}/${state.max_energy} energy`,
    state.draw_pile_count == null ? null : `${state.draw_pile_count} draw · ${state.discard_pile_count} discard`,
    ...(state.player_powers || []).map(power => `${power.name} ${power.amount ?? ""}`.trim()),
  ];
  element("replay-stats").replaceChildren(...stats.filter(Boolean).map(value => node("span", value)));
  renderBoard(state, lookup, character);
  put("replay-deck-heading", player.deck == null ? "Deck unavailable at this step" : `Deck · ${deck.length} cards`);
  renderCards(element("replay-deck"), deck, character, true);
  renderInventory(element("replay-relics"), collections[player.relics], "relic");
  renderInventory(element("replay-potions"), collections[player.potions], "potion");
}

async function openReplay(run) {
  const version = ++requestVersion;
  replay = null;
  put("replay-title", `Replay · ${run.seed}`);
  put("replay-status", "Loading recorded decisions…");
  element("replay-content").hidden = true;
  if (!dialog.open) dialog.showModal();
  try {
    let data = window.EMBEDDED_REPLAYS?.[run.id];
    if (typeof data === "string") {
      const bytes = Uint8Array.from(atob(data), character => character.charCodeAt(0));
      const decoded = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
      data = await new Response(decoded).json();
    }
    if (!window.EMBEDDED_REPLAYS) {
      const response = await fetch(`/api/replay/${encodeURIComponent(run.id)}`);
      if (response.ok) data = await response.json();
    }
    if (version !== requestVersion || !dialog.open) return;
    if (!data?.frames.length) {
      put("replay-status", "No recorded decisions are available for this attempt.");
      return;
    }
    const floors = new Map();
    let bestIndex = 0;
    data.frames.forEach(([, state], index) => {
      const point = state.context;
      if (point?.floor == null) return;
      const key = `${point.act}:${point.floor}`;
      if (!floors.has(key)) floors.set(key, {point, index});
      if (point.act === run.best?.act && point.floor === run.best?.floor && state.player?.deck != null) bestIndex = index;
    });
    replay = {run, data, bestIndex, floors};
    element("replay-floor").replaceChildren(...[...floors].map(([key, {point}]) => new Option(locationText(point), key)));
    element("replay-step").max = data.frames.length - 1;
    element("replay-content").hidden = false;
    showReplayStep(bestIndex);
  } catch {
    if (version === requestVersion) put("replay-status", "The replay could not be loaded.");
  }
}

element("replay-step").oninput = event => showReplayStep(Number(event.target.value));
element("replay-prev").onclick = () => showReplayStep(Number(element("replay-step").value) - 1);
element("replay-next").onclick = () => showReplayStep(Number(element("replay-step").value) + 1);
element("replay-best").onclick = () => showReplayStep(replay.bestIndex);
element("replay-floor").onchange = event => showReplayStep(replay.floors.get(event.target.value).index);
