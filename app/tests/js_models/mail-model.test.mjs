// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy logiki widoków Poczty bez DOM: wiersze i wymiary filtrów kont, domen, reguł i wiadomości, plany działań zbiorczych, adresy, opisy pól formularzy.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/mail/mail-model.js";

const MIB = 1048576;
function domeny() {
  const konto = (id, nazwa, domena, adresDomeny, o = {}) => ({
    id, adres: nazwa + "@" + adresDomeny, nazwa, opis: o.opis || null, domena_id: domena, administrator: !!o.administrator, rozmiar_b: o.rozmiar || 0, limit_b: o.limit || null,
    aliasy: o.aliasy || [], wylaczone: !!o.wylaczone, utworzono: "2026-08-18T16:17:22Z",
  });
  return [
    { id: "b", nazwa: "danaco-group.pl", wlaczona: true, opis: null, konta: [
      konto("a", "admin", "b", "danaco-group.pl", { administrator: true }), konto("f", "noreply", "b", "danaco-group.pl", { rozmiar: 24166 }),
      konto("k", "dariusz", "b", "danaco-group.pl", { rozmiar: 180 * MIB, aliasy: [{ nazwa: "postmaster", domena_id: "c", adres: "postmaster@danaco-core.pl", wlaczony: true }] })] },
    { id: "c", nazwa: "danaco-core.pl", wlaczona: true, opis: "Danaco Core", konta: [konto("j", "support", "c", "danaco-core.pl", { rozmiar: 4.5 * MIB, limit: 5 * MIB, opis: "Wsparcie" }), konto("w", "stary", "c", "danaco-core.pl", { wylaczone: true, rozmiar: 2 * 1024 * MIB })] },
    { id: "e", nazwa: "pusta.pl", wlaczona: false, opis: null, konta: [] },
  ];
}

test("karty strony: znana karta albo domyślna", () => {
  assert.equal(m.mailTab("domeny"), "domeny");
  assert.equal(m.mailTab("nie-ma"), "konta");
  assert.equal(m.mailTab(null), "konta");
  assert.equal(m.mailAccountTab("aliasy"), "aliasy");
  assert.equal(m.mailAccountTab("x"), "ustawienia");
});

test("adresy: domyślna karta bez parametru, adresy tras zostają", () => {
  assert.equal(m.mailAddress(), "#/poczta");
  assert.equal(m.mailAddress("konta"), "#/poczta");
  assert.equal(m.mailAddress("domeny"), "#/poczta?karta=domeny");
  assert.equal(m.mailAccountAddress("j"), "#/poczta/konto/j");
  assert.equal(m.mailAccountAddress("j", "aliasy"), "#/poczta/konto/j?karta=aliasy");
  assert.equal(m.mailDomainAddress("c"), "#/poczta/domena/c");
  assert.equal(m.mailMailboxAddress("j"), "#/poczta/skrzynka/j");
  assert.equal(m.mailMailboxAddress("j", "i1"), "#/poczta/skrzynka/j/i1");
  assert.equal(m.mailMailboxAddress("j", "i1", "m 1"), "#/poczta/skrzynka/j/i1/m%201");
  assert.equal(m.mailFilteredAddress("konta", "domena", "b"), "#/poczta?f=domena.b");
  assert.equal(m.mailFilteredAddress("domeny", "domena", "b"), "#/poczta?karta=domeny&f=domena.b");
  assert.equal(m.mailFilteredAddress("konta", "domena", "zły id"), "#/poczta");
});

test("stan konta: administrator, wyłączone, prawie pełne, aktywne (kolejność jak w dotychczasowej plakietce)", () => {
  const rows = m.mailAccountRows(domeny());
  const stan = Object.fromEntries(rows.map((r) => [r.id, r.state]));
  assert.deepEqual(stan, { a: "administrator", f: "aktywne", k: "aktywne", j: "prawie-pelne", w: "wylaczone" });
  assert.equal(m.mailAccountState({ administrator: true, wylaczone: true }), "administrator");
  assert.equal(m.mailAccountState({ limit_b: 100, rozmiar_b: 90 }), "prawie-pelne");
  assert.equal(m.mailAccountState({ limit_b: 100, rozmiar_b: 89 }), "aktywne");
});

test("rozmiar: przedziały i procent zajętości", () => {
  assert.equal(m.mailSizeBucket(0), "do-100-mib");
  assert.equal(m.mailSizeBucket(99 * MIB), "do-100-mib");
  assert.equal(m.mailSizeBucket(180 * MIB), "do-1-gib");
  assert.equal(m.mailSizeBucket(2 * 1024 * MIB), "ponad-1-gib");
  assert.equal(m.mailUsagePercent(4.5 * MIB, 5 * MIB), 90);
  assert.equal(m.mailUsagePercent(10, null), null);
});

