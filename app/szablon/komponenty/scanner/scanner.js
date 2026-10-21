import { app } from "../../wspolne/stale.js";
import { bajty, dataGodzina, ilosc, liczba, tablica } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { IKONY_POZIOMU } from "../../wspolne/oceny.js";
import { zParametrami, zmienParametryAdresu, adresObszaru } from "../../wspolne/trasy.js";
import { routeAddress } from "../../wspolne/route-registry.js";
import { nawiguj } from "../../wspolne/historia-przegladarki.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { blok } from "../blok/blok.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { miernik } from "../miernik/miernik.js";
import { drugaLinia, tabela } from "../tabela/tabela.js";
import { KOMUNIKATY_BLEDOW, otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { SCANNER_ACTIONS, SCANNER_SERVER, scannerActionDetails, scannerApiClient } from "./scanner-api.js";
import {
  SCANNER_PAGE_SIZE,
  SCANNER_PERIODS,
  SCANNER_SORTS,
  scannerCapabilities,
  scannerCapabilityRows,
  scannerChoices,
  scannerClampPage,
  scannerColorLabel,
  scannerCurrentTask,
  scannerDefaultFilters,
  scannerDefaultForm,
  scannerDuration,
  scannerFilterOptions,
  scannerFilterScans,
  scannerFormErrors,
  scannerFormatLabel,
  scannerNextSort,
  scannerPreviewKind,
  scannerProgressView,
  scannerScans,
  scannerSettleForm,
  scannerSortScans,
  scannerSourceLabel,
  scannerStatusView,
  scannerStorageView,
  scannerTarget,
  scannerTaskSummary,
  scannerTrashView,
  scannerValidName,
} from "./scanner-model.js";

/* ---------- Skaner (`#/skaner`): możliwości skanera eSCL, formularz skanu, postęp zadania, zeskanowane dokumenty z podglądem i magazyn skanów ----------
   Pakiet na żądanie „scanner”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „scanner”. Zmiany idą wyłącznie przez okno
   potwierdzenia (`printer.scan.start`, `printer.scan.delete`); odczyty to `/api/printer/scan/capabilities`, `/scan/status`, `/scan/tasks` i `/scans`. */
const SCANNER_STATUS_MAX_AGE_MS = 30000;
const SCANNER_SCANS_MAX_AGE_MS = 60000;
const SCANNER_TASKS_MAX_AGE_MS = 10000;
const SCANNER_POLL_MS = 1000;
const SCANNER_RECENT_TASK_S = 180;
const SCANNER_QUERY_MAX = 100;

function scannerResource() {
  return { data: null, error: null, loading: false, fetchedAt: 0 };
}

const scannerState = {
  caps: scannerResource(), status: scannerResource(), scans: scannerResource(), tasks: scannerResource(),
  form: null, attempted: false, filters: scannerDefaultFilters(), sort: { key: "created", direction: "desc" }, limit: SCANNER_PAGE_SIZE,
  preview: { name: null, page: 1, key: null, loading: false, url: null, message: null, tone: "info" },
  tracking: { taskId: null, lastPhase: null, dismissed: null }, wasRunning: false, timer: null,
};

function scannerConnected() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

function scannerBinaryRequest(path, o) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), o.timeoutMs);
  const headers = app.sesja ? { Authorization: "Bearer " + app.sesja } : {};
  return fetch(app.adres + path, { method: "GET", headers, cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer", signal: controller.signal })
    .then(async (response) => {
      if (response.ok) return { network: true, timeout: false, status: response.status, blob: await response.blob(), data: null };
      const text = await response.text();
      let data = null;
      try { data = JSON.parse(text); } catch (_) { data = null; }
      return { network: true, timeout: false, status: response.status, blob: null, data };
    })
    .catch((error) => ({ network: false, timeout: !!error && error.name === "AbortError", status: 0, blob: null, data: null }))
    .finally(() => clearTimeout(timer));
}

const scannerClient = scannerApiClient({
  request: (path, o) => zadanieJson(app.adres, path, { metoda: o.method, cialo: o.body, limit: o.timeoutMs })
    .then((r) => ({ network: r.siec, timeout: r.przerwane, status: r.status, data: r.dane })),
  binary: scannerBinaryRequest,
});

function scannerRefresh() {
  if (app.trasa && app.trasa.widok === "scanner") odswiezWidok();
}

function scannerHandleError(error) {
  if (error && error.code === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
}

async function scannerFetch(resource, call, force, maxAgeMs) {
  if (resource.loading || !scannerConnected()) return;
  if (!force && resource.fetchedAt && (maxAgeMs === undefined || Date.now() - resource.fetchedAt < maxAgeMs)) return;
  resource.loading = true;
  const result = await call();
  resource.loading = false;
  resource.fetchedAt = Date.now();
  if (result.ok) Object.assign(resource, { data: result.data, error: null, partial: null });
  else {
    resource.error = result.error;
    resource.partial = result.partial || null;
    scannerHandleError(result.error);
  }
  scannerRefresh();
}

function scannerCurrentCaps() {
  return scannerCapabilities(scannerState.caps.data);
}

/* ---------- Zadanie w tle: odpytywanie co sekundę tylko wtedy, gdy skanowanie trwa ---------- */
function scannerRunning() {
  const data = scannerState.tasks.data;
  return data && data.running && typeof data.running === "object" ? data.running : null;
}

function scannerSchedule() {
  clearTimeout(scannerState.timer);
  scannerState.timer = null;
  if (scannerRunning() && scannerConnected() && app.trasa && app.trasa.widok === "scanner") scannerState.timer = setTimeout(() => scannerFetchTasks(), SCANNER_POLL_MS);
}

async function scannerFetchTasks() {
  const resource = scannerState.tasks;
  if (resource.loading || !scannerConnected()) return;
  resource.loading = true;
  const result = await scannerClient.tasks();
  resource.loading = false;
  resource.fetchedAt = Date.now();
  if (result.ok) Object.assign(resource, { data: result.data, error: null });
  else {
    resource.error = result.error;
    scannerHandleError(result.error);
  }
  const running = scannerRunning();
  const progress = resource.data && resource.data.progress;
  if (running) {
    scannerState.tracking.taskId = running.id;
    if (progress && progress.phase) scannerState.tracking.lastPhase = progress.phase;
  }
  if (scannerState.wasRunning && !running) {
    // Zadanie się skończyło: lista skanów i stan skanera od nowa (nowe dokumenty, zajętość magazynu).
    scannerFetch(scannerState.scans, () => scannerClient.scans(), true);
    scannerFetch(scannerState.status, () => scannerClient.status(), true);
  }
  scannerState.wasRunning = !!running;
  scannerSchedule();
  scannerRefresh();
}

function scannerLoad(force) {
  scannerFetch(scannerState.caps, () => scannerClient.capabilities(), force);
  scannerFetch(scannerState.status, () => scannerClient.status(), force, SCANNER_STATUS_MAX_AGE_MS);
  scannerFetch(scannerState.scans, () => scannerClient.scans(), force, SCANNER_SCANS_MAX_AGE_MS);
  if (force || !scannerRunning()) {
    const resource = scannerState.tasks;
    if (force || !resource.fetchedAt || Date.now() - resource.fetchedAt > SCANNER_TASKS_MAX_AGE_MS) scannerFetchTasks();
  }
}

function scannerReload() {
  scannerLoad(true);
}

/* ---------- Formularz skanu ---------- */
function scannerCurrentForm(caps) {
  if (!scannerState.form) scannerState.form = scannerDefaultForm(caps);
  return scannerState.form;
}

function scannerSetField(name, value) {
  const caps = scannerCurrentCaps();
  if (!caps) return;
  scannerState.form = scannerSettleForm(Object.assign({}, scannerCurrentForm(caps), { [name]: value }), caps);
  scannerRefresh();
}

function scannerAction(context) {
  otworzOknoAkcji(Object.assign({ serwer: SCANNER_SERVER, kicker: "Skaner", ostrzezenia: [], fakty: [], coSieStanie: [] }, context));
}

function scannerStartContext(form) {
  const target = scannerTarget(form);
  const feeder = form.source === "adf";
  return Object.assign({ tytul: "Zeskanować dokument?", przycisk: "Skanuj", tytulSukcesu: "Skanowanie rozpoczęte", tytulBledu: "Nie rozpoczęto skanowania", poSukcesie: scannerStarted,
    fakty: [["Źródło", scannerSourceLabel(form.source)], ["Kolor", scannerColorLabel(form.color_mode)], ["Rozdzielczość", form.resolution_dpi + " dpi"], ["Format", scannerFormatLabel(form.document_format)],
      ["Dwustronnie", form.duplex ? "tak" : "nie"]],
    coSieStanie: [feeder ? "Włóż dokumenty do podajnika i sprawdź, czy prowadnice dotykają kartek." : "Połóż dokument na szybie skanera i zamknij pokrywę.",
      "Skanowanie działa w tle; w tym czasie nie da się zacząć drugiego skanu."],
    ryzyko: { poziom: "niskie", powod: "skaner tylko odczytuje dokument i zapisuje plik na serwerze, ustawienia drukarki się nie zmieniają." },
    cofniecie: "Zapisany skan można przenieść do kosza serwera." }, SCANNER_ACTIONS.start(target));
}

function scannerStarted(data) {
  const details = scannerActionDetails(data);
  scannerState.tracking = { taskId: typeof details.id === "string" ? details.id : null, lastPhase: "preparing", dismissed: null };
  scannerState.wasRunning = true;
  scannerFetchTasks();
}

function scannerSubmit() {
  const caps = scannerCurrentCaps();
  if (!caps) return;
  const form = scannerCurrentForm(caps);
  scannerState.attempted = true;
  const errors = scannerFormErrors(form, caps);
  if (Object.keys(errors).length) {
    scannerRefresh();
    const order = [["source", "skaner-zrodlo"], ["color_mode", "skaner-kolor"], ["resolution_dpi", "skaner-rozdzielczosc"], ["document_format", "skaner-format"], ["duplex", "skaner-dwustronnie"]];
    const first = order.find(([name]) => errors[name]);
    const element = first ? document.getElementById(first[1]) : null;
    if (element) element.focus();
    return;
  }
  scannerAction(scannerStartContext(form));
}

function scannerFieldMessage(id, text) {
  return text ? h("span", { klasa: "pole-blad skaner-pole-blad", id, klucz: id }, ikona("krytyczne"), text) : null;
}

function scannerSelect(o) {
  const errorId = o.id + "-blad";
  return h("div", { klasa: "pole", klucz: "skaner|pole|" + o.id },
    h("label", { for: o.id }, o.label),
    h("select", { id: o.id, klasa: "skaner-kontrolka", "aria-invalid": o.error ? "true" : null, "aria-describedby": o.error ? errorId : null, disabled: o.disabled ? true : null,
      onchange: (e) => o.onChange(o.parse ? o.parse(e.target.value) : e.target.value) },
    o.options.map((x) => h("option", { value: String(x.value), selected: String(x.value) === String(o.value) ? true : null, klucz: "skaner|opcja|" + o.id + "|" + x.value }, x.label))),
    scannerFieldMessage(errorId, o.error));
}

function scannerFormBlock() {
  const resource = scannerState.caps;
  if (resource.data === null) {
    return blok({ klucz: "skaner-formularz", tytul: "Nowy skan", podtytul: "Ustawienia zależą od możliwości skanera." },
      resource.error ? bladPobierania(resource.error.text, () => scannerFetch(resource, () => scannerClient.capabilities(), true), "skaner|mozliwosci|blad")
        : ladowanie("Wczytuję możliwości skanera…", "skaner|mozliwosci|ladowanie"));
  }
  const caps = scannerCurrentCaps();
  if (!caps || !caps.sources.length) {
    return blok({ klucz: "skaner-formularz", tytul: "Nowy skan" }, komunikat("uwaga", "Skaner nie podał żadnego źródła dokumentów, więc nie można zacząć skanowania."));
  }
  const form = scannerCurrentForm(caps);
  const choices = scannerChoices(caps, form);
  const errors = scannerFormErrors(form, caps);
  const running = !!scannerRunning();
  const duplexError = errors.duplex;
  return blok({ klucz: "skaner-formularz", tytul: "Nowy skan", podtytul: "Wybierz ustawienia i zacznij skanowanie. Zmiana wymaga potwierdzenia w oknie." },
    h("form", { klasa: "skaner-formularz", klucz: "skaner|formularz", novalidate: true, "aria-label": "Ustawienia skanu", onsubmit: (e) => { e.preventDefault(); scannerSubmit(); } },
      scannerSelect({ id: "skaner-zrodlo", label: "Źródło", value: form.source, options: choices.sources.map((s) => ({ value: s.id, label: s.label })), error: errors.source,
        onChange: (v) => scannerSetField("source", v) }),
      scannerSelect({ id: "skaner-kolor", label: "Kolor", value: form.color_mode, options: choices.colors.map((c) => ({ value: c.id, label: c.label })), error: errors.color_mode,
        onChange: (v) => scannerSetField("color_mode", v) }),
      scannerSelect({ id: "skaner-rozdzielczosc", label: "Rozdzielczość", value: form.resolution_dpi, options: choices.resolutions.map((d) => ({ value: d, label: d + " dpi" })), error: errors.resolution_dpi,
        onChange: (v) => scannerSetField("resolution_dpi", v), parse: (v) => Number(v) }),
      scannerSelect({ id: "skaner-format", label: "Format", value: form.document_format, options: choices.formats.map((f) => ({ value: f.id, label: f.label })), error: errors.document_format,
        onChange: (v) => scannerSetField("document_format", v) }),
      h("div", { klasa: "pole skaner-pole-wyboru", klucz: "skaner|pole|dwustronnie" },
        h("label", { klasa: "skaner-opcja", for: "skaner-dwustronnie" },
          h("input", { type: "checkbox", id: "skaner-dwustronnie", checked: form.duplex ? true : null, disabled: choices.duplexAvailable ? null : true, "aria-describedby": "skaner-dwustronnie-opis" + (duplexError ? " skaner-dwustronnie-blad" : ""),
            onchange: (e) => scannerSetField("duplex", e.target.checked) }), "Dwustronnie"),
        h("span", { klasa: "pole-podpowiedz", id: "skaner-dwustronnie-opis" }, choices.duplexAvailable ? "Skanuje obie strony każdej kartki z podajnika." : (caps.duplex ? "Dostępne tylko z podajnika dokumentów." : "Ten skaner nie skanuje dwustronnie.")),
        scannerFieldMessage("skaner-dwustronnie-blad", duplexError)),
      h("div", { klasa: "skaner-przyciski", klucz: "skaner|formularz|przyciski" },
        h("button", { type: "submit", klasa: "przycisk okno-przycisk", id: "skaner-skanuj", "aria-disabled": running ? "true" : null,
          opis: running ? "Skanowanie już trwa. Poczekaj na jego koniec." : "Otwiera okno potwierdzenia skanowania." }, "Skanuj"),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", id: "skaner-domyslne", opis: "Przywraca domyślne ustawienia skanu: szyba, kolor, 300 dpi, PDF.",
          onclick: () => { scannerState.form = scannerDefaultForm(caps); scannerState.attempted = false; scannerRefresh(); } }, "Przywróć domyślne"))));
}

