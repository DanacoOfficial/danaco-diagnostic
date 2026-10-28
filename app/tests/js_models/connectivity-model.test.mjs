// Testy danych stron „Tunel SSH” i „Terminale” bez DOM: stany peerów i jednostek, opóźnienie, przekierowania, klucze, filtr, sortowanie i spłaszczanie odpowiedzi obu serwerów.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/connectivity/connectivity-model.js";
import { CONNECTIVITY_ACTIONS, connectivityApiClient } from "../../template/components/connectivity/connectivity-api.js";

const ID_A = "a".repeat(32);
const ID_B = "b".repeat(32);

function terminal(over) {
  return Object.assign({ id: ID_A, id_krotki: ID_A.slice(0, 8), serwer: "danaco-nexus", cel: "danaco-nexus", typ: "lokalny", konto: "danaco-official", stan: "dziala", pochodzenie: "usluga", czas_s: 100, bezczynny_s: 10, polaczony: true, urzadzenie: "Chrome na Windows", mozna_zamknac: true }, over || {});
}

test("stan peera: świeży, stary i brak uzgodnienia mają ton i opis; nieznany stan to brak połączenia", () => {
  assert.deepEqual([m.connectivityPeerState({ stan: "ok" }).tone, m.connectivityPeerState({ stan: "stare" }).tone, m.connectivityPeerState({ stan: "brak" }).tone], ["ok", "uwaga", "krytyczne"]);
  assert.equal(m.connectivityPeerState({ stan: "dziwny" }).text, "Brak połączenia");
  assert.equal(m.connectivityPeerState(null).tone, "krytyczne");
});

test("opóźnienie peera: wartość z przecinkiem, strata, brak odpowiedzi i peer bez adresu", () => {
  assert.deepEqual(m.connectivityLatency({ adres: "10.77.0.1", opoznienie_ms: 2.032, strata_proc: 0 }), { tone: "ok", text: "2,0 ms" });
  assert.deepEqual(m.connectivityLatency({ adres: "10.77.0.1", opoznienie_ms: 31.6, strata_proc: 0 }), { tone: "ok", text: "32 ms" });
  assert.deepEqual(m.connectivityLatency({ adres: "10.77.0.1", opoznienie_ms: 12.4, strata_proc: 33.3 }), { tone: "uwaga", text: "12 ms · strata 33 %" });
  assert.equal(m.connectivityLatency({ adres: "10.77.0.1", opoznienie_ms: 120, strata_proc: 0 }).tone, "uwaga");
  assert.deepEqual(m.connectivityLatency({ adres: "10.77.0.10", opoznienie_ms: null, strata_proc: 100 }), { tone: "krytyczne", text: "brak odpowiedzi" });
  assert.deepEqual(m.connectivityLatency({ adres: "10.77.0.10" }), { tone: "neutralna", text: "nie zmierzono" });
  assert.equal(m.connectivityLatency({ adres: null }).text, "nie dotyczy");
});

test("przekierowania SSH mają czytelny rodzaj i specyfikację", () => {
  assert.equal(m.connectivityForwardText({ rodzaj: "L", specyfikacja: "18080:127.0.0.1:8080" }), "lokalne 18080:127.0.0.1:8080");
  assert.equal(m.connectivityForwardText({ rodzaj: "R", specyfikacja: "2222:localhost:22" }), "zdalne 2222:localhost:22");
  assert.equal(m.connectivityForwardText({ rodzaj: "D", specyfikacja: "1080" }), "SOCKS 1080");
  assert.equal(m.connectivityForwardText(null), "przekierowanie ");
});

test("jednostka tunelu: stany w słowniku usług i dozwolony restart tylko dla poprawnej jednostki", () => {
  assert.deepEqual(m.connectivityUnitState({ stan: "dziala" }), ["ok", "Działa"]);
  assert.deepEqual(m.connectivityUnitState({ stan: "awaria" }), ["krytyczne", "Błąd"]);
  assert.deepEqual(m.connectivityUnitState({ stan: "x" }), ["neutralna", "x"]);
  assert.equal(m.connectivityRestartAllowed({ jednostka: "autossh-a.service", restart_dozwolony: true }), true);
  assert.equal(m.connectivityRestartAllowed({ jednostka: "autossh-a.service", restart_dozwolony: false }), false);
  assert.equal(m.connectivityRestartAllowed(null), false);
});

