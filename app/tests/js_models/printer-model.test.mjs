// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy danych karty „Drukarka” bez DOM: poziomy materiałów i papieru, formaty, powody stanu, zlecenia, warianty, walidacja plików i pól, formularz, układ stron, kolejka, prognoza, oś czasu, kopie i bezpieczeństwo.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/printer/printer-model.js";

test("poziom materiału: próg z drukarki, domyślnie 15 %, wartości ujemne IPP jako nieznane", () => {
  assert.deepEqual(m.printerMarkerLevel({ level: 71, low_level: 15 }), { percent: 71, tone: "ok", text: "W normie", threshold: 15 });
  assert.equal(m.printerMarkerLevel({ level: 14, low_level: 15 }).tone, "uwaga");
  assert.equal(m.printerMarkerLevel({ level: 14 }).threshold, 15);
  assert.equal(m.printerMarkerLevel({ level: 0, low_level: 15 }).tone, "krytyczne");
  assert.deepEqual(m.printerMarkerLevel({ level: -3 }), { percent: null, tone: "neutralne", text: "Nieznany", threshold: 15 });
  assert.equal(m.printerMarkerLevel({ level: 140 }).percent, 100);
});

test("grupy materiałów: kolejność rodzajów, nieznany rodzaj w „Pozostałe”, pozycje bez nazwy pominięte", () => {
  const groups = m.printerMarkerGroups([{ name: "Bęben czarny", kind: "drum", level: 50 }, { name: "Toner czarny", kind: "toner", level: 70 }, { name: "Coś", kind: "waste", level: 10 }, { kind: "toner", level: 5 }]);
  assert.deepEqual(groups.map((g) => [g.kind, g.markers.length]), [["toner", 1], ["drum", 1], ["other", 1]]);
  assert.deepEqual(m.printerMarkerGroups(null), []);
});

test("formaty PWG: nazwa zwyczajowa i wymiary, formaty własne, nazwy bez wymiarów", () => {
  assert.equal(m.printerMediaLabel("iso_a4_210x297mm"), "A4 · 210 × 297 mm");
  assert.equal(m.printerMediaLabel("iso_c5_162x229mm"), "Koperta C5 · 162 × 229 mm");
  assert.equal(m.printerMediaLabel("na_number-10_4.125x9.5in"), "Koperta nr 10 · 4,125 × 9,5″");
  assert.equal(m.printerMediaLabel("custom_c4-niestandard_229x324mm"), "Format własny · 229 × 324 mm");
  assert.equal(m.printerMediaLabel("iso_a3"), "A3");
  assert.equal(m.printerMediaLabel(""), "Nieznany");
  assert.equal(m.printerMediaTypeLabel("envelope"), "Koperta");
  assert.equal(m.printerMediaTypeLabel("bond"), "bond");
});

test("podajniki: poniżej 10 % mało papieru, 0 % brak, brak wartości nieznany", () => {
  assert.equal(m.printerTrayLevel({ level_percent: 100 }).tone, "ok");
  assert.deepEqual(m.printerTrayLevel({ level_percent: 9 }), { percent: 9, tone: "uwaga", text: "Mało papieru" });
  assert.equal(m.printerTrayLevel({ level_percent: 0 }).text, "Brak papieru");
  assert.equal(m.printerTrayLevel({}).percent, null);
});

test("stan i powody stanu: „none” pomijane, przyrostek wyznacza wagę, nieznany powód zostaje surowy", () => {
  assert.deepEqual(m.printerStateLabel("idle"), { text: "Bezczynna", tone: "ok" });
  assert.equal(m.printerStateLabel("cos").text, "Nieznany");
  const reasons = m.printerActiveReasons(["none", "media-empty-error", "toner-low-warning", "nowy-powod"]);
  assert.deepEqual(reasons.map((r) => [r.text, r.tone]), [["Brak papieru", "krytyczne"], ["Mało tonera", "uwaga"], ["nowy-powod", "uwaga"]]);
});