function scannerCapabilitiesBlock() {
  const caps = scannerCurrentCaps();
  const resource = scannerState.caps;
  const rows = scannerCapabilityRows(caps);
  return blok({ klucz: "skaner-mozliwosci", tytul: "Możliwości skanera", podtytul: "Odczyt z samego skanera (eSCL)." },
    caps && rows.length ? h("dl", { klasa: "skaner-fakty", klucz: "skaner|mozliwosci" }, rows.map(([label, value]) => [h("dt", { klucz: "skaner|mozliwosc|" + label + "|t" }, label), h("dd", { klucz: "skaner|mozliwosc|" + label + "|d" }, value)]))
      : (resource.data === null && resource.error ? pustyKomunikat("Skaner nie podał możliwości.", "info") : (resource.data === null ? ladowanie("Wczytuję możliwości skanera…", "skaner|mozliwosci|ladowanie2") : pustyKomunikat("Skaner nie podał możliwości.", "info"))));
}

/* ---------- Postęp zadania ---------- */
function scannerShownTask() {
  const data = scannerState.tasks.data;
  if (!data) return null;
  const task = scannerCurrentTask(data.running, data.tasks);
  if (!task || scannerState.tracking.dismissed === task.id) return null;
  if (task.state === "running") return task;
  const finished = Date.parse(task.finished_at || "");
  const recent = Number.isFinite(finished) && (Date.now() - finished) / 1000 < SCANNER_RECENT_TASK_S;
  return scannerState.tracking.taskId === task.id || recent ? task : null;
}

