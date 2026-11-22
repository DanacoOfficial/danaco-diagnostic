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
import { komunikat } from "../message/message.js";
import { linkStrzalka } from "../arrow-link/arrow-link.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { PROJECTS_MAX_AGE_MS, projectsActionLink, projectsAge, projectsBadge, projectsClient, projectsExternalLink, projectsFactItems, projectsFetch, projectsResource, projectsTime } from "../projects/projects-ui.js";
import {
  REPOS_TABS, reposByName, reposCiInfo, reposDetailTab, reposDivergenceText, reposEditorAddress, reposExplorerAddress, reposFilterDimensions, reposGitAddress, reposNormalize, reposNormalizeItem,
  reposPullState, reposRepositoryAddress, reposSearchText, reposShortSha, reposStateInfo, reposStateRank, reposStats,
} from "./repositories-model.js";

/* ---------- Repozytoria: lista `#/repozytoria` i szczegóły `#/repozytoria/:id` (karty w `?karta=`) ----------
   Repozytoria konta DanacoGroup z GitHuba (gałąź domyślna, ostatni commit, otwarte PR, stan CI) połączone z lokalnymi klonami na serwerach (gałąź, rozjazd z origin,
   niezatwierdzone zmiany). Lista to `filter-list` z `data-table`, stany ładowania i błędu daje `Resource`. Strona tylko czyta; czynności git robi strona Git (`#/git/<repo>`),
   do której prowadzi działanie główne przy każdym klonie. */
const reposState = { list: projectsResource(), details: new Map() };

function reposLoadList(force) {
  return projectsFetch(reposState.list, () => projectsClient.repositories(force === true), force, PROJECTS_MAX_AGE_MS);
}

function reposDetailResource(id) {
  if (!reposState.details.has(id)) reposState.details.set(id, projectsResource());
  return reposState.details.get(id);
}

function reposLoadDetail(id, force) {
  return projectsFetch(reposDetailResource(id), () => projectsClient.repository(id, force === true), force, PROJECTS_MAX_AGE_MS);
}

function reposStateBadge(state, key) {
  const info = reposStateInfo(state);
  return projectsBadge(info.level, info.label, info.hint, key);
}

function reposCiBadge(ci, key) {
  const info = reposCiInfo(ci);
  return projectsBadge(info.level, info.label, ci && ci.total ? ci.total + " sprawdzeń, " + (ci.failed || 0) + " nieudanych." : "Repozytorium nie ma przebiegów CI dla ostatniego commita.", key);
}

/* Komórka z wartością i podpisem pod nią. */
function reposStacked(main, sub) {
  return h("span", { klasa: "projects-wersja" }, main, sub ? h("span", { klasa: "projects-podpis" }, sub) : null);
}

/* „Działania” klonu: główne „Git” (strona Git tego klonu), w menu Edytor (bez pliku README nieaktywny z powodem) i Eksplorator. */
function reposCloneActions(repoId, clone) {
  if (!clone) return {};
  const editor = reposEditorAddress(clone);
  return {
    main: { label: "Git", icon: "strzalka", href: reposGitAddress(repoId, clone), opis: "Strona Git tego klonu: historia, zmiany i zatwierdzanie.", attrs: { "data-akcja": "table-action", "data-link": "git" } },
    more: [
      editor ? { id: "repo-edytor", label: "Edytor README", href: editor, opis: "Otwiera plik opisu klonu (README) w Edytorze." }
        : { id: "repo-edytor", label: "Edytor README", disabled: true, reason: "Klon nie ma pliku README, który Edytor mógłby otworzyć." },
      { id: "repo-eksplorator", label: "Eksplorator katalogu", href: reposExplorerAddress(clone), opis: "Otwiera katalog klonu w Eksploratorze plików." },
    ],
  };
}

