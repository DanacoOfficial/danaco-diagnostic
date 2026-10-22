import { h } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { bajty, ilosc, tablica } from "../../wspolne/formatowanie.js";
import { adresObszaru, adresPlikow, adresSesji, zParametrami } from "../../wspolne/trasy.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { serviceConnected } from "../../wspolne/service-connection.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { plakietka } from "../plakietka/plakietka.js";
import { drugaLinia, linkWiersza, tabela } from "../tabela/tabela.js";
import { tabelaStopniowa } from "../lista-stopniowa/lista-stopniowa.js";
import { zaznaczanie } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";
import { adresTerminala } from "../terminal/terminal.js";
import { RODZAJE_SESJI_CLAUDE } from "../sesje-claude/sesje-claude.js";
import {
  SESSIONS_ATTENTION, SESSIONS_ATTENTION_HINTS, SESSIONS_SORTS, SESSIONS_TABS, sessionsCost, sessionsCostAddress, sessionsDetailAddress, sessionsDuration, sessionsFilter, sessionsFilterOptions,
  sessionsFindItem, sessionsGitAddress, sessionsKindOfId, sessionsOrdersAddress, sessionsParseFilter, sessionsParseSort, sessionsParseTab, sessionsProjectAddress, sessionsSort, sessionsStateLabel,
  sessionsStats, sessionsStepsText, sessionsTreeRows,
} from "./sessions-model.js";
import { sessionsDataset, sessionsEnsure, sessionsExtras, sessionsFetchedAt, sessionsLoadSteps, sessionsStatus, sessionsStepsEntry, sessionsStepsSupported } from "./sessions-data.js";
import { sessionsBulkActions, sessionsItemActions, sessionsRowActions, sessionsSelectionElement } from "./sessions-actions.js";
import { sessionsAge, sessionsChangeQuery, sessionsFacts, sessionsFilterBar, sessionsLink, sessionsQuery, sessionsTextLink, sessionsTime } from "./sessions-ui.js";

/* ---------- Sesje: lista `#/sesje` (karty w `?karta=`: drzewo, sesje, podagenci) i szczegóły `#/sesje/:id` (serwer w `?serwer=`) ----------
   Jedno miejsce na wszystkie sesje Code CLI i podagentów obu serwerów. Dane z istniejących odczytów (patrz `sessions-data.js`); strona pokazuje wyłącznie metadane, treści rozmów
   nie ma w żadnym z odczytów. Czynności tylko istniejące, przez okno potwierdzenia (pojedynczo albo zbiorczo jednym oknem). */
