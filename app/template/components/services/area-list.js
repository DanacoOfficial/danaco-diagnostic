// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { h } from "../../common/dom-tree.js";
import { ms, ilosc, tekstLub } from "../../common/formatting.js";
import { cyklTeraz } from "../../common/communication.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { createResource } from "../../common/resource-model.js";
import { parseListState, parseSort } from "../../common/list-state.js";
import { sortRows } from "../../common/data-table-model.js";
import { plakietka } from "../badge/badge.js";
import { section } from "../section/section.js";
import { factList } from "../fact-list/fact-list.js";
import { resourceView } from "../resource-state/resource-state.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { confirmAction } from "../confirm/confirm.js";
import { powiadom } from "../notification/notification.js";

/* ---------- Wspólne składniki widoków obszarów serwera: podsumowanie z faktami, sekcja z zasobem, lista z filtrami i tabelą, działania zbiorcze jednym oknem ----------
   Obszar składa się z: `areaSummary` (sekcja z listą faktów w nagłówku obszaru), `areaSection` (sekcja z `Resource` i stanami wczytywania, błędu i braku danych) oraz `areaList`
   (`filter-list` + `data-table` z priorytetem kolumn, sortowaniem, zaznaczaniem, rozwijanym wierszem `?row=` i kolumną „Działania”). Problemy są na wierzchu: domyślne sortowanie
   idzie po stanie (`areaRank`), a w obrębie stanu po nazwie. Działania zbiorcze (`areaBulkButton`) pytają jednym oknem `confirm`, pomijają pozycje, których dotyczyć nie mogą,
   i przy ponowieniu po błędzie powtarzają tylko nieudane. Czynności są tylko istniejące: wykonuje je `wykonajNaprawe` (przygotuj → wykonaj) albo wywołujący w `run`. */
const AREA_RANK = { krytyczne: 0, uwaga: 1, info: 2, neutralna: 3, ok: 4 };

/* Miejsce stanu w kolejności „problemy najpierw”: wymaga reakcji, wymaga uwagi, informacja, bez oceny, w normie. */
export function areaRank(level) {
  return level in AREA_RANK ? AREA_RANK[level] : AREA_RANK.neutralna;
}

/* Wartość filtra bezpieczna w adresie (`?f=wymiar.wartość`): litery, cyfry, „_” i „-”. */
export function areaToken(value) {
  const plain = String(value === null || value === undefined || value === "" ? "brak" : value).replace(/\u0142/g, "l").replace(/\u0141/g, "L").normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  const token = plain.replace(/[^A-Za-z0-9_-]/g, "_").slice(0, 40);
  return token || "brak";
}

/* Klucz klocków listy: obszar i serwer, żeby zaznaczenie i rozwinięcia jednego serwera nie przechodziły na drugi. */
export function areaKey(ctx, name) {
  return name + "-" + areaToken(ctx.nazwa);
}

/* Porównanie „najpierw stan, potem nazwa” dla elementów z polami `rank` i `name`. */
export function areaOrder(a, b) {
  return a.rank - b.rank || String(a.name).localeCompare(String(b.name), "pl", { numeric: true });
}

/* Powód braku odczytu sekcji stanu (`{ dostepne: false, powod }`) albo null, gdy sekcja jest dostępna. */
export function areaUnavailable(section) {
  return section && typeof section === "object" && !Array.isArray(section) && section.dostepne === false ? tekstLub(section.powod, "źródło danych nie odpowiada") : null;
}

/* Zasób widoku z danych stanu serwera (bez osobnego odczytu): dane gotowe albo puste, a brak odczytu sekcji (`problem`) to błąd z powodem. „Spróbuj ponownie” odświeża stan. */
export function areaResource(ctx, data, problem) {
  const resource = createResource({ source: "auto", data: problem ? undefined : data, fetchedAt: ms(ctx.st && ctx.st.zebrano) });
  if (problem) Object.assign(resource, { state: "error", error: { message: String(problem).replace(/\.+$/, ""), code: null } });
  resource.reload = () => cyklTeraz();
  return resource;
}

