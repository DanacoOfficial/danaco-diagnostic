import { h } from "../../wspolne/drzewo-dom.js";
import { ilosc, tablica } from "../../wspolne/formatowanie.js";
import { serviceConnected } from "../../wspolne/service-connection.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { drugaLinia, linkWiersza, tabela } from "../tabela/tabela.js";
import { PROJECTS_MAX_AGE_MS, projectsActionLink, projectsAge, projectsBadge, projectsClient, projectsDisabledAction, projectsExternalLink, projectsFacts, projectsFetch, projectsFilterBar, projectsQuery, projectsResource, projectsTime, projectsWaiting } from "../projects/projects-ui.js";
import {
  REPOS_SORTS, REPOS_TABS, reposCiInfo, reposDetailTab, reposDivergenceText, reposEditorAddress, reposExplorerAddress, reposFilter, reposFilterOptions, reposFormatFilter,
  reposGitAddress, reposNormalize, reposNormalizeItem, reposParseFilter, reposParseSort, reposPullState, reposRepositoryAddress, reposShortSha, reposSort, reposStateInfo, reposStats,
} from "./repositories-model.js";

/* ---------- Repozytoria: lista `#/repozytoria` i szczegóły `#/repozytoria/:id` (karty w `?karta=`) ----------
   Repozytoria konta DanacoGroup z GitHuba (gałąź domyślna, ostatni commit, otwarte PR, stan CI) połączone z lokalnymi klonami na serwerach (gałąź, rozjazd z origin,
   niezatwierdzone zmiany). Strona tylko czyta; czynności git robi strona Git (`#/git/<repo>`), do której prowadzi link przy każdym klonie. */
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

/* Linki klonu: Git, Edytor i Eksplorator; bez pliku opisu w klonie Edytor jest nieaktywny z powodem. */
function reposCloneLinks(repoId, clone, key) {
  const editor = reposEditorAddress(clone);
  return h("span", { klasa: "projects-linki", klucz: key },
    projectsActionLink("Git", reposGitAddress(repoId, clone), "Strona Git tego klonu: historia, zmiany i zatwierdzanie.", key + "|git"),
    editor ? projectsActionLink("Edytor", editor, "Otwiera plik opisu klonu (README) w Edytorze.", key + "|edytor") : projectsDisabledAction("Edytor", "Klon nie ma pliku README, który Edytor mógłby otworzyć.", key + "|edytor"),
    projectsActionLink("Eksplorator", reposExplorerAddress(clone), "Otwiera katalog klonu w Eksploratorze plików.", key + "|eksplorator"));
}

/* ---------- Lista ---------- */
function reposListRows(items) {
  return items.map((item) => {
    const github = item.github;
    const commit = github && github.last_commit;
    const first = item.clones[0];
    const states = item.clones.map((c) => c.state);
    return {
      klucz: item.id,
      komorki: {
        repozytorium: { tresc: h("span", { klasa: "projects-nazwa" }, linkWiersza(item.id, reposRepositoryAddress(item.id), "Szczegóły repozytorium " + item.id),
          drugaLinia(github ? github.description : (item.local_only ? "tylko lokalne, bez GitHuba" : null), false)) },
        commit: commit ? { tresc: h("span", { klasa: "projects-wersja" }, h("span", { klasa: "projects-commit" }, h("span", { klasa: "mono" }, reposShortSha(commit.sha)), " " + commit.subject),
          drugaLinia((item.default_branch || "") + (commit.time ? " · " + projectsAge(commit.time) : ""), false)) } : (item.default_branch ? item.default_branch : null),
        pr: github ? { tresc: github.open_prs ? projectsBadge("info", String(github.open_prs), ilosc(github.open_prs, "otwarty PR", "otwarte PR", "otwartych PR")) : h("span", { klasa: "k-maly" }, "0") } : null,
        ci: github ? { tresc: reposCiBadge(item.ci, "ci|" + item.id) } : null,
        klony: item.clones.length ? { tresc: h("span", { klasa: "projects-wersja" }, h("span", { klasa: "projects-wiersz-plakietek" }, reposStateBadge(item.worst_state, "stan|" + item.id),
          states.length > 1 ? h("span", { klasa: "k-maly" }, states.length + " klony") : null),
          drugaLinia([item.dirty_total ? ilosc(item.dirty_total, "zmiana", "zmiany", "zmian") : null, first && first.upstream !== undefined ? reposDivergenceText(first) : null].filter(Boolean).join(" · "), false)) }
          : { tresc: reposStateBadge("none", "stan|" + item.id) },
        linki: first ? { tresc: reposCloneLinks(item.id, first, "linki|" + item.id) } : null,
      },
    };
  });
}

