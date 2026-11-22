// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy modelu kolejki przygotowanych napraw bez DOM (components/repair-queue/repair-queue-model.js): spłaszczanie sekcji stanu, szukanie, sortowanie, „Cofnij”, opisy kontroli i blokada zbiorcza.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/repair-queue/repair-queue-model.js";

const pozycja = (id, opcje = {}) => ({
  id, server: opcje.server || "danaco-nexus", name: opcje.name || "Uruchom usługę", problem: opcje.problem || "Usługa się zatrzymała.", kind: opcje.kind || "usluga", state: opcje.state || "ready",
  prepared_at: opcje.prepared_at || "2026-10-21T06:00:00Z", plan: opcje.plan || { command: "systemctl start x.service", verify: [{ name: "ActiveState", expected: "active", settle_s: 5, deadline_s: 30 }], risk: opcje.risk || "niskie",
    undo: opcje.undo === undefined ? { action: "zatrzymaj-usluge", target: {}, description: "Zatrzymanie usługi." } : opcje.undo, undo_reason: opcje.undo_reason || null },
  run: opcje.run || null, undo_run: opcje.undo_run || null, withdrawn_reason: opcje.withdrawn_reason || null,
});

const sekcja = (opcje = {}) => ({ enabled: true, ready: [], running: [], recent: [], ...opcje });

test("sekcja wyłączona albo bez pól nie daje pozycji, a włączona spłaszcza grupy z oznaczeniem grupy", () => {
  assert.deepEqual(m.pozycjeSekcji(null), []);
  assert.deepEqual(m.pozycjeSekcji({ enabled: false, ready: [pozycja("a")] }), []);
  const lista = m.pozycjeSekcji(sekcja({ ready: [pozycja("a")], running: [pozycja("b", { state: "running" })], recent: [pozycja("c", { state: "verified" })] }));
  assert.deepEqual(lista.map((p) => [p.id, p.grupa]), [["a", "ready"], ["b", "running"], ["c", "recent"]]);
});

test("pozycja bez identyfikatora jest pomijana, a brak planu daje pusty plan", () => {
  const lista = m.pozycjeSekcji(sekcja({ ready: [{ name: "x" }, { id: "bez-planu", server: "s" }, null, "tekst"] }));
  assert.equal(lista.length, 1);
  assert.deepEqual(lista[0].plan, {});
});

test("pozycje serwerów dostają nazwę serwera, gdy dane jej nie mają", () => {
  const lista = m.pozycjeSerwerow([{ nazwa: "a", sekcja: sekcja({ ready: [{ id: "1", plan: {} }] }) }, { nazwa: "b", sekcja: sekcja({ ready: [pozycja("2", { server: "b" })] }) }, { nazwa: "c", sekcja: null }]);
  assert.deepEqual(lista.map((p) => [p.id, p.server]), [["1", "a"], ["2", "b"]]);
});

test("ryzyko nieznane albo brakujące liczy się jako średnie", () => {
  assert.equal(m.ryzykoPozycji(pozycja("a", { risk: "wysokie" })), "wysokie");
  assert.equal(m.ryzykoPozycji({ plan: { risk: "dziwne" } }), "srednie");
  assert.equal(m.ryzykoPozycji({}), "srednie");
});

test("tekst do szukania: nazwa, problem, serwer i polecenie; brak planu nie psuje", () => {
  const tekst = m.tekstPozycji(pozycja("2", { server: "danaco-server", kind: "kontener", name: "Restart kontenera" }));
  assert.ok(tekst.includes("Restart kontenera") && tekst.includes("danaco-server") && tekst.includes("systemctl start x.service") && tekst.includes("Usługa się zatrzymała."));
  assert.equal(m.tekstPozycji({ id: "x" }), "");
});

test("sortowanie: od najnowszej, remis rozstrzyga identyfikator, wejście bez zmian", () => {
  const lista = [
    pozycja("a", { prepared_at: "2026-10-21T06:00:00Z" }), pozycja("b", { prepared_at: "2026-10-21T06:05:00Z" }),
    pozycja("c", { prepared_at: "2026-10-21T06:03:00Z" }), pozycja("d", { prepared_at: "2026-10-21T06:03:00Z" }),
  ];
  assert.deepEqual(m.sortujPozycje(lista).map((p) => p.id), ["b", "c", "d", "a"]);
  assert.deepEqual(lista.map((p) => p.id), ["a", "b", "c", "d"], "sortowanie nie zmienia wejścia");
});

