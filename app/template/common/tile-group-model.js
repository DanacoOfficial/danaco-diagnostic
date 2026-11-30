// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Kafelki pogrupowane: układ, kolejność, filtry i liczniki stanów bez DOM (testy w node) ----------
   Kafelek: { id, title, state (krytyczne | uwaga | info | ok | neutralna), fact, href, group, changedAt (ms), repair ({ label, target })|null }.
   Kolejność w grupie: wymaga reakcji → wymaga uwagi → informacja → w normie → bez oceny. Domyślnie widać kafelki z problemem (reakcja, uwaga, informacja);
   „w normie” i „bez oceny” chowa przycisk „Pokaż jeszcze N” (stan w adresie `?more=`). Filtry i szukanie pokazują wszystkie pasujące kafelki. */
import { MESSAGES, STATE_LABELS } from "./labels.js";
import { hasActiveFilters } from "./list-state.js";

export const TILE_STATE_ORDER = ["krytyczne", "uwaga", "info", "ok", "neutralna"];
const TILE_PROBLEM_STATES = ["krytyczne", "uwaga", "info"];
export const TILE_SORTS = ["state", "name", "changed"];

function tileRank(tile) {
  const index = TILE_STATE_ORDER.indexOf(tile.state);
  return index < 0 ? TILE_STATE_ORDER.length : index;
}

const TILE_COLLATOR = new Intl.Collator("pl", { sensitivity: "base", numeric: true });

/* Sortowanie stabilne: „state” (domyślnie; równe stany po nazwie), „name” (alfabetycznie po polsku), „changed” (najnowsza zmiana pierwsza, bez daty na końcu). */
export function sortTiles(tiles, sort) {
  const byName = (a, b) => TILE_COLLATOR.compare(a.title, b.title);
  const list = tiles.slice();
  if (sort === "name") return list.sort(byName);
  if (sort === "changed") return list.sort((a, b) => ((b.changedAt || 0) - (a.changedAt || 0)) || byName(a, b));
  return list.sort((a, b) => (tileRank(a) - tileRank(b)) || byName(a, b));
}

/* Filtr: tekst w tytule i opisie (bez rozróżniania wielkości liter) oraz wybrane stany (wiele stanów to „albo”). */
export function filterTiles(tiles, state) {
  const needle = state.q.trim().toLowerCase();
  const states = state.filters.stan || [];
  return tiles.filter((tile) => (!needle || (tile.title + " " + (tile.fact || "")).toLowerCase().includes(needle)) && (!states.length || states.includes(tile.state)));
}

export function countStates(tiles) {
  const counts = {};
  for (const stateId of TILE_STATE_ORDER) counts[stateId] = 0;
  for (const tile of tiles) counts[tile.state in counts ? tile.state : "neutralna"] += 1;
  return counts;
}

/* Podsumowanie stanów do nagłówka grupy: tylko niezerowe, w kolejności ważności (np. „Wymaga reakcji: 2 · Wymaga uwagi: 1”). */
export function stateSummary(counts) {
  return TILE_STATE_ORDER.filter((stateId) => counts[stateId] > 0).map((stateId) => ({ state: stateId, label: STATE_LABELS[stateId], count: counts[stateId] }));
}

/* Układ grup: dla każdej grupy kafelki posortowane, licznik stanów (z pasujących), widoczne i schowane. `expanded` to lista grup z `?more=` albo „all”. */
export function layoutGroups(groups, tiles, state) {
  const matching = filterTiles(tiles, state);
  const showAll = hasActiveFilters(state) || state.more === "all";
  return groups.map((group) => {
    const inGroup = sortTiles(matching.filter((tile) => tile.group === group.id), state.sort);
    const open = showAll || (Array.isArray(state.more) && state.more.includes(group.id));
    const visible = open || state.sort !== "state" ? inGroup : inGroup.filter((tile) => TILE_PROBLEM_STATES.includes(tile.state));
    const hidden = inGroup.length - visible.length;
    return { id: group.id, label: group.label, all: tiles.filter((tile) => tile.group === group.id).length, matches: inGroup.length, counts: countStates(inGroup), tiles: visible, hidden, expanded: open && inGroup.some((tile) => !TILE_PROBLEM_STATES.includes(tile.state)) };
  }).filter((group) => group.all > 0 && (group.matches > 0 || !hasActiveFilters(state)));
}

/* Kafelki z naprawą w grupie (do zaznaczania zbiorczego). */
export function repairable(tiles) {
  return tiles.filter((tile) => tile.repair);
}

/* Zaznaczenie: zestaw identyfikatorów; przełączenie jednego kafelka i całej grupy (zaznacza wszystkie z naprawą albo, gdy są już zaznaczone, odznacza). */
export function toggleSelected(selected, id) {
  const next = new Set(selected);
  if (next.has(id)) next.delete(id); else next.add(id);
  return next;
}

export function toggleGroupSelection(selected, group) {
  const ids = repairable(group.tiles).map((tile) => tile.id);
  const next = new Set(selected);
  const all = ids.length > 0 && ids.every((id) => next.has(id));
  for (const id of ids) if (all) next.delete(id); else next.add(id);
  return next;
}

/* Zaznaczone kafelki, które nadal są na liście i mają naprawę (po odświeżeniu stanu część mogła zniknąć). */
export function selectedTiles(tiles, selected) {
  return repairable(tiles).filter((tile) => selected.has(tile.id));
}

/* Tekst grupy bez widocznych kafelków z problemem: „Wszystko w normie.” tylko gdy wszystkie obszary grupy są ocenione; gdy część nie ma oceny — „Bez oceny: N z M” (stan neutralny, nie „w normie”). */
export function groupCalmText(counts) {
  const total = TILE_STATE_ORDER.reduce((sum, stateId) => sum + (counts[stateId] || 0), 0);
  const unrated = counts.neutralna || 0;
  return unrated > 0 ? { state: "neutralna", text: MESSAGES.unratedOf(unrated, total) } : { state: "ok", text: MESSAGES.allNormal };
}
