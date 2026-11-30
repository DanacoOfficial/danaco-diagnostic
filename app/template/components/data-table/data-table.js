// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { h, ikona } from "../../common/dom-tree.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { zmienParametryAdresu } from "../../common/routes.js";
import { LABELS, MESSAGES } from "../../common/labels.js";
import { formatSort, parseListState, parseSort } from "../../common/list-state.js";
import { ariaSortValue, expandedRowId, moveRowFocus, nextSort, selectedRows, selectionState, sortRows, toggleAllRows, toggleRowSelection } from "../../common/data-table-model.js";
import { bindResource, createResource } from "../../common/resource-model.js";
import { resourceView } from "../resource-state/resource-state.js";
import { actionMenu } from "../action-menu/action-menu.js";
import { powiadom } from "../notification/notification.js";
import { DATA_TABLE_WIDE_MIN, dataTableActionsLayout, dataTableBlockedState, dataTableCellTitle, dataTableEmptyColumns, dataTableFormatOpenGroups, dataTableGroupColumnHidden, dataTableGroupIsOpen, dataTableGroupRows, dataTableMenuItems, dataTableParseOpenGroups, dataTableRowClickAllowed, dataTableRowClickRuns, dataTableToggleGroup, dataTableVisibleRows, dataTableWorstState } from "./data-table-logic.js";

/* ---------- Tabela danych: kolumny z priorytetem, karty na wąskim ekranie, sortowanie, zaznaczanie, wiersz rozwijany, kolumna „Działania”, grupowanie ----------
   `dataTable(options)`; opcje: key, label (nazwa dla czytnika), columns ([{ id, label, priority 1–4, sortable, value, render, main, numeric, technical (alias nowrap), title, keepEmpty }]), rows ([{ id, … }]),
   defaultSort („kolumna” albo „-kolumna”), rowLabel (wiersz → nazwa dla czytnika), select (kolumna pól wyboru + pole w nagłówku), bulk (zaznaczone wiersze → przyciski paska zbiorczego; pasek jest tylko przy ≥ 1 zaznaczonym),
   actions (wiersz → { main: { label, icon, onclick | href, attrs }, more: [pozycje menu] }), actionsMode („auto” — domyślnie — „button” albo „menu”), rowState (wiersz → „busy” | „error” | null),
   expand ({ what, height, load (wiersz → obietnica danych), render (wiersz, dane → węzły) }), hideEmptyColumns (false wyłącza ukrywanie kolumn z samymi „—”), emptyText,
   groupBy (funkcja klucza wiersza albo { key (wiersz → klucz), label (klucz, wiersze → tekst), state (wiersz → stan), stateLabel (stan, wiersze → tekst), actions (klucz, wiersze → { main, more }), minSize (domyślnie 2; 1 = także pojedyncze wiersze w grupie),
   column (identyfikator kolumny, po której grupujemy — ukrywana, gdy każdy wiersz jest w grupie), defaultOpen (grupy domyślnie rozwinięte; wtedy `?grp=` wymienia zwinięte) }). Jeden nagłówek kolumn dla całej tabeli, grupy to wiersze-separatory.
   Kolumna działań: od 1600 px button z napisem + menu „⋯” z resztą, poniżej jedno menu „⋯” (pierwsza pozycja = akcja główna; pozycje z `danger` i niszcząca akcja główna — na końcu, w kolorze „niebezpieczny”).
   Kliknięcie wiersza poza kontrolkami wykonuje akcję główną tylko wtedy, gdy ma `rowClick: true` i nie jest niszcząca (`danger: true` albo etykieta usuwania); bez `rowClick` nic nie robi, a Enter na wierszu niczego nie wykonuje.
   Stan w adresie: `?sort=` (z „-” malejąco), `?row=` (rozwinięty wiersz) i `?grp=` (rozwinięte albo, przy `defaultOpen`, zwinięte grupy). Wiersz rozwija Enter na przycisku albo →, zwija ←; ↑ ↓ j k Home End przechodzą między wierszami, `x` zaznacza.
   Szczegół ładuje się przy pierwszym rozwinięciu (stany: wczytywanie, błąd z „Spróbuj ponownie”, dane). Kolumny p3 i p4 znikają na węższych ekranach (zapytania kontenera), poniżej 560 px wiersz jest kartą. */