Object.assign(OPISY.kolumny, {
  sessions: {
    nazwa: "Tytuł sesji (nazwa nadana w aplikacji albo cel z jej opisu) albo opis podagenta; tytuł prowadzi do szczegółów. Treść rozmowy nie jest pokazywana.",
    stan: "Aktywna: proces działa i niedawno pracował. Bezczynna: proces działa, ale sesja czeka. Zakończona: procesu nie ma. Przy sesji urwanej, osieroconej albo przerwanej limitem stoi nazwa problemu.",
    projekt: "Projekt z katalogu roboczego sesji (katalog w danaco-projects).", model: "Model, na który przypadła największa część kosztu sesji (z danych kosztów).",
    serwer: "Serwer, na którym jest sesja albo podagent, a pod nim konto systemowe, na którym działa albo zapisała się sesja.",
    aktywnosc: "Kiedy sesja albo podagent ostatnio coś zapisał lub zrobił, a pod spodem czas trwania (od początku do ostatniej aktywności; działająca sesja: do teraz).",
    zasoby: "Pamięć RAM procesu działającej sesji razem z programami, które uruchomiła, i liczba procesów. Zakończona sesja nie ma zasobów.",
    koszt: "Koszt sesji z agregacji kosztów serwera; w kosztach podagenta — koszt z jego danych. Pusto, gdy koszt nie jest znany.", akcja: "Zakończ kończy proces sesji, Usuń przenosi zapisaną sesję do kosza, Zatrzymaj zatrzymuje podagenta. Każda czynność ma okno potwierdzenia.",
    rodzic: "Sesja, która uruchomiła podagenta.",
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
  return { tresc: address ? sessionsTextLink(item.project, address) : item.project, opis: item.dir ? "Katalog: " + item.dir : null };
}

function sessionsNameCell(item, depth, parentTitle) {
  const subline = item.kind === "agent"
    ? ["Podagent #" + item.number, item.subtitle, parentTitle ? "sesja: " + parentTitle : null].filter(Boolean).join(" · ")
    : [sessionsKindLabel(item), item.subtitle].filter(Boolean).join(" · ");
  return { tresc: h("span", { klasa: ["sessions-nazwa", depth && "sessions-nazwa-podagent"] },
    depth ? h("span", { klasa: "sessions-wciecie", "aria-hidden": "true" }, "↳") : null,
    linkWiersza(item.title, sessionsDetailAddress(item), "Szczegóły: " + item.title), drugaLinia(subline, false, subline)) };
}

function sessionsRows(entries, extras, selection, parentTitles) {
  return entries.map(({ item, depth }, index) => {
    const row = {
      klucz: item.key, klasa: depth ? "sessions-wiersz-podagent" : null,
      komorki: {
        nazwa: sessionsNameCell(item, depth, parentTitles ? parentTitles.get(item.parentKey) : null),
        stan: { tresc: sessionsStateBadge(item) }, projekt: sessionsProjectCell(item), model: item.model,
        serwer: { tresc: h("span", { klasa: "sessions-komorka" }, item.server, drugaLinia(item.account, false, "Konto: " + item.account)) },
        aktywnosc: item.lastActivity ? { tresc: h("span", { klasa: "sessions-komorka" }, sessionsAge(item.lastActivity), drugaLinia(sessionsDuration(item.durationS) ? "trwa " + sessionsDuration(item.durationS) : null, false)),
          opis: "Ostatnia aktywność: " + sessionsTime(item.lastActivity) + "." } : null,
        zasoby: item.memoryB !== null ? { tresc: h("span", { klasa: "sessions-komorka" }, bajty(item.memoryB), drugaLinia(ilosc(item.processes, "proces", "procesy", "procesów"), false)) } : null,
        koszt: item.costUsd !== null || item.model ? { tresc: h("span", { klasa: "sessions-komorka" }, sessionsCost(item.costUsd) || "—", drugaLinia(item.model, false, "Model: " + item.model)) } : null, akcja: sessionsRowActions(item, extras), rodzic: item.parentKey && parentTitles ? parentTitles.get(item.parentKey) || null : null,
      },
    };
    row.komorki.wybor = selection.komorka(selection.elementy[index]);
    return row;
  });
}

function sessionsColumns(selection, withParent) {
  return [
    selection.kolumna, { id: "nazwa", naglowek: "Nazwa", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "projekt", naglowek: "Projekt", priorytet: 2 },
    withParent ? { id: "rodzic", naglowek: "Sesja", priorytet: 2 } : null, { id: "serwer", naglowek: "Serwer i konto", priorytet: 2 }, { id: "aktywnosc", naglowek: "Aktywność", priorytet: 2 },
    { id: "koszt", naglowek: "Koszt i model", priorytet: 2 }, { id: "zasoby", naglowek: "Zasoby", priorytet: 2 },
    { id: "akcja", naglowek: "Działanie", akcja: true },
  ].filter(Boolean);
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

function sessionsTabs(active, query, counts) {
  const address = (id) => zParametrami("#/sesje", { karta: id === "drzewo" ? null : id, q: query.q, filtr: query.filtr, sort: query.sort });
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

export function sessionsView(t) {
  const query = sessionsQuery(t);
  const tab = sessionsParseTab(query.karta);
  const base = {
    tytul: "Sesje" + (tab === "drzewo" ? "" : " · " + SESSIONS_TABS.find((x) => x.id === tab).label), kicker: "Agenci", h1: "Sesje", lead: "Sesje Code CLI i podagenci obu serwerów: stan, projekt, model, koszt i czynności.",
    refresh: () => sessionsEnsure(true), freshness: { at: sessionsFetchedAt(), source: "manual", connected: serviceConnected() },
  };
  if (!serviceConnected()) return Object.assign(base, { tresc: [komunikat("info", "Sesje są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  sessionsEnsure(false);
  const status = sessionsStatus();
  const dataset = sessionsDataset();
  const retry = () => { sessionsEnsure(true); };
  if (status.loading.length && !dataset.items.length) return Object.assign(base, { tresc: [ladowanie("Wczytuję sesje i podagentów (" + status.loading.join(", ") + ")…", "sessions|ladowanie")] });
  if (status.listErrors.length === dataset.servers.length && !dataset.items.length) return Object.assign(base, { tresc: [bladPobierania(status.listErrors.map((e) => e.server + ": " + e.text).join("; "), retry, "sessions|blad")] });
  const extras = sessionsExtras();
  const filter = sessionsParseFilter(query.filtr);
  const sortId = sessionsParseSort(query.sort);
  const pool = tab === "sesje" ? dataset.sessions : (tab === "podagenci" ? dataset.agents : dataset.items);
  const visible = sessionsSort(sessionsFilter(pool, query), sortId);
  const entries = tab === "drzewo" ? sessionsTreeRows(visible) : visible.map((item) => ({ item, depth: 0 }));
  const parentTitles = new Map(dataset.sessions.map((s) => [s.key, s.title]));
  const elements = entries.map(({ item }) => sessionsSelectionElement(item, extras));
  const selection = zaznaczanie("sessions|zh", {
    etykieta: "sesje i podagentów", elementy: elements, akcje: sessionsBulkActions(extras), nazwaPliku: "sesje",
    kolumnyCsv: ["Nazwa", "Serwer", "Konto", "Projekt", "Model", "Stan", "Koszt", "Pamięć"],
  });
  selection.elementy = elements;
  const stats = sessionsStats(dataset.items);
  const options = sessionsFilterOptions(pool, dataset.servers);
  const bar = sessionsFilterBar({ key: "sessions", search: "Szukaj sesji, projektu, konta, modelu, katalogu", query, filter, options, sorts: SESSIONS_SORTS, sort: sortId });
  const counts = { drzewo: dataset.items.length, sesje: dataset.sessions.length, podagenci: dataset.agents.length };
  const notes = sessionsListNotes(status, dataset, extras);
  if (dataset.skippedProcesses) notes.push(h("p", { klasa: "k-maly przyciszone", klucz: "sessions|pominiete" }, "Pominięto " + ilosc(dataset.skippedProcesses, "proces podagenta", "procesy podagentów", "procesów podagentów") + " bez własnego zapisu: to ci sami podagenci, co w danych zleceń."));
  const clear = h("button", { type: "button", klasa: "link-strzalka", onclick: () => sessionsChangeQuery({ q: "", filtr: "" }) }, "Wyczyść filtr");
  return Object.assign(base, {
    tabs: sessionsTabs(tab, query, counts), actions: { more: sessionsMoreActions(dataset) },
    statystyki: [
      { etykieta: "Sesje", wartosc: stats.sessions, kontekst: "na " + ilosc(dataset.servers.length, "serwerze", "serwerach", "serwerach") },
      { etykieta: "Aktywne", wartosc: stats.active, kontekst: stats.idle + " bezczynnych", opis: OPISY.kolumny.sessions.stan }, { etykieta: "Wymaga uwagi", wartosc: stats.attention, kontekst: "urwane, osierocone, limit, błąd" },
      { etykieta: "Podagenci pracują", wartosc: stats.workingAgents, kontekst: "z " + stats.agents, adres: sessionsOrdersAddress() },
      { etykieta: "Koszt sesji", wartosc: stats.costKnown ? sessionsCost(stats.costUsd) : "—", slowna: true, kontekst: stats.costKnown ? "z " + ilosc(stats.costKnown, "sesji", "sesji", "sesji") + " ze znanym kosztem" : "brak danych", adres: sessionsCostAddress() },
      { etykieta: "Pamięć", wartosc: bajty(stats.memoryB), slowna: true, kontekst: "działających sesji" },
    ],
    tresc: [h("div", { klasa: "sessions-tresc", klucz: "sessions|tresc|" + tab }, notes, bar, selection.pasek(), blok({ klucz: "sessions-lista" }, h("div", { klucz: "lista|sessions-tabela", "data-lista": "sessions-tabela" }, tabelaStopniowa({
      id: "sessions-tabela", rejestr: "sessions", etykieta: tab === "podagenci" ? "Podagenci" : "Sesje Code CLI i podagenci", start: 25, krok: 50,
      kolumny: sessionsColumns(selection, tab === "podagenci"), wiersze: sessionsRows(entries, extras, selection, tab === "podagenci" ? parentTitles : null),
      pusty: pool.length ? ["Nic nie pasuje do filtrów. ", clear] : "Serwery nie mają teraz żadnych sesji.",
    }))))],
  });
}

/* ---------- Szczegóły ---------- */
function sessionsStepsBlock(item) {
  if (!sessionsStepsSupported(item)) return null;
  sessionsLoadSteps(item, false);
  const entry = sessionsStepsEntry(item);
  const data = entry.dane;
  let content;
  if (data) {
    content = tabela({
      id: "sessions-tabela-krokow", rejestr: "sessionsKroki", etykieta: "Ostatnie kroki", zaznaczanie: false,
      kolumny: [{ id: "czas", naglowek: "Czas", glowna: true }, { id: "krok", naglowek: "Krok" }, { id: "uwagi", naglowek: "Uwagi", priorytet: 2 }],
      wiersze: tablica(data.steps).map((step, index) => ({ klucz: String(index), komorki: {
        czas: step.time ? sessionsTime(step.time) : "—", krok: sessionsStepsText(step), uwagi: [step.subagent ? "podagent" : null, step.error ? "wynik z błędem" : null].filter(Boolean).join(", ") || null,
      } })),
      pusty: "Brak kroków w tym fragmencie.",
    });
  } else if (entry.blad) content = komunikat("uwaga", entry.blad);
  else content = ladowanie("Pobieram ostatnie kroki…", "sessions|kroki|ladowanie");
  return blok({ klucz: "sessions-kroki", tytul: "Ostatnie kroki", podtytul: "Tylko metadane: rodzaj kroku, nazwa narzędzia i czas. Treści rozmowy i wyniki narzędzi nie są pokazywane." }, content,
    data && data.earlier ? h("p", { klasa: "k-maly przyciszone", klucz: "sessions|kroki|wczesniej" }, "Są też wcześniejsze kroki (pokazano ostatnie " + tablica(data.steps).length + ").") : null);
}

function sessionsAgentsBlock(item, extras) {
  if (!item.agents.length) return null;
  return blok({ klucz: "sessions-podagenci", tytul: "Podagenci", podtytul: ilosc(item.agents.length, "podagent", "podagenci", "podagentów") + " tej sesji z danych zleceń.", link: { tekst: "Centrum zleceń", adres: sessionsOrdersAddress() } },
    tabela({
      id: "sessions-tabela-podagentow", rejestr: "sessions", etykieta: "Podagenci sesji", zaznaczanie: false,
      kolumny: [{ id: "nazwa", naglowek: "Podagent", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "aktywnosc", naglowek: "Aktywność", priorytet: 2 }, { id: "koszt", naglowek: "Koszt", liczba: true, priorytet: 3 },
        { id: "model", naglowek: "Model", priorytet: 3 }, { id: "czas", naglowek: "Czas", liczba: true, priorytet: 4 }, { id: "akcja", naglowek: "Działanie", akcja: true }],
      wiersze: item.agents.map((agent) => ({ klucz: agent.key, komorki: {
        nazwa: sessionsNameCell(agent, 0, null), stan: { tresc: sessionsStateBadge(agent) }, aktywnosc: agent.lastActivity ? sessionsAge(agent.lastActivity) : null, koszt: sessionsCost(agent.costUsd), model: agent.model,
        czas: sessionsDuration(agent.durationS), akcja: sessionsRowActions(agent, extras),
      } })),
      pusty: "Ta sesja nie ma podagentów.",
    }));
}

function sessionsDetailFacts(item, dataset) {
  const parent = item.parentKey ? dataset.sessions.find((s) => s.key === item.parentKey) : null;
  const project = item.project ? (sessionsProjectAddress(item) ? sessionsTextLink(item.project, sessionsProjectAddress(item)) : item.project) : null;
  if (item.kind === "agent") {
    return sessionsFacts("sessions|fakty", [
      ["Serwer", item.server], ["Konto", item.account], ["Sesja nadrzędna", parent ? sessionsTextLink(parent.title, sessionsDetailAddress(parent)) : (item.parentId ? "poza listą (" + String(item.parentId).slice(0, 8) + ")" : null)],
      ["Numer", "#" + item.number], ["Opis", item.title], ["Stan", item.stateLabel || sessionsStateLabel(item.state)], ["Projekt", project], ["Model", item.model], ["Początek", sessionsTime(item.started)],
      ["Ostatnia aktywność", sessionsTime(item.lastActivity)], ["Czas trwania", sessionsDuration(item.durationS)], ["Tury", item.turns !== null ? item.turns + (item.maxTurns ? " z " + item.maxTurns : "") : null],
      ["Koszt", sessionsCost(item.costUsd) ? sessionsCost(item.costUsd) + (item.budgetUsd ? " z budżetu " + sessionsCost(item.budgetUsd) : "") : null], ["Zlecenie", item.order, "mono"],
    ]);
  }
  const working = item.agents.filter((a) => a.state === "active").length;
  return sessionsFacts("sessions|fakty", [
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
  return blok({ klucz: "sessions-linki", tytul: "Powiązane", podtytul: "Projekt, Git, terminal, pliki i koszty tej sesji." }, h("p", { klasa: "sessions-linki", klucz: "sessions|linki" }, links));
}

export function sessionView(t) {
  const id = t.id;
  const server = t.parametry && t.parametry.serwer ? t.parametry.serwer : null;
  const kind = sessionsKindOfId(id);
  const base = { tytul: id, okruszek: id, kicker: "Agenci", h1: id, h1Dlugi: true, lead: "Metadane, podagenci i ostatnie kroki.", refresh: () => sessionsEnsure(true) };
  if (!serviceConnected()) return Object.assign(base, { tresc: [komunikat("info", "Sesja jest dostępna, gdy strona ma połączenie z usługą diagnostyki.")] });
  sessionsEnsure(false);
  Object.assign(base, { freshness: { at: sessionsFetchedAt(), source: "manual", connected: true } });
  const status = sessionsStatus();
  const dataset = sessionsDataset();
  const item = kind ? sessionsFindItem(dataset.items, id, server) : null;
  if (!item) {
    if (status.loading.length) return Object.assign(base, { tresc: [ladowanie("Wczytuję sesje (" + status.loading.join(", ") + ")…", "sessions|szczegoly|ladowanie")] });
    return Object.assign(base, { tresc: [komunikat("info", "Nie ma takiej sesji ani podagenta" + (server ? " na serwerze " + server : "") + ": mogły zakończyć się albo zostać usunięte.", linkStrzalka("Wróć do listy sesji", "#/sesje"))] });
  }
  const extras = sessionsExtras();
  const actions = sessionsItemActions(item, extras);
  const terminal = item.dir && item.dir.startsWith("/") ? { id: "terminal", label: "Terminal", href: adresTerminala(item.server, { katalog: item.dir }), opis: "Otwiera terminal serwera w katalogu roboczym sesji (nic nie uruchamia)." } : null;
  const kindLabel = sessionsKindLabel(item);
  return Object.assign(base, {
    tytul: item.title, okruszek: item.title, h1: item.title, kicker: "Agenci", lead: kindLabel + (item.subtitle ? " — " + item.subtitle : "") + ".", plakietka: sessionsStateBadge(item),
    refresh: () => { sessionsEnsure(true); sessionsLoadSteps(item, true); },
    actions: { main: terminal, more: actions },
    statystyki: [
      { etykieta: "Stan", wartosc: item.attention ? SESSIONS_ATTENTION[item.attention] : sessionsStateLabel(item.state), slowna: true, kontekst: item.attention ? sessionsStateLabel(item.state) : null },
      { etykieta: "Koszt", wartosc: sessionsCost(item.costUsd) || "—", slowna: true, kontekst: item.model ? "model " + item.model : "model nieznany", adres: sessionsCostAddress() },
      { etykieta: "Czas", wartosc: sessionsDuration(item.durationS) || "—", slowna: true, kontekst: item.lastActivity ? "ostatnio " + (sessionsAge(item.lastActivity) || "—") : null },
      { etykieta: item.kind === "agent" ? "Tury" : "Podagenci", wartosc: item.kind === "agent" ? (item.turns === null ? "—" : item.turns) : item.agents.length, kontekst: item.kind === "agent" ? null : item.agents.filter((a) => a.state === "active").length + " pracuje" },
    ],
    tresc: [h("div", { klasa: "sessions-tresc", klucz: "sessions|szczegoly|" + item.key }, sessionsListNotes(status, dataset, extras), blok({ klucz: "sessions-metadane", tytul: "Metadane" }, sessionsDetailFacts(item, dataset)),
      sessionsAgentsBlock(item, extras), sessionsStepsBlock(item), sessionsDetailLinks(item))],
  });
}