test("wiersze kont: wszystkie domeny, domena konta, tekst do szukania z aliasami", () => {
  const rows = m.mailAccountRows(domeny());
  assert.equal(rows.length, 5);
  const dariusz = rows.find((r) => r.id === "k");
  assert.equal(dariusz.domainName, "danaco-group.pl");
  assert.equal(dariusz.aliases.length, 1);
  assert.ok(m.mailAccountText(dariusz).includes("postmaster@danaco-core.pl"));
  assert.equal(m.mailAccountById(domeny(), "j").address, "support@danaco-core.pl");
  assert.equal(m.mailAccountById(domeny(), "nie-ma"), null);
  assert.deepEqual(m.mailAccountRows(null), []);
});

test("wymiary filtrów kont: stan, domena (tylko dozwolone identyfikatory) i rozmiar", () => {
  const dims = m.mailAccountDimensions(domeny().concat([{ id: "zły id", nazwa: "x.pl", konta: [] }]));
  assert.deepEqual(dims.map((d) => d.id), ["stan", "domena", "rozmiar"]);
  assert.deepEqual(dims[1].options.map((o) => o.value), ["b", "c", "e"]);
  assert.deepEqual(dims[1].options.map((o) => o.label), ["@danaco-group.pl", "@danaco-core.pl", "@pusta.pl"]);
  const row = m.mailAccountRows(domeny()).find((r) => r.id === "w");
  assert.deepEqual(dims.map((d) => d.value(row)), ["wylaczone", "c", "ponad-1-gib"]);
});

test("wiersze domen: liczby kont, aliasów i zajęte miejsce", () => {
  const rows = m.mailDomainRows(domeny());
  assert.deepEqual(rows.map((r) => [r.id, r.accountCount, r.aliasCount, r.state, r.content]), [["b", 3, 1, "wlaczona", "z-kontami"], ["c", 2, 0, "wlaczona", "z-kontami"], ["e", 0, 0, "wylaczona", "puste"]]);
  assert.equal(rows[0].size, 24166 + 180 * MIB);
  assert.equal(m.mailDomainById(domeny(), "e").name, "pusta.pl");
  assert.equal(m.mailDomainDimensions().length, 3);
});

test("podsumowanie przeglądu", () => {
  assert.deepEqual(m.mailSummary(domeny()), { domains: 3, accounts: 5, size: 24166 + 180 * MIB + 4.5 * MIB + 2048 * MIB, disabled: 1 });
  assert.equal(m.mailCount(1, "konto", "konta", "kont"), "1 konto");
  assert.equal(m.mailCount(3, "konto", "konta", "kont"), "3 konta");
  assert.equal(m.mailCount(12, "konto", "konta", "kont"), "12 kont");
  assert.equal(m.mailCount(22, "konto", "konta", "kont"), "22 konta");
});

test("działania zbiorcze na kontach: administrator i konta w żądanym stanie są pominięte z powodem", () => {
  const rows = m.mailAccountRows(domeny());
  const wylacz = m.mailBulkAccountPlan("disable", rows);
  assert.deepEqual(wylacz.run.map((r) => r.id), ["f", "k", "j"]);
  assert.deepEqual(wylacz.skipped.map((s) => [s.row.id, s.reason]), [["a", "konto administracyjne"], ["w", "już wyłączone"]]);
  const wlacz = m.mailBulkAccountPlan("enable", rows);
  assert.deepEqual(wlacz.run.map((r) => r.id), ["w"]);
  assert.equal(wlacz.skipped.length, 4);
  const usun = m.mailBulkAccountPlan("delete", rows);
  assert.deepEqual(usun.run.map((r) => r.id), ["f", "k", "j", "w"]);
  assert.deepEqual(usun.skipped.map((s) => s.row.id), ["a"]);
  assert.equal(m.mailBulkAccountPlan("nieznane", rows).run.length, 0);
  assert.equal(m.mailSkippedText(usun.skipped, (r) => r.address), "admin@danaco-group.pl (konto administracyjne)");
});

test("działania zbiorcze na domenach: domeny z kontami są pominięte", () => {
  const plan = m.mailBulkDomainPlan(m.mailDomainRows(domeny()));
  assert.deepEqual(plan.run.map((r) => r.id), ["e"]);
  assert.deepEqual(plan.skipped.map((s) => [s.row.id, s.reason]), [["b", "ma jeszcze 3 konta"], ["c", "ma jeszcze 2 konta"]]);
});

