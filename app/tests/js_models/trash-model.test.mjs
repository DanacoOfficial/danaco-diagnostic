// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy porcji listy Kosza bez DOM: treść żądania, scalanie porcji, koniec listy, zmiana szukania, błędy i opis „N najnowszych z M”.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/trash/trash-model.js";

function entries(from, to) {
  const list = [];
  for (let i = from; i <= to; i += 1) list.push({ sciezka: "/trash/wpis-" + i, nazwa: "plik-" + i });
  return list;
}

/* Zastępnik usługi: lista 250 wpisów od najnowszych; odpowiada jak `kosz_wpisy.lista` (total, has_more, offset, limit, before). */
function fakeService(total, calls) {
  return async (url, body, timeoutMs) => {
    calls.push({ url, body, timeoutMs });
    const offset = body.offset || 0;
    const limit = body.limit || total;
    const wpisy = entries(offset + 1, Math.min(total, offset + limit));
    return { ok: true, dane: { ok: true, dostepny: true, wpisy, total, has_more: body.limit ? offset + wpisy.length < total : false, offset, limit: body.limit || null, before: body.before || "2026-10-22T10:00:00Z", szukaj: body.szukaj || null, obcieto: false } };
  };
}

test("treść żądania bez limitu to dotychczasowa lista", () => {
  assert.deepEqual(m.trashPortionBody("danaco-server"), { serwer: "danaco-server" });
  assert.deepEqual(m.trashPortionBody("danaco-server", { search: "raport" }), { serwer: "danaco-server", szukaj: "raport" });
});

test("treść żądania porcji: limit i offset w granicach, pusty before pomijany", () => {
  assert.deepEqual(m.trashPortionBody("s", { limit: 100, offset: 0, before: "" }), { serwer: "s", limit: 100 });
  assert.deepEqual(m.trashPortionBody("s", { limit: 100, offset: 200, before: "2026-10-22T10:00:00Z", search: "x" }), { serwer: "s", szukaj: "x", limit: 100, offset: 200, before: "2026-10-22T10:00:00Z" });
  assert.equal(m.trashPortionBody("s", { limit: 9999 }).limit, m.TRASH_PORTION_MAX);
  assert.equal(m.trashPortionBody("s", { limit: 0 }).limit, 1);
  assert.equal(m.trashPortionBody("s", { limit: 10, offset: -4 }).offset, undefined);
  assert.equal(m.trashPortionBody("s", { limit: "10" }).limit, undefined);
});

test("pierwsza porcja i kolejne składają się na całą listę bez powtórzeń", async () => {
  const calls = [];
  const post = fakeService(250, calls);
  const first = await m.trashPortionLoad(post, "danaco-server", null, {});
  assert.equal(first.ok, true);
  assert.equal(first.fetched, true);
  assert.deepEqual(calls[0].body, { serwer: "danaco-server", limit: 100 });
  assert.equal(calls[0].url, "/api/kosz/lista");
  assert.equal(first.data.loaded, 100);
  assert.equal(m.trashPortionHasMore(first.data), true);
  assert.equal(m.trashPortionText(first.data), "100 najnowszych z 250");
  const second = await m.trashPortionLoad(post, "danaco-server", first.data, {});
  assert.deepEqual(calls[1].body, { serwer: "danaco-server", limit: 100, offset: 100, before: "2026-10-22T10:00:00Z" });
  assert.equal(second.data.loaded, 200);
  const third = await m.trashPortionLoad(post, "danaco-server", second.data, {});
  assert.equal(third.data.loaded, 250);
  assert.equal(m.trashPortionHasMore(third.data), false);
  assert.equal(m.trashPortionText(third.data), "Wszystkie: 250");
  assert.deepEqual(third.data.wpisy.map((x) => x.nazwa), entries(1, 250).map((x) => x.nazwa));
});

