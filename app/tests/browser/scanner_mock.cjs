// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Mock API strony „Skaner” w serwerze próbnym (stub-api.cjs): trasy GET `/api/printer/scan/…` i `/api/printer/scans…` w kształcie kontraktu usługi, pliki (podgląd i pobranie)
// oraz akcje `printer.scan.start` i `printer.scan.delete` (przygotuj → token „scanner-…” → wykonaj). Tylko testy: plik nie trafia do strony ani do usługi.
// Zadanie skanowania postępuje o jeden krok przy każdym odczycie `/scan/tasks`: przygotowanie → przyjęcie zadania przez skaner (37 i 38 s z 120 s) → pobieranie → zapis → koniec.
// Warianty w scenariusz.skaner: "niedostepny" (503 printer_unavailable), "pusto" (brak skanów), "blad-skanu" (zadanie kończy się błędem 409), "bez-kosza" (kosz niedostępny),
// "bez-podgladu" (PDF bez możliwości podglądu, 422), "wolne" (zadanie zostaje na przyjęciu, żeby można było sprawdzić odliczanie).
const fs = require("fs");
const path = require("path");

const DANE = path.join(__dirname, "..", "data");
const JPEG = fs.readFileSync(path.join(DANE, "scanner-sample-page.jpg"));
const CAPABILITIES = JSON.parse(fs.readFileSync(path.join(DANE, "escl-scanner-capabilities-response.json"), "utf8")).capabilities;
const PDF = Buffer.from("%PDF-1.4\n%próbny skan\n%%EOF\n", "utf8");
const QUOTA = 20 * 1024 * 1024;
const DAY = 86400000;
const TRASH_REASON = "Konto usługi nie ma prawa zapisu do kosza serwera, więc skanów nie można przenieść do kosza.";

const pad = (n, width) => String(n).padStart(width || 2, "0");
const iso = (ms) => new Date(ms).toISOString().replace(/\.\d+Z$/, "Z");
const stamp = (ms) => { const d = new Date(ms); return d.getUTCFullYear() + pad(d.getUTCMonth() + 1) + pad(d.getUTCDate()) + "-" + pad(d.getUTCHours()) + pad(d.getUTCMinutes()) + pad(d.getUTCSeconds()); };

function makeScan(ms, number, ext, extra) {
  const base = { name: "scan-" + stamp(ms) + "-" + pad(number, 3) + "." + ext, created_at: iso(ms), size: 100000, sha256: "ab".repeat(32), format: { pdf: "application/pdf", jpg: "image/jpeg", tiff: "image/tiff" }[ext],
    color_mode: "RGB24", resolution_dpi: 300, source: "platen", duplex: false, documents: 1, job: stamp(ms), number, actor: "danaco-official@10.77.0.2", pages: 1 };
  return Object.assign(base, extra || {});
}

function newState() {
  const now = Date.now();
  const first = now - 10 * 60000;
  return {
    tokens: new Map(), number: 0, ticks: 0, current: null, tasks: [], taskNumber: 0, trashed: [],
    scans: [
      makeScan(first, 1, "pdf", { size: 412000, pages: 3, documents: 2 }),
      makeScan(first, 2, "jpg", { size: 98000, documents: 2, color_mode: "Grayscale8", resolution_dpi: 200 }),
      makeScan(now - 3 * DAY, 1, "pdf", { size: 2400000, pages: 12, source: "adf", color_mode: "Grayscale8", resolution_dpi: 200, duplex: true }),
      makeScan(now - 5 * DAY, 1, "tiff", { size: 180000, pages: 2, color_mode: "BlackAndWhite1", resolution_dpi: 600 }),
      makeScan(now - 20 * DAY, 1, "pdf", { size: 130000, pages: 1, resolution_dpi: 150 }),
      makeScan(now - 60 * DAY, 1, "pdf", { size: 800000, pages: 4, source: "adf" }),
    ],
  };
}

let state = newState();

function zeruj() {
  state = newState();
}

const publicScan = (scan) => Object.assign({}, scan, { expires_at: iso(Date.parse(scan.created_at) + 90 * DAY) });