function reposNotes(data) {
  const notes = [];
  if (!data.github.ok) notes.push(komunikat("uwaga", "GitHub: " + ((data.github.error && data.github.error.message) || "brak danych.") + " Lista pokazuje tylko lokalne klony."));
  for (const s of data.servers) if (!s.ok) notes.push(komunikat("uwaga", "Serwer " + s.server + ": " + ((s.error && s.error.message) || "brak odpowiedzi") + " Klony tego serwera nie są na liście."));
  return notes;
}

export function repositoriesView(t) {
  const resource = reposState.list;
  const base = {
    tytul: "Repozytoria", kicker: "Agenci", h1: "Repozytoria", lead: "Repozytoria DanacoGroup z GitHuba i ich lokalne klony na serwerach: gałąź, commit, PR, CI i rozjazd z originem.",
    refresh: () => reposLoadList(true), freshness: { at: resource.fetchedAt || null, source: "manual", connected: serviceConnected() },
  };
  if (!serviceConnected()) return Object.assign(base, { tresc: [komunikat("info", "Repozytoria są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  reposLoadList(false);
  const waiting = projectsWaiting(resource, "repozytoria", () => reposLoadList(true), "repos|lista");
  if (waiting) return Object.assign(base, { tresc: [waiting] });
  const data = reposNormalize(resource.data);
  const query = projectsQuery(t);
  const filter = reposParseFilter(query.filtr);
  const sortId = reposParseSort(query.sort);
  const visible = reposSort(reposFilter(data.items, query), sortId);
  const stats = reposStats(data.items);
  const bar = projectsFilterBar({
    key: "repos", search: "Szukaj repozytorium, commitu, katalogu", query, filter, options: reposFilterOptions(data.items, data.serverNames), sorts: REPOS_SORTS, sort: sortId,
    format: reposFormatFilter, stateLabel: "Pokaż",
  });
  return Object.assign(base, {
    statystyki: [
      { etykieta: "Repozytoria", wartosc: stats.repositories, kontekst: stats.clones + " klonów na serwerach" },
      { etykieta: "Ze zmianami", wartosc: stats.dirty, kontekst: "niezatwierdzone w klonie" },
      { etykieta: "Rozjazd", wartosc: stats.diverged, kontekst: "klon i origin różnią się" },
      { etykieta: "Otwarte PR", wartosc: stats.openPrs, kontekst: stats.ciFailed ? stats.ciFailed + " z CI, które nie przechodzi" : "CI przechodzi" },
    ],
    tresc: [h("div", { klasa: "projects-tresc", klucz: "repos|tresc" }, reposNotes(data), bar, blok({ klucz: "repos-lista" }, tabela({
      id: "repos-tabela", rejestr: "repozytoriaLista", etykieta: "Repozytoria", zaznaczanie: { nazwa: "repozytoria" },
      kolumny: [
        { id: "repozytorium", naglowek: "Repozytorium", glowna: true }, { id: "klony", naglowek: "Klony" }, { id: "ci", naglowek: "CI", priorytet: 2 }, { id: "pr", naglowek: "PR", priorytet: 2 },
        { id: "commit", naglowek: "Ostatni commit", priorytet: 3 }, { id: "linki", naglowek: "Przejdź do", priorytet: 3, akcja: true },
      ],
      wiersze: reposListRows(visible),
      pusty: data.items.length ? "Żadne repozytorium nie pasuje do filtrów." : "Nie znaleziono repozytoriów ani klonów.",
    })))],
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
  const blocks = [blok({ klucz: "repos-fakty", tytul: "Podsumowanie" }, projectsFacts("repos|fakty", [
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
  ]), github && github.url ? h("p", { klasa: "projects-linki", klucz: "repos|linki" }, projectsExternalLink(github.url, "Otwórz na GitHubie", "gh"), projectsActionLink("Git", reposGitAddress(item.id, item.clones[0] || null), "Strona Git tego repozytorium.", "git")) : null)];
  if (item.github_error && !github) blocks.unshift(komunikat("uwaga", "GitHub: " + (item.github_error.message || item.github_error) + " Widać tylko dane lokalnych klonów."));
  return blocks;
}

function reposDirtySamples(clone) {
  if (!clone.dirty_count) return null;
  const samples = tablica(clone.samples);
  return h("details", { klasa: "projects-szczegoly", klucz: "repos|zmiany|" + clone.server + "|" + clone.path },
    h("summary", null, ilosc(clone.dirty_count, "zmiana", "zmiany", "zmian") + (clone.untracked ? ", w tym " + clone.untracked + " nieśledzonych" : "")),
    h("ul", { klasa: "projects-lista-plikow" }, samples.map((s, i) => h("li", { klucz: "plik|" + i }, h("span", { klasa: "mono" }, s.xy + " " + s.path)))),
    samples.length < clone.dirty_count ? h("p", { klasa: "k-maly" }, "Pokazano " + samples.length + " z " + clone.dirty_count + " zmian.") : null);
}

function reposBranchesInfo(clone) {
  const branches = tablica(clone.branches_unpushed);
  if (!branches.length) return null;
  return h("details", { klasa: "projects-szczegoly", klucz: "repos|galezie|" + clone.server + "|" + clone.path },
    h("summary", null, "Gałęzie przed originem: " + (clone.branches_unpushed_total || branches.length)),
    h("ul", { klasa: "projects-lista-plikow" }, branches.map((b, i) => h("li", { klucz: "galaz|" + i }, h("span", { klasa: "mono" }, b.branch),
      " — " + (b.reason === "no-upstream" ? "bez upstreamu" : b.reason === "gone" ? "upstream usunięty" : "+" + b.ahead + " −" + b.behind)))));
}

function reposClones(item) {
  return [blok({ klucz: "repos-klony", tytul: "Lokalne klony", podtytul: "Stan odczytany z git bez sieci: rozjazd liczy się względem ostatnio pobranego origin." }, tabela({
    id: "repos-tabela-klonow", rejestr: "repozytoriaKlony", etykieta: "Lokalne klony repozytorium", zaznaczanie: false,
    kolumny: [
      { id: "klon", naglowek: "Klon", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "galaz", naglowek: "Gałąź", priorytet: 2 }, { id: "rozjazd", naglowek: "Względem origin", priorytet: 2 },
      { id: "zmiany", naglowek: "Zmiany", priorytet: 2 }, { id: "commit", naglowek: "Commit", priorytet: 3 }, { id: "pobrano", naglowek: "Pobrano", priorytet: 4 }, { id: "linki", naglowek: "Przejdź do", priorytet: 3, akcja: true },
    ],
    wiersze: item.clones.map((c) => ({
      klucz: c.server + "|" + c.path,
      komorki: {
        klon: { tresc: h("span", { klasa: "projects-wersja" }, h("span", { klasa: "tabela-nazwa-wiersza" }, c.server), drugaLinia(c.path, true)) },
        stan: { tresc: h("span", { klasa: "projects-wersja" }, reposStateBadge(c.state, "stan|" + c.server + "|" + c.path), c.operation ? drugaLinia("trwa: " + c.operation, false) : null,
          c.error || c.blocked ? drugaLinia(c.error || c.blocked, false) : null) },
        galaz: { tresc: h("span", { klasa: "projects-wersja" }, h("span", { klasa: "mono" }, c.branch || "odłączona"), drugaLinia(c.default_branch && c.default_branch !== c.branch ? "domyślna: " + c.default_branch : null, false)) },
        rozjazd: c.error ? null : reposDivergenceText(c),
        zmiany: c.dirty_count === null || c.dirty_count === undefined ? null : { tresc: h("span", { klasa: "projects-wersja" }, String(c.dirty_count), reposDirtySamples(c)) },
        commit: c.head ? { tresc: h("span", { klasa: "projects-wersja" }, h("span", { klasa: "projects-commit" }, h("span", { klasa: "mono" }, reposShortSha(c.head.sha)), " " + c.head.subject),
          drugaLinia(projectsAge(c.head.time), false), reposBranchesInfo(c)) } : null,
        pobrano: projectsTime(c.fetched),
        linki: { tresc: reposCloneLinks(item.id, c, "linki|" + c.server + "|" + c.path) },
      },
    })),
    pusty: "Żaden serwer nie ma lokalnego klonu tego repozytorium.",
  }))];
}

function reposPulls(item) {
  const prs = item.github ? tablica(item.github.pull_requests) : [];
  return [blok({ klucz: "repos-pr", tytul: "Otwarte pull requesty", podtytul: item.github && item.github.url ? undefined : "Dane GitHuba są niedostępne." }, tabela({
    id: "repos-tabela-pr", rejestr: "repozytoriaPr", etykieta: "Otwarte pull requesty", zaznaczanie: false,
    kolumny: [{ id: "pr", naglowek: "PR", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "ci", naglowek: "CI", priorytet: 2 }, { id: "galezie", naglowek: "Gałęzie", priorytet: 2 }, { id: "autor", naglowek: "Autor", priorytet: 3 }, { id: "zmieniono", naglowek: "Zmieniono", priorytet: 3 }],
    wiersze: prs.map((pr) => ({ klucz: String(pr.number), komorki: {
      pr: { tresc: h("span", { klasa: "projects-wersja" }, projectsExternalLink(pr.url, "#" + pr.number + " " + pr.title), null) },
      stan: { tresc: projectsBadge(reposPullState(pr).level, reposPullState(pr).label) }, ci: pr.ci ? { tresc: reposCiBadge(pr.ci, "ci|pr|" + pr.number) } : null,
      galezie: { tresc: h("span", { klasa: "mono" }, pr.head + " → " + pr.base) }, autor: pr.author, zmieniono: projectsTime(pr.updated),
    } })),
    pusty: "Repozytorium nie ma otwartych pull requestów.",
  }))];
}

function reposCi(item) {
  const github = item.github;
  const checks = github ? tablica(github.ci_checks) : [];
  const runs = github ? tablica(github.runs) : [];
  const concl = (c, s) => (c === "success" ? ["ok", "Udany"] : c === "failure" || c === "timed_out" || c === "error" ? ["krytyczne", "Nieudany"] : s && s !== "completed" ? ["uwaga", "W toku"] : ["neutralna", c || "—"]);
  return [
    blok({ klucz: "repos-ci-commit", tytul: "CI ostatniego commita", podtytul: github && github.last_commit ? reposShortSha(github.last_commit.sha) + " " + github.last_commit.subject : null }, tabela({
      id: "repos-tabela-ci", rejestr: "repozytoriaCi", etykieta: "Sprawdzenia CI ostatniego commita", zaznaczanie: false,
      kolumny: [{ id: "nazwa", naglowek: "Sprawdzenie", glowna: true }, { id: "wynik", naglowek: "Wynik" }],
      wiersze: checks.map((c, i) => ({ klucz: i + "|" + c.name, komorki: { nazwa: { tresc: c.url ? projectsExternalLink(c.url, c.name) : h("span", { klasa: "tabela-nazwa-wiersza" }, c.name) }, wynik: { tresc: projectsBadge(concl(c.conclusion, c.status)[0], concl(c.conclusion, c.status)[1]) } } })),
      pusty: "Ostatni commit nie ma przebiegów CI ani statusów.",
    })),
    blok({ klucz: "repos-przebiegi", tytul: "Ostatnie przebiegi Actions" }, tabela({
      id: "repos-tabela-przebiegow", rejestr: "repozytoriaPrzebiegi", etykieta: "Ostatnie przebiegi GitHub Actions", zaznaczanie: false,
      kolumny: [{ id: "nazwa", naglowek: "Workflow", glowna: true }, { id: "wynik", naglowek: "Wynik" }, { id: "galaz", naglowek: "Gałąź", priorytet: 2 }, { id: "zdarzenie", naglowek: "Zdarzenie", priorytet: 3 }, { id: "czas", naglowek: "Czas", priorytet: 2 }],
      wiersze: runs.map((r) => ({ klucz: String(r.id), komorki: { nazwa: { tresc: r.url ? projectsExternalLink(r.url, r.name || "workflow") : (r.name || "workflow") }, wynik: { tresc: projectsBadge(concl(r.conclusion, r.status)[0], concl(r.conclusion, r.status)[1]) },
        galaz: { tresc: h("span", { klasa: "mono" }, r.branch || "—") }, zdarzenie: r.event, czas: projectsTime(r.time) } })),
      pusty: "Repozytorium nie ma przebiegów GitHub Actions.",
    })),
  ];
}

export function repositoryView(t) {
  const id = t.id;
  const base = { tytul: id, okruszek: id, kicker: "Agenci", h1: id, lead: "Stan repozytorium na GitHubie i w lokalnych klonach.", refresh: () => reposLoadDetail(id, true) };
  if (!serviceConnected()) return Object.assign(base, { tresc: [komunikat("info", "Repozytorium jest dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  const resource = reposDetailResource(id);
  reposLoadDetail(id, false);
  Object.assign(base, { freshness: { at: resource.fetchedAt || null, source: "manual", connected: true } });
  const waiting = projectsWaiting(resource, "repozytorium", () => reposLoadDetail(id, true), "repos|szczegoly|" + id);
  if (waiting) return Object.assign(base, { tresc: [waiting] });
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
    tresc: [h("div", { klasa: "projects-tresc", klucz: "repos|tresc|" + tab }, content)],
  });
}