/* Zasób z wpisu odczytu zarządzania (`wpisZarzadzania`): wczytywanie, odświeżanie, błąd ze starymi danymi, brak danych i gotowe; `reload` pobiera odczyt od nowa. */
export function areaListEntryResource(entry, reload, isEmpty) {
  const resource = createResource({ source: "manual", isEmpty });
  resource.data = entry.dane;
  resource.fetchedAt = entry.pobrano || null;
  if (entry.trwa) resource.state = entry.dane ? "refreshing" : "loading";
  else if (entry.blad) Object.assign(resource, { state: "error", error: { message: String(entry.blad).replace(/\.+$/, ""), code: null } });
  else if (entry.dane) resource.state = resource.isEmpty(entry.dane) ? "empty" : "ready";
  else resource.state = app.tryb === "na-zywo" ? "loading" : "offline";
  resource.reload = reload;
  return resource;
}

/* Sekcja obszaru: tytuł, podtytuł, akcje i treść ze stanami `Resource` (bez własnego wskaźnika świeżości — ten jest w szkielecie strony). */
export function areaSection(options, resource, resourceOptions, render) {
  return section({ key: options.key, title: options.title, subtitle: options.subtitle, actions: options.actions, level: options.level, collapsible: options.collapsible, collapsed: options.collapsed },
    resourceView(resource, Object.assign({ key: options.key, onRetry: resource.reload }, resourceOptions, { render })));
}

/* Podsumowanie obszaru w nagłówku: lista faktów (etykieta, wartość, stan) zamiast dużych kafelków liczb. Sekcja jest zwinięta, a jej podtytuł (`headline`) daje najważniejsze liczby w jednym wierszu;
   „więcej” rozwija pełną listę faktów (`?` nie zmienia adresu: stan zwinięcia pamięta sekcja). */
export function areaSummary(key, items, title, headline) {
  return section({ key: key + "-podsumowanie", title: title || "Podsumowanie", subtitle: headline || null, collapsible: true, collapsed: true },
    factList({ key: key + "-podsumowanie", label: title || "Podsumowanie", items }));
}

/* Plakietka stanu do komórki: poziom, słowo i opis. */
export function areaBadge(level, text, hint) {
  return plakietka(level, text, hint || null);
}

/* Opcje wymiaru filtra ze stanów: tylko te, które występują, w kolejności „problemy najpierw”. */
export function areaStateOptions(items, level, label) {
  const seen = new Map();
  for (const item of items) {
    const value = areaToken(label(item));
    if (!seen.has(value)) seen.set(value, { value, label: label(item), rank: areaRank(level(item)) });
  }
  return Array.from(seen.values()).sort((a, b) => a.rank - b.rank || a.label.localeCompare(b.label, "pl")).map((option) => ({ value: option.value, label: option.label }));
}

/* Opcje wymiaru z listy par [wartość, etykieta] z pominięciem nieobecnych w elementach. */
export function areaOptions(items, valueOf, labelOf) {
  const seen = new Map();
  for (const item of items) {
    const raw = valueOf(item);
    const value = areaToken(raw);
    if (!seen.has(value)) seen.set(value, { value, label: labelOf(raw) });
  }
  return Array.from(seen.values()).sort((a, b) => String(a.label).localeCompare(String(b.label), "pl"));
}

/* Lista obszaru: `filter-list` (szukaj, chipy, „N z M”, stan w adresie) z `data-table` (priorytet kolumn, sortowanie, zaznaczanie, wiersz rozwijany, „Działania”).
   Opcje: key, ctx, items ([{ id, name, rank, … }]), text, dimensions, columns, defaultSort (kolumna „state” ustawia problemy na wierzchu), label, rowLabel, select, bulk, actions, expand, emptyText, step. */
