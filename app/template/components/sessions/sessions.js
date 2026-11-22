// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import { OPISY } from "../../common/descriptions.js";
import { bajty, ilosc, tablica } from "../../common/formatting.js";
import { adresObszaru, adresPlikow, adresSesji, zParametrami } from "../../common/routes.js";
import { createResource } from "../../common/resource-model.js";
import { serviceConnected } from "../../common/service-connection.js";
import { zasobZWpisu } from "../confirm-adapter/confirm-adapter.js";
import { dataTable } from "../data-table/data-table.js";
import { factList } from "../fact-list/fact-list.js";
import { filterList } from "../filter-list/filter-list.js";
import { komunikat } from "../message/message.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { plakietka } from "../badge/badge.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { adresTerminala } from "../terminal/terminal.js";
import { RODZAJE_SESJI_CLAUDE } from "../code-cli-sessions/code-cli-sessions.js";
import {
  SESSIONS_ATTENTION, SESSIONS_ATTENTION_HINTS, SESSIONS_STATE_RANK, SESSIONS_TABS, sessionsByActivity, sessionsCost, sessionsCostAddress, sessionsDetailAddress, sessionsDuration, sessionsFilterDimensions,
  sessionsFindItem, sessionsGitAddress, sessionsKindOfId, sessionsOrdersAddress, sessionsParseTab, sessionsProjectAddress, sessionsSearchText, sessionsStateLabel, sessionsStats, sessionsStepsText,
  sessionsTreeRows,
} from "./sessions-model.js";
import { sessionsDataset, sessionsEnsure, sessionsExtras, sessionsFetchedAt, sessionsLoadSteps, sessionsStatus, sessionsStepsEntry, sessionsStepsSupported } from "./sessions-data.js";
import { sessionsBulkActions, sessionsItemActions, sessionsTableActions } from "./sessions-actions.js";
import { sessionsAge, sessionsLink, sessionsTextLink, sessionsTime } from "./sessions-ui.js";

/* ---------- Sesje: lista `#/sesje` (karty w `?karta=`: drzewo, sesje, podagenci) i szczegóły `#/sesje/:id` (serwer w `?serwer=`) ----------
   Jedno miejsce na wszystkie sesje Code CLI i podagentów obu serwerów. Dane z istniejących odczytów (patrz `sessions-data.js`); strona pokazuje wyłącznie metadane, treści rozmowy
   nie ma w żadnym z odczytów. Lista to `filter-list` (szukaj, chipy, „N z M”, stan w adresie) z `data-table` (priorytet kolumn, sortowanie, zaznaczanie, wiersz rozwijany `?row=`, „Działania”);
   czynności tylko istniejące, przez okno `confirm` (pojedynczo albo zbiorczo jednym oknem). Stany ładowania i błędu daje `Resource`. */
Object.assign(OPISY.kolumny, {
  sessions: {
    stan: "Aktywna: proces działa i niedawno pracował. Bezczynna: proces działa, ale sesja czeka. Zakończona: procesu nie ma. Przy sesji urwanej, osieroconej albo przerwanej limitem stoi nazwa problemu.",
  },
});

/* ---------- Komórki ---------- */
function sessionsKindLabel(item) {
  if (item.kind === "agent") return "Podagent";
  const kind = RODZAJE_SESJI_CLAUDE[item.category] || RODZAJE_SESJI_CLAUDE.inne;
  return kind.tekst + (item.place ? " · " + item.place : "");
}

function sessionsStateBadge(item) {
  if (item.attention) return plakietka(item.attention === "token" || item.attention === "failed" ? "krytyczne" : "uwaga", SESSIONS_ATTENTION[item.attention], SESSIONS_ATTENTION_HINTS[item.attention]);
  return plakietka({ active: "ok", idle: "neutralna", ended: "info" }[item.state] || "neutralna", sessionsStateLabel(item.state), item.stateLabel || null);
}

function sessionsProjectCell(item) {
  if (!item.project) return null;
  const address = sessionsProjectAddress(item);
  return address ? sessionsTextLink(item.project, address) : item.project;
}

