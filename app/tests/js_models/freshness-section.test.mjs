// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy reguły wskaźnika świeżości sekcji względem strony bez DOM (D-1.1): własny wskaźnik tylko przy różnicy > 60 s albo błędzie odczytu.
// Testy reguły wskaźnika świeżości sekcji względem strony bez DOM: własny wskaźnik tylko przy różnicy > 60 s albo błędzie odczytu.
import { test } from "node:test";
import assert from "node:assert/strict";
import { SECTION_FRESHNESS_DIFF_MS, referenceTime, showOwnFreshness } from "../../template/common/freshness-model.js";
import { createResource, resourceFreshness } from "../../template/common/resource-model.js";

test("próg różnicy to 60 s", () => {
  assert.equal(SECTION_FRESHNESS_DIFF_MS, 60000);
});

test("odczyt sekcji bliski odczytowi strony nie ma własnego wskaźnika (granica 60 s włącznie)", () => {
  const base = 1_000_000;
  assert.equal(showOwnFreshness({ ownAt: base, referenceAt: base }), false);
  assert.equal(showOwnFreshness({ ownAt: base - 59000, referenceAt: base }), false);
  assert.equal(showOwnFreshness({ ownAt: base - 60000, referenceAt: base }), false);
  assert.equal(showOwnFreshness({ ownAt: base + 60000, referenceAt: base }), false);
});

test("różnica większa niż 60 s w obie strony daje własny wskaźnik", () => {
  const base = 1_000_000;
  assert.equal(showOwnFreshness({ ownAt: base - 60001, referenceAt: base }), true);
  assert.equal(showOwnFreshness({ ownAt: base + 60001, referenceAt: base }), true);
  assert.equal(showOwnFreshness({ ownAt: base - 5 * 60000, referenceAt: base }), true);
});

test("błąd odczytu sekcji zawsze daje własny wskaźnik, także przy zgodnych czasach", () => {
  assert.equal(showOwnFreshness({ ownAt: 5, referenceAt: 5, error: true }), true);
  assert.equal(showOwnFreshness({ ownAt: 5, referenceAt: 5, error: false }), false);
});

test("brak któregokolwiek czasu to własny wskaźnik (nie ma z czym porównać)", () => {
  assert.equal(showOwnFreshness({ ownAt: null, referenceAt: 5 }), true);
  assert.equal(showOwnFreshness({ ownAt: 5, referenceAt: null }), true);
  assert.equal(showOwnFreshness({ ownAt: undefined, referenceAt: undefined }), true);
  assert.equal(showOwnFreshness({ ownAt: NaN, referenceAt: 5 }), true);
});

test("własny próg można podać, a zły próg wraca do 60 s", () => {
  assert.equal(showOwnFreshness({ ownAt: 0, referenceAt: 10000, limitMs: 5000 }), true);
  assert.equal(showOwnFreshness({ ownAt: 0, referenceAt: 10000, limitMs: 20000 }), false);
  assert.equal(showOwnFreshness({ ownAt: 0, referenceAt: 59000, limitMs: "dużo" }), false);
});

test("czas odniesienia: \"page\" to czas strony, zasób daje fetchedAt, opis świeżości daje at, reszta to null", () => {
  assert.equal(referenceTime("page", 123), 123);
  assert.equal(referenceTime("page", null), null);
  assert.equal(referenceTime("page", undefined), null);
  assert.equal(referenceTime({ fetchedAt: 77 }, 123), 77);
  assert.equal(referenceTime({ at: 88 }, 123), 88);
  assert.equal(referenceTime({ fetchedAt: null, at: 88 }, 123), 88);
  assert.equal(referenceTime({}, 123), null);
  assert.equal(referenceTime(null, 123), null);
  assert.equal(referenceTime("inne", 123), null);
});

test("zasób ready jest porównywany z zasobem strony tak samo jak opis świeżości (zgodnie z printerSection drukarki)", () => {
  const page = createResource();
  page.state = "ready";
  page.fetchedAt = 1_000_000;
  const own = createResource();
  own.state = "ready";
  own.fetchedAt = 1_030_000;
  assert.equal(showOwnFreshness({ ownAt: own.fetchedAt, referenceAt: referenceTime(page, null), error: own.state === "error" }), false);
  assert.equal(showOwnFreshness({ ownAt: own.fetchedAt, referenceAt: referenceTime(resourceFreshness(page), null), error: own.state === "error" }), false);
  own.fetchedAt = 1_200_000;
  assert.equal(showOwnFreshness({ ownAt: own.fetchedAt, referenceAt: referenceTime(page, null), error: false }), true);
  own.state = "error";
  own.fetchedAt = 1_000_000;
  assert.equal(showOwnFreshness({ ownAt: own.fetchedAt, referenceAt: referenceTime(page, null), error: own.state === "error" }), true);
});
