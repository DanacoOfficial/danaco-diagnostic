// Testy logiki klocka data-table bez DOM (etap D): puste kolumny, grupowanie, najgorszy stan, stan grup w adresie, układ kolumny działań, kliknięcie wiersza, podpowiedź wartości technicznej.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as t from "../../szablon/komponenty/data-table/data-table-logic.js";

const node = (text, extra) => Object.assign({ textContent: text, querySelector: () => null, matches: () => false }, extra);

test("komórka pusta: brak wartości, „—”, spacje i pusta tablica; liczba 0 i tekst nie są puste", () => {
  for (const empty of [null, undefined, false, "", "  ", "—", "–", "-", [], [null, "—"], node("—"), node(" ")]) assert.equal(t.dataTableCellIsEmpty(empty), true, JSON.stringify(empty));
  for (const full of [0, "0", "a", ["—", "a"], node("tekst"), node("—", { querySelector: () => ({}) }), node("—", { matches: () => true }), {}]) assert.equal(t.dataTableCellIsEmpty(full), false, JSON.stringify(full));
});

test("kolumny puste we wszystkich wierszach są ukrywane; pierwsza, główna, keepEmpty i sortowana zostają", () => {
  const columns = [{ id: "name" }, { id: "check" }, { id: "main", main: true }, { id: "keep", keepEmpty: true }, { id: "sorted" }, { id: "full" }];
  const cells = [["a", "—", "—", "—", "—", "x"], ["b", "", null, "—", "—", "—"]];
  assert.deepEqual([...t.dataTableEmptyColumns(columns, cells, { sortKey: "sorted" })], ["check"]);
  assert.deepEqual([...t.dataTableEmptyColumns(columns, cells, {})].sort(), ["check", "sorted"]);
  assert.equal(t.dataTableEmptyColumns(columns, cells, { enabled: false }).size, 0);
  assert.equal(t.dataTableEmptyColumns(columns, [], {}).size, 0);
  assert.equal(t.dataTableEmptyColumns([{ id: "name" }, { id: "x" }], [["a", "—"], ["a", "1"]], {}).size, 0);
});

test("najgorszy stan grupy: krytyczny przed ostrzeżeniem, informacją, nieznanym i prawidłowym; aliasy polskie i angielskie", () => {
  assert.equal(t.dataTableWorstState(["ok", "warning", "info"]), "warning");
  assert.equal(t.dataTableWorstState(["ok", "error", "warning"]), "critical");
  assert.equal(t.dataTableWorstState(["krytyczne", "ok"]), "critical");
  assert.equal(t.dataTableWorstState(["uwaga", "ok"]), "warning");
  assert.equal(t.dataTableWorstState(["ok", "dziwny"]), "unknown");
  assert.equal(t.dataTableWorstState(["ok", "neutral"]), "ok");
  assert.equal(t.dataTableWorstState([null, undefined, ""]), null);
  assert.equal(t.dataTableWorstState([]), null);
});

const UNITS = ["danaco-praca-1.service", "danaco-praca-2.service", "danaco-aio.service", "danaco-praca-3.service", "danaco-lex.service"].map((id) => ({ id }));
const KEY = (row) => (/^danaco-praca-\d+\.service$/.test(row.id) ? "danaco-praca-*" : null);

test("grupowanie instancji funkcją klucza: grupa w miejscu pierwszego wystąpienia, wiersze bez klucza osobno", () => {
  const entries = t.dataTableGroupRows(UNITS, KEY);
  assert.deepEqual(entries.map((e) => e.type), ["group", "row", "row"]);
  assert.equal(entries[0].key, "danaco-praca-*");
  assert.deepEqual(entries[0].rows.map((r) => r.id), ["danaco-praca-1.service", "danaco-praca-2.service", "danaco-praca-3.service"]);
  assert.deepEqual(entries.slice(1).map((e) => e.row.id), ["danaco-aio.service", "danaco-lex.service"]);
});

test("grupa z jednym wierszem zostaje zwykłym wierszem, chyba że minSize to 1", () => {
  const rows = [{ id: "a" }, { id: "b" }, { id: "c" }];
  const key = (r) => (r.id === "c" ? "x" : "y");
  assert.deepEqual(t.dataTableGroupRows(rows, key).map((e) => e.type), ["group", "row"]);
  assert.deepEqual(t.dataTableGroupRows(rows, key, 1).map((e) => e.type), ["group", "group"]);
  assert.deepEqual(t.dataTableGroupRows([], key), []);
});

test("stan grup w adresie: kodowanie, przełączanie, wartości domyślne i grupa z rozwiniętym wierszem", () => {
  assert.deepEqual(t.dataTableParseOpenGroups("a,b%2Cc"), ["a", "b,c"]);
  assert.deepEqual(t.dataTableParseOpenGroups(undefined), []);
  assert.deepEqual(t.dataTableParseOpenGroups("%E0%A4%A"), ["%E0%A4%A"]);
  assert.equal(t.dataTableFormatOpenGroups(["a", "b,c"]), "a,b%2Cc");
  assert.equal(t.dataTableFormatOpenGroups([]), null);
  assert.deepEqual(t.dataTableToggleGroup(["a"], "b"), ["a", "b"]);
  assert.deepEqual(t.dataTableToggleGroup(["a", "b"], "a"), ["b"]);
  const entry = { type: "group", key: "g", rows: [{ id: "r1" }, { id: "r2" }] };
  assert.equal(t.dataTableGroupIsOpen(entry, [], null, false), false);
  assert.equal(t.dataTableGroupIsOpen(entry, ["g"], null, false), true);
  assert.equal(t.dataTableGroupIsOpen(entry, [], "r2", false), true);
  assert.equal(t.dataTableGroupIsOpen(entry, [], null, true), true);
  assert.equal(t.dataTableGroupIsOpen(entry, ["g"], null, true), false);
  assert.equal(t.dataTableGroupIsOpen(entry, ["g"], "r1", true), true);
});