test("zlecenie: nazwy pól z kontraktu i z IPP, stany liczbowe, stan końcowy", () => {
  assert.deepEqual(m.printerJobState("completed"), { name: "completed", text: "Wydrukowane", tone: "ok", final: true });
  assert.equal(m.printerJobState(5).name, "processing");
  assert.equal(m.printerJobState(5).final, false);
  const info = m.printerJobInfo({ "job-state": "processing-stopped", "job-state-reasons": ["job-incoming", "media-jam-error"], "job-impressions-completed": 3 });
  assert.equal(info.text, "Zatrzymane");
  assert.deepEqual(info.reasons.map((r) => r.text), ["Zacięcie papieru"]);
  assert.equal(info.impressions, 3);
  assert.equal(m.printerJobInfo({ state: "pending" }).final, false);
});

test("warianty: grupy w kolejności z usługi, lista w obiekcie, pozycje bez identyfikatora pominięte, opis atrybutów", () => {
  const presets = [{ id: "a4", label: "A4 jednostronnie", group: "A4" }, { id: "c5", label: "Koperta C5", group: "Koperty" }, { id: "a4-2", label: "A4 dwustronnie", group: "A4" }, { label: "zły" }];
  assert.deepEqual(m.printerPresetGroups(presets).map((g) => [g.name, g.presets.map((p) => p.id)]), [["A4", ["a4", "a4-2"]], ["Koperty", ["c5"]]]);
  assert.equal(m.printerPresetGroups({ presets, upload_dir: "/x" }).length, 2);
  const summary = m.printerPresetSummary({ attributes: { media: "iso_a4_210x297mm", sides: "two-sided-long-edge", "finishings-col": { "finishing-template": "staple" }, "media-source": "tray-3" } });
  assert.deepEqual(summary, [["Format", "A4 · 210 × 297 mm"], ["Strony", "Dwustronnie, długa krawędź"], ["Podajnik", "Podajnik 3"], ["Wykończenie", "zszywanie"], ["Kolor", "Kolorowy"]]);
});

test("plik do druku: typy PDF, JPEG, TIFF, limit 50 MB, pusty plik, ścieżka na serwerze", () => {
  assert.equal(m.printerUploadError({ name: "list.pdf", size: 1000 }), null);
  assert.equal(m.printerUploadError({ name: "skan.TIFF", size: 1000 }), null);
  assert.match(m.printerUploadError({ name: "list.docx", size: 1000 }), /PDF, JPEG i TIFF/);
  assert.match(m.printerUploadError({ name: "duzy.pdf", size: m.PRINTER_MAX_UPLOAD_BYTES + 1 }), /50 MB/);
  assert.match(m.printerUploadError({ name: "pusty.pdf", size: 0 }), /pusty/);
  assert.equal(m.printerServerPathError("/srv/druk/list.pdf"), null);
  assert.match(m.printerServerPathError("list.pdf"), /pełną ścieżką/);
  assert.match(m.printerServerPathError("/srv/../etc/passwd.pdf"), /pełną ścieżką/);
  assert.match(m.printerServerPathError("/srv/list.txt"), /PDF, JPEG i TIFF/);
  assert.match(m.printerServerPathError(" "), /Wybierz plik/);
});

test("liczba kopii: od 1 do 99, tylko cyfry", () => {
  assert.deepEqual(m.printerCopies("2"), { value: 2, error: null });
  assert.deepEqual(m.printerCopies(" 99 "), { value: 99, error: null });
  for (const zla of ["0", "100", "1.5", "-1", "", "dwa"]) assert.equal(m.printerCopies(zla).value, null, zla);
});

const FIELDS = [
  { name: "Copies", type: "number", value: "1", label: "Kopie", min: 1, max: 9999 },
  { name: "Duplex", type: "checkbox", value: "on", label: "Dwustronnie" },
  { name: "Tray", type: "select", value: "auto", label: "Podajnik", options: [{ value: "auto", label: "Automatycznie" }, { value: "tray-3", label: "Podajnik 3" }] },
  { name: "Note", type: "textarea", value: "", label: "Uwagi", maxlength: 5 },
  { name: "Mode", type: "radio", value: "a", options: [{ value: "a", label: "A" }, { value: "b", label: "B" }] },
  { name: "AdminPassword", type: "password", value: "****" }, { name: "UserPin", type: "text", value: "1" }, { name: "CSRFToken", type: "hidden", value: "x" },
];