test("na końcu listy kolejna porcja nie wysyła żądania", async () => {
  const calls = [];
  const post = fakeService(30, calls);
  const first = await m.trashPortionLoad(post, "s", null, {});
  assert.equal(first.data.loaded, 30);
  const again = await m.trashPortionLoad(post, "s", first.data, {});
  assert.deepEqual([again.ok, again.fetched, again.data === first.data, calls.length], [true, false, true, 1]);
});

test("ostatnia porcja jest krótsza, gdy lista sięga tylko 5000 wpisów", async () => {
  const calls = [];
  const post = fakeService(9000, calls);
  let data = null;
  for (let i = 0; i < 60; i += 1) {
    const r = await m.trashPortionLoad(post, "s", data, { limit: 500 });
    data = r.data;
    if (!r.fetched) break;
  }
  assert.equal(data.loaded, m.TRASH_PORTION_REACH);
  assert.equal(calls[calls.length - 1].body.offset + calls[calls.length - 1].body.limit, m.TRASH_PORTION_REACH);
  assert.equal(calls.length, 10);
});

test("zmiana szukanego tekstu zaczyna listę od początku", async () => {
  const calls = [];
  const post = fakeService(250, calls);
  const first = await m.trashPortionLoad(post, "s", null, {});
  const searched = await m.trashPortionLoad(post, "s", first.data, { search: "raport" });
  assert.deepEqual(calls[1].body, { serwer: "s", szukaj: "raport", limit: 100 });
  assert.equal(searched.data.loaded, 100);
  const next = await m.trashPortionLoad(post, "s", searched.data, {});
  assert.equal(calls[2].body.szukaj, "raport");
  assert.equal(calls[2].body.offset, 100);
  assert.equal(next.data.loaded, 200);
});

test("powtórzone wpisy z kolejnych porcji są pomijane", () => {
  const merged = m.trashPortionMerge({ wpisy: entries(1, 3) }, { wpisy: entries(3, 5), total: 5 });
  assert.deepEqual(merged.wpisy.map((x) => x.nazwa), ["plik-1", "plik-2", "plik-3", "plik-4", "plik-5"]);
  assert.equal(merged.loaded, 5);
  assert.equal(m.trashPortionMerge(null, null).loaded, 0);
});

test("błąd usługi wraca z komunikatem i kodem, a lista na ekranie zostaje", async () => {
  const bad = async () => ({ ok: false, blad: "Limit musi być liczbą.", kod: "zle-zadanie" });
  assert.deepEqual(await m.trashPortionLoad(bad, "s", null, {}), { ok: false, error: "Limit musi być liczbą.", code: "zle-zadanie" });
  const silent = async () => ({ ok: false });
  const r = await m.trashPortionLoad(silent, "s", null, {});
  assert.equal(r.ok, false);
  assert.match(r.error, /kolejnych wpisów kosza/);
});

test("opis liczby wpisów: formy liczebnika, brak wpisów, nieznana liczba", () => {
  const text = (loaded, total, more) => m.trashPortionText({ wpisy: entries(1, loaded), total, has_more: more });
  assert.equal(text(1, 9, true), "1 najnowszy z 9");
  assert.equal(text(3, 9, true), "3 najnowsze z 9");
  assert.equal(text(12, 99, true), "12 najnowszych z 99");
  assert.equal(text(22, 99, true), "22 najnowsze z 99");
  assert.equal(text(5, 5, false), "Wszystkie: 5");
  assert.equal(text(5, undefined, true), "5 najnowszych");
  assert.equal(m.trashPortionText({ wpisy: [], total: 0 }), "Brak wpisów");
  assert.equal(m.trashPortionText(null), "Brak wpisów");
});

test("kosz niedostępny nie zapowiada dalszych wpisów", () => {
  assert.equal(m.trashPortionHasMore({ dostepny: false, has_more: true }), false);
  assert.equal(m.trashPortionHasMore(null), false);
});
