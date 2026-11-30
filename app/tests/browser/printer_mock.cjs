// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Mock API karty „Drukarka” w serwerze próbnym (stub-api.cjs): trasy GET/POST `/api/printer/…` w kształcie kontraktu, wysłanie pliku do katalogu
// druku i akcje `printer.*` (przygotuj → token „printer-…” → wykonaj). Tylko testy i tryb deweloperski: plik nie trafia do strony ani do usługi.
// Warianty w scenariusz.drukarka: "niedostepna" (503 printer_unavailable), "logowanie" (502 printer_auth na kopiach i konfiguracji),
// "brak" (501 not_implemented poza stanem), "offline" (stan z online: false), "pusto" (brak kopii, historii i alarmów),
// "bez-nowych" (usługa bez kolejki zleceń, harmonogramu i porównania kopii: 404 na tych odczytach).
const UPLOAD_DIR = "/danaco-server/danaco-projects/danaco-diagnostic/environments/production/data/printer/uploads";
const START = Date.UTC(2026, 9, 21, 6, 0, 0);
const iso = (minutesAgo) => new Date(START - minutesAgo * 60000).toISOString().replace(/\.\d+Z$/, "Z");

const PAGES = {
  "/hp/device/DefaultPrintOptions/Index": {
    form_action: "/hp/device/DefaultPrintOptions/Save",
    fields: [
      { name: "Copies", type: "number", value: "1", label: "Liczba kopii", min: 1, max: 9999 },
      { name: "Duplex", type: "checkbox", value: "on", label: "Druk dwustronny" },
      { name: "PaperSize", type: "select", value: "iso_a4_210x297mm", label: "Format papieru", options: [{ value: "iso_a4_210x297mm", label: "A4" }, { value: "iso_a3_297x420mm", label: "A3" }] },
      { name: "OutputBin", type: "radio", value: "auto", label: "Odbiornik", options: [{ value: "auto", label: "Automatycznie" }, { value: "mailbox-1", label: "Skrzynka 1" }] },
      { name: "JobNote", type: "text", value: "", label: "Opis zlecenia", maxlength: 40 },
      { name: "AdminPassword", type: "password", value: "********", label: "Hasło" },
      { name: "CSRFToken", type: "hidden", value: "csrf-probny" },
    ],
  },
  // Strona „Skanowanie do e-mail” w kształcie z urządzenia: pola techniczne bez etykiety (nazwa zamiast etykiety) i osobne pola
  // „Możliwość edytowania przez użytkownika” stojące w kolejności HTML za polem, którego dotyczą.
  "/hp/device/BasicSend/Index": {
    form_action: "/hp/device/BasicSend/Save",
    fields: [
      { name: "EnableScanToEmail", type: "checkbox", value: "on", label: "Włącz skanowanie do wiadomości e-mail" },
      { name: "SmtpServerSelectAll", type: "checkbox", value: "", label: "SmtpServerSelectAll" },
      { name: "SmtpServerContractId", type: "checkbox", value: "", label: "SmtpServerContractId" },
      { name: "FromType", type: "select", value: "default", label: "Od", options: [{ value: "default", label: "Domyślny adres w polu Od:" }, { value: "user", label: "Adres zalogowanego użytkownika" }] },
      { name: "FromTypeEditable", type: "checkbox", value: "on", label: "Możliwość edytowania przez użytkownika" },
      { name: "FromAddress", type: "text", value: "hpe87660@danaco-group.pl", label: "Domyślny adres w polu Od" },
      { name: "FromDisplayName", type: "text", value: "HP Color LaserJet Flow E87660", label: "Domyślna nazwa wyświetlana" },
      { name: "Subject", type: "text", value: "Skan z drukarki HP", label: "Temat" },
      { name: "SubjectEditable", type: "checkbox", value: "on", label: "Możliwość edytowania przez użytkownika" },
      { name: "Message", type: "textarea", value: "", label: "Wiadomość" },
      { name: "MessageEditable", type: "checkbox", value: "on", label: "Możliwość edytowania przez użytkownika" },
      { name: "FileName", type: "text", value: "Skan", label: "Nazwa pliku" },
      { name: "FileNameEditable", type: "checkbox", value: "on", label: "Możliwość edytowania przez użytkownika" },
      { name: "FileType", type: "select", value: "pdf-ocr", label: "Typ pliku", options: [{ value: "pdf", label: "PDF" }, { value: "pdf-ocr", label: "PDF z wyszuk. (OCR)" }, { value: "jpeg", label: "JPEG" }] },
      { name: "FileTypeEditable", type: "checkbox", value: "on", label: "Możliwość edytowania przez użytkownika" },
      { name: "ColorMode", type: "select", value: "color", label: "Kolor/czarny", options: [{ value: "color", label: "Kolor" }, { value: "mono", label: "Czarno-biały" }] },
      { name: "Quality", type: "select", value: "medium", label: "Jakość a rozmiar pliku", options: [{ value: "high", label: "Wysoka (duży plik)" }, { value: "medium", label: "Średnia (domyślna)" }, { value: "low", label: "Niska (mały plik)" }] },
      { name: "Resolution", type: "select", value: "300", label: "Rozdzielczość", options: [{ value: "200", label: "200 dpi" }, { value: "300", label: "300 dpi" }, { value: "600", label: "600 dpi" }] },
    ],
  },
  "/hp/device/Tcpip/Index": {
    form_action: "/hp/device/Tcpip/Save", locked: true,
    fields: [{ name: "IPv4Address", type: "text", value: "192.168.137.102", label: "Adres IPv4" }],
  },
  "/hp/device/PowerSettings/Index": {
    form_action: "/hp/device/PowerSettings/Save",
    fields: [{ name: "SleepAfter", type: "select", value: "15", label: "Uśpienie po", options: [{ value: "1", label: "1 min" }, { value: "15", label: "15 min" }, { value: "60", label: "60 min" }] }],
  },
};

