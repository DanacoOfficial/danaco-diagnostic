/* ---------- Repozytoria: dane widoków bez DOM i bez importów (testy w node: testy/modele_js/repositories-model.test.mjs) ----------
   Odpowiedź `GET /api/repositories` (repozytoria GitHub konta DanacoGroup połączone z lokalnymi klonami na obu serwerach) zamieniana jest na wpisy listy z polami pochodnymi,
   a filtry, szukanie i sortowanie żyją w adresie (`?q=`, `?filtr=stan:rozjazd,serwer:danaco-nexus`, `?sort=wypchniecie`). Nazwy najwyższego poziomu mają przedrostek „repos”. */
export const REPOS_STATE_FILTERS = [
  { id: "wszystkie", label: "Wszystkie" },
  { id: "zmiany", label: "Niezatwierdzone zmiany" },
  { id: "rozjazd", label: "Rozjazd z originem" },
  { id: "bez-klonu", label: "Bez klonu" },
  { id: "ci-nie", label: "CI nie przechodzi" },
  { id: "otwarte-pr", label: "Otwarte PR" },
  { id: "tylko-lokalne", label: "Tylko lokalne" },
];

export const REPOS_SORTS = [
  { id: "nazwa", label: "Nazwa" },
  { id: "wypchniecie", label: "Ostatnia zmiana" },
  { id: "stan", label: "Stan klonów" },
  { id: "pr", label: "Otwarte PR" },
];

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

export function reposParseFilter(text) {
  const result = { stan: "wszystkie", serwer: "wszystkie" };
  for (const part of String(text || "").split(",")) {
    const [name, value] = part.split(":");
    if (name === "stan" && REPOS_STATE_FILTERS.some((f) => f.id === value)) result.stan = value;
    if (name === "serwer" && /^[A-Za-z0-9][A-Za-z0-9._-]{0,62}$/.test(value || "")) result.serwer = value;
  }
  return result;
}

export function reposFormatFilter(filter) {
  const parts = [];
  if (filter.stan && filter.stan !== "wszystkie") parts.push("stan:" + filter.stan);
  if (filter.serwer && filter.serwer !== "wszystkie") parts.push("serwer:" + filter.serwer);
  return parts.join(",");
}

export function reposParseSort(text) {
  return REPOS_SORTS.some((s) => s.id === text) ? text : "nazwa";
}

export function reposFilter(items, query) {
  const words = reposNormalizeText(query.q).trim().split(/\s+/).filter(Boolean);
  const filter = reposParseFilter(query.filtr);
  return items.filter((item) => reposMatchesState(item, filter.stan) && (filter.serwer === "wszystkie" || item.servers.includes(filter.serwer))
    && words.every((w) => item.search_text.includes(w)));
}

export function reposSort(items, sortId) {
  const byName = (a, b) => a.id.localeCompare(b.id, "pl");
  const list = items.slice();
  switch (sortId) {
    case "wypchniecie": return list.sort((a, b) => b.pushed_at.localeCompare(a.pushed_at) || byName(a, b));
    case "stan": return list.sort((a, b) => REPOS_STATE_ORDER.indexOf(a.worst_state) - REPOS_STATE_ORDER.indexOf(b.worst_state) || byName(a, b));
    case "pr": return list.sort((a, b) => (b.open_prs || 0) - (a.open_prs || 0) || byName(a, b));
    default: return list.sort(byName);
  }
}

export function reposFilterOptions(items, serverNames) {
  return {
    stan: REPOS_STATE_FILTERS.map((f) => ({ wartosc: f.id, tekst: f.label, liczba: items.filter((i) => reposMatchesState(i, f.id)).length })),
    serwer: [{ wartosc: "wszystkie", tekst: "Wszystkie", liczba: items.length }].concat((serverNames || []).map((s) => ({ wartosc: s, tekst: s, liczba: items.filter((i) => i.servers.includes(s)).length }))),
  };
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