test("opcje wymiaru filtra: różne wartości po nazwie albo w podanej kolejności, bez pustych", () => {
  const lista = [pozycja("1"), pozycja("2"), pozycja("3", { kind: "kontener" }), { id: "4", plan: {} }];
  assert.deepEqual(m.opcjeWymiaru(lista, (p) => p.kind, m.etykietaRodzaju), [{ value: "kontener", label: "Kontener" }, { value: "usluga", label: "Usługa" }]);
  assert.deepEqual(m.opcjeWymiaru(lista, (p) => p.kind, m.etykietaRodzaju, (a, b) => b.localeCompare(a)).map((o) => o.value), ["usluga", "kontener"]);
});

test("etykieta rodzaju: znane z listy, nieznane z wielkiej litery, brak jako „Inne”", () => {
  assert.equal(m.etykietaRodzaju("usluga"), "Usługa");
  assert.equal(m.etykietaRodzaju("dysk"), "Dysk");
  assert.equal(m.etykietaRodzaju(""), "Inne");
  assert.equal(m.etykietaRodzaju(undefined), "Inne");
});

test("„Cofnij” jest możliwe tylko dla zweryfikowanej albo nieudanej naprawy z cofnięciem, którego jeszcze nie wykonano", () => {
  assert.equal(m.powodBrakuCofniecia(pozycja("a", { state: "verified" })), null);
  assert.equal(m.powodBrakuCofniecia(pozycja("a", { state: "failed" })), null);
  assert.match(m.powodBrakuCofniecia(pozycja("a", { state: "ready" })), /zweryfikowaną albo nieudaną/);
  assert.equal(m.powodBrakuCofniecia(pozycja("a", { state: "verified", undo: null, undo_reason: "Restartu nie da się cofnąć." })), "Restartu nie da się cofnąć.");
  assert.equal(m.powodBrakuCofniecia(pozycja("a", { state: "verified", undo: null })), "Ta naprawa nie ma cofnięcia.");
  assert.match(m.powodBrakuCofniecia(pozycja("a", { state: "verified", undo_run: { ok: true } })), /już wykonano/);
  assert.match(m.powodBrakuCofniecia(pozycja("a", { state: "verified", undo_run: { ok: null } })), /już wykonano albo trwa/);
  assert.equal(m.powodBrakuCofniecia(pozycja("a", { state: "verified", undo_run: { ok: false } })), null, "nieudane cofnięcie można ponowić");
});

test("opis cofnięcia i kontroli planu", () => {
  assert.equal(m.opisCofniecia(pozycja("a")), "Zatrzymanie usługi.");
  assert.equal(m.opisCofniecia(pozycja("a", { undo: null, undo_reason: "Nie da się." })), "Nie da się.");
  assert.equal(m.opisCofniecia(pozycja("a", { undo: null })), "Tej naprawy nie da się cofnąć.");
  assert.deepEqual(m.opisKontroliPlanu(pozycja("a")), ["ActiveState: active (po 5 s, do 30 s)"]);
  assert.deepEqual(m.opisKontroliPlanu({ plan: { verify: [{ name: "X", expected: "tak" }] } }), ["X: tak"]);
  assert.deepEqual(m.opisKontroliPlanu({ plan: {} }), []);
});

test("wyniki kontroli: polskie i angielskie nazwy pól, ok tylko dla true", () => {
  const p = { run: { checks: [{ nazwa: "A", oczekiwane: "1", zaobserwowane: "1", ok: true }, { name: "B", expected: "2", observed: "3", ok: false }, null, { nazwa: "C" }] } };
  assert.deepEqual(m.wynikiKontroli(p), [
    { nazwa: "A", oczekiwane: "1", zaobserwowane: "1", ok: true }, { nazwa: "B", oczekiwane: "2", zaobserwowane: "3", ok: false }, { nazwa: "C", oczekiwane: "", zaobserwowane: "", ok: false },
  ]);
  assert.deepEqual(m.wynikiKontroli({}), []);
});

test("podsumowanie weryfikacji według stanu pozycji", () => {
  const kontrole = [{ nazwa: "A", oczekiwane: "1", zaobserwowane: "1", ok: true }, { nazwa: "B", oczekiwane: "1", zaobserwowane: "2", ok: false }];
  assert.deepEqual(m.podsumowanieWeryfikacji(pozycja("a", { state: "running", run: { verify_until: "2026-10-21T07:00:00Z" } })), { tekst: "Trwa kontrola skutku", poziom: "uwaga", termin: "2026-10-21T07:00:00Z" });
  assert.deepEqual(m.podsumowanieWeryfikacji(pozycja("a", { state: "verified", run: { checks: kontrole } })), { tekst: "Potwierdzona (1 z 2)", poziom: "ok", termin: null });
  assert.equal(m.podsumowanieWeryfikacji(pozycja("a", { state: "verified" })).tekst, "Potwierdzona");
  assert.deepEqual(m.podsumowanieWeryfikacji(pozycja("a", { state: "failed", run: { failure: "Nadal działają 2 procesy." } })), { tekst: "Nadal działają 2 procesy.", poziom: "krytyczne", termin: null });
  assert.equal(m.podsumowanieWeryfikacji(pozycja("a", { state: "failed" })).tekst, "Bez potwierdzenia skutku");
  assert.equal(m.podsumowanieWeryfikacji(pozycja("a", { state: "reverted" })).tekst, "Cofnięta");
  assert.equal(m.podsumowanieWeryfikacji(pozycja("a", { state: "ready" })).tekst, null);
});