const TABLE_SELECTION = new Map();
const TABLE_DETAILS = new Map();
const TABLE_MEDIA = { query: null };
const TABLE_STATE_LABELS = { critical: "Krytyczny", warning: "Wymaga uwagi", info: "Informacja", unknown: "Nieznany", ok: "W normie", neutral: "Bez oceny" };
const TABLE_STATE_CLASS = { critical: "plakietka-krytyczne", warning: "plakietka-uwaga", info: "plakietka-info", unknown: "plakietka-neutralna", ok: "plakietka-ok", neutral: "plakietka-neutralna" };

/* Stan pośredni pól zaznaczania (część wierszy zaznaczona): właściwość `indeterminate` nie jest atrybutem, więc uzgadnianie rendering jej nie przenosi; ustawia ją ta funkcja po narysowaniu. */
function tableSyncIndeterminate() {
  requestAnimationFrame(() => {
    for (const box of document.querySelectorAll(".data-table input.data-table-check")) box.indeterminate = box.hasAttribute("data-posredni");
  });
}

function tableParams() {
  return app.trasa ? app.trasa.parametry : {};
}

function tableSetParams(patch) {
  zmienParametryAdresu(patch);
  odswiezWidok();
}

function tableSelected(key) {
  return TABLE_SELECTION.get(key) || new Set();
}

function tableSelect(key, selected) {
  TABLE_SELECTION.set(key, selected);
  odswiezWidok();
}

function tableDetail(options, row) {
  const id = options.key + "|" + row.id;
  if (!TABLE_DETAILS.has(id)) {
    const resource = bindResource(createResource({ source: "manual" }), () => options.expand.load(row), { onChange: () => odswiezWidok() });
    TABLE_DETAILS.set(id, resource);
    resource.reload();
  }
  return TABLE_DETAILS.get(id);
}

/* Układ kolumny działań zależny od szerokości okna; zmiana szerokości przez próg 1600 px odświeża widok. */
function tableLayout(options) {
  if (!TABLE_MEDIA.query && typeof matchMedia === "function") {
    TABLE_MEDIA.query = matchMedia("(min-width: " + DATA_TABLE_WIDE_MIN + "px)");
    TABLE_MEDIA.query.addEventListener("change", () => odswiezWidok());
  }
  return dataTableActionsLayout(TABLE_MEDIA.query && TABLE_MEDIA.query.matches ? DATA_TABLE_WIDE_MIN : 0, options.actionsMode);
}

function tableGroupConfig(options) {
  if (!options.groupBy) return null;
  return typeof options.groupBy === "function" ? { key: options.groupBy } : options.groupBy;
}

function tableCellContent(column, row) {
  return column.render ? column.render(row) : (column.value ? column.value(row) : "");
}

function tableHead(options, columns, state, rows, selected) {
  const sort = parseSort(state.sort);
  const cells = [];
  if (options.select) {
    const mode = selectionState(selected, rows);
    const box = h("input", { type: "checkbox", klasa: "data-table-check", "data-akcja": "table-select-all", etykieta: "Zaznacz wszystkie wiersze", checked: mode === "all" ? "" : null,
      onchange: () => tableSelect(options.key, toggleAllRows(selected, rows)) });
    if (mode === "some") box.setAttribute("data-posredni", "true");
    cells.push(h("th", { scope: "col", klasa: "data-table-cell-select", klucz: "zaznacz" }, box));
  }
  for (const column of columns) {
    const label = column.sortable
      ? h("button", { type: "button", klasa: "data-table-sort", "data-akcja": "table-sort", "data-kolumna": column.id, onclick: () => {
        const next = nextSort(sort.key ? sort : { key: null, descending: false }, column.id);
        tableSetParams({ sort: formatSort(next.key, next.descending) });
      } }, column.label, h("span", { klasa: "data-table-sort-mark", "aria-hidden": "true" }))
      : column.label;
    cells.push(h("th", { scope: "col", klasa: ["data-table-p" + (column.priority || 1), column.numeric && "data-table-numeric", (column.technical || column.nowrap) && "data-table-technical"], klucz: "kolumna|" + column.id, "aria-sort": column.sortable ? ariaSortValue(column.id, sort) : null }, label));
  }
  if (options.actions) cells.push(h("th", { scope: "col", klasa: "data-table-cell-actions", klucz: "dzialania" }, "Działania"));
  return h("thead", null, h("tr", null, cells));
}