function scannerStepLabel(status) {
  return { done: "gotowe", active: "trwa", error: "błąd", pending: "oczekuje" }[status];
}

function scannerStepDetail(step, view) {
  if (step.id === "accepting" && step.status === "active" && view.acceptLimit !== null) {
    return "Skaner przyjmuje zadanie dopiero po zeskanowaniu pierwszej strony: " + Math.floor(view.acceptElapsed) + " s z " + view.acceptLimit + " s.";
  }
  if (step.id === "downloading" && (step.status === "active" || step.status === "done") && (view.documents || view.bytes)) {
    return "Pobrane dokumenty: " + view.documents + ", " + (bajty(view.bytes) || "0 B") + ".";
  }
  return null;
}

function scannerProgressBlock() {
  const task = scannerShownTask();
  if (!task) return null;
  const data = scannerState.tasks.data;
  const progressAge = scannerState.tasks.fetchedAt ? (Date.now() - scannerState.tasks.fetchedAt) / 1000 : 0;
  const view = scannerProgressView(data.progress, task, scannerState.tracking.lastPhase, progressAge);
  const summary = scannerTaskSummary(task);
  const badge = view.state === "running" ? plakietka("info", "W toku", "Skanowanie trwa w tle na serwerze.") : (view.state === "succeeded"
    ? plakietka(summary.tone === "uwaga" ? "uwaga" : "ok", "Zakończone", "Skanowanie zakończyło się zapisem dokumentów.") : plakietka("krytyczne", "Błąd", "Skanowanie nie zakończyło się zapisem wszystkich dokumentów."));
  const active = view.steps.find((s) => s.status === "active");
  const accepting = view.phase === "accepting" && view.state === "running" && view.acceptLimit !== null;
  return blok({ klucz: "skaner-postep", tytul: "Postęp skanowania", akcja: badge },
    h("ol", { klasa: "skaner-kroki", klucz: "skaner|kroki", "aria-label": "Kroki skanowania" }, view.steps.map((step) => {
      const detail = scannerStepDetail(step, view);
      return h("li", { klasa: ["skaner-krok", "skaner-krok-" + step.status], klucz: "skaner|krok|" + step.id, "aria-current": step.status === "active" ? "step" : null },
        h("span", { klasa: "skaner-krok-znacznik" }, step.status === "pending" ? h("span", { klasa: "skaner-krok-kropka", "aria-hidden": "true" }) : ikona(step.status === "done" ? "ok" : (step.status === "error" ? "krytyczne" : "info"))),
        h("span", { klasa: "skaner-krok-tekst" }, h("strong", null, step.label), " — ", scannerStepLabel(step.status), detail ? h("span", { klasa: "k-maly skaner-krok-opis" }, detail) : null));
    })),
    accepting ? h("progress", { klasa: "skaner-pasek", max: String(view.acceptLimit), value: String(view.acceptElapsed || 0), "aria-label": "Czas oczekiwania na przyjęcie zadania", klucz: "skaner|pasek" }) : null,
    h("p", { klasa: "k-maly skaner-postep-czas", rola: "status", klucz: "skaner|postep|czas" },
      view.state === "running" ? (active ? active.label + ". " : "") + (view.elapsed !== null ? "Od początku: " + scannerDuration(view.elapsed) + (view.jobLimit ? " z " + scannerDuration(view.jobLimit) : "") + "." : "Skanowanie rozpoczęte.")
        : summary.text),
    view.state === "succeeded" && summary.warnings.length ? komunikat("uwaga", "Ostrzeżenia: " + summary.warnings.join(" ")) : null,
    view.state === "failed" ? komunikat("krytyczne", summary.text) : null,
    view.state === "succeeded" && summary.names.length ? h("p", { klasa: "skaner-rzad", klucz: "skaner|postep|wynik" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", id: "skaner-pokaz-wynik", opis: "Filtruje listę do dokumentów z tego zadania.",
        onclick: () => scannerShowResult(summary.names) }, "Pokaż na liście")) : null,
    view.state === "running" ? null : h("p", { klasa: "skaner-rzad", klucz: "skaner|postep|zamknij" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", id: "skaner-ukryj-postep", opis: "Ukrywa podsumowanie tego zadania.",
        onclick: () => { scannerState.tracking.dismissed = task.id; scannerRefresh(); } }, "Ukryj")));
}

