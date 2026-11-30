// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { bajty, dataGodzina } from "../../common/formatting.js";
import { h } from "../../common/dom-tree.js";
import { czasZWiekiem } from "../../common/elements-config.js";
import { bindResource, createResource } from "../../common/resource-model.js";
import { dataTable } from "../data-table/data-table.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { factList } from "../fact-list/fact-list.js";
import { filterList } from "../filter-list/filter-list.js";
import { section } from "../section/section.js";
import { printerBackupCreateContext, printerBackupDeleteContext, printerBackupRestoreContext, printerConfirm } from "./printer-actions.js";
import { PRINTER_OPTIONAL_CODES } from "./printer-api.js";
import { printerClient, printerData, printerEnsure, printerFreshness, printerHandleError, printerRedraw, printerReload } from "./printer-data.js";
import {
  printerBackupCompare,
  printerBackupSource,
  printerBackups,
  printerChecklistItems,
  printerScheduleInfo,
} from "./printer-model.js";
import { printerBadge } from "./printer-ui.js";

/* ---------- Kopie: harmonogram, kopie konfiguracji (szukanie, źródło, zaznaczanie, porównanie dwóch kopii w panelu) i lista kontrolna po reinstalacji ----------
   Przywrócenie i usunięcie są w menu „Więcej ▾” wiersza (czerwone), każde przez okno potwierdzenia; usunięcie kilku kopii to jedno okno. */
const printerChecklistDone = new Set();
const printerCompares = new Map();
const PRINTER_COMPARE_PREFIX = "porownanie:";

function printerBackupSources() {
  return [{ value: "manual", label: printerBackupSource("manual") }, { value: "scheduled", label: printerBackupSource("scheduled") }];
}

function printerCompareResource(idA, idB) {
  const key = idA + "|" + idB;
  if (!printerCompares.has(key)) {
    const resource = bindResource(createResource({ source: "manual" }), async () => {
      const result = await printerClient.backupCompare(idA, idB);
      if (result.ok) return result.data;
      printerHandleError(result.error);
      if (PRINTER_OPTIONAL_CODES.includes(result.error.code)) return { unavailable: true };
      throw Object.assign(new Error(result.error.text), { code: result.error.code });
    }, { onChange: printerRedraw });
    printerCompares.set(key, resource);
    resource.reload();
  }
  return printerCompares.get(key);
}

export function printerCompareAddressId(idA, idB) {
  return PRINTER_COMPARE_PREFIX + idA + ":" + idB;
}

function printerParseCompare(panelId) {
  if (typeof panelId !== "string" || !panelId.startsWith(PRINTER_COMPARE_PREFIX)) return null;
  const parts = panelId.slice(PRINTER_COMPARE_PREFIX.length).split(":");
  return parts.length === 2 && parts[0] && parts[1] ? { a: parts[0], b: parts[1], id: panelId } : null;
}

function printerScheduleSection(backups) {
  printerEnsure(printerData.schedule);
  const info = printerScheduleInfo(printerData.schedule.data, backups);
  const yesNo = info.enabled === null ? null : (info.enabled ? printerBadge("ok", "Włączone") : printerBadge("uwaga", "Wyłączone"));
  return section({ key: "kopie-harmonogram", title: "Harmonogram", subtitle: "Kopie automatyczne i ostatnie kopie." },
    factList({ key: "harmonogram", label: "Harmonogram kopii", items: [
      { id: "automatyczne", label: "Kopie automatyczne", value: yesNo || (info.available ? null : "Usługa nie podaje ustawień harmonogramu"), hint: info.interval ? "Co " + info.interval : null },
      { id: "nastepna", label: "Następna kopia", value: info.nextAt ? dataGodzina(info.nextAt) : null },
      { id: "ostatnia-automatyczna", label: "Ostatnia automatyczna", value: info.lastScheduled ? czasZWiekiem(info.lastScheduled.createdAt) : null },
      { id: "ostatnia-reczna", label: "Ostatnia ręczna", value: info.lastManual ? czasZWiekiem(info.lastManual.createdAt) : null },
    ] }));
}

function printerCompareButton(chosen) {
  const ready = chosen.length === 2;
  return h("button", { type: "button", klasa: "button button-obrys button-maly", klucz: "kopie|porownaj", "data-akcja": "backups-compare", "aria-disabled": ready ? null : "true",
    opis: ready ? "Pokazuje różnice między dwiema zaznaczonymi kopiami w panelu obok." : "Zaznacz dokładnie dwie kopie, żeby je porównać.",
    onclick: () => { if (ready) openDetailPanel(printerCompareAddressId(chosen[0].id, chosen[1].id)); } }, "Porównaj");
}

