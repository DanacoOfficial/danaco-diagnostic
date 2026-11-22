// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { h } from "../../common/dom-tree.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { zmienParametryAdresu } from "../../common/routes.js";
import { LABELS, MESSAGES, STATE_LABELS } from "../../common/labels.js";
import { hasActiveFilters, listStateParams, parseListState, toggleFilter } from "../../common/list-state.js";
import { TILE_STATE_ORDER, countStates, groupCalmText, layoutGroups, repairable, selectedTiles, stateSummary, toggleGroupSelection, toggleSelected } from "../../common/tile-group-model.js";
import { plakietka } from "../badge/badge.js";
import { confirmAction } from "../confirm/confirm.js";

/* ---------- Kafelki pogrupowane (np. „Co sprawdzić na serwerze”): grupy z licznikiem stanów, problemy na wierzchu ----------
   `tileGroup({ key, tiles, groups, repair })`: tiles = [{ id, title, state, fact, href, group, changedAt, repair }], groups = [{ id, label }]. Kolejność w grupie i widoczność wynikają z modelu
   (`common/tile-group-model.js`): reakcja → uwaga → informacja → w normie → bez oceny; „w normie” chowa „Pokaż jeszcze N w normie” (`?more=`). Szukanie (`?q=`), chipy stanu (`?f=stan.krytyczne`),
   sortowanie (`?sort=`) i przełącznik „Kafelki / Lista” (`?view=`) trzymają stan w adresie. Kafelek z naprawą ma pole wyboru; pasek „Zaznaczone: N · Napraw zaznaczone” otwiera jedno okno `confirm`.
   `repair`: { verb, title (liczba → tytuł okna), risk, reversible, onRepair(kafelki) }. */
const TILE_DEFAULTS = { sort: "state", view: "tiles" };
const TILE_URL_KEYS = ["q", "f", "sort", "view", "more"];
const TILE_SELECTION = new Map();
const TILE_EPOCH = new Map();

function tileState() {
  return parseListState(app.trasa ? app.trasa.parametry : {}, TILE_DEFAULTS);
}

function tileUpdate(change) {
  const next = Object.assign({}, tileState(), change);
  const params = listStateParams(next, TILE_DEFAULTS);
  const patch = {};
  for (const name of TILE_URL_KEYS) patch[name] = params[name];
  zmienParametryAdresu(patch);
  odswiezWidok();
}

function tileSelection(key) {
  return TILE_SELECTION.get(key) || new Set();
}

function tileSetSelection(key, selected) {
  TILE_SELECTION.set(key, selected);
  odswiezWidok();
}

function tileCard(tile, options, selected) {
  const selectable = !!tile.repair;
  return h("li", { klasa: "tile-group-tile", klucz: "kafelek|" + tile.id, "data-tile": tile.id, "data-state": tile.state, "data-zaznaczony": selected.has(tile.id) ? "true" : null },
    selectable ? h("input", {
      type: "checkbox", klasa: "tile-group-check", klucz: "zaznacz", etykieta: LABELS.select + ": " + tile.title, "data-akcja": "tile-select", checked: selected.has(tile.id) ? "" : null,
      onchange: () => tileSetSelection(options.key, toggleSelected(tileSelection(options.key), tile.id)),
    }) : null,
    h("a", { klasa: "tile-group-link", href: tile.href, klucz: "link" },
      h("span", { klasa: "tile-group-badge" }, plakietka(tile.state, STATE_LABELS[tile.state] || STATE_LABELS.neutralna)),
      h("span", { klasa: "tile-group-title" }, tile.title), h("span", { klasa: "tile-group-fact" }, tile.fact || "")));
}

function tileGroupSection(group, options, state, selected) {
  const summary = stateSummary(group.counts);
  const selectableIds = repairable(group.tiles).map((tile) => tile.id);
  const allSelected = selectableIds.length > 0 && selectableIds.every((id) => selected.has(id));
  const headingId = "tile-group-" + options.key + "-" + group.id;
  return h("section", { klasa: "tile-group-section", klucz: "grupa|" + group.id, "data-group": group.id, "aria-labelledby": headingId },
    h("div", { klasa: "tile-group-header", klucz: "naglowek" },
      h("h3", { klasa: "tile-group-heading", id: headingId }, group.label),
      h("ul", { klasa: "tile-group-summary", klucz: "podsumowanie", "aria-label": "Stany w grupie" }, summary.map((s) => h("li", { klucz: "stan|" + s.state }, plakietka(s.state, MESSAGES.stateCount(s.label, s.count))))),
      selectableIds.length ? h("label", { klasa: "tile-group-select-all", klucz: "wszystkie" },
        h("input", { type: "checkbox", "data-akcja": "group-select", checked: allSelected ? "" : null, onchange: () => tileSetSelection(options.key, toggleGroupSelection(tileSelection(options.key), group)) }),
        h("span", null, "Zaznacz grupę")) : null),
    group.tiles.length
      ? h("ul", { klasa: "tile-group-tiles", klucz: "kafelki", "data-view": state.view }, group.tiles.map((tile) => tileCard(tile, options, selected)))
      : h("p", { klasa: "tile-group-empty", klucz: "pusta" }, hasActiveFilters(state) ? MESSAGES.noMatches : groupCalmText(group.counts).text),
    group.hidden > 0 || group.expanded ? h("button", {
      type: "button", klasa: "button button-obrys button-maly tile-group-more", klucz: "wiecej", "data-akcja": "tile-more", "aria-expanded": group.expanded ? "true" : "false",
      onclick: () => {
        const current = Array.isArray(state.more) ? state.more : [];
        tileUpdate({ more: group.expanded ? current.filter((id) => id !== group.id) : current.concat(group.id) });
      },
    }, group.expanded ? MESSAGES.hideMore : MESSAGES.showMore(group.hidden)) : null);
}

