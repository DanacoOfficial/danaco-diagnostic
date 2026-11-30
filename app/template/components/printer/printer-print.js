// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { dataGodzina, liczba } from "../../common/formatting.js";
import { h, ikona } from "../../common/dom-tree.js";
import { serviceConnected } from "../../common/service-connection.js";
import { serverActionDetails } from "../../common/server-action.js";
import { dataTable } from "../data-table/data-table.js";
import { factList } from "../fact-list/fact-list.js";
import { filterList } from "../filter-list/filter-list.js";
import { komunikat } from "../message/message.js";
import { resourceView } from "../resource-state/resource-state.js";
import { section } from "../section/section.js";
import { PRINTER_UPLOAD_DIR } from "./printer-api.js";
import { printerConfirm, printerJobCancelContext, printerPrintContext } from "./printer-actions.js";
import { printerClient, printerData, printerEnsure, printerFreshness, printerHandleError, printerRedraw, printerReload } from "./printer-data.js";
import {
  PRINTER_FILE_TYPES,
  PRINTER_JOB_GROUPS,
  printerCancellableJobs,
  printerCopies,
  printerJobGroup,
  printerJobInfo,
  printerJobProgress,
  printerList,
  printerPresetGroups,
  printerPresetSummary,
  printerQueueJobs,
  printerServerPathError,
  printerUploadError,
} from "./printer-model.js";
import { printerBadge, printerFormField, printerUnavailable } from "./printer-ui.js";

/* ---------- Drukowanie: nowy wydruk (plik, wariant, kopie, „Sprawdź”, „Drukuj”), zlecenie w toku i lista zleceń z anulowaniem ----------
   Wydruk i anulowanie idą przez okno `confirm`; lista zleceń to `filter-list` + `data-table` (zaznaczanie, wiersz rozwijany, działania w „Więcej ▾”). */
const PRINTER_JOB_POLL_MS = 3000;
const PRINTER_JOB_MAX_CHECKS = 200;

const printerPrint = { fileId: "", fileVersion: 0, fileName: null, upload: null, uploadError: null, preset: "", copies: "1", attempted: false, validation: null, validating: false, job: null };

function printerUploadDirectory() {
  const data = printerData.presets.data;
  return data && typeof data === "object" && !Array.isArray(data) && typeof data.upload_dir === "string" && data.upload_dir.startsWith("/") ? data.upload_dir : PRINTER_UPLOAD_DIR;
}

async function printerUpload(file) {
  const p = printerPrint;
  p.validation = null;
  p.uploadError = printerUploadError(file);
  if (p.uploadError) { printerRedraw(); return; }
  p.upload = { name: file.name, percent: 0 };
  printerRedraw();
  const result = await printerClient.upload(file, printerUploadDirectory(), (percent) => { if (p.upload) { p.upload.percent = percent; printerRedraw(); } });
  p.upload = null;
  // Nowa ścieżka dostaje nowe pole (nowy klucz), bo uzgadnianie drzewa nie nadpisuje wartości wpisanych w pole.
  if (result.ok && result.data && typeof result.data.sciezka === "string") Object.assign(p, { fileId: result.data.sciezka, fileVersion: p.fileVersion + 1, fileName: file.name, uploadError: null });
  else {
    p.uploadError = result.ok ? "Usługa nie podała ścieżki wysłanego pliku." : result.error.text;
    if (!result.ok) printerHandleError(result.error);
  }
  printerRedraw();
}

function printerSelectedPreset() {
  for (const g of printerPresetGroups(printerData.presets.data)) for (const preset of g.presets) if (preset.id === printerPrint.preset) return preset;
  return null;
}

function printerPrintErrors() {
  const p = printerPrint;
  const errors = {};
  const pathError = printerServerPathError(p.fileId);
  if (pathError) errors.plik = pathError;
  if (!p.preset || !printerSelectedPreset()) errors.wariant = "Wybierz wariant wydruku.";
  const copies = printerCopies(p.copies);
  if (copies.error) errors.kopie = copies.error;
  return errors;
}

function printerFocusFirstError(errors) {
  const first = [["plik", "printer-sciezka"], ["wariant", "printer-wariant"], ["kopie", "printer-kopie"]].find(([name]) => errors[name]);
  const element = first ? document.getElementById(first[1]) : null;
  if (element) element.focus();
}

async function printerValidate() {
  const p = printerPrint;
  p.attempted = true;
  const errors = printerPrintErrors();
  if (Object.keys(errors).length) { printerRedraw(); printerFocusFirstError(errors); return; }
  p.validating = true;
  p.validation = null;
  printerRedraw();
  const result = await printerClient.validatePrint(p.fileId.trim(), p.preset, printerCopies(p.copies).value);
  p.validating = false;
  p.validation = result.ok
    ? { ok: result.data && result.data.ok !== false, warnings: printerList(result.data && result.data.warnings, "warnings").filter((w) => typeof w === "string" && w) }
    : { ok: false, error: result.error.text, warnings: [] };
  if (!result.ok) printerHandleError(result.error);
  printerRedraw();
}

