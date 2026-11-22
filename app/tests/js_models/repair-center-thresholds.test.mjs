// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Centrum napraw: dyski „bez automatu” zaczynają się od tego samego progu co alarm zajętości dysku (`progi.dysk_proc` ze stanu), a nie od osobnej stałej.
import { test } from "node:test";
import assert from "node:assert/strict";
import { app, PROGI_DOMYSLNE } from "../../template/common/stale.js";
import { dyskiZajete } from "../../template/common/ratings.js";

const dysk = (punkt, uzycie_proc) => ({ punkt, uzycie_proc });
const st = { dyski: [dysk("/", 84.9), dysk("/danaco-server", 85), dysk("/danaco-cache", 89.9), dysk("/a", 90), dysk("/b", 95), dysk("/nieznany", null), null] };
const punkty = (s) => dyskiZajete(s).map((d) => d.punkt);

test("progi 85/95 (jak w alarmie): dysk od 85 % jest do decyzji, także między 85 a 90 %", () => {
  app.stan = { progi: { dysk_proc: PROGI_DOMYSLNE.dysk_proc } };
  assert.deepEqual(punkty(st), ["/danaco-server", "/danaco-cache", "/a", "/b"]);
});

test("progi bez wpisu w stanie wracają do domyślnych tego samego źródła co alarm", () => {
  app.stan = {};
  assert.deepEqual(punkty(st), ["/danaco-server", "/danaco-cache", "/a", "/b"]);
});

test("próg z ustawień przesuwa granicę (bez drugiej stałej w widoku)", () => {
  app.stan = { progi: { dysk_proc: [70, 80] } };
  assert.deepEqual(punkty({ dyski: [dysk("/x", 69.9), dysk("/y", 70)] }), ["/y"]);
  app.stan = { progi: { dysk_proc: [92, 97] } };
  assert.deepEqual(punkty(st), ["/b"]);
});

test("brak listy dysków w stanie nie psuje widoku", () => {
  app.stan = {};
  assert.deepEqual(punkty({}), []);
  assert.deepEqual(punkty({ dyski: "nie-lista" }), []);
  assert.deepEqual(punkty(null), []);
});
