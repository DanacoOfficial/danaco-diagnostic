// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Projekty: dane widoków bez DOM i bez importów (testy w node: tests/js_models/projects-model.test.mjs) ----------
   Odpowiedź `GET /api/projects` (projekty obu serwerów) i `GET /api/projects/detail` zamieniana jest na wpisy listy z polami pochodnymi (kandydat, podsumowanie usług, tekst do szukania),
   a stan szukania, filtrów i sortowania żyje w adresie (`?q=`, `?f=kandydat.tak,serwer.danaco-nexus`, `?sort=wydanie`) i obsługują go klocki `filter-list` i `data-table`. Nazwy najwyższego poziomu mają przedrostek „projects”,
   bo moduły pakietu są sklejane w jeden skrypt. */
export const PROJECT_TABS = [
  { id: "przeglad", label: "Przegląd" },
  { id: "wydania", label: "Wydania" },
  { id: "uslugi", label: "Usługi" },
  { id: "sesje", label: "Sesje" },
  { id: "opis", label: "Opis" },
];

export const PROJECT_CANDIDATE_STATUS = {
  ready: { label: "Gotowy", level: "info", hint: "Wersja ze stagingu czeka na wejście na produkcję." },
  failed: { label: "Nieudany", level: "krytyczne", hint: "Test albo wdrożenie na stagingu nie przeszło; wersja nie weszła na produkcję." },
  "same-as-production": { label: "Jak produkcja", level: "ok", hint: "Staging ma tę samą wersję co produkcja." },
  unknown: { label: "Nieznany", level: "neutralna", hint: "Nie da się ustalić stanu tego kandydata." },
};

export const PROJECT_LAYOUT_LABELS = {
  standard: "Etapy z wydaniami", elements: "Programy w etapach", diagnostic: "Rejestr i staging", "data-only": "Tylko dane", empty: "Bez etapów",
};

export const PROJECT_RELEASE_RESULTS = {
  ok: { label: "Udane", level: "ok" }, blad: { label: "Błąd", level: "krytyczne" }, failed: { label: "Błąd", level: "krytyczne" }, ready: { label: "Gotowe", level: "info" },
};

const PROJECTS_URL_PATTERN = /^https?:\/\/[^\s]+$/i;

function projectsText(value) {
  return typeof value === "string" ? value : "";
}

function projectsNumber(value) {
  return Number.isFinite(value) ? value : 0;
}

/* Skrót do porównań i szukania: małe litery bez polskich znaków. */
export function projectsNormalizeText(text) {
  return String(text || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/ł/g, "l");
}

export function projectsServicesSummary(services) {
  const list = Array.isArray(services) ? services : [];
  const production = list.filter((s) => s && s.stage === "production");
  const active = production.filter((s) => s.active_state === "active").length;
  const failed = production.filter((s) => s.active_state === "failed").length;
  return { total: production.length, active, failed, stopped: production.length - active, all: list.length };
}

/* Kandydat do pokazania na liście: pierwszy gotowy albo nieudany (nie „jak produkcja”). */
export function projectsMainCandidate(candidates) {
  const list = Array.isArray(candidates) ? candidates : [];
  return list.find((c) => c && c.status === "ready") || list.find((c) => c && c.status === "failed") || null;
}

export function projectsNormalizeItem(project) {
  const production = project.production && typeof project.production === "object" ? project.production : { version: null, programs: [], since: null, source: null };
  const services = projectsServicesSummary(project.services);
  const sessions = project.sessions && typeof project.sessions === "object" ? project.sessions : { count: 0, active: 0, last_activity: null };
  const candidate = projectsMainCandidate(project.candidates);
  const repo = project.github && project.github.repo ? project.github.repo : null;
  const item = Object.assign({}, project, {
    key: projectsText(project.server) + ":" + projectsText(project.id), production, services_summary: services, sessions_summary: sessions, main_candidate: candidate,
    repo_name: repo ? String(repo).split("/").pop() : (project.github && project.github.guess ? String(project.github.guess).split("/").pop() : null),
    repo_confirmed: !!repo, last_release_time: project.last_release && project.last_release.time ? project.last_release.time : "",
  });
  item.search_text = projectsNormalizeText([
    item.id, item.title, item.server, production.version, item.address, repo, item.owner && item.owner.user, project.layout && project.layout.kind,
    ...(Array.isArray(project.services) ? project.services.map((s) => s.unit) : []), ...(Array.isArray(project.candidates) ? project.candidates.map((c) => c.version) : []),
  ].filter(Boolean).join(" "));
  return item;
}