function scannerShowResult(names) {
  const job = /^scan-(\d{8}-\d{6})-/.exec(names[0] || "");
  scannerState.filters = scannerDefaultFilters();
  scannerState.limit = SCANNER_PAGE_SIZE;
  nawiguj(zParametrami(routeAddress("scanner"), { q: job ? job[1] : null }));
}

/* ---------- Stan skanera i liczby ---------- */
function scannerStatValue(text, tone) {
  const known = IKONY_POZIOMU[tone] ? tone : "neutralna";
  return h("span", { klasa: "skaner-stan skaner-stan-" + known }, ikona(IKONY_POZIOMU[known]), text);
}

function scannerStatistics() {
  const status = scannerState.status;
  const scanner = status.data && status.data.scanner ? status.data.scanner : null;
  const view = scannerStatusView(scanner);
  const storage = scannerStorageView(scannerState.scans.data && scannerState.scans.data.usage);
  const running = !!scannerRunning();
  return [
    { etykieta: "Skaner", wartosc: scannerStatValue(running ? "Skanuje" : (status.error && !scanner ? "Brak odpowiedzi" : view.label), running ? "info" : (status.error && !scanner ? "krytyczne" : view.tone)), slowna: true,
      opis: "Stan skanera według eSCL (ScannerStatus) albo zadania w tle na serwerze." },
    { etykieta: "Podajnik", wartosc: view.adf ? scannerStatValue(view.adf.label, view.adf.tone) : null, slowna: true, opis: "Stan podajnika dokumentów według skanera." },
    { etykieta: "Skany", wartosc: storage ? String(storage.count) : null, opis: "Liczba zapisanych dokumentów na serwerze." },
    { etykieta: "Miejsce", wartosc: storage && storage.percent !== null ? liczba(storage.percent, 1) + "%" : null, opis: "Zajęte miejsce w stosunku do limitu skanów (scan_quota_bytes)." },
  ];
}

/* ---------- Lista skanów ---------- */
function scannerQuery(t) {
  return t && t.parametry && typeof t.parametry.q === "string" ? t.parametry.q : "";
}

