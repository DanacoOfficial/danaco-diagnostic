// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy logiki różnic tekstu bez DOM: rozbiór unified diff, serie zmian, liczby i opisy wierszy.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as r from "../../template/common/differences-model.js";

test("wiersze różnic: nagłówki pliku pomijane, numeracja po stronie starej i nowej, brak końca wiersza na ostatnim wierszu", () => {
  const wiersze = r.wierszeRoznic(["--- a/x", "+++ b/x", "@@ -1,3 +1,3 @@", " a", "-b", "+c", " d", "\\ No newline at end of file"]);
  assert.deepEqual(wiersze, [
    { t: "@", x: "@@ -1,3 +1,3 @@" }, { t: "=", s: 1, n: 1, x: "a" }, { t: "-", s: 2, x: "b" }, { t: "+", n: 2, x: "c" }, { t: "=", s: 3, n: 3, x: "d", bez_konca_wiersza: true },
  ]);
});

test("wiersz zaczynający się od „---” wewnątrz bloku to usunięty wiersz, a nie nagłówek", () => {
  const wiersze = r.wierszeRoznic(["@@ -1,2 +1,1 @@", "--- komentarz", " reszta"]);
  assert.deepEqual(wiersze[1], { t: "-", s: 1, x: "-- komentarz" });
});

test("kilka bloków: numeracja wznawiana od nagłówka każdego bloku", () => {
  const wiersze = r.wierszeRoznic(["@@ -1,1 +1,1 @@", " a", "@@ -10,2 +20,2 @@", "-x", "+y"]);
  assert.deepEqual(wiersze.slice(3), [{ t: "-", s: 10, x: "x" }, { t: "+", n: 20, x: "y" }]);
});

test("łatka z kilkoma plikami: wpis na każdy plik, tekst przed pierwszym plikiem pominięty", () => {
  const pliki = r.rozbierzRozniceZunifikowane("śmieci\ndiff --git a/x/a.md b/x/a.md\nindex 1..2\n@@ -1 +1 @@\n-a\n+b\ndiff --git a/x/c.md b/x/c.md\n@@ -1 +1 @@\n-c\n+d\n");
  assert.deepEqual(pliki.map((p) => p.plik), ["x/a.md", "x/c.md"]);
  assert.equal(pliki[0].wiersze[1].x, "a");
  assert.equal(pliki[1].wiersze[2].t, "+");
  assert.deepEqual(r.rozbierzRozniceZunifikowane(""), []);
});

test("różnice plików złożonej konfiguracji: rodzaj, przycięcie i wiersze pliku", () => {
  const wynik = r.plikiRoznicZlozonych([{ plik: "instructions.txt", rodzaj: "zmieniony", roznice: "--- obecny/instrukcja.txt\n+++ nowy/instrukcja.txt\n@@ -1 +1 @@\n-a\n+b", przyciete: true }, { plik: "pusty", rodzaj: "dodany" }]);
  assert.equal(wynik[0].przyciete, true);
  assert.deepEqual(wynik[0].wiersze.map((w) => w.t), ["@", "-", "+"]);
  assert.deepEqual(wynik[1].wiersze, []);
  assert.deepEqual(r.plikiRoznicZlozonych(undefined), []);
});

test("serie zmian: pierwszy wiersz każdej serii i liczby", () => {
  const w = r.wierszeRoznic(["@@ -1,6 +1,6 @@", " a", "-b", "+c", " d", "-e", " f"]);
  assert.deepEqual(r.poczatkiZmian(w), [2, 5]);
  assert.deepEqual(r.podsumowanieRoznic(w), { dodane: 1, usuniete: 2, zmian: 2 });
  assert.deepEqual(r.podsumowanieRoznic([{ t: "=", x: "a" }]), { dodane: 0, usuniete: 0, zmian: 0 });
});

test("opis wiersza dla czytnika ekranu: tylko dodany i usunięty", () => {
  assert.equal(r.opisWiersza({ t: "+" }), "dodany wiersz");
  assert.equal(r.opisWiersza({ t: "-" }), "usunięty wiersz");
  assert.equal(r.opisWiersza({ t: "=" }), "");
});