/* Identyfikator wiersza tabeli: serwer i identyfikator elementu (bez „|”, bo `?row=` dopuszcza tylko litery, cyfry i _ . : @ / + -). */
function sessionsRowId(item) {
  return item.server + ":" + item.id;
}

function sessionsNameCell(row) {
  const { item, depth } = row;
  const subline = item.kind === "agent"
    ? ["Podagent #" + item.number, item.subtitle, row.parent ? "sesja: " + row.parent : null].filter(Boolean).join(" · ")
    : [sessionsKindLabel(item), item.subtitle].filter(Boolean).join(" · ");
  return h("span", { klasa: ["sessions-nazwa", depth && "sessions-nazwa-podagent"], "data-poziom": depth ? String(depth) : null },
    depth ? h("span", { klasa: "sessions-wciecie", "aria-hidden": "true" }, "↳") : null,
    h("a", { klasa: "sessions-link", href: sessionsDetailAddress(item), "data-akcja": "session-open", etykieta: "Szczegóły: " + item.title }, item.title),
    h("span", { klasa: "sessions-podpis", opis: subline }, subline));
}

function sessionsTableRow(item, depth, parentTitles) {
  return { id: sessionsRowId(item), item, depth, parent: item.parentKey && parentTitles ? parentTitles.get(item.parentKey) || null : null };
}

function sessionsColumns(tab) {
  const tree = tab === "drzewo";
  const sortable = !tree;
  return [
    { id: "nazwa", label: "Nazwa", priority: 1, main: true, sortable, value: (r) => r.item.title, render: sessionsNameCell },
    { id: "stan", label: "Stan", priority: 1, sortable, value: (r) => SESSIONS_STATE_RANK[r.item.state], render: (r) => sessionsStateBadge(r.item) },
    { id: "projekt", label: "Projekt", priority: 2, sortable, value: (r) => r.item.project, render: (r) => sessionsProjectCell(r.item) },
    tab === "podagenci" ? { id: "rodzic", label: "Sesja", priority: 2, sortable, value: (r) => r.parent, render: (r) => r.parent } : null,
    { id: "serwer", label: "Serwer i konto", priority: 2, sortable, value: (r) => r.item.server, render: (r) => h("span", { klasa: "sessions-komorka" }, r.item.server, h("span", { klasa: "sessions-podpis", opis: "Konto: " + r.item.account }, r.item.account)) },
    { id: "aktywnosc", label: "Aktywność", priority: 2, sortable, value: (r) => r.item.lastActivity,
      render: (r) => (r.item.lastActivity ? h("span", { klasa: "sessions-komorka", opis: "Ostatnia aktywność: " + sessionsTime(r.item.lastActivity) + "." }, sessionsAge(r.item.lastActivity), h("span", { klasa: "sessions-podpis" }, sessionsDuration(r.item.durationS) ? "trwa " + sessionsDuration(r.item.durationS) : null)) : null) },
    { id: "koszt", label: "Koszt i model", priority: 2, sortable, numeric: true, value: (r) => r.item.costUsd,
      render: (r) => (r.item.costUsd !== null || r.item.model ? h("span", { klasa: "sessions-komorka" }, sessionsCost(r.item.costUsd) || "—", h("span", { klasa: "sessions-podpis", opis: "Model: " + r.item.model }, r.item.model)) : null) },
    { id: "zasoby", label: "Zasoby", priority: 3, sortable, numeric: true, value: (r) => r.item.memoryB,
      render: (r) => (r.item.memoryB !== null ? h("span", { klasa: "sessions-komorka" }, bajty(r.item.memoryB), h("span", { klasa: "sessions-podpis" }, ilosc(r.item.processes, "proces", "procesy", "procesów"))) : null) },
  ].filter(Boolean);
}