test("podsumowanie tunelu: liczy peery w normie i bierze najgorszy stan", () => {
  const wg = { skonfigurowany: true, peery: [{ stan: "ok" }, { stan: "stare" }, { stan: "ok" }] };
  assert.deepEqual(m.connectivityTunnelSummary(wg), { total: 3, ok: 2, worst: "stare", tone: "uwaga" });
  assert.equal(m.connectivityTunnelSummary({ skonfigurowany: true, peery: [{ stan: "ok" }, { stan: "brak" }] }).tone, "krytyczne");
  assert.equal(m.connectivityTunnelSummary({ skonfigurowany: false }).tone, "neutralna");
  assert.equal(m.connectivityTunnelSummary(null).total, 0);
});

test("ocena klucza: brak pliku, brak odcisku, uwagi i klucz w porządku", () => {
  assert.equal(m.connectivityKeyTone({ istnieje: false }).tone, "krytyczne");
  assert.equal(m.connectivityKeyTone({ istnieje: true, odcisk: null }).text, "Bez odcisku");
  assert.equal(m.connectivityKeyTone({ istnieje: true, odcisk: "SHA256:x", uwagi: ["prawa"] }).tone, "uwaga");
  assert.deepEqual(m.connectivityKeyTone({ istnieje: true, odcisk: "SHA256:x", uwagi: [] }), { tone: "ok", text: "W porządku" });
});

test("stan terminala: działa, bez strony, zamyka się, zakończony i tylko jednostka z podpowiedzią", () => {
  assert.equal(m.connectivityTerminalState(terminal()).text, "Działa");
  assert.equal(m.connectivityTerminalState(terminal({ polaczony: false })).text, "Bez strony");
  assert.equal(m.connectivityTerminalState(terminal({ stan: "zamykany" })).tone, "info");
  assert.equal(m.connectivityTerminalState(terminal({ stan: "zakonczony" })).text, "Zakończony");
  const sierota = m.connectivityTerminalState(terminal({ pochodzenie: "osierocona", polaczony: null }));
  assert.deepEqual([sierota.text, sierota.tone], ["Tylko jednostka", "uwaga"]);
  assert.match(sierota.hint, /po restarcie/);
  assert.equal(m.connectivityTerminalState(null).text, "Nieznany");
});

test("wiersze terminali z dwóch serwerów: klucz serwer|id, pominięte wpisy bez id, odpowiedź bez danych nie psuje listy", () => {
  const rows = m.connectivityTerminalRows({
    "danaco-nexus": { data: { terminale: [terminal(), { nie: "terminal" }, null, terminal({ id: "" })] } },
    "danaco-server": { data: { terminale: [terminal({ id: ID_B, serwer: "danaco-server", cel: "danaco-nexus", typ: "zdalny" })] } },
    "trzeci": { data: null, error: { text: "x" } },
  });
  assert.deepEqual(rows.map((r) => r.klucz), ["danaco-nexus|" + ID_A, "danaco-server|" + ID_B]);
  assert.equal(rows[1].serwer, "danaco-server");
  assert.deepEqual(m.connectivityTerminalRows(null), []);
});

test("filtr: tekst w identyfikatorze, koncie i urządzeniu oraz serwer jako host albo cel", () => {
  const rows = [terminal(), terminal({ id: ID_B, id_krotki: "bbbbbbbb", serwer: "danaco-server", cel: "danaco-nexus", konto: "anna", urzadzenie: "Telefon" })];
  assert.equal(m.connectivityFilterTerminals(rows, { text: "anna" }).length, 1);
  assert.equal(m.connectivityFilterTerminals(rows, { text: "TELEFON" })[0].id, ID_B);
  assert.equal(m.connectivityFilterTerminals(rows, { text: "bbbb" }).length, 1);
  assert.equal(m.connectivityFilterTerminals(rows, { server: "danaco-server" }).length, 1);
  assert.equal(m.connectivityFilterTerminals(rows, { server: "danaco-nexus" }).length, 2);
  assert.equal(m.connectivityFilterTerminals(rows, { text: "  ", server: "wszystkie" }).length, 2);
  assert.equal(m.connectivityFilterTerminals(rows, { text: "nie ma takiego" }).length, 0);
});