function scannerAddress(change) {
  const t = app.trasa || {};
  return zParametrami(routeAddress("scanner"), Object.assign({ q: scannerQuery(t) || null, panel: t.parametry ? t.parametry.panel : null }, change));
}

function scannerSetQuery(value) {
  scannerState.limit = SCANNER_PAGE_SIZE;
  zmienParametryAdresu({ q: value ? value.slice(0, SCANNER_QUERY_MAX) : null });
  scannerRefresh();
}

function scannerClearFilters() {
  scannerState.filters = scannerDefaultFilters();
  scannerState.limit = SCANNER_PAGE_SIZE;
  zmienParametryAdresu({ q: null });
  scannerRefresh();
}

function scannerSetFilter(name, value) {
  scannerState.filters = Object.assign({}, scannerState.filters, { [name]: value });
  scannerState.limit = SCANNER_PAGE_SIZE;
  scannerRefresh();
}

function scannerSetSort(sort) {
  scannerState.sort = sort;
  scannerRefresh();
}

function scannerFilterSelect(id, label, options, value, onChange) {
  return h("label", { klasa: ["filtry-pole", value !== "wszystkie" && "filtry-pole-aktywne"], klucz: "skaner|filtr|" + id },
    h("span", { klasa: "filtry-etykieta" }, label),
    h("select", { klasa: "filtry-lista", id, "aria-label": label, onchange: (e) => onChange(e.target.value) },
      options.map((o) => h("option", { value: o.id, selected: o.id === value ? true : null, klucz: "skaner|filtr|" + id + "|" + o.id }, o.label + (Number.isFinite(o.count) ? " (" + o.count + ")" : "")))));
}

function scannerSortOptions() {
  const result = [];
  for (const sort of SCANNER_SORTS) {
    const names = sort.id === "name" ? ["od A do Z", "od Z do A"] : (sort.id === "created" ? ["od najstarszych", "od najnowszych"] : ["od najmniejszych", "od największych"]);
    result.push({ id: sort.id + "|asc", label: sort.label + ": " + names[0] }, { id: sort.id + "|desc", label: sort.label + ": " + names[1] });
  }
  return result;
}

function scannerFiltersBar(scans, t) {
  const options = scannerFilterOptions(scans);
  const f = scannerState.filters;
  const query = scannerQuery(t);
  const active = f.format !== "wszystkie" || f.source !== "wszystkie" || f.period !== "wszystkie" || query;
  return h("div", { klasa: "filtry skaner-filtry", klucz: "skaner|filtry", rola: "search", "aria-label": "Filtry zeskanowanych dokumentów" },
    h("div", { klasa: "filtry-pasek", klucz: "skaner|filtry|pasek" },
      h("div", { klasa: "pole-szukaj-opakowanie filtry-szukaj", klucz: "skaner|szukaj|opakowanie" }, ikona("lupa"),
        h("input", { type: "search", klasa: "pole-szukaj", id: "skaner-szukaj", klucz: "skaner|szukaj", placeholder: "Szukaj w skanach", "aria-label": "Szukaj w skanach", maxlength: String(SCANNER_QUERY_MAX), autocomplete: "off",
          wartosc: query, oninput: (e) => scannerSetQuery(e.target.value) })),
      scannerFilterSelect("skaner-filtr-format", "Format", options.formats, f.format, (v) => scannerSetFilter("format", v)),
      scannerFilterSelect("skaner-filtr-zrodlo", "Źródło", options.sources, f.source, (v) => scannerSetFilter("source", v)),
      scannerFilterSelect("skaner-filtr-okres", "Okres", SCANNER_PERIODS, f.period, (v) => scannerSetFilter("period", v)),
      h("label", { klasa: "filtry-pole", klucz: "skaner|filtr|sortowanie" }, h("span", { klasa: "filtry-etykieta" }, "Sortowanie"),
        h("select", { klasa: "filtry-lista", id: "skaner-sortowanie", "aria-label": "Sortowanie", onchange: (e) => { const [key, direction] = e.target.value.split("|"); scannerSetSort({ key, direction }); } },
          scannerSortOptions().map((o) => h("option", { value: o.id, selected: o.id === scannerState.sort.key + "|" + scannerState.sort.direction ? true : null, klucz: "skaner|sort|" + o.id }, o.label)))),
      active ? h("button", { type: "button", klasa: "filtry-wyczysc", id: "skaner-wyczysc", opis: "Czyści szukanie i wszystkie filtry listy.", onclick: scannerClearFilters }, "Wyczyść filtry") : null));
}

function scannerSortHeader(key, label) {
  const sort = scannerState.sort;
  const current = sort.key === key;
  const word = key === "name" ? (sort.direction === "asc" ? "od A do Z" : "od Z do A") : (sort.direction === "asc" ? "rosnąco" : "malejąco");
  return h("button", { type: "button", klasa: ["skaner-sortuj", current && "skaner-sortuj-aktywne"], "data-sortuj": key, "aria-label": "Sortuj: " + label + (current ? " (teraz " + word + ")" : ""),
    opis: "Sortuje listę według kolumny „" + label + "”; ponowne kliknięcie odwraca kierunek.", onclick: () => scannerSetSort(scannerNextSort(sort, key)) },
  label, current ? h("span", { klasa: "skaner-strzalka", "aria-hidden": "true" }, sort.direction === "asc" ? "▲" : "▼") : null);
}

function scannerSettingsText(scan) {
  const parts = [scan.color ? scannerColorLabel(scan.color) : null, scan.dpi ? scan.dpi + " dpi" : null, scan.source ? scannerSourceLabel(scan.source) + (scan.duplex ? ", dwustronnie" : "") : null];
  return parts.filter(Boolean).join(" · ");
}

function scannerButton(key, text, description, onClick, variant) {
  return h("button", { type: "button", klasa: ["przycisk okno-przycisk przycisk-maly", variant || "przycisk-obrys"], klucz: key, opis: description, onclick: onClick }, text);
}