function printerBackupsTable(visible) {
  return dataTable({
    key: "kopie", label: "Kopie konfiguracji drukarki", rows: visible.map((b) => Object.assign({ id: b.id }, b)), select: true, defaultSort: "-utworzono", rowLabel: (row) => "Kopia " + row.name, emptyText: "Brak kopii.",
    columns: [
      { id: "nazwa", label: "Kopia", priority: 1, main: true, sortable: true, value: (row) => row.name },
      { id: "utworzono", label: "Utworzono", priority: 1, sortable: true, value: (row) => (row.createdAt ? Date.parse(row.createdAt) : null), render: (row) => dataGodzina(row.createdAt) || "—" },
      { id: "rozmiar", label: "Rozmiar", priority: 2, sortable: true, numeric: true, value: (row) => row.size, render: (row) => (row.size === null ? null : bajty(row.size)) },
      { id: "zrodlo", label: "Źródło", priority: 2, sortable: true, value: (row) => printerBackupSource(row.source) },
      { id: "zgodnosc", label: "Zgodność", priority: 3, value: (row) => (row.matchesCurrent === null ? null : (row.matchesCurrent ? "Zgodna" : "Inna")),
        render: (row) => (row.matchesCurrent === null ? null : (row.matchesCurrent ? printerBadge("ok", "Zgodna", "Kopia zgadza się z bieżącą konfiguracją drukarki.") : printerBadge("neutralna", "Inna", "Kopia różni się od bieżącej konfiguracji drukarki."))) },
      { id: "skrot", label: "SHA-256", priority: 4, technical: true, title: (row) => row.sha256 || null, value: (row) => row.sha256, render: (row) => (row.sha256 ? h("span", { klasa: "mono", opis: "SHA-256: " + row.sha256 }, row.sha256.slice(0, 12)) : null) },
    ],
    bulk: (chosen) => [
      printerCompareButton(chosen),
      h("button", { type: "button", klasa: "button button-obrys button-maly", klucz: "kopie|usun-zaznaczone", "data-akcja": "backups-delete-selected", opis: "Usuwa zaznaczone kopie jednym oknem potwierdzenia.",
        onclick: () => printerConfirm(printerBackupDeleteContext(chosen)) }, "Usuń zaznaczone (" + chosen.length + ")"),
    ],
    actions: (row) => ({
      main: { label: "Szczegóły", rowClick: true, icon: "szewron", opis: "Pokazuje szczegóły kopii w panelu obok listy.", attrs: { "data-panel-opener": row.id }, onclick: () => openDetailPanel(row.id) },
      more: [
        { id: "restore", label: "Przywróć konfigurację", danger: true, opis: "Przywraca ustawienia drukarki z tej kopii po potwierdzeniu.", onclick: () => printerConfirm(printerBackupRestoreContext(row)) },
        { id: "delete", label: "Usuń kopię", danger: true, opis: "Usuwa tę kopię z serwera po potwierdzeniu.", onclick: () => printerConfirm(printerBackupDeleteContext(row)) },
      ],
    }),
  });
}

function printerBackupsSection() {
  const resource = printerData.backups;
  return section({
    key: "kopie-lista", reference: printerData.backups, title: "Kopie konfiguracji", subtitle: "Zaznacz dwie kopie, żeby je porównać; przywrócenie i usunięcie są w menu „Więcej ▾” wiersza.", resource,
    resourceOptions: { what: "listę kopii", emptyWhat: "kopii konfiguracji", height: 160, nextStep: { label: "Zrób pierwszą kopię", onclick: () => printerConfirm(printerBackupCreateContext()) } },
    render: (data) => filterList({
      key: "kopie-lista", label: "Filtry kopii", items: printerBackups(data), step: 10, emptyText: "Nie ma jeszcze żadnej kopii konfiguracji. Zrób pierwszą przyciskiem „Zrób kopię”.",
      text: (b) => b.name + " " + (b.sha256 || "") + " " + b.id,
      dimensions: [{ id: "zrodlo", label: "Źródło", value: (b) => b.source, options: printerBackupSources() }],
      render: (visible) => printerBackupsTable(visible),
    }),
  });
}

function printerChecklistSection() {
  const resource = printerData.checklist;
  return section({
    key: "kopie-lista-kontrolna", reference: printerData.backups, title: "Lista kontrolna", subtitle: "Po reinstalacji albo awarii komputera biurowego: konta, udziały, reguły zapory i przekierowania portów. Zaznaczenia zostają tylko w tej karcie przeglądarki.",
    resource, resourceOptions: { what: "listę kontrolną", emptyWhat: "kroków listy kontrolnej", height: 160 },
    render: (data) => {
      const items = printerChecklistItems(data);
      const done = items.filter((i) => printerChecklistDone.has(i.id)).length;
      return [
        h("p", { klasa: "k-maly printer-postep", klucz: "printer|lista|postep", rola: "status", "data-postep": done + "/" + items.length }, "Zrobione: " + done + " z " + items.length + "."),
        h("ol", { klasa: "printer-kroki", klucz: "printer|lista|kroki" }, items.map((item) => {
          const fieldId = "printer-krok-" + item.id.replace(/[^A-Za-z0-9_-]/g, "-");
          return h("li", { klasa: "printer-krok", klucz: "printer|krok|" + item.id, "data-krok": item.id },
            h("input", { type: "checkbox", id: fieldId, checked: printerChecklistDone.has(item.id) ? true : null,
              onchange: (e) => { if (e.target.checked) printerChecklistDone.add(item.id); else printerChecklistDone.delete(item.id); printerRedraw(); } }),
            h("div", null, h("label", { for: fieldId, klasa: "printer-krok-tytul" }, item.title), item.details ? h("p", { klasa: "k-maly" }, item.details) : null,
              item.commands.length ? h("pre", { klasa: "printer-polecenia", tabindex: "0", "aria-label": "Polecenia kroku: " + item.title }, item.commands.join("\n")) : null));
        })),
      ];
    },
  });
}