test("pola formularza: pola haseł, PIN i ukryte nie są pokazywane", () => {
  assert.deepEqual(m.printerVisibleFields({ fields: FIELDS }).map((f) => f.name), ["Copies", "Duplex", "Tray", "Note", "Mode"]);
});

const fieldErrors = (fields, values) => Object.fromEntries(fields.map((f) => [f.name, m.printerFieldError(f, values[f.name])]).filter(([, error]) => error));

test("walidacja pól: liczba z zakresem, opcje listy i przełącznika, długość, znaki sterujące, wymagane", () => {
  const visible = m.printerVisibleFields({ fields: FIELDS });
  const errors = fieldErrors(visible, { Copies: "0", Duplex: "tak", Tray: "tray-9", Note: "123456", Mode: "c" });
  assert.deepEqual(Object.keys(errors).sort(), ["Copies", "Duplex", "Mode", "Note", "Tray"]);
  assert.match(errors.Copies, /od 1 do 9999/);
  assert.deepEqual(fieldErrors(visible, { Copies: "3", Duplex: "", Tray: "tray-3", Note: "ab\ncd", Mode: "b" }), {});
  assert.match(m.printerFieldError({ name: "x", type: "text" }, "a\u0007b"), /niedozwolone/);
  assert.match(m.printerFieldError({ name: "x", type: "text" }, "a\nb"), /niedozwolone/);
  assert.match(m.printerFieldError({ name: "x", type: "text", required: true }, " "), /wymagane/);
  assert.match(m.printerFieldError({ name: "x", type: "number" }, "12a"), /liczbę/);
});

test("formularz `form`: wartości początkowe, sekcje i zmiany do zapisu (odznaczony przełącznik to null, reszta tekst)", () => {
  const visible = m.printerVisibleFields({ fields: FIELDS });
  assert.deepEqual(m.printerFormValues(visible), { Copies: 1, Duplex: true, Tray: "auto", Note: "", Mode: "a" });
  assert.deepEqual(m.printerFormChanges(visible, {}), {});
  assert.deepEqual(m.printerFormChanges(visible, { Duplex: false, Tray: "tray-3", Copies: 2 }), { Duplex: null, Tray: "tray-3", Copies: "2" });
  const checkbox = { name: "Auto", type: "checkbox", value: "", options: [{ value: "enabled" }] };
  assert.equal(m.printerCheckboxValue(checkbox), "enabled");
  assert.deepEqual(m.printerFormChanges([checkbox], { Auto: true }), { Auto: "enabled" });
  assert.equal(m.printerFieldInitial({ name: "b", type: "checkbox", value: true }), "on");
  const sections = m.printerFormSections("/hp/device/DefaultPrintOptions/Index", visible, false);
  assert.deepEqual(sections.map((section) => [section.id, section.fields.map((f) => [f.id, f.type])]), [["general", [["Copies", "number"], ["Duplex", "switch"], ["Tray", "select"], ["Note", "textarea"]]], ["advanced", [["Mode", "select"]]]]);
  assert.equal(sections[0].title, "Ustawienia");
  assert.equal(sections[1].title, "Zaawansowane (pola techniczne)", "pole bez etykiety z urządzenia jest techniczne");
  assert.equal(sections[1].advanced, true);
  assert.deepEqual(sections[0].fields[0], Object.assign({ id: "Copies", label: "Kopie", type: "number", min: 1, max: 9999, hint: "Wartość od 1 do 9999.", required: false, readOnly: false, mono: undefined }, { validate: sections[0].fields[0].validate }));
  assert.match(sections[0].fields[0].validate(0), /od 1 do 9999/);
  assert.equal(sections[0].fields[0].validate(5), null);
  assert.equal(m.printerFormSections("/x", visible, true)[0].fields.every((f) => f.readOnly), true, "strona chroniona: wszystkie pola tylko do odczytu");
});