function newState() {
  return {
    tokens: new Map(), number: 0, nextJob: 101, jobs: new Map(),
    values: Object.fromEntries(Object.entries(PAGES).map(([path, page]) => [path, Object.fromEntries(page.fields.map((f) => [f.name, f.value]))])),
    backups: [
      { id: "20261021-052544", name: "config-backup-20261021.backup.zip", created_at: "2026-10-21T05:25:44Z", size: 277760, sha256: "9f2c4b7a1d0e8f3a6b5c2d1e0f9a8b7c6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a", source: "manual", matches_current: true },
      { id: "20261014-030000", name: "config-backup-20261014.backup.zip", created_at: "2026-10-14T03:00:00Z", size: 276120, sha256: "1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708192a3b4c5d6e7f809", source: "scheduled", matches_current: false },
    ],
    history: [{ id: "h-1", at: "2026-10-21T05:40:00Z", actor: "danaco-official", path: "/hp/device/PowerSettings/Index", before: { SleepAfter: "1" }, after: { SleepAfter: "15" } }],
    password: { set: true, changed_at: "2026-10-21T05:30:00Z", last_login_at: "2026-10-21T05:59:00Z", failed_logins: 0 },
    queue: [
      { id: 103, name: "umowa.pdf", user: "jan", state: "processing", pages_done: 3, pages_total: 8, copies: 1, created_at: iso(3) },
      { id: 104, name: "raport.pdf", user: "ewa", state: "pending", pages_done: 0, pages_total: 12, copies: 2, created_at: iso(2) },
      { id: 102, name: "faktura.pdf", user: "jan", state: "completed", pages_done: 2, pages_total: 2, copies: 1, created_at: iso(70), finished_at: iso(69) },
      { id: 100, name: "plan.tiff", user: "ewa", state: "aborted", pages_done: 0, pages_total: 1, copies: 1, created_at: iso(300), finished_at: iso(299) },
    ],
  };
}