/* Szczegół w wierszu rozwijanym: najważniejsze fakty elementu i odnośnik do jego strony. */
function sessionsExpandBody(row) {
  const item = row.item;
  const project = sessionsProjectCell(item);
  return [
    factList({ key: "sesja-" + row.id, label: "Szczegóły: " + item.title, items: [
      { id: "serwer", label: "Serwer", value: item.server }, { id: "konto", label: "Konto", value: item.account },
      { id: "stan", label: "Stan", value: item.stateLabel || sessionsStateLabel(item.state), state: { level: item.attention ? "uwaga" : "neutralna", text: item.attention ? SESSIONS_ATTENTION[item.attention] : sessionsStateLabel(item.state) } },
      { id: "projekt", label: "Projekt", value: project }, { id: "katalog", label: "Katalog roboczy", value: item.dir, mono: true, copy: true },
      { id: "model", label: "Model", value: item.model }, { id: "koszt", label: "Koszt", value: sessionsCost(item.costUsd) },
      { id: "aktywnosc", label: "Ostatnia aktywność", value: sessionsTime(item.lastActivity) }, { id: "czas", label: "Czas trwania", value: sessionsDuration(item.durationS) },
    ] }),
    h("p", { klasa: "sessions-linki", klucz: "sesja|linki|" + row.id }, linkStrzalka("Strona " + (item.kind === "agent" ? "podagenta" : "sesji"), sessionsDetailAddress(item), "strona")),
  ];
}

/* ---------- Lista ---------- */
function sessionsListNotes(status, dataset, extras) {
  const notes = [];
  for (const e of status.listErrors) notes.push(komunikat("uwaga", "Serwer " + e.server + ": nie udało się pobrać listy sesji (" + e.text + "). Jego sesje nie są na liście."));
  for (const e of status.extrasErrors) notes.push(komunikat("info", "Serwer " + e.server + ": brak podagentów i kosztów (" + e.text + "). Sesje są na liście bez tych danych."));
  for (const server of dataset.servers) {
    const data = extras[server];
    if (!data) continue;
    if (data.costs && data.costs.available === false) notes.push(komunikat("info", "Serwer " + server + ": brak danych kosztów (agregacja kosztów jeszcze nie zapisała wyniku)."));
    else if (data.costs && data.costs.stale) notes.push(komunikat("info", "Serwer " + server + ": dane kosztów są nieaktualne (ostatnia agregacja: " + sessionsTime(data.costs.updated) + ")."));
    if (data.orders_available === false) notes.push(komunikat("info", "Serwer " + server + ": nie ma stanu agentów w tle, więc nie ma na nim podagentów."));
  }
  return notes;
}

function sessionsTabs(active, params, counts) {
  const address = (id) => zParametrami("#/sesje", { karta: id === "drzewo" ? null : id, q: params.q, f: params.f, sort: params.sort });
  return { label: "Karty strony Sesje", active, items: SESSIONS_TABS.map((tab) => ({ id: tab.id, label: tab.label, address: address(tab.id), count: counts[tab.id] })) };
}

function sessionsMoreActions(dataset) {
  const links = [{ id: "orders", label: "Centrum zleceń", href: sessionsOrdersAddress() }, { id: "costs", label: "Koszty", href: sessionsCostAddress() }];
  for (const server of dataset.servers) {
    links.push({ id: "areas-" + server, label: "Sesje Claude · " + server, href: adresObszaru(server, "sesje"), hint: "Obszar serwera" });
    links.push({ id: "agents-" + server, label: "Agenci · " + server, href: adresObszaru(server, "agenci"), hint: "Obszar serwera" });
  }
  return links;
}

/* Zasób widoku z odczytów strony: wczytywanie, gdy nic jeszcze nie przyszło, błąd, gdy żaden serwer nie dał listy, w pozostałych przypadkach gotowe (braki pojedynczych odczytów to uwagi nad listą). */
function sessionsResource(status, dataset, retry) {
  const resource = createResource({ source: "manual", isEmpty: () => false, data: dataset, fetchedAt: null });
  if (status.loading.length && !dataset.items.length) resource.state = "loading";
  else if (dataset.servers.length && status.listErrors.length === dataset.servers.length && !dataset.items.length) Object.assign(resource, { state: "error", data: null, error: { message: status.listErrors.map((e) => e.server + ": " + e.text).join("; "), code: null } });
  resource.reload = retry;
  return resource;
}