export function areaList(options) {
  const params = app.trasa ? app.trasa.parametry : {};
  const state = parseListState(params, { sort: options.defaultSort });
  const sort = parseSort(state.sort);
  const column = options.columns.find((candidate) => candidate.id === sort.key);
  const base = options.items.slice().sort(options.order || areaOrder);
  const items = column ? sortRows(base, column, sort.descending) : base;
  return h("div", { klasa: "area-list", klucz: "obszar|" + options.key }, filterList({
    key: options.key, items, step: options.step || 20, label: options.label, emptyText: options.emptyText, text: options.text, dimensions: options.dimensions,
    render: (visible) => dataTable({
      key: options.key, label: options.label, rows: visible, columns: options.columns, defaultSort: options.defaultSort, rowLabel: options.rowLabel || ((row) => row.name),
      select: options.select !== false, bulk: options.bulk, actions: options.actions, expand: options.expand, emptyText: options.emptyText,
    }),
  }));
}

/* Szczegóły wiersza liczone z bieżących danych wiersza (a nie z jednorazowego pobrania), więc rozwinięty wiersz zawsze pokazuje aktualny stan. */
export function areaExpand(what, render, height) {
  return { what, height: height || 160, load: () => Promise.resolve({ ready: true }), render: (row) => render(row) };
}

const RISK_ORDER = ["niskie", "srednie", "wysokie"];

function areaRiskOf(spec, items) {
  if (typeof spec.risk === "function") return spec.risk(items);
  return spec.risk || { level: "srednie", reason: "Czynność zmienia stan wybranych pozycji." };
}

/* Najwyższy poziom ryzyka z listy poziomów („niskie” < „srednie” < „wysokie”). */
export function areaMaxRisk(levels) {
  return RISK_ORDER[Math.max(0, ...levels.map((level) => RISK_ORDER.indexOf(level)))];
}

/* Nazwy pozycji do okna potwierdzenia: najwyżej 12, reszta jako „… i N kolejnych”. */
export function areaNames(names, limit) {
  const max = limit || 12;
  return names.slice(0, max).join(", ") + (names.length > max ? " … i " + (names.length - max) + " kolejnych" : "");
}

/* Zaznaczone pozycje, których dotyczy czynność (`eligible(row)` → true albo powód odmowy), i pozycje pominięte z powodami. */
export function areaSplit(chosen, eligible) {
  const picked = [];
  const skipped = [];
  for (const row of chosen) {
    const verdict = eligible ? eligible(row) : true;
    if (verdict === true) picked.push(row); else skipped.push({ row, reason: typeof verdict === "string" ? verdict : "Ta czynność nie dotyczy tej pozycji." });
  }
  return { picked, skipped };
}