/* Zlecenie po wysłaniu: stan odpytywany co 3 s do stanu końcowego (najwyżej 200 razy), potem kolejka od nowa. */
function printerStartJob(data) {
  const details = serverActionDetails(data);
  const jobId = details.job_id;
  if (jobId === undefined || jobId === null) return;
  printerPrint.job = { id: jobId, info: printerJobInfo(details), error: null, checks: 0, failures: 0, polling: false };
  printerPollJob();
  printerReload(printerData.queue);
  printerRedraw();
}

function printerPollJob() {
  const job = printerPrint.job;
  if (!job || job.polling || job.info.final || job.checks >= PRINTER_JOB_MAX_CHECKS || job.failures >= 5) return;
  job.polling = true;
  setTimeout(async () => {
    job.polling = false;
    if (printerPrint.job !== job || !serviceConnected()) return;
    const result = await printerClient.job(job.id);
    job.checks += 1;
    if (result.ok) Object.assign(job, { info: printerJobInfo(result.data), error: null });
    else {
      job.failures += 1;
      job.error = result.error.text;
      printerHandleError(result.error);
    }
    if (job.info.final) printerReload(printerData.queue);
    printerRedraw();
    printerPollJob();
  }, PRINTER_JOB_POLL_MS);
}

export function printerPrintSubmit() {
  const p = printerPrint;
  p.attempted = true;
  const errors = printerPrintErrors();
  if (Object.keys(errors).length) { printerRedraw(); printerFocusFirstError(errors); return; }
  printerConfirm(printerPrintContext(p, printerSelectedPreset(), printerCopies(p.copies).value, printerStartJob));
}

function printerPrintForm() {
  const p = printerPrint;
  const errors = p.attempted ? printerPrintErrors() : {};
  const groups = printerPresetGroups(printerData.presets.data);
  const preset = printerSelectedPreset();
  const accept = Object.keys(PRINTER_FILE_TYPES).map((ext) => "." + ext).concat(Array.from(new Set(Object.values(PRINTER_FILE_TYPES)))).join(",");
  return h("form", { klasa: "form printer-formularz", klucz: "printer|formularz", novalidate: true, "aria-label": "Zlecenie wydruku", "data-form": "wydruk", onsubmit: (e) => { e.preventDefault(); printerPrintSubmit(); } },
    printerFormField({ id: "printer-plik", key: "wyslij", label: "Plik z komputera", hint: "PDF, JPEG albo TIFF, najwyżej 50 MB. Plik trafi do katalogu druku na serwerze.",
      control: (described) => h("input", { type: "file", id: "printer-plik", klasa: "form-control", accept, "aria-describedby": described, disabled: p.upload ? true : null,
        onchange: (e) => { const file = e.target.files && e.target.files[0]; if (file) printerUpload(file); } }),
      error: p.uploadError }),
    p.upload ? h("p", { klasa: "loading", rola: "status", klucz: "printer|wysylanie", "data-stan": "wysylanie" }, h("span", { klasa: "loading-kolko" }), "Wysyłam " + p.upload.name + "… " + p.upload.percent + "%") : null,
    printerFormField({ id: "printer-sciezka", key: "sciezka", label: "Plik na serwerze", hint: p.fileName ? "Wysłano: " + p.fileName + "." : "Uzupełnia się po wysłaniu pliku; można też wpisać ścieżkę pliku wysłanego wcześniej.", error: errors.plik,
      control: (described) => h("input", { type: "text", id: "printer-sciezka", klasa: "form-control mono", klucz: "printer|sciezka|" + p.fileVersion, wartosc: p.fileId, autocomplete: "off", spellcheck: "false", "aria-invalid": errors.plik ? "true" : null,
        "aria-describedby": described, oninput: (e) => { p.fileId = e.target.value; p.validation = null; p.fileName = null; } }) }),
    printerFormField({ id: "printer-wariant", key: "wariant", label: "Wariant", error: errors.wariant,
      control: (described) => h("select", { id: "printer-wariant", klasa: "form-control", "aria-invalid": errors.wariant ? "true" : null, "aria-describedby": described,
        onchange: (e) => { p.preset = e.target.value; p.validation = null; printerRedraw(); } },
      h("option", { value: "", selected: p.preset ? null : true, klucz: "printer|wariant|brak" }, "Wybierz wariant"),
      groups.map((g) => h("optgroup", { label: g.name, klucz: "printer|grupa-wariantow|" + g.name },
        g.presets.map((x) => h("option", { value: x.id, selected: x.id === p.preset ? true : null, klucz: "printer|wariant|" + x.id }, x.label))))) }),
    printerFormField({ id: "printer-kopie", key: "kopie", label: "Liczba kopii", error: errors.kopie,
      control: (described) => h("input", { type: "text", id: "printer-kopie", klasa: "form-control", inputmode: "numeric", wartosc: p.copies, autocomplete: "off", "aria-invalid": errors.kopie ? "true" : null,
        "aria-describedby": described, oninput: (e) => { p.copies = e.target.value; p.validation = null; } }) }),
    preset ? factList({ key: "wariant-" + preset.id, label: "Ustawienia wariantu " + preset.label, items: printerPresetSummary(preset).map(([label, value]) => ({ id: label, label, value })) }) : null,
    h("div", { klasa: "printer-rzad printer-formularz-przyciski", klucz: "printer|formularz|przyciski" },
      h("button", { type: "button", klasa: "button button-obrys", klucz: "printer|sprawdz", "data-akcja": "print-validate", disabled: p.validating || p.upload ? true : null,
        opis: "Sprawdza w drukarce, czy przyjmie to zlecenie (Validate-Job). Niczego nie drukuje.", onclick: () => printerValidate() }, "Sprawdź"),
      h("button", { type: "submit", klasa: "button", klucz: "printer|drukuj", "data-akcja": "print-submit", disabled: p.upload ? true : null, opis: "Otwiera okno potwierdzenia wydruku." }, "Drukuj")));
}