let state = newState();

function zeruj() {
  state = newState();
}

function markers() {
  const m = (name, kind, level) => ({ name, kind, level, low_level: 15 });
  return [m("Toner czarny", "toner", 71), m("Toner cyjan", "toner", 12), m("Toner magenta", "toner", 54), m("Toner żółty", "toner", 66),
    m("Bęben czarny", "drum", 80), m("Bęben cyjan", "drum", 77), m("Bęben magenta", "drum", 76), m("Bęben żółty", "drum", 75),
    m("Pas przenoszący", "belt", 63), m("Utrwalacz", "fuser", 58), m("Rolki podajnika", "rollers", -2)];
}

function status(variant) {
  const empty = variant === "pusto";
  return {
    online: variant !== "offline", checked_at: iso(1), state: empty ? "idle" : "processing", state_reasons: empty ? ["none"] : ["toner-low-warning"],
    markers: markers(),
    trays: [
      { id: "tray-1", name: "Podajnik 1", media: "iso_c5_162x229mm", type: "envelope", level_percent: 100 },
      { id: "tray-2", name: "Podajnik 2", media: "custom_c4-niestandard_229x324mm", type: "envelope", level_percent: 25 },
      { id: "tray-3", name: "Podajnik 3", media: "iso_a4_210x297mm", type: "stationery", level_percent: 40 },
      { id: "tray-4", name: "Podajnik 4", media: "iso_a4_210x297mm", type: "stationery", level_percent: 8 },
      { id: "tray-5", name: "Podajnik 5", media: "iso_a4_210x297mm", type: "stationery", level_percent: 90 },
    ],
    alerts: empty ? [] : [{ id: "markers-low-cyan", severity: "warning", message: "Toner cyjan poniżej 15% (12%).", since: iso(180) }],
    counters: empty ? { pages_total: 48213 } : { pages_total: 48213, pages_color: 31870, pages_mono: 16343, scans_total: 5120 },
    printer: { name: "HPE87660", model: "HP Color LaserJet Flow E87660", firmware: "2509089_000321", uptime_s: 12 * 86400 + 4 * 3600 },
  };
}

function historySamples() {
  return Array.from({ length: 24 }, (_, i) => ({ ts: iso((23 - i) * 60), online: i !== 5 && i !== 6, state: "idle", min_marker_level: 20 - Math.floor(i / 3) }));
}

const PRESETS = [
  ["a4-simplex", "A4 jednostronnie", "A4", { media: "iso_a4_210x297mm", sides: "one-sided" }],
  ["a4-duplex", "A4 dwustronnie", "A4", { media: "iso_a4_210x297mm", sides: "two-sided-long-edge" }],
  ["a4-staple-corner", "Zszywanie w rogu", "Zszywanie", { media: "iso_a4_210x297mm", sides: "two-sided-long-edge", "finishings-col": { "finishing-template": "staple" } }],
  ["a4-punch-2-left", "Dziurkowanie 2 z lewej", "Dziurkowanie", { media: "iso_a4_210x297mm", "finishings-col": { "finishing-template": "punch" } }],
  ["a4-booklet", "Broszura", "Wykończenie", { media: "iso_a4_210x297mm", "finishings-col": { "finishing-template": "booklet-maker" } }],
  ["envelope-c5", "Koperta C5", "Koperty", { media: "iso_c5_162x229mm", "media-type": "envelope", "media-source": "tray-1" }],
  ["envelope-c4", "Koperta C4", "Koperty", { media: "custom_c4-niestandard_229x324mm", "media-type": "envelope", "media-source": "tray-2" }],
  ["a3", "A3", "A3", { media: "iso_a3_297x420mm" }],
].map(([id, label, group, attributes]) => ({ id, label, group, attributes: Object.assign({ "print-color-mode": "color" }, attributes) }));

