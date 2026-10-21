import { h } from "../../wspolne/drzewo-dom.js";
import { ilosc, tablica } from "../../wspolne/formatowanie.js";
import { blok } from "../blok/blok.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { drugaLinia, linkWiersza, tabela } from "../tabela/tabela.js";
import {
  PROJECTS_MAX_AGE_MS, projectsActionLink, projectsAge, projectsBadge, projectsClient, projectsConnected, projectsDisabledAction, projectsExternalLink, projectsFacts,
  projectsFetch, projectsFilterBar, projectsQuery, projectsResource, projectsTime, projectsWaiting,
} from "./projects-ui.js";
import {
  PROJECTS_SORTS, PROJECT_CANDIDATE_STATUS, PROJECT_LAYOUT_LABELS, PROJECT_TABS, projectsAddress, projectsCandidateLabel, projectsDetailTab, projectsFilter, projectsFilterOptions,
  projectsFormatFilter, projectsLinks, projectsNormalize, projectsParseFilter, projectsParseSort, projectsPreviewItems, projectsRegistryRows, projectsReleaseResult, projectsShortCommit,
  projectsSort, projectsStageLabel, projectsStats,
} from "./projects-model.js";

/* ---------- Projekty: lista `#/projekty` i szczegóły `#/projekty/:id` (karty w `?karta=`, serwer w `?serwer=`) ----------
   Dane z `GET /api/projects` (projekty obu serwerów) i `GET /api/projects/detail`; strona tylko czyta. Sekcja „Podgląd” prowadzi do wbudowanej przeglądarki
   (`#/przegladarka?url=…`) dla produkcji i każdego kandydata z przedsionka. */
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