/* Wpisy listy z odpowiedzi API; `ambiguous` to nazwy projektów obecne na więcej niż jednym serwerze (ich adresy dostają `?serwer=`). */
export function projectsNormalize(data) {
  const projects = data && Array.isArray(data.projects) ? data.projects : [];
  const items = projects.filter((p) => p && typeof p.id === "string" && typeof p.server === "string").map(projectsNormalizeItem);
  const counts = new Map();
  for (const item of items) counts.set(item.id, (counts.get(item.id) || 0) + 1);
  const servers = data && Array.isArray(data.servers) ? data.servers : [];
  return { items, ambiguous: new Set(Array.from(counts).filter(([, n]) => n > 1).map(([id]) => id)), servers, serverNames: servers.map((s) => s.server) };
}

export function projectsAddress(item, ambiguous) {
  const base = "#/projekty/" + encodeURIComponent(item.id);
  return ambiguous && ambiguous.has(item.id) ? base + "?serwer=" + encodeURIComponent(item.server) : base;
}

/* ---------- Filtry listy (klocek `filter-list`: szukanie `?q=` i wymiary `?f=wymiar.wartość`) ---------- */
/* Wartość filtra bezpieczna w adresie (`?f=`): litery, cyfry, „_” i „-”, do 40 znaków. */
export function projectsToken(value) {
  const plain = String(value === null || value === undefined || value === "" ? "brak" : value).replace(/\u0142/g, "l").replace(/\u0141/g, "L").normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  return plain.replace(/[^A-Za-z0-9_-]/g, "_").slice(0, 40) || "brak";
}

export function projectsMatchesState(item, state) {
  switch (state) {
    case "z-kandydatem": return !!item.main_candidate;
    case "usluga-stoi": return item.services_summary.stopped > 0;
    case "bez-wydan": return !item.production.version;
    case "aktywne-sesje": return projectsNumber(item.sessions_summary.active) > 0;
    default: return true;
  }
}

/* Tekst, w którym szuka pole „Szukaj”: skrót bez polskich znaków i tytuł z diakrytykami. */
export function projectsSearchText(item) {
  return item.search_text + " " + String(item.title || "").toLowerCase();
}

/* Wymiary filtra: cztery cechy (każda z jedną opcją, bo cechy mogą się nakładać) i serwer. */
export function projectsFilterDimensions(serverNames) {
  const flag = (id, label, state, optionLabel) => ({ id, label, value: (i) => (projectsMatchesState(i, state) ? "tak" : "nie"), options: [{ value: "tak", label: optionLabel }] });
  return [
    flag("kandydat", "Kandydat", "z-kandydatem", "Z kandydatem"), flag("uslugi", "Usługi", "usluga-stoi", "Nie działają"), flag("wydania", "Wydania", "bez-wydan", "Bez wydań"), flag("sesje", "Sesje", "aktywne-sesje", "Aktywne"),
    { id: "serwer", label: "Serwer", value: (i) => projectsToken(i.server), options: (serverNames || []).map((s) => ({ value: projectsToken(s), label: s })) },
  ];
}

/* Kolejność domyślna listy: nazwa, potem serwer. */
export function projectsByName(items) {
  return items.slice().sort((a, b) => a.id.localeCompare(b.id, "pl") || a.server.localeCompare(b.server, "pl"));
}

