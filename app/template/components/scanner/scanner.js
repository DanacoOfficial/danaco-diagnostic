// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { bajty, dataGodzina, ilosc, liczba } from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";
import { serviceConnected } from "../../common/service-connection.js";
import { serverActionDetails } from "../../common/server-action.js";
import { IKONY_POZIOMU } from "../../common/ratings.js";
import { adresObszaru, zmienParametryAdresu } from "../../common/routes.js";
import { routeAddress, topicLabelOfState } from "../../common/route-registry.js";
import { dataTable } from "../data-table/data-table.js";
import { detailLayout, detailPanel, openDetailPanel } from "../detail-panel/detail-panel.js";
import { factList } from "../fact-list/fact-list.js";
import { filterList } from "../filter-list/filter-list.js";
import { komunikat } from "../message/message.js";
import { miernik } from "../gauge/gauge.js";
import { plakietka } from "../badge/badge.js";
import { powiadom } from "../notification/notification.js";
import { section } from "../section/section.js";
import { SCANNER_SERVER } from "./scanner-api.js";
import { scannerConfirm, scannerRemoveContext, scannerStartContext } from "./scanner-actions.js";
import { scannerClient, scannerData, scannerEnsure, scannerFreshness, scannerHandleError, scannerRedraw, scannerReloadResource } from "./scanner-data.js";
import {
  SCANNER_AGE_BUCKETS,
  scannerAgeBucket,
  scannerCapabilities,
  scannerCapabilityRows,
  scannerChoices,
  scannerClampPage,
  scannerCurrentTask,
  scannerDefaultForm,
  scannerDuration,
  scannerExtension,
  scannerFormErrors,
  scannerFormatOptions,
  scannerPreviewKind,
  scannerProgressView,
  scannerScans,
  scannerSearchText,
  scannerSettingsText,
  scannerSettleForm,
  scannerSourceOptions,
  scannerStatusView,
  scannerStorageView,
  scannerTaskSummary,
  scannerTrashView,
  scannerValidName,
} from "./scanner-model.js";

/* ---------- Skanowanie: możliwości skanera eSCL, formularz skanu, postęp zadania, zeskanowane dokumenty (szukanie, filtry, zaznaczanie, panel podglądu) i magazyn ----------
   Treść jest wspólna dla strony „Skaner” (`#/skaner`, `scannerView`) i karty „Skanowanie” na stronie Drukarka (`scannerEmbedded`, wołane przez pakiet `printer`).
   Pakiet na żądanie „scanner”: moduły są sklejane w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „scanner”. Zmiany idą wyłącznie przez okno
   potwierdzenia (`printer.scan.start`, `printer.scan.delete`); odczyty to `/api/printer/scan/capabilities`, `/scan/status`, `/scan/tasks` i `/scans`. */
const SCANNER_POLL_MS = 1000;
const SCANNER_RECENT_TASK_S = 180;

const scannerState = {
  form: null, attempted: false,
  preview: { name: null, page: 1, key: null, loading: false, url: null, message: null, tone: "info" },
  tracking: { taskId: null, lastPhase: null, dismissed: null }, wasRunning: false, timer: null,
};

function scannerCurrentCaps() {
  return scannerCapabilities(scannerData.caps.data);
}

/* ---------- Zadanie w tle: odpytywanie co sekundę tylko wtedy, gdy skanowanie trwa ---------- */
function scannerRunning() {
  const data = scannerData.tasks.data;
  return data && data.running && typeof data.running === "object" ? data.running : null;
}

function scannerSchedule() {
  clearTimeout(scannerState.timer);
  scannerState.timer = null;
  if (scannerRunning() && serviceConnected()) scannerState.timer = setTimeout(() => scannerFetchTasks(), SCANNER_POLL_MS);
}