function sessionsList(tab, pool, dataset, extras) {
  const items = sessionsByActivity(pool);
  const parentTitles = new Map(dataset.sessions.map((s) => [s.key, s.title]));
  return filterList({
    key: "sessions-lista", items, label: "Filtry sesji", step: 25, emptyText: "Serwery nie mają teraz żadnych sesji.", text: sessionsSearchText, dimensions: sessionsFilterDimensions(pool, dataset.servers),
    render: (visible) => {
      const entries = tab === "drzewo" ? sessionsTreeRows(visible) : visible.map((item) => ({ item, depth: 0 }));
      return dataTable({
        key: "sessions-tabela", label: tab === "podagenci" ? "Podagenci" : "Sesje Code CLI i podagenci", rows: entries.map(({ item, depth }) => sessionsTableRow(item, depth, tab === "podagenci" ? parentTitles : null)),
        columns: sessionsColumns(tab), rowLabel: (r) => r.item.title, select: true, emptyText: "Serwery nie mają teraz żadnych sesji.",
        bulk: (chosen) => sessionsBulkActions(chosen, extras), actions: (r) => sessionsTableActions(r.item, extras),
        expand: { what: "szczegóły elementu", height: 160, load: () => Promise.resolve({ ready: true }), render: (r) => sessionsExpandBody(r) },
      });
    },
  });
}