function printerValidationBlock() {
  const p = printerPrint;
  if (p.validating) return h("p", { klasa: "loading", rola: "status", klucz: "printer|sprawdzanie", "data-stan": "sprawdzanie" }, h("span", { klasa: "loading-kolko" }), "Sprawdzam zlecenie w drukarce…");
  const v = p.validation;
  if (!v) return null;
  const list = (items, key) => h("ul", { klasa: "printer-lista" }, items.map((w, i) => h("li", { klucz: "printer|" + key + "|" + i }, w)));
  if (v.error || !v.ok) return h("div", { klucz: "printer|sprawdzenie|blad", "data-stan": "sprawdzenie-blad" }, komunikat("krytyczne", v.error || "Drukarka nie przyjmie tego zlecenia.", v.warnings.length ? list(v.warnings, "uwaga") : null));
  return h("div", { klucz: "printer|sprawdzenie|ok", "data-stan": "sprawdzenie-ok" },
    h("p", { klasa: "window-sukces", rola: "status" }, ikona("ok"), h("span", null, "Drukarka przyjmie to zlecenie.")),
    v.warnings.length ? komunikat("uwaga", "Uwagi drukarki:", list(v.warnings, "uwaga")) : null);
}

function printerJobSection() {
  const job = printerPrint.job;
  if (!job) return null;
  const info = job.info;
  return section({ key: "drukowanie-zlecenie", title: "Zlecenie nr " + job.id },
    factList({ key: "zlecenie", label: "Zlecenie nr " + job.id, items: [
      { id: "stan", label: "Stan", value: printerBadge(info.tone, info.text, "Stan zlecenia w drukarce: " + info.name + "."), hint: !info.final && !job.error ? "Odświeżam co 3 s." : null },
      { id: "strony", label: "Strony gotowe", value: info.impressions !== null ? liczba(info.impressions, 0) : null },
      { id: "powody", label: "Powody", value: info.reasons.length ? info.reasons.map((r) => r.text + " (" + r.raw + ")").join(", ") : null },
    ] }),
    job.error ? komunikat("uwaga", "Nie udało się odczytać stanu zlecenia: " + job.error) : null);
}

/* Lista zleceń: wszystkie zlecenia drukarki z filtrem grupy (bieżące, zakończone, nieudane); anulować można tylko bieżące. */
function printerCancel(jobs) {
  printerConfirm(printerJobCancelContext(jobs, () => { printerReload(printerData.queue); }));
}

function printerJobDetail(row) {
  return printerClient.job(row.number !== null ? row.number : row.id).then((result) => {
    if (!result.ok) throw Object.assign(new Error(result.error.text), { code: result.error.code });
    return result.data;
  });
}

