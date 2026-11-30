// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { dataGodzina } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { ensureForm } from "../../common/form-model.js";
import { nawiguj } from "../../common/browser-history.js";
import { dataTable } from "../data-table/data-table.js";
import { factList } from "../fact-list/fact-list.js";
import { filterList } from "../filter-list/filter-list.js";
import { applyForm, formActions } from "../form-actions/form-actions.js";
import { formView } from "../form/form.js";
import { komunikat } from "../message/message.js";
import { section } from "../section/section.js";
import { printerConfigApplyOptions, printerConfirm, printerRevertContext } from "./printer-actions.js";
import { printerData, printerEnsure, printerFreshness, printerKnownPages, printerPageResource, printerReload } from "./printer-data.js";
import {
  printerConfigGroups,
  printerFilterFields,
  printerFormSections,
  printerFormValues,
  printerIsFlagField,
  printerPageIndex,
  printerPairFlags,
  printerTimelineRows,
  printerVisibleFields,
} from "./printer-model.js";
import { printerBadge, printerCardAddress } from "./printer-ui.js";

/* ---------- Konfiguracja: szukanie stron i pól (`?q=`), wybrana strona ustawień (`?strona=`), formularz `form` z paskiem akcji i oś czasu zmian ----------
   Formularz stoi na stanie `form-model` (licznik zmian, walidacja przy opuszczeniu pola, „Przywróć wartości”, ochrona przed utratą zmian); zapis to jedno okno `confirm`
   z podglądem „było → będzie”. Szukanie zawęża listę stron (nazwa, grupa, ścieżka, pola znane z mapy albo odczytane w tej sesji), a na otwartej stronie — pola. */
const printerConfig = { path: null };
const PAGE_MAX_AGE_MS = 30000;

/* Strona z adresu (`?strona=`): wybór zapisany w adresie, więc link i „wstecz” przeglądarki wracają do tej samej strony. */
export function printerConfigSetPath(path) {
  printerConfig.path = path || null;
}

function printerSelectPage(path, query) {
  nawiguj(printerCardAddress("konfiguracja", { strona: path, q: query || null }));
}

function printerPageFieldsMap() {
  const known = {};
  for (const [path, resource] of printerKnownPages()) if (resource.data) known[path] = printerVisibleFields(resource.data);
  return known;
}

function printerPageButton(page, current, query) {
  return h("li", { klucz: "strona|" + page.path },
    h("button", { type: "button", klasa: "printer-strona", "data-strona": page.path, "aria-current": page.path === current ? "true" : null, opis: page.path, onclick: () => printerSelectPage(page.path, query) },
      h("span", null, page.label), page.locked ? h("span", { klasa: "k-maly" }, "tylko odczyt") : null));
}

function printerPagesNav(visible, query) {
  const current = printerConfig.path;
  const groups = [];
  for (const page of visible) {
    let group = groups.find((g) => g.id === page.group);
    if (!group) { group = { id: page.group, label: page.groupLabel, pages: [] }; groups.push(group); }
    group.pages.push(page);
  }
  const picker = h("div", { klasa: "printer-strony-wybor", klucz: "strony|wybor" },
    h("label", { for: "printer-strony-lista", klasa: "form-label" }, "Strona ustawień"),
    h("select", { id: "printer-strony-lista", klasa: "form-control", "data-akcja": "page-select", onchange: (e) => { if (e.target.value) printerSelectPage(e.target.value, query); } },
      h("option", { value: "", selected: current ? null : true, klucz: "strony|wybor|brak" }, "Wybierz stronę"),
      groups.map((g) => h("optgroup", { label: g.label, klucz: "strony|wybor|" + g.id }, g.pages.map((page) => h("option", { value: page.path, selected: page.path === current ? true : null, klucz: "strony|wybor|" + page.path }, page.label + (page.locked ? " (tylko odczyt)" : "")))))));
  return [picker, h("nav", { klasa: "printer-strony", "data-printer": "pages-nav", "aria-label": "Strony ustawień drukarki", klucz: "strony" },
    groups.map((g) => h("section", { klasa: "printer-strony-grupa", klucz: "strony|" + g.id, "aria-labelledby": "printer-strony-" + g.id, "data-grupa": g.id },
      h("h3", { klasa: "printer-grupa-tytul", id: "printer-strony-" + g.id }, g.label), h("ul", null, g.pages.map((page) => printerPageButton(page, current, query)))))
  )];
}