export function sessionsView(t) {
  const params = t && t.parametry ? t.parametry : {};
  const tab = sessionsParseTab(params.karta);
  const base = {
    tytul: "Sesje" + (tab === "drzewo" ? "" : " · " + SESSIONS_TABS.find((x) => x.id === tab).label), kicker: topicLabelOfRoute("sessions"), h1: "Sesje", lead: "Sesje Code CLI i podagenci obu serwerów: stan, projekt, model, koszt i czynności.",
    refresh: () => sessionsEnsure(true), freshness: { at: sessionsFetchedAt(), source: "manual", connected: serviceConnected() },
  };
  if (!serviceConnected()) return Object.assign(base, { tresc: [komunikat("info", "Sesje są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  sessionsEnsure(false);
  const status = sessionsStatus();
  const dataset = sessionsDataset();
  const retry = () => { sessionsEnsure(true); };
  const resource = sessionsResource(status, dataset, retry);
  if (resource.state !== "ready") return Object.assign(base, { tresc: [resourceView(resource, { key: "sessions", what: "sesje i podagentów", height: 240, onRetry: retry })] });
  const extras = sessionsExtras();
  const pool = tab === "sesje" ? dataset.sessions : (tab === "podagenci" ? dataset.agents : dataset.items);
  const stats = sessionsStats(dataset.items);
  const counts = { drzewo: dataset.items.length, sesje: dataset.sessions.length, podagenci: dataset.agents.length };
  const notes = sessionsListNotes(status, dataset, extras);
  if (dataset.skippedProcesses) notes.push(h("p", { klasa: "k-maly przyciszone", klucz: "sessions|pominiete" }, "Pominięto " + ilosc(dataset.skippedProcesses, "proces podagenta", "procesy podagentów", "procesów podagentów") + " bez własnego zapisu: to ci sami podagenci, co w danych zleceń."));
  return Object.assign(base, {
    tabs: sessionsTabs(tab, params, counts), actions: { more: sessionsMoreActions(dataset) },
    statystyki: [
      { etykieta: "Sesje", wartosc: stats.sessions, kontekst: "na " + ilosc(dataset.servers.length, "serwerze", "serwerach", "serwerach") },
      { etykieta: "Aktywne", wartosc: stats.active, kontekst: stats.idle + " bezczynnych", opis: OPISY.kolumny.sessions.stan }, { etykieta: "Wymaga uwagi", wartosc: stats.attention, kontekst: "urwane, osierocone, limit, błąd" },
      { etykieta: "Podagenci pracują", wartosc: stats.workingAgents, kontekst: "z " + stats.agents, adres: sessionsOrdersAddress() },
      { etykieta: "Koszt sesji", wartosc: stats.costKnown ? sessionsCost(stats.costUsd) : "—", slowna: true, kontekst: stats.costKnown ? "z " + ilosc(stats.costKnown, "sesji", "sesji", "sesji") + " ze znanym kosztem" : "brak danych", adres: sessionsCostAddress() },
      { etykieta: "Pamięć", wartosc: bajty(stats.memoryB), slowna: true, kontekst: "działających sesji" },
    ],
    tresc: [h("div", { klasa: "sessions-tresc", klucz: "sessions|tresc|" + tab }, notes,
      section({ key: "sessions-lista", title: tab === "podagenci" ? "Podagenci" : "Sesje i podagenci", subtitle: "Tytuł prowadzi do szczegółów; zaznaczone pozycje obsługuje jedno okno potwierdzenia." },
        resourceView(resource, { key: "sessions", what: "sesje i podagentów", height: 240, onRetry: retry, render: () => sessionsList(tab, pool, dataset, extras) })))],
  });
}

/* ---------- Szczegóły ---------- */
function sessionsStepsSection(item) {
  if (!sessionsStepsSupported(item)) return null;
  sessionsLoadSteps(item, false);
  const entry = sessionsStepsEntry(item);
  const resource = zasobZWpisu(entry, () => sessionsLoadSteps(item, true));
  return section({ key: "sessions-kroki", title: "Ostatnie kroki", subtitle: "Tylko metadane: rodzaj kroku, nazwa narzędzia i czas. Treści rozmowy i wyniki narzędzi nie są pokazywane." },
    resourceView(resource, { key: "sessions-kroki", what: "ostatnie kroki", height: 160, onRetry: () => sessionsLoadSteps(item, true), render: (data) => [
      dataTable({
        key: "sessions-kroki", label: "Ostatnie kroki", rowLabel: (r) => r.text, emptyText: "Brak kroków w tym fragmencie.",
        rows: tablica(data.steps).map((step, index) => ({ id: String(index), text: sessionsStepsText(step), time: step.time, note: [step.subagent ? "podagent" : null, step.error ? "wynik z błędem" : null].filter(Boolean).join(", ") || null })),
        columns: [
          { id: "czas", label: "Czas", priority: 1, main: true, render: (r) => (r.time ? sessionsTime(r.time) : "—") },
          { id: "krok", label: "Krok", priority: 1, render: (r) => r.text },
          { id: "uwagi", label: "Uwagi", priority: 2, render: (r) => r.note },
        ],
      }),
      data.earlier ? h("p", { klasa: "k-maly przyciszone", klucz: "sessions|kroki|wczesniej" }, "Są też wcześniejsze kroki (pokazano ostatnie " + tablica(data.steps).length + ").") : null,
    ] }));
}

function sessionsAgentsSection(item, extras) {
  if (!item.agents.length) return null;
  const rows = item.agents.map((agent) => sessionsTableRow(agent, 0, null));
  return section({ key: "sessions-podagenci", title: "Podagenci", subtitle: ilosc(item.agents.length, "podagent", "podagenci", "podagentów") + " tej sesji z danych zleceń.", actions: linkStrzalka("Centrum zleceń", sessionsOrdersAddress(), "zlecenia") },
    dataTable({
      key: "sessions-podagenci", label: "Podagenci sesji", rows, rowLabel: (r) => r.item.title, emptyText: "Ta sesja nie ma podagentów.",
      columns: [
        { id: "nazwa", label: "Podagent", priority: 1, main: true, render: sessionsNameCell },
        { id: "stan", label: "Stan", priority: 1, render: (r) => sessionsStateBadge(r.item) },
        { id: "aktywnosc", label: "Aktywność", priority: 2, render: (r) => (r.item.lastActivity ? sessionsAge(r.item.lastActivity) : null) },
        { id: "koszt", label: "Koszt", priority: 3, numeric: true, render: (r) => sessionsCost(r.item.costUsd) },
        { id: "model", label: "Model", priority: 3, render: (r) => r.item.model },
        { id: "czas", label: "Czas", priority: 4, numeric: true, render: (r) => sessionsDuration(r.item.durationS) },
      ],
      actions: (r) => ({ main: null, more: sessionsItemActions(r.item, extras) }),
    }));
}

function sessionsFactItems(rows) {
  return rows.filter((r) => r && r[1] !== null && r[1] !== undefined && r[1] !== "").map((r) => ({ id: r[0], label: r[0], value: r[1], mono: r[2] === "mono" }));
}

function sessionsDetailFacts(item, dataset) {
  const parent = item.parentKey ? dataset.sessions.find((s) => s.key === item.parentKey) : null;
  const project = sessionsProjectCell(item);
  if (item.kind === "agent") {
    return sessionsFactItems([
      ["Serwer", item.server], ["Konto", item.account], ["Sesja nadrzędna", parent ? sessionsTextLink(parent.title, sessionsDetailAddress(parent)) : (item.parentId ? "poza listą (" + String(item.parentId).slice(0, 8) + ")" : null)],
      ["Numer", "#" + item.number], ["Opis", item.title], ["Stan", item.stateLabel || sessionsStateLabel(item.state)], ["Projekt", project], ["Model", item.model], ["Początek", sessionsTime(item.started)],
      ["Ostatnia aktywność", sessionsTime(item.lastActivity)], ["Czas trwania", sessionsDuration(item.durationS)], ["Tury", item.turns !== null ? item.turns + (item.maxTurns ? " z " + item.maxTurns : "") : null],
      ["Koszt", sessionsCost(item.costUsd) ? sessionsCost(item.costUsd) + (item.budgetUsd ? " z budżetu " + sessionsCost(item.budgetUsd) : "") : null], ["Zlecenie", item.order, "mono"],
    ]);
  }
  const working = item.agents.filter((a) => a.state === "active").length;
  return sessionsFactItems([
    ["Serwer", item.server], ["Konto", item.account], ["Rodzaj", sessionsKindLabel(item)], ["Stan", sessionsStateLabel(item.state) + (item.attention ? " · " + SESSIONS_ATTENTION[item.attention] : "")], ["Projekt", project],
    ["Katalog roboczy", item.dir, "mono"], ["Model", item.model], ["Wersja Code CLI", item.version], ["Początek", sessionsTime(item.started)], ["Ostatnia aktywność", sessionsTime(item.lastActivity)],
    ["Czas trwania", sessionsDuration(item.durationS)], ["Identyfikator", item.identifier, "mono"], ["Katalog sesji", item.sessionDir, "mono"], ["Na dysku", bajty(item.sizeB)],
    ["Proces", item.pid ? "PID " + item.pid + " · " + ilosc(item.processes, "proces", "procesy", "procesów") + " · " + (bajty(item.memoryB) || "—") : "nie działa"],
    ["Koszt", sessionsCost(item.costUsd) ? sessionsCost(item.costUsd) + (item.subagentsUsd ? " (w tym podagenci " + sessionsCost(item.subagentsUsd) + ")" : "") : null], ["Tury", item.turns],
    ["Podagenci", item.agents.length ? item.agents.length + (working ? " (" + working + " pracuje)" : "") : null],
  ]);
}

function sessionsDetailLinks(item) {
  const links = [];
  const project = sessionsProjectAddress(item);
  const git = sessionsGitAddress(item);
  if (project) links.push(sessionsLink("Projekt", project, "Strona projektu " + item.project + ".", "link|projekt"));
  if (git) links.push(sessionsLink("Git klonu", git, "Zmiany i commity klonu, w którym pracuje sesja.", "link|git"));
  if (item.dir && item.dir.startsWith("/")) {
    links.push(sessionsLink("Terminal", adresTerminala(item.server, { katalog: item.dir }), "Otwiera terminal serwera " + item.server + " w katalogu roboczym sesji.", "link|terminal"));
    links.push(sessionsLink("Katalog projektu", adresPlikow(item.server, item.dir), "Otwiera katalog roboczy w eksploratorze plików.", "link|katalog"));
  }
  if (item.sessionDir) links.push(sessionsLink("Katalog sesji", adresPlikow(item.server, item.sessionDir), "Opis, notatki robocze i transkrypt w eksploratorze plików.", "link|katalog-sesji"));
  links.push(sessionsLink("Koszty", sessionsCostAddress(), "Zużycie kont modelu i sesji.", "link|koszty"));
  if (item.kind === "agent" || item.agents.length) links.push(sessionsLink("Centrum zleceń", sessionsOrdersAddress(), "Podagenci w tle i zlecenia.", "link|zlecenia"));
  if (item.row && item.row.proces) links.push(sessionsLink("Proces sesji", adresSesji(item.server, item.row.proces), "Szczegóły procesu w obszarze Sesje Claude serwera.", "link|proces"));
  links.push(sessionsLink("Obszar serwera", adresObszaru(item.server, "sesje"), "Sesje Claude na serwerze " + item.server + ".", "link|obszar"));
  return section({ key: "sessions-linki", title: "Powiązane", subtitle: "Projekt, Git, terminal, pliki i koszty tej sesji." }, h("p", { klasa: "sessions-linki", klucz: "sessions|linki" }, links));
}

export function sessionView(t) {
  const id = t.id;
  const server = t.parametry && t.parametry.serwer ? t.parametry.serwer : null;
  const kind = sessionsKindOfId(id);
  const base = { tytul: id, okruszek: id, kicker: topicLabelOfRoute("session"), h1: id, h1Dlugi: true, lead: "Metadane, podagenci i ostatnie kroki.", refresh: () => sessionsEnsure(true) };
  if (!serviceConnected()) return Object.assign(base, { tresc: [komunikat("info", "Sesja jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")] });
  sessionsEnsure(false);
  Object.assign(base, { freshness: { at: sessionsFetchedAt(), source: "manual", connected: true } });
  const status = sessionsStatus();
  const dataset = sessionsDataset();
  const item = kind ? sessionsFindItem(dataset.items, id, server) : null;
  if (!item) {
    if (status.loading.length) return Object.assign(base, { tresc: [resourceView(sessionsResource(status, dataset, () => sessionsEnsure(true)), { key: "sessions-szczegoly", what: "sesje", height: 240 })] });
    return Object.assign(base, { tresc: [komunikat("info", "Nie ma takiej sesji ani podagenta" + (server ? " na serwerze " + server : "") + ": mogły zakończyć się albo zostać usunięte.", linkStrzalka("Wróć do listy sesji", "#/sesje"))] });
  }
  const extras = sessionsExtras();
  const actions = sessionsItemActions(item, extras);
  const terminal = item.dir && item.dir.startsWith("/") ? { id: "terminal", label: "Terminal", href: adresTerminala(item.server, { katalog: item.dir }), opis: "Otwiera terminal serwera w katalogu roboczym sesji (nic nie uruchamia)." } : null;
  const kindLabel = sessionsKindLabel(item);
  return Object.assign(base, {
    tytul: item.title, okruszek: item.title, h1: item.title, kicker: topicLabelOfRoute("session"), lead: kindLabel + (item.subtitle ? " — " + item.subtitle : "") + ".", plakietka: sessionsStateBadge(item),
    refresh: () => { sessionsEnsure(true); sessionsLoadSteps(item, true); },
    actions: { main: terminal, more: actions },
    statystyki: [
      { etykieta: "Stan", wartosc: item.attention ? SESSIONS_ATTENTION[item.attention] : sessionsStateLabel(item.state), slowna: true, kontekst: item.attention ? sessionsStateLabel(item.state) : null },
      { etykieta: "Koszt", wartosc: sessionsCost(item.costUsd) || "—", slowna: true, kontekst: item.model ? "model " + item.model : "model nieznany", adres: sessionsCostAddress() },
      { etykieta: "Czas", wartosc: sessionsDuration(item.durationS) || "—", slowna: true, kontekst: item.lastActivity ? "ostatnio " + (sessionsAge(item.lastActivity) || "—") : null },
      { etykieta: item.kind === "agent" ? "Tury" : "Podagenci", wartosc: item.kind === "agent" ? (item.turns === null ? "—" : item.turns) : item.agents.length, kontekst: item.kind === "agent" ? null : item.agents.filter((a) => a.state === "active").length + " pracuje" },
    ],
    tresc: [h("div", { klasa: "sessions-tresc", klucz: "sessions|szczegoly|" + item.key }, sessionsListNotes(status, dataset, extras),
      section({ key: "sessions-metadane", title: "Metadane" }, factList({ key: "sesja-metadane", label: "Metadane: " + item.title, items: sessionsDetailFacts(item, dataset) })),
      sessionsAgentsSection(item, extras), sessionsStepsSection(item), sessionsDetailLinks(item))],
  });
}
