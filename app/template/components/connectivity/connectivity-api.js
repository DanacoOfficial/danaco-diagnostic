// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Łączność: klient API `/api/connectivity/…` z wymiennym transportem (testy w Node podają własny `request`) ----------
   `request(path, { method, body, timeoutMs })` zwraca `{ network, timeout, status, data }`. Odpowiedź klienta: `{ ok: true, data }` albo `{ ok: false, error: { code, text } }`. */
export const CONNECTIVITY_ACTIONS = { restartService: "restart-uslugi", restartTunnel: "uruchom-ponownie-tunel", closeTerminal: "close-terminal" };
export const CONNECTIVITY_READ_TIMEOUT_MS = 100000;
export const CONNECTIVITY_HISTORY_TIMEOUT_MS = 15000;

function connectivityError(response, fallback) {
  const data = response && response.data && typeof response.data === "object" ? response.data : null;
  if (!response || !response.network) return { code: "siec", text: "Usługa diagnostyki nie odpowiedziała." };
  if (response.timeout) return { code: "limit-czasu", text: "Odczyt trwał za długo. Spróbuj jeszcze raz." };
  return { code: data && typeof data.kod === "string" ? data.kod : "blad", text: data && typeof data.komunikat === "string" && data.komunikat ? data.komunikat : fallback + " (kod " + (response.status || "brak") + ")." };
}

export function connectivityApiClient(transport) {
  async function read(path, server, what) {
    const response = await transport.request(path, { method: "POST", body: { serwer: server }, timeoutMs: CONNECTIVITY_READ_TIMEOUT_MS });
    if (response && response.network && !response.timeout && response.data && response.data.ok === true) return { ok: true, data: response.data };
    return { ok: false, error: connectivityError(response, "Nie udało się odczytać " + what) };
  }
  /* Historia restartów tunelu WireGuard z dziennika akcji usługi (wpisy `wykonanie` z wynikiem i komunikatem): wynik zapisuje usługa, nie strona. */
  async function history(server) {
    const query = "?akcja=" + encodeURIComponent(CONNECTIVITY_ACTIONS.restartTunnel) + "&serwer=" + encodeURIComponent(server) + "&limit=5";
    const response = await transport.request("/api/akcje/dziennik" + query, { method: "GET", timeoutMs: CONNECTIVITY_HISTORY_TIMEOUT_MS });
    if (response && response.network && !response.timeout && response.data && response.data.ok === true) return { ok: true, data: response.data };
    return { ok: false, error: connectivityError(response, "Nie udało się odczytać historii restartów tunelu") };
  }
  return {
    tunnel: (server) => read("/api/connectivity/tunnel", server, "danych tunelu"),
    terminals: (server) => read("/api/connectivity/terminals", server, "listy terminali"),
    history,
  };
}