function usage() {
  const sorted = state.scans.map((s) => s.created_at).sort();
  return { count: state.scans.length, bytes: state.scans.reduce((sum, s) => sum + s.size, 0), quota_bytes: QUOTA, retention_days: 90, dir: "/danaco-server/danaco-projects/danaco-diagnostic/environments/production/data/printer/scans",
    oldest_at: sorted[0] || null, disk_free_bytes: 361234841600 };
}

function trash(variant) {
  return variant === "bez-kosza" ? { available: false, reason: TRASH_REASON } : { available: true, reason: null };
}

function progressView(ticks) {
  const base = { accept_timeout_s: 120, job_timeout_s: 600 };
  if (ticks <= 1) return Object.assign({ phase: "preparing", label: "Przygotowanie", elapsed_s: 0.5, phase_elapsed_s: 0.5, documents: 0, bytes: 0 }, base);
  if (ticks <= 3) return Object.assign({ phase: "accepting", label: "Czekam na przyjęcie zadania", elapsed_s: 36 + ticks, phase_elapsed_s: 35 + ticks, documents: 0, bytes: 0 }, base);
  if (ticks === 4) return Object.assign({ phase: "downloading", label: "Pobieranie stron", elapsed_s: 41, phase_elapsed_s: 1, documents: 1, bytes: 120000 }, base);
  return Object.assign({ phase: "finishing", label: "Zapis skanów", elapsed_s: 43, phase_elapsed_s: 1, documents: 2, bytes: 240000 }, base);
}

function finishTask(variant) {
  const task = state.current;
  if (variant === "blad-skanu") {
    Object.assign(task, { state: "failed", finished_at: iso(Date.now()),
      error: { code: "printer_scan_busy", message: "Skaner jest zajęty (HTTP 409): trwa inne skanowanie albo ktoś używa panelu drukarki. Spróbuj za chwilę (utworzenie zadania skanowania)." } });
  } else {
    const now = Date.now();
    const adf = task.params.source === "adf";
    const ext = task.params.document_format === "image/jpeg" ? "jpg" : "pdf";
    const created = [makeScan(now, 1, ext, { source: task.params.source, color_mode: task.params.color_mode, resolution_dpi: task.params.resolution_dpi, duplex: task.params.duplex === true,
      documents: adf ? 2 : 1, size: 150000, pages: 1, actor: task.actor })];
    if (adf) created.push(makeScan(now, 2, ext, { source: "adf", color_mode: task.params.color_mode, resolution_dpi: task.params.resolution_dpi, duplex: task.params.duplex === true, documents: 2, size: 150000, pages: 1, actor: task.actor }));
    state.scans.push(...created);
    Object.assign(task, { state: "succeeded", finished_at: iso(now), result: { job: stamp(now), count: created.length, documents: created.map(publicScan), job_state: "Completed", removed_by_retention: [], warnings: [] } });
  }
  state.tasks.unshift(task);
  state.current = null;
}

function tasksView(variant, advance) {
  if (advance && state.current) {
    state.ticks += 1;
    if (variant === "blad-skanu" && state.ticks >= 3) finishTask(variant);
    else if (variant !== "wolne" && state.ticks >= 6) finishTask(variant);
  }
  return { ok: true, running: state.current ? Object.assign({}, state.current) : null, progress: state.current ? progressView(variant === "wolne" ? Math.min(state.ticks, 3) : state.ticks) : null, tasks: state.tasks.slice(0, 5) };
}

function scannerState(variant) {
  const running = !!state.current;
  return { state: running ? "Processing" : "Idle", state_label: running ? "Skanuje" : "Gotowy", adf_state: "ScannerAdfLoaded", adf_label: "Dokumenty w podajniku", jobs: [] };
}

function contractError(variant, address) {
  if (variant === "niedostepny" && /^\/api\/printer\/scan(s|\/capabilities|\/status)/.test(address) && address !== "/api/printer/scan/tasks") {
    return [503, { ok: false, error: "printer_unavailable", kod: "printer_unavailable", komunikat: "Komputer biurowy albo drukarka nie odpowiada (TimeoutError)." }];
  }
  return null;
}

function binary(zadanie, wynik, naglowki, status, buffer, type, name) {
  const headers = Object.assign({}, naglowki(zadanie), { "Content-Type": type });
  if (name) headers["Content-Disposition"] = 'attachment; filename="' + name + '"';
  wynik.writeHead(status, headers);
  wynik.end(buffer);
}

