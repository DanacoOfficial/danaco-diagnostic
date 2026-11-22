// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Repozytorium plików: stan katalogów, wyniki szukania, ulubione i sprawdzenie pliku do wysłania (bez DOM).
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/shared-files/shared-files-model.js";

test("stan katalogu: dostępny, brak katalogu i błąd odczytu", () => {
  assert.deepEqual(m.stanKataloguWspolnego({ istnieje: true }), { rodzaj: "ok", tekst: "Dostępny" });
  assert.equal(m.stanKataloguWspolnego({ istnieje: false, serwer: "danaco-server", blad: { kod: "nie-ma", komunikat: "Nie ma /x." } }).rodzaj, "brak");
  assert.match(m.stanKataloguWspolnego({ istnieje: false, serwer: "danaco-server", blad: { kod: "nie-ma" } }).tekst, /danaco-server/);
  const blad = m.stanKataloguWspolnego({ istnieje: false, serwer: "s", blad: { kod: "serwer-niedostepny", komunikat: "Brak połączenia SSH z serwerem s." } });
  assert.deepEqual(blad, { rodzaj: "blad", tekst: "Brak połączenia SSH z serwerem s." });
  assert.equal(m.stanKataloguWspolnego({ istnieje: false, serwer: "s" }).rodzaj, "blad");
  assert.equal(m.stanKataloguWspolnego(null).rodzaj, "brak");
});

test("zawartość katalogu pokazują tylko istniejące katalogi", () => {
  assert.deepEqual(m.opisZawartosci({ istnieje: true, plikow: 3, katalogow: 1 }), { pliki: 3, katalogi: 1 });
  assert.equal(m.opisZawartosci({ istnieje: false }), null);
  assert.deepEqual(m.opisZawartosci({ istnieje: true }), { pliki: 0, katalogi: 0 });
});

test("sprawdzenie pliku do wysłania: limit rozmiaru i nazwa", () => {
  assert.equal(m.sprawdzPlikDoWyslania({ name: "a.pdf", size: 10 }, 100).ok, true);
  assert.equal(m.sprawdzPlikDoWyslania({ name: "a.pdf", size: 101 }, 100).ok, false);
  assert.match(m.sprawdzPlikDoWyslania({ name: "duzy.iso", size: 101 }, 100).tekst, /duzy\.iso/);
  assert.equal(m.sprawdzPlikDoWyslania({ name: "a.pdf", size: 10 }, null).ok, true);
  for (const nazwa of ["", "a/b", ".", ".."]) assert.equal(m.sprawdzPlikDoWyslania({ name: nazwa, size: 1 }, 100).ok, false, nazwa);
  assert.equal(m.sprawdzPlikDoWyslania(null, 100).ok, false);
});

test("komunikat wyników: liczba mnoga, wyniki niepełne i katalogi z błędem", () => {
  assert.equal(m.komunikatWynikow(null), null);
  assert.equal(m.komunikatWynikow({ zapytanie: "x", wyniki: [] }), "Brak wyników dla „x”.");
  assert.match(m.komunikatWynikow({ zapytanie: "x", wyniki: [1] }), /Znaleziono: 1 wynik dla/);
  assert.match(m.komunikatWynikow({ zapytanie: "x", wyniki: [1, 2, 3] }), /3 wyniki/);
  assert.match(m.komunikatWynikow({ zapytanie: "x", wyniki: new Array(5).fill(1) }), /5 wyników/);
  assert.match(m.komunikatWynikow({ zapytanie: "x", wyniki: new Array(12).fill(1) }), /12 wyników/);
  assert.match(m.komunikatWynikow({ zapytanie: "x", wyniki: new Array(22).fill(1) }), /22 wyniki/);
  const niepelne = m.komunikatWynikow({ zapytanie: "x", wyniki: [1], przerwane: true, bledy: [{ katalog: "nexus" }, { katalog: "inny" }] });
  assert.match(niepelne, /niepełne/);
  assert.match(niepelne, /nexus, inny/);
});

test("ulubione: zbiór po serwerze i ścieżce", () => {
  const zbior = m.zbiorUlubionych([{ serwer: "s", sciezka: "/a" }, { serwer: "t", sciezka: "/a" }]);
  assert.equal(m.czyUlubiony(zbior, "s", "/a"), true);
  assert.equal(m.czyUlubiony(zbior, "s", "/b"), false);
  assert.equal(m.czyUlubiony(m.zbiorUlubionych(null), "s", "/a"), false);
});

test("stan wyszukiwania z adresu: tekst do 100 znaków i tylko znany katalog", () => {
  const katalogi = [{ id: "skrzynka" }, { id: "nexus" }];
  assert.deepEqual(m.stanZAdresu({ q: "umowa", panel: "nexus" }, katalogi), { tekst: "umowa", katalog: "nexus" });
  assert.deepEqual(m.stanZAdresu({ q: "umowa", panel: "obcy" }, katalogi), { tekst: "umowa", katalog: "" });
  assert.deepEqual(m.stanZAdresu({}, katalogi), { tekst: "", katalog: "" });
  assert.deepEqual(m.stanZAdresu(undefined, undefined), { tekst: "", katalog: "" });
  assert.equal(m.stanZAdresu({ q: "x".repeat(300) }, katalogi).tekst.length, 100);
});

test("tryb szukania i ścieżki", () => {
  assert.equal(m.trybPoprawny("nazwa"), "nazwa");
  assert.equal(m.trybPoprawny("cokolwiek"), "oba");
  assert.equal(m.nazwaPlikuWspolnego("/srv/a/b.txt"), "b.txt");
  assert.equal(m.katalogPlikuWspolnego("/srv/a/b.txt"), "/srv/a");
  assert.equal(m.katalogPlikuWspolnego("/b.txt"), "/");
});