test("grupy stron, historia zmian, lista kontrolna i historia stanu: kształty z usługi są normalizowane", () => {
  const groups = m.printerConfigGroups({ groups: [{ id: "druk", label: "Druk", pages: ["/hp/device/DefaultPrintOptions/Index", { path: "/hp/device/Tcpip/Index", label: "TCP/IP", locked: true }] }, { id: "pusta", pages: [] }] });
  assert.deepEqual(groups, [{ id: "druk", label: "Druk", pages: [{ path: "/hp/device/DefaultPrintOptions/Index", label: "/hp/device/DefaultPrintOptions/Index", locked: false }, { path: "/hp/device/Tcpip/Index", label: "TCP/IP", locked: true }] }]);
  const entries = m.printerHistoryEntries([{ id: "e1", at: "2026-10-21T05:00:00Z", path: "/hp/x", before: { A: "1" }, after: { A: "2", B: "on" } }, { foo: 1 }]);
  assert.equal(entries.length, 1);
  assert.deepEqual(entries[0].changes, [{ name: "A", before: "1", after: "2" }, { name: "B", before: undefined, after: "on" }]);
  assert.equal(entries[0].reverted, false);
  const items = m.printerChecklistItems(["Konto hpbackup", { id: "pp", title: "Portproxy", commands: ["netsh interface portproxy show all"] }, { foo: 1 }]);
  assert.deepEqual(items.map((i) => [i.id, i.title, i.commands.length]), [["krok-0", "Konto hpbackup", 0], ["pp", "Portproxy", 1]]);
  const series = m.printerHistorySeries([{ ts: "2026-10-21T05:00:00Z", online: true, min_marker_level: 40 }, { ts: "2026-10-21T04:00:00Z", online: false, min_marker_level: 41 }, { ts: "zly" }]);
  assert.deepEqual(series, { times: ["2026-10-21T04:00:00Z", "2026-10-21T05:00:00Z"], levels: [null, 40], offline: [true, false] });
  assert.equal(m.printerBackupSource("scheduled"), "Automatyczna");
});

/* ---------- Układ formularza ustawień ---------- */
const polePolskie = (name, label, type = "text", extra = {}) => Object.assign({ name, label, type, value: "", options: [] }, extra);
const flagaEdycji = (name) => polePolskie(name, "Możliwość edytowania przez użytkownika", "checkbox", { value: "on", options: [{ value: "on", label: "x" }] });

test("układ formularza: pole „edytowalne przez użytkownika” łączy się z poprzednim polem, a gdy nazwa wskazuje pole — z nim", () => {
  const fields = [polePolskie("Subject", "Temat"), flagaEdycji("SubjectEditable"), polePolskie("Message", "Wiadomość", "textarea"), flagaEdycji("X1")];
  const pairs = m.printerPairFlags(fields);
  assert.equal(pairs.claimed.get("Subject").name, "SubjectEditable");
  assert.equal(pairs.claimed.get("Message").name, "X1");
  assert.equal(pairs.standalone.size, 0);
  assert.equal(m.printerPairFlags([flagaEdycji("Orphan")]).standalone.has("Orphan"), true);
  const byName = m.printerPairFlags([polePolskie("A", "Pole A"), polePolskie("B", "Pole B"), flagaEdycji("AEditable")]);
  assert.equal(byName.claimed.get("A").name, "AEditable");
});

