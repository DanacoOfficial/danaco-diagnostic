// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy modelu „Co wymaga uwagi” na Pulpicie bez DOM: grupy poziomów, porcje „Pokaż jeszcze N”, filtry, wiersze do działań zbiorczych (etap C3c).
// Testy modelu „Co wymaga uwagi” na Pulpicie bez DOM: grupy poziomów, porcje „Pokaż jeszcze N”, filtry, wiersze do działań zbiorczych.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/dashboard/dashboard-model.js";
import * as s from "../../template/common/list-state.js";

const wiersz = (id, poziom, extra) => Object.assign({ id, serwer: "n", poziom, tekst: "alarm " + id, rada: null, od: 0, alarm: { id }, wyciszony: null, naprawa: null }, extra || {});
const WIERSZE = [].concat(
  Array.from({ length: 7 }, (_, i) => wiersz("k" + i, "krytyczny")),
  [wiersz("o1", "ostrzezenie"), wiersz("o2", "ostrzezenie")],
  Array.from({ length: 4 }, (_, i) => wiersz("i" + i, "informacja")),
);
const stan = (params) => s.parseListState(params, {});

test("grupy: krytyczne, ostrzeżenia, informacje; puste grupy znikają, nieznany poziom trafia do ostrzeżeń", () => {
  const grupy = m.pulpitUkladGrup(WIERSZE, stan({}));
  assert.deepEqual(grupy.map((g) => g.id), ["krytyczne", "ostrzezenia", "informacje"]);
  assert.deepEqual(grupy.map((g) => g.razem), [7, 2, 4]);
  assert.equal(m.pulpitGrupaPoziomu("cos-nowego"), "ostrzezenia");
  assert.deepEqual(m.pulpitUkladGrup(WIERSZE.filter((w) => w.poziom === "informacja"), stan({})).map((g) => g.id), ["informacje"]);
});

test("porcje: krytyczne i ostrzeżenia po 5, informacje po 3; „Pokaż jeszcze N” liczy ukryte", () => {
  const [k, o, i] = m.pulpitUkladGrup(WIERSZE, stan({}));
  assert.deepEqual([k.wiersze.length, k.ukryte, k.rozwinieta], [5, 2, false]);
  assert.deepEqual([o.wiersze.length, o.ukryte], [2, 0]);
  assert.deepEqual([i.wiersze.length, i.ukryte], [3, 1]);
});

test("rozwinięcie grupy z ?more= i wszystkich z more=all; filtr pokazuje wszystkie pasujące", () => {
  const jedna = m.pulpitUkladGrup(WIERSZE, stan({ more: "krytyczne" }));
  assert.deepEqual([jedna[0].wiersze.length, jedna[0].ukryte, jedna[0].rozwinieta, jedna[2].ukryte], [7, 0, true, 1]);
  const wszystkie = m.pulpitUkladGrup(WIERSZE, stan({ more: "all" }));
  assert.deepEqual(wszystkie.map((g) => g.ukryte), [0, 0, 0]);
  const szukanie = m.pulpitUkladGrup(WIERSZE.filter((w) => w.id === "k6"), stan({ q: "k6" }));
  assert.deepEqual([szukanie.length, szukanie[0].wiersze.length], [1, 1]);
  assert.equal(m.pulpitUkladGrup(WIERSZE, stan({ f: "poziom.krytyczne" }))[0].ukryte, 0);
});

test("identyfikator panelu łączy serwer i alarm", () => {
  assert.equal(m.pulpitIdPanelu("danaco-nexus", "usluga:x:ostrzezenie"), "danaco-nexus|usluga:x:ostrzezenie");
});

test("do wyciszenia: tylko krytyczne, niewyciszone, z identyfikatorem alarmu", () => {
  const zaznaczone = [wiersz("a", "krytyczny"), wiersz("b", "krytyczny", { wyciszony: { do: "x" } }), wiersz("c", "ostrzezenie"), wiersz("d", "krytyczny", { alarm: null }), wiersz("e", "krytyczny", { alarm: {} })];
  assert.deepEqual(m.pulpitDoWyciszenia(zaznaczone).map((w) => w.id), ["a"]);
});

test("do zatwierdzenia: naprawy z kolejki bez powtórzeń i bez wysokiego ryzyka", () => {
  const naprawa = (id, risk) => ({ id, name: "n" + id, plan: { risk } });
  const zaznaczone = [wiersz("a", "krytyczny", { naprawa: naprawa("1", "niskie") }), wiersz("b", "krytyczny", { naprawa: naprawa("1", "niskie") }), wiersz("c", "krytyczny", { naprawa: naprawa("2", "wysokie") }),
    wiersz("d", "krytyczny", { naprawa: naprawa("3", undefined) }), wiersz("e", "krytyczny")];
  assert.deepEqual(m.pulpitDoZatwierdzenia(zaznaczone).map((w) => w.id), ["a", "d"]);
  assert.equal(m.pulpitRyzykoNaprawy(naprawa("x", "niskie")), "niskie");
  assert.equal(m.pulpitRyzykoNaprawy(naprawa("x", undefined)), "srednie");
  assert.equal(m.pulpitNajwyzszeRyzyko([naprawa("1", "niskie"), naprawa("2", undefined)]), "srednie");
  assert.equal(m.pulpitNajwyzszeRyzyko([naprawa("1", "niskie")]), "niskie");
  assert.equal(m.pulpitNajwyzszeRyzyko([naprawa("1", "wysokie"), naprawa("2", "niskie")]), "wysokie");
});

test("podsumowanie serii: liczba udanych z wszystkich i lista błędów", () => {
  const wynik = m.pulpitPodsumowanie("Wyciszono", [{ ok: true, nazwa: "a" }, { ok: false, nazwa: "b", komunikat: "Odmowa" }, { ok: false, nazwa: "c" }]);
  assert.equal(wynik.tekst, "Wyciszono 1 z 3");
  assert.deepEqual(wynik.bledy, ["b: Odmowa", "c: bez opisu"]);
});