/* ---------- Lista ---------- */
function projectsListRows(items, ambiguous) {
  return items.map((item) => {
    const address = projectsAddress(item, ambiguous);
    const production = item.production;
    const release = item.last_release;
    const links = projectsLinks(item);
    return {
      klucz: item.key,
      komorki: {
        projekt: { tresc: h("span", { klasa: "projects-nazwa" }, linkWiersza(item.id, address, "Szczegóły projektu " + item.id), drugaLinia(item.title)) },
        serwer: item.server,
        produkcja: production.version ? { tresc: h("span", { klasa: "projects-wersja" }, h("span", { klasa: "mono" }, production.version), drugaLinia(projectsAge(production.since), false)) }
          : { tresc: h("span", { klasa: "brak", opis: "Projekt nie ma wydania na produkcji (tylko dane albo katalog bez etapów)." }, "brak wydania") },
        kandydat: projectsCandidateCell(item, "kand|" + item.key),
        adres: item.address ? { tresc: projectsExternalLink(item.address, item.address.replace(/^https?:\/\//, ""), "adres|" + item.key) } : null,
        uslugi: { tresc: projectsServicesBadge(item, "usl|" + item.key) },
        wydanie: release ? { tresc: h("span", { klasa: "projects-wersja" }, h("span", { klasa: "mono" }, release.version), drugaLinia(projectsAge(release.time), false)) } : null,
        sesje: item.sessions_summary.count ? { tresc: h("span", { klasa: "projects-wersja" }, String(item.sessions_summary.count), item.sessions_summary.active
          ? drugaLinia(item.sessions_summary.active + " aktywnych", false) : drugaLinia(projectsAge(item.sessions_summary.last_activity), false)) } : "0",
        repozytorium: links.repository ? { tresc: linkWiersza(item.repo_name, links.repository, "Strona repozytorium " + item.repo_name) } : (item.repo_name ? { tresc: h("span", { klasa: "k-maly" }, "bez GitHuba") } : null),
      },
    };
  });
}

function projectsServerNotes(data) {
  const notes = [];
  for (const s of data.servers) {
    if (!s.ok) notes.push(komunikat("uwaga", "Serwer " + s.server + ": " + ((s.error && s.error.message) || "brak odpowiedzi") + " Projekty tego serwera nie są na liście."));
    for (const note of tablica(s.notes)) notes.push(komunikat("info", s.server + ": " + note));
  }
  return notes;
}

export function projectsView(t) {
  const resource = projectsState.list;
  const base = {
    tytul: "Projekty", kicker: "Agenci · Projekty", h1: "Projekty", lead: "Wersja produkcji, kandydaci z przedsionka, adresy, usługi i sesje projektów obu serwerów.",
    refresh: () => projectsLoadList(true), freshness: { at: resource.fetchedAt || null, source: "manual", connected: projectsConnected() },
  };
  if (!projectsConnected()) return Object.assign(base, { tresc: [komunikat("info", "Projekty są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] });
  projectsLoadList(false);
  const waiting = projectsWaiting(resource, "projekty", () => projectsLoadList(true), "projects|lista");
  if (waiting) return Object.assign(base, { tresc: [waiting] });
  const data = projectsNormalize(resource.data);
  const query = projectsQuery(t);
  const filter = projectsParseFilter(query.filtr);
  const sortId = projectsParseSort(query.sort);
  const visible = projectsSort(projectsFilter(data.items, query), sortId);
  const stats = projectsStats(data.items);
  const bar = projectsFilterBar({
    key: "projects", search: "Szukaj projektu, wersji, adresu, usługi", query, filter, options: projectsFilterOptions(data.items, data.serverNames), sorts: PROJECTS_SORTS, sort: sortId,
    format: projectsFormatFilter, stateLabel: "Pokaż",
  });
  return Object.assign(base, {
    statystyki: [
      { etykieta: "Projekty", wartosc: stats.projects, kontekst: "na " + ilosc(data.serverNames.length, "serwerze", "serwerach", "serwerach") },
      { etykieta: "Z kandydatem", wartosc: stats.withCandidate, kontekst: "czeka w przedsionku" },
      { etykieta: "Usługi nie działają", wartosc: stats.stoppedServices, kontekst: "produkcyjne" },
      { etykieta: "Aktywne sesje", wartosc: stats.activeSessions, kontekst: "agentów w projektach" },
    ],
    tresc: [h("div", { klasa: "projects-tresc", klucz: "projects|tresc" }, projectsServerNotes(data), bar, blok({ klucz: "projects-lista" }, tabela({
      id: "projects-tabela", rejestr: "projektyLista", etykieta: "Projekty", zaznaczanie: { nazwa: "projekty" },
      kolumny: [
        { id: "projekt", naglowek: "Projekt", glowna: true }, { id: "produkcja", naglowek: "Produkcja" }, { id: "kandydat", naglowek: "Kandydat", priorytet: 2 },
        { id: "uslugi", naglowek: "Usługi", priorytet: 2 }, { id: "adres", naglowek: "Adres", priorytet: 4 }, { id: "wydanie", naglowek: "Wydanie", priorytet: 4 },
        { id: "sesje", naglowek: "Sesje", priorytet: 3 }, { id: "repozytorium", naglowek: "Repozytorium", priorytet: 3 }, { id: "serwer", naglowek: "Serwer", priorytet: 2 },
      ],
      wiersze: projectsListRows(visible, data.ambiguous),
      pusty: data.items.length ? "Żaden projekt nie pasuje do filtrów." : "Serwery nie mają projektów w katalogu danaco-projects.",
    })))],
  });
}

/* ---------- Szczegóły ---------- */
function projectsPreviewBlock(project) {
  const items = projectsPreviewItems(project);
  return blok({ klucz: "projects-podglad", tytul: "Podgląd", podtytul: "Otwiera adres w wbudowanej przeglądarce panelu: produkcja i każdy kandydat z przedsionka." },
    h("ul", { klasa: "projects-podglad", klucz: "projects|podglad" }, items.map((item) => h("li", { klasa: ["projects-podglad-wiersz", !item.href && "projects-podglad-brak"], klucz: "projects|podglad|" + item.id },
      h("span", { klasa: "projects-podglad-opis" }, h("strong", null, item.label), h("span", { klasa: "k-maly" }, item.detail),
        item.url ? h("span", { klasa: "mono projects-adres" }, item.url) : null,
        item.reason ? h("span", { klasa: "k-maly projects-powod" }, item.reason) : null),
      item.href ? projectsActionLink("Otwórz podgląd", item.href, "Otwiera " + item.url + " w wbudowanej przeglądarce panelu.", "podglad|" + item.id, item.id === "produkcja")
        : projectsDisabledAction("Otwórz podgląd", item.reason, "podglad|" + item.id)))));
}

function projectsCandidatesBlock(project) {
  const candidates = tablica(project.candidates);
  return blok({ klucz: "projects-kandydaci", tytul: "Kandydaci", podtytul: "Wersje z przedsionka (staging): adres, wersja i stan względem produkcji." },
    tabela({
      id: "projects-tabela-kandydatow", rejestr: "projektyKandydaci", etykieta: "Kandydaci z przedsionka", zaznaczanie: false,
      kolumny: [{ id: "wersja", naglowek: "Wersja", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "relacja", naglowek: "Względem produkcji", priorytet: 2 }, { id: "adres", naglowek: "Adres", priorytet: 2 },
        { id: "test", naglowek: "Test", priorytet: 3 }, { id: "zrodlo", naglowek: "Źródło", priorytet: 4 }],
      wiersze: candidates.map((c, index) => {
        const status = PROJECT_CANDIDATE_STATUS[c.status] || PROJECT_CANDIDATE_STATUS.unknown;
        return {
          klucz: index + "|" + c.version + "|" + c.source,
          komorki: {
            wersja: { tresc: h("span", { klasa: "projects-wersja" }, h("span", { klasa: "mono tabela-nazwa-wiersza" }, projectsCandidateLabel(c)), drugaLinia(projectsShortCommit(c.commit), true)) },
            stan: { tresc: projectsBadge(status.level, status.label, status.hint) },
            relacja: { newer: "Nowszy", older: "Starszy", same: "Ta sama", unknown: "Nieznana" }[c.relation] || "Nieznana",
            adres: c.address ? { tresc: h("span", { klasa: "projects-wersja" }, h("span", { klasa: "mono" }, c.address),
              c.listening === true ? drugaLinia("nasłuchuje", false) : (c.listening === false ? drugaLinia(c.ephemeral ? "tylko w czasie testu" : "nie nasłuchuje", false) : null)) } : null,
            test: c.test ? c.test.passed + " OK, " + c.test.failed + " błędów" : null,
            zrodlo: { current: "dowiązanie current", "last-test": "ostatni test", registry: "rejestr wydań" }[c.source] || c.source,
          },
        };
      }),
      pusty: "Przedsionek nie ma kandydata: nie ma wydania w etapie staging.",
    }));
}

function projectsAddressesBlock(project) {
  const sources = { readme: "opis projektu", "caddy-root": "katalog w Caddy", "caddy-proxy": "proxy Caddy", service: "port usługi" };
  return blok({ klucz: "projects-adresy", tytul: "Adresy", podtytul: "Domeny z Caddy i opisu projektu oraz lokalne porty usług." },
    tabela({
      id: "projects-tabela-adresow", rejestr: "projektyAdresy", etykieta: "Adresy projektu", zaznaczanie: false,
      kolumny: [{ id: "adres", naglowek: "Adres", glowna: true }, { id: "etap", naglowek: "Etap" }, { id: "zrodlo", naglowek: "Źródło", priorytet: 2 }, { id: "zasieg", naglowek: "Zasięg", priorytet: 3 }],
      wiersze: tablica(project.addresses).map((a, index) => ({ klucz: index + "|" + a.url + "|" + a.stage, komorki: {
        adres: { tresc: a.scope === "public" ? projectsExternalLink(a.url, a.url) : h("span", { klasa: "mono tabela-nazwa-wiersza" }, a.url) },
        etap: projectsStageLabel(a.stage), zrodlo: sources[a.source] || a.source, zasieg: a.scope === "public" ? "publiczny" : "lokalny na " + a.server,
      } })),
      pusty: "Nie ustalono żadnego adresu projektu (brak domeny w Caddy i portu usługi).",
    }));
}

function projectsOverviewFacts(project, links) {
  const production = project.production;
  return blok({ klucz: "projects-fakty", tytul: "Podsumowanie" }, projectsFacts("projects|fakty", [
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
  ]), links.repository || links.explorer || links.editor ? h("p", { klasa: "projects-linki", klucz: "projects|linki" },
    links.repository ? projectsActionLink("Repozytorium", links.repository, "Strona repozytorium: PR, CI i klony.", "link|repo") : null,
    links.explorer ? projectsActionLink("Eksplorator", links.explorer, "Otwiera katalog projektu w Eksploratorze plików.", "link|explorer") : null,
    links.editor ? projectsActionLink("Edytor README", links.editor, "Otwiera README.md projektu w Edytorze.", "link|editor") : null) : null);
}

function projectsReleasesCard(project) {
  const rows = projectsRegistryRows(project);
  return [
    blok({ klucz: "projects-rejestr", tytul: "Rejestr wydań", podtytul: project.registry_source ? "Źródło: " + project.registry_source : "Projekt nie prowadzi rejestru wydań." }, tabela({
      id: "projects-tabela-rejestru", rejestr: "projektyRejestr", etykieta: "Rejestr wydań projektu", zaznaczanie: false,
      kolumny: [{ id: "czas", naglowek: "Czas", glowna: true }, { id: "etap", naglowek: "Etap" }, { id: "wersja", naglowek: "Wersja" }, { id: "wynik", naglowek: "Wynik", priorytet: 2 },
        { id: "uwagi", naglowek: "Uwagi", priorytet: 3 }, { id: "program", naglowek: "Program", priorytet: 4 }],
      wiersze: rows.map((r) => {
        const result = projectsReleaseResult(r.result);
        return { klucz: r.key, komorki: {
          czas: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, projectsTime(r.time) || "—") }, etap: projectsStageLabel(r.stage),
          wersja: { tresc: h("span", { klasa: "projects-wersja" }, h("span", { klasa: "mono" }, r.version), drugaLinia(projectsShortCommit(r.commit), true)) },
          wynik: { tresc: projectsBadge(result.level, result.label) },
          uwagi: r.kind === "rollback" ? "cofnięcie" + (r.previous ? " z " + r.previous : "") : (r.until ? "do " + projectsTime(r.until) : (r.stage === "production" ? "na produkcji" : null)), program: r.program,
        } };
      }),
      pusty: "Brak wpisów w rejestrze wydań.",
    })),
    blok({ klucz: "projects-wydania", tytul: "Katalogi wydań", podtytul: "Wydania produkcji na dysku (najnowsze pierwsze)." }, tabela({
      id: "projects-tabela-wydan", rejestr: "projektyWydania", etykieta: "Katalogi wydań projektu", zaznaczanie: false,
      kolumny: [{ id: "wydanie", naglowek: "Wydanie", glowna: true }, { id: "wersja", naglowek: "Wersja" }, { id: "program", naglowek: "Program", priorytet: 2 }, { id: "zbudowano", naglowek: "Zbudowano", priorytet: 2 }, { id: "zmieniono", naglowek: "Zmieniono", priorytet: 3 }],
      wiersze: tablica(project.releases).map((r, index) => ({ klucz: index + "|" + r.release + "|" + r.program, komorki: {
        wydanie: { tresc: h("span", { klasa: "mono tabela-nazwa-wiersza" }, r.release) }, wersja: { tresc: h("span", { klasa: "mono" }, r.version) }, program: r.program,
        zbudowano: projectsTime(r.built), zmieniono: projectsTime(r.modified),
      } })),
      pusty: "Projekt nie ma katalogów wydań produkcji.",
    })),
  ];
}

function projectsServicesCard(project, links) {
  return [blok({ klucz: "projects-uslugi", tytul: "Usługi systemd", podtytul: "Jednostki, które wskazują ten projekt w pliku usługi.", link: { tekst: "Usługi serwera", adres: links.services } }, tabela({
    id: "projects-tabela-uslug", rejestr: "projektyUslugi", etykieta: "Usługi projektu", zaznaczanie: false,
    kolumny: [{ id: "usluga", naglowek: "Usługa", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "etap", naglowek: "Etap", priorytet: 2 }, { id: "od", naglowek: "Działa od", priorytet: 3 }, { id: "porty", naglowek: "Porty", priorytet: 3 }, { id: "restarty", naglowek: "Restarty", priorytet: 4 }],
    wiersze: tablica(project.services).map((u) => {
      const level = u.active_state === "active" ? "ok" : (u.active_state === "failed" ? "krytyczne" : "neutralna");
      return { klucz: u.unit, komorki: {
        usluga: { tresc: linkWiersza(u.unit.replace(/\.service$/, ""), "#/serwer/" + encodeURIComponent(project.server) + "/uslugi/" + encodeURIComponent(u.unit), "Szczegóły usługi " + u.unit) },
        stan: { tresc: projectsBadge(level, { active: "Działa", inactive: "Zatrzymana", failed: "Błąd" }[u.active_state] || "Nieznany", u.sub_state || null) }, etap: projectsStageLabel(u.stage),
        od: projectsTime(u.since), porty: u.ports && u.ports.length ? u.ports.join(", ") : null, restarty: Number.isFinite(u.restarts) ? String(u.restarts) : null,
      } };
    }),
    pusty: "Żadna usługa systemd nie wskazuje tego projektu.",
  }))];
}

function projectsSessionsCard(project, links) {
  const sessions = project.sessions || { count: 0, active: 0, items: [] };
  return [blok({ klucz: "projects-sesje", tytul: "Agenci i sesje", podtytul: sessions.count + " sesji, w tym " + sessions.active + " aktywnych (ostatnia aktywność w ciągu 15 minut).", link: { tekst: "Sesje serwera", adres: links.sessions } }, tabela({
    id: "projects-tabela-sesji", rejestr: "projektySesje", etykieta: "Sesje pracujące nad projektem", zaznaczanie: false,
    kolumny: [{ id: "sesja", naglowek: "Sesja", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "konto", naglowek: "Konto", priorytet: 2 }, { id: "rodzaj", naglowek: "Rodzaj", priorytet: 3 }, { id: "aktywnosc", naglowek: "Ostatnia aktywność", priorytet: 2 }],
    wiersze: tablica(sessions.items).map((s, index) => ({ klucz: index + "|" + s.key, komorki: {
      sesja: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, s.title || "Sesja bez tytułu") }, stan: { tresc: s.active ? projectsBadge("ok", "Aktywna") : projectsBadge("neutralna", "Zakończona") },
      konto: s.account, rodzaj: { aplikacja: "aplikacja", asystent: "asystent", "wlasciciel-terminal": "terminal", "wlasciciel-aplikacja": "aplikacja właściciela", inne: "inne" }[s.category] || s.category,
      aktywnosc: projectsTime(s.last_activity),
    } })),
    pusty: "Żadna sesja Code CLI nie ma tego projektu jako katalogu roboczego.",
  }))];
}

function projectsDescriptionCard(project) {
  return [blok({ klucz: "projects-opis", tytul: "README projektu", podtytul: project.purpose || null },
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
  const list = projectsState.list.data ? projectsNormalize(projectsState.list.data) : null;
  const found = list ? list.items.find((i) => i.id === id) : null;
  return found ? { server: found.server, explicit: false, ambiguous: list.ambiguous.has(id) } : { server: null, explicit: false, list };
}

export function projectView(t) {
  const id = t.id;
  const base = { tytul: id, okruszek: id, kicker: "Agenci · Projekt", h1: id, lead: "Wersja produkcji, wydania, kandydaci, usługi i sesje projektu.", refresh: () => null };
  if (!projectsConnected()) return Object.assign(base, { tresc: [komunikat("info", "Projekt jest dostępny, gdy strona ma połączenie z usługą diagnostyki.")] });
  const resolved = projectsResolveServer(t, id);
  if (resolved.server === null) {
    projectsLoadList(false);
    const waiting = projectsWaiting(projectsState.list, "listę projektów", () => projectsLoadList(true), "projects|szczegoly-lista");
    return Object.assign(base, { refresh: () => projectsLoadList(true), tresc: [waiting || komunikat("krytyczne", "Nie ma projektu „" + id + "” na żadnym serwerze.")] });
  }
  const resource = projectsDetailResource(resolved.server + ":" + id);
  projectsLoadDetail(resolved.server, id, false);
  Object.assign(base, { refresh: () => projectsLoadDetail(resolved.server, id, true), freshness: { at: resource.fetchedAt || null, source: "manual", connected: true } });
  const waiting = projectsWaiting(resource, "projekt", () => projectsLoadDetail(resolved.server, id, true), "projects|szczegoly|" + id);
  if (waiting) return Object.assign(base, { tresc: [waiting] });
  const raw = resource.data.project;
  const item = projectsNormalize({ projects: [raw], servers: [] }).items[0];
  const links = projectsLinks(item);
  const tab = projectsDetailTab(t.parametry ? t.parametry.karta : null);
  const production = projectsPreviewItems(raw)[0];
  const content = { przeglad: () => [projectsOverviewFacts(raw, links), projectsPreviewBlock(raw), projectsCandidatesBlock(raw), projectsAddressesBlock(raw)], wydania: () => projectsReleasesCard(raw),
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
    tresc: [h("div", { klasa: "projects-tresc", klucz: "projects|tresc|" + tab }, content)],
  });
}
