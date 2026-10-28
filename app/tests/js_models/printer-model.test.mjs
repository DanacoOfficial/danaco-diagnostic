// Testy danych karty „Drukarka” bez DOM: poziomy materiałów i papieru, formaty, powody stanu, zlecenia, warianty, walidacja plików i pól, zmiany i historia.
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

test("walidacja pól: liczba z zakresem, opcje listy i przełącznika, długość, znaki sterujące, wymagane", () => {
  const visible = m.printerVisibleFields({ fields: FIELDS });
  const errors = m.printerFieldErrors(visible, { Copies: "0", Duplex: "tak", Tray: "tray-9", Note: "123456", Mode: "c" });
  assert.deepEqual(Object.keys(errors).sort(), ["Copies", "Duplex", "Mode", "Note", "Tray"]);
  assert.match(errors.Copies, /od 1 do 9999/);
  assert.deepEqual(m.printerFieldErrors(visible, { Copies: "3", Duplex: "", Tray: "tray-3", Note: "ab\ncd", Mode: "b" }), {});
  assert.match(m.printerFieldError({ name: "x", type: "text" }, "a\u0007b"), /niedozwolone/);
  assert.match(m.printerFieldError({ name: "x", type: "text" }, "a\nb"), /niedozwolone/);
  assert.match(m.printerFieldError({ name: "x", type: "text", required: true }, " "), /wymagane/);
  assert.match(m.printerFieldError({ name: "x", type: "number" }, "12a"), /liczbę/);
});

test("zmiany do zapisu: tylko pola zmienione, odznaczony checkbox jako null, opis wartości", () => {
  const visible = m.printerVisibleFields({ fields: FIELDS });
  assert.deepEqual(m.printerConfigChanges(visible, {}), {});
  assert.deepEqual(m.printerConfigChanges(visible, { Copies: "1", Duplex: "", Tray: "tray-3" }), { Duplex: null, Tray: "tray-3" });
  const checkbox = { name: "Auto", type: "checkbox", value: "", options: [{ value: "enabled" }] };
  assert.equal(m.printerCheckboxValue(checkbox), "enabled");
  assert.deepEqual(m.printerConfigChanges([checkbox], { Auto: "enabled" }), { Auto: "enabled" });
  assert.equal(m.printerFieldDisplay(visible[2], "tray-3"), "Podajnik 3");
  assert.equal(m.printerFieldDisplay(visible[1], null), "wyłączone");
  assert.equal(m.printerFieldInitial({ name: "b", type: "checkbox", value: true }), "on");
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

test("licznik zmian i linia pomocnicza pola", () => {
  assert.deepEqual([0, 1, 2, 4, 5, 12, 22].map(m.printerChangesText), ["Brak zmian", "1 zmiana", "2 zmiany", "4 zmiany", "5 zmian", "12 zmian", "22 zmiany"]);
  assert.equal(m.printerFieldHint({ name: "Copies", type: "number", min: 1, max: 9999 }), "Wartość od 1 do 9999.");
  assert.equal(m.printerFieldHint({ name: "Note", type: "text", maxlength: 40 }), "Najwyżej 40 znaków.");
  assert.equal(m.printerFieldHint({ name: "X", type: "text" }), null);
});