async function scannerFetchTasks() {
  const resource = scannerData.tasks;
  if (resource.pending || !serviceConnected()) return;
  await resource.reload();
  const running = scannerRunning();
  const progress = resource.data && resource.data.progress;
  if (running) {
    scannerState.tracking.taskId = running.id;
    if (progress && progress.phase) scannerState.tracking.lastPhase = progress.phase;
  }
  if (scannerState.wasRunning && !running) {
    // Zadanie się skończyło: lista skanów i stan skanera od nowa (nowe dokumenty, zajętość magazynu).
    scannerReloadResource(scannerData.scans);
    scannerReloadResource(scannerData.status);
  }
  scannerState.wasRunning = !!running;
  scannerSchedule();
}

function scannerLoad() {
  scannerEnsure(scannerData.caps);
  scannerEnsure(scannerData.status);
  scannerEnsure(scannerData.scans);
  const tasks = scannerData.tasks;
  if (!scannerRunning() && !tasks.pending && (tasks.state === "idle" || (tasks.maxAgeMs && Date.now() - (tasks.fetchedAt || 0) > tasks.maxAgeMs && (tasks.state === "ready" || tasks.state === "empty")))) scannerFetchTasks();
}

export function scannerReloadAll() {
  scannerReloadResource(scannerData.caps);
  scannerReloadResource(scannerData.status);
  scannerReloadResource(scannerData.scans);
  scannerFetchTasks();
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
  scannerRedraw();
}

function scannerStarted(data) {
  const details = serverActionDetails(data);
  scannerState.tracking = { taskId: typeof details.id === "string" ? details.id : null, lastPhase: "preparing", dismissed: null };
  scannerState.wasRunning = true;
  scannerFetchTasks();
}

export function scannerSubmit() {
  const caps = scannerCurrentCaps();
  if (!caps) return;
  const form = scannerCurrentForm(caps);
  scannerState.attempted = true;
  const errors = scannerFormErrors(form, caps);
  if (Object.keys(errors).length) {
    scannerRedraw();
    const first = [["source", "skaner-zrodlo"], ["color_mode", "skaner-kolor"], ["resolution_dpi", "skaner-rozdzielczosc"], ["document_format", "skaner-format"], ["duplex", "skaner-dwustronnie"]].find(([name]) => errors[name]);
    const element = first ? document.getElementById(first[1]) : null;
    if (element) element.focus();
    return;
  }
  scannerConfirm(scannerStartContext(form, scannerStarted));
}

function scannerField(o) {
  const errorId = o.id + "-blad";
  return h("div", { klasa: "form-field", klucz: "skaner|pole|" + o.id, "data-pole": o.id },
    h("label", { klasa: "form-label", for: o.id }, o.label), o.control(o.error ? errorId : null),
    o.error ? h("p", { klasa: "form-error", id: errorId, rola: "alert", klucz: "skaner|blad|" + o.id }, ikona("krytyczne"), h("span", null, o.error)) : null);
}

function scannerSelect(o) {
  return scannerField({ id: o.id, label: o.label, error: o.error, control: (described) => h("select", { id: o.id, klasa: "form-control", "aria-invalid": o.error ? "true" : null, "aria-describedby": described, disabled: o.disabled ? true : null,
    onchange: (e) => o.onChange(o.parse ? o.parse(e.target.value) : e.target.value) },
  o.options.map((x) => h("option", { value: String(x.value), selected: String(x.value) === String(o.value) ? true : null, klucz: "skaner|opcja|" + o.id + "|" + x.value }, x.label))) });
}

