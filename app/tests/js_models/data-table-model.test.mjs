// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy modelu tabeli danych bez DOM: sortowanie, cykl nagłówka, zaznaczanie, ruch fokusu i wiersz rozwijany z adresu (etap B7).
// Testy modelu tabeli danych bez DOM: sortowanie, cykl nagłówka, zaznaczanie, ruch fokusu i wiersz rozwijany z adresu.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as t from "../../template/common/data-table-model.js";

const ROWS = [
  { id: "a", name: "Żółw", n: 10, empty: null }, { id: "b", name: "Ala", n: 2, empty: "x" }, { id: "c", name: "Zebra", n: 33, empty: "" }, { id: "d", name: "ala 2", n: 2, empty: "y" },
];
const NAME = { id: "name", value: (r) => r.name };
const NUM = { id: "n", value: (r) => r.n };
const EMPTY = { id: "empty", value: (r) => r.empty };

test("sortowanie tekstu po polsku z liczbami naturalnymi i bez rozróżniania wielkości liter", () => {
  assert.deepEqual(t.sortRows(ROWS, NAME, false).map((r) => r.id), ["b", "d", "c", "a"]);
  assert.deepEqual(t.sortRows(ROWS, NAME, true).map((r) => r.id), ["a", "c", "d", "b"]);
});

test("sortowanie liczb jest liczbowe i stabilne (równe wartości zostają w kolejności wejścia)", () => {
  assert.deepEqual(t.sortRows(ROWS, NUM, false).map((r) => r.id), ["b", "d", "a", "c"]);
  assert.deepEqual(t.sortRows(ROWS, NUM, true).map((r) => r.id), ["c", "a", "b", "d"]);
});

test("puste wartości zostają na końcu także przy sortowaniu malejącym; brak kolumny nie zmienia kolejności", () => {
  assert.deepEqual(t.sortRows(ROWS, EMPTY, false).map((r) => r.id), ["b", "d", "a", "c"]);
  assert.deepEqual(t.sortRows(ROWS, EMPTY, true).map((r) => r.id), ["d", "b", "a", "c"]);
  assert.deepEqual(t.sortRows(ROWS, null, false).map((r) => r.id), ["a", "b", "c", "d"]);
  assert.notEqual(t.sortRows(ROWS, null, false), ROWS);
});

test("cykl kliknięć nagłówka: rosnąco, malejąco, bez sortowania; inna kolumna zaczyna od rosnąco", () => {
  let s = t.nextSort({ key: null, descending: false }, "name");
  assert.deepEqual(s, { key: "name", descending: false });
  s = t.nextSort(s, "name");
  assert.deepEqual(s, { key: "name", descending: true });
  s = t.nextSort(s, "name");
  assert.deepEqual(s, { key: null, descending: false });
  assert.deepEqual(t.nextSort({ key: "name", descending: true }, "n"), { key: "n", descending: false });
  assert.deepEqual([t.ariaSortValue("name", { key: "name", descending: false }), t.ariaSortValue("name", { key: "name", descending: true }), t.ariaSortValue("n", { key: "name", descending: true })], ["ascending", "descending", "none"]);
});

test("zaznaczanie wierszy: pojedynczo, wszystkie widoczne, stan nagłówka i tylko wiersze nadal obecne", () => {
  let selected = t.toggleRowSelection(new Set(), "a");
  assert.equal(t.selectionState(selected, ROWS), "some");
  selected = t.toggleAllRows(selected, ROWS);
  assert.equal(t.selectionState(selected, ROWS), "all");
  selected = t.toggleAllRows(selected, ROWS);
  assert.equal(t.selectionState(selected, ROWS), "none");
  assert.equal(selected.size, 0);
  const some = t.toggleAllRows(new Set(["zniknal"]), ROWS.slice(0, 2));
  assert.deepEqual([...some].sort(), ["a", "b", "zniknal"]);
  assert.deepEqual(t.selectedRows(some, ROWS).map((r) => r.id), ["a", "b"]);
  assert.equal(t.selectionState(new Set(), []), "none");
});

test("ruch fokusu między wierszami: strzałki, j/k, Home i End; poza zakresem brak ruchu", () => {
  assert.equal(t.moveRowFocus(1, "ArrowDown", 4), 2);
  assert.equal(t.moveRowFocus(1, "j", 4), 2);
  assert.equal(t.moveRowFocus(1, "ArrowUp", 4), 0);
  assert.equal(t.moveRowFocus(1, "k", 4), 0);
  assert.equal(t.moveRowFocus(3, "ArrowDown", 4), -1);
  assert.equal(t.moveRowFocus(0, "ArrowUp", 4), -1);
  assert.equal(t.moveRowFocus(2, "Home", 4), 0);
  assert.equal(t.moveRowFocus(0, "End", 4), 3);
  assert.equal(t.moveRowFocus(0, "q", 4), -1);
  assert.equal(t.moveRowFocus(0, "End", 0), -1);
});

test("wiersz rozwijany z adresu: tylko istniejący wiersz", () => {
  assert.equal(t.expandedRowId(ROWS, "b"), "b");
  assert.equal(t.expandedRowId(ROWS, "nie-ma"), null);
  assert.equal(t.expandedRowId(ROWS, null), null);
});
