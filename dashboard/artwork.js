"use strict";

const wiki = "https://slaythespire.wiki.gg";
const cardFamilies = {
  Colorless: "Bolas Discovery Finesse GoldAxe HandOfGreed JackOfAllTrades MasterOfStrategy Panache RollingBoulder SecretTechnique SeekerStrike TheBomb ThinkingAhead",
  Silent: "CloakAndDagger HandTrick",
  Regent: "KinglyKick",
  Necrobinder: "Afterlife",
  Defect: "Hologram LightningRod",
  Quest: "SpoilsMap",
  Status: "Slimed Infection",
};
const fileSpelling = {
  blessingoftheforge: "BlessingoftheForge",
  potionofbinding: "PotionofBinding",
  bagofmarbles: "BagOfMarbles",
  howlfrombeyond: "HowlFromBeyond",
  feelnopain: "FeelNoPain",
};

function artwork(item, kind, character) {
  const name = item.name || item.id || "";
  const compact = name.replace(/[^\p{L}\p{N}]/gu, "");
  if (!compact) return [];
  const titleCase = name.match(/[A-Za-z0-9]+(?:'[A-Za-z]+)?/g)?.map(
    word => word[0].toUpperCase() + word.slice(1).replaceAll("'", "")
  ).join("") || compact;
  const stem = fileSpelling[compact.toLowerCase()] || titleCase;
  const thumb = (filename, width) => `${wiki}/images/thumb/${filename}/${width}px-${filename}`;
  if (kind !== "card") return [thumb(`StS2_${stem}.png`, 80)];

  const families = ["Ironclad", ...Object.keys(cardFamilies), "Fool"];
  const idFamily = families.find(family => item.id?.endsWith(`_${family.toUpperCase()}`));
  const namedFamily = Object.entries(cardFamilies).find(([, names]) => names.split(" ").includes(stem))?.[0];
  const preferred = idFamily || namedFamily || character || "Ironclad";
  const candidates = [...new Set([preferred, "Colorless", "Ironclad"])];
  return candidates.flatMap(family => {
    const base = `StS2_${family}-${stem}`;
    return item.upgraded ? [thumb(`${base}Plus.png`, 200), thumb(`${base}.png`, 200)]
      : [thumb(`${base}.png`, 200)];
  });
}

function picture(item, kind, character) {
  const frame = document.createElement("div");
  frame.className = `artwork ${kind}-art`;
  const placeholder = document.createElement("span");
  placeholder.textContent = item.name || item.id || "Artwork unavailable";
  frame.append(placeholder);
  const urls = artwork(item, kind, character);
  if (!urls.length) return frame;
  const image = document.createElement("img");
  image.alt = "";
  image.loading = "lazy";
  image.decoding = "async";
  image.referrerPolicy = "no-referrer";
  let index = 0;
  image.onload = () => { placeholder.hidden = true; image.style.opacity = 1; };
  image.onerror = () => {
    index++;
    if (index < urls.length) image.src = urls[index];
    else image.remove();
  };
  image.src = urls[index];
  frame.append(image);
  return frame;
}