/* Przejście akcji głównej: odnośnik (w nowej karcie przy target=_blank) albo funkcja. */
function tableRunMain(main, call) {
  if (!main || dataTableBlockedState(main).blocked) return;
  if (main.href) {
    if (main.attrs && main.attrs.target === "_blank") window.open(main.href, "_blank", "noopener");
    else if (String(main.href).startsWith("#")) location.hash = main.href.slice(1);
    else location.assign(main.href);
    return;
  }
  if (main.onclick) call();
}

/* Komórka „Działania”: od 1600 px button główny + menu z resztą, poniżej jedno menu „⋯” z akcją główną na pierwszym miejscu. `call` wywołuje onclick głównej z właściwymi argumentami. */
function tableActionsCell(options, actions, label, menuKey, call) {
  const layout = tableLayout(options);
  const main = actions.main || null;
  const attrs = (main && main.attrs) || {};
  const { blocked, reason } = dataTableBlockedState(main);
  const reasonId = "tabela-powod-" + menuKey.replace(/[^A-Za-z0-9_-]/g, "_") + "-" + Array.from(menuKey).reduce((sum, char) => (sum * 31 + char.charCodeAt(0)) >>> 0, 7).toString(36);
  const menuMain = main && layout === "menu" ? {
    id: attrs["data-akcja"] || "table-action", label: main.label, opis: main.opis || null, href: main.href || null, disabled: blocked, reason, danger: main.danger === true,
    onclick: () => {
      const toggle = document.querySelector('[data-klucz="menu|' + CSS.escape(menuKey) + '"] .action-menu-toggle');
      if (toggle) toggle.focus();
      call();
    },
  } : null;
  const menu = actionMenu({ label: LABELS.more + ": " + label, items: dataTableMenuItems(menuMain, actions.more, layout), key: menuKey, compact: true });
  if (menu && menuMain) {
    const item = menu.querySelector('[role="menuitem"][data-akcja="' + CSS.escape(menuMain.id) + '"]');
    item.setAttribute("aria-label", main.label + ": " + label);
    if (reason) { item.setAttribute("title", reason); item.setAttribute("aria-describedby", reasonId); }
    for (const name of Object.keys(attrs)) {
      if (name === "data-panel-opener") menu.querySelector(".action-menu-toggle").setAttribute(name, attrs[name]);
      else if (name !== "aria-pressed" && name !== "data-akcja" && attrs[name] !== null && attrs[name] !== undefined && attrs[name] !== false) item.setAttribute(name, attrs[name] === true ? "" : String(attrs[name]));
    }
  }
  // Zablokowana akcja główna: button (nie odnośnik) z aria-disabled, powodem w `title` i `aria-describedby`; kliknięcie pokazuje powód zamiast wykonać akcję.
  const link = main && !blocked && main.href;
  const button = main && layout === "button"
    ? h(link ? "a" : "button", Object.assign({ klasa: "button button-obrys button-maly data-table-action", "data-akcja": "table-action", etykieta: main.label + ": " + label, opis: main.opis || null, klucz: "glowna" }, attrs,
      blocked ? { "aria-disabled": "true", title: reason, "aria-describedby": reason ? reasonId : null } : {},
      link ? { href: main.href } : { type: "button", onclick: blocked ? () => powiadom(reason || "Ta czynność jest teraz niedostępna.", "info") : call }), main.icon ? ikona(main.icon) : null, h("span", { klasa: "data-table-action-label" }, main.label))
    : null;
  const reasonNode = reason && (button || menuMain) ? h("span", { klasa: "data-table-reason", id: reasonId }, reason) : null;
  return h("td", { klasa: "data-table-cell-actions", "data-etykieta": "Działania", klucz: "dzialania" }, h("div", { klasa: "data-table-actions" }, button, menu, reasonNode));
}

