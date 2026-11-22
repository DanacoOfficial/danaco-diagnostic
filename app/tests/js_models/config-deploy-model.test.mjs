// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy planu wdrożenia katalogów konfiguracji bez DOM: klucz stanu repozytorium, ważność planu, plakietki, wyjście do okna potwierdzenia.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as d from "../../template/components/configuration-deployment/config-deploy-model.js";

const STAN = { glowa: { rewizja: "abc123" }, liczba_zmian: 1, zmiany: [{ sciezka: "a.md", rodzaj: "zmieniony" }], katalogi: [{ nazwa: "k1", wdrozenie: true, testy: ["t1"] }, { nazwa: "k2", wdrozenie: false, testy: [] }] };

test("klucz stanu: zmienia się z ostatnim zatwierdzeniem i z niezatwierdzonymi plikami", () => {
  const key = d.deployPlanKey(STAN);
  assert.equal(key, d.deployPlanKey(JSON.parse(JSON.stringify(STAN))));
  assert.notEqual(key, d.deployPlanKey({ ...STAN, glowa: { rewizja: "def456" } }));
  assert.notEqual(key, d.deployPlanKey({ ...STAN, zmiany: [], liczba_zmian: 0 }));
  assert.equal(d.deployPlanKey(null), "|0|");
});

test("ważność planu: brak, ważny, nieaktualny", () => {
  const key = d.deployPlanKey(STAN);
  assert.equal(d.planFreshness(null, key), "none");
  assert.equal(d.planFreshness({ key }, key), "current");
  assert.equal(d.planFreshness({ key: "inny" }, key), "stale");
});

test("plakietka planu: zgodne, niezgodne z kodem, limit czasu, nieaktualny, w toku", () => {
  const key = d.deployPlanKey(STAN);
  assert.deepEqual(d.planBadge(null, key, null), { level: "neutralna", text: "Nie sprawdzono" });
  assert.deepEqual(d.planBadge({ key, dane: { ok: true } }, key, null), { level: "ok", text: "Zgodne" });
  assert.deepEqual(d.planBadge({ key, dane: { ok: false, kod: 3 } }, key, null), { level: "uwaga", text: "Niezgodne (kod 3)" });
  assert.equal(d.planBadge({ key, dane: { ok: false, przekroczono_czas: true } }, key, null).level, "krytyczne");
  assert.equal(d.planBadge({ key: "stary", dane: { ok: true } }, key, null).text, "Plan nieaktualny");
  assert.equal(d.planBadge(null, key, "sprawdz").text, "Sprawdzam…");
});

test("wyjście narzędzia w oknie: pierwsze wiersze, bez pustych na końcu, z liczbą pominiętych", () => {
  assert.equal(d.outputExcerpt(""), "(narzędzie nic nie wypisało)");
  assert.equal(d.outputExcerpt("a\nb\n\n\n"), "a\nb");
  const long = Array.from({ length: 20 }, (_, i) => "w" + i).join("\n");
  const cut = d.outputExcerpt(long, 5);
  assert.equal(cut.split("\n").length, 6);
  assert.ok(cut.endsWith("… (jeszcze 15 wierszy)"));
});

test("zdanie o planie i wybór katalogów", () => {
  assert.equal(d.planSentence(null), "Plan nie był sprawdzony.");
  assert.match(d.planSentence({ dane: { ok: true } }), /zgodne/);
  assert.match(d.planSentence({ dane: { ok: false, kod: 2 } }), /kod 2/);
  assert.equal(d.deployCatalogs(STAN).length, 2);
  assert.deepEqual(d.deployCatalogs(STAN, "k2").map((k) => k.nazwa), ["k2"]);
  assert.deepEqual(d.deployCatalogs({}, "k1"), []);
});
