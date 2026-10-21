/* ---------- Projekty: dane widoków bez DOM i bez importów (testy w node: testy/modele_js/projects-model.test.mjs) ----------
   Odpowiedź `GET /api/projects` (projekty obu serwerów) i `GET /api/projects/detail` zamieniana jest na wpisy listy z polami pochodnymi (kandydat, podsumowanie usług, tekst do szukania),
   a stan filtrów, szukania i sortowania żyje w adresie (`?q=`, `?filtr=stan:z-kandydatem,serwer:danaco-nexus`, `?sort=wydanie`). Nazwy najwyższego poziomu mają przedrostek „projects”,
   bo moduły pakietu są sklejane w jeden skrypt. */
export const PROJECTS_STATE_FILTERS = [
  { id: "wszystkie", label: "Wszystkie" },
  { id: "z-kandydatem", label: "Z kandydatem" },
  { id: "usluga-stoi", label: "Usługa nie działa" },
  { id: "bez-wydan", label: "Bez wydań" },
  { id: "aktywne-sesje", label: "Aktywne sesje" },
];

export const PROJECTS_SORTS = [
  { id: "nazwa", label: "Nazwa" },
  { id: "wydanie", label: "Ostatnie wydanie" },
  { id: "sesje", label: "Sesje" },
  { id: "serwer", label: "Serwer" },
];

export const PROJECT_TABS = [
  { id: "przeglad", label: "Przegląd" },
  { id: "wydania", label: "Wydania" },
  { id: "uslugi", label: "Usługi" },
  { id: "sesje", label: "Sesje" },
  { id: "opis", label: "Opis" },
];

export const PROJECT_CANDIDATE_STATUS = {
  ready: { label: "Gotowy", level: "info", hint: "Wersja z przedsionka czeka na wejście na produkcję." },
  failed: { label: "Nieudany", level: "krytyczne", hint: "Test albo wdrożenie w przedsionku nie przeszło; wersja nie weszła na produkcję." },
  "same-as-production": { label: "Jak produkcja", level: "ok", hint: "Przedsionek ma tę samą wersję co produkcja." },
  unknown: { label: "Nieznany", level: "neutralna", hint: "Nie da się ustalić stanu tego kandydata." },
};

export const PROJECT_LAYOUT_LABELS = {
  standard: "Etapy z wydaniami", elements: "Programy w etapach", diagnostic: "Rejestr i przedsionek", "data-only": "Tylko dane", empty: "Bez etapów",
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

/* ---------- Filtry w adresie ---------- */
export function projectsParseFilter(text) {
  const result = { stan: "wszystkie", serwer: "wszystkie" };
  for (const part of String(text || "").split(",")) {
    const [name, value] = part.split(":");
    if (name === "stan" && PROJECTS_STATE_FILTERS.some((f) => f.id === value)) result.stan = value;
    if (name === "serwer" && /^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$/.test(value || "")) result.serwer = value;
  }
  return result;
}

export function projectsFormatFilter(filter) {
  const parts = [];
  if (filter.stan && filter.stan !== "wszystkie") parts.push("stan:" + filter.stan);
  if (filter.serwer && filter.serwer !== "wszystkie") parts.push("serwer:" + filter.serwer);
  return parts.join(",");
}

export function projectsParseSort(text) {
  return PROJECTS_SORTS.some((s) => s.id === text) ? text : "nazwa";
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

export function projectsFilter(items, query) {
  const text = projectsNormalizeText(query.q).trim();
  const words = text.split(/\s+/).filter(Boolean);
  const filter = projectsParseFilter(query.filtr);
  return items.filter((item) => projectsMatchesState(item, filter.stan) && (filter.serwer === "wszystkie" || item.server === filter.serwer)
    && words.every((w) => item.search_text.includes(w)));
}

export function projectsSort(items, sortId) {
  const byName = (a, b) => a.id.localeCompare(b.id, "pl") || a.server.localeCompare(b.server, "pl");
  const list = items.slice();
  switch (sortId) {
    case "wydanie": return list.sort((a, b) => (b.last_release_time || "").localeCompare(a.last_release_time || "") || byName(a, b));
    case "sesje": return list.sort((a, b) => projectsNumber(b.sessions_summary.active) - projectsNumber(a.sessions_summary.active)
      || projectsNumber(b.sessions_summary.count) - projectsNumber(a.sessions_summary.count) || byName(a, b));
    case "serwer": return list.sort((a, b) => a.server.localeCompare(b.server, "pl") || byName(a, b));
    default: return list.sort(byName);
  }
}

export function projectsFilterOptions(items, serverNames) {
  const stateCounts = (state) => items.filter((i) => projectsMatchesState(i, state)).length;
  return {
    stan: PROJECTS_STATE_FILTERS.map((f) => ({ wartosc: f.id, tekst: f.label, liczba: stateCounts(f.id) })),
    serwer: [{ wartosc: "wszystkie", tekst: "Wszystkie", liczba: items.length }].concat((serverNames || []).map((s) => ({ wartosc: s, tekst: s, liczba: items.filter((i) => i.server === s).length }))),
  };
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
    if (!href) reason = "Kandydat nie ma adresu przedsionka.";
    else if (candidate.listening === false) reason = "Przedsionek nie nasłuchuje na tym porcie (próbna usługa działa tylko w czasie testu).";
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
  return stage === "production" ? "Produkcja" : stage === "staging" ? "Przedsionek" : stage || "—";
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
