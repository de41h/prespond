import { api, every } from "./api.js";

const LISTS = {
  scenarios: () => every("/scenarios"),
  calls: () => api("/attempts?size=24&page=1"),
};

// The last lists fetched, so a tab opens with them while newer ones load.
export const kept = $state({});
const shown = { scenarios: 0, calls: 0 };
let turns = 0;

export async function refresh(name) {
  const turn = ++turns;
  const list = await LISTS[name]();
  // Answers can arrive out of order, and an older one must not replace a newer one.
  if (turn < shown[name]) return;
  shown[name] = turn;
  kept[name] = list;
}

export async function setAdded(slug, added) {
  await api(`/scenarios/${slug}/batch`, added ? "PUT" : "DELETE");
  // Any list still on its way may have been read before this change.
  shown.scenarios = ++turns;
  const one = kept.scenarios.find((one) => one.slug === slug);
  if (one) one.added = added;
}