function printerPagesSection() {
  const resource = printerData.groups;
  return section({
    key: "konfiguracja-strony", reference: printerConfigReference(), title: "Strony", subtitle: "Szukaj po nazwie strony, grupie albo polu; wybór strony zapisuje się w adresie.", resource, resourceOptions: { what: "grupy ustawień", emptyWhat: "grup ustawień", height: 240 },
    render: (data) => {
      const index = printerPageIndex(data, printerPageFieldsMap());
      return filterList({
        key: "strony-lista", label: "Szukanie stron i pól", items: index, step: 100, dimensions: [], text: (page) => page.text, emptyText: "Usługa nie podała grup ustawień.",
        render: (visible) => printerPagesNav(visible, app.trasa && app.trasa.parametry ? app.trasa.parametry.q : ""),
      });
    },
  });
}

/* Pola zawężone szukaniem: dopasowane pola z ich przełącznikami „edycja przez użytkownika”. */
function printerVisibleSpecs(fields, query) {
  const { claimed } = printerPairFlags(fields);
  const result = printerFilterFields(fields.filter((f) => !printerIsFlagField(f)), query);
  if (!result.filtered) return { ids: null, filtered: false, matched: result.matched };
  const ids = new Set(result.fields.map((f) => f.name));
  for (const field of result.fields) {
    const flag = claimed.get(field.name);
    if (flag) ids.add(flag.name);
  }
  return { ids, filtered: true, matched: result.matched };
}

function printerEditorForm(page, path, label, locked) {
  const fields = printerVisibleFields(page);
  const query = app.trasa && app.trasa.parametry && app.trasa.parametry.q ? app.trasa.parametry.q : "";
  const sections = printerFormSections(path, fields, locked);
  const form = ensureForm("printer-ustawienia|" + path, sections, printerFormValues(fields));
  if (!fields.length) return komunikat("info", "Ta strona nie ma pól do edycji.");
  const visible = printerVisibleSpecs(fields, query);
  const apply = printerConfigApplyOptions(path, label, fields, () => { printerReload(printerPageResource(path)); printerReload(printerData.configHistory); });
  // Szukanie zawęża tylko rysowanie; stan formularza (zmiany, błędy) zostaje pełny, więc licznik zmian liczy także pola ukryte.
  const all = form.sections;
  if (visible.ids) form.sections = all.map((s) => Object.assign({}, s, { fields: s.fields.filter((f) => visible.ids.has(f.id)) })).filter((s) => s.fields.length);
  const view = formView(form, { label: "Ustawienia: " + label, onApply: () => applyForm(form, apply) });
  form.sections = all;
  return [
    visible.filtered ? h("p", { klasa: "k-maly printer-pasujace", klucz: "pasujace", rola: "status", "data-pasujace": String(visible.matched) }, "Pasujące pola: " + visible.matched + " z " + fields.length + ". Wyczyść szukanie, żeby zobaczyć wszystkie.") : null,
    view,
    locked ? null : formActions(form, apply),
  ];
}

function printerEditorSection() {
  const path = printerConfig.path;
  if (!path) return section({ key: "konfiguracja-edytor", title: "Ustawienia" }, h("p", { klasa: "printer-brak", klucz: "edytor|brak", "data-stan": "brak" }, "Wybierz stronę ustawień z listy."));
  const info = printerCurrentPage(path);
  const label = info ? info.label : path;
  const resource = printerPageResource(path);
  printerEnsure(resource, PAGE_MAX_AGE_MS);
  return section({ key: "konfiguracja-edytor", reference: printerConfigReference(), title: label, subtitle: path, resource, resourceOptions: { what: "ustawienia strony", emptyWhat: "ustawień tej strony", height: 240 },
    render: (page) => {
      const locked = (info && info.locked) || page.locked === true || page.read_only === true;
      return [locked ? komunikat("info", "Ta strona jest chroniona: ustawień sieci, adresu, resetu fabrycznego i oprogramowania nie zmienia się z panelu.") : null, printerEditorForm(page, path, label, locked)];
    } });
}