export function projectsStats(items) {
  return {
    projects: items.length,
    withCandidate: items.filter((i) => i.main_candidate).length,
    stoppedServices: items.reduce((sum, i) => sum + i.services_summary.stopped, 0),
    activeSessions: items.reduce((sum, i) => sum + projectsNumber(i.sessions_summary.active), 0),
  };
}

/* ---------- Podgląd: linki do wbudowanej przeglądarki (`#/przegladarka?url=…`) ---------- */
export function projectsBrowserAddress(url) {
  return typeof url === "string" && PROJECTS_URL_PATTERN.test(url) ? "#/przegladarka?url=" + encodeURIComponent(url) : null;
}

export function projectsCandidateLabel(candidate) {
  return (candidate.program ? candidate.program + " " : "") + (candidate.version || "—");
}

/* Pozycje sekcji „Podgląd”: produkcja i każdy kandydat; bez adresu pozycja jest nieaktywna z powodem. */
export function projectsPreviewItems(project) {
  const items = [];
  const productionAddress = projectsBrowserAddress(project.address);
  items.push({
    id: "produkcja", label: "Produkcja", detail: project.production && project.production.version ? project.production.version : "brak wydania", url: project.address || null, href: productionAddress,
    reason: productionAddress ? null : "Projekt nie ma adresu produkcji (ani domeny w Caddy, ani portu usługi).",
  });
  for (const candidate of Array.isArray(project.candidates) ? project.candidates : []) {
    const href = projectsBrowserAddress(candidate.address);
    const status = PROJECT_CANDIDATE_STATUS[candidate.status] || PROJECT_CANDIDATE_STATUS.unknown;
    let reason = null;
    if (!href) reason = "Kandydat nie ma adresu stagingu.";
    else if (candidate.listening === false) reason = "Staging nie nasłuchuje na tym porcie (próbna usługa działa tylko w czasie testu).";
    items.push({
      id: "kandydat|" + (candidate.program || "") + "|" + candidate.version + "|" + candidate.source, label: "Kandydat " + projectsCandidateLabel(candidate), detail: status.label,
      url: candidate.address || null, href, reason, level: status.level, ephemeral: candidate.ephemeral === true, listening: candidate.listening,
    });
  }
  return items;
}

/* ---------- Szczegóły ---------- */
export function projectsDetailTab(value) {
  return PROJECT_TABS.some((t) => t.id === value) ? value : "przeglad";
}

export function projectsReleaseResult(result) {
  return PROJECT_RELEASE_RESULTS[result] || { label: result || "—", level: "neutralna" };
}

export function projectsRegistryRows(project) {
  return (Array.isArray(project.registry) ? project.registry : []).map((entry, index) => ({
    key: index + "|" + entry.release + "|" + entry.stage + "|" + entry.time, time: entry.time, stage: entry.stage, version: entry.version, program: entry.program, commit: entry.commit,
    result: entry.result, kind: entry.kind, previous: entry.previous, until: entry.until,
  }));
}

export function projectsStageLabel(stage) {
  return stage === "production" ? "Produkcja" : stage === "staging" ? "Staging" : stage || "—";
}

export function projectsShortCommit(commit) {
  return typeof commit === "string" && commit ? commit.slice(0, 8) : "";
}

/* Adresy powiązań projektu: repozytorium w „Repozytoriach”, katalog w Eksploratorze, README w Edytorze. */
export function projectsLinks(item) {
  const path = item.path;
  const server = encodeURIComponent(item.server);
  const encodePath = (p) => encodeURIComponent(p);
  return {
    repository: item.repo_name && item.repo_confirmed ? "#/repozytoria/" + encodeURIComponent(item.repo_name) : null,
    explorer: path ? "#/serwer/" + server + "/pliki/" + encodePath(path) : null,
    editor: path ? "#/serwer/" + server + "/edycja/" + encodePath(path + "/README.md") : null,
    services: "#/serwer/" + server + "/uslugi",
    sessions: "#/serwer/" + server + "/sesje",
  };
}
