// Testy wspólnego predykatu połączenia z usługą (wspolne/service-connection.js): zastępuje lokalne `printerConnected`, `cloudConnected`, `viewConnected` i ich kopie.
import { test } from "node:test";
import assert from "node:assert/strict";
import { app } from "../../szablon/wspolne/stale.js";
import { isServiceConnected, serviceConnected } from "../../szablon/wspolne/service-connection.js";

const POLACZONY = { tryb: "na-zywo", sesja: "s", adres: "http://probny" };

test("połączenie wymaga trybu „na żywo”, sesji i adresu usługi", () => {
  assert.equal(isServiceConnected(POLACZONY), true);
  assert.equal(isServiceConnected(Object.assign({}, POLACZONY, { tryb: "ladowanie" })), false);
  assert.equal(isServiceConnected(Object.assign({}, POLACZONY, { tryb: "z-pliku" })), false);
  assert.equal(isServiceConnected(Object.assign({}, POLACZONY, { sesja: null })), false);
  assert.equal(isServiceConnected(Object.assign({}, POLACZONY, { sesja: "" })), false);
  assert.equal(isServiceConnected(Object.assign({}, POLACZONY, { adres: null })), false);
  assert.equal(isServiceConnected(Object.assign({}, POLACZONY, { adres: "" })), false);
});

test("wynik jest zawsze wartością logiczną, także dla pustego stanu", () => {
  assert.equal(isServiceConnected({}), false);
  assert.equal(isServiceConnected(null), false);
  assert.equal(isServiceConnected(undefined), false);
  assert.equal(isServiceConnected({ tryb: "na-zywo", sesja: { id: 1 }, adres: "x" }), true);
});

// Odpowiada wszystkim 25 kopiom z komponentów: dawne warunki w innej kolejności dają ten sam wynik.
test("zgodność z dawnymi kopiami predykatu dla wszystkich kombinacji pól", () => {
  const tryby = ["na-zywo", "ladowanie", "z-pliku", null];
  const sesje = [null, "", "s"];
  const adresy = [null, "", "http://probny"];
  for (const tryb of tryby) for (const sesja of sesje) for (const adres of adresy) {
    const stan = { tryb, sesja, adres };
    const dawny1 = stan.tryb === "na-zywo" && !!stan.sesja && !!stan.adres;
    const dawny2 = !!stan.sesja && stan.tryb === "na-zywo" && !!stan.adres;
    const dawny3 = !!(stan.sesja && stan.tryb === "na-zywo" && stan.adres);
    assert.equal(isServiceConnected(stan), dawny1);
    assert.equal(isServiceConnected(stan), dawny2);
    assert.equal(isServiceConnected(stan), dawny3);
  }
});

test("serviceConnected czyta stan strony (app) przy każdym wywołaniu", () => {
  const przed = { tryb: app.tryb, sesja: app.sesja, adres: app.adres };
  try {
    Object.assign(app, { tryb: "ladowanie", sesja: null, adres: null });
    assert.equal(serviceConnected(), false);
    Object.assign(app, POLACZONY);
    assert.equal(serviceConnected(), true);
    app.sesja = null;
    assert.equal(serviceConnected(), false);
  } finally {
    Object.assign(app, przed);
  }
});