function cloudflare() {
  return {
    dostepny: true,
    strefy: [
      { id: "z1", nazwa: "e-kancelaria.app", konto_id: "k1", routing: { wlaczony: true }, blad: null, catch_all: { wlaczona: false, akcja: "drop", cele: [] },
        reguly: [{ id: "r1", nazwa: "Kontakt", wlaczona: true, adres: "kontakt@e-kancelaria.app", akcja: "forward", cele: ["wlasciciel@example.pl"] }, { id: "r2", nazwa: "", wlaczona: false, adres: null, akcja: "drop", cele: [] }] },
      { id: "z2", nazwa: "inna.pl", konto_id: "k1", routing: null, blad: null, reguly: [] },
      { id: "z3", nazwa: "zablokowana.pl", konto_id: "k2", routing: null, blad: "Brak uprawnień", reguly: [] },
    ],
    adresy: [{ id: "t1", email: "wlasciciel@example.pl", zweryfikowany: true, konto_id: "k1" }, { id: "t2", email: "czeka@example.pl", zweryfikowany: false, konto_id: "k1" }, { id: "t3", email: "obcy@example.pl", zweryfikowany: true, konto_id: "k2" }],
  };
}

test("przekazywanie: reguły ze wszystkich stref, cel reguły i wymiary filtrów", () => {
  const rows = m.mailRuleRows(cloudflare());
  assert.deepEqual(rows.map((r) => [r.id, r.address, r.target, r.state, r.zoneName]), [
    ["r1", "kontakt@e-kancelaria.app", "→ wlasciciel@example.pl", "wlaczona", "e-kancelaria.app"], ["r2", "(wiele adresów)", "Odrzucana", "wylaczona", "e-kancelaria.app"]]);
  assert.ok(m.mailRuleText(rows[0]).includes("Kontakt"));
  assert.deepEqual(m.mailRuleDimensions(cloudflare()).map((d) => d.id), ["stan", "domena"]);
  assert.deepEqual(m.mailRuleRows({ dostepny: false, strefy: [{ reguly: [{}] }] }), []);
});

test("przekazywanie: strefy ze stanem przekazywania, adresy docelowe i potwierdzone cele strefy", () => {
  const strefy = m.mailZoneRows(cloudflare());
  assert.deepEqual(strefy.map((z) => [z.name, z.routing, z.level, z.rules, z.catchAll]), [
    ["e-kancelaria.app", "Przekazywanie włączone", "ok", 2, "nieobsługiwana"], ["inna.pl", "Stan nieznany", "neutralna", 0, null], ["zablokowana.pl", "Brak dostępu", "uwaga", 0, null]]);
  assert.deepEqual(m.mailAddressRows(cloudflare()).map((a) => [a.email, a.state]), [["wlasciciel@example.pl", "potwierdzony"], ["czeka@example.pl", "czeka"], ["obcy@example.pl", "potwierdzony"]]);
  assert.deepEqual(m.mailVerifiedTargets(cloudflare(), cloudflare().strefy[0]).map((a) => a.email), ["wlasciciel@example.pl"]);
});

test("foldery: nazwy ról po polsku, wybór folderu z adresu albo Odebrane", () => {
  const foldery = [{ id: "i1", nazwa: "Inbox", rola: "inbox" }, { id: "i3", nazwa: "Faktury", rola: null }, { id: "i2", nazwa: "Sent Items", rola: "sent" }];
  assert.deepEqual(foldery.map(m.mailFolderName), ["Odebrane", "Faktury", "Wysłane"]);
  assert.equal(m.mailPickFolder(foldery, "i3").nazwa, "Faktury");
  assert.equal(m.mailPickFolder(foldery, "nie-ma").id, "i1");
  assert.equal(m.mailPickFolder(foldery.slice(1), "nie-ma").id, "i3");
  assert.equal(m.mailPickFolder([], "x"), null);
});

test("wiadomości: wiersze, nadawca, stan, załącznik i zakres strony", () => {
  const strona = { razem: 120, pozycja: 50, wiadomosci: [
    { id: "m1", od: [{ nazwa: "Jan", adres: "jan@example.pl" }], temat: "Oferta", data: "2026-10-07T10:00:00Z", rozmiar_b: 1200, nieprzeczytana: true, zalaczniki: true },
    { id: "m2", od: [{ nazwa: null, adres: "a@example.pl" }], temat: "", data: "2026-10-06T10:00:00Z", rozmiar_b: 300, nieprzeczytana: false, zalaczniki: false }] };
  const rows = m.mailMessageRows(strona);
  assert.deepEqual(rows.map((r) => [r.id, r.subject, r.from, r.readState, r.attachmentState]), [["m1", "Oferta", "Jan", "nieprzeczytane", "z-zalacznikiem"], ["m2", "(bez tematu)", "a@example.pl", "przeczytane", "bez-zalacznika"]]);
  assert.deepEqual(m.mailPageRange(strona), { from: 51, to: 52, total: 120, newer: 0, older: 52 });
  assert.deepEqual(m.mailPageRange({ razem: 2, pozycja: 0, wiadomosci: strona.wiadomosci }), { from: 1, to: 2, total: 2, newer: null, older: null });
  assert.deepEqual(m.mailPageRange({ razem: 0, pozycja: 0, wiadomosci: [] }), { from: 0, to: 0, total: 0, newer: null, older: null });
  assert.equal(m.mailPersons([{ nazwa: "Jan", adres: "jan@example.pl" }, { nazwa: null, adres: "b@example.pl" }]), "Jan <jan@example.pl>, b@example.pl");
  assert.equal(m.mailPersons([]), "");
  assert.deepEqual(m.mailMessageDimensions().map((d) => d.id), ["stan", "zalacznik"]);
});

