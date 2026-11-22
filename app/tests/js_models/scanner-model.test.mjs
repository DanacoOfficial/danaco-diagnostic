// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy danych strony „Skaner” bez DOM: możliwości skanera, formularz skanu z walidacją według możliwości, przedziały wieku i tekst do szukania w liście skanów, magazyn i kroki postępu.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as m from "../../template/components/scanner/scanner-model.js";

// Odpowiedź /api/printer/scan/capabilities zapisana z kodu usługi na pliku XML z prawdziwego HP E87660 (sprawdza ją `test_printer_scan.py`).
const caps = m.scannerCapabilities(JSON.parse(readFileSync(new URL("../data/escl-scanner-capabilities-response.json", import.meta.url), "utf8")).capabilities);
const NOW = Date.parse("2026-10-21T10:00:00Z");

const scan = (name, extra) => Object.assign({ name, created_at: "2026-10-21T08:00:00Z", size: 1000, pages: 1, format: name.endsWith(".pdf") ? "application/pdf" : "image/jpeg", source: "platen", color_mode: "RGB24", resolution_dpi: 300,
  duplex: false, documents: 1, number: 1, job: name.slice(5, 20), actor: "danaco-official@10.77.0.2" }, extra || {});

test("możliwości: model, źródła, dwustronność, formaty i obszar w milimetrach", () => {
  assert.equal(caps.model, "HP Color LaserJet Flow E87660");
  assert.deepEqual(caps.sources, ["platen", "adf"]);
  assert.equal(caps.duplex, true);
  assert.equal(caps.feederCapacity, 250);
  assert.equal(m.scannerAreaMillimetres(caps.maxArea), "297 × 437 mm");
  const rows = Object.fromEntries(m.scannerCapabilityRows(caps));
  assert.equal(rows["Źródła"], "Szyba, Podajnik dokumentów");
  assert.equal(rows.Dwustronnie, "tak, z podajnika");
  assert.equal(rows["Pojemność podajnika"], "250 kartek");
  assert.equal(rows["Tryby koloru"], "Kolor, Odcienie szarości, Czarno-biały");
  assert.equal(rows.Formaty, "PDF, JPEG");
  assert.equal(rows["Rozdzielczości"], "75–600 dpi (6 wartości)");
  assert.equal(m.scannerCapabilities(null), null);
  assert.deepEqual(m.scannerCapabilityRows(null), []);
});

test("możliwości: skaner bez podajnika i z zakresem rozdzielczości", () => {
  const platenOnly = m.scannerCapabilities({ sources: ["platen"], duplex: false, color_modes: ["Grayscale8"], document_formats: ["image/jpeg"], resolutions_dpi: [],
    inputs: { platen: { color_modes: ["Grayscale8"], document_formats: ["image/jpeg"], resolutions_dpi: [], resolution_range: { min: 100, max: 600, step: 1 } } } });
  const form = m.scannerDefaultForm(platenOnly);
  assert.deepEqual(form, { source: "platen", color_mode: "Grayscale8", resolution_dpi: 300, document_format: "image/jpeg", duplex: false });
  assert.deepEqual(m.scannerChoices(platenOnly, form).resolutions, [100, 150, 200, 300, 400, 600]);
  assert.equal(m.scannerChoices(platenOnly, form).duplexAvailable, false);
  assert.deepEqual(m.scannerFormErrors(form, platenOnly), {});
});

test("formularz: domyślne ustawienia zgodne z usługą i wybory zależne od źródła", () => {
  const form = m.scannerDefaultForm(caps);
  assert.deepEqual(form, { source: "platen", color_mode: "RGB24", resolution_dpi: 300, document_format: "application/pdf", duplex: false });
  const choices = m.scannerChoices(caps, form);
  assert.deepEqual(choices.sources.map((s) => s.id), ["platen", "adf"]);
  assert.deepEqual(choices.formats.map((f) => f.label), ["PDF", "JPEG"], "TIFF nie jest na liście formatów strony");
  assert.deepEqual(choices.resolutions, [75, 150, 200, 300, 400, 600]);
  assert.equal(choices.duplexAvailable, false, "dwustronnie tylko z podajnika");
  assert.equal(m.scannerChoices(caps, Object.assign({}, form, { source: "adf" })).duplexAvailable, true);
});