function tileToolbar(options, state, shown, total) {
  const counts = countStates(options.tiles);
  const epoch = TILE_EPOCH.get(options.key) || 0;
  const sorts = [["state", LABELS.sortState], ["name", LABELS.sortName]].concat(options.tiles.some((tile) => tile.changedAt) ? [["changed", LABELS.sortChanged]] : []);
  const chips = TILE_STATE_ORDER.filter((id) => counts[id] > 0).map((id) => h("button", {
    type: "button", klasa: "tile-group-chip", klucz: "chip|" + id, "data-filter": id, "aria-pressed": (state.filters.stan || []).includes(id) ? "true" : "false",
    onclick: () => tileUpdate({ filters: toggleFilter(state.filters, "stan", id) }),
  }, MESSAGES.stateCount(STATE_LABELS[id], counts[id])));
  return h("div", { klasa: "tile-group-toolbar", klucz: "pasek", rola: "search", "aria-label": options.label || "Filtry kafelków" },
    h("label", { klasa: "tile-group-search", klucz: "szukaj|" + epoch },
      h("span", { klasa: "tylko-czytnik" }, LABELS.search),
      h("input", { type: "search", klasa: "tile-group-search-input", placeholder: LABELS.search + "…", wartosc: state.q, autocomplete: "off", "data-akcja": "tile-search", oninput: (e) => tileUpdate({ q: e.target.value }) })),
    h("div", { klasa: "tile-group-chips", klucz: "chipy", rola: "group", "aria-label": "Filtr stanu" }, chips),
    h("label", { klasa: "tile-group-sort", klucz: "sortuj" }, h("span", null, LABELS.sortBy),
      h("select", { klasa: "tile-group-sort-select", "data-akcja": "tile-sort", onchange: (e) => tileUpdate({ sort: e.target.value }) },
        sorts.map(([id, label]) => h("option", { value: id, selected: state.sort === id ? "" : null, klucz: "sort|" + id }, label)))),
    h("div", { klasa: "tile-group-view", klucz: "widok", rola: "group", "aria-label": LABELS.view },
      [["tiles", LABELS.tiles], ["list", LABELS.list]].map(([id, label]) => h("button", { type: "button", klasa: "tile-group-view-button", klucz: "widok|" + id, "data-view": id, "aria-pressed": state.view === id ? "true" : "false",
        onclick: () => tileUpdate({ view: id }) }, label))),
    hasActiveFilters(state) || state.sort !== TILE_DEFAULTS.sort ? h("button", { type: "button", klasa: "tile-group-clear", klucz: "wyczysc", "data-akcja": "tile-clear",
      onclick: () => { TILE_EPOCH.set(options.key, epoch + 1); tileUpdate({ q: "", filters: {}, sort: TILE_DEFAULTS.sort, more: [] }); } }, LABELS.clear) : null,
    h("p", { klasa: "tile-group-count", klucz: "licznik", rola: "status", "data-licznik": shown + "/" + total }, MESSAGES.countOf(shown, total)));
}

function tileSelectionBar(options, selected, tiles) {
  const chosen = selectedTiles(tiles, selected);
  if (!chosen.length || !options.repair) return null;
  const repair = options.repair;
  return h("div", { klasa: "tile-group-selection", klucz: "zaznaczenie", rola: "group", "aria-label": "Zaznaczone kafelki", "data-zaznaczone": String(chosen.length) },
    h("p", { klasa: "tile-group-selection-count", rola: "status" }, MESSAGES.selectedCount(chosen.length)),
    h("div", { klasa: "tile-group-selection-buttons" },
      h("button", { type: "button", klasa: "button button-obrys", "data-akcja": "tile-clear-selection", onclick: () => tileSetSelection(options.key, new Set()) }, LABELS.clearSelection),
      h("button", { type: "button", klasa: "button", "data-akcja": "tile-repair", onclick: () => {
        confirmAction({
          verb: repair.verb || "Napraw", title: repair.title ? repair.title(chosen.length) : "Naprawić zaznaczone?", target: MESSAGES.selectedCount(chosen.length),
          risk: repair.risk || { level: "srednie", reason: "Naprawy wykonają się jedna po drugiej." }, reversible: repair.reversible || { value: "partly" },
          facts: [["Elementy", chosen.map((tile) => tile.title).join(", ")]], onConfirm: () => repair.onRepair(chosen),
        }).then((done) => { if (done) tileSetSelection(options.key, new Set()); });
      } }, LABELS.repairSelected)));
}

export function tileGroup(options) {
  const state = tileState();
  const selected = tileSelection(options.key);
  const groups = layoutGroups(options.groups, options.tiles, state);
  const matching = groups.reduce((sum, group) => sum + Object.values(group.counts).reduce((a, b) => a + b, 0), 0);
  return h("div", { klasa: "tile-group", klucz: "kafelki|" + options.key, "data-tile-group": options.key, "data-view": state.view },
    tileToolbar(options, state, matching, options.tiles.length), groups.map((group) => tileGroupSection(group, options, state, selected)), tileSelectionBar(options, selected, options.tiles));
}
