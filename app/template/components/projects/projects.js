// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { topicLabelOfRoute } from "../../common/route-registry.js";
import { ilosc, tablica } from "../../common/formatting.js";
import { hasData, resourceFreshness } from "../../common/resource-model.js";
import { serviceConnected } from "../../common/service-connection.js";
import { dataTable } from "../data-table/data-table.js";
import { factList } from "../fact-list/fact-list.js";
import { filterList } from "../filter-list/filter-list.js";
import { komunikat, pustyKomunikat } from "../message/message.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { PROJECTS_MAX_AGE_MS, projectsActionLink, projectsAge, projectsBadge, projectsClient, projectsExternalLink, projectsFactItems, projectsFetch, projectsResource, projectsTime } from "./projects-ui.js";
import {
  PROJECT_CANDIDATE_STATUS, PROJECT_LAYOUT_LABELS, PROJECT_TABS, projectsAddress, projectsByName, projectsCandidateLabel, projectsDetailTab, projectsFilterDimensions, projectsLinks, projectsNormalize,
  projectsPreviewItems, projectsRegistryRows, projectsReleaseResult, projectsSearchText, projectsShortCommit, projectsStageLabel, projectsStats,
} from "./projects-model.js";

/* ---------- Projekty: lista `#/projekty` i szczegóły `#/projekty/:id` (karty w `?karta=`, serwer w `?serwer=`) ----------
   Dane z `GET /api/projects` (projekty obu serwerów) i `GET /api/projects/detail`; strona tylko czyta. Lista to `filter-list` z `data-table` (szukanie, chipy, sortowanie, wiersz rozwijany
   `?row=`), stany ładowania i błędu daje `Resource`, szczegóły składają `section`, `fact-list` i `data-table`. Sekcja „Podgląd” prowadzi do wbudowanej przeglądarki
   (`#/przegladarka?url=…`) dla produkcji i każdego kandydata ze stagingu. */
const projectsState = { list: projectsResource(), details: new Map() };

function projectsLoadList(force) {
  return projectsFetch(projectsState.list, () => projectsClient.projects(), force, PROJECTS_MAX_AGE_MS);
}

function projectsDetailResource(key) {
  if (!projectsState.details.has(key)) projectsState.details.set(key, projectsResource());
  return projectsState.details.get(key);
}

function projectsLoadDetail(server, id, force) {
  return projectsFetch(projectsDetailResource(server + ":" + id), () => projectsClient.project(server, id), force, PROJECTS_MAX_AGE_MS);
}

function projectsLevelOf(item) {
  if (item.services_summary.failed > 0) return "krytyczne";
  if (item.services_summary.stopped > 0) return "uwaga";
  return item.services_summary.total ? "ok" : "neutralna";
}

function projectsServicesBadge(item, key) {
  const s = item.services_summary;
  if (!s.total) return h("span", { klasa: "brak", opis: "Projekt nie ma usług produkcyjnych systemd w tym wykazie." }, s.all ? s.all + " próbnych" : "—");
  return projectsBadge(projectsLevelOf(item), s.active + " z " + s.total, s.stopped ? "Nie działa " + ilosc(s.stopped, "usługa", "usługi", "usług") + " produkcyjnych." : "Wszystkie usługi produkcyjne działają.", key);
}

function projectsCandidateCell(item, key) {
  const c = item.main_candidate;
  if (!c) return null;
  const status = PROJECT_CANDIDATE_STATUS[c.status] || PROJECT_CANDIDATE_STATUS.unknown;
  return h("span", { klasa: "projects-kandydat" }, projectsBadge(status.level, status.label, status.hint, key), h("span", { klasa: "mono" }, projectsCandidateLabel(c)));
}

/* Komórka z wartością i podpisem pod nią. */
function projectsStacked(main, sub) {
  return h("span", { klasa: "projects-wersja" }, main, sub ? h("span", { klasa: "projects-podpis" }, sub) : null);
}