function describeStart(cel) {
  const feeder = cel.source === "adf";
  return { ok: true, opis: "Zeskanować dokument na drukarce?", ryzyko: "niskie", ryzyko_opis: "niskie — skaner tylko odczytuje dokument i zapisuje plik na serwerze, ustawienia drukarki się nie zmieniają.", odwracalne: "tak",
    cofniecie: "Zapisany skan można przenieść do kosza serwera.",
    ostrzezenia: [feeder ? "Włóż dokumenty do podajnika i sprawdź, czy prowadnice dotykają kartek." : "Połóż dokument na szybie skanera i zamknij pokrywę.", "Skanowanie działa w tle od kilkunastu sekund do kilku minut; w tym czasie nie da się zacząć drugiego skanu."],
    szczegoly: [{ etykieta: "Drukarka", wartosc: "HP za komputerem biurowym (10.77.0.10)" }, { etykieta: "Źródło", wartosc: feeder ? "podajnik dokumentów" : "szyba" },
      { etykieta: "Rozdzielczość", wartosc: cel.resolution_dpi + " dpi" }, { etykieta: "Format", wartosc: cel.document_format }, { etykieta: "Dwustronnie", wartosc: cel.duplex ? "tak" : "nie" }], wygasa_s: 120 };
}

function prepare(body, variant) {
  const cel = body.cel || {};
  if (body.akcja === "printer.scan.start") {
    if (state.current) return [409, { ok: false, kod: "cel-niedozwolony", komunikat: "Trwa skanowanie. Poczekaj na jego koniec." }];
    const token = "scanner-" + (++state.number);
    state.tokens.set(token, { akcja: body.akcja, cel });
    return [200, Object.assign({ token }, describeStart(cel))];
  }
  const names = Array.isArray(cel.names) ? cel.names : [];
  if (!names.length || names.some((n) => !state.scans.some((s) => s.name === n))) return [409, { ok: false, kod: "cel-zmienil-sie", komunikat: "Nie ma skanu na liście skanów. Odśwież listę skanów." }];
  if (variant === "bez-kosza") return [409, { ok: false, kod: "cel-niedozwolony", komunikat: TRASH_REASON + " Nic nie zostało usunięte." }];
  const token = "scanner-" + (++state.number);
  state.tokens.set(token, { akcja: body.akcja, cel });
  const total = state.scans.filter((s) => names.includes(s.name)).reduce((sum, s) => sum + s.size, 0);
  return [200, { ok: true, token, opis: names.length === 1 ? "Przenieść skan " + names[0] + " do kosza?" : "Przenieść " + names.length + " skanów do kosza?", ryzyko: "niskie",
    ryzyko_opis: "niskie — skany zostają w koszu serwera do jego opróżnienia.", odwracalne: "tak", cofniecie: "Plik można przywrócić z kosza serwera (Kosz), ale nie wróci on na tę listę skanów.",
    ostrzezenia: ["Pliki trafią do kosza serwera, a wpisy znikną z listy skanów.", "Z kosza serwera można je przywrócić, dopóki kosz nie zostanie opróżniony (zwykle w ciągu doby)."],
    szczegoly: [{ etykieta: "Liczba skanów", wartosc: String(names.length) }, { etykieta: "Skany", wartosc: names.slice(0, 3).join(", ") }, { etykieta: "Rozmiar", wartosc: total + " B" }], wygasa_s: 120 }];
}