function scannerFormView(caps) {
  const form = scannerCurrentForm(caps);
  const choices = scannerChoices(caps, form);
  const errors = scannerState.attempted ? scannerFormErrors(form, caps) : {};
  const running = !!scannerRunning();
  return h("form", { klasa: "form skaner-formularz", klucz: "skaner|formularz", novalidate: true, "aria-label": "Ustawienia skanu", "data-form": "skan", onsubmit: (e) => { e.preventDefault(); scannerSubmit(); } },
    scannerSelect({ id: "skaner-zrodlo", label: "Źródło", value: form.source, options: choices.sources.map((s) => ({ value: s.id, label: s.label })), error: errors.source, onChange: (v) => scannerSetField("source", v) }),
    scannerSelect({ id: "skaner-kolor", label: "Kolor", value: form.color_mode, options: choices.colors.map((c) => ({ value: c.id, label: c.label })), error: errors.color_mode, onChange: (v) => scannerSetField("color_mode", v) }),
    scannerSelect({ id: "skaner-rozdzielczosc", label: "Rozdzielczość", value: form.resolution_dpi, options: choices.resolutions.map((d) => ({ value: d, label: d + " dpi" })), error: errors.resolution_dpi,
      onChange: (v) => scannerSetField("resolution_dpi", v), parse: (v) => Number(v) }),
    scannerSelect({ id: "skaner-format", label: "Format", value: form.document_format, options: choices.formats.map((f) => ({ value: f.id, label: f.label })), error: errors.document_format, onChange: (v) => scannerSetField("document_format", v) }),
    h("div", { klasa: "form-field form-field-switch skaner-pole-wyboru", klucz: "skaner|pole|dwustronnie", "data-pole": "dwustronnie" },
      h("div", { klasa: "form-switch-row" },
        h("label", { klasa: "form-label", for: "skaner-dwustronnie" }, "Dwustronnie"),
        h("input", { type: "checkbox", role: "switch", klasa: "form-switch", id: "skaner-dwustronnie", checked: form.duplex ? true : null, disabled: choices.duplexAvailable ? null : true,
          "aria-describedby": "skaner-dwustronnie-opis" + (errors.duplex ? " skaner-dwustronnie-blad" : ""), onchange: (e) => scannerSetField("duplex", e.target.checked) })),
      h("p", { klasa: "form-hint", id: "skaner-dwustronnie-opis" }, choices.duplexAvailable ? "Skanuje obie strony każdej kartki z podajnika." : (caps.duplex ? "Dostępne tylko z podajnika dokumentów." : "Ten skaner nie skanuje dwustronnie.")),
      errors.duplex ? h("p", { klasa: "form-error", id: "skaner-dwustronnie-blad", rola: "alert" }, ikona("krytyczne"), h("span", null, errors.duplex)) : null),
    h("div", { klasa: "skaner-przyciski", klucz: "skaner|formularz|przyciski" },
      h("button", { type: "submit", klasa: "button", id: "skaner-skanuj", "data-akcja": "scan-submit", "aria-disabled": running ? "true" : null,
        opis: running ? "Skanowanie już trwa. Poczekaj na jego koniec." : "Otwiera okno potwierdzenia skanowania." }, "Skanuj"),
      h("button", { type: "button", klasa: "button button-obrys", id: "skaner-domyslne", "data-akcja": "scan-defaults", opis: "Przywraca domyślne ustawienia skanu: szyba, kolor, 300 dpi, PDF.",
        onclick: () => { scannerState.form = scannerDefaultForm(caps); scannerState.attempted = false; scannerRedraw(); } }, "Przywróć domyślne")));
}

function scannerFormSection() {
  const resource = scannerData.caps;
  return section({
    key: "skaner-formularz", reference: scannerData.scans, title: "Nowy skan", subtitle: "Ustawienia zależą od możliwości skanera. Skanowanie wymaga potwierdzenia w oknie.", resource,
    resourceOptions: { what: "możliwości skanera", emptyWhat: "możliwości skanera", height: 240 },
    render: () => {
      const caps = scannerCurrentCaps();
      if (!caps || !caps.sources.length) return komunikat("uwaga", "Skaner nie podał żadnego źródła dokumentów, więc nie można zacząć skanowania.");
      return scannerFormView(caps);
    },
  });
}

function scannerCapabilitiesSection() {
  return section({
    key: "skaner-mozliwosci", reference: scannerData.scans, title: "Możliwości skanera", subtitle: "Odczyt z samego skanera (eSCL).", collapsible: true, collapsed: true, resource: scannerData.caps,
    resourceOptions: { what: "możliwości skanera", emptyWhat: "możliwości skanera", height: 160 },
    render: () => {
      const rows = scannerCapabilityRows(scannerCurrentCaps());
      return rows.length ? factList({ key: "skaner-mozliwosci", label: "Możliwości skanera", items: rows.map(([label, value]) => ({ id: label, label, value })) })
        : h("p", { klasa: "skaner-brak", klucz: "skaner|mozliwosci|brak", "data-stan": "brak" }, "Skaner nie podał możliwości.");
    },
  });
}

