// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy układu kafelków i stanu listy w adresie bez DOM: kolejność stanów, ukrywanie „w normie”, filtry, sortowanie, zaznaczanie grupowe, parametry po „?” (etap B10).
// Testy układu kafelków i stanu listy w adresie bez DOM: kolejność stanów, ukrywanie „w normie”, filtry, sortowanie, zaznaczanie grupowe, parametry po „?”.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/common/tile-group-model.js";
import * as s from "../../template/common/list-state.js";

const DEF = { sort: "state", view: "tiles" };
const TILES = [
  { id: "cpu", title: "Procesor", state: "ok", fact: "12%", group: "stan" },
  { id: "mem", title: "Pamięć", state: "uwaga", fact: "Dostępne 8%", group: "stan" },
  { id: "net", title: "Sieć", state: "neutralna", fact: "Brak oceny", group: "stan" },
  { id: "svc", title: "Usługi", state: "krytyczne", fact: "2 z błędem", group: "uslugi", repair: { label: "x" }, changedAt: 30 },
  { id: "job", title: "Zadania", state: "uwaga", fact: "1 spóźnione", group: "uslugi", repair: { label: "x" }, changedAt: 20 },
  { id: "ctr", title: "Kontenery", state: "ok", fact: "działają", group: "uslugi", changedAt: 10 },
  { id: "ins", title: "Informacje", state: "info", fact: "nowe", group: "uslugi" },
  { id: "fw", title: "Zapora", state: "ok", fact: "aktywna", group: "bezp" },
];
const GROUPS = [{ id: "stan", label: "Stan" }, { id: "uslugi", label: "Usługi" }, { id: "bezp", label: "Bezpieczeństwo" }, { id: "pusta", label: "Pusta" }];
const stan = (params) => s.parseListState(params, DEF);

test("kolejność stanów: reakcja → uwaga → informacja → w normie → bez oceny, równe stany po nazwie", () => {
  assert.deepEqual(m.sortTiles(TILES, "state").map((t) => t.id), ["svc", "mem", "job", "ins", "ctr", "cpu", "fw", "net"]);
  const order = m.sortTiles(TILES.filter((t) => t.group === "uslugi"), "state").map((t) => t.id);
  assert.deepEqual(order, ["svc", "job", "ins", "ctr"]);
  assert.deepEqual(m.sortTiles(TILES.filter((t) => t.group === "stan"), "state").map((t) => t.id), ["mem", "cpu", "net"]);
});

test("sortowanie po nazwie (po polsku) i po ostatniej zmianie (najnowsza pierwsza, bez daty na końcu)", () => {
  assert.deepEqual(m.sortTiles(TILES.filter((t) => t.group === "stan"), "name").map((t) => t.title), ["Pamięć", "Procesor", "Sieć"]);
  assert.deepEqual(m.sortTiles(TILES.filter((t) => t.group === "uslugi"), "changed").map((t) => t.id), ["svc", "job", "ctr", "ins"]);
});

test("domyślnie widać tylko problemy, a „w normie” i „bez oceny” chowa przycisk z liczbą", () => {
  const groups = m.layoutGroups(GROUPS, TILES, stan({}));
  assert.deepEqual(groups.map((g) => g.id), ["stan", "uslugi", "bezp"], "grupa bez kafelków znika");
  const [g1, g2, g3] = groups;
  assert.deepEqual([g1.tiles.map((t) => t.id), g1.hidden], [["mem"], 2]);
  assert.deepEqual([g2.tiles.map((t) => t.id), g2.hidden], [["svc", "job", "ins"], 1]);
  assert.deepEqual([g3.tiles.length, g3.hidden], [0, 1]);
});

test("?more= rozwija wskazane grupy albo wszystkie; filtry i szukanie pokazują wszystkie pasujące", () => {
  const some = m.layoutGroups(GROUPS, TILES, stan({ more: "stan" }));
  assert.deepEqual([some[0].tiles.length, some[0].hidden, some[0].expanded, some[1].hidden], [3, 0, true, 1]);
  const all = m.layoutGroups(GROUPS, TILES, stan({ more: "all" }));
  assert.equal(all.reduce((n, g) => n + g.tiles.length, 0), TILES.length);
  const found = m.layoutGroups(GROUPS, TILES, stan({ q: "zapor" }));
  assert.deepEqual(found.map((g) => [g.id, g.tiles.map((t) => t.id)]), [["bezp", ["fw"]]]);
  const byState = m.layoutGroups(GROUPS, TILES, stan({ f: "stan.ok,stan.neutralna" }));
  assert.deepEqual(byState.map((g) => g.tiles.length), [2, 1, 1]);
});

