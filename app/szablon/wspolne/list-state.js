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
