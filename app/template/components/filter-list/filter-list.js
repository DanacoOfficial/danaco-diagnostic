// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { h } from "../../common/dom-tree.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { zmienParametryAdresu } from "../../common/routes.js";
import { LABELS, MESSAGES } from "../../common/labels.js";
import { filterItems, hasActiveFilters, listStateParams, nextShown, optionCounts, parseListState, serializeFilters, toggleFilter } from "../../common/list-state.js";

/* ---------- Lista z filtrami: szukaj + chipy filtrów + „Wyczyść”, licznik „N z M”, stan w adresie, „Pokaż kolejne” ----------
   `filterList({ key, items, text, dimensions, step, render, emptyText })`: items — wszystkie elementy; text (element → tekst do szukania); dimensions — [{ id, label, options: [{ value, label }], value (element → wartość) }];
   render (widoczne elementy, informacje) → węzeł listy (np. `dataTable` albo kafelki); step — liczba elementów na „Pokaż kolejne” (domyślnie 10).
   Szukanie (`?q=`) i filtry (`?f=wymiar.wartość`) trzymają stan w adresie; wartości jednego wymiaru to „albo”, wymiary łączą się „i”; chip pokazuje, ile elementów zostanie po jego wybraniu.
   Zmiana filtra wraca do pierwszej porcji; „Pokaż kolejne” dokłada kolejne `step` elementów. Zaznaczanie zbiorcze i okno potwierdzenia dają `data-table` (`bulk`) i `confirm`. */
const FILTER_SHOWN = new Map();
const FILTER_EPOCH = new Map();
const FILTER_URL_KEYS = ["q", "f"];

function filterState() {
  return parseListState(app.trasa ? app.trasa.parametry : {}, {});
}

function filterUpdate(key, change) {
  const next = Object.assign({}, filterState(), change);
  const params = listStateParams(next, {});
  const patch = {};
  for (const name of FILTER_URL_KEYS) patch[name] = name === "f" ? serializeFilters(next.filters) : params[name];
  FILTER_SHOWN.delete(key);
  zmienParametryAdresu(patch);
  odswiezWidok();
}

export function filterList(options) {
  const state = filterState();
  const config = { text: options.text, dimensions: options.dimensions };
  const matched = filterItems(options.items, state, config);
  const step = options.step || 10;
  const shown = Math.min(matched.length, FILTER_SHOWN.get(options.key) || step);
  const visible = matched.slice(0, shown);
  const epoch = FILTER_EPOCH.get(options.key) || 0;
  const chips = options.dimensions.map((dimension) => {
    const counts = optionCounts(options.items, state, config, dimension.id);
    return h("div", { klasa: "filter-list-chips", klucz: "wymiar|" + dimension.id, rola: "group", "aria-label": dimension.label, "data-wymiar": dimension.id },
      h("span", { klasa: "filter-list-chips-label" }, dimension.label),
      dimension.options.map((option) => h("button", {
        type: "button", klasa: "filter-list-chip", klucz: "chip|" + option.value, "data-filter": dimension.id + "." + option.value, "aria-pressed": (state.filters[dimension.id] || []).includes(option.value) ? "true" : "false",
        onclick: () => filterUpdate(options.key, { filters: toggleFilter(state.filters, dimension.id, option.value) }),
      }, option.label + " (" + (counts[option.value] || 0) + ")")));
  });
  const toolbar = h("div", { klasa: "filter-list-toolbar", klucz: "pasek", rola: "search", "aria-label": options.label || "Filtry listy" },
    h("label", { klasa: "filter-list-search", klucz: "szukaj|" + epoch },
      h("span", { klasa: "tylko-czytnik" }, LABELS.search),
      h("input", { type: "search", klasa: "filter-list-search-input", placeholder: LABELS.search + "…", wartosc: state.q, autocomplete: "off", "data-akcja": "list-search", oninput: (e) => filterUpdate(options.key, { q: e.target.value }) })),
    chips,
    hasActiveFilters(state) ? h("button", { type: "button", klasa: "filter-list-clear", klucz: "wyczysc", "data-akcja": "list-clear",
      onclick: () => { FILTER_EPOCH.set(options.key, epoch + 1); filterUpdate(options.key, { q: "", filters: {} }); } }, LABELS.clear) : null,
    h("p", { klasa: "filter-list-count", klucz: "licznik", rola: "status", "data-licznik": matched.length + "/" + options.items.length }, MESSAGES.countOf(matched.length, options.items.length)));
  const footer = matched.length > shown
    ? h("div", { klasa: "filter-list-more", klucz: "wiecej" },
      h("p", { klasa: "filter-list-shown", rola: "status" }, "Widoczne " + shown + " z " + matched.length),
      h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "list-more", onclick: () => { FILTER_SHOWN.set(options.key, nextShown(shown, step, matched.length)); odswiezWidok(); } },
        "Pokaż kolejne " + Math.min(step, matched.length - shown)))
    : null;
  const empty = matched.length === 0
    ? h("p", { klasa: "filter-list-empty", klucz: "pusta" }, hasActiveFilters(state) ? MESSAGES.noMatches : (options.emptyText || "Brak pozycji."),
      hasActiveFilters(state) ? h("button", { type: "button", klasa: "arrow-link", "data-akcja": "list-clear", onclick: () => { FILTER_EPOCH.set(options.key, epoch + 1); filterUpdate(options.key, { q: "", filters: {} }); } }, "Wyczyść filtr") : null)
    : null;
  return h("div", { klasa: "filter-list", klucz: "lista|" + options.key, "data-filter-list": options.key }, toolbar, empty || options.render(visible, { matched: matched.length, total: options.items.length, shown }), footer);
}
