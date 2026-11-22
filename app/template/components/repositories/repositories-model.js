// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Repozytoria: dane widoków bez DOM i bez importów (testy w node: tests/js_models/repositories-model.test.mjs) ----------
   Odpowiedź `GET /api/repositories` (repozytoria GitHub konta DanacoGroup połączone z lokalnymi klonami na obu serwerach) zamieniana jest na wpisy listy z polami pochodnymi,
   a filtry, szukanie i sortowanie żyją w adresie (`?q=`, `?f=rozjazd.tak,serwer-danaco-nexus.tak`, `?sort=wypchniecie`) i obsługują je klocki `filter-list` i `data-table`. Nazwy najwyższego poziomu mają przedrostek „repos”. */
export const REPOS_TABS = [
  { id: "przeglad", label: "Przegląd" },
  { id: "klony", label: "Klony" },
  { id: "pr", label: "Pull requesty" },
  { id: "ci", label: "Przebiegi CI" },
];

export const REPOS_CLONE_STATE = {
  clean: { label: "Czysty", level: "ok", hint: "Brak niezatwierdzonych zmian i rozjazdu z originem." },
  dirty: { label: "Zmiany", level: "uwaga", hint: "Klon ma niezatwierdzone zmiany w plikach." },
  ahead: { label: "Przed originem", level: "uwaga", hint: "Klon ma commity, których nie ma jeszcze w origin (do wypchnięcia)." },
  behind: { label: "Za originem", level: "uwaga", hint: "Origin ma commity, których klon jeszcze nie pobrał." },
  diverged: { label: "Rozjazd", level: "krytyczne", hint: "Klon i origin mają różne commity po obu stronach." },
  operation: { label: "Operacja w toku", level: "krytyczne", hint: "W klonie trwa scalanie, rebase albo podobna operacja git." },
  blocked: { label: "Nie badany", level: "neutralna", hint: "Konfiguracja repozytorium uruchamia programy, więc stanu zmian nie odczytano." },
  "no-upstream": { label: "Bez upstreamu", level: "uwaga", hint: "Bieżąca gałąź klonu nie śledzi gałęzi origin." },
  error: { label: "Błąd odczytu", level: "krytyczne", hint: "Nie udało się odczytać stanu tego klonu." },
  unknown: { label: "Nieznany", level: "neutralna", hint: "Stan klonu nie jest znany." },
  none: { label: "Bez klonu", level: "neutralna", hint: "Żaden serwer nie ma lokalnego klonu tego repozytorium." },
};

export const REPOS_CI_STATE = {
  success: { label: "Przechodzi", level: "ok" }, failure: { label: "Nie przechodzi", level: "krytyczne" }, pending: { label: "W toku", level: "uwaga" }, none: { label: "Brak CI", level: "neutralna" },
};

const REPOS_STATE_ORDER = ["error", "operation", "diverged", "dirty", "ahead", "behind", "no-upstream", "blocked", "unknown", "clean", "none"];

export function reposNormalizeText(text) {
  return String(text || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/ł/g, "l");
}

export function reposStateInfo(state) {
  return REPOS_CLONE_STATE[state] || REPOS_CLONE_STATE.unknown;
}

export function reposCiInfo(ci) {
  return REPOS_CI_STATE[ci && ci.state] || REPOS_CI_STATE.none;
}

/* Miejsce stanu klonu w kolejności „najgorsze najpierw” (do sortowania tabeli). */
export function reposStateRank(state) {
  return REPOS_STATE_ORDER.indexOf(state);
}

export function reposWorstState(clones) {
  const states = (Array.isArray(clones) ? clones : []).map((c) => c.state);
  if (!states.length) return "none";
  return states.slice().sort((a, b) => REPOS_STATE_ORDER.indexOf(a) - REPOS_STATE_ORDER.indexOf(b))[0];
}

export function reposNormalizeItem(entry) {
  const github = entry.github && typeof entry.github === "object" ? entry.github : null;
  const clones = Array.isArray(entry.clones) ? entry.clones : [];
  const item = Object.assign({}, entry, {
    clones, github, worst_state: reposWorstState(clones), open_prs: github && Number.isFinite(github.open_prs) ? github.open_prs : null, ci: github ? github.ci : null,
    pushed_at: github && github.pushed_at ? github.pushed_at : "", default_branch: github ? github.default_branch : (clones[0] ? clones[0].default_branch || clones[0].branch : null),
    dirty_total: clones.reduce((sum, c) => sum + (Number.isFinite(c.dirty_count) ? c.dirty_count : 0), 0),
    servers: Array.from(new Set(clones.map((c) => c.server))),
  });
  item.search_text = reposNormalizeText([item.id, github && github.description, github && github.last_commit && github.last_commit.subject, ...clones.map((c) => c.path + " " + c.server + " " + (c.branch || ""))]
    .filter(Boolean).join(" "));
  return item;
}