/* ---------- Postęp zadania ---------- */
function scannerShownTask() {
  const data = scannerData.tasks.data;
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

function scannerProgressSection() {
  const task = scannerShownTask();
  if (!task) return null;
  const data = scannerData.tasks.data;
  const progressAge = scannerData.tasks.fetchedAt ? (Date.now() - scannerData.tasks.fetchedAt) / 1000 : 0;
  const view = scannerProgressView(data.progress, task, scannerState.tracking.lastPhase, progressAge);
  const summary = scannerTaskSummary(task);
  const badge = view.state === "running" ? plakietka("info", "W toku", "Skanowanie trwa w tle na serwerze.") : (view.state === "succeeded"
    ? plakietka(summary.tone === "uwaga" ? "uwaga" : "ok", "Zakończone", "Skanowanie zakończyło się zapisem dokumentów.") : plakietka("krytyczne", "Błąd", "Skanowanie nie zakończyło się zapisem wszystkich dokumentów."));
  const active = view.steps.find((s) => s.status === "active");
  const accepting = view.phase === "accepting" && view.state === "running" && view.acceptLimit !== null;
  return section({ key: "skaner-postep", title: "Postęp skanowania", actions: badge },
    h("ol", { klasa: "skaner-kroki", klucz: "skaner|kroki", "aria-label": "Kroki skanowania", "data-stan-zadania": view.state }, view.steps.map((step) => {
      const detail = scannerStepDetail(step, view);
      return h("li", { klasa: ["skaner-krok", "skaner-krok-" + step.status], klucz: "skaner|krok|" + step.id, "data-krok": step.id, "data-stan-kroku": step.status, "aria-current": step.status === "active" ? "step" : null },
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
      h("button", { type: "button", klasa: "button button-obrys button-maly", id: "skaner-pokaz-wynik", "data-akcja": "scan-show-result", opis: "Filtruje listę do dokumentów z tego zadania.", onclick: () => scannerShowResult(summary.names) }, "Pokaż na liście")) : null,
    view.state === "running" ? null : h("p", { klasa: "skaner-rzad", klucz: "skaner|postep|zamknij" },
      h("button", { type: "button", klasa: "button button-obrys button-maly", id: "skaner-ukryj-postep", "data-akcja": "scan-hide-progress", opis: "Ukrywa podsumowanie tego zadania.",
        onclick: () => { scannerState.tracking.dismissed = task.id; scannerRedraw(); } }, "Ukryj")));
}

/* „Pokaż na liście”: szukanie ustawia się na znacznik czasu zadania z nazw plików (`scan-<data>-<czas>-NN`), więc lista pokazuje tylko jego dokumenty. */
function scannerShowResult(names) {
  const job = /^scan-(\d{8}-\d{6})-/.exec(names[0] || "");
  scannerSetQuery(job ? job[1] : "");
}

function scannerSetQuery(value) {
  const search = document.querySelector('[data-filter-list="skaner-skany"] [data-akcja="list-search"]');
  if (search) {
    // Pole szukania pokazuje wpisaną wartość, więc ustawia się je razem z adresem (zdarzenie „input” zapisuje `?q=`).
    search.value = value;
    search.dispatchEvent(new Event("input", { bubbles: true }));
  } else {
    zmienParametryAdresu({ q: value || null });
    scannerRedraw();
  }
}

/* ---------- Stan skanera i liczby ---------- */
function scannerStatValue(text, tone) {
  const known = IKONY_POZIOMU[tone] ? tone : "neutralna";
  return h("span", { klasa: "skaner-stan skaner-stan-" + known }, ikona(IKONY_POZIOMU[known]), text);
}

function scannerStatistics() {
  const status = scannerData.status;
  const scanner = status.data && status.data.scanner ? status.data.scanner : null;
  const view = scannerStatusView(scanner);
  const storage = scannerStorageView(scannerData.scans.data && scannerData.scans.data.usage);
  const running = !!scannerRunning();
  const failed = status.state === "error" && !scanner;
  return [
    { etykieta: "Skaner", wartosc: scannerStatValue(running ? "Skanuje" : (failed ? "Brak odpowiedzi" : view.label), running ? "info" : (failed ? "krytyczne" : view.tone)), slowna: true,
      opis: "Stan skanera według eSCL (ScannerStatus) albo zadania w tle na serwerze." },
    { etykieta: "Podajnik", wartosc: view.adf ? scannerStatValue(view.adf.label, view.adf.tone) : null, slowna: true, opis: "Stan podajnika dokumentów według skanera." },
    { etykieta: "Skany", wartosc: storage ? String(storage.count) : null, opis: "Liczba zapisanych dokumentów na serwerze." },
    { etykieta: "Miejsce", wartosc: storage && storage.percent !== null ? liczba(storage.percent, 1) + "%" : null, opis: "Zajęte miejsce w stosunku do limitu skanów (scan_quota_bytes)." },
  ];
}

/* ---------- Lista skanów ---------- */
function scannerRemoved() {
  scannerReloadResource(scannerData.scans);
  scannerReloadResource(scannerData.status);
}

function scannerRemove(scans) {
  scannerConfirm(scannerRemoveContext(scans, scannerRemoved));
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

function scannerRowName(scan) {
  const position = scan.documents && scan.documents > 1 && scan.number ? "dokument " + scan.number + " z " + scan.documents : null;
  const second = [position, scannerSettingsText(scan)].filter(Boolean).join(" · ");
  return h("span", { klasa: "skaner-nazwa" }, h("span", { klasa: "skaner-nazwa-tekst" }, scan.name), second ? h("span", { klasa: "k-maly skaner-nazwa-opis" }, second) : null);
}

function scannerScansTable(visible, trash) {
  return dataTable({
    key: "skany", label: "Zeskanowane dokumenty", rows: visible.map((s) => Object.assign({ id: s.name }, s)), select: true, defaultSort: "-data", rowLabel: (row) => row.name,
    emptyText: "Nie ma jeszcze zeskanowanych dokumentów. Zrób pierwszy skan formularzem powyżej.",
    columns: [
      { id: "nazwa", label: "Nazwa", priority: 1, main: true, sortable: true, value: (row) => row.name, render: (row) => scannerRowName(row) },
      { id: "data", label: "Data", priority: 1, sortable: true, value: (row) => (row.createdAt ? Date.parse(row.createdAt) : null), render: (row) => (row.createdAt ? dataGodzina(row.createdAt) : null) },
      { id: "rozmiar", label: "Rozmiar", priority: 2, sortable: true, numeric: true, value: (row) => row.size, render: (row) => (row.size === null ? null : bajty(row.size)) },
      { id: "strony", label: "Strony", priority: 2, sortable: true, numeric: true, value: (row) => row.pages, render: (row) => (row.pages === null ? null : String(row.pages)) },
      { id: "wygasa", label: "Wygasa", priority: 3, sortable: true, value: (row) => (row.expiresAt ? Date.parse(row.expiresAt) : null), render: (row) => (row.expiresAt ? dataGodzina(row.expiresAt) : null) },
    ],
    bulk: (chosen) => h("button", { type: "button", klasa: "button button-obrys button-maly", klucz: "skany|do-kosza", "data-akcja": "scans-trash-selected", "aria-disabled": trash.known && !trash.available ? "true" : null,
      opis: "Przenosi zaznaczone skany do kosza serwera jednym oknem potwierdzenia.", onclick: () => { if (!(trash.known && !trash.available)) scannerRemove(chosen); } }, "Do kosza (" + chosen.length + ")"),
    actions: (row) => ({
      main: { label: "Podgląd", rowClick: true, icon: "szewron", opis: "Pokazuje skan w panelu obok listy.", attrs: { "data-panel-opener": row.name }, onclick: () => openDetailPanel(row.name) },
      more: [
        { id: "download", label: "Pobierz", opis: "Pobiera plik skanu na ten komputer.", onclick: () => scannerDownload(row.name) },
        { id: "trash", label: "Do kosza", danger: true, opis: "Przenosi ten skan do kosza serwera po potwierdzeniu.", disabled: trash.known && !trash.available, reason: trash.reason || "Kosz serwera jest niedostępny.", onclick: () => scannerRemove([row]) },
      ],
    }),
  });
}

function scannerListSection() {
  const resource = scannerData.scans;
  return section({
    key: "skaner-lista", reference: scannerData.scans, title: "Zeskanowane dokumenty", subtitle: "Szukanie, filtry i sortowanie; zaznacz skany, żeby przenieść je do kosza jednym oknem. Szukanie i otwarty podgląd są w adresie strony.", resource,
    resourceOptions: { what: "listę skanów", emptyWhat: "zeskanowanych dokumentów", height: 160 },
    render: (data) => {
      const all = scannerScans(data.scans);
      const trash = scannerTrashView(data.trash);
      const now = Date.now();
      return [
        trash.known && !trash.available ? komunikat("uwaga", (trash.reason || "Kosz serwera jest niedostępny.") + " Skany zostają na liście; nic nie jest kasowane.") : null,
        filterList({
          key: "skaner-skany", label: "Filtry zeskanowanych dokumentów", items: all, step: 25, text: scannerSearchText,
          emptyText: "Nie ma jeszcze zeskanowanych dokumentów. Zrób pierwszy skan formularzem powyżej.",
          dimensions: [
            { id: "format", label: "Format", value: scannerExtension, options: scannerFormatOptions() },
            { id: "zrodlo", label: "Źródło", value: (s) => s.source || "", options: scannerSourceOptions() },
            { id: "okres", label: "Okres", value: (s) => scannerAgeBucket(s, now), options: SCANNER_AGE_BUCKETS },
          ],
          render: (visible) => scannerScansTable(visible, trash),
        }),
      ];
    },
  });
}

/* ---------- Podgląd w panelu obok listy (`?panel=<nazwa>`) ---------- */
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
  if (!p.name || !serviceConnected()) return;
  const key = p.name + "|" + p.page;
  if (p.key === key) return;
  Object.assign(p, { key, loading: true, url: null, message: null });
  const scan = scannerScans(scannerData.scans.data && scannerData.scans.data.scans).find((s) => s.name === p.name);
  if (scan && scannerPreviewKind(scan) === "brak") {
    Object.assign(p, { loading: false, message: "Podgląd jest dostępny dla plików PDF i JPEG. Pobierz plik, żeby go obejrzeć.", tone: "info" });
    scannerRedraw();
    return;
  }
  scannerRedraw();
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
  scannerRedraw();
}

function scannerGoToPage(page) {
  const p = scannerState.preview;
  const scan = scannerScans(scannerData.scans.data && scannerData.scans.data.scans).find((s) => s.name === p.name);
  p.page = scannerClampPage(page, scan ? scan.pages : null);
  scannerLoadPreview();
  scannerRedraw();
}

/* Podgląd strony jako wartość faktu panelu: obraz, stan wczytywania albo komunikat, a przy kilku stronach przyciski „Poprzednia” i „Następna”. */
function scannerPreviewNode(scan) {
  const p = scannerState.preview;
  const pages = scan && scan.pages ? scan.pages : 1;
  const body = p.loading ? h("p", { klasa: "loading", rola: "status", klucz: "skaner|podglad|ladowanie" }, h("span", { klasa: "loading-kolko" }), "Wczytuję podgląd…")
    : (p.url ? h("img", { klasa: "skaner-podglad-obraz", "data-scanner": "preview-image", klucz: "skaner|podglad|obraz|" + p.key, src: p.url, alt: "Podgląd strony " + p.page + " skanu " + p.name })
      : (p.message ? komunikat(p.tone, p.message) : null));
  return h("div", { klasa: "skaner-podglad-opakowanie", klucz: "skaner|podglad", "data-podglad": p.name },
    pages > 1 ? h("div", { klasa: "skaner-rzad skaner-strony", klucz: "skaner|panel|strony", rola: "group", "aria-label": "Strony skanu" },
      h("button", { type: "button", klasa: "button button-obrys button-maly", id: "skaner-poprzednia", "data-akcja": "preview-prev", "aria-disabled": p.page <= 1 ? "true" : null, onclick: () => { if (p.page > 1) scannerGoToPage(p.page - 1); } }, "Poprzednia strona"),
      h("span", { klasa: "skaner-numer-strony", "data-scanner": "page-number", rola: "status" }, "Strona " + p.page + " z " + pages),
      h("button", { type: "button", klasa: "button button-obrys button-maly", id: "skaner-nastepna", "data-akcja": "preview-next", "aria-disabled": p.page >= pages ? "true" : null, onclick: () => { if (p.page < pages) scannerGoToPage(p.page + 1); } }, "Następna strona")) : null,
    h("div", { klasa: "skaner-podglad", klucz: "skaner|panel|tresc", tabindex: "0", rola: "region", etykieta: "Podgląd strony skanu" }, body));
}

function scannerPanel() {
  const all = scannerScans(scannerData.scans.data && scannerData.scans.data.scans);
  const trash = scannerTrashView(scannerData.scans.data && scannerData.scans.data.trash);
  return detailPanel({
    key: "skany", items: all, getId: (scan) => scan.name,
    render: (scan) => ({
      title: scan.name, kicker: "Podgląd skanu",
      actions: [
        { id: "panel-download", label: "Pobierz", onclick: () => scannerDownload(scan.name) },
        { id: "panel-trash", label: "Do kosza", danger: true, onclick: () => { if (!(trash.known && !trash.available)) scannerRemove([scan]); else powiadom(trash.reason || "Kosz serwera jest niedostępny.", "info"); } },
      ],
      facts: [
        { id: "podglad", label: "Podgląd", value: scannerPreviewNode(scan) },
        { id: "data", label: "Data", value: scan.createdAt ? dataGodzina(scan.createdAt) : null }, { id: "rozmiar", label: "Rozmiar", value: scan.size === null ? null : bajty(scan.size) },
        { id: "strony", label: "Strony", value: scan.pages === null ? null : String(scan.pages) }, { id: "ustawienia", label: "Ustawienia", value: scannerSettingsText(scan) || null },
        { id: "sha", label: "SHA-256", value: scan.sha256, mono: true, copy: true },
      ],
      related: [],
    }),
  });
}

/* ---------- Magazyn skanów ---------- */
function scannerStorageSection() {
  const storage = scannerStorageView(scannerData.scans.data && scannerData.scans.data.usage);
  const trash = scannerTrashView(scannerData.scans.data && scannerData.scans.data.trash);
  if (!storage) return null;
  const items = [
    { id: "zajete", label: "Zajęte", value: bajty(storage.bytes) + (storage.quota ? " z " + bajty(storage.quota) : "") },
    { id: "skany", label: "Skany", value: String(storage.count) },
    { id: "retencja", label: "Retencja", value: storage.retentionDays ? ilosc(storage.retentionDays, "dzień", "dni", "dni") : null, hint: storage.retentionDays ? "Starsze skany usuwa usługa." : null },
    { id: "najstarszy", label: "Najstarszy skan", value: storage.oldestAt ? dataGodzina(storage.oldestAt) : "brak skanów" },
    { id: "wolne", label: "Wolne na dysku", value: storage.diskFree === null ? null : bajty(storage.diskFree) },
    { id: "katalog", label: "Katalog", value: storage.dir, mono: true, copy: storage.dir ? true : false },
  ];
  if (trash.known) items.push({ id: "kosz", label: "Kosz serwera", value: plakietka(trash.available ? "ok" : "uwaga", trash.available ? "Dostępny" : "Niedostępny", trash.reason || "Skany usunięte z listy trafiają do kosza serwera."),
    hint: trash.available ? "Usunięte skany można przywrócić z kosza serwera." : trash.reason });
  return section({ key: "skaner-magazyn", title: "Magazyn skanów", subtitle: "Limit miejsca (scan_quota_bytes) i retencja (scan_retention_days) z ustawień usługi.", collapsible: true, collapsed: false },
    storage.percent === null ? null : h("div", { klasa: "skaner-miernik", klucz: "skaner|miernik" },
      miernik({ wartosc: storage.percent, maks: 100, poziom: storage.tone === "krytyczne" ? "krytyczne" : (storage.tone === "uwaga" ? "uwaga" : "ok"), progi: [70, 90], gruby: true, etykieta: "Zajęte miejsce na skany: " + liczba(storage.percent, 1) + "%" }),
      h("span", { klasa: "skaner-miernik-wartosc" }, liczba(storage.percent, 1) + "%"),
      storage.tone === "ok" ? null : plakietka(storage.tone, storage.tone === "krytyczne" ? "Prawie pełny" : "Zapełnia się", "Gdy skany przekroczą limit, usługa usuwa najstarsze.")),
    factList({ key: "skaner-magazyn", label: "Magazyn skanów", items: items.filter((i) => i.value !== null && i.value !== undefined && i.value !== "") }));
}

/* ---------- Treść i widoki ---------- */
function scannerActions(running) {
  return {
    main: { id: "scan", label: "Skanuj", opis: running ? "Skanowanie już trwa. Poczekaj na jego koniec." : "Otwiera okno potwierdzenia skanu z ustawieniami z formularza.", disabled: running || !scannerCurrentCaps(), onclick: scannerSubmit },
    more: [
      { id: "reload-capabilities", label: "Odśwież możliwości", opis: "Odczytuje możliwości skanera od nowa.", onclick: () => scannerReloadResource(scannerData.caps) },
      { id: "open-trash", label: "Kosz serwera", href: adresObszaru(SCANNER_SERVER, "kosz"), opis: "Otwiera kosz serwera, z którego można przywrócić usunięte skany." },
    ],
  };
}

function scannerContent(t) {
  const connected = serviceConnected();
  const freshness = scannerFreshness(scannerData.scans);
  if (!connected) return { refresh: scannerReloadAll, freshness, tresc: [komunikat("info", "Skaner jest dostępny, gdy strona ma połączenie z usługą diagnostyki.")], actions: null, statystyki: null };
  scannerApplyPanel(t && t.parametry ? t.parametry.panel : null);
  scannerLoad();
  const running = !!scannerRunning();
  const list = [scannerListSection()];
  return {
    refresh: scannerReloadAll, freshness, statystyki: scannerStatistics(), actions: scannerActions(running),
    tresc: [h("div", { klasa: "skaner-tresc", klucz: "skaner|tresc" },
      scannerProgressSection(),
      h("div", { klasa: "skaner-gora", klucz: "skaner|gora" }, scannerFormSection(), scannerCapabilitiesSection()),
      detailLayout(list, scannerData.scans.data ? scannerPanel() : null),
      scannerStorageSection())],
  };
}

/* Strona „Skaner” (`#/skaner`). */
export function scannerView(t) {
  const content = scannerContent(t);
  const more = (content.actions ? content.actions.more : []).concat([{ id: "open-printer", label: "Karta drukarki", href: routeAddress("printer"), opis: "Otwiera kartę Drukarka: przegląd, drukowanie, skanowanie, ustawienia i kopie." }]);
  return Object.assign({ tytul: "Skaner", kicker: topicLabelOfState(t), h1: "Skaner", lead: "Skanowanie na drukarce biurowej oraz zeskanowane dokumenty." },
    content, { actions: content.actions ? { main: content.actions.main, more } : null });
}

/* Karta „Skanowanie” na stronie Drukarka: ta sama treść bez tytułu strony (tytuł, karty i okruszki daje szkielet Drukarki). */
export function scannerEmbedded(t) {
  const content = scannerContent(t);
  const more = (content.actions ? content.actions.more : []).concat([{ id: "open-scanner", label: "Strona Skaner", href: routeAddress("scanner"), opis: "Otwiera samodzielną stronę Skaner." }]);
  return Object.assign({}, content, { actions: content.actions ? { main: content.actions.main, more } : null });
}