test("powód wycofania ma polską etykietę, nieznany kod zostaje jak jest", () => {
  assert.equal(m.powodWycofania(pozycja("a", { withdrawn_reason: "odrzucona" })), "Odrzucona");
  assert.equal(m.powodWycofania(pozycja("a", { withdrawn_reason: "wygasla" })), "Minął czas");
  assert.equal(m.powodWycofania(pozycja("a", { withdrawn_reason: "nowy-kod" })), "nowy-kod");
  assert.equal(m.powodWycofania(pozycja("a")), null);
});

test("zatwierdzenie zbiorcze: tylko gotowe i bez wysokiego ryzyka", () => {
  assert.equal(m.powodBlokadyZatwierdzeniaZbiorczego(pozycja("a")), true);
  assert.equal(m.powodBlokadyZatwierdzeniaZbiorczego(pozycja("a", { risk: "srednie" })), true);
  assert.match(m.powodBlokadyZatwierdzeniaZbiorczego(pozycja("a", { risk: "wysokie" })), /zatwierdź osobno/);
  assert.match(m.powodBlokadyZatwierdzeniaZbiorczego(pozycja("a", { state: "running" })), /W toku/);
});

test("najwyższe ryzyko zaznaczonych napraw", () => {
  assert.equal(m.najwyzszeRyzyko([pozycja("a"), pozycja("b", { risk: "srednie" })]), "srednie");
  assert.equal(m.najwyzszeRyzyko([pozycja("a"), pozycja("b", { risk: "wysokie" }), pozycja("c", { risk: "srednie" })]), "wysokie");
  assert.equal(m.najwyzszeRyzyko([]), "niskie");
});

test("każdy znany przygotowawca ma polską nazwę, a każdy stan etykietę, plakietkę i opis", () => {
  assert.ok(Object.keys(m.NAZWY_PRZYGOTOWAWCOW).length >= 23);
  for (const stan of m.STANY_KOLEJKI) {
    assert.ok(m.ETYKIETY_STANOW_KOLEJKI[stan], "etykieta " + stan);
    assert.ok(m.POZIOMY_STANOW_KOLEJKI[stan], "poziom " + stan);
    assert.ok(m.OPISY_STANOW_KOLEJKI[stan], "opis " + stan);
    assert.ok(m.ETYKIETY_STANOW_KOLEJKI[stan].split(" ").length <= 3, "etykieta stanu ma najwyżej trzy słowa: " + stan);
  }
});

test("„Wymaga decyzji”: wiersze z decyzji sekcji, tylko z niepustym powodem, obszar domyślnie Centrum napraw", () => {
  const sekcja = { enabled: true, decisions: [
    { id: "dec-1", problem: "Tunel danaco-vrack nie działa.", reason: "Brak uprawnienia polkit.", area: "polaczenia", name: "Napraw tunel" },
    { id: "dec-2", name: "Zwolnij pamięć", reason: "Nie ma bezpiecznego procesu.", area: null },
    { id: "dec-3", problem: "Bez powodu", reason: "   " }, { id: "dec-4", problem: "Brak pola" }, null, "tekst",
  ] };
  assert.deepEqual(m.decyzjeSekcji(sekcja), [
    { id: "dec-1", problem: "Tunel danaco-vrack nie działa.", powod: "Brak uprawnienia polkit.", obszar: "polaczenia" },
    { id: "dec-2", problem: "Zwolnij pamięć", powod: "Nie ma bezpiecznego procesu.", obszar: "centrum-napraw" },
  ]);
  assert.deepEqual(m.decyzjeSekcji({ enabled: false, decisions: sekcja.decisions }), []);
  assert.deepEqual(m.decyzjeSekcji({ enabled: true }), []);
  assert.deepEqual(m.decyzjeSekcji(null), []);
  assert.equal(m.decyzjeSekcji({ enabled: true, decisions: [{ reason: "x" }] })[0].problem, "Problem bez opisu.");
});