test("układ formularza: sekcje Nadawca, Wiadomość, Plik skanu, pola techniczne osobno, kolejność zachowana", () => {
  const fields = [
    polePolskie("EnableScanToEmail", "Włącz skanowanie do wiadomości e-mail", "checkbox"), polePolskie("SmtpServerSelectAll", "SmtpServerSelectAll", "checkbox"),
    polePolskie("FromAddress", "Domyślny adres w polu Od"), polePolskie("Subject", "Temat"), flagaEdycji("SubjectEditable"), polePolskie("FileName", "Nazwa pliku"),
    polePolskie("Resolution", "Rozdzielczość", "select"), polePolskie("ProfileContractId", "Numer umowy"),
  ];
  const layout = m.printerFormLayout(fields);
  assert.deepEqual(layout.sections.map((s) => s.title), ["Ogólne", "Nadawca", "Wiadomość", "Plik skanu"]);
  assert.deepEqual(layout.technical.map((r) => r.field.name), ["SmtpServerSelectAll", "ProfileContractId"]);
  const message = layout.sections.find((s) => s.id === "message");
  assert.equal(message.rows[0].flag.name, "SubjectEditable");
  assert.equal(message.rows.length, 1);
});

test("układ formularza: strona bez rozpoznanych sekcji ma jedną sekcję „Ustawienia”", () => {
  const layout = m.printerFormLayout([polePolskie("Copies", "Liczba kopii", "number"), polePolskie("PaperSize", "Format papieru", "select")]);
  assert.deepEqual(layout.sections.map((s) => s.title), ["Ustawienia"]);
});

test("linia pomocnicza pola", () => {
  assert.equal(m.printerFieldHint({ name: "Copies", type: "number", min: 1, max: 9999 }), "Wartość od 1 do 9999.");
  assert.equal(m.printerFieldHint({ name: "Note", type: "text", maxlength: 40 }), "Najwyżej 40 znaków.");
  assert.equal(m.printerFieldHint({ name: "X", type: "text" }), null);
});

/* ---------- Karty, przegląd, kolejka, konfiguracja, kopie, bezpieczeństwo ---------- */
test("karty: sześć kart w kolejności z etykietami do trzech słów; Skanowanie z `?karta=`, reszta z segmentu adresu", () => {
  assert.deepEqual(m.PRINTER_CARDS.map((c) => c.label), ["Przegląd", "Drukowanie", "Skanowanie", "Konfiguracja", "Kopie", "Bezpieczeństwo"]);
  assert.ok(m.PRINTER_CARDS.every((c) => c.label.split(/\s+/).length <= 3));
  assert.deepEqual(m.PRINTER_CARDS.map((c) => c.id), ["stan", "drukowanie", "skanowanie", "konfiguracja", "kopie", "haslo"], "identyfikatory to segmenty adresów, które się nie zmieniają");
  assert.equal(m.printerActiveCard({ karta: "kopie", parametry: {} }), "kopie");
  assert.equal(m.printerActiveCard({ karta: "stan", parametry: { karta: "skanowanie" } }), "skanowanie");
  assert.equal(m.printerActiveCard({ karta: "kopie", parametry: { karta: "skanowanie" } }), "kopie", "`?karta=` działa tylko na adresie głównym");
  assert.equal(m.printerActiveCard({ karta: "nie-ma", parametry: {} }), "stan");
  assert.equal(m.printerActiveCard(null), "stan");
  assert.equal(m.printerCardLabel("haslo"), "Bezpieczeństwo");
  assert.equal(m.printerCardLabel("stan"), "Przegląd");
});

test("czas pracy, dane urządzenia i liczniki: brak wartości to null, dodatkowe liczniki tylko gdy usługa je podała", () => {
  assert.deepEqual([m.printerUptime(59), m.printerUptime(3 * 3600 + 5 * 60), m.printerUptime(12 * 86400 + 4 * 3600 + 30), m.printerUptime(null), m.printerUptime(-5)], ["1 min", "3 godz. 05 min", "12 d 4 godz.", null, null]);
  const device = m.printerDeviceInfo({ printer: { name: "HPE87660", model: "HP Color LaserJet Flow E87660", firmware: "5.4.0.1", uptime_s: 90000 } });
  assert.deepEqual([device.model, device.firmware, device.uptime], ["HP Color LaserJet Flow E87660", "5.4.0.1", "1 d 1 godz."]);
  assert.deepEqual(m.printerDeviceInfo({}), { name: null, model: null, firmware: null, uptime: null, uptimeSeconds: null });
  assert.deepEqual(m.printerCounterRows({ counters: { pages_total: 48213 } }).map((r) => [r.key, r.value]), [["pages_total", 48213]]);
  assert.deepEqual(m.printerCounterRows({ counters: { pages_total: null, pages_color: 100, scans_total: 7, nieznany: 1 } }).map((r) => r.key), ["pages_total", "pages_color", "scans_total"]);
  assert.deepEqual(m.printerCounterRows(null).map((r) => r.key), ["pages_total"]);
});

