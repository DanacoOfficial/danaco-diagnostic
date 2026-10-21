/* ---------- Drukarka: klient API `/api/printer/…` z wymiennym transportem ----------
   Transport to obiekt `{ request(path, { method, body, timeoutMs }), upload(path, file, onProgress) }`; obie funkcje zwracają
   obietnicę `{ network, timeout, status, data }`. Strona podaje transport HTTP usługi, a testy w Node mock w pamięci. */
export const PRINTER_SERVER = "danaco-server";
export const PRINTER_UPLOAD_DIR = "/danaco-server/danaco-projects/danaco-diagnostic/environments/production/data/printer/uploads";

const PRINTER_TIMEOUT_MS = 20000;
const PRINTER_SLOW_TIMEOUT_MS = 60000;
const PRINTER_ACTION_TIMEOUT_MS = 120000;

const PRINTER_ERRORS = {
  printer_unavailable: "Komputer biurowy albo drukarka nie odpowiada. Sprawdź, czy komputer jest włączony i połączony z tunelem.",
  printer_auth: "Drukarka odrzuciła logowanie administratora. Sprawdź hasło administratora w sekretach serwera.",
  not_implemented: "Ta funkcja nie jest jeszcze dostępna w usłudze diagnostyki.",
};

/* Odczyty, których usługa może jeszcze nie mieć (kolejka zleceń, harmonogram i porównanie kopii): 404 (także `nie-ma` z nieznanej trasy usługi) i 501 to „funkcja niedostępna”, a nie błąd karty. */
export const PRINTER_OPTIONAL_CODES = ["not_found", "not_implemented", "nie-ma"];

export function printerError(response) {
  if (!response || !response.network) {
    return { code: "network", text: response && response.timeout ? "Usługa diagnostyki nie odpowiedziała na czas." : "Nie udało się połączyć z usługą diagnostyki." };
  }
  const data = response.data && typeof response.data === "object" && !Array.isArray(response.data) ? response.data : {};
  const code = typeof data.error === "string" ? data.error : (typeof data.kod === "string" ? data.kod : null);
  if (code && PRINTER_ERRORS[code]) return { code, text: PRINTER_ERRORS[code] };
  if (typeof data.komunikat === "string" && data.komunikat) return { code: code || "service", text: data.komunikat };
  if (typeof data.message === "string" && data.message) return { code: code || "service", text: data.message };
  if (response.status === 503) return { code: "printer_unavailable", text: PRINTER_ERRORS.printer_unavailable };
  if (response.status === 501) return { code: "not_implemented", text: PRINTER_ERRORS.not_implemented };
  if (response.status === 404) return { code: "not_found", text: "Usługa diagnostyki nie ma jeszcze modułu drukarki." };
  return { code: code || "unexpected", text: "Usługa diagnostyki zwróciła odpowiedź, której strona nie rozumie (HTTP " + response.status + ")." };
}

function printerOk(response) {
  if (!response || !response.network || response.status < 200 || response.status >= 300) return false;
  // `ok: false` bez kodu błędu to zwykły wynik (np. Validate-Job odrzucił zlecenie), a nie błąd usługi.
  const d = response.data;
  return !(d && typeof d === "object" && d.ok === false && (typeof d.kod === "string" || typeof d.error === "string"));
}

function printerResult(response) {
  return printerOk(response) ? { ok: true, data: response.data } : { ok: false, error: printerError(response) };
}

/* Usługa oddaje pojedyncze obiekty pod kluczem (`{ok, job}`, `{ok, page}`, `{ok, password}`); widok dostaje sam obiekt. */
function printerUnwrap(key) {
  return (result) => {
    const d = result.ok && result.data && typeof result.data === "object" && !Array.isArray(result.data) ? result.data[key] : undefined;
    return d && typeof d === "object" && !Array.isArray(d) ? { ok: true, data: d } : result;
  };
}

/* Wynik Validate-Job (`{ok, validation}`): błędy usługi idą na początek listy uwag widoku. */
function printerValidation(result) {
  const v = printerUnwrap("validation")(result);
  if (v === result || !v.data) return result;
  const errors = Array.isArray(v.data.errors) ? v.data.errors : [];
  const warnings = Array.isArray(v.data.warnings) ? v.data.warnings : [];
  return { ok: true, data: Object.assign({}, v.data, { warnings: errors.concat(warnings) }) };
}

