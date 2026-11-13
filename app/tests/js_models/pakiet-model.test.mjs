// Testy stanu widoku z pakietu na żądanie bez DOM (D-1.1): bez połączenia z usługą jest stan „brak połączenia”, nie wieczne ładowanie.
import { test } from "node:test";
import assert from "node:assert/strict";
import { PACKAGE_OFFLINE_TITLE, areaOfflineText, packageStatus, viewOfflineText } from "../../template/common/pakiet-model.js";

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
