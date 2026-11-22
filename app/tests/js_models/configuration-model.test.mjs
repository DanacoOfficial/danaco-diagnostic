// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy logiki repozytorium konfiguracji bez DOM: adresy, ścieżki, drzewo plików, ryzyka zapisu, podsumowanie stanu.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as k from "../../template/common/configuration-model.js";

test("ścieżka pliku w repozytorium: względna, bez „.”, „..”, pustych członów i znaków sterujących", () => {
  assert.equal(k.sciezkaWzgledna("a/b.md"), true);
  for (const zla of ["", "/a", "a/../b", "a//b", "./a", "a/\u0000b", "a/b/", "x".repeat(5000), null, 5]) assert.equal(k.sciezkaWzgledna(zla), false, String(zla).slice(0, 20));
});

test("nazwa pliku i katalogi nadrzędne", () => {
  assert.equal(k.nazwaPliku("a/b/c.md"), "c.md");
  assert.equal(k.nazwaPliku("c.md"), "c.md");
  assert.deepEqual(k.przodkowie("a/b/c.md"), ["a", "a/b"]);
  assert.deepEqual(k.przodkowie("c.md"), []);
  assert.deepEqual(k.przodkowie(null), []);
});

test("drzewo plików: katalogi przed plikami, polskie sortowanie, liczba plików w katalogu", () => {
  const drzewo = k.budujDrzewo(["b/x.md", "a.md", "b/c/y.md", "Ć.md", "b/c/z.md"]);
  assert.deepEqual(k.dzieciPosortowane(drzewo).map((d) => d.sciezka), ["b", "a.md", "Ć.md"]);
  const b = drzewo.dzieci.get("b");
  assert.deepEqual(k.dzieciPosortowane(b).map((d) => d.sciezka), ["b/c", "b/x.md"]);
  assert.equal(k.liczbaPlikow(drzewo), 5);
  assert.equal(k.liczbaPlikow(b), 3);
});

test("szukanie plików: fragment ścieżki bez względu na wielkość liter i limit wyników", () => {
  const sciezki = Array.from({ length: 300 }, (_, i) => "katalog/Plik-" + i + ".md");
  assert.equal(k.szukajSciezek(sciezki, "plik-1").razem, 111);
  const wynik = k.szukajSciezek(sciezki, "PLIK");
  assert.equal(wynik.razem, 300);
  assert.equal(wynik.wyniki.length, k.MAKS_WYNIKOW_SZUKANIA);
  assert.deepEqual(k.szukajSciezek(sciezki, "  "), { wyniki: [], razem: 0 });
});

test("rodzaje zmian i ryzyka mają opisy, nieznane spadają do nazwy", () => {
  assert.equal(k.opisRodzajuZmiany("nieskladowany").tekst, "Nowy, nieśledzony");
  assert.equal(k.opisRodzajuZmiany("dziwny").tekst, "dziwny");
  assert.equal(k.opisRyzyka("na-zywo").tekst, "Zmienia system od razu");
  assert.equal(k.opisRyzyka("sekret").poziom, "krytyczne");
  assert.equal(k.opisZmianyHistorii("przeniesiony").tekst, "Przeniesiony");
  assert.equal(k.opisZmianyHistorii(undefined).poziom, "neutralna");
});

test("wymóg potwierdzenia wynika z pola ryzyka, a nie z samej obecności ryzyka", () => {
  assert.equal(k.wymagaPotwierdzenia([{ rodzaj: "niezatwierdzone", wymaga_potwierdzenia: false }]), false);
  assert.equal(k.wymagaPotwierdzenia([{ rodzaj: "na-zywo", wymaga_potwierdzenia: false }, { rodzaj: "sekret", wymaga_potwierdzenia: true }]), true);
  assert.equal(k.wymagaPotwierdzenia(undefined), false);
});

test("podsumowanie stanu: operacja w toku, odłączona głowa, niezatwierdzone zmiany i rozjazd ze zdalnym", () => {
  assert.deepEqual(k.podsumujStan({ galaz: "main", czysto: true, przed_origin: 0, za_origin: 0 }), []);
  const uwagi = k.podsumujStan({ galaz: "", czysto: false, liczba_zmian: 2000, zmiany_obcieto: true, operacja_w_toku: "rebase", przed_origin: 2, za_origin: 1 });
  assert.deepEqual(uwagi.map((u) => u.poziom), ["krytyczne", "krytyczne", "uwaga", "info", "info"]);
  assert.match(uwagi[0].tekst, /rebase/);
  assert.match(uwagi[2].tekst, /2000\+/);
  assert.deepEqual(k.podsumujStan({ galaz: "main", czysto: true, przed_origin: null, za_origin: null }), []);
});

test("wynik polecenia: powodzenie, błąd z kodem, limit czasu i brak wyniku", () => {
  assert.equal(k.wynikPolecenia({ ok: true }).poziom, "ok");
  assert.equal(k.wynikPolecenia({ ok: false, kod: 3 }).tekst, "Zakończone błędem (kod 3)");
  assert.equal(k.wynikPolecenia({ ok: false, przekroczono_czas: true }).tekst, "Przekroczono limit czasu");
  assert.equal(k.wynikPolecenia(null).tekst, "Brak wyniku");
});

test("propozycja opisu zmiany zawiera nazwę pliku", () => {
  assert.equal(k.proponowanyKomunikat("a/b/plik.conf"), "Zmiana pliku plik.conf");
});
