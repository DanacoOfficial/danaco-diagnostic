// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Pliki testów przeglądarkowych (`tests/browser/*.cjs`, `tests/e2e/*.cjs`) nie mogą mieć błędu składni ani zdublowanej deklaracji najwyższego poziomu.
// Scalenie dwóch gałęzi z tą samą nazwą pomocnika (`oknoPotwierdzenia`, `zastosujFormularz` w scenariuszach dwóch obszarów) dawało plik, który nie dał się wczytać.
// Pomocnicze funkcje i stałe `scenarios.cjs` mają przedrostek obszaru, więc nazwy z dwóch obszarów się nie zderzają.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const KORZEN_TESTOW = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const KATALOGI = ["browser", "e2e"];
const SCENARIUSZE = path.join(KORZEN_TESTOW, "browser", "scenarios.cjs");

// Wspólny szkielet scenariuszy (jedna definicja dla wszystkich obszarów): wczytane moduły, argumenty uruchomienia, stałe, wynik, serwer próbny, przeglądarka, trasy i czekanie.
const SZKIELET = new Set([
  "spawn", "opcjaFiltra", "fs", "path", "chromium", "przejmij", "BEZ_DATA", "wstrzyknijBezData", "katalog", "port", "gniazdo",
  "STUB", "IGNOROWANE_BLEDY", "KOD_BRAK_PRZEGLADARKI", "SERWER", "TRASY", "TRASY_STRON", "nieudane",
  "wynik", "stub", "licznik", "doczekaj", "czekajNaLicznik", "plik", "stanBazowy", "otworz", "naZywo", "tytul", "czekajNaTytul", "przejdz",
  "zrodloAxe", "czekajNaSerwerProbny",
  // Pomoce klocka data-table (data-table-helpers.cjs), wczytane w scenarios.cjs.
  "dtKlikAkcje", "dtOtworzPanel",
]);
// Przedrostki obszarów dla pomocników (małą literą; stałe pisane wielkimi literami mają ten sam przedrostek wielkimi literami i znakiem „_”).
// Nowy obszar dopisuje tu swój przedrostek, a pomocnik dostaje nazwę `<przedrostek><Nazwa>` albo `<PRZEDROSTEK>_<NAZWA>`.
const PRZEDROSTKI = [
  "scenariusz", "filtr", "edytor", "pamiecKarty", "strony", "obszary", "kosz", "pliki", "kopie", "trasy", "uklad", "profil", "form", "telefon",
  "aktualizacje", "odpornosc", "dostepnosc", "poczta", "stub", "naglowek", "zrzut", "odwiedziny",
];

const pliki = KATALOGI.flatMap((katalog) => readdirSync(path.join(KORZEN_TESTOW, katalog))
  .filter((nazwa) => nazwa.endsWith(".cjs")).map((nazwa) => path.join(KORZEN_TESTOW, katalog, nazwa)));

// Deklaracje najwyższego poziomu: wiersze zaczynające się w pierwszej kolumnie (reszta kodu jest wcięta).
export function deklaracjeNajwyzszegoPoziomu(zrodlo) {
  const nazwy = [];
  for (const wiersz of zrodlo.split("\n")) {
    const prosta = /^(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)|^(?:const|let|var)\s+([A-Za-z_$][\w$]*)|^class\s+([A-Za-z_$][\w$]*)/.exec(wiersz);
    if (prosta) { nazwy.push(prosta[1] || prosta[2] || prosta[3]); continue; }
    const rozbita = /^(?:const|let|var)\s+[{[]([^}\]=]*)[}\]]\s*=/.exec(wiersz);
    if (rozbita) {
      for (const czesc of rozbita[1].split(",")) {
        const nazwa = czesc.split(":").pop().trim();
        if (/^[A-Za-z_$][\w$]*$/.test(nazwa)) nazwy.push(nazwa);
      }
    }
  }
  return nazwy;
}