/* Zdejmuje zaznaczenie tabeli po udanej czynności (przycisk „Odznacz” klocka tabeli; selektor po `data-table`). */
export function areaClearSelection(key) {
  const button = document.querySelector('[data-table="' + String(key).replace(/"/g, "") + '"] [data-akcja="table-clear-selection"]');
  if (button) button.click();
}

/* Przycisk działania zbiorczego z jednym oknem potwierdzenia.
   spec: { id, label (napis na przycisku), verb (czasownik w oknie), what ("usługi"), title (n) → tytuł, risk ({ level, reason } albo (pozycje) → …), reversible, effects (zdania do `risk.reason`), danger,
   eligible (wiersz → true | powód), name (wiersz → nazwa), run (wiersz) → obietnica { ok, komunikat }, parallel, doneText (udane, wszystkie) → komunikat, tableKey, ctx }.
   Okno pokazuje serwer, liczbę i nazwy objętych pozycji oraz pominięte z powodami; po błędach zostaje otwarte, a ponowienie dotyczy tylko nieudanych. */
export function areaBulkButton(spec, chosen) {
  const { picked, skipped } = areaSplit(chosen, spec.eligible);
  const count = picked.length;
  const label = spec.label + (count && count < chosen.length ? " (" + count + ")" : "");
  return h("button", {
    type: "button", klasa: ["przycisk przycisk-maly", spec.danger ? "przycisk-niebezpieczny" : "przycisk-obrys"], klucz: "zbiorczo|" + spec.id, "data-akcja": "bulk-" + spec.id,
    "aria-disabled": count ? null : "true", opis: count ? "Dotyczy " + count + " z " + chosen.length + " zaznaczonych. Pyta o potwierdzenie." : "Żadna z zaznaczonych pozycji nie pozwala na tę czynność.",
    onclick: () => {
      if (!count) { powiadom("Żadna z zaznaczonych pozycji nie pozwala na: " + spec.label.toLowerCase() + ".", "info"); return; }
      if (spec.ctx && spec.ctx.blokada) { powiadom(spec.ctx.blokada, "info"); return; }
      areaListBulkConfirm(spec, picked, skipped, chosen.length);
    },
  }, label);
}

/* Czynność na wskazanych pozycjach (np. wszystkie instancje grupy z wiersza) przez to samo jedno okno potwierdzenia co przycisk zbiorczy; spec jak w `areaBulkButton`. */
export function areaConfirmRows(spec, rows) {
  const { picked, skipped } = areaSplit(rows, spec.eligible);
  if (!picked.length) { powiadom("Żadna z pozycji nie pozwala na: " + spec.label.toLowerCase() + ".", "info"); return; }
  if (spec.ctx && spec.ctx.blokada) { powiadom(spec.ctx.blokada, "info"); return; }
  areaListBulkConfirm(spec, picked, skipped, rows.length);
}

function areaListBulkConfirm(spec, picked, skipped, total) {
  let remaining = picked.slice();
  const nameOf = spec.name || ((row) => row.name);
  const risk = areaRiskOf(spec, picked);
  const facts = [["Serwer", spec.ctx ? spec.ctx.nazwa : null], ["Obejmie (" + picked.length + ")", areaNames(picked.map(nameOf))]];
  if (skipped.length) facts.push(["Pominie (" + skipped.length + ")", areaNames(skipped.map((entry) => nameOf(entry.row) + " — " + entry.reason), 6)]);
  confirmAction({
    verb: spec.verb || spec.label, title: spec.title ? spec.title(picked.length, total) : spec.label + ": " + picked.length + " " + (spec.what || "pozycji") + "?",
    target: ilosc(picked.length, "pozycja", "pozycje", "pozycji"), facts, danger: spec.danger === true, risk: { level: risk.level, reason: [risk.reason].concat(spec.effects || []).filter(Boolean).join(" ") },
    reversible: spec.reversible || { value: "partly" },
    onConfirm: async () => {
      const failures = [];
      const queue = remaining.slice();
      const worker = async () => {
        while (queue.length) {
          const row = queue.shift();
          let result;
          try { result = await spec.run(row); } catch (error) { result = { ok: false, komunikat: String(error && error.message ? error.message : error) }; }
          if (!result || result.ok !== true) failures.push({ row, message: (result && result.komunikat) || "błąd" });
        }
      };
      await Promise.all(Array.from({ length: Math.max(1, Math.min(spec.parallel || 1, 8)) }, worker));
      remaining = failures.map((failure) => failure.row);
      cyklTeraz();
      setTimeout(() => cyklTeraz(), 2000);
      odswiezWidok();
      if (failures.length) throw new Error(areaNames(failures.map((failure) => nameOf(failure.row) + ": " + failure.message), 4) + ". Ponowienie obejmie tylko nieudane (" + failures.length + ")");
    },
  }).then((ok) => {
    if (!ok) return;
    powiadom((spec.doneText ? spec.doneText(picked.length) : spec.label + ": " + picked.length) + ".", "ok");
    if (spec.tableKey) areaClearSelection(spec.tableKey);
  });
}