test("sortowanie: najstarsze, najnowsze, serwer, konto i bezczynność; nieznany klucz daje najstarsze", () => {
  const a = terminal({ id: "1".repeat(32), czas_s: 500, bezczynny_s: 5, konto: "zofia", serwer: "danaco-server" });
  const b = terminal({ id: "2".repeat(32), czas_s: 50, bezczynny_s: 900, konto: "anna" });
  const c = terminal({ id: "3".repeat(32), czas_s: null, bezczynny_s: null, konto: "marek" });
  const ids = (rows) => rows.map((r) => r.id[0]);
  assert.deepEqual(ids(m.connectivitySortTerminals([b, a, c], "najstarsze")), ["1", "2", "3"]);
  assert.deepEqual(ids(m.connectivitySortTerminals([a, b, c], "najnowsze")), ["3", "2", "1"]);
  assert.deepEqual(ids(m.connectivitySortTerminals([a, b, c], "serwer")), ["2", "3", "1"]);
  assert.deepEqual(ids(m.connectivitySortTerminals([a, b, c], "konto")), ["2", "3", "1"]);
  assert.deepEqual(ids(m.connectivitySortTerminals([a, b, c], "bezczynnosc")), ["2", "1", "3"]);
  assert.deepEqual(ids(m.connectivitySortTerminals([b, a], "nie-ma")), ["1", "2"]);
  const wejscie = [b, a];
  m.connectivitySortTerminals(wejscie, "serwer");
  assert.equal(wejscie[0], b);
});

test("liczniki terminali i możliwość zamknięcia", () => {
  const rows = [terminal(), terminal({ id: ID_B, typ: "zdalny" }), terminal({ id: "c".repeat(32), stan: "zamykany" }), terminal({ id: "d".repeat(32), pochodzenie: "jednostka", mozna_zamknac: true })];
  assert.deepEqual(m.connectivityTerminalCounts(rows), { all: 4, open: 3, closing: 1, remote: 1, unit: 1 });
  assert.equal(m.connectivityTerminalCloseable(terminal()), true);
  assert.equal(m.connectivityTerminalCloseable(terminal({ stan: "zamykany" })), false);
  assert.equal(m.connectivityTerminalCloseable(terminal({ mozna_zamknac: false })), false);
  assert.equal(m.connectivityTerminalCloseable(terminal({ id: "krotki" })), false);
  assert.equal(m.connectivityTerminalCloseable(null), false);
});

test("sesje tmux i screen: jeden wiersz na sesję, konto bez sesji i konto bez dostępu mają własny wiersz", () => {
  const rows = m.connectivityMultiplexerRows({
    "danaco-server": { data: { multipleksery: { konta: [
      { konto: "anna", serwery: [{ rodzaj: "tmux", dostep: true, sesje: [{ nazwa: "ogolny", okna: 3, utworzono: "2026-09-21T14:13:20Z", podlaczona: true }, { nazwa: "praca", okna: 1, podlaczona: false }] },
        { rodzaj: "screen", dostep: true, sesje: [] }] },
      { konto: "marek", serwery: [{ rodzaj: "tmux", dostep: false, powod: "odmowa", sesje: [] }] }] } } },
    "danaco-nexus": { data: { multipleksery: { dostepne: false, powod: "x" } } },
  });
  assert.deepEqual(rows.map((r) => [r.serwer, r.konto, r.rodzaj, r.nazwa, r.dostep]), [
    ["danaco-server", "anna", "screen", null, true], ["danaco-server", "anna", "tmux", "ogolny", true], ["danaco-server", "anna", "tmux", "praca", true], ["danaco-server", "marek", "tmux", null, false]]);
  assert.equal(rows[1].podlaczona, true);
  assert.equal(rows[3].powod, "odmowa");
  assert.deepEqual(m.connectivityMultiplexerRows(undefined), []);
});

test("historia restartów tunelu: wynik i komunikat usługi, odmowa systemu nie jest ukrywana, obce akcje pomijane", () => {
  const wpisy = m.connectivityRepairEntries({ wpisy: [
    { czas: "2026-10-15T08:10:00Z", akcja: "uruchom-ponownie-tunel", wynik: "odmowa:blad-wykonania", komunikat: "networkctl reload: Interactive authentication required." },
    { czas: "2026-10-14T09:00:00Z", akcja: "uruchom-ponownie-tunel", wynik: "ok" },
    { czas: "2026-10-13T09:00:00Z", akcja: "uruchom-ponownie-tunel", wynik: "czesciowo", komunikat: "" },
    { czas: "2026-10-12T09:00:00Z", akcja: "restart-uslugi", wynik: "ok" }, null, "x",
  ] });
  assert.deepEqual(wpisy.map((w) => [w.tone, w.text, w.detail]), [["krytyczne", "Nieudany", "networkctl reload: Interactive authentication required."], ["ok", "Udany", null], ["uwaga", "Częściowy", null]]);
  assert.equal(wpisy[0].raw, "odmowa:blad-wykonania");
  assert.deepEqual(m.connectivityRepairEntries(null), []);
});

