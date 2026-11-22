// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy porcji wpisów Dzienników bez DOM: parametry odczytu (limit, offset, before zamiast strona i kotwica), scalanie, koniec zasięgu, błędy i opis „N najnowszych z M”.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/logs/logs-model.js";

function lines(from, to) {
  const list = [];
  for (let i = from; i <= to; i += 1) list.push({ czas: "2026-10-22T09:00:00Z", poziom: "info", zrodlo: "system", tekst: "wpis " + i });
  return list;
}

/* Zastępnik usługi: `dostepne` wpisów od najnowszych; odpowiada jak `dziennik_systemowy.odczytaj` (has_more do 2000, before = kotwica). */
function fakeService(available, calls) {
  return async (url, body, timeoutMs) => {
    calls.push({ url, body, timeoutMs });
    const p = body.parametry;
    const offset = p.offset || 0;
    const end = Math.min(available, offset + p.limit);
    return { ok: true, dane: { ok: true, wpisy: lines(offset + 1, end), has_more: end < available && end < 2000, offset, limit: p.limit, before: p.before || "2026-10-22T10:00:00Z", kotwica: p.before || "2026-10-22T10:00:00Z", total: null } };
  };
}

const BASE = { przedzial: "6h", poziom: 7, jednostka: "ssh.service", strona: 3, kotwica: "2026-10-22T08:00:00Z" };

test("parametry porcji zastępują stronę i kotwicę, a zakres z formularza zostaje", () => {
  assert.deepEqual(m.logsPortionParams(BASE, {}), { przedzial: "6h", poziom: 7, jednostka: "ssh.service", limit: 100 });
  assert.deepEqual(m.logsPortionParams(BASE, { limit: 50, offset: 100, before: "2026-10-22T10:00:00Z" }), { przedzial: "6h", poziom: 7, jednostka: "ssh.service", limit: 50, offset: 100, before: "2026-10-22T10:00:00Z" });
  assert.deepEqual(m.logsPortionParams({ przedzial: "dowolny", od: "2026-10-01T00:00:00Z", do: null, szukaj: undefined }, {}), { przedzial: "dowolny", od: "2026-10-01T00:00:00Z", limit: 100 });
  assert.equal(m.logsPortionParams({}, { limit: 99999 }).limit, m.LOGS_PORTION_MAX);
  assert.equal(m.logsPortionParams({}, { limit: 0 }).limit, 1);
  assert.equal(m.logsPortionParams(null, null).limit, 100);
});

test("treść żądania odczytu dziennika", () => {
  assert.deepEqual(m.logsPortionBody("danaco-nexus", { przedzial: "1h", poziom: 7 }, { limit: 100 }), { serwer: "danaco-nexus", odczyt: "dziennik", parametry: { przedzial: "1h", poziom: 7, limit: 100 } });
});

test("kolejne porcje obejmują ten sam przedział i składają się na listę", async () => {
  const calls = [];
  const post = fakeService(250, calls);
  const first = await m.logsPortionLoad(post, "s", BASE, null, {});
  assert.deepEqual([first.ok, first.fetched, first.data.loaded], [true, true, 100]);
  assert.equal(calls[0].url, "/api/zarzadzanie/odczyt");
  assert.equal(calls[0].body.parametry.before, undefined);
  assert.equal(m.logsPortionText(first.data), "100 najnowszych");
  const second = await m.logsPortionLoad(post, "s", BASE, first.data, {});
  assert.deepEqual(calls[1].body.parametry, { przedzial: "6h", poziom: 7, jednostka: "ssh.service", limit: 100, offset: 100, before: "2026-10-22T10:00:00Z" });
  const third = await m.logsPortionLoad(post, "s", BASE, second.data, {});
  assert.equal(third.data.loaded, 250);
  assert.equal(m.logsPortionHasMore(third.data), false);
  assert.equal(m.logsPortionText(third.data), "Wszystkie: 250");
  assert.deepEqual(third.data.wpisy.map((x) => x.tekst), lines(1, 250).map((x) => x.tekst));
});

test("na końcu listy kolejna porcja nie wysyła żądania", async () => {
  const calls = [];
  const post = fakeService(40, calls);
  const first = await m.logsPortionLoad(post, "s", BASE, null, {});
  const again = await m.logsPortionLoad(post, "s", BASE, first.data, {});
  assert.deepEqual([again.ok, again.fetched, again.data === first.data, calls.length], [true, false, true, 1]);
});

test("lista sięga 2000 wpisów, ostatnia porcja jest krótsza", async () => {
  const calls = [];
  const post = fakeService(5000, calls);
  let data = null;
  for (let i = 0; i < 30; i += 1) {
    const r = await m.logsPortionLoad(post, "s", BASE, data, { limit: 500 });
    data = r.data;
    if (!r.fetched) break;
  }
  assert.equal(data.loaded, m.LOGS_PORTION_REACH);
  assert.equal(calls.length, 4);
  const last = calls[calls.length - 1].body.parametry;
  assert.equal(last.offset + last.limit, m.LOGS_PORTION_REACH);
  const short = await m.logsPortionLoad(fakeService(5000, []), "s", BASE, Object.assign({}, data, { has_more: true, wpisy: lines(1, 1990) }), {});
  assert.equal(short.fetched, true);
});

test("starsza odpowiedź ze stronami (jest_wiecej, kotwica) też pozwala doczytać", async () => {
  const calls = [];
  const post = fakeService(300, calls);
  const previous = { wpisy: lines(1, 100), jest_wiecej: true, kotwica: "2026-10-22T07:00:00Z" };
  assert.equal(m.logsPortionHasMore(previous), true);
  await m.logsPortionLoad(post, "s", BASE, previous, {});
  assert.deepEqual([calls[0].body.parametry.offset, calls[0].body.parametry.before], [100, "2026-10-22T07:00:00Z"]);
});

test("błąd usługi wraca z komunikatem i kodem", async () => {
  const bad = async () => ({ ok: false, blad: "Numer strony musi być od 1 do 20.", kod: "zle-zadanie" });
  assert.deepEqual(await m.logsPortionLoad(bad, "s", BASE, null, {}), { ok: false, error: "Numer strony musi być od 1 do 20.", code: "zle-zadanie" });
  const r = await m.logsPortionLoad(async () => null, "s", BASE, null, {});
  assert.equal(r.ok, false);
  assert.match(r.error, /kolejnych wpisów dziennika/);
});

test("opis liczby wpisów: znana liczba trafień, nieznana, cały przedział, brak wpisów", () => {
  assert.equal(m.logsPortionText({ wpisy: lines(1, 100), has_more: true, total: 183 }), "100 najnowszych z 183");
  assert.equal(m.logsPortionText({ wpisy: lines(1, 3), has_more: true, total: null }), "3 najnowsze");
  assert.equal(m.logsPortionText({ wpisy: lines(1, 1), has_more: true }), "1 najnowszy");
  assert.equal(m.logsPortionText({ wpisy: lines(1, 8), has_more: false, total: null }), "Wszystkie: 8");
  assert.equal(m.logsPortionText({ wpisy: [], has_more: false }), "Brak wpisów");
});

test("scalanie nie zmienia poprzedniej odpowiedzi", () => {
  const previous = { wpisy: lines(1, 2) };
  const merged = m.logsPortionMerge(previous, { wpisy: lines(3, 4), has_more: false });
  assert.equal(previous.wpisy.length, 2);
  assert.equal(merged.loaded, 4);
  assert.equal(m.logsPortionMerge(null, undefined).loaded, 0);
});
