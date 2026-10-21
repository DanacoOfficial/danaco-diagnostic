import { routeAddress, routes } from "../../wspolne/route-registry.js";

/* ---------- Sesje: model danych strony `#/sesje` bez DOM (czysta logika; testy w `testy/modele_js/sessions-model.test.mjs`) ----------
   Wejście to wiersze sesji z istniejącego widoku „Sesje Claude” (`wierszeSesjiClaude`: sesja zapisana i jej proces po identyfikatorze) oraz odczyt `sesje-dodatki` serwera
   (podagenci ze zleceń, koszt i model sesji). Model niczego nie pobiera i nie ocenia stanu sesji od nowa: stan pochodzi z istniejącej oceny wiersza, a tu jest tylko sprowadzony
   do trzech (aktywna, bezczynna, zakończona) z dopiskiem „uwaga”. Treści rozmów nie ma w żadnym z wejść; tytuł z pierwszego pytania rozmowy jest odrzucany. */
export const SESSIONS_STATES = [{ id: "active", label: "Aktywna" }, { id: "idle", label: "Bezczynna" }, { id: "ended", label: "Zakończona" }];
export const SESSIONS_ATTENTION = { orphaned: "Osierocona", interrupted: "Urwana", limit: "Przerwana limitem", token: "Błąd uwierzytelnienia", failed: "Błąd" };
export const SESSIONS_ATTENTION_HINTS = {
  orphaned: "Proces działa, ale stracił terminal albo połączenie SSH. Zamknij go albo przejmij rozmowę.",
  interrupted: "Sesja była aktywna, a jej proces już nie działa. Rozmowę można przejąć.",
  limit: "Ostatnia odpowiedź to błąd limitu konta modelu. Przejmij, żeby wznowić na koncie terminala.",
  token: "Konto modelu odrzuciło token. Sprawdź obszar Uwierzytelnienia, potem przejmij rozmowę.",
  failed: "Podagent zakończył się błędem albo jego proces zniknął bez zapisu stanu.",
};
export const SESSIONS_TABS = [{ id: "drzewo", label: "Drzewo" }, { id: "sesje", label: "Sesje" }, { id: "podagenci", label: "Podagenci" }];
export const SESSIONS_SORTS = [
  { id: "aktywnosc", label: "Ostatnia aktywność" }, { id: "start", label: "Początek" }, { id: "nazwa", label: "Nazwa" }, { id: "stan", label: "Stan" }, { id: "serwer", label: "Serwer" },
  { id: "projekt", label: "Projekt" }, { id: "koszt", label: "Koszt" }, { id: "czas", label: "Czas" }, { id: "pamiec", label: "Pamięć" },
];
export const SESSIONS_FILTER_KEYS = ["stan", "serwer", "konto", "projekt", "model"];
export const SESSIONS_NO_PROJECT = "brak";
const SESSIONS_SESSION_STATE = {
  aktywna: ["active", null], bezczynna: ["idle", null], osierocona: ["idle", "orphaned"], zapisana: ["ended", null], urwana: ["ended", "interrupted"], limit: ["ended", "limit"], token: ["ended", "token"],
};
const SESSIONS_AGENT_STATE = {
  uruchamianie: ["active", null], pracuje: ["active", null], wstrzymany: ["idle", null], gotowy: ["idle", null], zakonczony: ["ended", null], zatrzymany: ["ended", null], blad: ["ended", "failed"],
};
const SESSIONS_PROJECT_PATH = /\/danaco-projects\/([A-Za-z0-9][A-Za-z0-9._-]*)/;
const SESSIONS_UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const SESSIONS_STATE_RANK = { active: 0, idle: 1, ended: 2 };

function sessionsText(value) {
  if (typeof value !== "string") return null;
  const text = value.trim();
  return !text || text.includes("<!--") || /^\(.*\)$/.test(text) ? null : text;
}