const GROUPS = [
  { id: "druk", label: "Druk", pages: [{ path: "/hp/device/DefaultPrintOptions/Index", label: "Opcje druku" }] },
  { id: "skanowanie", label: "Skanowanie i zestawy", pages: [{ path: "/hp/device/BasicSend/Index", label: "Skanowanie do e-mail" }, { path: "/hp/device/Usb/Index", label: "Skanowanie na USB", locked: true }] },
  { id: "energia", label: "Energia", pages: [{ path: "/hp/device/PowerSettings/Index", label: "Uśpienie" }] },
  { id: "siec", label: "Sieć", pages: [{ path: "/hp/device/Tcpip/Index", label: "TCP/IP", locked: true }] },
];

const CHECKLIST = [
  { id: "konta", title: "Konta skany i hpbackup", description: "Konta lokalne z hasłami z sekretów serwera." },
  { id: "udzialy", title: "Udziały Skany i HPBackup", description: "Udziały na komputerze biurowym dla drukarki." },
  { id: "zapora", title: "Reguły zapory", description: "Porty 8080 i 631 tylko z 10.77.0.1 i 10.77.0.2." },
  { id: "portproxy", title: "Przekierowania portów", commands: ["netsh interface portproxy add v4tov4 listenaddress=10.77.0.10 listenport=8080 connectaddress=192.168.137.102 connectport=80"] },
];

function page(path) {
  const definition = PAGES[path];
  if (!definition) return null;
  return { path, form_action: definition.form_action, locked: definition.locked === true,
    fields: definition.fields.filter((f) => f.type !== "password").map((f) => Object.assign({}, f, { value: state.values[path][f.name] })) };
}

function contractError(variant, address) {
  if (variant === "niedostepna") return [503, { error: "printer_unavailable" }];
  if (variant === "logowanie" && /^\/api\/printer\/(backups|config)/.test(address)) return [502, { error: "printer_auth" }];
  if (variant === "brak" && address !== "/api/printer/status" && address !== "/api/printer/status/history") return [501, { error: "not_implemented" }];
  return null;
}

const NEW_READS = ["/api/printer/queue", "/api/printer/backups/schedule", "/api/printer/backups/compare"];

function queueJobs(variant) {
  return variant === "pusto" ? [] : state.queue;
}

function read(address, params, variant) {
  if (variant === "bez-nowych" && NEW_READS.includes(address)) return undefined;
  if (address === "/api/printer/queue") return { ok: true, jobs: queueJobs(variant) };
  if (address === "/api/printer/backups/schedule") return { ok: true, schedule: { enabled: true, interval: "tydzień", next_at: "2026-10-28T03:00:00Z", last_at: "2026-10-14T03:00:00Z" } };
  if (address === "/api/printer/backups/compare") {
    const a = state.backups.find((b) => b.id === params.get("a"));
    const b = state.backups.find((x) => x.id === params.get("b"));
    if (!a || !b) return undefined;
    return { ok: true, compare: { a: { id: a.id, name: a.name, created_at: a.created_at }, b: { id: b.id, name: b.name, created_at: b.created_at },
      changes: [{ page: "/hp/device/PowerSettings/Index", field: "SleepAfter", a: "15", b: "1" }, { page: "/hp/device/DefaultPrintOptions/Index", field: "Copies", a: "1", b: null }] } };
  }
  if (address === "/api/printer/status") return status(variant);
  if (address === "/api/printer/status/history") return variant === "pusto" ? [] : historySamples();
  if (address === "/api/printer/backups") return variant === "pusto" ? [] : state.backups;
  if (address === "/api/printer/restore-checklist") return CHECKLIST;
  if (address === "/api/printer/presets") return { ok: true, presets: PRESETS, upload_dir: UPLOAD_DIR };
  if (address === "/api/printer/config/groups") return GROUPS;
  if (address === "/api/printer/config/page") return page(params.get("path")) && { ok: true, page: page(params.get("path")) };
  if (address === "/api/printer/config/history") return variant === "pusto" ? [] : state.history;
  if (address === "/api/printer/password/status") return { ok: true, password: state.password };
  const job = address === "/api/printer/jobs" ? /^(\d+)$/.exec(params.get("id") || "") : null;
  const queued = job ? state.queue.find((q) => q.id === Number(job[1]) && !state.jobs.has(q.id)) : null;
  if (queued) return { ok: true, job: { job_id: queued.id, state: queued.state, state_reasons: ["none"], impressions_completed: queued.pages_done } };
  if (job && state.jobs.has(Number(job[1]))) {
    const entry = state.jobs.get(Number(job[1]));
    entry.checks += 1;
    const jobState = entry.checks >= 2 ? "completed" : "processing";
    return { ok: true, job: { job_id: entry.id, state: jobState, state_reasons: ["none"], impressions_completed: jobState === "completed" ? 2 * entry.copies : 0 } };
  }
  return undefined;
}