function tableRow(options, columns, cells, row, expanded, selected, rowLabel, grouped) {
  const out = [];
  const state = options.rowState ? options.rowState(row) : null;
  const rowKey = "wiersz|" + row.id;
  const actions = options.actions ? (options.actions(row) || {}) : null;
  if (options.select) {
    out.push(h("td", { klasa: "data-table-cell-select", klucz: "zaznacz" },
      h("input", { type: "checkbox", klasa: "data-table-check", "data-akcja": "table-select", etykieta: LABELS.select + ": " + rowLabel, checked: selected.has(row.id) ? "" : null, onchange: () => tableSelect(options.key, toggleRowSelection(selected, row.id)) })));
  }
  columns.forEach((column, index) => {
    const content = cells[index];
    const technical = column.technical || column.nowrap;
    const toggle = options.expand && column === options.columns[0] ? h("button", {
      type: "button", klasa: "data-table-toggle", "data-akcja": "table-toggle", "aria-expanded": expanded ? "true" : "false", "aria-controls": "tabela-" + options.key + "-" + row.id + "-szczegoly", etykieta: (expanded ? "Zwiń: " : "Rozwiń: ") + rowLabel,
      onclick: () => tableSetParams({ row: expanded ? null : row.id }),
    }, ikona("szewron", "data-table-chevron")) : null;
    const title = technical || column.title ? dataTableCellTitle(content, column.title ? column.title(row) : null) : null;
    const value = h("span", { klasa: "data-table-value", title: title || null }, content);
    out.push(h("td", { klasa: ["data-table-p" + (column.priority || 1), column.main && "data-table-main", column.numeric && "data-table-numeric", technical && "data-table-technical", toggle && "data-table-has-toggle"], "data-etykieta": column.label, klucz: "komorka|" + column.id },
      toggle ? h("div", { klasa: "data-table-cell-flex" }, toggle, value) : value));
  });
  const main = actions ? actions.main : null;
  if (actions) out.push(tableActionsCell(options, actions, rowLabel, "wiersz-" + options.key + "-" + row.id, () => main.onclick(row)));
  const selection = () => (typeof getSelection === "function" ? getSelection().toString() : "");
  const clickable = dataTableRowClickAllowed(main);
  return h("tr", { klasa: ["data-table-row", grouped && "data-table-grouped"], klucz: rowKey, "data-row": row.id, "data-row-state": state, "data-zaznaczony": selected.has(row.id) ? "true" : null, "data-rozwiniety": expanded ? "true" : null,
    "data-klik": clickable ? "true" : null, "aria-busy": state === "busy" ? "true" : null,
    onclick: clickable ? (event) => { if (!event.defaultPrevented && dataTableRowClickRuns(event.target, selection(), event)) tableRunMain(main, () => main.onclick(row)); } : null }, out);
}

