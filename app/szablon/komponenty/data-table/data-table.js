import { app } from "../../wspolne/stale.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { zmienParametryAdresu } from "../../wspolne/trasy.js";
import { LABELS, MESSAGES } from "../../wspolne/labels.js";
import { formatSort, parseListState, parseSort } from "../../wspolne/list-state.js";
import { ariaSortValue, expandedRowId, moveRowFocus, nextSort, selectedRows, selectionState, sortRows, toggleAllRows, toggleRowSelection } from "../../wspolne/data-table-model.js";
import { bindResource, createResource } from "../../wspolne/resource-model.js";
import { resourceView } from "../resource-state/resource-state.js";
import { actionMenu } from "../action-menu/action-menu.js";

/* ---------- Tabela danych: kolumny z priorytetem, karty na wąskim ekranie, sortowanie, zaznaczanie, wiersz rozwijany, kolumna „Działania” ----------
   `dataTable(options)`; opcje: key, label (nazwa dla czytnika), columns ([{ id, label, priority 1–4, sortable, value, render, main, numeric }]), rows ([{ id, … }]), defaultSort („kolumna” albo „-kolumna”),
   rowLabel (wiersz → nazwa dla czytnika), select (kolumna pól wyboru), bulk (zaznaczone wiersze → przyciski paska zbiorczego), actions (wiersz → { main: { label, icon, onclick | href, attrs }, more: [pozycje menu] }),
   rowState (wiersz → „busy” | „error” | null), expand ({ what, height, load (wiersz → obietnica danych), render (wiersz, dane → węzły) }), emptyText.
   Stan w adresie: `?sort=` (z „-” malejąco) i `?row=` (rozwinięty wiersz). Wiersz rozwija Enter na przycisku albo →, zwija ←; ↑ ↓ j k Home End przechodzą między wierszami, `x` zaznacza.
   Szczegół ładuje się przy pierwszym rozwinięciu (stany: wczytywanie, błąd z „Spróbuj ponownie”, dane). Kolumny p3 i p4 znikają na węższych ekranach (zapytania kontenera), poniżej 560 px wiersz jest kartą. */
const TABLE_SELECTION = new Map();
const TABLE_DETAILS = new Map();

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

function tableHead(options, state, rows, selected) {
  const sort = parseSort(state.sort);
  const cells = [];
  if (options.select) {
    const mode = selectionState(selected, rows);
    cells.push(h("th", { scope: "col", klasa: "data-table-cell-select", klucz: "zaznacz" },
      h("input", { type: "checkbox", klasa: "data-table-check", "data-akcja": "table-select-all", etykieta: "Zaznacz wszystkie wiersze", checked: mode === "all" ? "" : null,
        onchange: () => tableSelect(options.key, toggleAllRows(selected, rows)) })));
  }
  for (const column of options.columns) {
    const label = column.sortable
      ? h("button", { type: "button", klasa: "data-table-sort", "data-akcja": "table-sort", "data-kolumna": column.id, onclick: () => {
        const next = nextSort(sort.key ? sort : { key: null, descending: false }, column.id);
        tableSetParams({ sort: formatSort(next.key, next.descending) });
      } }, column.label, h("span", { klasa: "data-table-sort-mark", "aria-hidden": "true" }))
      : column.label;
    cells.push(h("th", { scope: "col", klasa: ["data-table-p" + (column.priority || 1), column.numeric && "data-table-numeric"], klucz: "kolumna|" + column.id, "aria-sort": column.sortable ? ariaSortValue(column.id, sort) : null }, label));
  }
  if (options.actions) cells.push(h("th", { scope: "col", klasa: "data-table-cell-actions", klucz: "dzialania" }, "Działania"));
  return h("thead", null, h("tr", null, cells));
}