function printerCurrentPage(path) {
  for (const group of printerConfigGroups(printerData.groups.data)) for (const page of group.pages) if (page.path === path) return page;
  return null;
}

/* ---------- Oś czasu zmian ---------- */
function printerTimelineSection() {
  const labels = new Map();
  for (const group of printerConfigGroups(printerData.groups.data)) for (const page of group.pages) labels.set(page.path, page.label);
  return section({
    key: "konfiguracja-historia", reference: printerConfigReference(), title: "Oś czasu zmian", subtitle: "Zmiany ustawień zapisane z panelu, od najnowszych; wiersz pokazuje, co się zmieniło.", resource: printerData.configHistory,
    resourceOptions: { what: "historię zmian", emptyWhat: "zmian ustawień z panelu", height: 160 },
    render: (data) => {
      const rows = printerTimelineRows(data, labels).map((entry) => Object.assign({ id: entry.id }, entry));
      return dataTable({
        key: "historia-zmian", label: "Historia zmian ustawień drukarki", rows, defaultSort: "-kiedy", rowLabel: (row) => "Zmiana z " + (dataGodzina(row.at) || row.id), emptyText: "Z panelu nie zmieniono jeszcze żadnych ustawień drukarki.",
        columns: [
          { id: "kiedy", label: "Kiedy", priority: 1, main: true, sortable: true, value: (row) => row.whenMs, render: (row) => dataGodzina(row.at) || "—" },
          { id: "strona", label: "Strona", priority: 1, sortable: true, value: (row) => row.pageLabel },
          { id: "zmiany", label: "Zmiany", priority: 2, value: (row) => row.summary },
          { id: "kto", label: "Kto", priority: 3, sortable: true, value: (row) => row.actor },
          { id: "stan", label: "Stan", priority: 2, value: (row) => (row.reverted ? "Cofnięta" : "Aktywna"), render: (row) => (row.reverted ? printerBadge("neutralna", "Cofnięta", "Ta zmiana została już cofnięta.") : printerBadge("info", "Zapisana")) },
        ],
        actions: (row) => ({ more: row.reverted ? [] : [{ id: "revert", label: "Cofnij zmianę", danger: true, opis: "Przywraca wartości sprzed tej zmiany po potwierdzeniu.", onclick: () => printerConfirm(printerRevertContext(row)) }] }),
        expand: {
          what: "szczegóły zmiany", height: 120, load: (row) => Promise.resolve(row),
          render: (row) => factList({ key: "zmiana-" + row.id, label: "Zmiany w polach", items: row.changes.map((c) => ({
            id: c.name, label: c.name, mono: true, value: (c.before === null || c.before === undefined ? "puste" : String(c.before)) + " → " + (c.after === null || c.after === undefined ? "puste" : String(c.after)),
          })) }),
        },
      });
    },
  });
}

/* Zasób, z którego pochodzi wskaźnik świeżości w nagłówku strony Konfiguracja: wybrana strona ustawień albo lista stron. */
function printerConfigReference() {
  return printerConfig.path ? printerPageResource(printerConfig.path) : printerData.groups;
}

export function printerConfigReload() {
  printerReload(printerData.groups);
  printerReload(printerData.configHistory);
  if (printerConfig.path) printerReload(printerPageResource(printerConfig.path));
}

export function printerConfigView() {
  printerEnsure(printerData.groups);
  printerEnsure(printerData.configHistory);
  return {
    refresh: printerConfigReload, freshness: printerFreshness(printerConfigReference()),
    tresc: [h("div", { klasa: "printer-konfiguracja", klucz: "printer|konfiguracja" }, printerPagesSection(), h("div", { klasa: "printer-konfiguracja-tresc", klucz: "konfiguracja|tresc" }, printerEditorSection())), printerTimelineSection()],
  };
}