function scannerRow(scan) {
  const position = scan.documents && scan.documents > 1 && scan.number ? "dokument " + scan.number + " z " + scan.documents : null;
  return {
    klucz: scan.name, dane: scan,
    komorki: {
      nazwa: { tresc: h("span", { klasa: "skaner-nazwa" },
        h("button", { type: "button", klasa: "link-akcji skaner-nazwa-przycisk", "data-skan": scan.name, opis: "Otwiera podgląd tego skanu w panelu.", onclick: () => scannerOpenPanel(scan.name) }, scan.name),
        drugaLinia([position, scannerSettingsText(scan)].filter(Boolean).join(" · "), false)) },
      data: scan.createdAt ? dataGodzina(scan.createdAt) : null,
      rozmiar: scan.size === null ? null : bajty(scan.size),
      strony: scan.pages === null ? null : String(scan.pages),
      wygasa: scan.expiresAt ? dataGodzina(scan.expiresAt) : null,
      akcje: { tresc: h("span", { klasa: "skaner-rzad skaner-rzad-akcji" },
        scannerButton("skaner|podglad|" + scan.name, "Podgląd", "Pokazuje skan w panelu obok listy.", () => scannerOpenPanel(scan.name)),
        scannerButton("skaner|pobierz|" + scan.name, "Pobierz", "Pobiera plik skanu na ten komputer.", () => scannerDownload(scan.name))) },
    },
  };
}

function scannerRemoveContext(names, scans) {
  const total = scans.filter((s) => names.includes(s.name)).reduce((sum, s) => sum + (s.size || 0), 0);
  return Object.assign({ tytul: names.length === 1 ? "Przenieść skan do kosza?" : "Przenieść skany do kosza?", przycisk: "Do kosza", tytulSukcesu: "Skany w koszu", tytulBledu: "Nie przeniesiono skanów",
    poSukcesie: scannerRemoved,
    fakty: [["Liczba skanów", String(names.length)], ["Rozmiar", bajty(total)], ["Skany", names.slice(0, 3).join(", ") + (names.length > 3 ? " i " + (names.length - 3) + " kolejnych" : "")]],
    coSieStanie: ["Pliki trafią do kosza serwera, a wpisy znikną z listy skanów."],
    ryzyko: { poziom: "niskie", powod: "skany zostają w koszu serwera do jego opróżnienia." },
    cofniecie: "Plik można przywrócić z kosza serwera, ale nie wróci on na tę listę skanów." }, SCANNER_ACTIONS.remove(names));
}

function scannerRemoved() {
  const preview = scannerState.preview;
  scannerFetch(scannerState.scans, () => scannerClient.scans(), true);
  if (preview.name && !tablica(scannerState.scans.data && scannerState.scans.data.scans).some((s) => s && s.name === preview.name)) scannerRefresh();
}

function scannerConfirmRemove(names) {
  const scans = scannerScans(scannerState.scans.data && scannerState.scans.data.scans);
  scannerAction(scannerRemoveContext(names, scans));
}

function scannerListBlock(t) {
  const resource = scannerState.scans;
  if (resource.data === null) {
    return blok({ klucz: "skaner-lista", tytul: "Zeskanowane dokumenty" },
      resource.error ? bladPobierania(resource.error.text, () => scannerFetch(resource, () => scannerClient.scans(), true), "skaner|lista|blad") : ladowanie("Wczytuję listę skanów…", "skaner|lista|ladowanie"));
  }
  const all = scannerScans(resource.data.scans);
  const filtered = scannerSortScans(scannerFilterScans(all, scannerQuery(t), scannerState.filters, Date.now()), scannerState.sort);
  const shown = filtered.slice(0, scannerState.limit);
  const trash = scannerTrashView(resource.data.trash);
  const filteredOut = filtered.length !== all.length;
  const table = tabela({
    id: "skaner-tabela-skanow", rejestr: "skanerSkany", etykieta: "Zeskanowane dokumenty",
    kolumny: [{ id: "nazwa", naglowek: scannerSortHeader("name", "Nazwa"), etykieta: "Nazwa", glowna: true }, { id: "data", naglowek: scannerSortHeader("created", "Data"), etykieta: "Data" },
      { id: "rozmiar", naglowek: scannerSortHeader("size", "Rozmiar"), etykieta: "Rozmiar", liczba: true, priorytet: 2 }, { id: "strony", naglowek: scannerSortHeader("pages", "Strony"), etykieta: "Strony", liczba: true, priorytet: 2 },
      { id: "wygasa", naglowek: "Wygasa", etykieta: "Wygasa", priorytet: 3 }, { id: "akcje", naglowek: "Działania", etykieta: "Działania", akcja: true }],
    wiersze: shown.map(scannerRow), wszystkieWiersze: filtered.map(scannerRow), wszystkich: filtered.length,
    pusty: all.length ? "Żaden skan nie pasuje do filtrów." : "Nie ma jeszcze zeskanowanych dokumentów. Zrób pierwszy skan formularzem powyżej.",
    zaznaczanie: {
      nazwa: "skany", etykieta: (scan) => scan.name,
      akcje: [{ id: "do-kosza", tekst: "Do kosza", niszczaca: true, pytanie: "Przenieść do kosza", opis: "Przenosi zaznaczone skany do kosza serwera po potwierdzeniu w oknie.",
        zbiorczo: (selected) => scannerConfirmRemove(selected.map((e) => e.dane.name)) }],
    },
  });
  return blok({ klucz: "skaner-lista", tytul: "Zeskanowane dokumenty", podtytul: "Filtry, sortowanie i działania na zaznaczonych skanach. Szukanie i otwarty podgląd są w adresie strony." },
    all.length ? scannerFiltersBar(all, t) : null,
    trash.known && !trash.available ? komunikat("uwaga", (trash.reason || "Kosz serwera jest niedostępny.") + " Skany zostają na liście; nic nie jest kasowane.") : null,
    resource.error ? komunikat("uwaga", "Nie udało się odświeżyć listy: " + resource.error.text) : null,
    h("p", { klasa: "k-maly skaner-licznik", rola: "status", klucz: "skaner|licznik" },
      all.length ? "Pokazano " + shown.length + " z " + filtered.length + (filteredOut ? " (wszystkich skanów: " + all.length + ")" : "") + "." : "Brak skanów."),
    table,
    filtered.length > shown.length ? h("p", { klasa: "skaner-rzad", klucz: "skaner|wiecej" }, h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", id: "skaner-wiecej",
      opis: "Pokazuje kolejne skany z listy.", onclick: () => { scannerState.limit += SCANNER_PAGE_SIZE; scannerRefresh(); } }, "Pokaż kolejne")) : null);
}