function tableRow(options, row, expanded, selected, rowLabel) {
  const cells = [];
  const state = options.rowState ? options.rowState(row) : null;
  const rowKey = "wiersz|" + row.id;
  if (options.select) {
    cells.push(h("td", { klasa: "data-table-cell-select", klucz: "zaznacz" },
      h("input", { type: "checkbox", klasa: "data-table-check", "data-akcja": "table-select", etykieta: LABELS.select + ": " + rowLabel, checked: selected.has(row.id) ? "" : null, onchange: () => tableSelect(options.key, toggleRowSelection(selected, row.id)) })));
  }
  options.columns.forEach((column, index) => {
    const content = column.render ? column.render(row) : (column.value ? column.value(row) : "");
    const toggle = options.expand && index === 0 ? h("button", {
      type: "button", klasa: "data-table-toggle", "data-akcja": "table-toggle", "aria-expanded": expanded ? "true" : "false", "aria-controls": "tabela-" + options.key + "-" + row.id + "-szczegoly", etykieta: (expanded ? "Zwiń: " : "Rozwiń: ") + rowLabel,
      onclick: () => tableSetParams({ row: expanded ? null : row.id }),
    }, ikona("szewron", "data-table-chevron")) : null;
    cells.push(h("td", { klasa: ["data-table-p" + (column.priority || 1), column.main && "data-table-main", column.numeric && "data-table-numeric"], "data-etykieta": column.label, klucz: "komorka|" + column.id },
      toggle, h("span", { klasa: "data-table-value" }, content)));
  });
  if (options.actions) {
    const actions = options.actions(row) || {};
    const main = actions.main;
    cells.push(h("td", { klasa: "data-table-cell-actions", "data-etykieta": "Działania", klucz: "dzialania" },
      h("div", { klasa: "data-table-actions" },
        main ? h(main.href ? "a" : "button", Object.assign({ klasa: "przycisk przycisk-obrys przycisk-maly data-table-action", "data-akcja": "table-action", etykieta: main.label + ": " + rowLabel, opis: main.opis || null, klucz: "glowna" }, main.attrs || {},
          main.href ? { href: main.href } : { type: "button", onclick: () => main.onclick(row) }), main.icon ? ikona(main.icon) : null, h("span", { klasa: "data-table-action-label" }, main.label)) : null,
        actions.more && actions.more.length ? actionMenu({ label: LABELS.more + ": " + rowLabel, items: actions.more, key: "wiersz-" + options.key + "-" + row.id, compact: true }) : null)));
  }
  return h("tr", { klasa: "data-table-row", klucz: rowKey, "data-row": row.id, "data-row-state": state, "data-zaznaczony": selected.has(row.id) ? "true" : null, "data-rozwiniety": expanded ? "true" : null,
    "aria-busy": state === "busy" ? "true" : null }, cells);
}

function tableDetailRow(options, row, columnCount, rowLabel) {
  const resource = tableDetail(options, row);
  const view = resourceView(resource, { key: "szczegol-" + row.id, what: options.expand.what || "szczegóły", height: options.expand.height || 120, render: (data) => options.expand.render(row, data) });
  return h("tr", { klasa: "data-table-detail", klucz: "szczegoly|" + row.id, "data-detail": row.id },
    h("td", { colspan: String(columnCount) }, h("div", { id: "tabela-" + options.key + "-" + row.id + "-szczegoly", klasa: "data-table-detail-body", rola: "region", etykieta: "Szczegóły: " + rowLabel }, view)));
}

function tableKeydown(options, rows, event) {
  const toggle = event.target.closest ? event.target.closest(".data-table-toggle") : null;
  if (!toggle || event.ctrlKey || event.metaKey || event.altKey) return;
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

function tableBulk(options, rows, selected) {
  const chosen = selectedRows(selected, rows);
  if (!chosen.length || !options.select) return null;
  return h("div", { klasa: "data-table-bulk", klucz: "zbiorcze", rola: "group", "aria-label": "Działania na zaznaczonych", "data-zaznaczone": String(chosen.length) },
    h("p", { klasa: "data-table-bulk-count", rola: "status" }, MESSAGES.selectedCount(chosen.length)),
    h("div", { klasa: "data-table-bulk-buttons" }, options.bulk ? options.bulk(chosen) : null,
      h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", "data-akcja": "table-clear-selection", onclick: () => tableSelect(options.key, new Set()) }, LABELS.clearSelection)));
}

export function dataTable(options) {
  const state = parseListState(tableParams(), { sort: options.defaultSort || null });
  const sort = parseSort(state.sort);
  const column = options.columns.find((candidate) => candidate.id === sort.key);
  const rows = column ? sortRows(options.rows, column, sort.descending) : options.rows;
  const selected = tableSelected(options.key);
  const open = options.expand ? expandedRowId(rows, state.row) : null;
  const columnCount = options.columns.length + (options.select ? 1 : 0) + (options.actions ? 1 : 0);
  const body = rows.length ? rows.flatMap((row) => {
    const label = options.rowLabel ? options.rowLabel(row) : String(row.id);
    const items = [tableRow(options, row, open === row.id, selected, label)];
    if (open === row.id) items.push(tableDetailRow(options, row, columnCount, label));
    return items;
  }) : [h("tr", { klucz: "pusty" }, h("td", { colspan: String(columnCount), klasa: "data-table-empty" }, options.emptyText || "Brak pozycji."))];
  return h("div", { klasa: "data-table", klucz: "tabela|" + options.key, "data-table": options.key, "data-sortowanie": state.sort || null },
    tableBulk(options, rows, selected),
    h("table", { klasa: "data-table-table", "aria-label": options.label || null }, tableHead(options, state, rows, selected),
      h("tbody", { onkeydown: (event) => tableKeydown(options, rows, event) }, body)));
}