test("wiersze widoczne pomijają zwinięte grupy; kolumna grupująca jest ukrywana tylko gdy każdy wpis jest grupą", () => {
  const entries = t.dataTableGroupRows(UNITS, KEY);
  assert.deepEqual(t.dataTableVisibleRows(entries, [], null, false).map((r) => r.id), ["danaco-aio.service", "danaco-lex.service"]);
  assert.equal(t.dataTableVisibleRows(entries, ["danaco-praca-*"], null, false).length, 5);
  assert.deepEqual(t.dataTableVisibleRows(entries, [], "danaco-praca-2.service", false).map((r) => r.id).slice(0, 3), ["danaco-praca-1.service", "danaco-praca-2.service", "danaco-praca-3.service"]);
  assert.equal(t.dataTableVisibleRows(entries, [], null, true).length, 5);
  assert.equal(t.dataTableGroupColumnHidden(entries, "area"), false);
  const all = t.dataTableGroupRows([{ id: "a" }, { id: "b" }, { id: "c" }], () => "g");
  assert.equal(t.dataTableGroupColumnHidden(all, "area"), true);
  assert.equal(t.dataTableGroupColumnHidden(all, null), false);
  assert.equal(t.dataTableGroupColumnHidden([], "area"), false);
});

test("układ kolumny działań: przycisk z napisem od 1600 px, poniżej jedno menu; opcja wymusza układ", () => {
  assert.equal(t.dataTableActionsLayout(1366), "menu");
  assert.equal(t.dataTableActionsLayout(1599), "menu");
  assert.equal(t.dataTableActionsLayout(1600), "button");
  assert.equal(t.dataTableActionsLayout(2560), "button");
  assert.equal(t.dataTableActionsLayout(400, "button"), "button");
  assert.equal(t.dataTableActionsLayout(2560, "menu"), "menu");
  assert.equal(t.dataTableActionsLayout(2560, "auto"), "button");
  assert.equal(t.DATA_TABLE_WIDE_MIN, 1600);
});

test("pozycje menu „⋯”: w układzie menu akcja główna jest pierwsza, w układzie przycisku menu ma tylko resztę", () => {
  const main = { id: "m", label: "Szczegóły" };
  const more = [{ id: "a", label: "A" }, null, { id: "b", label: "B" }];
  assert.deepEqual(t.dataTableMenuItems(main, more, "menu").map((i) => i.id), ["m", "a", "b"]);
  assert.deepEqual(t.dataTableMenuItems(main, more, "button").map((i) => i.id), ["a", "b"]);
  assert.deepEqual(t.dataTableMenuItems(null, more, "menu").map((i) => i.id), ["a", "b"]);
  assert.deepEqual(t.dataTableMenuItems(main, undefined, "menu").map((i) => i.id), ["m"]);
  assert.deepEqual(t.dataTableMenuItems(null, undefined, "menu"), []);
});

test("kliknięcie wiersza: akcja główna tylko poza kontrolkami, bez zaznaczonego tekstu i bez klawiszy zmieniających", () => {
  const target = (blocked) => ({ closest: (selector) => (blocked && selector.includes(blocked) ? {} : null) });
  assert.equal(t.dataTableRowClickRuns(target(null), "", {}), true);
  for (const blocked of ["button", "a,", "input", "[role='menuitem']", ".action-menu", ".data-table-cell-select", ".data-table-cell-actions", ".data-table-detail"]) assert.equal(t.dataTableRowClickRuns(target(blocked), "", {}), false, blocked);
  assert.equal(t.dataTableRowClickRuns(target(null), "zaznaczony", {}), false);
  for (const key of ["ctrlKey", "metaKey", "shiftKey", "altKey"]) assert.equal(t.dataTableRowClickRuns(target(null), "", { [key]: true }), false, key);
  assert.equal(t.dataTableRowClickRuns(null, "", {}), false);
  assert.equal(t.dataTableRowClickRuns({}, "", {}), false);
});

test("podpowiedź wartości technicznej: jawny tekst, tekst, liczba, tablica i węzeł", () => {
  assert.equal(t.dataTableCellTitle("abc", "pełna"), "pełna");
  assert.equal(t.dataTableCellTitle("2026-10-14-990814b4", null), "2026-10-14-990814b4");
  assert.equal(t.dataTableCellTitle(42, null), "42");
  assert.equal(t.dataTableCellTitle(["a", node(" b ")], null), "ab");
  assert.equal(t.dataTableCellTitle(node(" /srv/x "), null), "/srv/x");
  assert.equal(t.dataTableCellTitle(null, null), "");
});