test("formularz: zmiana źródła poprawia pola, które przestały być dozwolone", () => {
  const adf = m.scannerSettleForm({ source: "adf", duplex: true, color_mode: "RGB24", resolution_dpi: 300, document_format: "application/pdf" }, caps);
  assert.equal(adf.duplex, true);
  assert.equal(m.scannerSettleForm(Object.assign({}, adf, { source: "platen" }), caps).duplex, false, "szyba wyłącza dwustronność");
  assert.equal(m.scannerSettleForm({ source: "tray" }, caps).source, "platen");
  assert.equal(m.scannerSettleForm({ resolution_dpi: 310 }, caps).resolution_dpi, 300, "najbliższa dozwolona rozdzielczość");
  assert.equal(m.scannerSettleForm({ resolution_dpi: 5000 }, caps).resolution_dpi, 600);
  const limited = Object.assign({}, caps, { inputs: { platen: Object.assign({}, caps.inputs.platen, { color_modes: ["Grayscale8"], document_formats: ["image/jpeg"] }), adf: caps.inputs.adf } });
  const settled = m.scannerSettleForm({ source: "platen", color_mode: "RGB24", document_format: "application/pdf" }, limited);
  assert.deepEqual([settled.color_mode, settled.document_format], ["Grayscale8", "image/jpeg"]);
});

test("walidacja według możliwości: źródło, dwustronność, kolor, rozdzielczość, format i JPEG czarno-biały", () => {
  const ok = m.scannerDefaultForm(caps);
  assert.deepEqual(m.scannerFormErrors(ok, caps), {});
  assert.match(m.scannerFormErrors(Object.assign({}, ok, { source: "tray" }), caps).source, /nie ma takiego źródła/);
  assert.match(m.scannerFormErrors(Object.assign({}, ok, { duplex: true }), caps).duplex, /tylko z podajnika/);
  assert.match(m.scannerFormErrors(Object.assign({}, ok, { source: "adf", duplex: true }), Object.assign({}, caps, { duplex: false })).duplex, /nie skanuje dwustronnie/);
  assert.match(m.scannerFormErrors(Object.assign({}, ok, { color_mode: "CMYK" }), caps).color_mode, /nie obsługuje tego trybu koloru/);
  assert.equal(m.scannerFormErrors(Object.assign({}, ok, { resolution_dpi: 123 }), caps).resolution_dpi, "Dostępne rozdzielczości: 75, 150, 200, 300, 400, 600 dpi.");
  assert.ok(m.scannerFormErrors(Object.assign({}, ok, { resolution_dpi: "300" }), caps).resolution_dpi);
  assert.match(m.scannerFormErrors(Object.assign({}, ok, { document_format: "image/png" }), caps).document_format, /nie zapisuje tego formatu/);
  assert.match(m.scannerFormErrors(Object.assign({}, ok, { document_format: "image/jpeg", color_mode: "BlackAndWhite1" }), caps).document_format, /JPEG nie obsługuje trybu czarno-białego/);
  assert.deepEqual(m.scannerFormErrors(Object.assign({}, ok, { document_format: "application/pdf", color_mode: "BlackAndWhite1" }), caps), {});
});

test("cel akcji: tylko pola z kontraktu usługi", () => {
  assert.deepEqual(m.scannerTarget(Object.assign(m.scannerDefaultForm(caps), { source: "adf", duplex: true, extra: 1 })),
    { color_mode: "RGB24", resolution_dpi: 300, document_format: "application/pdf", source: "adf", duplex: true });
  assert.equal(m.scannerInputKey("adf", true), "adf_duplex");
  assert.equal(m.scannerInputKey("adf", false), "adf");
  assert.equal(m.scannerInputKey("platen", true), "platen");
});

test("stan skanera: etykieta, ton i podajnik", () => {
  assert.deepEqual(m.scannerStatusView({ state: "Idle", state_label: "Gotowy", adf_state: "ScannerAdfLoaded", adf_label: "Dokumenty w podajniku" }), { label: "Gotowy", tone: "ok", adf: { label: "Dokumenty w podajniku", tone: "neutralna" } });
  assert.equal(m.scannerStatusView({ state: "Down", state_label: "Niedostępny" }).tone, "krytyczne");
  assert.equal(m.scannerStatusView({ state: "Idle", state_label: "Gotowy", adf_state: "ScannerAdfJam", adf_label: "Zacięcie papieru w podajniku" }).adf.tone, "krytyczne");
  assert.deepEqual(m.scannerStatusView(null), { label: "Nieznany", tone: "neutralna", adf: null });
});

test("lista skanów: normalizacja pól i pominięcie wpisów bez nazwy", () => {
  const scans = m.scannerScans([scan("scan-20261021-080000-001.pdf", { pages: 3 }), { size: 5 }, null, "x", scan("scan-20261021-080000-002.jpg", { pages: null, size: "x" })]);
  assert.equal(scans.length, 2);
  assert.deepEqual([scans[0].pages, scans[0].size, scans[0].format], [3, 1000, "application/pdf"]);
  assert.deepEqual([scans[1].pages, scans[1].size], [null, null]);
  assert.deepEqual(m.scannerScans(null), []);
});

