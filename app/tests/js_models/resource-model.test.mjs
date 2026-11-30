// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy modelu zasobu z danymi bez DOM: maszyna stanów, odrzucanie spóźnionych odpowiedzi, wiek danych i komunikaty (etap B1).
// Testy modelu zasobu z danymi bez DOM: maszyna stanów, odrzucanie spóźnionych odpowiedzi, wiek danych i komunikaty.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as r from "../../template/common/resource-model.js";
import { MESSAGES } from "../../template/common/labels.js";

test("nowy zasób jest bezczynny, a dane początkowe dają ready albo empty", () => {
  assert.equal(r.createResource().state, "idle");
  assert.equal(r.createResource({ data: [1] }).state, "ready");
  assert.equal(r.createResource({ data: [] }).state, "empty");
  assert.equal(r.createResource({ data: { a: 1 } }).state, "ready");
  assert.equal(r.createResource({ data: {} }).state, "empty");
});

test("pierwsze pobranie to loading, kolejne z danymi to refreshing, a wynik ustawia ready albo empty", () => {
  const res = r.createResource();
  const first = r.beginLoad(res);
  assert.equal(res.state, "loading");
  assert.equal(r.resolveLoad(res, first, [1, 2], 1000), true);
  assert.deepEqual([res.state, res.fetchedAt, res.error], ["ready", 1000, null]);
  const second = r.beginLoad(res);
  assert.equal(res.state, "refreshing");
  assert.deepEqual(res.data, [1, 2], "stare dane zostają na czas odświeżania");
  r.resolveLoad(res, second, [], 2000);
  assert.equal(res.state, "empty");
});

test("błąd zachowuje stare dane, zapisuje powód bez końcowej kropki i pozwala pobrać ponownie", () => {
  const res = r.createResource({ data: ["a"], fetchedAt: 5000 });
  const id = r.beginLoad(res);
  assert.equal(r.rejectLoad(res, id, new Error("Usługa nie odpowiada.")), true);
  assert.equal(res.state, "error");
  assert.equal(res.error.message, "Usługa nie odpowiada");
  assert.deepEqual(res.data, ["a"]);
  assert.equal(MESSAGES.loadFailed("listę usług", res.error.message), "Nie udało się pobrać listę usług: Usługa nie odpowiada.");
  const again = r.beginLoad(res);
  assert.equal(res.state, "refreshing");
  r.resolveLoad(res, again, ["b"], 6000);
  assert.deepEqual([res.state, res.error], ["ready", null]);
});

test("powód błędu: wyjątek, tekst, obiekt z komunikatem i brak powodu", () => {
  assert.equal(r.errorReason(new Error("Brak dostępu")), "Brak dostępu");
  assert.equal(r.errorReason("Czas minął."), "Czas minął");
  assert.equal(r.errorReason({ komunikat: "Zła sesja" }), "Zła sesja");
  assert.equal(r.errorReason(null), "brak odpowiedzi");
  assert.equal(r.errorReason(new Error("  ")), "brak odpowiedzi");
});

test("spóźniona odpowiedź nie nadpisuje nowszej ani stanu offline", () => {
  const res = r.createResource();
  const old = r.beginLoad(res);
  const fresh = r.beginLoad(res);
  assert.equal(r.resolveLoad(res, old, ["stare"], 1), false);
  assert.equal(res.state, "loading");
  assert.equal(r.resolveLoad(res, fresh, ["nowe"], 2), true);
  const pending = r.beginLoad(res);
  r.goOffline(res);
  assert.equal(r.resolveLoad(res, pending, ["spóźnione"], 3), false);
  assert.deepEqual([res.state, res.data], ["offline", ["nowe"]]);
});

test("offline zostawia dane, a powrót połączenia przywraca stan zgodny z danymi", () => {
  const withData = r.createResource({ data: ["x"] });
  r.goOffline(withData);
  assert.equal(withData.state, "offline");
  r.goOnline(withData);
  assert.equal(withData.state, "ready");
  const empty = r.createResource();
  r.goOffline(empty);
  r.goOnline(empty);
  assert.equal(empty.state, "idle");
  const notOffline = r.createResource({ data: [] });
  r.goOnline(notOffline);
  assert.equal(notOffline.state, "empty", "goOnline nie zmienia zasobu, który nie jest offline");
});

test("wiek danych: sekundy, minuty, godziny, dni; brak pobrania daje null", () => {
  const res = r.createResource();
  assert.equal(r.dataAge(res, 10000), null);
  res.fetchedAt = 1000;
  assert.equal(r.dataAge(res, 9000), "dane sprzed 8 s");
  assert.equal(r.dataAge(res, 1000 + 3 * 60 * 1000 + 5), "dane sprzed 3 min");
  assert.equal(r.dataAge(res, 1000 + 2 * 3600 * 1000), "dane sprzed 2 godz.");
  assert.equal(r.dataAge(res, 1000 + 3 * 86400 * 1000), "dane sprzed 3 dni");
});

test("komunikaty zasobu: wczytywanie, brak danych i błąd", () => {
  assert.equal(MESSAGES.loading("listę usług"), "Wczytuję listę usług…");
  assert.equal(MESSAGES.empty("usług"), "Brak usług");
});

test("loadResource: stany po drodze, wynik, błąd i brak powtórzenia trwającego pobrania", async () => {
  const res = r.createResource();
  const seen = [];
  const onChange = (x) => seen.push(x.state);
  let calls = 0;
  const fetcher = async () => { calls += 1; return ["a"]; };
  const first = r.loadResource(res, fetcher, { onChange, now: () => 42 });
  const second = r.loadResource(res, fetcher, { onChange });
  assert.equal(first, second, "trwające pobranie nie jest powtarzane");
  await first;
  assert.deepEqual(seen, ["loading", "ready"]);
  assert.equal(calls, 1);
  assert.equal(res.fetchedAt, 42);
  await r.loadResource(res, async () => { throw new Error("Błąd sieci"); }, { onChange });
  assert.deepEqual([res.state, res.error.message], ["error", "Błąd sieci"]);
  assert.deepEqual(res.data, ["a"]);
  assert.equal(res.pending, null);
});

test("bindResource: reload pobiera od nowa nawet przy trwającym pobraniu", async () => {
  const res = r.createResource();
  let n = 0;
  r.bindResource(res, async () => { n += 1; return [n]; });
  await res.reload();
  await res.reload();
  assert.deepEqual(res.data, [2]);
});

test("świeżość zasobu dla wskaźnika szkieletu: źródło i połączenie", () => {
  const res = r.createResource({ data: [1], fetchedAt: 7, source: "auto" });
  assert.deepEqual(r.resourceFreshness(res), { at: 7, source: "auto", connected: true });
  r.goOffline(res);
  assert.equal(r.resourceFreshness(res).connected, false);
});