test("prognoza materiałów: regresja z historii doby, za mało odczytów, stały poziom, pusty materiał", () => {
  const markers = [{ name: "Toner czarny", level: 71 }, { name: "Toner cyjan", level: 12 }, { name: "Rolki", level: -2 }];
  const sample = (hourAgo, level, online = true) => ({ ts: new Date(Date.UTC(2026, 9, 21, 12) - hourAgo * 3600000).toISOString(), online, state: "idle", min_marker_level: level });
  const falling = Array.from({ length: 24 }, (_, i) => sample(23 - i, 20 - i * 0.25));
  const forecast = m.printerSupplyForecast(markers, falling);
  assert.equal(forecast.state, "declining");
  assert.deepEqual([forecast.lowest.name, forecast.lowest.level], ["Toner cyjan", 12]);
  assert.ok(Math.abs(forecast.perDay - 6) < 0.01, String(forecast.perDay));
  assert.ok(Math.abs(forecast.days - 2) < 0.01, String(forecast.days));
  assert.match(m.printerForecastText(forecast).text, /Toner cyjan \(12%\) skończy się za ok\. 2 dni/);
  assert.equal(m.printerForecastText(forecast).tone, "krytyczne");
  assert.equal(m.printerSupplyForecast(markers, falling.slice(0, 4)).state, "insufficient");
  assert.equal(m.printerSupplyForecast(markers, Array.from({ length: 24 }, (_, i) => sample(23 - i, 40))).state, "stable");
  assert.equal(m.printerSupplyForecast(markers, falling.map((s) => Object.assign({}, s, { online: false }))).state, "insufficient", "odczyty bez odpowiedzi nie liczą się");
  assert.equal(m.printerSupplyForecast([{ name: "x", level: 0 }], falling).state, "empty");
  assert.equal(m.printerSupplyForecast([{ name: "x", level: -1 }], falling).state, "unknown");
  assert.equal(m.printerForecastText({ state: "declining", lowest: { name: "A", level: 30 }, days: 0.5, perDay: 60 }).text, "A (30%) skończy się za mniej niż doba.");
});

test("alarmy i grupy materiałów: najpoważniejsze pierwsze, grupy z problemem przed grupami w normie", () => {
  const rows = m.printerAlertRows({ alerts: [{ id: "a", severity: "warning", message: "Toner cyjan poniżej 15%." }], state_reasons: ["none", "media-jam-error", "toner-low-warning"] });
  assert.deepEqual(rows.map((r) => [r.tone, r.text]), [["krytyczne", "media-jam-error"], ["uwaga", "Toner cyjan poniżej 15%."], ["uwaga", "toner-low-warning"]]);
  assert.deepEqual(m.printerAlertRows({}), []);
  const groups = m.printerMarkerGroupsByUrgency([{ name: "Bęben", kind: "drum", level: 80 }, { name: "Rolki", kind: "rollers", level: -2 }, { name: "Toner", kind: "toner", level: 10 }, { name: "Pas", kind: "belt", level: 0 }]);
  assert.deepEqual(groups.map((g) => g.kind), ["belt", "toner", "drum", "rollers"], "pusty przed niskim, poziom nieznany nie jest problemem");
});