function execute(entry) {
  const cel = entry.cel || {};
  if (entry.akcja === "printer.scan.start") {
    const id = "20261021T08" + pad(++state.taskNumber) + "00-" + pad(state.taskNumber, 6);
    state.ticks = 0;
    state.current = { id, kind: "printer.scan.start", group: "scan", state: "running", actor: "danaco-official@10.77.0.2", params: cel, started_at: iso(Date.now()), finished_at: null, result: null, error: null };
    return { ok: true, komunikat: "Skanowanie rozpoczęte w tle; wynik pojawi się na liście skanów.", szczegoly: { task: Object.assign({}, state.current), id } };
  }
  const deleted = [];
  for (const name of cel.names || []) {
    const index = state.scans.findIndex((s) => s.name === name);
    if (index >= 0) { state.trashed.push(state.scans[index].name); state.scans.splice(index, 1); deleted.push(name); }
  }
  return { ok: true, komunikat: "Przeniesiono do kosza serwera: " + deleted.length + ".", szczegoly: { deleted, failed: [], actor: "danaco-official@10.77.0.2" } };
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const { odpowiedz, licznik, scenariusz, naglowki } = pomocnicy;
  const log = licznik.scanner = licznik.scanner || { requests: [], prepared: [], executed: [] };
  const variant = scenariusz.skaner || "ok";
  const query = new URLSearchParams(zadanie.url.split("?")[1] || "");
  if (adres === "/api/akcje/przygotuj" && cialo && (cialo.akcja === "printer.scan.start" || cialo.akcja === "printer.scan.delete")) {
    log.prepared.push({ serwer: cialo.serwer, akcja: cialo.akcja, cel: cialo.cel });
    const [status, dane] = prepare(cialo, variant);
    odpowiedz(zadanie, wynik, status, dane);
    return true;
  }
  if (adres === "/api/akcje/wykonaj" && cialo && typeof cialo.token === "string" && cialo.token.startsWith("scanner-")) {
    const entry = state.tokens.get(cialo.token);
    state.tokens.delete(cialo.token);
    if (!entry) { odpowiedz(zadanie, wynik, 403, { ok: false, kod: "token-niewazny", komunikat: "Czas na potwierdzenie minął." }); return true; }
    log.executed.push(entry);
    odpowiedz(zadanie, wynik, 200, execute(entry));
    return true;
  }
  if (!/^\/api\/printer\/scans?(\/|$)/.test(adres)) return false;
  log.requests.push(zadanie.method + " " + zadanie.url);
  const error = contractError(variant, adres);
  if (error) { odpowiedz(zadanie, wynik, error[0], error[1]); return true; }
  if (adres === "/api/printer/scan/capabilities") { odpowiedz(zadanie, wynik, 200, { ok: true, capabilities: CAPABILITIES }); return true; }
  if (adres === "/api/printer/scan/status") {
    odpowiedz(zadanie, wynik, 200, Object.assign(tasksView(variant, false), { scanner: scannerState(variant) }));
    return true;
  }
  if (adres === "/api/printer/scan/tasks") { odpowiedz(zadanie, wynik, 200, tasksView(variant, true)); return true; }
  if (adres === "/api/printer/scans") {
    const scans = variant === "pusto" ? [] : state.scans.slice().sort((a, b) => (a.name < b.name ? 1 : -1)).map(publicScan);
    odpowiedz(zadanie, wynik, 200, { ok: true, scans, usage: Object.assign(usage(), variant === "pusto" ? { count: 0, bytes: 0, oldest_at: null } : {}), trash: trash(variant) });
    return true;
  }
  const match = /^\/api\/printer\/scans\/(scan-\d{8}-\d{6}-\d{2,3}\.(?:pdf|jpg|tiff))(\/preview)?$/.exec(adres);
  const scan = match ? state.scans.find((s) => s.name === match[1]) : null;
  if (!match || !scan) { odpowiedz(zadanie, wynik, 404, { ok: false, error: "printer_scan_not_found", kod: "printer_scan_not_found", komunikat: "Nie ma takiego skanu na liście skanów." }); return true; }
  if (!match[2]) { binary(zadanie, wynik, naglowki, 200, scan.format === "image/jpeg" ? JPEG : PDF, scan.format, scan.name); return true; }
  const page = Number(query.get("page") || "1");
  if (scan.format === "image/tiff" || (variant === "bez-podgladu" && scan.format === "application/pdf")) {
    odpowiedz(zadanie, wynik, 422, { ok: false, error: "printer_scan_preview", kod: "printer_scan_preview", komunikat: "Podgląd nie jest możliwy: PDF koduje obraz strony w sposób (CCITTFaxDecode), którego strona nie rysuje. Pobierz plik." });
    return true;
  }
  if (page < 1 || page > scan.pages) { odpowiedz(zadanie, wynik, 404, { ok: false, error: "printer_scan_not_found", kod: "printer_scan_not_found", komunikat: "Plik ma " + scan.pages + " stron z obrazem; nie ma strony " + page + "." }); return true; }
  binary(zadanie, wynik, naglowki, 200, JPEG, "image/jpeg");
  return true;
}

module.exports = { obsluz, zeruj, TRASH_REASON };