/* Wiersz grupy: pole zaznaczania całej grupy, przełącznik rozwijania, nazwa, liczba, najgorszy stan i działania na grupie. */
function tableGroupRow(options, config, entry, open, selected, columnCount) {
  const rows = entry.rows;
  const label = config.label ? config.label(entry.key, rows) : entry.key;
  const states = rows.map((row) => (config.state ? config.state(row) : (options.rowState && options.rowState(row) === "error" ? "critical" : null)));
  const worst = dataTableWorstState(states);
  const stateText = worst ? (config.stateLabel ? config.stateLabel(worst, rows) : TABLE_STATE_LABELS[worst]) : null;
  const mode = selectionState(selected, rows);
  const cells = [];
  const toggleParam = () => tableSetParams({ grp: dataTableFormatOpenGroups(dataTableToggleGroup(dataTableParseOpenGroups(tableParams().grp), entry.key)) });
  if (options.select) {
    const box = h("input", { type: "checkbox", klasa: "data-table-check", "data-akcja": "table-group-select", etykieta: "Zaznacz grupę: " + label, checked: mode === "all" ? "" : null, onchange: () => tableSelect(options.key, toggleAllRows(selected, rows)) });
    if (mode === "some") box.setAttribute("data-posredni", "true");
    cells.push(h("td", { klasa: "data-table-cell-select", klucz: "zaznacz" }, box));
  }
  const span = columnCount - (options.select ? 1 : 0) - (options.actions ? 1 : 0);
  cells.push(h("td", { colspan: String(Math.max(1, span)), klasa: "data-table-group-cell", klucz: "grupa" },
    h("div", { klasa: "data-table-cell-flex" },
      h("button", { type: "button", klasa: "data-table-toggle data-table-group-toggle", "data-akcja": "table-group-toggle", "aria-expanded": open ? "true" : "false", etykieta: (open ? "Zwiń grupę: " : "Rozwiń grupę: ") + label + " (" + rows.length + ")", onclick: toggleParam },
        ikona("szewron", "data-table-chevron")),
      h("span", { klasa: "data-table-value data-table-group-label" }, label),
      h("span", { klasa: "data-table-group-count", "data-akcja": "table-group-count" }, String(rows.length)),
      stateText ? h("span", { klasa: ["plakietka", TABLE_STATE_CLASS[worst]], "data-akcja": "table-group-state", "data-stan": worst }, stateText) : null)));
  if (options.actions) {
    const actions = config.actions ? (config.actions(entry.key, rows) || {}) : {};
    cells.push(tableActionsCell(options, actions, label, "grupa-" + options.key + "-" + entry.key, () => actions.main.onclick(rows, entry.key)));
  }
  return h("tr", { klasa: "data-table-group-row", klucz: "grupa|" + entry.key, "data-group": entry.key, "data-grupa-otwarta": open ? "true" : "false", "data-zaznaczony": mode === "all" ? "true" : null,
    onclick: (event) => { if (!event.defaultPrevented && dataTableRowClickRuns(event.target, typeof getSelection === "function" ? getSelection().toString() : "", event)) toggleParam(); } }, cells);
}

function tableDetailRow(options, row, columnCount, rowLabel) {
  const resource = tableDetail(options, row);
  const view = resourceView(resource, { key: "szczegol-" + row.id, what: options.expand.what || "szczegóły", height: options.expand.height || 120, render: (data) => options.expand.render(row, data) });
  return h("tr", { klasa: "data-table-detail", klucz: "szczegoly|" + row.id, "data-detail": row.id },
    h("td", { colspan: String(columnCount) }, h("div", { id: "tabela-" + options.key + "-" + row.id + "-szczegoly", klasa: "data-table-detail-body", rola: "region", etykieta: "Szczegóły: " + rowLabel }, view)));
}

function tableKeydown(options, rows, event) {
  const group = event.target.closest ? event.target.closest(".data-table-group-toggle") : null;
  if (group && !event.ctrlKey && !event.metaKey && !event.altKey && (event.key === "ArrowRight" || event.key === "ArrowLeft")) {
    const open = group.getAttribute("aria-expanded") === "true";
    if ((event.key === "ArrowRight") !== open) { event.preventDefault(); group.click(); }
    return;
  }
  const toggle = event.target.closest ? event.target.closest(".data-table-toggle") : null;
  if (!toggle || event.ctrlKey || event.metaKey || event.altKey || group) return;
  const id = toggle.closest("tr").getAttribute("data-row");
  const open = toggle.getAttribute("aria-expanded") === "true";
  if (event.key === "ArrowRight") { event.preventDefault(); if (!open) tableSetParams({ row: id }); return; }
  if (event.key === "ArrowLeft") { event.preventDefault(); if (open) tableSetParams({ row: null }); return; }
  if (event.key === "x" && options.select) { event.preventDefault(); tableSelect(options.key, toggleRowSelection(tableSelected(options.key), id)); return; }
  const index = rows.findIndex((row) => row.id === id);
  const target = moveRowFocus(index, event.key, rows.length);
  if (target >= 0 && ["ArrowUp", "ArrowDown", "j", "k", "Home", "End"].includes(event.key)) {
    event.preventDefault();
    const next = toggle.closest("table").querySelector('[data-row="' + CSS.escape(rows[target].id) + '"] .data-table-toggle');
    if (next) next.focus();
  }
}