export function reposNormalize(data) {
  const entries = data && Array.isArray(data.repositories) ? data.repositories : [];
  const items = entries.filter((e) => e && typeof e.id === "string").map(reposNormalizeItem);
  const servers = data && Array.isArray(data.servers) ? data.servers : [];
  return { items, servers, serverNames: servers.map((s) => s.server), github: data && data.github ? data.github : { ok: false, error: null } };
}

export function reposMatchesState(item, state) {
  switch (state) {
    case "zmiany": return item.clones.some((c) => c.state === "dirty" || (Number.isFinite(c.dirty_count) && c.dirty_count > 0));
    case "rozjazd": return item.clones.some((c) => ["ahead", "behind", "diverged"].includes(c.state) || c.ahead > 0 || c.behind > 0);
    case "bez-klonu": return item.clones.length === 0;
    case "ci-nie": return !!(item.ci && item.ci.state === "failure");
    case "otwarte-pr": return Number.isFinite(item.open_prs) && item.open_prs > 0;
    case "tylko-lokalne": return !!item.local_only;
    default: return true;
  }
}

/* ---------- Filtry listy (klocek `filter-list`: szukanie `?q=` i wymiary `?f=wymiar.wartość`) ---------- */
/* Tekst, w którym szuka pole „Szukaj”: skrót bez polskich znaków i opis z diakrytykami. */
export function reposSearchText(item) {
  return item.search_text + " " + String((item.github && item.github.description) || "").toLowerCase();
}

/* Wymiary filtra: cechy (każda z jedną opcją, bo mogą się nakładać) oraz po jednym wymiarze „ma klon” na serwer (repozytorium może mieć klony na obu serwerach). */
export function reposFilterDimensions(serverNames) {
  const flag = (id, label, state, optionLabel) => ({ id, label, value: (i) => (reposMatchesState(i, state) ? "tak" : "nie"), options: [{ value: "tak", label: optionLabel }] });
  const servers = (serverNames || []).map((s) => ({ id: "serwer-" + String(s).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 22), label: s, value: (i) => (i.servers.includes(s) ? "tak" : "nie"), options: [{ value: "tak", label: "Ma klon" }] }));
  return [
    flag("zmiany", "Zmiany", "zmiany", "Niezatwierdzone"), flag("rozjazd", "Rozjazd", "rozjazd", "Z originem"), flag("klon", "Klon", "bez-klonu", "Bez klonu"), flag("ci", "CI", "ci-nie", "Nie przechodzi"),
    flag("pr", "PR", "otwarte-pr", "Otwarte"), flag("zrodlo", "Źródło", "tylko-lokalne", "Tylko lokalne"),
  ].concat(servers);
}

/* Kolejność domyślna listy: nazwa. */
export function reposByName(items) {
  return items.slice().sort((a, b) => a.id.localeCompare(b.id, "pl"));
}

export function reposStats(items) {
  return {
    repositories: items.length,
    clones: items.reduce((sum, i) => sum + i.clones.length, 0),
    dirty: items.filter((i) => reposMatchesState(i, "zmiany")).length,
    diverged: items.filter((i) => reposMatchesState(i, "rozjazd")).length,
    openPrs: items.reduce((sum, i) => sum + (i.open_prs || 0), 0),
    ciFailed: items.filter((i) => reposMatchesState(i, "ci-nie")).length,
  };
}

/* ---------- Linki: Git (strona Git: `#/git/<repo>`), Edytor i Eksplorator katalogu klonu ---------- */
export function reposGitAddress(repoId, clone) {
  const base = "#/git/" + encodeURIComponent(repoId);
  return clone && clone.path ? base + "?katalog=" + encodeURIComponent(clone.path) : base;
}

export function reposExplorerAddress(clone) {
  return "#/serwer/" + encodeURIComponent(clone.server) + "/pliki/" + encodeURIComponent(clone.path);
}

/* Edytor otwiera plik, więc link prowadzi do pierwszego pliku opisu klonu (README), a gdy go nie ma — nie istnieje (null, z powodem w widoku). */
export function reposEditorAddress(clone) {
  return clone.entry_file ? "#/serwer/" + encodeURIComponent(clone.server) + "/edycja/" + encodeURIComponent(clone.path + "/" + clone.entry_file) : null;
}

export function reposRepositoryAddress(id) {
  return "#/repozytoria/" + encodeURIComponent(id);
}

export function reposDivergenceText(clone) {
  if (clone.upstream === null || clone.upstream === undefined) return clone.origin ? "bez upstreamu" : "bez origin";
  const parts = [];
  if (clone.ahead) parts.push("+" + clone.ahead);
  if (clone.behind) parts.push("−" + clone.behind);
  return parts.length ? parts.join(" ") : "zgodny";
}

export function reposShortSha(sha) {
  return typeof sha === "string" && sha ? sha.slice(0, 8) : "";
}

export function reposDetailTab(value) {
  return REPOS_TABS.some((t) => t.id === value) ? value : "przeglad";
}

export function reposPullState(pr) {
  if (pr.draft) return { label: "Szkic", level: "neutralna" };
  return { label: "Otwarty", level: "info" };
}