/* ---------- Lista ---------- */
function projectsListColumns(ambiguous) {
  return [
    { id: "projekt", label: "Projekt", priority: 1, main: true, sortable: true, value: (r) => r.item.id,
      render: (r) => h("span", { klasa: "projects-nazwa" }, h("a", { klasa: "projects-link", href: projectsAddress(r.item, ambiguous), "data-akcja": "project-open", etykieta: "Szczegóły projektu " + r.item.id }, r.item.id), h("span", { klasa: "projects-podpis" }, r.item.title)) },
    { id: "produkcja", label: "Produkcja", priority: 1, sortable: true, value: (r) => r.item.production.version,
      render: (r) => (r.item.production.version ? projectsStacked(h("span", { klasa: "mono" }, r.item.production.version), projectsAge(r.item.production.since))
        : h("span", { klasa: "brak", opis: "Projekt nie ma wydania na produkcji (tylko dane albo katalog bez etapów)." }, "brak wydania")) },
    { id: "kandydat", label: "Kandydat", priority: 2, render: (r) => projectsCandidateCell(r.item, "kand|" + r.item.key) },
    { id: "uslugi", label: "Usługi", priority: 2, sortable: true, numeric: true, value: (r) => r.item.services_summary.stopped, render: (r) => projectsServicesBadge(r.item, "usl|" + r.item.key) },
    { id: "adres", label: "Adres", priority: 4, render: (r) => (r.item.address ? projectsExternalLink(r.item.address, r.item.address.replace(/^https?:\/\//, ""), "adres|" + r.item.key) : null) },
    { id: "wydanie", label: "Wydanie", priority: 4, sortable: true, value: (r) => r.item.last_release_time,
      render: (r) => (r.item.last_release ? projectsStacked(h("span", { klasa: "mono" }, r.item.last_release.version), projectsAge(r.item.last_release.time)) : null) },
    { id: "sesje", label: "Sesje", priority: 3, sortable: true, numeric: true, value: (r) => (r.item.sessions_summary.active || 0) * 100000 + (r.item.sessions_summary.count || 0),
      render: (r) => (r.item.sessions_summary.count ? projectsStacked(String(r.item.sessions_summary.count), r.item.sessions_summary.active ? r.item.sessions_summary.active + " aktywnych" : projectsAge(r.item.sessions_summary.last_activity)) : "0") },
    { id: "repozytorium", label: "Repozytorium", priority: 3, render: (r) => {
      const links = projectsLinks(r.item);
      if (links.repository) return h("a", { klasa: "projects-link", href: links.repository, "data-akcja": "repository-open", etykieta: "Strona repozytorium " + r.item.repo_name }, r.item.repo_name);
      return r.item.repo_name ? h("span", { klasa: "k-maly" }, "bez GitHuba") : null;
    } },
    { id: "serwer", label: "Serwer", priority: 2, sortable: true, value: (r) => r.item.server, render: (r) => r.item.server },
  ];
}

function projectsRowMenu(item) {
  const links = projectsLinks(item);
  return [
    links.repository ? { id: "repozytorium", label: "Repozytorium", href: links.repository } : null,
    links.explorer ? { id: "eksplorator", label: "Eksplorator katalogu", href: links.explorer } : null,
    links.editor ? { id: "edytor", label: "Edytor README", href: links.editor } : null,
    { id: "uslugi", label: "Usługi serwera", href: links.services }, { id: "sesje", label: "Sesje serwera", href: links.sessions },
  ].filter(Boolean);
}

/* Szczegół w wierszu rozwijanym: najważniejsze fakty projektu i odnośnik do jego strony. */
function projectsListExpand(row, ambiguous) {
  const item = row.item;
  const candidate = item.main_candidate;
  return [
    factList({ key: "projekt-" + row.id, label: "Szczegóły: " + item.id, items: [
      { id: "produkcja", label: "Produkcja", value: item.production.version, mono: true }, { id: "kandydat", label: "Kandydat", value: candidate ? projectsCandidateLabel(candidate) : null, mono: true },
      { id: "adres", label: "Adres produkcji", value: item.address }, { id: "katalog", label: "Katalog projektu", value: item.path, mono: true, copy: true },
      { id: "uslugi", label: "Usługi produkcyjne", value: item.services_summary.total ? item.services_summary.active + " z " + item.services_summary.total + " działa" : null },
      { id: "sesje", label: "Sesje", value: item.sessions_summary.count ? item.sessions_summary.count + " (" + item.sessions_summary.active + " aktywnych)" : null },
    ] }),
    h("p", { klasa: "projects-linki", klucz: "projekt|linki|" + row.id }, linkStrzalka("Strona projektu", projectsAddress(item, ambiguous), "strona")),
  ];
}

function projectsServerNotes(data) {
  const notes = [];
  for (const s of data.servers) {
    if (!s.ok) notes.push(komunikat("uwaga", "Serwer " + s.server + ": " + ((s.error && s.error.message) || "brak odpowiedzi") + " Projekty tego serwera nie są na liście."));
    for (const note of tablica(s.notes)) notes.push(komunikat("info", s.server + ": " + note));
  }
  return notes;
}

function projectsList(data) {
  return filterList({
    key: "projects-lista", items: projectsByName(data.items), label: "Filtry projektów", step: 25, text: projectsSearchText, dimensions: projectsFilterDimensions(data.serverNames),
    emptyText: "Serwery nie mają projektów w katalogu danaco-projects.",
    render: (visible) => dataTable({
      key: "projects-tabela", label: "Projekty", rows: visible.map((item) => ({ id: item.key, item })), columns: projectsListColumns(data.ambiguous), defaultSort: "projekt", rowLabel: (r) => r.item.id,
      emptyText: "Żaden projekt nie pasuje do filtrów.", actions: (r) => ({ more: projectsRowMenu(r.item) }),
      expand: { what: "szczegóły projektu", height: 160, load: () => Promise.resolve({ ready: true }), render: (r) => projectsListExpand(r, data.ambiguous) },
    }),
  });
}

export function projectsView() {
  const resource = projectsState.list;
  const base = {
    tytul: "Projekty", kicker: topicLabelOfRoute("projects"), h1: "Projekty", lead: "Wersja produkcji, kandydaci ze stagingu, adresy, usługi i sesje projektów obu serwerów.",
    refresh: () => projectsLoadList(true), freshness: Object.assign(resourceFreshness(resource), { connected: serviceConnected() }),
  };
  if (!serviceConnected()) return Object.assign(base, { tresc: [komunikat("info", "Projekty są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  projectsLoadList(false);
  const retry = () => projectsLoadList(true);
  const options = { key: "projects", what: "listę projektów", emptyWhat: "projektów", height: 240, onRetry: retry };
  if (!hasData(resource)) return Object.assign(base, { tresc: [resourceView(resource, options)] });
  const data = projectsNormalize(resource.data);
  const stats = projectsStats(data.items);
  return Object.assign(base, {
    statystyki: [
      { etykieta: "Projekty", wartosc: stats.projects, kontekst: "na " + ilosc(data.serverNames.length, "serwerze", "serwerach", "serwerach") },
      { etykieta: "Z kandydatem", wartosc: stats.withCandidate, kontekst: "czeka na stagingu" },
      { etykieta: "Usługi nie działają", wartosc: stats.stoppedServices, kontekst: "produkcyjne" },
      { etykieta: "Aktywne sesje", wartosc: stats.activeSessions, kontekst: "agentów w projektach" },
    ],
    tresc: [h("div", { klasa: "projects-tresc", klucz: "projects|tresc" }, projectsServerNotes(data),
      section({ key: "projects-lista", title: "Projekty obu serwerów", subtitle: "Nazwa prowadzi do szczegółów; strzałka przy nazwie rozwija wiersz." }, resourceView(resource, Object.assign({}, options, { render: () => projectsList(data) }))))],
  });
}

/* ---------- Szczegóły ---------- */
function projectsPreviewSection(project) {
  const items = projectsPreviewItems(project);
  return section({ key: "projects-podglad", title: "Podgląd", subtitle: "Otwiera adres w wbudowanej przeglądarce panelu: produkcja i każdy kandydat ze stagingu." },
    dataTable({
      key: "projects-podglad", label: "Pozycje podglądu", rows: items, rowLabel: (r) => r.label, emptyText: "Brak pozycji podglądu.",
      columns: [
        { id: "pozycja", label: "Pozycja", priority: 1, main: true, render: (r) => h("span", { klasa: "projects-wersja" }, h("strong", null, r.label), h("span", { klasa: "projects-podpis" }, r.detail)) },
        { id: "adres", label: "Adres", priority: 2, render: (r) => (r.url ? h("span", { klasa: "mono projects-adres" }, r.url) : null) },
        { id: "uwagi", label: "Uwagi", priority: 2, render: (r) => (r.reason ? h("span", { klasa: "projects-podpis projects-powod" }, r.reason) : null) },
      ],
      actions: (r) => ({ main: r.href ? { label: "Otwórz podgląd", icon: "strzalka", rowClick: true, href: r.href, opis: "Otwiera " + r.url + " w wbudowanej przeglądarce panelu.", attrs: { "data-akcja": "table-action", "data-podglad": r.id } } : null }),
    }));
}

function projectsCandidatesSection(project) {
  const candidates = tablica(project.candidates);
  return section({ key: "projects-kandydaci", title: "Kandydaci", subtitle: "Wersje ze stagingu: adres, wersja i stan względem produkcji." },
    dataTable({
      key: "projects-kandydaci", label: "Kandydaci ze stagingu", rowLabel: (r) => projectsCandidateLabel(r.c), emptyText: "Staging nie ma kandydata: nie ma wydania w etapie staging.",
      rows: candidates.map((c, index) => ({ id: index + "|" + c.version + "|" + c.source, c })),
      columns: [
        { id: "wersja", label: "Wersja", priority: 1, main: true, render: (r) => projectsStacked(h("span", { klasa: "mono" }, projectsCandidateLabel(r.c)), projectsShortCommit(r.c.commit)) },
        { id: "stan", label: "Stan", priority: 1, render: (r) => { const status = PROJECT_CANDIDATE_STATUS[r.c.status] || PROJECT_CANDIDATE_STATUS.unknown; return projectsBadge(status.level, status.label, status.hint); } },
        { id: "relacja", label: "Względem produkcji", priority: 2, render: (r) => ({ newer: "Nowszy", older: "Starszy", same: "Ta sama", unknown: "Nieznana" }[r.c.relation] || "Nieznana") },
        { id: "adres", label: "Adres", priority: 2, render: (r) => (r.c.address ? projectsStacked(h("span", { klasa: "mono" }, r.c.address),
          r.c.listening === true ? "nasłuchuje" : (r.c.listening === false ? (r.c.ephemeral ? "tylko w czasie testu" : "nie nasłuchuje") : null)) : null) },
        { id: "test", label: "Test", priority: 3, render: (r) => (r.c.test ? r.c.test.passed + " OK, " + r.c.test.failed + " błędów" : null) },
        { id: "zrodlo", label: "Źródło", priority: 4, render: (r) => ({ current: "dowiązanie current", "last-test": "ostatni test", registry: "rejestr wydań" }[r.c.source] || r.c.source) },
      ],
    }));
}

function projectsAddressesSection(project) {
  const sources = { readme: "opis projektu", "caddy-root": "katalog w Caddy", "caddy-proxy": "proxy Caddy", service: "port usługi" };
  return section({ key: "projects-adresy", title: "Adresy", subtitle: "Domeny z Caddy i opisu projektu oraz lokalne porty usług." },
    dataTable({
      key: "projects-adresy", label: "Adresy projektu", rowLabel: (r) => r.a.url, emptyText: "Nie ustalono żadnego adresu projektu (brak domeny w Caddy i portu usługi).",
      rows: tablica(project.addresses).map((a, index) => ({ id: index + "|" + a.url + "|" + a.stage, a })),
      columns: [
        { id: "adres", label: "Adres", priority: 1, main: true, render: (r) => (r.a.scope === "public" ? projectsExternalLink(r.a.url, r.a.url) : h("span", { klasa: "mono" }, r.a.url)) },
        { id: "etap", label: "Etap", priority: 1, render: (r) => projectsStageLabel(r.a.stage) },
        { id: "zrodlo", label: "Źródło", priority: 2, render: (r) => sources[r.a.source] || r.a.source },
        { id: "zasieg", label: "Zasięg", priority: 3, render: (r) => (r.a.scope === "public" ? "publiczny" : "lokalny na " + r.a.server) },
      ],
    }));
}

function projectsOverviewSection(project, links) {
  const production = project.production;
  const items = projectsFactItems([
    ["Produkcja", production.version ? production.version + (production.since ? " od " + projectsTime(production.since) : "") : "brak wydania", "mono"],
    ["Źródło wersji", { current: "dowiązanie current", registry: "rejestr wydań", service: "usługa poza projektem" }[production.source] || null],
    ["Ostatnie wydanie", project.last_release ? project.last_release.version + (project.last_release.time ? " · " + projectsTime(project.last_release.time) : "") : null, "mono"],
    ["Adres produkcji", project.address],
    ["Układ katalogów", PROJECT_LAYOUT_LABELS[project.layout.kind] || project.layout.kind],
    ["Właściciel", project.owner && project.owner.user ? project.owner.user + ":" + project.owner.group : null],
    ["Repozytorium", project.github && project.github.repo ? project.github.repo : (project.github && project.github.guess ? "nie potwierdzone (" + project.github.guess + ")" : "brak (katalog bez klonu)")],
    ["Klony na serwerze", tablica(project.clones).length ? tablica(project.clones).map((c) => c.path).join(", ") : null, "mono"],
    ["Katalog projektu", project.path, "mono"],
    ["Kto korzysta", project.users],
    ["Konta w projekcie", tablica(project.accounts).length ? project.accounts.map((a) => a.account + " (" + ilosc(a.transcripts, "transkrypt", "transkrypty", "transkryptów") + ")").join(", ") : null],
    ["Rejestr wydań", project.registry_source ? project.registry_count + " wpisów" : null],
  ]);
  return section({ key: "projects-fakty", title: "Podsumowanie" }, factList({ key: "projekt-podsumowanie", label: "Podsumowanie projektu " + project.id, items }),
    links.repository || links.explorer || links.editor ? h("p", { klasa: "projects-linki", klucz: "projects|linki" },
      links.repository ? projectsActionLink("Repozytorium", links.repository, "Strona repozytorium: PR, CI i klony.", "link|repo") : null,
      links.explorer ? projectsActionLink("Eksplorator", links.explorer, "Otwiera katalog projektu w Eksploratorze plików.", "link|explorer") : null,
      links.editor ? projectsActionLink("Edytor README", links.editor, "Otwiera README.md projektu w Edytorze.", "link|editor") : null) : null);
}

function projectsReleasesCard(project) {
  const rows = projectsRegistryRows(project);
  return [
    section({ key: "projects-rejestr", title: "Rejestr wydań", subtitle: project.registry_source ? "Źródło: " + project.registry_source : "Projekt nie prowadzi rejestru wydań." },
      dataTable({
        key: "projects-rejestr", label: "Rejestr wydań projektu", rowLabel: (r) => r.version, emptyText: "Brak wpisów w rejestrze wydań.", rows: rows.map((r) => Object.assign({ id: r.key }, r)),
        columns: [
          { id: "czas", label: "Czas", priority: 1, main: true, render: (r) => projectsTime(r.time) || "—" }, { id: "etap", label: "Etap", priority: 1, render: (r) => projectsStageLabel(r.stage) },
          { id: "wersja", label: "Wersja", priority: 1, render: (r) => projectsStacked(h("span", { klasa: "mono" }, r.version), projectsShortCommit(r.commit)) },
          { id: "wynik", label: "Wynik", priority: 2, render: (r) => { const result = projectsReleaseResult(r.result); return projectsBadge(result.level, result.label); } },
          { id: "uwagi", label: "Uwagi", priority: 3, render: (r) => (r.kind === "rollback" ? "cofnięcie" + (r.previous ? " z " + r.previous : "") : (r.until ? "do " + projectsTime(r.until) : (r.stage === "production" ? "na produkcji" : null))) },
          { id: "program", label: "Program", priority: 4, render: (r) => r.program },
        ],
      })),
    section({ key: "projects-wydania", title: "Katalogi wydań", subtitle: "Wydania produkcji na dysku (najnowsze pierwsze)." },
      dataTable({
        key: "projects-wydania", label: "Katalogi wydań projektu", rowLabel: (r) => r.r.release, emptyText: "Projekt nie ma katalogów wydań produkcji.",
        rows: tablica(project.releases).map((r, index) => ({ id: index + "|" + r.release + "|" + r.program, r })),
        columns: [
          { id: "wydanie", label: "Wydanie", priority: 1, main: true, render: (x) => h("span", { klasa: "mono" }, x.r.release) }, { id: "wersja", label: "Wersja", priority: 1, render: (x) => h("span", { klasa: "mono" }, x.r.version) },
          { id: "program", label: "Program", priority: 2, render: (x) => x.r.program }, { id: "zbudowano", label: "Zbudowano", priority: 2, render: (x) => projectsTime(x.r.built) }, { id: "zmieniono", label: "Zmieniono", priority: 3, render: (x) => projectsTime(x.r.modified) },
        ],
      })),
  ];
}

function projectsServicesCard(project, links) {
  return [section({ key: "projects-uslugi", title: "Usługi systemd", subtitle: "Jednostki, które wskazują ten projekt w pliku usługi.", actions: linkStrzalka("Usługi serwera", links.services, "uslugi-serwera") },
    dataTable({
      key: "projects-uslugi", label: "Usługi projektu", rowLabel: (r) => r.u.unit, emptyText: "Żadna usługa systemd nie wskazuje tego projektu.", rows: tablica(project.services).map((u) => ({ id: u.unit, u })),
      columns: [
        { id: "usluga", label: "Usługa", priority: 1, main: true, render: (r) => h("a", { klasa: "projects-link", href: "#/serwer/" + encodeURIComponent(project.server) + "/uslugi/" + encodeURIComponent(r.u.unit), "data-akcja": "service-open", etykieta: "Szczegóły usługi " + r.u.unit }, r.u.unit.replace(/\.service$/, "")) },
        { id: "stan", label: "Stan", priority: 1, render: (r) => projectsBadge(r.u.active_state === "active" ? "ok" : (r.u.active_state === "failed" ? "krytyczne" : "neutralna"), { active: "Działa", inactive: "Zatrzymana", failed: "Błąd" }[r.u.active_state] || "Nieznany", r.u.sub_state || null) },
        { id: "etap", label: "Etap", priority: 2, render: (r) => projectsStageLabel(r.u.stage) }, { id: "od", label: "Działa od", priority: 3, render: (r) => projectsTime(r.u.since) },
        { id: "porty", label: "Porty", priority: 3, render: (r) => (r.u.ports && r.u.ports.length ? r.u.ports.join(", ") : null) },
        { id: "restarty", label: "Restarty", priority: 4, numeric: true, render: (r) => (Number.isFinite(r.u.restarts) ? String(r.u.restarts) : null) },
      ],
    }))];
}

function projectsSessionsCard(project, links) {
  const sessions = project.sessions || { count: 0, active: 0, items: [] };
  const categories = { aplikacja: "aplikacja", asystent: "asystent", "wlasciciel-terminal": "terminal", "wlasciciel-aplikacja": "aplikacja właściciela", inne: "inne" };
  return [section({ key: "projects-sesje", title: "Agenci i sesje", subtitle: sessions.count + " sesji, w tym " + sessions.active + " aktywnych (ostatnia aktywność w ciągu 15 minut).", actions: linkStrzalka("Sesje serwera", links.sessions, "sesje-serwera") },
    dataTable({
      key: "projects-sesje", label: "Sesje pracujące nad projektem", rowLabel: (r) => r.s.title || "Sesja bez tytułu", emptyText: "Żadna sesja Code CLI nie ma tego projektu jako katalogu roboczego.",
      rows: tablica(sessions.items).map((s, index) => ({ id: index + "|" + s.key, s })),
      columns: [
        { id: "sesja", label: "Sesja", priority: 1, main: true, render: (r) => r.s.title || "Sesja bez tytułu" },
        { id: "stan", label: "Stan", priority: 1, render: (r) => (r.s.active ? projectsBadge("ok", "Aktywna") : projectsBadge("neutralna", "Zakończona")) },
        { id: "konto", label: "Konto", priority: 2, render: (r) => r.s.account }, { id: "rodzaj", label: "Rodzaj", priority: 3, render: (r) => categories[r.s.category] || r.s.category },
        { id: "aktywnosc", label: "Ostatnia aktywność", priority: 2, render: (r) => projectsTime(r.s.last_activity) },
      ],
    }))];
}

function projectsDescriptionCard(project) {
  return [section({ key: "projects-opis", title: "README projektu", subtitle: project.purpose || null },
    project.readme ? h("pre", { klasa: "projects-readme", klucz: "projects|readme", tabindex: "0" }, project.readme) : pustyKomunikat("Projekt nie ma pliku README.md.", "info"))];
}

function projectsDetailTabs(id, active, server, ambiguousServer) {
  const suffix = ambiguousServer ? "&serwer=" + encodeURIComponent(server) : "";
  const base = "#/projekty/" + encodeURIComponent(id);
  return { label: "Karty strony Projekt", active, items: PROJECT_TABS.map((tab) => ({ id: tab.id, label: tab.label,
    address: tab.id === "przeglad" ? base + (ambiguousServer ? "?serwer=" + encodeURIComponent(server) : "") : base + "?karta=" + tab.id + suffix })) };
}

function projectsResolveServer(t, id) {
  if (t.parametry && t.parametry.serwer) return { server: t.parametry.serwer, explicit: true };
  const list = hasData(projectsState.list) ? projectsNormalize(projectsState.list.data) : null;
  const found = list ? list.items.find((i) => i.id === id) : null;
  return found ? { server: found.server, explicit: false, ambiguous: list.ambiguous.has(id) } : { server: null, explicit: false, list };
}

export function projectView(t) {
  const id = t.id;
  const base = { tytul: id, okruszek: id, kicker: topicLabelOfRoute("project"), h1: id, lead: "Wersja produkcji, wydania, kandydaci, usługi i sesje projektu.", refresh: () => null };
  if (!serviceConnected()) return Object.assign(base, { tresc: [komunikat("info", "Projekt jest dostępny, gdy strona ma połączenie z usługą diagnostyki.")] });
  const resolved = projectsResolveServer(t, id);
  if (resolved.server === null) {
    projectsLoadList(false);
    const list = projectsState.list;
    Object.assign(base, { refresh: () => projectsLoadList(true), freshness: Object.assign(resourceFreshness(list), { connected: true }) });
    if (!hasData(list)) return Object.assign(base, { tresc: [resourceView(list, { key: "projects-szczegoly-lista", what: "listę projektów", height: 240, onRetry: () => projectsLoadList(true) })] });
    return Object.assign(base, { tresc: [komunikat("krytyczne", "Nie ma projektu „" + id + "” na żadnym serwerze.")] });
  }
  const resource = projectsDetailResource(resolved.server + ":" + id);
  projectsLoadDetail(resolved.server, id, false);
  const retry = () => projectsLoadDetail(resolved.server, id, true);
  Object.assign(base, { refresh: retry, freshness: Object.assign(resourceFreshness(resource), { connected: true }) });
  const options = { key: "projects-szczegoly|" + id, what: "projekt", emptyWhat: "danych projektu", height: 240, onRetry: retry };
  if (!hasData(resource)) return Object.assign(base, { tresc: [resourceView(resource, options)] });
  const raw = resource.data.project;
  const item = projectsNormalize({ projects: [raw], servers: [] }).items[0];
  const links = projectsLinks(item);
  const tab = projectsDetailTab(t.parametry ? t.parametry.karta : null);
  const production = projectsPreviewItems(raw)[0];
  const content = { przeglad: () => [projectsOverviewSection(raw, links), projectsPreviewSection(raw), projectsCandidatesSection(raw), projectsAddressesSection(raw)], wydania: () => projectsReleasesCard(raw),
    uslugi: () => projectsServicesCard(raw, links), sesje: () => projectsSessionsCard(raw, links), opis: () => projectsDescriptionCard(raw) }[tab]();
  const more = [
    links.repository ? { id: "repozytorium", label: "Repozytorium", href: links.repository } : null,
    links.explorer ? { id: "eksplorator", label: "Eksplorator katalogu", href: links.explorer } : null,
    links.editor ? { id: "edytor", label: "Edytor README", href: links.editor } : null,
    { id: "uslugi", label: "Usługi serwera", href: links.services }, { id: "sesje", label: "Sesje serwera", href: links.sessions },
  ].filter(Boolean);
  return Object.assign(base, {
    tytul: id + " · " + (PROJECT_TABS.find((x) => x.id === tab) || PROJECT_TABS[0]).label, h1: id, lead: (item.title ? item.title + ". " : "") + "Serwer " + item.server + ".",
    tabs: projectsDetailTabs(id, tab, item.server, resolved.explicit || resolved.ambiguous === true),
    actions: { main: production.href ? { id: "podglad-produkcji", label: "Podgląd produkcji", href: production.href, opis: "Otwiera adres produkcji w wbudowanej przeglądarce." } : null, more },
    statystyki: [
      { etykieta: "Produkcja", wartosc: item.production.version || "brak", slowna: true, kontekst: item.production.since ? "od " + projectsAge(item.production.since).replace(" temu", "") : null },
      { etykieta: "Kandydat", wartosc: item.main_candidate ? projectsCandidateLabel(item.main_candidate) : "brak", slowna: true, kontekst: item.main_candidate ? (PROJECT_CANDIDATE_STATUS[item.main_candidate.status] || PROJECT_CANDIDATE_STATUS.unknown).label : null },
      { etykieta: "Usługi", wartosc: item.services_summary.total ? item.services_summary.active + " z " + item.services_summary.total : "brak", kontekst: "produkcyjne działają" },
      { etykieta: "Sesje", wartosc: item.sessions_summary.count, kontekst: item.sessions_summary.active + " aktywnych" },
    ],
    tresc: [h("div", { klasa: "projects-tresc", klucz: "projects|tresc|" + tab }, resourceView(resource, Object.assign({}, options, { render: () => content })))],
  });
}
