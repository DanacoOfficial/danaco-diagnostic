// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy modeli szkieletu strony bez DOM: stos historii tras (Wstecz), format świeżości i słownik etykiet.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as history from "../../template/common/route-history.js";
import * as fresh from "../../template/common/freshness-model.js";
import { FRESHNESS_STATES, LABELS } from "../../template/common/labels.js";

const entry = (nr, address) => ({ nr, address, title: "Strona " + nr });

test("stos historii: nowe wejścia dopisują wpisy, a „Wstecz” wskazuje poprzedni albo rodzica", () => {
  const h = history.createRouteHistory();
  history.recordVisit(h, entry(1, "#/"));
  assert.equal(history.previousEntry(h), null);
  assert.deepEqual(history.backTarget(h, "#/rodzic"), { address: "#/rodzic", title: null, fromHistory: false, scroll: 0 });
  history.recordScroll(h, 120.4);
  history.recordVisit(h, entry(2, "#/serwer/n"));
  assert.equal(history.previousEntry(h).address, "#/");
  assert.deepEqual(history.backTarget(h, "#/rodzic"), { address: "#/", title: "Strona 1", fromHistory: true, scroll: 120 });
});

test("stos historii: znany numer (wstecz i dalej w przeglądarce) ustawia bieżący wpis, nowa nawigacja obcina wpisy do przodu", () => {
  const h = history.createRouteHistory();
  for (const [nr, a] of [[1, "#/"], [2, "#/a"], [3, "#/b"]]) history.recordVisit(h, entry(nr, a));
  history.recordVisit(h, entry(2, "#/a"));
  assert.equal(history.currentEntry(h).address, "#/a");
  assert.equal(history.previousEntry(h).address, "#/");
  history.recordVisit(h, entry(3, "#/b"));
  assert.equal(history.currentEntry(h).address, "#/b");
  history.recordVisit(h, entry(2, "#/a"));
  history.recordVisit(h, entry(4, "#/c"));
  assert.deepEqual(h.entries.map((e) => e.address), ["#/", "#/a", "#/c"]);
});

test("stos historii: najwyżej 20 tras, ostatnio odwiedzone bez bieżącej i bez powtórzeń", () => {
  const h = history.createRouteHistory();
  for (let i = 1; i <= 25; i += 1) history.recordVisit(h, entry(i, "#/s" + (i % 3 === 0 ? 0 : i)));
  assert.equal(h.entries.length, 20);
  const recent = history.recentEntries(h);
  assert.ok(recent.length <= 19);
  assert.equal(new Set(recent.map((e) => e.address)).size, recent.length);
  assert.ok(!recent.some((e) => e.address === history.currentEntry(h).address));
});

test("stos historii: zmiana adresu bez nowego wpisu przeglądarki (karta w adresie) podmienia adres wpisu", () => {
  const h = history.createRouteHistory();
  history.recordVisit(h, entry(1, "#/zlecenia"));
  history.recordVisit(h, { nr: 1, address: "#/zlecenia?karta=agenci", title: "Zlecenia" });
  assert.equal(h.entries.length, 1);
  assert.equal(history.currentEntry(h).address, "#/zlecenia?karta=agenci");
});

test("świeżość: format wieku, stany kropki i opis", () => {
  const now = Date.UTC(2026, 9, 21, 10, 0, 0);
  assert.equal(fresh.describeReadAge(now - 8000, now), "odczyt sprzed 8 s");
  assert.equal(fresh.describeReadAge(now - 3 * 60000, now), "odczyt sprzed 3 min");
  assert.equal(fresh.describeReadAge(now - 3 * 3600000, now), "dziś 09:00");
  assert.match(fresh.describeReadAge(now - 30 * 3600000, now), /^\d{1,2} \S+, \d{2}:\d{2}$/);
  assert.equal(fresh.describeReadAge(null, now), "brak odczytu");
  assert.equal(fresh.freshnessState({ at: now - 5000, now, source: "auto", connected: true }), "current");
  assert.equal(fresh.freshnessState({ at: now - 400000, now, source: "auto", connected: true }), "stale");
  assert.equal(fresh.freshnessState({ at: now - 400000, now, source: "manual", connected: true }), "manual");
  assert.equal(fresh.freshnessState({ at: now - 5000, now, source: "auto", connected: false }), "offline");
  assert.equal(fresh.freshnessState({ at: null, now, source: "auto", connected: true }), "offline");
  assert.deepEqual(fresh.describeFreshness({ at: now - 8000, now, source: "auto", connected: true }, FRESHNESS_STATES), { state: "current", label: "bieżący odczyt", text: "odczyt sprzed 8 s" });
});

test("słownik etykiet: wspólne czasowniki jednym brzmieniem", () => {
  assert.deepEqual([LABELS.back, LABELS.refresh, LABELS.retry, LABELS.apply, LABELS.restoreValues, LABELS.cancel, LABELS.close, LABELS.delete],
    ["Wstecz", "Odśwież", "Spróbuj ponownie", "Zastosuj", "Przywróć wartości", "Anuluj", "Zamknij", "Usuń"]);
  assert.deepEqual(Object.values(FRESHNESS_STATES), ["bieżący odczyt", "odczyt ręczny", "nieaktualny odczyt", "brak połączenia"]);
});
