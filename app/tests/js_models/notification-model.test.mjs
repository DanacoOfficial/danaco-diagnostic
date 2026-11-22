// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy scalania powiadomień (toast) bez DOM: identyczne w oknie 5 s to jedno powiadomienie z licznikiem „×N” (D-1.1, Profil: „Wielkość tekstu zmieniona.” dwa razy).
// Testy scalania powiadomień (toast) bez DOM: identyczne w oknie 5 s to jedno powiadomienie z licznikiem „×N” (przykład z Profilu: „Wielkość tekstu zmieniona.” dwa razy).
import { test } from "node:test";
import assert from "node:assert/strict";
import * as n from "../../template/common/notification-model.js";

test("rodzaj i czas wyświetlania: błąd 12 s, reszta 7 s, nieznany rodzaj to info", () => {
  assert.deepEqual(["blad", "ok", "info", "dziwny", undefined].map(n.noticeKind), ["blad", "ok", "info", "info", "info"]);
  assert.deepEqual(["blad", "ok", "info", "dziwny"].map(n.noticeDuration), [12000, 7000, 7000, 7000]);
});

test("licznik: pusty dla jednego zdarzenia, inaczej „×N”", () => {
  assert.deepEqual([1, 2, 3, 10].map(n.noticeCountLabel), ["", "×2", "×3", "×10"]);
});

test("dwa identyczne powiadomienia w oknie 5 s to jeden wpis z licznikiem 2", () => {
  const entries = [];
  const first = n.registerNotice(entries, "Wielkość tekstu zmieniona.", "ok", 1000);
  const second = n.registerNotice(entries, "Wielkość tekstu zmieniona.", "ok", 3500);
  assert.equal(first.merged, false);
  assert.equal(second.merged, true);
  assert.equal(entries.length, 1);
  assert.equal(second.entry, first.entry);
  assert.equal(entries[0].count, 2);
  assert.equal(entries[0].lastAt, 3500);
  assert.equal(entries[0].firstAt, 1000);
});

test("okno liczy się od ostatniego zdarzenia: granica 5 s włącznie, po niej nowy wpis", () => {
  const entries = [];
  n.registerNotice(entries, "Zapisano.", "ok", 0);
  assert.equal(n.registerNotice(entries, "Zapisano.", "ok", 5000).merged, true);
  // Kolejne zdarzenie 4,9 s po ostatnim (łącznie 9,9 s od pierwszego) nadal się scala.
  assert.equal(n.registerNotice(entries, "Zapisano.", "ok", 9900).merged, true);
  assert.equal(entries[0].count, 3);
  // Przerwa dłuższa niż 5 s od ostatniego zdarzenia tworzy nowy wpis.
  const later = n.registerNotice(entries, "Zapisano.", "ok", 14901);
  assert.equal(later.merged, false);
  assert.equal(entries.length, 2);
  assert.equal(later.entry.count, 1);
});

test("inny tekst albo inny rodzaj nie scala się", () => {
  const entries = [];
  n.registerNotice(entries, "Zapisano.", "ok", 0);
  assert.equal(n.registerNotice(entries, "Zapisano!", "ok", 100).merged, false);
  assert.equal(n.registerNotice(entries, "Zapisano.", "blad", 200).merged, false);
  assert.equal(n.registerNotice(entries, "Zapisano.", "info", 300).merged, false);
  assert.equal(entries.length, 4);
  // Nieznany rodzaj to „info”, więc scala się z powiadomieniem „info”.
  assert.equal(n.registerNotice(entries, "Zapisano.", "inny", 400).merged, true);
  assert.equal(entries.length, 4);
});

test("puste powiadomienie nie tworzy wpisu, a liczby i null zamieniają się na tekst", () => {
  const entries = [];
  assert.equal(n.registerNotice(entries, "", "ok", 0), null);
  assert.equal(n.registerNotice(entries, "   ", "ok", 0), null);
  assert.equal(n.registerNotice(entries, null, "ok", 0), null);
  assert.equal(n.registerNotice(entries, 7, "ok", 0).entry.text, "7");
});

test("usunięty wpis nie scala już kolejnych zdarzeń", () => {
  const entries = [];
  const first = n.registerNotice(entries, "Zapisano.", "ok", 0).entry;
  n.dropNotice(entries, first);
  n.dropNotice(entries, first);
  assert.equal(entries.length, 0);
  const again = n.registerNotice(entries, "Zapisano.", "ok", 100);
  assert.equal(again.merged, false);
  assert.equal(again.entry.count, 1);
});