const SAMPLE = m.scannerScans([
  scan("scan-20261021-080000-001.pdf", { pages: 3, size: 300000 }),
  scan("scan-20261021-080000-002.jpg", { size: 5000, source: "adf", color_mode: "Grayscale8", created_at: "2026-10-21T08:00:05Z" }),
  scan("scan-20261015-120000-001.pdf", { size: 90000, created_at: "2026-10-15T12:00:00Z", pages: 12 }),
  scan("scan-20260901-090000-001.pdf", { size: 70000, created_at: "2026-09-01T09:00:00Z", pages: null, actor: "inny" }),
]);

test("wiek skanu: przedziały rozłączne dziś, ostatnie 7 dni i starsze; dzień „dziś” liczy się w strefie Warszawy", () => {
  assert.deepEqual(SAMPLE.map((s) => m.scannerAgeBucket(s, NOW)), ["dzis", "dzis", "tydzien", "starsze"]);
  assert.equal(m.scannerAgeBucket({ createdAt: null }, NOW), "starsze", "skan bez daty trafia do starszych");
  const lateEvening = m.scannerScans([scan("scan-20261021-215900-001.pdf", { created_at: "2026-10-21T21:59:00Z" })])[0];
  assert.equal(m.scannerAgeBucket(lateEvening, Date.parse("2026-10-21T22:30:00Z")), "tydzien", "po północy w Warszawie to już nowy dzień");
  assert.equal(m.scannerAgeBucket(lateEvening, Date.parse("2026-10-21T21:59:30Z")), "dzis");
  assert.deepEqual(m.SCANNER_AGE_BUCKETS.map((b) => b.value), ["dzis", "tydzien", "starsze"]);
});

test("tekst do szukania w skanach: nazwa, data, format, źródło, kolor i autor; opcje filtrów formatu i źródła", () => {
  const needle = (scanItem, text) => m.scannerSearchText(scanItem).toLowerCase().includes(text);
  assert.ok(needle(SAMPLE[2], "20261015"), "nazwa i data");
  assert.ok(needle(SAMPLE[3], "inny"), "autor skanu");
  assert.ok(needle(SAMPLE[1], "podajnik"), "etykieta źródła");
  assert.ok(needle(SAMPLE[1], "odcienie szarości"), "etykieta koloru");
  assert.ok(needle(SAMPLE[0], "pdf"));
  assert.equal(needle(SAMPLE[0], "nic"), false);
  assert.deepEqual(m.scannerFormatOptions().map((o) => o.value), ["pdf", "jpg", "tiff"]);
  assert.deepEqual(m.scannerSourceOptions(), [{ value: "platen", label: "Szyba" }, { value: "adf", label: "Podajnik dokumentów" }]);
  assert.equal(m.scannerSettingsText(SAMPLE[1]), "Odcienie szarości · 300 dpi · Podajnik dokumentów");
  assert.equal(m.scannerSettingsText({ color: null, dpi: null, source: null }), "");
});

test("podgląd: rodzaj z rozszerzenia, strony w zakresie i poprawna nazwa z adresu", () => {
  assert.equal(m.scannerPreviewKind({ name: "scan-20261021-080000-001.pdf" }), "pdf");
  assert.equal(m.scannerPreviewKind({ name: "scan-20261021-080000-001.jpg" }), "obraz");
  assert.equal(m.scannerPreviewKind({ name: "scan-20261021-080000-001.tiff" }), "brak");
  assert.equal(m.scannerPreviewKind(null), "brak");
  assert.deepEqual([m.scannerClampPage(0, 3), m.scannerClampPage(2, 3), m.scannerClampPage(9, 3), m.scannerClampPage(5, null), m.scannerClampPage("x", 3)], [1, 2, 3, 1, 1]);
  assert.equal(m.scannerValidName("scan-20261021-080000-001.pdf"), true);
  for (const zla of ["../scan-20261021-080000-001.pdf", "scan-20261021-080000-1.pdf", "x.pdf", null, "scan-20261021-080000-001.exe"]) assert.equal(m.scannerValidName(zla), false, String(zla));
});