test("każdy plik testów przeglądarkowych ma poprawną składnię i nie dubluje deklaracji najwyższego poziomu", () => {
  assert.ok(pliki.length > 40, "znaleziono " + pliki.length + " plików .cjs");
  const bledy = [];
  for (const plik of pliki) {
    const zrodlo = readFileSync(plik, "utf8");
    const nazwy = deklaracjeNajwyzszegoPoziomu(zrodlo);
    const zdublowane = [...new Set(nazwy.filter((n, i) => nazwy.indexOf(n) !== i))];
    if (zdublowane.length) bledy.push(path.basename(plik) + ": zdublowane deklaracje " + zdublowane.join(", "));
    try {
      // Moduł CommonJS jest wykonywany wewnątrz funkcji, więc kompilujemy go tak samo (dopuszcza `return` na najwyższym poziomie).
      new vm.Script("(function (exports, require, module, __filename, __dirname) {" + zrodlo.replace(/^#!.*/, "") + "\n})", { filename: plik });
    } catch (blad) {
      bledy.push(path.basename(plik) + ": " + blad.message);
    }
  }
  assert.deepEqual(bledy, []);
});

test("wykrywanie zdublowanych deklaracji najwyższego poziomu działa na przykładzie z błędu scalenia scenariuszy dwóch obszarów", () => {
  const zrodlo = [
    "const { a, b: c } = require(\"x\");",
    "const oknoPotwierdzenia = (s) => s;",
    "async function scenariuszA() {",
    "  const oknoPotwierdzenia = 1;",
    "}",
    "async function oknoPotwierdzenia(s) { return s; }",
    "let zastosujFormularz;",
    "const zastosujFormularz = 2;",
  ].join("\n");
  const nazwy = deklaracjeNajwyzszegoPoziomu(zrodlo);
  assert.deepEqual(nazwy, ["a", "c", "oknoPotwierdzenia", "scenariuszA", "oknoPotwierdzenia", "zastosujFormularz", "zastosujFormularz"]);
  assert.deepEqual([...new Set(nazwy.filter((n, i) => nazwy.indexOf(n) !== i))], ["oknoPotwierdzenia", "zastosujFormularz"]);
  assert.throws(() => new vm.Script("(function () {" + zrodlo + "\n})"), /already been declared/);
});

test("scenarios.cjs: pomocnicze funkcje i stałe mają przedrostek obszaru albo należą do wspólnego szkieletu", () => {
  const nazwy = deklaracjeNajwyzszegoPoziomu(readFileSync(SCENARIUSZE, "utf8"));
  assert.ok(nazwy.length > 100, "znaleziono " + nazwy.length + " deklaracji");
  const wielkie = PRZEDROSTKI.map((p) => p.replace(/([a-z])([A-Z])/g, "$1_$2").toUpperCase() + "_");
  const bezPrzedrostka = nazwy.filter((nazwa) => !SZKIELET.has(nazwa) && !PRZEDROSTKI.some((p) => nazwa.startsWith(p)) && !wielkie.some((p) => nazwa.startsWith(p)));
  assert.deepEqual(bezPrzedrostka, [], "nazwa bez przedrostka obszaru: dopisz przedrostek do nazwy albo (dla wspólnego szkieletu) do SZKIELET w tym teście");
});

test("scenarios.cjs: każdy scenariusz z definicji jest na liście uruchamianych albo wywoływany z innego", () => {
  const zrodlo = readFileSync(SCENARIUSZE, "utf8");
  const zdefiniowane = deklaracjeNajwyzszegoPoziomu(zrodlo).filter((n) => n.startsWith("scenariusz"));
  const lista = /const wszystkie = \{([^}]*)\}/.exec(zrodlo);
  assert.ok(lista, "brak listy `wszystkie` w scenarios.cjs");
  const uruchamiane = lista[1].split(",").map((n) => n.trim()).filter(Boolean);
  // Scenariusz poza listą musi mieć wywołanie w innym scenariuszu (np. scenariuszDomenPoczty z scenariuszPoczty), inaczej nigdy się nie wykona.
  const wywolywane = (nazwa) => (zrodlo.match(new RegExp("(?<![\\w$])" + nazwa + "\\s*\\(", "g")) || []).length > 0;
  assert.deepEqual(zdefiniowane.filter((n) => !uruchamiane.includes(n) && !wywolywane(n)), [], "scenariusz zdefiniowany, ale nigdy nieuruchamiany");
  assert.deepEqual(uruchamiane.filter((n) => !zdefiniowane.includes(n)), [], "scenariusz na liście bez definicji");
});