function sessionsNumber(value) {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function sessionsMillis(iso) {
  const value = typeof iso === "string" ? Date.parse(iso) : NaN;
  return Number.isFinite(value) ? value : null;
}

/* Projekt z katalogu: ten sam wzorzec co strona Projekty (`/danaco-projects/<projekt>` w katalogu roboczym, konfiguracji albo katalogu sesji). */
export function sessionsProjectOf(...paths) {
  for (const path of paths) {
    const found = typeof path === "string" ? SESSIONS_PROJECT_PATH.exec(path) : null;
    if (found) return found[1];
  }
  return null;
}

export function sessionsStateLabel(id) {
  const state = SESSIONS_STATES.find((s) => s.id === id);
  return state ? state.label : "Nieznany";
}

/* Identyfikator elementu w adresie `#/sesje/:id`: identyfikator sesji (albo `konto/katalog`), `proces:<pid>:<start>` dla procesu bez zapisu, a podagent ma `konto:sesja:numer`. */
export function sessionsKindOfId(id) {
  if (typeof id !== "string") return null;
  if (/^proces:\d{1,9}:\d{1,20}$/.test(id) || SESSIONS_UUID.test(id) || /^[a-z_][a-z0-9_-]{0,31}\/\d{4}-\d{2}-\d{2}-[0-9a-f]{8}$/.test(id)) return "session";
  return /^[a-z0-9_-]+:[A-Za-z0-9_.-]+:\d{1,4}$/.test(id) ? "agent" : null;
}

function sessionsTitle(row) {
  const saved = row.zapis;
  const process = row.proces;
  // Tytuł z pierwszego pytania rozmowy to treść rozmowy, więc strona go nie pokazuje (nazwa, tytuł nadany w aplikacji i cel z opisu sesji zostają).
  const fromSaved = saved && saved.tytul_zrodlo !== "pytanie" ? sessionsText(saved.tytul) : null;
  const short = saved ? String(saved.identyfikator || saved.klucz).split("/").pop().slice(0, 8) : null;
  return fromSaved || sessionsText(process && process.nazwa) || sessionsText(row.cel) || (saved ? "Sesja " + short : "Sesja PID " + process.pid);
}

function sessionsSessionItem(row, extras, now) {
  const saved = row.zapis;
  const process = row.proces;
  const identifier = saved && typeof saved.identyfikator === "string" ? saved.identyfikator : (process && typeof process.identyfikator === "string" ? process.identyfikator : null);
  const [state, attention] = SESSIONS_SESSION_STATE[row.stan] || ["ended", null];
  const cost = identifier && extras && extras.costs && extras.costs.sessions ? extras.costs.sessions[identifier] || null : null;
  const started = (saved && saved.utworzono) || (process && process.od) || (cost && cost.first) || null;
  const last = row.ostatnia || (cost && cost.last) || null;
  const startMs = sessionsMillis(started);
  const endMs = state === "ended" ? sessionsMillis(last) : now;
  const dir = sessionsText(row.katalogProjektu);
  const project = sessionsProjectOf(dir, saved && saved.konfiguracja, saved && saved.katalog_sesji, process && process.katalog_roboczy);
  const id = saved ? saved.klucz : "proces:" + process.pid + ":" + process.start;
  return {
    kind: "session", server: row.serwer, id, key: row.serwer + "|" + id, title: sessionsTitle(row), subtitle: sessionsText(row.cel), account: row.konto || null, project, dir,
    model: cost ? cost.model : null, state, attention, category: row.kategoria, place: sessionsText(row.miejsce), started, lastActivity: last,
    durationS: startMs !== null && endMs !== null && endMs >= startMs ? Math.round((endMs - startMs) / 1000) : null,
    memoryB: process ? sessionsNumber(process.pamiec_b) : null, processes: process ? 1 + (sessionsNumber(process.podprocesy) || 0) : null,
    costUsd: cost ? cost.cost_usd : null, subagentsUsd: cost ? cost.subagents_usd : null, turns: cost ? cost.turns : null, identifier, version: sessionsText((saved && saved.wersja) || (process && process.wersja)),
    sessionDir: saved ? saved.katalog_sesji || null : null, sizeB: saved ? sessionsNumber(saved.rozmiar_b) : null, pid: process ? process.pid : null,
    // Wiersz idzie do istniejących przycisków i okien sesji, które wpisują jego tytuł w opisy: dostaje tytuł bez treści rozmowy.
    row: Object.assign({}, row, { tytul: sessionsTitle(row) }), agents: [], parentKey: null,
  };
}

function sessionsAgentItem(server, agent, parent) {
  const [state, attention] = SESSIONS_AGENT_STATE[agent.state] || ["ended", null];
  return {
    kind: "agent", server, id: agent.id, key: server + "|" + agent.id, title: sessionsText(agent.description) || "Podagent " + agent.number, subtitle: [agent.type, agent.model_account].filter(Boolean).join(" · ") || null,
    account: agent.account || null, project: parent ? parent.project : null, dir: parent ? parent.dir : null, model: agent.model || null, state, attention,
    category: "podagent", place: null, started: agent.started || null, lastActivity: agent.last_activity || agent.ended || agent.started || null, durationS: sessionsNumber(agent.duration_s),
    memoryB: null, processes: null, costUsd: sessionsNumber(agent.cost_usd), subagentsUsd: null, turns: sessionsNumber(agent.turns), identifier: null, version: null, sessionDir: null, sizeB: null, pid: null,
    number: agent.number, budgetUsd: sessionsNumber(agent.budget_usd), maxTurns: sessionsNumber(agent.max_turns), stateLabel: agent.state_label || agent.state, parentId: agent.session, order: agent.order || null,
    row: null, agents: [], parentKey: parent ? parent.key : null,
  };
}

function sessionsParentOf(agent, sessionsOfServer) {
  const wanted = String(agent.session || "");
  return sessionsOfServer.find((s) => s.identifier && (s.identifier === wanted || (wanted.length >= 8 && wanted.length < 36 && s.identifier.startsWith(wanted.slice(0, 8))))) || null;
}

/* Elementy strony: sesje (z wierszy) i podagenci (z odczytów `sesje-dodatki`, po serwerach); podagent z nadrzędną sesją na tym samym serwerze trafia do jej `agents`.
   Procesy podagentów bez własnego zapisu są pomijane (to ci sami agenci, co w danych zleceń) i tylko policzone w `skippedProcesses`. */
export function sessionsBuild(rows, extrasByServer, now) {
  const clock = now === undefined ? Date.now() : now;
  const extras = extrasByServer || {};
  const sessions = [];
  let skippedProcesses = 0;
  for (const row of rows) {
    if (!row.zapis && row.kategoria === "podagent") { skippedProcesses += 1; continue; }
    sessions.push(sessionsSessionItem(row, extras[row.serwer] || null, clock));
  }
  const agents = [];
  for (const [server, data] of Object.entries(extras)) {
    const ofServer = sessions.filter((s) => s.server === server);
    for (const agent of data && Array.isArray(data.agents) ? data.agents : []) {
      const item = sessionsAgentItem(server, agent, sessionsParentOf(agent, ofServer));
      agents.push(item);
      const parent = item.parentKey ? sessions.find((s) => s.key === item.parentKey) : null;
      if (parent) parent.agents.push(item);
    }
  }
  for (const session of sessions) session.agents.sort((a, b) => a.number - b.number);
  return { sessions, agents, items: sessions.concat(agents), skippedProcesses };
}

/* ---------- Filtry, szukanie i sortowanie (stan w adresie: ?q=, ?filtr=stan:aktywna,serwer:… i ?sort=) ---------- */
export function sessionsParseFilter(text) {
  const filter = { stan: "wszystkie", serwer: "wszystkie", konto: "wszystkie", projekt: "wszystkie", model: "wszystkie" };
  for (const part of String(text || "").split(",")) {
    const at = part.indexOf(":");
    const key = at > 0 ? part.slice(0, at) : "";
    const value = at > 0 ? part.slice(at + 1) : "";
    if (!SESSIONS_FILTER_KEYS.includes(key) || !value) continue;
    if (key === "stan" && !SESSIONS_STATES.some((s) => s.id === value) && value !== "uwaga") continue;
    filter[key] = value;
  }
  return filter;
}

export function sessionsFormatFilter(filter) {
  return SESSIONS_FILTER_KEYS.filter((key) => filter[key] && filter[key] !== "wszystkie").map((key) => key + ":" + filter[key]).join(",");
}

export function sessionsParseSort(value) {
  return SESSIONS_SORTS.some((s) => s.id === value) ? value : "aktywnosc";
}

export function sessionsParseTab(value) {
  return SESSIONS_TABS.some((t) => t.id === value) ? value : "drzewo";
}

function sessionsSearchText(item) {
  return [item.title, item.subtitle, item.account, item.project, item.model, item.server, item.dir, item.id, item.identifier, item.place, item.sessionDir].filter(Boolean).join(" ").toLowerCase();
}

function sessionsMatches(item, filter, words) {
  if (filter.stan === "uwaga" ? !item.attention : (filter.stan !== "wszystkie" && item.state !== filter.stan)) return false;
  if (filter.serwer !== "wszystkie" && item.server !== filter.serwer) return false;
  if (filter.konto !== "wszystkie" && item.account !== filter.konto) return false;
  if (filter.projekt !== "wszystkie" && (item.project || SESSIONS_NO_PROJECT) !== filter.projekt) return false;
  if (filter.model !== "wszystkie" && (item.model || "brak") !== filter.model) return false;
  if (!words.length) return true;
  const text = sessionsSearchText(item);
  return words.every((word) => text.includes(word));
}

export function sessionsFilter(items, query) {
  const filter = sessionsParseFilter(query && query.filtr);
  const words = String((query && query.q) || "").trim().toLowerCase().split(/\s+/).filter(Boolean);
  return items.filter((item) => sessionsMatches(item, filter, words));
}

function sessionsCompare(sort) {
  const text = (a, b) => String(a || "").localeCompare(String(b || ""), "pl");
  const number = (get) => (a, b) => (get(b) === null || get(b) === undefined ? -1 : get(b)) - (get(a) === null || get(a) === undefined ? -1 : get(a));
  const byTime = (field) => (a, b) => (sessionsMillis(b[field]) || 0) - (sessionsMillis(a[field]) || 0);
  const order = {
    aktywnosc: byTime("lastActivity"), start: byTime("started"), nazwa: (a, b) => text(a.title, b.title), stan: (a, b) => SESSIONS_STATE_RANK[a.state] - SESSIONS_STATE_RANK[b.state] || byTime("lastActivity")(a, b),
    serwer: (a, b) => text(a.server, b.server) || text(a.title, b.title), projekt: (a, b) => text(a.project || "￿", b.project || "￿") || text(a.title, b.title),
    koszt: number((x) => x.costUsd), czas: number((x) => x.durationS), pamiec: number((x) => x.memoryB),
  }[sort] || byTime("lastActivity");
  return (a, b) => order(a, b) || text(a.key, b.key);
}

export function sessionsSort(items, sort) {
  return items.slice().sort(sessionsCompare(sort));
}

/* Drzewo: sesje (w podanej kolejności) z podagentami pod nimi; podagent, którego sesji nie ma wśród widocznych (inny filtr, rodzic spoza listy), stoi samodzielnie. */
export function sessionsTreeRows(visibleSorted) {
  const keys = new Set(visibleSorted.map((i) => i.key));
  const rows = [];
  for (const item of visibleSorted) {
    if (item.kind === "agent" && item.parentKey && keys.has(item.parentKey)) continue;
    rows.push({ item, depth: 0 });
    if (item.kind === "session") for (const agent of item.agents) if (keys.has(agent.key)) rows.push({ item: agent, depth: 1 });
  }
  return rows;
}

/* Elementy list wyboru filtrów z licznikami; pozycja „wszystkie” zawsze pierwsza. */
export function sessionsFilterOptions(items, serverNames) {
  const option = (id, text, count) => ({ wartosc: id, tekst: text, liczba: count });
  const count = (get) => {
    const map = new Map();
    for (const item of items) { const v = get(item); map.set(v, (map.get(v) || 0) + 1); }
    return map;
  };
  const list = (map, label) => [option("wszystkie", label, items.length)].concat(Array.from(map.entries()).sort((a, b) => String(a[0]).localeCompare(String(b[0]), "pl")).map(([v, n]) => option(v, v === SESSIONS_NO_PROJECT ? "Bez projektu" : String(v), n)));
  const states = count((i) => i.state);
  const servers = count((i) => i.server);
  for (const name of serverNames || []) if (!servers.has(name)) servers.set(name, 0);
  return {
    stan: [option("wszystkie", "Wszystkie", items.length)].concat(SESSIONS_STATES.map((s) => option(s.id, s.label, states.get(s.id) || 0))).concat([option("uwaga", "Wymaga uwagi", items.filter((i) => i.attention).length)]),
    serwer: list(servers, "Wszystkie serwery"), konto: list(count((i) => i.account || "brak"), "Wszystkie konta"), projekt: list(count((i) => i.project || SESSIONS_NO_PROJECT), "Wszystkie projekty"),
    model: list(count((i) => i.model || "brak"), "Wszystkie modele"),
  };
}

export function sessionsStats(items) {
  const sessions = items.filter((i) => i.kind === "session");
  const agents = items.filter((i) => i.kind === "agent");
  const known = sessions.filter((s) => s.costUsd !== null);
  return {
    sessions: sessions.length, active: sessions.filter((s) => s.state === "active").length, idle: sessions.filter((s) => s.state === "idle").length, ended: sessions.filter((s) => s.state === "ended").length,
    attention: items.filter((i) => i.attention).length, agents: agents.length, workingAgents: agents.filter((a) => a.state === "active").length,
    costUsd: Math.round(known.reduce((sum, s) => sum + s.costUsd, 0) * 100) / 100, costKnown: known.length, memoryB: sessions.reduce((sum, s) => sum + (s.memoryB || 0), 0),
  };
}

export function sessionsFindItem(items, id, server) {
  const same = items.filter((i) => i.id === id);
  return same.find((i) => i.server === server) || (server ? null : same[0] || null);
}

/* ---------- Adresy ---------- */
export function sessionsDetailAddress(item) {
  return routeAddress("session", { id: item.id }) + "?serwer=" + encodeURIComponent(item.server);
}

/* Odnośniki do innych stron istnieją tylko wtedy, gdy ich trasa jest w rejestrze (Projekty i Git dochodzą z osobnych funkcji). */
export function sessionsProjectAddress(item) {
  return item.project && routes.project ? routeAddress("project", { id: item.project }) + "?serwer=" + encodeURIComponent(item.server) : null;
}

export function sessionsGitAddress(item) {
  if (!item.dir || !routes["git-repo"]) return null;
  const name = item.project || String(item.dir).replace(/\/+$/, "").split("/").slice(-2)[0] || null;
  if (!name || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,140}$/.test(name)) return null;
  return routeAddress("git-repo", { repo: name }) + "?katalog=" + encodeURIComponent(item.dir);
}

export function sessionsCostAddress() {
  return routeAddress("costs", {}, "zuzycie");
}

export function sessionsOrdersAddress() {
  return routeAddress("orders") + "?karta=agenci";
}

/* ---------- Teksty ---------- */
export function sessionsDuration(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return null;
  const total = Math.floor(seconds);
  const days = Math.floor(total / 86400);
  const hours = Math.floor((total % 86400) / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  if (days) return days + " d" + (hours ? " " + hours + " godz." : "");
  if (hours) return hours + " godz." + (minutes ? " " + minutes + " min" : "");
  if (minutes) return minutes + " min";
  return total + " s";
}

export function sessionsCost(usd) {
  return Number.isFinite(usd) ? "$" + usd.toFixed(2).replace(".", ",") : null;
}

export function sessionsStepsText(step) {
  const labels = { prompt: "Polecenie użytkownika", reply: "Odpowiedź modelu", tool: "Narzędzie", result: "Wynik narzędzia", event: "Zdarzenie", message: "Wiadomość" };
  return (labels[step.role] || "Zdarzenie") + (step.tool ? ": " + step.tool : "");
}
