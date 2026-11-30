// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy podglądu zmian edycji pliku konfiguracji bez DOM: różnica wierszy, bloki zmian, wiersze „było → będzie” dla okna potwierdzenia.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/configuration-editing/config-edit-model.js";

test("podział na wiersze: znaki końca wiersza, końcowy newline i pusty tekst", () => {
  assert.deepEqual(m.editSplitLines("a\r\nb\n"), ["a", "b"]);
  assert.deepEqual(m.editSplitLines("a\n\nb"), ["a", "", "b"]);
  assert.deepEqual(m.editSplitLines(""), []);
  assert.deepEqual(m.editSplitLines(null), []);
});

test("brak zmian: ta sama treść (także z innym zakończeniem wiersza) nie daje bloków", () => {
  assert.deepEqual(m.editLineChanges("a\nb\n", "a\nb\n"), []);
  assert.deepEqual(m.editLineChanges("a\r\nb\r\n", "a\nb\n"), []);
  assert.equal(m.editSummaryText(m.editSummary("x", "x")), "Bez zmian względem odczytu.");
});

test("zmiana jednego wiersza w środku: jeden blok z numerami wierszy", () => {
  const blocks = m.editLineChanges("a\nb\nc\n", "a\nB\nc\n");
  assert.deepEqual(blocks, [{ oldStart: 2, newStart: 2, removed: ["b"], added: ["B"] }]);
});

test("dwa osobne miejsca dają dwa bloki, wspólne wiersze między nimi zostają", () => {
  const blocks = m.editLineChanges("1\n2\n3\n4\n5\n", "1\nX\n3\n4\nY\n");
  assert.equal(blocks.length, 2);
  assert.deepEqual([blocks[0].removed, blocks[0].added, blocks[1].removed, blocks[1].added], [["2"], ["X"], ["5"], ["Y"]]);
  assert.deepEqual(m.editSummary("1\n2\n3\n4\n5\n", "1\nX\n3\n4\nY\n"), { added: 2, removed: 2, blocks: 2 });
});

test("dopisanie na końcu i usunięcie z początku", () => {
  assert.deepEqual(m.editLineChanges("a\n", "a\nb\nc\n"), [{ oldStart: 2, newStart: 2, removed: [], added: ["b", "c"] }]);
  assert.deepEqual(m.editLineChanges("a\nb\n", "b\n"), [{ oldStart: 1, newStart: 1, removed: ["a"], added: [] }]);
});

test("nowy plik: cała treść to jeden blok dodanych wierszy", () => {
  assert.deepEqual(m.editLineChanges("", "x\ny\n"), [{ oldStart: 1, newStart: 1, removed: [], added: ["x", "y"] }]);
});

test("wiersze podglądu: etykiety, brak wierszy po stronie dodania lub usunięcia i przycinanie długiego tekstu", () => {
  const rows = m.editPreviewRows("a\nb\nc\nd\n", "a\nX\nY\nd\nE\n");
  assert.equal(rows.length, 2);
  assert.deepEqual([rows[0].label, rows[0].before, rows[0].after], ["Wiersze 2–3", "b\nc", "X\nY"]);
  assert.deepEqual([rows[1].label, rows[1].before, rows[1].after], ["Wiersz 5", "(brak wierszy)", "E"]);
  const removal = m.editPreviewRows("a\nb\nc\n", "a\nc\n");
  assert.deepEqual([removal[0].label, removal[0].before, removal[0].after], ["Usunięto wiersz 2", "b", "(brak wierszy)"]);
  const long = m.editPreviewRows("a\n", "a\n" + "z".repeat(600) + "\n");
  assert.ok(long[0].after.length <= m.EDIT_PREVIEW_MAX_TEXT + 1);
  assert.ok(long[0].after.endsWith("…"));
});

test("wiersze podglądu: najwyżej limit bloków i wiersz z liczbą pominiętych", () => {
  const before = Array.from({ length: 30 }, (_, i) => "w" + i).join("\n") + "\n";
  const after = Array.from({ length: 30 }, (_, i) => (i % 2 === 0 ? "zmiana" + i : "w" + i)).join("\n") + "\n";
  const rows = m.editPreviewRows(before, after, 3);
  assert.equal(rows.length, 4);
  assert.equal(rows[3].label, "Pozostałe zmiany");
  assert.equal(rows[3].after, "12 bloków");
});

test("duża różnica bez wspólnego środka nie rozkłada pamięci: jeden blok zastąpienia", () => {
  const a = Array.from({ length: 1500 }, (_, i) => "a" + i).join("\n");
  const b = Array.from({ length: 1500 }, (_, i) => "b" + i).join("\n");
  const blocks = m.editLineChanges(a, b);
  assert.equal(blocks.length, 1);
  assert.equal(blocks[0].removed.length, 1500);
  assert.equal(blocks[0].added.length, 1500);
});

test("opis zmian: liczba dodanych i usuniętych wierszy oraz miejsc", () => {
  assert.equal(m.editSummaryText({ added: 3, removed: 1, blocks: 1 }), "+3 −1 w 1 miejscu");
  assert.equal(m.editSummaryText({ added: 4, removed: 0, blocks: 2 }), "+4 −0 w 2 miejscach");
});