test("magazyn: zajętość, ton ostrzeżenia i wartości brakujące", () => {
  const usage = { count: 4, bytes: 500, quota_bytes: 1000, retention_days: 90, oldest_at: "2026-09-01T09:00:00Z", disk_free_bytes: 123456, dir: "/dane/scans" };
  assert.deepEqual([m.scannerStorageView(usage).percent, m.scannerStorageView(usage).tone, m.scannerStorageView(usage).retentionDays], [50, "ok", 90]);
  assert.equal(m.scannerStorageView(Object.assign({}, usage, { bytes: 700 })).tone, "uwaga");
  assert.equal(m.scannerStorageView(Object.assign({}, usage, { bytes: 950 })).tone, "krytyczne");
  assert.equal(m.scannerStorageView(Object.assign({}, usage, { bytes: 5000 })).percent, 100, "zajętość nie przekracza 100%");
  assert.equal(m.scannerStorageView({ count: 0, bytes: 0 }).percent, null);
  assert.equal(m.scannerStorageView(null), null);
  assert.deepEqual(m.scannerTrashView({ available: false, reason: "Brak kosza." }), { known: true, available: false, reason: "Brak kosza." });
  assert.deepEqual(m.scannerTrashView(undefined), { known: false, available: false, reason: null });
});

test("postęp: przyjęcie zadania z odliczaniem do limitu 120 s", () => {
  const task = { id: "t1", state: "running" };
  const progress = { phase: "accepting", elapsed_s: 30, phase_elapsed_s: 30, accept_timeout_s: 120, job_timeout_s: 600, documents: 0, bytes: 0 };
  const view = m.scannerProgressView(progress, task, null, 7);
  assert.equal(view.state, "running");
  assert.deepEqual(view.steps.map((s) => [s.id, s.status]), [["preparing", "done"], ["accepting", "active"], ["downloading", "pending"], ["finishing", "pending"]]);
  assert.deepEqual([view.acceptElapsed, view.acceptLimit, view.elapsed, view.jobLimit], [37, 120, 37, 600]);
  assert.equal(m.scannerProgressView(Object.assign({}, progress, { phase_elapsed_s: 119 }), task, null, 30).acceptElapsed, 120, "odliczanie nie przekracza limitu");
});

test("postęp: pobieranie stron, koniec zadania i błąd na kroku, na którym zadanie stanęło", () => {
  const downloading = m.scannerProgressView({ phase: "downloading", elapsed_s: 50, phase_elapsed_s: 5, accept_timeout_s: 120, documents: 2, bytes: 4096 }, { state: "running" }, null, 0);
  assert.deepEqual([downloading.steps.map((s) => s.status), downloading.documents, downloading.bytes, downloading.acceptElapsed], [["done", "done", "active", "pending"], 2, 4096, null]);
  const done = m.scannerProgressView(null, { state: "succeeded" }, "finishing", 0);
  assert.deepEqual(done.steps.map((s) => s.status), ["done", "done", "done", "done"]);
  const failed = m.scannerProgressView(null, { state: "failed" }, "accepting", 0);
  assert.deepEqual([failed.state, failed.steps.map((s) => s.status)], ["failed", ["done", "error", "pending", "pending"]]);
  const noProgress = m.scannerProgressView(null, { state: "running" }, null, 0);
  assert.equal(noProgress.phase, "preparing", "zadanie bez postępu zaczyna od przygotowania");
  assert.equal(m.scannerProgressView(null, null, null, 0).state, "idle");
});

test("podsumowanie zadania: liczba dokumentów, ostrzeżenia, błąd usługi i przerwanie", () => {
  assert.deepEqual(m.scannerTaskSummary({ state: "succeeded", result: { count: 2, documents: [{ name: "a" }, { name: "b" }], warnings: [] } }),
    { tone: "ok", count: 2, names: ["a", "b"], warnings: [], text: "Zapisano dokumentów: 2." });
  assert.equal(m.scannerTaskSummary({ state: "succeeded", result: { count: 1, documents: [{ name: "a" }] } }).text, "Zapisano 1 dokument.");
  assert.equal(m.scannerTaskSummary({ state: "succeeded", result: { count: 1, documents: [], warnings: ["Limit."] } }).tone, "uwaga");
  assert.deepEqual(m.scannerTaskSummary({ state: "failed", error: { code: "printer_scan_busy", message: "Skaner jest zajęty." } }), { tone: "krytyczne", text: "Skaner jest zajęty.", interrupted: false });
  assert.equal(m.scannerTaskSummary({ state: "interrupted", error: { message: "Przerwał restart." } }).interrupted, true);
  assert.equal(m.scannerTaskSummary(null), null);
  assert.deepEqual(m.scannerCurrentTask({ id: "r" }, [{ id: "x" }]), { id: "r" });
  assert.deepEqual(m.scannerCurrentTask(null, [{ id: "x" }, { id: "y" }]), { id: "x" });
  assert.equal(m.scannerCurrentTask(null, []), null);
  assert.deepEqual([m.scannerDuration(7), m.scannerDuration(75), m.scannerDuration(-1), m.scannerDuration(NaN)], ["7 s", "1 min 15 s", null, null]);
});