test("werdykt po restarcie: tylko odczyt zrobiony po restarcie ocenia skutek, a „ok” akcji bez skutku jest widoczne", () => {
  const repair = { at: 1000, message: "Tunel uruchomiony ponownie" };
  const zdrowy = { jest: true, poziom: "ok", tekst: "działa" };
  assert.equal(m.connectivityRepairVerdict(null, zdrowy, 2000), null);
  assert.equal(m.connectivityRepairVerdict(repair, zdrowy, 0), null);
  assert.equal(m.connectivityRepairVerdict(repair, zdrowy, 999), null);
  assert.equal(m.connectivityRepairVerdict(repair, zdrowy, 1000).tone, "ok");
  const zly = m.connectivityRepairVerdict(repair, { jest: true, poziom: "uwaga", tekst: "nie działa połączenie z komputer" }, 2000);
  assert.equal(zly.tone, "uwaga");
  assert.match(zly.text, /nadal nie jest w normie: nie działa połączenie z komputer/);
  assert.match(m.connectivityRepairVerdict(repair, { jest: false, poziom: "krytyczne" }, 2000).text, /nadal nie jest w normie\. Sprawdź/);
  assert.equal(m.connectivityRepairVerdict(repair, null, 2000).tone, "uwaga");
});

test("błąd odczytu: komunikat usługi, brak sieci i kod bez komunikatu", () => {
  assert.equal(m.connectivityErrorText({ siec: false }), "Usługa diagnostyki nie odpowiedziała.");
  assert.equal(m.connectivityErrorText({ siec: true, dane: { komunikat: "Serwer nie odpowiada." } }), "Serwer nie odpowiada.");
  assert.equal(m.connectivityErrorText({ siec: true, status: 502, dane: null }), "Odczyt nie powiódł się (kod 502).");
  assert.equal(m.connectivityIsStale(0, 1000, 500), true);
  assert.equal(m.connectivityIsStale(900, 1000, 500), false);
  assert.equal(m.connectivityIsStale(400, 1000, 500), true);
});

test("klient API: odczyty tunelu i terminali wskazanego serwera, mapowanie błędów i limit czasu", async () => {
  const calls = [];
  const odpowiedzi = [
    { network: true, timeout: false, status: 200, data: { ok: true, serwer: "danaco-nexus", terminale: [] } },
    { network: true, timeout: false, status: 503, data: { ok: false, kod: "serwer-niedostepny", komunikat: "Nie udało się połączyć z serwerem danaco-server przez SSH." } },
    { network: false, timeout: false, status: 0, data: null },
    { network: true, timeout: true, status: 0, data: null },
    { network: true, timeout: false, status: 500, data: { ok: false } },
  ];
  const client = connectivityApiClient({ request: async (path, o) => { calls.push([path, o.method, o.body, o.timeoutMs]); return odpowiedzi.shift(); } });
  const dobry = await client.terminals("danaco-nexus");
  assert.deepEqual([dobry.ok, dobry.data.terminale], [true, []]);
  assert.deepEqual(calls[0], ["/api/connectivity/terminals", "POST", { serwer: "danaco-nexus" }, 100000]);
  assert.deepEqual((await client.tunnel("danaco-server")).error, { code: "serwer-niedostepny", text: "Nie udało się połączyć z serwerem danaco-server przez SSH." });
  assert.equal(calls[1][0], "/api/connectivity/tunnel");
  assert.deepEqual((await client.tunnel("x")).error, { code: "siec", text: "Usługa diagnostyki nie odpowiedziała." });
  assert.equal((await client.tunnel("x")).error.code, "limit-czasu");
  assert.deepEqual((await client.terminals("x")).error, { code: "blad", text: "Nie udało się odczytać listy terminali (kod 500)." });
});

test("klient API: historia restartów tunelu z dziennika akcji wskazanego serwera", async () => {
  const calls = [];
  const odpowiedzi = [{ network: true, timeout: false, status: 200, data: { ok: true, wpisy: [] } }, { network: true, timeout: false, status: 500, data: { ok: false, komunikat: "Wewnętrzny błąd." } }];
  const client = connectivityApiClient({ request: async (path, o) => { calls.push([path, o.method, o.timeoutMs]); return odpowiedzi.shift(); } });
  assert.equal((await client.history("danaco-server")).ok, true);
  assert.deepEqual(calls[0], ["/api/akcje/dziennik?akcja=uruchom-ponownie-tunel&serwer=danaco-server&limit=5", "GET", 15000]);
  assert.deepEqual((await client.history("x")).error, { code: "blad", text: "Wewnętrzny błąd." });
});

test("nazwy akcji strony zgadzają się z akcjami usługi", () => {
  assert.deepEqual(CONNECTIVITY_ACTIONS, { restartService: "restart-uslugi", restartTunnel: "uruchom-ponownie-tunel", closeTerminal: "close-terminal" });
});