test("kolejka zleceń: normalizacja, grupy, postęp i zlecenia do anulowania", () => {
  const queue = m.printerQueueJobs({ jobs: [
    { id: 101, name: "umowa.pdf", user: "jan", state: "processing", pages_done: 3, pages_total: 8, created_at: "2026-10-21T08:00:00Z" },
    { id: 100, file: "raport.pdf", state: 9, pages_done: 4, pages_total: 4, finished_at: "2026-10-21T07:00:00Z" },
    { id: 99, name: "x.pdf", state: "aborted" }, { foo: 1 },
  ] });
  assert.equal(queue.unavailable, false);
  assert.deepEqual(queue.jobs.map((j) => [j.id, j.name, j.active, m.printerJobGroup(j), m.printerJobProgress(j)]), [["101", "umowa.pdf", true, "active", "3/8"], ["100", "raport.pdf", false, "done", "4/4"], ["99", "x.pdf", false, "failed", null]]);
  assert.deepEqual(m.printerCancellableJobs(queue.jobs).map((j) => j.id), ["101"]);
  assert.deepEqual(m.PRINTER_JOB_GROUPS.map((g) => g.value), ["active", "done", "failed"]);
  assert.deepEqual(m.printerQueueJobs({ unavailable: true }), { unavailable: true, jobs: [] });
  assert.deepEqual(m.printerQueueJobs(null).jobs, []);
});

test("mapa pól znanych stron: strona skanowania do e-mail ma układ z mapy, pola spoza mapy trafiają do „Zaawansowane”", () => {
  const f = (name, label, type = "text") => ({ name, label, type, value: "", options: [] });
  const flag = (name) => ({ name, label: "Możliwość edytowania przez użytkownika", type: "checkbox", value: "on", options: [{ value: "on", label: "x" }] });
  const fields = [f("EnableScanToEmail", "Włącz skanowanie do wiadomości e-mail", "checkbox"), f("SmtpServerSelectAll", "SmtpServerSelectAll", "checkbox"), f("FromAddress", "Adres"), f("Subject", "Temat"), flag("SubjectEditable"), f("Nowe", "Nowe pole")];
  const layout = m.printerPageLayout("/hp/device/BasicSend/Index", fields);
  assert.equal(layout.mapped, true);
  assert.deepEqual(layout.sections.map((s) => [s.id, s.rows.map((r) => r.field.name)]), [["general", ["EnableScanToEmail"]], ["sender", ["FromAddress"]], ["message", ["Subject"]]]);
  assert.equal(layout.sections[2].rows[0].flag.name, "SubjectEditable");
  assert.deepEqual(layout.technical.map((r) => r.field.name), ["SmtpServerSelectAll", "Nowe"]);
  assert.equal(m.printerPageLayout("/hp/device/Inna/Index", fields).mapped, false, "strona spoza mapy: układ z heurystyki");
  const sections = m.printerFormSections("/hp/device/BasicSend/Index", fields, false);
  assert.deepEqual(sections.find((s) => s.id === "message").fields.map((x) => [x.id, x.type, x.label]), [["Subject", "text", "Temat"], ["SubjectEditable", "switch", "Temat: edycja przez użytkownika"]]);
});

test("szukanie stron i pól: indeks z grup, mapy i odczytanych stron; pola zawężane tylko gdy coś pasuje", () => {
  const groups = [{ id: "skan", label: "Skanowanie", pages: [{ path: "/hp/device/BasicSend/Index", label: "Skanowanie do e-mail" }, { path: "/hp/device/Usb/Index", label: "Skanowanie na USB", locked: true }] }];
  const index = m.printerPageIndex(groups, { "/hp/device/Usb/Index": [{ name: "UsbFormat", label: "Format pliku USB", type: "text" }] });
  assert.deepEqual(index.map((p) => [p.path, p.locked, p.group]), [["/hp/device/BasicSend/Index", false, "skan"], ["/hp/device/Usb/Index", true, "skan"]]);
  assert.match(index[0].text, /Subject/, "pola znane z mapy");
  assert.match(index[1].text, /Format pliku USB/, "pola odczytane w tej sesji");
  const fields = [{ name: "Subject", label: "Temat", type: "text" }, { name: "Message", label: "Wiadomość", type: "text" }];
  assert.deepEqual(m.printerFilterFields(fields, "temat"), { fields: [fields[0]], filtered: true, matched: 1 });
  assert.deepEqual(m.printerFilterFields(fields, "message").fields.map((x) => x.name), ["Message"], "szukanie po nazwie pola");
  assert.deepEqual(m.printerFilterFields(fields, "skanowanie do"), { fields, filtered: false, matched: 0 }, "szukana nazwa strony nie ukrywa pól");
  assert.deepEqual(m.printerFilterFields(fields, ""), { fields, filtered: false, matched: 2 });
});