test("sortowanie inne niż po stanie pokazuje wszystkie kafelki grupy", () => {
  const groups = m.layoutGroups(GROUPS, TILES, stan({ sort: "name" }));
  assert.deepEqual([groups[0].tiles.map((t) => t.id), groups[0].hidden], [["mem", "cpu", "net"], 0]);
});

test("liczniki stanów i podsumowanie grupy: tylko niezerowe, od najważniejszego", () => {
  const counts = m.countStates(TILES.filter((t) => t.group === "uslugi"));
  assert.deepEqual(counts, { krytyczne: 1, uwaga: 1, info: 1, ok: 1, neutralna: 0 });
  assert.deepEqual(m.stateSummary(counts).map((x) => [x.state, x.label, x.count]), [["krytyczne", "Wymaga reakcji", 1], ["uwaga", "Wymaga uwagi", 1], ["info", "Informacja", 1], ["ok", "W normie", 1]]);
  assert.equal(m.countStates([{ state: "dziwny" }]).neutralna, 1);
});

test("zaznaczanie: pojedynczy kafelek, cała grupa (kafelki z naprawą) i tylko kafelki nadal obecne", () => {
  const group = m.layoutGroups(GROUPS, TILES, stan({ more: "all" })).find((g) => g.id === "uslugi");
  let selected = m.toggleSelected(new Set(), "svc");
  assert.deepEqual([...selected], ["svc"]);
  selected = m.toggleGroupSelection(selected, group);
  assert.deepEqual([...selected].sort(), ["job", "svc"]);
  selected = m.toggleGroupSelection(selected, group);
  assert.equal(selected.size, 0, "druga zmiana odznacza całą grupę");
  assert.deepEqual(m.selectedTiles(TILES, new Set(["svc", "ctr", "nie-ma"])).map((t) => t.id), ["svc"], "kafelek bez naprawy i nieistniejący są pomijane");
});

test("stan listy w adresie: odczyt, domyślne wartości i zapis bez wartości domyślnych", () => {
  const state = stan({ q: "usł", f: "stan.krytyczne,stan.uwaga,rodzaj.a", sort: "name", view: "list", more: "stan,uslugi", row: "r1", panel: "p1" });
  assert.deepEqual(state, { q: "usł", filters: { stan: ["krytyczne", "uwaga"], rodzaj: ["a"] }, sort: "name", view: "list", more: ["stan", "uslugi"], row: "r1", panel: "p1" });
  assert.deepEqual(s.listStateParams(state, DEF), { q: "usł", f: "stan.krytyczne,stan.uwaga,rodzaj.a", sort: "name", view: "list", more: "stan,uslugi", row: "r1", panel: "p1" });
  assert.deepEqual(s.listStateParams(stan({}), DEF), { q: null, f: null, sort: null, view: null, more: null, row: null, panel: null });
  assert.equal(stan({ view: "dziwny" }).view, "tiles");
  assert.equal(stan({ more: "all" }).more, "all");
  assert.equal(s.listStateParams(stan({ more: "all" }), DEF).more, "all");
});

test("filtry: złe pary są pomijane, przełączanie dodaje i zdejmuje, pusty wymiar znika", () => {
  assert.deepEqual(s.parseFilters("stan.ok,zle,.x,stan.ok,stan."), { stan: ["ok"] });
  assert.equal(s.serializeFilters({ stan: ["ok", "uwaga"], rodzaj: [] }), "stan.ok,stan.uwaga");
  assert.equal(s.serializeFilters({}), null);
  let filters = s.toggleFilter({}, "stan", "ok");
  filters = s.toggleFilter(filters, "stan", "uwaga");
  assert.deepEqual(filters, { stan: ["ok", "uwaga"] });
  filters = s.toggleFilter(filters, "stan", "ok");
  filters = s.toggleFilter(filters, "stan", "uwaga");
  assert.deepEqual(filters, {});
  assert.equal(s.hasActiveFilters(stan({ q: "  " })), false);
  assert.equal(s.hasActiveFilters(stan({ f: "stan.ok" })), true);
});