function prepare(body) {
  const token = "printer-" + (++state.number);
  state.tokens.set(token, { akcja: body.akcja, cel: body.cel });
  return { ok: true, token, ostrzezenia: [], szczegoly: [], wygasa_s: 120 };
}

function execute(entry) {
  const cel = entry.cel || {};
  switch (entry.akcja) {
    case "printer.backup.create": {
      const backup = { id: "20261021-060000", name: "config-backup-20261021-0600.backup.zip", created_at: "2026-10-21T06:00:00Z", size: 278016, sha256: "ab".repeat(32), source: "manual" };
      state.backups.unshift(backup);
      return { ok: true, komunikat: "Kopia konfiguracji zapisana: " + backup.name + ".", szczegoly: { id: backup.id, sha256: backup.sha256 } };
    }
    case "printer.backup.restore":
      return { ok: true, komunikat: "Konfiguracja przywrócona z kopii " + cel.id + ". Drukarka odpowiada, logowanie działa.", szczegoly: {} };
    case "printer.backup.delete":
      state.backups = state.backups.filter((b) => b.id !== cel.id);
      return { ok: true, komunikat: "Kopia " + cel.id + " usunięta.", szczegoly: {} };
    case "printer.print": {
      const id = state.nextJob++;
      state.jobs.set(id, { id, copies: cel.copies, checks: 0 });
      state.queue.unshift({ id, name: String(cel.file_id).split("/").pop(), user: "danaco-official", state: "pending", pages_done: 0, pages_total: 2 * cel.copies, copies: cel.copies, created_at: iso(0) });
      return { ok: true, komunikat: "Zlecenie przyjęte przez drukarkę.", szczegoly: { job_id: id, state: "pending" } };
    }
    case "printer.config.apply": {
      const before = {};
      for (const name of Object.keys(cel.changes || {})) before[name] = state.values[cel.path][name];
      for (const [name, value] of Object.entries(cel.changes || {})) state.values[cel.path][name] = value === null ? "" : value;
      state.history.unshift({ id: "h-" + (state.history.length + 1), at: "2026-10-21T06:05:00Z", actor: "danaco-official", path: cel.path, before, after: Object.assign({}, cel.changes) });
      return { ok: true, komunikat: "Zmiany zapisane i sprawdzone ponownym odczytem.", szczegoly: { verified: cel.changes } };
    }
    case "printer.config.revert": {
      const original = state.history.find((h) => h.id === cel.entry_id);
      if (!original) return null;
      for (const [name, value] of Object.entries(original.before)) state.values[original.path][name] = value === null || value === undefined ? "" : value;
      original.reverted = true;
      state.history.unshift({ id: "h-" + (state.history.length + 1), at: "2026-10-21T06:10:00Z", actor: "danaco-official", path: original.path, before: original.after, after: original.before, kind: "revert" });
      return { ok: true, komunikat: "Zmiana cofnięta.", szczegoly: {} };
    }
    case "printer.job.cancel": {
      const ids = Array.isArray(cel.job_ids) ? cel.job_ids : [];
      for (const job of state.queue) if (ids.includes(job.id) && (job.state === "processing" || job.state === "pending")) Object.assign(job, { state: "canceled", finished_at: iso(0) });
      return { ok: true, komunikat: "Anulowano zlecenia: " + ids.length + ".", szczegoly: { canceled: ids } };
    }
    case "printer.password.change":
      state.password = Object.assign({}, state.password, { set: true, changed_at: "2026-10-21T06:15:00Z" });
      return { ok: true, komunikat: "Hasło administratora zmienione i zapisane w sekretach serwera.", changed_at: state.password.changed_at, szczegoly: {} };
    default:
      return null;
  }
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const { odpowiedz, licznik, scenariusz } = pomocnicy;
  const log = licznik.printer = licznik.printer || { requests: [], prepared: [], executed: [], uploads: [] };
  const variant = scenariusz.drukarka || "ok";
  const params = new URLSearchParams(zadanie.url.split("?")[1] || "");
  if (adres === "/api/pliki/wyslij" && params.get("katalog") === UPLOAD_DIR) {
    log.uploads.push({ nazwa: params.get("nazwa"), serwer: params.get("serwer"), nadpisz: params.get("nadpisz"), rozmiar: tresc.length });
    odpowiedz(zadanie, wynik, 200, { ok: true, sciezka: UPLOAD_DIR + "/" + params.get("nazwa"), rozmiar: tresc.length });
    return true;
  }
  if (adres === "/api/akcje/przygotuj" && cialo && typeof cialo.akcja === "string" && cialo.akcja.startsWith("printer.")) {
    log.prepared.push({ serwer: cialo.serwer, akcja: cialo.akcja, cel: cialo.cel, pola: Object.keys(cialo).sort() });
    odpowiedz(zadanie, wynik, 200, prepare(cialo));
    return true;
  }
  if (adres === "/api/akcje/wykonaj" && cialo && typeof cialo.token === "string" && cialo.token.startsWith("printer-")) {
    const entry = state.tokens.get(cialo.token);
    state.tokens.delete(cialo.token);
    if (!entry) { odpowiedz(zadanie, wynik, 403, { ok: false, kod: "token-niewazny", komunikat: "Czas na potwierdzenie minął." }); return true; }
    log.executed.push(entry);
    const result = scenariusz.wykonaj === "ok" || scenariusz.wykonaj === undefined ? execute(entry) : null;
    if (result) odpowiedz(zadanie, wynik, 200, result);
    else odpowiedz(zadanie, wynik, 409, { ok: false, kod: "blad-wykonania", komunikat: "Drukarka odrzuciła zmianę (HTTP 409)." });
    return true;
  }
  if (!adres.startsWith("/api/printer/")) return false;
  log.requests.push(zadanie.method + " " + zadanie.url);
  const error = contractError(variant, adres);
  if (error) { odpowiedz(zadanie, wynik, error[0], error[1]); return true; }
  if (zadanie.method === "POST" && adres === "/api/printer/print/validate") {
    const preset = cialo && cialo.preset;
    if (preset === "a3") odpowiedz(zadanie, wynik, 200, { ok: true, validation: { ok: false, errors: ["W żadnym podajniku nie ma papieru A3."], warnings: [] } });
    else odpowiedz(zadanie, wynik, 200, { ok: true, validation: { ok: true, errors: [], warnings: preset === "a4-staple-corner" ? ["Zszywanie w rogu nie łączy się z dziurkowaniem."] : [] } });
    return true;
  }
  const data = zadanie.method === "GET" ? read(adres, params, variant) : undefined;
  if (data === undefined || data === null) odpowiedz(zadanie, wynik, 404, { ok: false, kod: "nie-ma", komunikat: "Nie ma takiego zasobu drukarki." });
  else odpowiedz(zadanie, wynik, 200, data);
  return true;
}

module.exports = { obsluz, zeruj, UPLOAD_DIR };