test("oś czasu zmian: najnowsze pierwsze, opis liczby pól, nazwa strony", () => {
  const labels = new Map([["/hp/x", "Opcje druku"]]);
  const rows = m.printerTimelineRows([
    { id: "h-1", at: "2026-10-20T05:40:00Z", actor: "jan", path: "/hp/x", before: { A: "1" }, after: { A: "2" } },
    { id: "h-2", at: "2026-10-21T05:40:00Z", path: "/hp/y", before: { A: "1", B: "2", C: "3" }, after: { A: "2", B: "3", C: "4" }, reverted: true },
  ], labels);
  assert.deepEqual(rows.map((r) => [r.id, r.summary, r.pageLabel, r.reverted]), [["h-2", "3 pola", "/hp/y", true], ["h-1", "1 pole", "Opcje druku", false]]);
  assert.equal(m.printerTimelineRows([{ id: "x", at: "2026-10-21T05:40:00Z", before: Object.fromEntries("abcde".split("").map((k) => [k, 1])), after: {} }])[0].summary, "5 pól");
});

test("kopie: sortowanie od najnowszej, zgodność z bieżącą konfiguracją, harmonogram i porównanie", () => {
  const backups = m.printerBackups([
    { id: "a", name: "stara", created_at: "2026-10-14T03:00:00Z", size: 10, source: "scheduled", matches_current: false },
    { id: "b", name: "nowa", created_at: "2026-10-21T05:25:44Z", size: 20, sha256: "ab", source: "manual", matches_current: true }, { name: "bez id" },
  ]);
  assert.deepEqual(backups.map((b) => [b.id, b.matchesCurrent, b.source]), [["b", true, "manual"], ["a", false, "scheduled"]]);
  const info = m.printerScheduleInfo({ enabled: true, interval: "tydzień", next_at: "2026-10-28T03:00:00Z" }, backups);
  assert.deepEqual([info.available, info.enabled, info.interval, info.lastScheduled.id, info.lastManual.id], [true, true, "tydzień", "a", "b"]);
  const missing = m.printerScheduleInfo({ unavailable: true }, backups);
  assert.deepEqual([missing.available, missing.enabled, missing.lastScheduled.id], [false, null, "a"]);
  const compare = m.printerBackupCompare({ a: { id: "a" }, b: { id: "b" }, changes: [{ page: "/hp/x", field: "Copies", a: "1", b: null }] });
  assert.deepEqual(compare.changes, [{ page: "/hp/x", field: "Copies", a: "1", b: "puste" }]);
  assert.equal(compare.identical, false);
  assert.equal(m.printerBackupCompare({ a: {}, b: {}, changes: [] }).identical, true);
  assert.equal(m.printerBackupCompare(null), null);
});

test("bezpieczeństwo: strony chronione z grup i lista protokołów połączenia", () => {
  const groups = [{ id: "siec", label: "Sieć", pages: [{ path: "/hp/device/Tcpip/Index", label: "TCP/IP", locked: true }, { path: "/hp/device/Dns/Index", label: "DNS" }] }, { id: "druk", label: "Druk", pages: [{ path: "/hp/x", label: "Opcje" }] }];
  assert.deepEqual(m.printerLockedPages(groups), [{ path: "/hp/device/Tcpip/Index", label: "TCP/IP", group: "Sieć" }]);
  assert.deepEqual(m.PRINTER_PROTOCOLS.map((p) => [p.name, p.port]), [["IPP", "631"], ["EWS (HTTP)", "8080"], ["eSCL (HTTP)", "80"], ["SFTP", "22"]]);
});
