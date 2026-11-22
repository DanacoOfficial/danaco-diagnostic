// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Stan listy w adresie (po „?”): szukanie, filtry, sortowanie, widok, rozwinięte grupy i wiersze, otwarty panel (czysta logika bez DOM; testy w node) ----------
   Parametry adresu: `q` (tekst szukania), `f` (filtry: `wymiar.wartość` po przecinku, np. `stan.krytyczne,stan.uwaga`), `sort` (identyfikator kolumny, `-` na początku to malejąco),
   `view` (`tiles` albo `list`), `more` (rozwinięte grupy po przecinku albo `all`), `row` (rozwinięty wiersz), `panel` (otwarty panel szczegółów). Adresy tras zostają bez zmian;
   wartość domyślna nie trafia do adresu. Klocki `tile-group`, `filter-list`, `data-table` i `detail-panel` czytają i zapisują stan tą samą drogą. */
export const LIST_PARAMS = ["q", "f", "sort", "view", "more", "row", "panel"];

function splitList(value) {
  return typeof value === "string" && value ? value.split(",").filter(Boolean) : [];
}

/* Filtry z adresu: { stan: ["krytyczne", "uwaga"] }; wartości w kolejności z adresu, bez powtórzeń. */
export function parseFilters(value) {
  const filters = {};
  for (const pair of splitList(value)) {
    const dot = pair.indexOf(".");
    if (dot <= 0 || dot === pair.length - 1) continue;
    const dimension = pair.slice(0, dot);
    const item = pair.slice(dot + 1);
    if (!filters[dimension]) filters[dimension] = [];
    if (!filters[dimension].includes(item)) filters[dimension].push(item);
  }
  return filters;
}

export function serializeFilters(filters) {
  const pairs = [];
  for (const dimension of Object.keys(filters || {})) for (const item of filters[dimension]) pairs.push(dimension + "." + item);
  return pairs.length ? pairs.join(",") : null;
}

/* Stan listy z parametrów adresu (`t.parametry`) i wartości domyślnych `{ sort, view }`. */
export function parseListState(params, defaults) {
  const p = params || {};
  const d = defaults || {};
  const more = p.more === "all" ? "all" : splitList(p.more);
  return {
    q: typeof p.q === "string" ? p.q : "", filters: parseFilters(p.f), sort: p.sort || d.sort || null, view: p.view === "list" || p.view === "tiles" ? p.view : (d.view || "tiles"),
    more, row: p.row || null, panel: p.panel || null,
  };
}

/* Parametry adresu dla stanu listy: tylko wartości różne od domyślnych (reszta `null`, czyli bez parametru). */
export function listStateParams(state, defaults) {
  const d = defaults || {};
  const more = state.more === "all" ? "all" : (state.more && state.more.length ? state.more.join(",") : null);
  return {
    q: state.q ? state.q : null, f: serializeFilters(state.filters), sort: state.sort && state.sort !== d.sort ? state.sort : null,
    view: state.view && state.view !== (d.view || "tiles") ? state.view : null, more, row: state.row || null, panel: state.panel || null,
  };
}

/* Kierunek i kolumna sortowania: „-nazwa” to malejąco. */
export function parseSort(value) {
  if (!value) return { key: null, descending: false };
  return value.startsWith("-") ? { key: value.slice(1), descending: true } : { key: value, descending: false };
}

export function formatSort(key, descending) {
  return key ? (descending ? "-" : "") + key : null;
}

/* Przełącza filtr (wymiar + wartość): zwraca nowe filtry; pusty wymiar znika. */
export function toggleFilter(filters, dimension, item) {
  const next = {};
  for (const key of Object.keys(filters || {})) next[key] = filters[key].slice();
  const values = next[dimension] || [];
  const at = values.indexOf(item);
  if (at >= 0) values.splice(at, 1); else values.push(item);
  if (values.length) next[dimension] = values; else delete next[dimension];
  return next;
}

export function hasActiveFilters(state) {
  return state.q.trim() !== "" || Object.keys(state.filters).length > 0;
}

/* ---------- Filtrowanie listy: szukanie w tekście elementu i filtry „wymiar → wartości” (wartości jednego wymiaru to „albo”, wymiary łączą się „i”) ----------
   config: { text (element → tekst do szukania), dimensions: [{ id, value (element → wartość tekstowa) }] }. */
export function filterItems(items, state, config, skipDimension) {
  const needle = state.q.trim().toLowerCase();
  return items.filter((item) => {
    if (needle && !String(config.text(item)).toLowerCase().includes(needle)) return false;
    return config.dimensions.every((dimension) => {
      const chosen = state.filters[dimension.id] || [];
      return dimension.id === skipDimension || !chosen.length || chosen.includes(String(dimension.value(item)));
    });
  });
}

/* Liczby elementów przy opcjach jednego wymiaru z uwzględnieniem szukania i pozostałych wymiarów (nie własnego), żeby chip pokazywał, ile zostanie po jego wybraniu. */
export function optionCounts(items, state, config, dimensionId) {
  const dimension = config.dimensions.find((candidate) => candidate.id === dimensionId);
  const counts = {};
  for (const item of filterItems(items, state, config, dimensionId)) {
    const value = String(dimension.value(item));
    counts[value] = (counts[value] || 0) + 1;
  }
  return counts;
}

/* Ile elementów pokazać po „Pokaż kolejne”: bieżąca liczba powiększona o krok, nie więcej niż wszystkich; zaczyna od kroku. */
export function nextShown(current, step, total) {
  return Math.min(total, Math.max(current || 0, step) + (current ? step : 0));
}