/* Panel szczegółów: kopia albo porównanie dwóch kopii (`?panel=<id>` / `?panel=porownanie:<a>:<b>`). Panel pokazuje fakty i działania, więc różnice są wierszami faktów,
   a stan odczytu porównania (wczytywanie, błąd, brak funkcji w usłudze) — jednym wierszem z działaniem „Spróbuj ponownie”. */
function printerComparePanel(compare, backups) {
  const find = (id) => backups.find((b) => b.id === id);
  const resource = printerCompareResource(compare.a, compare.b);
  const facts = [{ id: "kopia-a", label: "Kopia A", value: (find(compare.a) || { name: compare.a }).name, mono: true }, { id: "kopia-b", label: "Kopia B", value: (find(compare.b) || { name: compare.b }).name, mono: true }];
  const actions = [];
  if (resource.state === "loading" || resource.state === "refreshing" || resource.state === "idle") facts.push({ id: "porownanie", label: "Porównanie", value: "Wczytuję różnice…" });
  else if (resource.state === "error") {
    facts.push({ id: "porownanie", label: "Porównanie", value: "Nie udało się pobrać: " + (resource.error ? resource.error.message : "brak odpowiedzi"), state: { level: "krytyczne", text: "Błąd" } });
    actions.push({ id: "compare-retry", label: "Spróbuj ponownie", onclick: () => resource.reload() });
  } else if (resource.data && resource.data.unavailable) facts.push({ id: "porownanie", label: "Porównanie", value: "Porównanie kopii nie jest jeszcze dostępne w usłudze diagnostyki.", state: { level: "info", text: "Niedostępne" } });
  else {
    const result = printerBackupCompare(resource.data);
    if (!result || result.identical) facts.push({ id: "porownanie", label: "Różnice", value: "Kopie mają te same ustawienia.", state: { level: "ok", text: "Bez różnic" } });
    else for (const [index, c] of result.changes.entries()) facts.push({ id: "zmiana-" + index, label: c.page + " · " + c.field, mono: true, value: "A: " + c.a + " → B: " + c.b });
  }
  return { title: "Porównanie kopii", kicker: "Kopie", actions, facts, related: [] };
}

function printerBackupsPanel(backups) {
  const compare = printerParseCompare(app.trasa && app.trasa.parametry ? app.trasa.parametry.panel : null);
  const items = backups.concat(compare ? [{ id: compare.id, compare }] : []);
  return detailPanel({
    key: "kopie", items, getId: (item) => item.id,
    render: (item) => {
      if (item.compare) return printerComparePanel(item.compare, backups);
      return {
        title: item.name, kicker: "Kopia konfiguracji",
        actions: [
          { id: "panel-restore", label: "Przywróć konfigurację", danger: true, onclick: () => printerConfirm(printerBackupRestoreContext(item)) },
          { id: "panel-delete", label: "Usuń kopię", danger: true, onclick: () => printerConfirm(printerBackupDeleteContext(item)) },
        ],
        facts: [
          { id: "nazwa", label: "Nazwa", value: item.name, mono: true, copy: true }, { id: "utworzono", label: "Utworzono", value: czasZWiekiem(item.createdAt) },
          { id: "rozmiar", label: "Rozmiar", value: item.size === null ? null : bajty(item.size) }, { id: "zrodlo", label: "Źródło", value: printerBackupSource(item.source) },
          { id: "zgodnosc", label: "Zgodność z bieżącą", value: item.matchesCurrent === null ? null : (item.matchesCurrent ? "Zgodna" : "Inna") },
          { id: "sha", label: "SHA-256", value: item.sha256, mono: true, copy: true },
        ],
        related: [],
      };
    },
  });
}

export function printerBackupsReload() {
  printerReload(printerData.backups);
  printerReload(printerData.schedule);
  printerReload(printerData.checklist);
}

export function printerBackupsView() {
  printerEnsure(printerData.backups);
  printerEnsure(printerData.checklist);
  const backups = printerBackups(printerData.backups.data);
  const main = [printerScheduleSection(backups), printerBackupsSection(), printerChecklistSection()];
  return {
    refresh: printerBackupsReload, freshness: printerFreshness(printerData.backups),
    actions: { main: { id: "backup-create", label: "Zrób kopię", ikona: "plus", opis: "Zapisuje kopię ustawień drukarki na serwerze po potwierdzeniu.", onclick: () => printerConfirm(printerBackupCreateContext()) } },
    tresc: [detailLayout(main, printerData.backups.data ? printerBackupsPanel(backups) : null)],
  };
}