/* ---------- Lista ---------- */
function reposListColumns() {
  return [
    { id: "repozytorium", label: "Repozytorium", priority: 1, main: true, sortable: true, value: (r) => r.item.id,
      render: (r) => h("span", { klasa: "projects-nazwa" }, h("a", { klasa: "projects-link", href: reposRepositoryAddress(r.item.id), "data-akcja": "repository-open", etykieta: "Szczegóły repozytorium " + r.item.id }, r.item.id),
        h("span", { klasa: "projects-podpis" }, r.item.github ? r.item.github.description : (r.item.local_only ? "tylko lokalne, bez GitHuba" : null))) },
    { id: "klony", label: "Klony", priority: 1, sortable: true, value: (r) => reposStateRank(r.item.worst_state), render: (r) => {
      const item = r.item;
      const first = item.clones[0];
      if (!item.clones.length) return reposStateBadge("none", "stan|" + item.id);
      return h("span", { klasa: "projects-wersja" }, h("span", { klasa: "projects-wiersz-plakietek" }, reposStateBadge(item.worst_state, "stan|" + item.id), item.clones.length > 1 ? h("span", { klasa: "k-maly" }, item.clones.length + " klony") : null),
        h("span", { klasa: "projects-podpis" }, [item.dirty_total ? ilosc(item.dirty_total, "zmiana", "zmiany", "zmian") : null, first && first.upstream !== undefined ? reposDivergenceText(first) : null].filter(Boolean).join(" · ")));
    } },
    { id: "ci", label: "CI", priority: 2, render: (r) => (r.item.github ? reposCiBadge(r.item.ci, "ci|" + r.item.id) : null) },
    { id: "pr", label: "PR", priority: 2, sortable: true, numeric: true, value: (r) => r.item.open_prs,
      render: (r) => (r.item.github ? (r.item.github.open_prs ? projectsBadge("info", String(r.item.github.open_prs), ilosc(r.item.github.open_prs, "otwarty PR", "otwarte PR", "otwartych PR")) : h("span", { klasa: "k-maly" }, "0")) : null) },
    { id: "commit", label: "Ostatni commit", priority: 3, sortable: true, value: (r) => r.item.pushed_at, render: (r) => {
      const commit = r.item.github && r.item.github.last_commit;
      if (!commit) return r.item.default_branch || null;
      return reposStacked(h("span", { klasa: "projects-commit" }, h("span", { klasa: "mono" }, reposShortSha(commit.sha)), " " + commit.subject), (r.item.default_branch || "") + (commit.time ? " · " + projectsAge(commit.time) : ""));
    } },
  ];
}

/* Szczegół w wierszu rozwijanym: fakty z GitHuba i lista klonów z serwerami. */
function reposListExpand(row) {
  const item = row.item;
  const github = item.github;
  return [
    factList({ key: "repozytorium-" + row.id, label: "Szczegóły: " + item.id, items: [
      { id: "github", label: "GitHub", value: github ? github.full_name : "brak (repozytorium tylko lokalne)", mono: true }, { id: "galaz", label: "Gałąź domyślna", value: item.default_branch, mono: true },
      { id: "wypchniecie", label: "Ostatnie wypchnięcie", value: github && github.pushed_at ? projectsTime(github.pushed_at) : null },
      { id: "klony", label: "Klony", value: item.clones.length ? item.clones.map((c) => c.server + ": " + c.path).join("\n") : "brak klonu na żadnym serwerze", mono: true },
      { id: "projekty", label: "Projekty", value: item.projects && item.projects.length ? item.projects.join(", ") : null },
    ] }),
    h("p", { klasa: "projects-linki", klucz: "repo|linki|" + row.id }, linkStrzalka("Strona repozytorium", reposRepositoryAddress(item.id), "strona")),
  ];
}

function reposNotes(data) {
  const notes = [];
  if (!data.github.ok) notes.push(komunikat("uwaga", "GitHub: " + ((data.github.error && data.github.error.message) || "brak danych.") + " Lista pokazuje tylko lokalne klony."));
  for (const s of data.servers) if (!s.ok) notes.push(komunikat("uwaga", "Serwer " + s.server + ": " + ((s.error && s.error.message) || "brak odpowiedzi") + " Klony tego serwera nie są na liście."));
  return notes;
}