test("limit w MiB: puste to brak limitu, liczba dodatnia to bajty, reszta to błąd", () => {
  assert.equal(m.mibToBytes(""), null);
  assert.equal(m.mibToBytes(null), null);
  assert.equal(m.mibToBytes("25"), 26214400);
  assert.equal(m.mibToBytes("2,5"), 2621440);
  assert.equal(m.mibToBytes(10), 10485760);
  assert.ok(Number.isNaN(m.mibToBytes("abc")));
  assert.ok(Number.isNaN(m.mibToBytes(0)));
  assert.equal(m.bytesToMib(5 * MIB), 5);
  assert.equal(m.bytesToMib(null), null);
});

test("formularze: pola, wymagane i walidacja własna", () => {
  const konto = m.mailAccountFormSections(domeny())[0].fields;
  assert.deepEqual(konto.map((f) => f.id), ["name", "domain", "description", "limit", "password"]);
  assert.deepEqual(konto.find((f) => f.id === "domain").options.map((o) => o.value), ["b", "c", "e"]);
  const limit = konto.find((f) => f.id === "limit");
  assert.equal(limit.validate(null), null);
  assert.equal(limit.validate(25), null);
  assert.match(limit.validate(0), /większą od zera/);
  const haslo = konto.find((f) => f.id === "password");
  assert.equal(haslo.validate(""), null);
  assert.equal(haslo.validate("dlugie-haslo-12345"), null);
  assert.match(haslo.validate("krótkie"), /12 do 128/);
  const domena = m.mailDomainFormSections()[0].fields[0];
  assert.ok(domena.pattern.test("przyklad.pl"));
  assert.ok(!domena.pattern.test("zła domena"));
  assert.deepEqual(m.mailSettingsFormSections().map((s) => s.id), ["limit", "password"]);
  assert.deepEqual(m.mailAliasFormSections(domeny())[0].fields.map((f) => f.id), ["name", "domain"]);
  assert.equal(m.mailTargetFormSections()[0].fields[0].type, "email");
});

test("formularz reguły: przełącznik na każdy potwierdzony adres i wymóg co najmniej jednego", () => {
  const strefa = cloudflare().strefy[0];
  const cele = m.mailVerifiedTargets(cloudflare(), strefa).concat([{ id: "t9", email: "drugi@example.pl" }]);
  const sekcje = m.mailRuleFormSections(cloudflare().strefy, cele);
  assert.deepEqual(sekcje.map((s) => s.id), ["rule", "targets"]);
  const przelaczniki = sekcje[1].fields;
  assert.deepEqual(przelaczniki.map((f) => f.id), ["target-t1", "target-t9"]);
  assert.ok(przelaczniki.every((f) => f.type === "switch"));
  assert.match(przelaczniki[0].validate(false, { "target-t1": false, "target-t9": false }), /co najmniej jeden/);
  assert.equal(przelaczniki[0].validate(false, { "target-t1": false, "target-t9": true }), null);
  assert.equal(przelaczniki[1].validate, undefined);
  assert.equal(m.mailRuleFormSections(cloudflare().strefy, [])[1].fields.length, 0);
});

test("stan formularza bez klocka: zmienione pola, brudny formularz i przywrócenie wartości", () => {
  const form = { values: { a: "x", b: 1, c: null }, initial: { a: "x", b: 2, c: undefined }, touched: { a: true }, errors: { b: "źle" }, generation: 3 };
  assert.deepEqual(m.mailChangedIds(form), ["b"]);
  assert.equal(m.mailIsDirty(form), true);
  m.mailResetForm(form);
  assert.deepEqual(form.values, { a: "x", b: 2, c: undefined });
  assert.deepEqual([form.touched, form.errors, form.generation], [{}, {}, 4]);
  assert.equal(m.mailIsDirty(form), false);
});
