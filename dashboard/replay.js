"use strict";
// Replay viewer: draws each recorded decision like the game screen.

(() => {
  const {esc, art} = window.Monitor;
  const img = (file, cls = "") => file ? `<img class="${cls}" data-art="${esc(file)}" alt="">` : "";
  const $ = id => document.getElementById(id);
  const dialog = $("replay");
  let game = null, index = 0, loadToken = 0;

  const ROOM = {Monster: ["Fight", "#8f3a32"], Elite: ["Elite", "#c0612b"], Boss: ["Boss", "#b0182a"], RestSite: ["Rest", "#3d8c5a"],
    Shop: ["Shop", "#c9a227"], Treasure: ["Chest", "#a07a2a"], Unknown: ["?", "#4b6584"], Event: ["Event", "#4b6584"],
    Ancient: ["Ancient", "#6c5aa0"]};
  // Untranslated game keys such as "KAISER_CRAB.name" become "Kaiser Crab".
  const pretty = name => /^[A-Z0-9_]+\.name$/.test(name || "") ? name.slice(0, -5).toLowerCase().split("_").map(w => w[0]?.toUpperCase() + w.slice(1)).join(" ") : name;
  const roomName = type => (ROOM[type] || [type || "?"])[0];

  // ----- pictures for relics and potions (Slay the Spire wiki), with initials as fallback -----
  function icon(item, kind) {
    const name = item?.name || "";
    const initials = name.split(/\s+/).map(w => w[0]).join("").slice(0, 2);
    const title = [name, item?.text].filter(Boolean).join(": ");
    return `<span class="icon ${kind}" title="${esc(title)}">${esc(initials)}${img(art(name))}</span>`;
  }

  function chip(item, kind) {
    return `<button type="button" class="chip" data-info="${esc(`${item.name}: ${item.text || ""}`)}">${icon(item, kind)}${esc(item.name)}</button>`;
  }

  function card(c, extra = "", tag = "") {
    if (!c) return "";
    const up = c.upgraded || /\+$/.test(c.name || "");
    const label = `${c.name}${up && !/\+$/.test(c.name) ? "+" : ""}`;
    const price = c.price != null ? `<div class="price">${c.on_sale ? "sale " : ""}${c.price} gold</div>` : "";
    const title = esc(`${label}\n${c.rarity || ""} ${c.type || ""}\n${c.text || ""}`);
    const picture = art(c.name, up);
    const tagHtml = tag ? `<span class="tag">${esc(tag)}</span>` : "";
    const classes = `${c.can_play === false ? "unplayable" : ""} ${c.stocked === false ? "sold" : ""} ${extra}`;
    if (picture) {  // the wiki's card picture; exact numbers stay in the tooltip and caption
      return `<div class="card art ${up ? "up" : ""} ${classes}" title="${title}">
        <img data-art="${esc(picture)}" alt="${esc(label)}">
        <div class="cap">${esc(label)} · ${esc(c.text || "")}</div>${price}${tagHtml}</div>`;
    }
    return `<div class="card ${esc(c.type || "")} ${up ? "up" : ""} ${classes}" title="${title}">
      ${c.cost != null && c.cost >= 0 ? `<span class="cost">${c.cost}</span>` : c.cost === -1 ? `<span class="cost">X</span>` : ""}
      <div class="cname">${esc(label)}</div>
      <div class="ctype">${esc([c.rarity, c.type].filter(Boolean).join(" "))}</div>
      <div class="ctext">${esc(c.text || "")}</div>${price}${tagHtml}</div>`;
  }

  const list = key => (key == null ? null : game.lists[key]);
  const fighterHP = (hp, max) => `<div class="hpbar"><i style="width:${max ? Math.max(0, hp) / max * 100 : 0}%"></i><em>${hp}/${max}</em></div>`;
  const powers = ps => ps?.length ? `<div class="powers">${ps.map(p => `<span class="power">${esc(p.name)}${p.amount != null ? ` ${p.amount}` : ""}</span>`).join("")}</div>` : "";

  function intent(i) {
    const type = (i.type || "").toLowerCase();
    const kind = type.includes("attack") ? "attack" : type.includes("defend") || type.includes("block") ? "defend"
      : type.includes("debuff") ? "debuff" : type.includes("buff") ? "buff" : type.includes("status") ? "status" : "";
    const hits = i.hits && i.hits > 1 ? `${i.damage}×${i.hits}` : (i.total_damage ?? i.damage);
    const label = kind === "attack" ? `Attack ${hits ?? ""}` : (i.type || "").replace(/([a-z])([A-Z])/g, "$1 $2");
    return `<span class="intent ${kind}" title="What this enemy will do on its turn">${esc(label)}</span>`;
  }

  // ----- what the AI did at this step, in words -----
  function actionText(step, prev) {
    const a = step.do;
    if (!a) return step.d === "game_over" ? (step.victory ? "Won the game!" : `Game over: died on Act ${step.act}, floor ${step.floor}.`) : "";
    switch (a.action) {
      case "play_card": {
        const c = step.hand?.find(h => h.index === a.card_index);
        const t = step.enemies?.find(e => e.index === a.target_index);
        return `Played <b>${esc(c?.name || "a card")}</b>${t ? ` on <b>${esc(t.name)}</b>` : ""}.`;
      }
      case "end_turn": return "Ended the turn.";
      case "use_potion": {
        const p = list(step.potions)?.find(x => x.index === a.potion_index);
        const t = step.enemies?.find(e => e.index === a.target_index);
        return `Drank <b>${esc(p?.name || "a potion")}</b>${t ? ` on ${esc(t.name)}` : ""}.`;
      }
      case "discard_potion": return "Threw away a potion.";
      case "select_card_reward": return `Took <b>${esc(step.cards?.find(c => c.index === a.card_index)?.name || "a card")}</b>.`;
      case "skip_card_reward": return "Skipped the card reward.";
      case "select_cards": {
        const picked = pickedIndices(a).map(i => step.cards?.find(c => c.index === i)?.name).filter(Boolean);
        return `${esc(selectPurpose(step, prev).verb)} <b>${esc(picked.join(", ") || "a card")}</b>.`;
      }
      case "choose_option": {
        const o = step.options?.find(x => x.index === a.option_index);
        return `Chose <b>${esc(o?.name || `option ${a.option_index}`)}</b>.`;
      }
      case "select_map_node": {
        const c = step.choices?.find(x => x.col === a.col && x.row === a.row);
        return `Walked to <b>${esc(roomName(c?.type))}</b> (map column ${a.col + 1}).`;
      }
      case "buy_card": { const c = step.cards?.find(x => x.index === a.card_index); return `Bought <b>${esc(c?.name)}</b> for ${c?.price} gold.`; }
      case "buy_relic": { const r = step.shop_relics?.find(x => x.index === a.relic_index); return `Bought relic <b>${esc(r?.name)}</b> for ${r?.price} gold.`; }
      case "buy_potion": { const p = step.shop_potions?.find(x => x.index === a.potion_index); return `Bought potion <b>${esc(p?.name)}</b> for ${p?.price} gold.`; }
      case "remove_card": return `Paid ${step.removal_price ?? ""} gold to remove a card.`;
      case "leave_room": return step.d === "shop" ? "Left the shop." : "Moved on.";
      case "start_run": return "Started the run.";
      default: return esc(String(a.action).replaceAll("_", " "));
    }
  }

  function pickedIndices(a) {
    const raw = a.indices ?? a.card_indices ?? a.card_index;
    if (raw == null) return [];
    return String(raw).split(/[ ,]+/).filter(Boolean).map(Number);
  }

  function selectPurpose(step, prev) {
    const last = prev?.do?.action;
    if (last === "remove_card") return {title: "Remove a card from the deck", verb: "Removed"};
    if (prev?.d === "rest_site") return {title: "Smith: upgrade a card", verb: "Upgraded"};
    if (last === "play_card") {
      const source = prev.hand?.find(h => h.index === prev.do.card_index)?.name;
      return {title: `${source ? `${source}: ` : "Card effect: "}choose ${step.min_select ?? 1} card${(step.max_select ?? 1) > 1 ? "s" : ""}`, verb: "Chose"};
    }
    if (step.room === "Event" || prev?.d === "event_choice") return {title: `Event: choose ${step.max_select ?? 1} card${(step.max_select ?? 1) > 1 ? "s" : ""}`, verb: "Chose"};
    return {title: "Choose a card", verb: "Chose"};
  }

  // ----- scenes -----
  function combatScene(step) {
    const a = step.do || {};
    const played = a.action === "play_card" ? a.card_index : null;
    const target = a.target_index;
    const enemies = (step.enemies || []).map(e => `<div class="fighter ${e.index === target && a.action !== "end_turn" ? "target" : ""} ${e.hp <= 0 ? "dead" : ""}">
        ${img(art(e.name), "portrait")}
        <div class="fname">${esc(e.name)}${e.block ? `<span class="blockpip" title="Block">${e.block} block</span>` : ""}</div>
        ${fighterHP(e.hp, e.max_hp)}
        <div>${(e.intents || []).map(intent).join("") || '<span class="muted small">no intent shown</span>'}</div>
        ${powers(e.powers)}</div>`).join("");
    const hand = (step.hand || []).map(c => card(c, c.index === played ? "picked" : "", c.index === played ? "played" : "")).join("");
    return `<div class="scene-title">${esc(roomName(step.room))} · turn ${step.round ?? ""}</div>
      <div class="battle">
        <div class="fighter">${img(art("Ironclad"), "portrait")}<div class="fname">Ironclad${step.block ? `<span class="blockpip">${step.block} block</span>` : ""}</div>
          ${fighterHP(step.hp, step.max_hp)}${powers(step.powers)}</div>
        <div class="enemies">${enemies}</div>
      </div>
      <div class="handrow">
        <div><div class="energy" title="Energy left this turn">${step.energy ?? "?"}/${step.max_energy ?? 3}</div>
          <div class="pile" title="Cards left in the draw pile">Draw<b>${step.draw ?? "–"}</b></div></div>
        <div class="cards">${hand || '<span class="muted">Empty hand</span>'}</div>
        <div class="pile" title="Cards in the discard pile">Discard<b>${step.discard ?? "–"}</b>${step.exhaust ? `<br>Exhausted ${step.exhaust}` : ""}</div>
      </div>`;
  }

  function rewardScene(step) {
    const a = step.do || {};
    const cards = (step.cards || []).map(c => {
      const picked = a.action === "select_card_reward" && a.card_index === c.index;
      return card(c, picked ? "picked" : "", picked ? "picked" : "");
    }).join("");
    const skipped = a.action === "skip_card_reward";
    return `<div class="scene-title">Card reward</div>
      <div class="scene-sub">Choose one card to add to the deck${step.gold_earned ? ` · also earned ${step.gold_earned} gold` : ""}</div>
      <div class="cards center">${cards}${step.can_skip !== false ? `<div class="skip ${skipped ? "picked" : ""}">${skipped ? "Skipped" : "Skip"}</div>` : ""}</div>`;
  }

  function selectScene(step, prev) {
    const chosen = new Set(pickedIndices(step.do || {}));
    const purpose = selectPurpose(step, prev);
    return `<div class="scene-title">${esc(purpose.title)}</div>
      <div class="cards center wrapcards">${(step.cards || []).map(c => card(c, chosen.has(c.index) ? "picked" : "", chosen.has(c.index) ? purpose.verb.toLowerCase() : "")).join("")}</div>`;
  }

  function shopScene(step) {
    const a = step.do || {};
    const cards = (step.cards || []).map(c => {
      const picked = a.action === "buy_card" && a.card_index === c.index;
      return card(c, picked ? "picked" : "", picked ? "bought" : "");
    }).join("");
    const item = (x, kind, action, key) => {
      const picked = a.action === action && a[key] === x.index;
      return `<div class="shop-item ${picked ? "picked" : ""} ${x.stocked === false ? "sold" : ""}">${icon(x, kind)}
        <div><b>${esc(x.name)}</b><span class="price">${x.price} gold</span>${picked ? " · bought" : ""}<small>${esc(x.text || "")}</small></div></div>`;
    };
    return `<div class="scene-title">Shop</div><div class="scene-sub">${step.gold} gold to spend</div>
      <p class="offer-label">Cards</p><div class="cards center">${cards}</div>
      <p class="offer-label">Relics and potions</p>
      <div class="shop-items">${(step.shop_relics || []).map(r => item(r, "relic", "buy_relic", "relic_index")).join("")}
        ${(step.shop_potions || []).map(p => item(p, "potion", "buy_potion", "potion_index")).join("")}
        ${step.removal_price != null ? `<div class="shop-item ${a.action === "remove_card" ? "picked" : ""}"><div><b>Card removal</b><span class="price">${step.removal_price} gold</span><small>Remove one card from the deck</small></div></div>` : ""}</div>`;
  }

  function optionsScene(step, title, sub) {
    const a = step.do || {};
    return `<div class="scene-title">${esc(title)}</div>${sub ? `<div class="scene-sub">${esc(sub)}</div>` : ""}
      <div class="options">${(step.options || []).map(o => `<div class="option ${a.action === "choose_option" && a.option_index === o.index ? "picked" : ""} ${o.locked ? "locked" : ""}">
        <b>${esc(o.name)}${a.action === "choose_option" && a.option_index === o.index ? " · chosen" : ""}${o.locked ? " (locked)" : ""}</b><small>${esc(o.text || "")}</small></div>`).join("")}</div>`;
  }

  function mapScene(step) {
    const a = step.do || {};
    const map = [...(game.maps || [])].reverse().find(m => m.act === step.act);
    const offered = (step.choices || []).map(c => `<div class="room ${a.col === c.col && a.row === c.row ? "picked" : ""}" style="border-top:4px solid ${(ROOM[c.type] || [0, "#4b6584"])[1]}">
      <div class="ri">${esc(roomName(c.type))}</div><small class="muted">column ${c.col + 1}</small>${a.col === c.col && a.row === c.row ? "<div><b>chosen</b></div>" : ""}</div>`).join("");
    let svg = "";
    if (map?.nodes?.length) {
      const visited = new Set(game.steps.slice(0, index + 1).filter(s => s.act === step.act && s.do?.action === "select_map_node").map(s => `${s.do.col},${s.do.row}`));
      const offeredSet = new Set((step.choices || []).map(c => `${c.col},${c.row}`));
      const cols = Math.max(...map.nodes.map(n => n[0])) + 1, rows = Math.max(...map.nodes.map(n => n[1])) + 1;
      const W = 360, H = 30 * rows + 40;
      const px = c => 24 + c * (W - 48) / Math.max(1, cols - 1), py = r => H - 22 - r * 30;
      let edges = "", dots = "";
      for (const [c, r, type, kids] of map.nodes) {
        for (const [kc, kr] of kids) {
          const on = visited.has(`${c},${r}`) && visited.has(`${kc},${kr}`);
          edges += `<line x1="${px(c)}" y1="${py(r)}" x2="${px(kc)}" y2="${py(kr)}" stroke="${on ? "#f0b94a" : "#3a4859"}" stroke-width="${on ? 3 : 1.2}"/>`;
        }
        const key = `${c},${r}`, color = (ROOM[type] || [0, "#4b6584"])[1];
        const ring = a.col === c && a.row === r ? "#ffffff" : offeredSet.has(key) ? "#f0b94a" : visited.has(key) ? "#f0b94a" : "none";
        dots += `<circle cx="${px(c)}" cy="${py(r)}" r="${offeredSet.has(key) ? 11 : 9}" fill="${color}" stroke="${ring}" stroke-width="${ring === "none" ? 0 : 3}"><title>${esc(roomName(type))}</title></circle>
          <text x="${px(c)}" y="${py(r) + 4}" text-anchor="middle">${esc(roomName(type)[0])}</text>`;
      }
      svg = `<svg class="map" viewBox="0 0 ${W} ${H}">${edges}${dots}<text x="${W / 2}" y="12" text-anchor="middle" style="fill:#9fb0c2">Boss: ${esc(pretty(step.boss) || "")}</text></svg>
        <p class="muted small" style="text-align:center">F fight · E elite · R rest · S shop · C chest · ? unknown · gold line = path taken · white ring = chosen</p>`;
    }
    return `${img(art(pretty(step.boss)), "portrait boss")}<div class="scene-title">Map · Act ${step.act}</div><div class="scene-sub">Where next? Act boss: ${esc(pretty(step.boss) || "unknown")}</div>
      <div class="choice-row">${offered}</div>${svg}`;
  }

  function scene(step, prev) {
    switch (step.d) {
      case "combat_play": return combatScene(step);
      case "card_reward": return rewardScene(step);
      case "card_select": return selectScene(step, prev);
      case "shop": return shopScene(step);
      case "map_select": return mapScene(step);
      case "rest_site": return optionsScene(step, "Rest site", `HP ${step.hp}/${step.max_hp}`);
      case "event_choice": return optionsScene(step, step.event || "Event", step.event_text);
      case "game_over": return `<div class="scene-title">${step.victory ? "Victory" : "Defeat"}</div><div class="scene-sub">Act ${step.act}, floor ${step.floor}${step.victory ? "" : ` · ${esc(game.last_fight?.enemies?.join(", ") || "")}`}</div>`;
      default: return `<div class="scene-title">${esc(step.d)}</div>${step.cards ? `<div class="cards center">${step.cards.map(c => card(c)).join("")}</div>` : ""}${step.options ? optionsScene(step, "") : ""}`;
    }
  }

  // ----- HP over the whole game -----
  function hpLine() {
    const steps = game.steps, W = 1000, H = 46;
    const x = i => i / Math.max(1, steps.length - 1) * W;
    let d = "", acts = "";
    steps.forEach((s, i) => {
      if (s.hp == null) return;
      d += `${d ? "L" : "M"}${x(i).toFixed(1)},${(H - 4 - (H - 8) * s.hp / (s.max_hp || 80)).toFixed(1)}`;
      if (i && s.act !== steps[i - 1].act) acts += `<line x1="${x(i)}" x2="${x(i)}" y1="0" y2="${H}" stroke="#56606c" stroke-dasharray="3 3"/><text x="${x(i) + 3}" y="11" style="fill:#9fb0c2;font:11px Inter">Act ${s.act}</text>`;
    });
    return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none"><rect width="${W}" height="${H}" fill="#121922" rx="6"/>${acts}
      <path d="${d}" fill="none" stroke="#e05a4f" stroke-width="2" vector-effect="non-scaling-stroke"/>
      <line id="rp-marker" x1="0" x2="0" y1="0" y2="${H}" stroke="#f0b94a" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>`;
  }

  function show(i) {
    if (!game) return;
    index = Math.max(0, Math.min(game.steps.length - 1, i));
    const step = game.steps[index], prev = game.steps[index - 1];
    $("rp-slider").value = index;
    $("rp-hp").textContent = `${step.hp ?? "–"}/${step.max_hp ?? "–"}`;
    $("rp-gold").textContent = step.gold ?? "–";
    $("rp-where").textContent = `Act ${step.act ?? "?"} · floor ${step.floor ?? "?"} · ${roomName(step.room)}`;
    const deck = list(step.deck) || [];
    $("rp-deck-n").textContent = `${deck.length} cards`;
    const potions = list(step.potions) || [];
    $("rp-potions").innerHTML = potions.length ? potions.map(p => chip(p, "potion")).join("") : '<span class="muted small">no potions</span>';
    $("rp-relics").innerHTML = (list(step.relics) || []).map(r => chip(r, "relic")).join("");
    $("rp-info").textContent = "";
    $("rp-stage").innerHTML = scene(step, prev);
    const skipped = prev?.d === "map_select" && ["Boss", "Elite", "Monster"].includes(step.room) && step.d !== "combat_play";
    $("rp-action").innerHTML = `${skipped ? `<span class="err">Simulator bug: this ${esc(roomName(step.room).toLowerCase())} fight was skipped and counted as won (no turns were played). </span>` : ""}<span class="muted small">Step ${index + 1} · AI:</span> ${actionText(step, prev) || "–"}${step.error ? ` <span class="err">(the game rejected this: ${esc(step.error)})</span>` : ""}`;
    $("rp-count").textContent = `Step ${index + 1} of ${game.steps.length}`;
    $("rp-prev").disabled = $("rp-prev-big").disabled = index === 0;
    $("rp-next").disabled = $("rp-next-big").disabled = index === game.steps.length - 1;
    const key = `${step.act}:${step.floor}`;
    if ([...$("rp-floor").options].some(o => o.value === key)) $("rp-floor").value = key;
    const marker = document.getElementById("rp-marker");
    if (marker) { const x = index / Math.max(1, game.steps.length - 1) * 1000; marker.setAttribute("x1", x); marker.setAttribute("x2", x); }
    if (!$("rp-deck-view").hidden) showDeck();
  }

  function jumpDecision(direction) {
    for (let i = index + direction; i >= 0 && i < game.steps.length; i += direction) {
      if (game.steps[i].d !== "combat_play" || (game.steps[i - 1]?.d !== "combat_play" && direction > 0)) return show(i);
    }
    show(direction > 0 ? game.steps.length - 1 : 0);
  }

  function showDeck() {
    const deck = list(game.steps[index].deck) || [];
    const groups = new Map();
    for (const c of deck) {
      const key = `${c.name}|${c.upgraded}`;
      groups.set(key, {c, n: (groups.get(key)?.n || 0) + 1});
    }
    $("rp-deck-title").textContent = `Deck at this point: ${deck.length} cards`;
    $("rp-deck-cards").innerHTML = [...groups.values()].sort((a, b) => (a.c.type || "").localeCompare(b.c.type || "") || a.c.name.localeCompare(b.c.name))
      .map(({c, n}) => card(c, "", n > 1 ? `×${n}` : "")).join("");
    $("rp-deck-view").hidden = false;
  }

  window.openReplay = async row => {
    const token = ++loadToken;
    game = null;
    $("rp-title").textContent = `Replay · seed ${row.seed} · score ${Number(row.score).toFixed(2)}`;
    $("rp-stage").innerHTML = '<div class="scene-title">Loading the game…</div>';
    $("rp-action").textContent = "";
    $("rp-deck-view").hidden = true;
    if (!dialog.open) dialog.showModal();
    try {
      const loaded = await window.Monitor.liveJSON(`monitor/replays/${encodeURIComponent(row.id)}.json`);
      if (token !== loadToken) return;
      game = loaded;
    } catch (error) {
      $("rp-stage").innerHTML = `<div class="scene-title">Could not load this replay (${esc(error.message || error.code)}).</div>`;
      return;
    }
    $("rp-slider").max = game.steps.length - 1;
    const floors = new Map();
    game.steps.forEach((s, i) => { const k = `${s.act}:${s.floor}`; if (s.floor != null && !floors.has(k)) floors.set(k, [i, s]); });
    $("rp-floor").innerHTML = [...floors].map(([k, [, s]]) => `<option value="${k}">Act ${s.act} · floor ${s.floor} · ${esc(roomName(s.room))}</option>`).join("");
    $("rp-floor").onchange = e => show(floors.get(e.target.value)[0]);
    $("rp-hpline").innerHTML = hpLine();
    $("rp-hpline").onclick = e => {
      const box = e.currentTarget.getBoundingClientRect();
      show(Math.round((e.clientX - box.left) / box.width * (game.steps.length - 1)));
    };
    show(0);
  };

  $("rp-close").onclick = () => dialog.close();
  dialog.addEventListener("click", e => {
    const target = e.target.closest("[data-info]");
    if (target) $("rp-info").textContent = target.dataset.info;
  });
  $("rp-prev").onclick = () => show(index - 1);
  $("rp-next").onclick = () => show(index + 1);
  $("rp-prev-big").onclick = () => jumpDecision(-1);
  $("rp-next-big").onclick = () => jumpDecision(1);
  $("rp-slider").oninput = e => show(Number(e.target.value));
  $("rp-deck").onclick = showDeck;
  $("rp-deck-close").onclick = () => { $("rp-deck-view").hidden = true; };
  dialog.addEventListener("keydown", e => {
    if (!game || e.target.tagName === "SELECT") return;
    if (e.key === "ArrowRight") { e.preventDefault(); e.shiftKey ? jumpDecision(1) : show(index + 1); }
    if (e.key === "ArrowLeft") { e.preventDefault(); e.shiftKey ? jumpDecision(-1) : show(index - 1); }
  });
})();
