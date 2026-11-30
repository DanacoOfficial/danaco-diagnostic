// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { describeServiceError } from "../../common/service-error.js";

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

const PROJECTS_ERROR_OPTIONS = { codes: PROJECTS_ERRORS, notFound: "Usługa diagnostyki nie ma jeszcze tej strony (starsza wersja programu)." };

export function projectsError(response) {
  return describeServiceError(response, PROJECTS_ERROR_OPTIONS);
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
