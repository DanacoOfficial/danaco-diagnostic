/* ---------- Projekty i Repozytoria: klient API z wymiennym transportem ----------
   Transport to `{ request(path, { method, timeoutMs }) }` zwracający obietnicę `{ network, timeout, status, data }`; strona podaje transport HTTP usługi, a testy w Node mock w pamięci.
   Wszystkie trasy to odczyty (`GET /api/projects`, `/api/projects/detail`, `/api/repositories`, `/api/repositories/detail`); żadna nie zmienia stanu. */
const PROJECTS_TIMEOUT_MS = 60000;

const PROJECTS_ERRORS = {
  "sesja-wygasla": "Sesja wygasła. Zaloguj się ponownie.",
  "serwer-niedostepny": "Serwer projektów nie odpowiada (brak połączenia SSH).",
  "serwer-nieznany": "Usługa nie zna takiego serwera.",
  "nie-ma": "Nie ma takiego projektu albo repozytorium.",
  "program-przestarzaly": "Na drugim serwerze działa starsza wersja programu, która nie zna tego odczytu.",
};

export function projectsError(response) {
  if (!response || !response.network) {
    return { code: "network", text: response && response.timeout ? "Usługa diagnostyki nie odpowiedziała na czas." : "Nie udało się połączyć z usługą diagnostyki." };
  }
  const data = response.data && typeof response.data === "object" && !Array.isArray(response.data) ? response.data : {};
  const code = typeof data.kod === "string" ? data.kod : null;
  if (code && PROJECTS_ERRORS[code] && !data.komunikat) return { code, text: PROJECTS_ERRORS[code] };
  if (typeof data.komunikat === "string" && data.komunikat) return { code: code || "service", text: data.komunikat };
  if (response.status === 404) return { code: "not_found", text: "Usługa diagnostyki nie ma jeszcze tej strony (starsza wersja programu)." };
  return { code: code || "unexpected", text: "Usługa diagnostyki zwróciła odpowiedź, której strona nie rozumie (HTTP " + response.status + ")." };
}

function projectsResult(response) {
  if (!response || !response.network || response.status < 200 || response.status >= 300 || !response.data || response.data.ok !== true) return { ok: false, error: projectsError(response) };
  return { ok: true, data: response.data };
}

export function projectsApiClient(transport) {
  const get = (path) => transport.request(path, { method: "GET", timeoutMs: PROJECTS_TIMEOUT_MS }).then(projectsResult);
  const query = (params) => "?" + new URLSearchParams(params).toString();
  return {
    projects: () => get("/api/projects"),
    project: (server, id) => get("/api/projects/detail" + query({ server, id })),
    repositories: (refresh) => get("/api/repositories" + (refresh ? query({ refresh: "1" }) : "")),
    repository: (id, refresh) => get("/api/repositories/detail" + query(refresh ? { id, refresh: "1" } : { id })),
  };
}
