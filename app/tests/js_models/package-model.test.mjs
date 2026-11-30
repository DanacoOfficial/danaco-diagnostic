// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy stanu widoku z pakietu na żądanie bez DOM (D-1.1): bez połączenia z usługą jest stan „brak połączenia”, nie wieczne ładowanie.
// Testy stanu widoku z pakietu na żądanie bez DOM: bez połączenia z usługą jest stan „brak połączenia”, nie wieczne ładowanie.
import { test } from "node:test";
import assert from "node:assert/strict";
import { PACKAGE_OFFLINE_TITLE, areaOfflineText, packageStatus, viewOfflineText } from "../../template/common/package-model.js";

test("stan pakietu: gotowy ma pierwszeństwo, bez połączenia jest offline, z połączeniem błąd albo ładowanie", () => {
  assert.equal(packageStatus({ connected: true, ready: true, error: null }), "ready");
  assert.equal(packageStatus({ connected: false, ready: true, error: null }), "ready");
  assert.equal(packageStatus({ connected: false, ready: false, error: null }), "offline");
  assert.equal(packageStatus({ connected: false, ready: false, error: "Nie udało się pobrać widoku." }), "offline");
  assert.equal(packageStatus({ connected: true, ready: false, error: "Nie udało się pobrać widoku." }), "error");
  assert.equal(packageStatus({ connected: true, ready: false, error: null }), "loading");
  assert.equal(packageStatus({ connected: true, ready: false, error: undefined }), "loading");
});

test("komunikat obszaru bez połączenia mówi „Brak połączenia z usługą” i podaje nazwę obszaru", () => {
  assert.equal(PACKAGE_OFFLINE_TITLE, "Brak połączenia z usługą");
  const text = areaOfflineText("Zapora");
  assert.match(text, /^Brak połączenia z usługą: obszar Zapora wczyta się/);
  assert.doesNotMatch(text, /Wczytuję/);
});

test("komunikat widoku bez połączenia: własny tekst albo zdanie z tytułem", () => {
  assert.equal(viewOfflineText("Wydania", "Wydania są dostępne po połączeniu."), "Wydania są dostępne po połączeniu.");
  assert.equal(viewOfflineText("Wydania", undefined), "Wydania jest dostępny, gdy strona ma połączenie z usługą diagnostyki.");
  assert.equal(viewOfflineText("Koszty", ""), "Koszty jest dostępny, gdy strona ma połączenie z usługą diagnostyki.");
});