/* ---------- Podgląd w panelu ---------- */
function scannerOpenPanel(name) {
  nawiguj(scannerAddress({ panel: name }));
}

function scannerClosePanel() {
  nawiguj(scannerAddress({ panel: null }));
}

function scannerApplyPanel(name) {
  const p = scannerState.preview;
  const wanted = scannerValidName(name) ? name : null;
  if (wanted === p.name) return;
  Object.assign(p, { name: wanted, page: 1, key: null, loading: false, url: null, message: null, tone: "info" });
  if (wanted) scannerLoadPreview();
}

function scannerReadAsDataUrl(blob) {
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(typeof reader.result === "string" ? reader.result : null);
    reader.onerror = () => resolve(null);
    reader.readAsDataURL(blob);
  });
}

async function scannerLoadPreview() {
  const p = scannerState.preview;
  if (!p.name || !scannerConnected()) return;
  const key = p.name + "|" + p.page;
  if (p.key === key) return;
  Object.assign(p, { key, loading: true, url: null, message: null });
  const scan = scannerScans(scannerState.scans.data && scannerState.scans.data.scans).find((s) => s.name === p.name);
  if (scan && scannerPreviewKind(scan) === "brak") {
    Object.assign(p, { loading: false, message: "Podgląd jest dostępny dla plików PDF i JPEG. Pobierz plik, żeby go obejrzeć.", tone: "info" });
    return;
  }
  const result = await scannerClient.preview(p.name, p.page);
  if (p.key !== key) return;
  if (result.ok) {
    const url = await scannerReadAsDataUrl(result.blob);
    if (p.key !== key) return;
    Object.assign(p, { loading: false, url, message: url ? null : "Przeglądarka nie odczytała obrazu podglądu.", tone: "uwaga" });
  } else {
    scannerHandleError(result.error);
    Object.assign(p, { loading: false, message: result.error.text, tone: result.error.code === "printer_scan_preview" ? "info" : "uwaga" });
  }
  scannerRefresh();
}

function scannerGoToPage(page) {
  const p = scannerState.preview;
  const scan = scannerScans(scannerState.scans.data && scannerState.scans.data.scans).find((s) => s.name === p.name);
  p.page = scannerClampPage(page, scan ? scan.pages : null);
  scannerLoadPreview();
  scannerRefresh();
}

async function scannerDownload(name) {
  const result = await scannerClient.download(name);
  if (!result.ok) {
    scannerHandleError(result.error);
    powiadom("Nie udało się pobrać skanu: " + result.error.text, "blad");
    return;
  }
  const url = URL.createObjectURL(result.blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.rel = "noopener";
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
  powiadom("Pobrano skan " + name + ".", "ok");
}

function scannerPreviewBlock() {
  const p = scannerState.preview;
  if (!p.name) return null;
  const scan = scannerScans(scannerState.scans.data && scannerState.scans.data.scans).find((s) => s.name === p.name) || null;
  const pages = scan && scan.pages ? scan.pages : 1;
  const body = p.loading ? ladowanie("Wczytuję podgląd…", "skaner|podglad|ladowanie")
    : (p.url ? h("img", { klasa: "skaner-podglad-obraz", klucz: "skaner|podglad|obraz|" + p.key, src: p.url, alt: "Podgląd strony " + p.page + " skanu " + p.name })
      : (p.message ? komunikat(p.tone, p.message) : null));
  return h("aside", { klasa: "blok skaner-panel", klucz: "skaner|panel", "aria-labelledby": "skaner-panel-tytul" },
    h("div", { klasa: "blok-naglowek" }, h("div", null, h("h2", { klasa: "k-h2", id: "skaner-panel-tytul" }, "Podgląd"), h("p", { klasa: "blok-opis mono skaner-panel-nazwa" }, p.name)),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", id: "skaner-zamknij-podglad", opis: "Zamyka panel podglądu.", onclick: scannerClosePanel }, "Zamknij podgląd")),
    pages > 1 ? h("div", { klasa: "skaner-rzad skaner-strony", klucz: "skaner|panel|strony", rola: "group", "aria-label": "Strony skanu" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", id: "skaner-poprzednia", "aria-disabled": p.page <= 1 ? "true" : null,
        onclick: () => { if (p.page > 1) scannerGoToPage(p.page - 1); } }, "Poprzednia strona"),
      h("span", { klasa: "skaner-numer-strony", rola: "status" }, "Strona " + p.page + " z " + pages),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", id: "skaner-nastepna", "aria-disabled": p.page >= pages ? "true" : null,
        onclick: () => { if (p.page < pages) scannerGoToPage(p.page + 1); } }, "Następna strona")) : null,
    h("div", { klasa: "skaner-podglad", klucz: "skaner|panel|tresc", tabindex: "0", rola: "region", etykieta: "Podgląd strony skanu" }, body),
    scan ? h("dl", { klasa: "skaner-fakty skaner-fakty-wezsze", klucz: "skaner|panel|fakty" },
      [["Data", scan.createdAt ? dataGodzina(scan.createdAt) : null], ["Rozmiar", scan.size === null ? null : bajty(scan.size)], ["Strony", scan.pages === null ? null : String(scan.pages)], ["Ustawienia", scannerSettingsText(scan)]]
        .filter((r) => r[1]).map(([label, value]) => [h("dt", { klucz: "skaner|panel|" + label + "|t" }, label), h("dd", { klucz: "skaner|panel|" + label + "|d" }, value)])) : null,
    h("div", { klasa: "skaner-rzad", klucz: "skaner|panel|akcje" },
      scannerButton("skaner|panel|pobierz", "Pobierz", "Pobiera plik skanu na ten komputer.", () => scannerDownload(p.name)),
      scannerButton("skaner|panel|kosz", "Do kosza", "Przenosi ten skan do kosza serwera po potwierdzeniu w oknie.", () => scannerConfirmRemove([p.name]), "przycisk-obrys skaner-przycisk-ryzyko")));
}