/* Pasek działań zbiorczych: jedyny wzorzec zaznaczania (pole w nagłówku + pasek); pojawia się dopiero po zaznaczeniu co najmniej jednego wiersza. */
function tableBulk(options, rows, selected) {
  const chosen = selectedRows(selected, rows);
  if (!chosen.length || !options.select) return null;
  return h("div", { klasa: "data-table-bulk", klucz: "zbiorcze", rola: "group", "aria-label": "Działania na zaznaczonych", "data-zaznaczone": String(chosen.length) },
    h("p", { klasa: "data-table-bulk-count", rola: "status" }, MESSAGES.selectedCount(chosen.length)),
    h("div", { klasa: "data-table-bulk-buttons" }, options.bulk ? options.bulk(chosen) : null,
      h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "table-clear-selection", onclick: () => tableSelect(options.key, new Set()) }, LABELS.clearSelection)));
}

export function dataTable(options) {
  const state = parseListState(tableParams(), { sort: options.defaultSort || null });
  const sort = parseSort(state.sort);
  const column = options.columns.find((candidate) => candidate.id === sort.key);
  const rows = column ? sortRows(options.rows, column, sort.descending) : options.rows;
  const selected = tableSelected(options.key);
  const open = options.expand ? expandedRowId(rows, state.row) : null;
  const cellsById = new Map(rows.map((row) => [row.id, options.columns.map((candidate) => tableCellContent(candidate, row))]));
  const config = tableGroupConfig(options);
  const entries = config ? dataTableGroupRows(rows, config.key, config.minSize) : rows.map((row) => ({ type: "row", row }));
  const hidden = dataTableEmptyColumns(options.columns, rows.map((row) => cellsById.get(row.id)), { enabled: options.hideEmptyColumns !== false, sortKey: sort.key });
  if (config && dataTableGroupColumnHidden(entries, config.column)) hidden.add(config.column);
  const columns = options.columns.filter((candidate) => !hidden.has(candidate.id));
  const shown = (cells) => cells.filter((cell, index) => !hidden.has(options.columns[index].id));
  const columnCount = columns.length + (options.select ? 1 : 0) + (options.actions ? 1 : 0);
  const defaultOpen = Boolean(config && config.defaultOpen);
  const openGroups = dataTableParseOpenGroups(tableParams().grp);
  const visible = dataTableVisibleRows(entries, openGroups, open, defaultOpen);
  const rowNodes = (row, grouped) => {
    const label = options.rowLabel ? options.rowLabel(row) : String(row.id);
    const items = [tableRow(options, columns, shown(cellsById.get(row.id)), row, open === row.id, selected, label, grouped)];
    if (open === row.id) items.push(tableDetailRow(options, row, columnCount, label));
    return items;
  };
  tableSyncIndeterminate();
  const body = rows.length ? entries.flatMap((entry) => {
    if (entry.type === "row") return rowNodes(entry.row, false);
    const isOpen = dataTableGroupIsOpen(entry, openGroups, open, defaultOpen);
    return [tableGroupRow(options, config, entry, isOpen, selected, columnCount)].concat(isOpen ? entry.rows.flatMap((row) => rowNodes(row, true)) : []);
  }) : [h("tr", { klucz: "pusty" }, h("td", { colspan: String(columnCount), klasa: "data-table-empty" }, options.emptyText || "Brak pozycji."))];
  return h("div", { klasa: "data-table", klucz: "tabela|" + options.key, "data-table": options.key, "data-sortowanie": state.sort || null },
    tableBulk(options, rows, selected),
    h("table", { klasa: "data-table-table", "aria-label": options.label || null }, tableHead(options, columns, state, rows, selected),
      h("tbody", { onkeydown: (event) => tableKeydown(options, visible, event) }, body)));
}