test("sortowanie w adresie: minus to malejąco", () => {
  assert.deepEqual(s.parseSort("-nazwa"), { key: "nazwa", descending: true });
  assert.deepEqual(s.parseSort("nazwa"), { key: "nazwa", descending: false });
  assert.deepEqual(s.parseSort(null), { key: null, descending: false });
  assert.equal(s.formatSort("nazwa", true), "-nazwa");
  assert.equal(s.formatSort(null, true), null);
});

// Filtrowanie listy: szukanie, wymiary „albo / i”, liczby przy chipach, porcje „Pokaż kolejne”.
const ITEMS = [
  { id: 1, name: "ssh.service", group: "system", state: "ok" }, { id: 2, name: "poczta-smtp.service", group: "poczta", state: "krytyczne" },
  { id: 3, name: "poczta-imap.service", group: "poczta", state: "ok" }, { id: 4, name: "caddy.service", group: "witryny", state: "uwaga" },
];
const CONFIG = { text: (i) => i.name, dimensions: [{ id: "stan", value: (i) => i.state }, { id: "grupa", value: (i) => i.group }] };

test("filtrowanie listy: szukanie bez rozróżniania wielkości liter, wartości jednego wymiaru to „albo”, wymiary to „i”", () => {
  const ids = (state) => s.filterItems(ITEMS, stan(state), CONFIG).map((i) => i.id);
  assert.deepEqual(ids({}), [1, 2, 3, 4]);
  assert.deepEqual(ids({ q: "POCZTA" }), [2, 3]);
  assert.deepEqual(ids({ f: "stan.ok,stan.uwaga" }), [1, 3, 4]);
  assert.deepEqual(ids({ f: "stan.ok,stan.uwaga,grupa.poczta" }), [3]);
  assert.deepEqual(ids({ q: "imap", f: "stan.krytyczne" }), []);
});

test("liczby przy chipach uwzględniają szukanie i inne wymiary, ale nie własny wymiar", () => {
  assert.deepEqual(s.optionCounts(ITEMS, stan({}), CONFIG, "stan"), { ok: 2, krytyczne: 1, uwaga: 1 });
  assert.deepEqual(s.optionCounts(ITEMS, stan({ f: "grupa.poczta" }), CONFIG, "stan"), { krytyczne: 1, ok: 1 });
  assert.deepEqual(s.optionCounts(ITEMS, stan({ f: "stan.ok" }), CONFIG, "stan"), { ok: 2, krytyczne: 1, uwaga: 1 }, "wybrany chip pokazuje liczby bez własnego filtra");
  assert.deepEqual(s.optionCounts(ITEMS, stan({ q: "caddy" }), CONFIG, "grupa"), { witryny: 1 });
});

test("porcje „Pokaż kolejne”: pierwsza porcja to krok, potem dokładane kroki aż do końca listy", () => {
  assert.equal(s.nextShown(0, 10, 25), 10);
  assert.equal(s.nextShown(10, 10, 25), 20);
  assert.equal(s.nextShown(20, 10, 25), 25);
  assert.equal(s.nextShown(0, 10, 4), 4);
});

test("tekst spokojnej grupy: wszystkie ocenione i w normie, część bez oceny, wszystkie bez oceny", () => {
  assert.deepEqual(m.groupCalmText(m.countStates([{ state: "ok" }, { state: "ok" }, { state: "ok" }])), { state: "ok", text: "Wszystko w normie." });
  assert.deepEqual(m.groupCalmText(m.countStates([{ state: "ok" }, { state: "neutralna" }, { state: "ok" }, { state: "neutralna" }])), { state: "neutralna", text: "Bez oceny: 2 z 4" });
  assert.deepEqual(m.groupCalmText(m.countStates([{ state: "neutralna" }, { state: "neutralna" }])), { state: "neutralna", text: "Bez oceny: 2 z 2" });
});