export function printerApiClient(transport) {
  const get = (path, timeoutMs) => transport.request(path, { method: "GET", timeoutMs: timeoutMs || PRINTER_TIMEOUT_MS }).then(printerResult);
  const post = (path, body, timeoutMs) => transport.request(path, { method: "POST", body, timeoutMs: timeoutMs || PRINTER_TIMEOUT_MS }).then(printerResult);
  const query = (params) => "?" + new URLSearchParams(params).toString();
  return {
    status: () => get("/api/printer/status"),
    statusHistory: (hours) => get("/api/printer/status/history" + query({ hours: String(hours) })),
    queue: () => get("/api/printer/queue"),
    backups: () => get("/api/printer/backups"),
    backupSchedule: () => get("/api/printer/backups/schedule").then(printerUnwrap("schedule")),
    backupCompare: (idA, idB) => get("/api/printer/backups/compare" + query({ a: String(idA), b: String(idB) }), PRINTER_SLOW_TIMEOUT_MS).then(printerUnwrap("compare")),
    restoreChecklist: () => get("/api/printer/restore-checklist"),
    presets: () => get("/api/printer/presets"),
    validatePrint: (fileId, preset, copies) => post("/api/printer/print/validate", { file_id: fileId, preset, copies }, PRINTER_SLOW_TIMEOUT_MS).then(printerValidation),
    job: (jobId) => get("/api/printer/jobs" + query({ id: String(jobId) })).then(printerUnwrap("job")),
    configGroups: () => get("/api/printer/config/groups"),
    configPage: (path) => get("/api/printer/config/page" + query({ path }), PRINTER_SLOW_TIMEOUT_MS).then(printerUnwrap("page")),
    configHistory: () => get("/api/printer/config/history"),
    passwordStatus: () => get("/api/printer/password/status").then(printerUnwrap("password")),
    /* Akcje serwera: przygotowanie daje token i ocenę usługi, wykonanie zużywa token (to samo, co robi okno napraw); wywołuje je okno potwierdzenia po zgodzie użytkownika. */
    actionPrepare: (action) => post("/api/akcje/przygotuj", { serwer: PRINTER_SERVER, akcja: action.akcja, cel: action.cel }, PRINTER_SLOW_TIMEOUT_MS),
    actionExecute: (token) => post("/api/akcje/wykonaj", { token }, PRINTER_ACTION_TIMEOUT_MS),
    upload: (file, directory, onProgress) => transport.upload("/api/pliki/wyslij" + query({ serwer: PRINTER_SERVER, katalog: directory, nazwa: file.name, nadpisz: "0" }), file, onProgress)
      .then(printerResult),
  };
}

/* Akcje modułu idą przez okno potwierdzenia (`akcje/przygotuj` → `akcje/wykonaj`); tu tylko nazwy i parametry z kontraktu. */
export const PRINTER_ACTIONS = {
  backupCreate: () => ({ akcja: "printer.backup.create", cel: {} }),
  backupRestore: (id) => ({ akcja: "printer.backup.restore", cel: { id } }),
  backupDelete: (id) => ({ akcja: "printer.backup.delete", cel: { id } }),
  print: (fileId, preset, copies) => ({ akcja: "printer.print", cel: { file_id: fileId, preset, copies } }),
  jobCancel: (jobIds) => ({ akcja: "printer.job.cancel", cel: { job_ids: jobIds } }),
  configApply: (path, changes) => ({ akcja: "printer.config.apply", cel: { path, changes } }),
  configRevert: (entryId) => ({ akcja: "printer.config.revert", cel: { entry_id: entryId } }),
  passwordChange: () => ({ akcja: "printer.password.change", cel: {} }),
};

/* Wynik akcji z okna: usługa oddaje go wprost albo w `szczegoly`. */
export function printerActionDetails(data) {
  if (!data || typeof data !== "object") return {};
  return data.szczegoly && typeof data.szczegoly === "object" && !Array.isArray(data.szczegoly) ? Object.assign({}, data, data.szczegoly) : data;
}