function reposList(data) {
  return filterList({
    key: "repos-lista", items: reposByName(data.items), label: "Filtry repozytoriów", step: 15, text: reposSearchText, dimensions: reposFilterDimensions(data.serverNames), emptyText: "Nie znaleziono repozytoriów ani klonów.",
    render: (visible) => dataTable({
      key: "repos-tabela", label: "Repozytoria", rows: visible.map((item) => ({ id: item.id, item })), columns: reposListColumns(), defaultSort: "repozytorium", rowLabel: (r) => r.item.id,
      emptyText: "Żadne repozytorium nie pasuje do filtrów.", actions: (r) => reposCloneActions(r.item.id, r.item.clones[0] || null),
      expand: { what: "szczegóły repozytorium", height: 160, load: () => Promise.resolve({ ready: true }), render: (r) => reposListExpand(r) },
    }),
  });
}

export function repositoriesView() {
  const resource = reposState.list;
  const base = {
    tytul: "Repozytoria", kicker: topicLabelOfRoute("repositories"), h1: "Repozytoria", lead: "Repozytoria DanacoGroup z GitHuba i ich lokalne klony na serwerach: gałąź, commit, PR, CI i rozjazd z originem.",
    refresh: () => reposLoadList(true), freshness: Object.assign(resourceFreshness(resource), { connected: serviceConnected() }),
  };
  if (!serviceConnected()) return Object.assign(base, { tresc: [komunikat("info", "Repozytoria są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  reposLoadList(false);
  const retry = () => reposLoadList(true);
  const options = { key: "repos", what: "listę repozytoriów", emptyWhat: "repozytoriów", height: 240, onRetry: retry };
  if (!hasData(resource)) return Object.assign(base, { tresc: [resourceView(resource, options)] });
  const data = reposNormalize(resource.data);
  const stats = reposStats(data.items);
  return Object.assign(base, {
    statystyki: [
      { etykieta: "Repozytoria", wartosc: stats.repositories, kontekst: stats.clones + " klonów na serwerach" },
      { etykieta: "Ze zmianami", wartosc: stats.dirty, kontekst: "niezatwierdzone w klonie" },
      { etykieta: "Rozjazd", wartosc: stats.diverged, kontekst: "klon i origin różnią się" },
      { etykieta: "Otwarte PR", wartosc: stats.openPrs, kontekst: stats.ciFailed ? stats.ciFailed + " z CI, które nie przechodzi" : "CI przechodzi" },
    ],
    tresc: [h("div", { klasa: "projects-tresc", klucz: "repos|tresc" }, reposNotes(data),
      section({ key: "repos-lista", title: "Repozytoria i klony", subtitle: "Nazwa prowadzi do szczegółów; „Git” otwiera stronę Git pierwszego klonu." }, resourceView(resource, Object.assign({}, options, { render: () => reposList(data) }))))],
  });
}

/* ---------- Szczegóły ---------- */
function reposDetailTabs(id, active) {
  const base = "#/repozytoria/" + encodeURIComponent(id);
  return { label: "Karty strony Repozytorium", active, items: REPOS_TABS.map((tab) => ({ id: tab.id, label: tab.label, address: tab.id === "przeglad" ? base : base + "?karta=" + tab.id })) };
}

function reposOverview(item) {
  const github = item.github;
  const commit = github && github.last_commit;
  const items = projectsFactItems([
    ["GitHub", github ? github.full_name : "brak (repozytorium tylko lokalne)", "mono"],
    ["Opis", github ? github.description : null],
    ["Widoczność", github ? (github.private ? "prywatne" : "publiczne") + (github.archived ? ", zarchiwizowane" : "") : null],
    ["Gałąź domyślna", item.default_branch, "mono"],
    ["Ostatni commit", commit ? reposShortSha(commit.sha) + " " + commit.subject : null],
    ["Autor i czas", commit ? (commit.author || "—") + " · " + (projectsTime(commit.time) || "—") : null],
    ["Ostatnie wypchnięcie", github && github.pushed_at ? projectsTime(github.pushed_at) : null],
    ["CI ostatniego commita", github ? reposCiInfo(item.ci).label : null],
    ["Otwarte PR", github && Number.isFinite(github.open_prs) ? String(github.open_prs) : null],
    ["Projekty", item.projects && item.projects.length ? item.projects.join(", ") : null],
    ["Klony", item.clones.length ? item.clones.map((c) => c.server + ": " + c.path).join("\n") : "brak klonu na żadnym serwerze", "mono"],
  ]);
  const blocks = [section({ key: "repos-fakty", title: "Podsumowanie" }, factList({ key: "repozytorium-podsumowanie", label: "Podsumowanie repozytorium " + item.id, items }),
    github && github.url ? h("p", { klasa: "projects-linki", klucz: "repos|linki" }, projectsExternalLink(github.url, "Otwórz na GitHubie", "gh"), projectsActionLink("Git", reposGitAddress(item.id, item.clones[0] || null), "Strona Git tego repozytorium.", "link|git")) : null)];
  if (item.github_error && !github) blocks.unshift(komunikat("uwaga", "GitHub: " + (item.github_error.message || item.github_error) + " Widać tylko dane lokalnych klonów."));
  return blocks;
}

/* Pliki zmienione w klonie i gałęzie przed originem: treść wiersza rozwijanego klonu. */
function reposCloneExpand(clone) {
  const samples = tablica(clone.samples);
  const branches = tablica(clone.branches_unpushed);
  const blocks = [];
  if (clone.dirty_count) {
    blocks.push(h("div", { klasa: "projects-szczegoly", klucz: "repos|zmiany|" + clone.server + "|" + clone.path },
      h("p", null, ilosc(clone.dirty_count, "zmiana", "zmiany", "zmian") + (clone.untracked ? ", w tym " + clone.untracked + " nieśledzonych" : "")),
      h("ul", { klasa: "projects-lista-plikow" }, samples.map((s, i) => h("li", { klucz: "plik|" + i }, h("span", { klasa: "mono" }, s.xy + " " + s.path)))),
      samples.length < clone.dirty_count ? h("p", { klasa: "k-maly" }, "Pokazano " + samples.length + " z " + clone.dirty_count + " zmian.") : null));
  }
  if (branches.length) {
    blocks.push(h("div", { klasa: "projects-szczegoly", klucz: "repos|galezie|" + clone.server + "|" + clone.path },
      h("p", null, "Gałęzie przed originem: " + (clone.branches_unpushed_total || branches.length)),
      h("ul", { klasa: "projects-lista-plikow" }, branches.map((b, i) => h("li", { klucz: "galaz|" + i }, h("span", { klasa: "mono" }, b.branch),
        " — " + (b.reason === "no-upstream" ? "bez upstreamu" : b.reason === "gone" ? "upstream usunięty" : "+" + b.ahead + " −" + b.behind))))));
  }
  return blocks.length ? blocks : h("p", { klasa: "k-maly" }, "Klon nie ma niezatwierdzonych zmian ani gałęzi przed originem.");
}

function reposClones(item) {
  return [section({ key: "repos-klony", title: "Lokalne klony", subtitle: "Stan odczytany z git bez sieci: rozjazd liczy się względem ostatnio pobranego origin." },
    dataTable({
      key: "repos-klony", label: "Lokalne klony repozytorium", rowLabel: (r) => r.c.server + " " + r.c.path, emptyText: "Żaden serwer nie ma lokalnego klonu tego repozytorium.",
      rows: item.clones.map((c) => ({ id: c.server + ":" + c.path, c })),
      columns: [
        { id: "klon", label: "Klon", priority: 1, main: true, render: (r) => reposStacked(h("strong", null, r.c.server), h("span", { klasa: "mono" }, r.c.path)) },
        { id: "stan", label: "Stan", priority: 1, render: (r) => reposStacked(reposStateBadge(r.c.state, "stan|" + r.c.server + "|" + r.c.path), r.c.operation ? "trwa: " + r.c.operation : (r.c.error || r.c.blocked || null)) },
        { id: "galaz", label: "Gałąź", priority: 2, render: (r) => reposStacked(h("span", { klasa: "mono" }, r.c.branch || "odłączona"), r.c.default_branch && r.c.default_branch !== r.c.branch ? "domyślna: " + r.c.default_branch : null) },
        { id: "rozjazd", label: "Względem origin", priority: 2, render: (r) => (r.c.error ? null : reposDivergenceText(r.c)) },
        { id: "zmiany", label: "Zmiany", priority: 2, numeric: true, render: (r) => (r.c.dirty_count === null || r.c.dirty_count === undefined ? null : String(r.c.dirty_count)) },
        { id: "commit", label: "Commit", priority: 3, render: (r) => (r.c.head ? reposStacked(h("span", { klasa: "projects-commit" }, h("span", { klasa: "mono" }, reposShortSha(r.c.head.sha)), " " + r.c.head.subject), projectsAge(r.c.head.time)) : null) },
        { id: "pobrano", label: "Pobrano", priority: 4, render: (r) => projectsTime(r.c.fetched) },
      ],
      actions: (r) => reposCloneActions(item.id, r.c),
      expand: { what: "szczegóły klonu", height: 120, load: () => Promise.resolve({ ready: true }), render: (r) => reposCloneExpand(r.c) },
    }))];
}

function reposPulls(item) {
  const prs = item.github ? tablica(item.github.pull_requests) : [];
  return [section({ key: "repos-pr", title: "Otwarte pull requesty", subtitle: item.github && item.github.url ? undefined : "Dane GitHuba są niedostępne." },
    dataTable({
      key: "repos-pr", label: "Otwarte pull requesty", rowLabel: (r) => "#" + r.pr.number, emptyText: "Repozytorium nie ma otwartych pull requestów.", rows: prs.map((pr) => ({ id: String(pr.number), pr })),
      columns: [
        { id: "pr", label: "PR", priority: 1, main: true, render: (r) => projectsExternalLink(r.pr.url, "#" + r.pr.number + " " + r.pr.title) },
        { id: "stan", label: "Stan", priority: 1, render: (r) => projectsBadge(reposPullState(r.pr).level, reposPullState(r.pr).label) },
        { id: "ci", label: "CI", priority: 2, render: (r) => (r.pr.ci ? reposCiBadge(r.pr.ci, "ci|pr|" + r.pr.number) : null) },
        { id: "galezie", label: "Gałęzie", priority: 2, render: (r) => h("span", { klasa: "mono" }, r.pr.head + " → " + r.pr.base) },
        { id: "autor", label: "Autor", priority: 3, render: (r) => r.pr.author }, { id: "zmieniono", label: "Zmieniono", priority: 3, render: (r) => projectsTime(r.pr.updated) },
      ],
    }))];
}

function reposCi(item) {
  const github = item.github;
  const checks = github ? tablica(github.ci_checks) : [];
  const runs = github ? tablica(github.runs) : [];
  const concl = (c, s) => (c === "success" ? ["ok", "Udany"] : c === "failure" || c === "timed_out" || c === "error" ? ["krytyczne", "Nieudany"] : s && s !== "completed" ? ["uwaga", "W toku"] : ["neutralna", c || "—"]);
  const result = (c, s) => projectsBadge(concl(c, s)[0], concl(c, s)[1]);
  return [
    section({ key: "repos-ci-commit", title: "CI ostatniego commita", subtitle: github && github.last_commit ? reposShortSha(github.last_commit.sha) + " " + github.last_commit.subject : null },
      dataTable({
        key: "repos-ci", label: "Sprawdzenia CI ostatniego commita", rowLabel: (r) => r.c.name, emptyText: "Ostatni commit nie ma przebiegów CI ani statusów.", rows: checks.map((c, i) => ({ id: i + "|" + c.name, c })),
        columns: [
          { id: "nazwa", label: "Sprawdzenie", priority: 1, main: true, render: (r) => (r.c.url ? projectsExternalLink(r.c.url, r.c.name) : r.c.name) },
          { id: "wynik", label: "Wynik", priority: 1, render: (r) => result(r.c.conclusion, r.c.status) },
        ],
      })),
    section({ key: "repos-przebiegi", title: "Ostatnie przebiegi Actions" },
      dataTable({
        key: "repos-przebiegi", label: "Ostatnie przebiegi GitHub Actions", rowLabel: (r) => r.r.name || "workflow", emptyText: "Repozytorium nie ma przebiegów GitHub Actions.", rows: runs.map((r) => ({ id: String(r.id), r })),
        columns: [
          { id: "nazwa", label: "Workflow", priority: 1, main: true, render: (x) => (x.r.url ? projectsExternalLink(x.r.url, x.r.name || "workflow") : (x.r.name || "workflow")) },
          { id: "wynik", label: "Wynik", priority: 1, render: (x) => result(x.r.conclusion, x.r.status) }, { id: "galaz", label: "Gałąź", priority: 2, render: (x) => h("span", { klasa: "mono" }, x.r.branch || "—") },
          { id: "zdarzenie", label: "Zdarzenie", priority: 3, render: (x) => x.r.event }, { id: "czas", label: "Czas", priority: 2, render: (x) => projectsTime(x.r.time) },
        ],
      })),
  ];
}

export function repositoryView(t) {
  const id = t.id;
  const base = { tytul: id, okruszek: id, kicker: topicLabelOfRoute("repository"), h1: id, lead: "Stan repozytorium na GitHubie i w lokalnych klonach.", refresh: () => reposLoadDetail(id, true) };
  if (!serviceConnected()) return Object.assign(base, { tresc: [komunikat("info", "Repozytorium jest dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const resource = reposDetailResource(id);
  reposLoadDetail(id, false);
  const retry = () => reposLoadDetail(id, true);
  Object.assign(base, { freshness: Object.assign(resourceFreshness(resource), { connected: true }) });
  const options = { key: "repos-szczegoly|" + id, what: "repozytorium", emptyWhat: "danych repozytorium", height: 240, onRetry: retry };
  if (!hasData(resource)) return Object.assign(base, { tresc: [resourceView(resource, options)] });
  const item = reposNormalizeItem(resource.data.repository);
  const tab = reposDetailTab(t.parametry ? t.parametry.karta : null);
  const content = { przeglad: () => reposOverview(item), klony: () => reposClones(item), pr: () => reposPulls(item), ci: () => reposCi(item) }[tab]();
  const first = item.clones[0] || null;
  const more = [
    item.github && item.github.url ? { id: "github", label: "Otwórz na GitHubie", href: item.github.url } : null,
    first ? { id: "eksplorator", label: "Eksplorator klonu", href: reposExplorerAddress(first) } : null,
    first && reposEditorAddress(first) ? { id: "edytor", label: "Edytor README", href: reposEditorAddress(first) } : null,
    item.projects && item.projects.length ? { id: "projekt", label: "Projekt " + item.projects[0], href: "#/projekty/" + encodeURIComponent(item.projects[0]) } : null,
  ].filter(Boolean);
  return Object.assign(base, {
    tytul: id + " · " + (REPOS_TABS.find((x) => x.id === tab) || REPOS_TABS[0]).label, h1: id, lead: item.github && item.github.description ? item.github.description : "Repozytorium lokalne bez odpowiednika na GitHubie.",
    tabs: reposDetailTabs(id, tab), actions: { main: { id: "git", label: "Git", href: reposGitAddress(id, first), opis: "Otwiera stronę Git tego repozytorium." }, more },
    statystyki: [
      { etykieta: "Klony", wartosc: item.clones.length, kontekst: item.clones.length ? reposStateInfo(item.worst_state).label : "brak" },
      { etykieta: "Zmiany", wartosc: item.dirty_total, kontekst: "niezatwierdzone w klonach" },
      { etykieta: "Otwarte PR", wartosc: Number.isFinite(item.open_prs) ? item.open_prs : "—" },
      { etykieta: "CI", wartosc: reposCiInfo(item.ci).label, slowna: true, kontekst: "ostatni commit" },
    ],
    tresc: [h("div", { klasa: "projects-tresc", klucz: "repos|tresc|" + tab }, resourceView(resource, Object.assign({}, options, { render: () => content })))],
  });
}
