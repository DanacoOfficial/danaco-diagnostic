/* ---------- Skaner: klient API `/api/printer/scan…` z wymiennym transportem ----------
   Transport to obiekt `{ request(path, { method, body, timeoutMs }), binary(path, { timeoutMs }) }`: `request` zwraca obietnicę `{ network, timeout, status, data }` (JSON),
   `binary` — `{ network, timeout, status, blob, data }` (treść pliku jako `blob`, a przy błędzie JSON usługi w `data`). Strona podaje transport HTTP usługi, a testy w Node mock w pamięci. */
export const SCANNER_SERVER = "danaco-server";

const SCANNER_TIMEOUT_MS = 20000;
const SCANNER_FILE_TIMEOUT_MS = 120000;
const SCANNER_ACTION_TIMEOUT_MS = 120000;

const SCANNER_ERRORS = {
  printer_unavailable: "Komputer biurowy albo skaner nie odpowiada. Sprawdź, czy komputer jest włączony i połączony z tunelem.",
  not_implemented: "Ta funkcja nie jest jeszcze dostępna w usłudze diagnostyki.",
  printer_scan_busy: "Skaner jest zajęty: trwa inne skanowanie albo ktoś używa panelu drukarki. Spróbuj za chwilę.",
  printer_scan_not_found: "Tego skanu już nie ma na serwerze. Odśwież listę.",
};

export function scannerError(response) {
  if (!response || !response.network) {
    return { code: "network", text: response && response.timeout ? "Usługa diagnostyki nie odpowiedziała na czas." : "Nie udało się połączyć z usługą diagnostyki." };
  }
  const data = response.data && typeof response.data === "object" && !Array.isArray(response.data) ? response.data : {};
  const code = typeof data.error === "string" ? data.error : (typeof data.kod === "string" ? data.kod : null);
  if (typeof data.komunikat === "string" && data.komunikat) return { code: code || "service", text: data.komunikat };
  if (code && SCANNER_ERRORS[code]) return { code, text: SCANNER_ERRORS[code] };
  if (typeof data.message === "string" && data.message) return { code: code || "service", text: data.message };
  if (response.status === 503) return { code: "printer_unavailable", text: SCANNER_ERRORS.printer_unavailable };
  if (response.status === 501) return { code: "not_implemented", text: SCANNER_ERRORS.not_implemented };
  if (response.status === 404) return { code: "not_found", text: "Usługa diagnostyki nie ma jeszcze modułu skanera." };
  return { code: code || "unexpected", text: "Usługa diagnostyki zwróciła odpowiedź, której strona nie rozumie (HTTP " + response.status + ")." };
}

function scannerOk(response) {
  if (!response || !response.network || response.status < 200 || response.status >= 300) return false;
  const d = response.data;
  return !(d && typeof d === "object" && d.ok === false && (typeof d.kod === "string" || typeof d.error === "string"));
}

function scannerResult(response) {
  return scannerOk(response) ? { ok: true, data: response.data } : { ok: false, error: scannerError(response) };
}

/* Usługa oddaje obiekty pod kluczem (`{ok, capabilities}`); widok dostaje sam obiekt. */
function scannerUnwrap(key) {
  return (result) => {
    const d = result.ok && result.data && typeof result.data === "object" && !Array.isArray(result.data) ? result.data[key] : undefined;
    return d && typeof d === "object" && !Array.isArray(d) ? { ok: true, data: d } : (result.ok ? { ok: false, error: { code: "unexpected", text: "Usługa diagnostyki nie podała danych skanera." } } : result);
  };
}

export function scannerApiClient(transport) {
  const get = (path, timeoutMs) => transport.request(path, { method: "GET", timeoutMs: timeoutMs || SCANNER_TIMEOUT_MS }).then(scannerResult);
  const query = (params) => "?" + new URLSearchParams(params).toString();
  const post = (path, body, timeoutMs) => transport.request(path, { method: "POST", body, timeoutMs: timeoutMs || SCANNER_TIMEOUT_MS }).then(scannerResult);
  const file = (path) => transport.binary(path, { timeoutMs: SCANNER_FILE_TIMEOUT_MS }).then((response) => (scannerOk(response) && response.blob ? { ok: true, blob: response.blob } : { ok: false, error: scannerError(response) }));
  return {
    capabilities: () => get("/api/printer/scan/capabilities").then(scannerUnwrap("capabilities")),
    /* Stan skanera; gdy skaner nie odpowiada, usługa i tak podaje zadania w tle (`running`, `tasks`, `progress`) — trafiają do `partial`. */
    status: () => transport.request("/api/printer/scan/status", { method: "GET", timeoutMs: SCANNER_TIMEOUT_MS }).then((response) => {
      const result = scannerResult(response);
      if (!result.ok && response && response.data && typeof response.data === "object" && !Array.isArray(response.data)) result.partial = response.data;
      return result;
    }),
    tasks: () => get("/api/printer/scan/tasks"),
    task: (id) => get("/api/printer/scan/tasks" + query({ id: String(id) })).then(scannerUnwrap("task")),
    scans: () => get("/api/printer/scans"),
    preview: (name, page) => file("/api/printer/scans/" + encodeURIComponent(name) + "/preview" + query({ page: String(page || 1) })),
    download: (name) => file("/api/printer/scans/" + encodeURIComponent(name)),
    /* Akcje serwera: przygotowanie daje token i ocenę usługi, wykonanie zużywa token (to samo, co robi okno napraw); wywołuje je okno potwierdzenia po zgodzie użytkownika. */
    actionPrepare: (action) => post("/api/akcje/przygotuj", { serwer: SCANNER_SERVER, akcja: action.akcja, cel: action.cel }, SCANNER_FILE_TIMEOUT_MS),
    actionExecute: (token) => post("/api/akcje/wykonaj", { token }, SCANNER_ACTION_TIMEOUT_MS),
  };
}

/* Akcje modułu idą przez okno potwierdzenia (`akcje/przygotuj` → `akcje/wykonaj`); tu tylko nazwy i parametry z kontraktu. */
export const SCANNER_ACTIONS = {
  start: (target) => ({ akcja: "printer.scan.start", cel: target }),
  remove: (names) => ({ akcja: "printer.scan.delete", cel: { names } }),
};

/* Wynik akcji z okna: usługa oddaje go wprost albo w `szczegoly`. */
export function scannerActionDetails(data) {
  if (!data || typeof data !== "object") return {};
  return data.szczegoly && typeof data.szczegoly === "object" && !Array.isArray(data.szczegoly) ? Object.assign({}, data, data.szczegoly) : data;
}