function printerJobsTable(visible) {
  return dataTable({
    key: "zlecenia", label: "Zlecenia drukarki", rows: visible.map((j) => Object.assign({ id: j.id }, j)), select: true, defaultSort: "-nr", rowLabel: (row) => "Zlecenie " + row.id + " " + row.name,
    emptyText: "Brak zleceń.",
    columns: [
      { id: "nr", label: "Nr", priority: 1, sortable: true, numeric: true, value: (row) => row.number },
      { id: "plik", label: "Plik", priority: 1, main: true, sortable: true, value: (row) => row.name },
      { id: "stan", label: "Stan", priority: 1, sortable: true, value: (row) => row.state.text, render: (row) => printerBadge(row.state.tone, row.state.text) },
      { id: "strony", label: "Strony", priority: 2, numeric: true, value: (row) => printerJobProgress(row), render: (row) => printerJobProgress(row) },
      { id: "uzytkownik", label: "Użytkownik", priority: 3, sortable: true, value: (row) => row.user },
      { id: "kiedy", label: "Kiedy", priority: 2, sortable: true, value: (row) => row.createdAt, render: (row) => (row.createdAt ? dataGodzina(row.createdAt) : null) },
    ],
    bulk: (chosen) => {
      const active = printerCancellableJobs(chosen);
      return h("button", { type: "button", klasa: "button button-obrys button-maly", klucz: "zlecenia|anuluj-zaznaczone", "data-akcja": "jobs-cancel-selected", "aria-disabled": active.length ? null : "true",
        opis: active.length ? "Anuluje zaznaczone zlecenia, które jeszcze trwają, jednym oknem potwierdzenia." : "Wśród zaznaczonych nie ma bieżących zleceń; zakończonych nie da się anulować.",
        onclick: () => { if (active.length) printerCancel(active); } }, "Anuluj zaznaczone (" + active.length + ")");
    },
    actions: (row) => ({ more: row.active ? [{ id: "cancel-job", label: "Anuluj zlecenie", danger: true, onclick: () => printerCancel([row]), opis: "Anuluje to zlecenie w drukarce po potwierdzeniu." }] : [] }),
    expand: {
      what: "szczegóły zlecenia", height: 120, load: printerJobDetail,
      render: (row, data) => {
        const info = printerJobInfo(data);
        return factList({ key: "zlecenie-" + row.id, label: "Szczegóły zlecenia " + row.id, items: [
          { id: "stan", label: "Stan w drukarce", value: printerBadge(info.tone, info.text, "Stan zlecenia w drukarce: " + info.name + ".") },
          { id: "strony", label: "Strony gotowe", value: info.impressions !== null ? liczba(info.impressions, 0) : null },
          { id: "powody", label: "Powody", value: info.reasons.length ? info.reasons.map((r) => r.text + " (" + r.raw + ")").join(", ") : null },
          { id: "kopie", label: "Kopie", value: row.copies !== null ? String(row.copies) : null },
          { id: "zakonczono", label: "Zakończono", value: row.finishedAt ? dataGodzina(row.finishedAt) : null },
        ] });
      },
    },
  });
}

function printerJobsSection() {
  const resource = printerData.queue;
  return section({
    key: "drukowanie-zlecenia", reference: printerData.queue, title: "Zlecenia", subtitle: "Bieżące i ostatnie zlecenia drukarki; anulować można tylko bieżące.", resource,
    resourceOptions: { what: "listę zleceń", emptyWhat: "zleceń", height: 160 },
    render: (data) => {
      const queue = printerQueueJobs(data);
      if (queue.unavailable) return printerUnavailable("Lista zleceń nie jest jeszcze dostępna w usłudze diagnostyki.");
      return filterList({
        key: "zlecenia-lista", label: "Filtry zleceń", items: queue.jobs, step: 10, emptyText: "Brak zleceń.",
        text: (job) => job.name + " " + (job.user || "") + " " + job.id,
        dimensions: [{ id: "grupa", label: "Zlecenia", value: printerJobGroup, options: PRINTER_JOB_GROUPS }],
        render: (visible) => printerJobsTable(visible),
      });
    },
  });
}

function printerNewPrintSection() {
  printerEnsure(printerData.presets);
  return section({ key: "drukowanie-nowy", title: "Nowy wydruk", subtitle: "Kolor zawsze kolorowy. Wydruk wymaga potwierdzenia w oknie." },
    resourceView(printerData.presets, { key: "warianty", what: "warianty wydruku", emptyWhat: "wariantów wydruku", height: 160, render: () => [printerPrintForm(), printerValidationBlock()] }));
}

export function printerPrintReload() {
  printerReload(printerData.presets);
  printerReload(printerData.queue);
}

export function printerPrintView() {
  printerEnsure(printerData.queue);
  return {
    refresh: printerPrintReload, freshness: printerFreshness(printerData.queue),
    actions: { main: { id: "print", label: "Drukuj", ikona: null, opis: "Sprawdza formularz i otwiera okno potwierdzenia wydruku.", onclick: printerPrintSubmit } },
    tresc: [printerNewPrintSection(), printerJobSection(), printerJobsSection()],
  };
}