/* ---------- Magazyn skanów ---------- */
function scannerStorageBlock() {
  const resource = scannerState.scans;
  const storage = scannerStorageView(resource.data && resource.data.usage);
  const trash = scannerTrashView(resource.data && resource.data.trash);
  if (!storage) return null;
  const rows = [
    ["Zajęte", bajty(storage.bytes) + (storage.quota ? " z " + bajty(storage.quota) : "")],
    ["Skany", String(storage.count)],
    ["Retencja", storage.retentionDays ? ilosc(storage.retentionDays, "dzień", "dni", "dni") + " (starsze skany usuwa usługa)" : null],
    ["Najstarszy skan", storage.oldestAt ? dataGodzina(storage.oldestAt) : "brak skanów"],
    ["Wolne na dysku", storage.diskFree === null ? null : bajty(storage.diskFree)],
    ["Katalog", storage.dir],
  ];
  return blok({ klucz: "skaner-magazyn", tytul: "Magazyn skanów", podtytul: "Limit miejsca (scan_quota_bytes) i retencja (scan_retention_days) z ustawień usługi." },
    storage.percent === null ? null : h("div", { klasa: "skaner-miernik", klucz: "skaner|miernik" },
      miernik({ wartosc: storage.percent, maks: 100, poziom: storage.tone === "krytyczne" ? "krytyczne" : (storage.tone === "uwaga" ? "uwaga" : "ok"), progi: [70, 90], gruby: true,
        etykieta: "Zajęte miejsce na skany: " + liczba(storage.percent, 1) + "%" }),
      h("span", { klasa: "skaner-miernik-wartosc" }, liczba(storage.percent, 1) + "%"),
      storage.tone === "ok" ? null : plakietka(storage.tone, storage.tone === "krytyczne" ? "Prawie pełny" : "Zapełnia się", "Gdy skany przekroczą limit, usługa usuwa najstarsze.")),
    h("dl", { klasa: "skaner-fakty", klucz: "skaner|magazyn" }, rows.filter((r) => r[1]).map(([label, value]) => [h("dt", { klucz: "skaner|magazyn|" + label + "|t" }, label),
      h("dd", { klucz: "skaner|magazyn|" + label + "|d", klasa: label === "Katalog" ? "mono skaner-sciezka" : null }, value)])),
    trash.known ? h("p", { klasa: "skaner-rzad", klucz: "skaner|kosz" }, plakietka(trash.available ? "ok" : "uwaga", trash.available ? "Kosz dostępny" : "Kosz niedostępny", trash.reason || "Skany usunięte z listy trafiają do kosza serwera."),
      h("span", { klasa: "k-maly" }, trash.available ? "Usunięte skany można przywrócić z kosza serwera." : (trash.reason || ""))) : null);
}

/* ---------- Widok ---------- */
export function scannerView(t) {
  const connected = scannerConnected();
  const base = {
    tytul: "Skaner", kicker: "Biuro · Skaner", h1: "Skaner", lead: "Skanowanie na drukarce biurowej oraz zeskanowane dokumenty.",
    refresh: scannerReload, freshness: { at: scannerState.scans.fetchedAt || null, source: "manual", connected },
  };
  if (!connected) return Object.assign(base, { tresc: [komunikat("info", "Skaner jest dostępny, gdy strona ma połączenie z usługą diagnostyki.")] });
  scannerApplyPanel(t && t.parametry ? t.parametry.panel : null);
  scannerLoad(false);
  if (scannerState.preview.name && !scannerState.preview.key) scannerLoadPreview();
  const running = !!scannerRunning();
  const panel = scannerPreviewBlock();
  return Object.assign(base, {
    statystyki: scannerStatistics(),
    actions: {
      main: { id: "scan", label: "Skanuj", opis: running ? "Skanowanie już trwa. Poczekaj na jego koniec." : "Otwiera okno potwierdzenia skanu z ustawieniami z formularza.", disabled: running || !scannerCurrentCaps(), onclick: scannerSubmit },
      more: [
        { id: "reload-capabilities", label: "Odśwież możliwości", opis: "Odczytuje możliwości skanera od nowa.", onclick: () => scannerFetch(scannerState.caps, () => scannerClient.capabilities(), true) },
        { id: "open-trash", label: "Kosz serwera", href: adresObszaru(SCANNER_SERVER, "kosz"), opis: "Otwiera kosz serwera, z którego można przywrócić usunięte skany." },
        { id: "open-printer", label: "Karta drukarki", href: routeAddress("printer"), opis: "Otwiera kartę Drukarka: stan, kopie, drukowanie i ustawienia." },
      ],
    },
    tresc: [h("div", { klasa: "skaner-tresc", klucz: "skaner|tresc" },
      scannerProgressBlock(),
      h("div", { klasa: "skaner-gora", klucz: "skaner|gora" }, scannerFormBlock(), scannerCapabilitiesBlock()),
      h("div", { klasa: ["skaner-lista-uklad", panel && "skaner-lista-z-panelem"], klucz: "skaner|lista|uklad" }, scannerListBlock(t), panel),
      scannerStorageBlock())],
  });
}
