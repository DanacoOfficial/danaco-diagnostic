// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy opisu okna potwierdzenia bez DOM: normalizacja, ryzyko, odpowiedź o cofnięciu, podgląd „było → będzie” i opis toastu „Cofnij” (etap B2).
// Testy opisu okna potwierdzenia bez DOM: normalizacja, ryzyko, odpowiedź o cofnięciu, podgląd „było → będzie” i opis toastu „Cofnij”.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as c from "../../template/common/confirm-model.js";

test("okno wymaga czasownika, a tytuł domyślnie składa się z czasownika i celu", () => {
  assert.throws(() => c.normalizeConfirm({ title: "Bez przycisku" }), /czasownika/);
  assert.throws(() => c.normalizeConfirm(null), /czasownika/);
  assert.equal(c.normalizeConfirm({ verb: "Usuń", target: "danaco-test" }).title, "Usuń: danaco-test");
  assert.equal(c.normalizeConfirm({ verb: "Usuń", title: "Usunąć serwer?" }).title, "Usunąć serwer?");
  assert.equal(c.normalizeConfirm({ verb: "Zastosuj" }).title, "Zastosuj");
  assert.equal(c.normalizeConfirm({ verb: "Usuń" }).cancelLabel, "Anuluj");
});

test("ryzyko: nieznany poziom to „średnie”, wysokie ryzyko daje czerwony przycisk, a danger wymusza go przy niższym", () => {
  assert.equal(c.normalizeConfirm({ verb: "x" }).risk.level, "srednie");
  assert.equal(c.normalizeConfirm({ verb: "x", risk: { level: "nie-ma" } }).risk.level, "srednie");
  assert.equal(c.normalizeConfirm({ verb: "x", risk: { level: "niskie" } }).danger, false);
  assert.equal(c.normalizeConfirm({ verb: "x", risk: { level: "wysokie", reason: "Usługa krytyczna" } }).danger, true);
  assert.equal(c.normalizeConfirm({ verb: "x", risk: { level: "niskie" }, danger: true }).danger, true);
  assert.equal(c.normalizeConfirm({ verb: "x", risk: { level: "niskie", reason: "  Tylko odczyt.  " } }).risk.reason, "Tylko odczyt.");
});

test("czy da się cofnąć: tak, częściowo, nie (domyślnie nie) z własną albo domyślną uwagą", () => {
  assert.deepEqual(c.normalizeConfirm({ verb: "x" }).reversible, { value: "no", label: "Nie", note: "Tej zmiany nie da się cofnąć." });
  const yes = c.normalizeConfirm({ verb: "x", reversible: { value: "yes" } }).reversible;
  assert.deepEqual([yes.value, yes.label, yes.note], ["yes", "Tak", "Zmianę można cofnąć."]);
  const partly = c.normalizeConfirm({ verb: "x", reversible: { value: "partly", note: "Dane zostają." } }).reversible;
  assert.deepEqual([partly.label, partly.note], ["Częściowo", "Dane zostają."]);
  assert.equal(c.normalizeConfirm({ verb: "x", reversible: { value: "kiedyś" } }).reversible.value, "no");
});

test("podgląd „było → będzie”: tylko pola, które się różnią, z czytelnymi wartościami", () => {
  const fields = [{ id: "temat", label: "Temat" }, { id: "edycja", label: "Możliwość edytowania" }, { id: "adres", label: "Adres" }, { id: "kopie", label: "Kopie" }];
  const rows = c.changeRows(fields, { temat: "Skan z drukarki HP", edycja: true, adres: "a@b.pl", kopie: [] }, { temat: "Nowy temat", edycja: false, adres: "a@b.pl", kopie: ["x", "y"] });
  assert.deepEqual(rows.map((r) => [r.id, r.before, r.after]), [["temat", "Skan z drukarki HP", "Nowy temat"], ["edycja", "włączone", "wyłączone"], ["kopie", "(puste)", "x, y"]]);
  assert.equal(c.describeChange(rows[0]), "Temat: było Skan z drukarki HP, będzie Nowy temat");
  assert.deepEqual(c.changeRows(fields, { temat: "a" }, { temat: "a" }), []);
  assert.equal(c.changeRows([{ id: "p", label: "P" }], {}, { p: "x" })[0].before, "(puste)");
  assert.equal(c.previewValue(0), "0");
});

test("opis okna filtruje wiersze bez zmiany i fakty bez wartości", () => {
  const spec = c.normalizeConfirm({ verb: "Zastosuj", preview: [{ label: "A", before: "1", after: "2" }, { label: "B", before: "x", after: "x" }, null], facts: [["Serwer", "danaco-nexus"], ["Pusty", ""], ["Brak", null]] });
  assert.deepEqual(spec.preview.map((r) => r.label), ["A"]);
  assert.deepEqual(spec.facts, [["Serwer", "danaco-nexus"]]);
  assert.equal(spec.onConfirm, null);
  assert.equal(typeof c.normalizeConfirm({ verb: "x", onConfirm: () => 1 }).onConfirm, "function");
});

test("toast akcji odwracalnej: wymaga run i undo, ma komunikat, „Cofnij” i czas", () => {
  assert.throws(() => c.undoToastSpec({ run: () => 1 }), /undo/);
  assert.throws(() => c.undoToastSpec({ undo: () => 1 }), /run/);
  const spec = c.undoToastSpec({ run: () => 1, undo: () => 2, message: "Alarm wyciszony" });
  assert.deepEqual([spec.message, spec.undoLabel, spec.doneMessage, spec.ms], ["Alarm wyciszony", "Cofnij", "Cofnięto", 10000]);
  assert.equal(c.undoToastSpec({ run: () => 1, undo: () => 2, ms: 3000, undoneMessage: "Wyciszenie zdjęte" }).ms, 3000);
  assert.equal(c.undoToastSpec({ run: () => 1, undo: () => 2 }).message, "Wykonano");
});

test("okno z hasłem (`password: true`) wymaga onConfirm i ma etykietę „Hasło Danaco Official”", () => {
  assert.throws(() => c.normalizeConfirm({ verb: "Wykonaj", password: true }), /onConfirm/);
  const spec = c.normalizeConfirm({ verb: "Wykonaj", password: true, onConfirm: () => 1 });
  assert.equal(spec.password, true);
  assert.equal(spec.passwordLabel, "Hasło Danaco Official");
  // Tylko wartość `true` włącza pole; bez opcji okno działa jak dotąd.
  assert.equal(c.normalizeConfirm({ verb: "Wykonaj", password: "tak", onConfirm: () => 1 }).password, false);
  assert.equal(c.normalizeConfirm({ verb: "Wykonaj" }).password, false);
  assert.equal(c.normalizeConfirm({ verb: "Wykonaj", onConfirm: () => 1 }).password, false);
});
