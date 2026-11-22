// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Testy modelu strony „Sesje” bez DOM: sprowadzanie stanów do trzech, projekt z katalogu, drzewo sesja → podagenci, filtry, szukanie i drzewo, statystyki, adresy.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../template/components/sessions/sessions-model.js";
import { routes } from "../../template/common/route-registry.js";
import { filterItems } from "../../template/common/list-state.js";

const U1 = "11111111-1111-4111-8111-111111111111";
const U2 = "22222222-2222-4222-8222-222222222222";
const U3 = "33333333-3333-4333-8333-333333333333";
const U4 = "44444444-4444-4444-8444-444444444444";
const TERAZ = Date.parse("2026-10-21T12:00:00Z");

function zapis(identyfikator, nadpisania) {
  return Object.assign({
    klucz: identyfikator, identyfikator, konto: "danaco-official", tytul: "Tytuł " + identyfikator.slice(0, 4), tytul_zrodlo: "tytul", cel: null, kategoria: "wlasciciel-terminal", miejsce: null, wersja: "2.1.290",
    katalog_sesji: "/danaco-server/danaco-users/danaco-official/sessions/x/2026-10-21-" + identyfikator.slice(0, 8), katalog_projektu: "/danaco-server/danaco-projects/danaco-diagnostic/repository",
    konfiguracja: "/danaco-server/danaco-users/danaco-official/.claude", utworzono: "2026-10-21T08:00:00Z", ostatnia_aktywnosc: "2026-10-21T09:00:00Z", rozmiar_b: 2048, zapis_aktywnej: false, przerwanie: null,
  }, nadpisania || {});
}

function wiersz(serwer, z, proces, stan, nadpisania) {
  return Object.assign({
    serwer, zapis: z, proces: proces || null, kategoria: (proces && proces.kategoria) || (z && z.kategoria) || "inne", katalogProjektu: z ? z.katalog_projektu : (proces && proces.katalog_roboczy),
    tytul: z ? z.tytul : null, klucz: serwer + "|" + (z ? "z:" + z.klucz : "p:" + proces.pid), stan, miejsce: null, konto: (z && z.konto) || (proces && proces.konto), cel: z ? z.cel : null,
    ostatnia: (z && z.ostatnia_aktywnosc) || (proces && proces.ostatnia_aktywnosc) || null, adres: "#/x",
  }, nadpisania || {});
}

function proces(pid, nadpisania) {
  return Object.assign({ pid, start: "100" + pid, konto: "danaco-official", kategoria: "wlasciciel-terminal", nazwa: null, katalog_roboczy: "/danaco-server/danaco-projects/danaco-diagnostic/repository", od: "2026-10-21T08:00:00Z",
    pamiec_b: 1048576, podprocesy: 3, w_uzyciu: true, akcje: ["zakoncz-sesje-claude"], identyfikator: null }, nadpisania || {});
}

function agent(nr, sesja, nadpisania) {
  return Object.assign({ id: "danaco-official:" + sesja + ":" + nr, account: "danaco-official", session: sesja, number: nr, type: "wykonawca", description: "zadanie " + nr, state: "pracuje", state_label: "Pracuje", model: "sonnet-5-5",
    started: "2026-10-21T10:00:00Z", ended: null, duration_s: 600, turns: 4, max_turns: 50, cost_usd: 2.5, budget_usd: 10, model_account: "konto-3", last_activity: "2026-10-21T11:55:00Z", order: null, failed: false }, nadpisania || {});
}

function koszty(sesje) {
  return { available: true, updated: "2026-10-21T11:59:00Z", stale: false, models: ["opus-5-5", "sonnet-5-5"], sessions: sesje };
}

function wejscie() {
  const z1 = zapis(U1);
  const z2 = zapis(U2, { tytul: "Rozmowa", tytul_zrodlo: "pytanie", katalog_projektu: "/danaco-nexus/danaco-projects/nexus-ai", konto: "danaco-nexus-agent", utworzono: "2026-10-20T08:00:00Z", ostatnia_aktywnosc: "2026-10-20T09:00:00Z" });
  const z3 = zapis(U3, { przerwanie: { rodzaj: "limit" }, katalog_projektu: "/srv/inny", konfiguracja: null, katalog_sesji: null, ostatnia_aktywnosc: "2026-10-19T09:00:00Z", utworzono: "2026-10-19T07:00:00Z" });
  const wiersze = [
    wiersz("danaco-server", z1, proces(7100, { identyfikator: U1 }), "aktywna"),
    wiersz("danaco-nexus", z2, null, "zapisana"),
    wiersz("danaco-server", z3, null, "limit"),
    wiersz("danaco-server", null, proces(7200, { w_uzyciu: false, katalog_roboczy: "/danaco-server/danaco-projects/danaco-lex/repository", nazwa: "Praca nad lex", kategoria: "wlasciciel-aplikacja" }), "osierocona"),
    wiersz("danaco-server", null, proces(7300, { kategoria: "podagent", nazwa: "x" }), "bezczynna"),
  ];
  const dodatki = {
    "danaco-server": { server: "danaco-server", engine: true, orders_available: true, costs: koszty({ [U1]: { account: "danaco-official", cost_usd: 12.5, subagents_usd: 3, turns: 40, model: "opus-5-5", first: "2026-10-21T08:00:00Z", last: "2026-10-21T11:00:00Z" } }),
      agents: [agent(1, U1), agent(2, U1, { state: "zakonczony", state_label: "Zakończony", cost_usd: 1, last_activity: "2026-10-21T10:30:00Z" }), agent(3, U1, { state: "blad", state_label: "Błąd", failed: true }),
        agent(1, "99999999-9999-4999-8999-999999999999", { account: "danaco-nexus-agent" })] },
    "danaco-nexus": { server: "danaco-nexus", engine: false, orders_available: true, costs: koszty({ [U2]: { account: "danaco-nexus-agent", cost_usd: 1.2, subagents_usd: 0, turns: 8, model: "sonnet-5-5", first: "2026-10-20T08:00:00Z", last: "2026-10-20T09:00:00Z" } }), agents: [] },
  };
  return m.sessionsBuild(wiersze, dodatki, TERAZ);
}

test("stan sesji z istniejącej oceny wiersza sprowadza się do trzech z dopiskiem „uwaga”", () => {
  const d = wejscie();
  const stan = (id) => d.sessions.find((s) => s.id === id);
  assert.deepEqual([stan(U1).state, stan(U1).attention], ["active", null]);
  assert.deepEqual([stan(U2).state, stan(U2).attention], ["ended", null]);
  assert.deepEqual([stan(U3).state, stan(U3).attention], ["ended", "limit"]);
  const osierocona = d.sessions.find((s) => s.id === "proces:7200:1007200");
  assert.deepEqual([osierocona.state, osierocona.attention], ["idle", "orphaned"]);
  assert.deepEqual(m.SESSIONS_STATES.map((s) => s.label), ["Aktywna", "Bezczynna", "Zakończona"]);
});

test("procesy podagentów bez zapisu są pominięte i policzone, bo podagenci pochodzą ze zleceń", () => {
  const d = wejscie();
  assert.equal(d.skippedProcesses, 1);
  assert.equal(d.sessions.length, 4);
  assert.equal(d.sessions.some((s) => s.category === "podagent"), false);
});

test("projekt wynika z katalogu danaco-projects, a bez niego jest pusty", () => {
  const d = wejscie();
  assert.equal(d.sessions.find((s) => s.id === U1).project, "danaco-diagnostic");
  assert.equal(d.sessions.find((s) => s.id === U2).project, "nexus-ai");
  assert.equal(d.sessions.find((s) => s.id === U3).project, null);
  assert.equal(d.sessions.find((s) => s.id === "proces:7200:1007200").project, "danaco-lex");
  assert.equal(m.sessionsProjectOf(null, "/x/danaco-projects/a.b-c/repository"), "a.b-c");
  assert.equal(m.sessionsProjectOf("/danaco-projects/"), null);
});

test("tytuł z pierwszego pytania rozmowy jest odrzucany (treść rozmowy), zostaje nazwa, cel albo identyfikator", () => {
  const d = wejscie();
  assert.equal(d.sessions.find((s) => s.id === U2).title, "Sesja 22222222");
  assert.equal(d.sessions.find((s) => s.id === U1).title, "Tytuł 1111");
  assert.equal(d.sessions.find((s) => s.id === "proces:7200:1007200").title, "Praca nad lex");
  const zCelem = m.sessionsBuild([wiersz("s", zapis(U4, { tytul: "Pytanie z rozmowy", tytul_zrodlo: "pytanie" }), null, "zapisana", { cel: "Cel z opisu" })], {}, TERAZ);
  assert.equal(zCelem.sessions[0].title, "Cel z opisu");
});

test("koszt, model, czas, pamięć i procesy z danych sesji i procesu", () => {
  const s = wejscie().sessions.find((x) => x.id === U1);
  assert.deepEqual([s.costUsd, s.subagentsUsd, s.model, s.turns], [12.5, 3, "opus-5-5", 40]);
  assert.deepEqual([s.memoryB, s.processes, s.pid], [1048576, 4, 7100]);
  assert.equal(s.durationS, 4 * 3600);
  const zakonczona = wejscie().sessions.find((x) => x.id === U2);
  assert.equal(zakonczona.durationS, 3600);
  const nieznany = wejscie().sessions.find((x) => x.id === U3);
  assert.deepEqual([nieznany.costUsd, nieznany.model, nieznany.memoryB, nieznany.processes], [null, null, null, null]);
});

test("podagenci trafiają pod sesję rodzica na tym samym serwerze, reszta stoi samodzielnie", () => {
  const d = wejscie();
  const rodzic = d.sessions.find((s) => s.id === U1);
  assert.deepEqual(rodzic.agents.map((a) => a.number), [1, 2, 3]);
  assert.ok(rodzic.agents.every((a) => a.parentKey === rodzic.key && a.project === "danaco-diagnostic"));
  const sierota = d.agents.find((a) => a.parentId.startsWith("9999"));
  assert.equal(sierota.parentKey, null);
  assert.equal(d.agents.length, 4);
  assert.deepEqual(d.agents.map((a) => [a.state, a.attention]).slice(0, 3), [["active", null], ["ended", null], ["ended", "failed"]]);
});

test("rodzic dopasowany po ośmiu znakach, gdy katalog agenta ma skrócony identyfikator", () => {
  const d = m.sessionsBuild([wiersz("s", zapis(U1), null, "zapisana")], { s: { agents: [agent(1, U1.slice(0, 8))] } }, TERAZ);
  assert.equal(d.sessions[0].agents.length, 1);
});

test("karta z adresu: znana zostaje, nieznana daje drzewo", () => {
  assert.equal(m.sessionsParseTab("podagenci"), "podagenci");
  assert.equal(m.sessionsParseTab("x"), "drzewo");
  assert.equal(m.sessionsParseTab(undefined), "drzewo");
});

test("znacznik filtra jest bezpieczny w adresie: polskie litery, kropki i dwukropki zamieniane, puste to „brak”", () => {
  assert.equal(m.sessionsToken("danaco-nexus"), "danaco-nexus");
  assert.equal(m.sessionsToken("Łódź a.b:c"), "Lodz_a_b_c");
  assert.equal(m.sessionsToken(null), "brak");
  assert.equal(m.sessionsToken("x".repeat(80)).length, 40);
});

test("wymiary filtra: stan, uwaga, serwer, konto, projekt i model z opcjami tylko dla obecnych wartości", () => {
  const d = wejscie();
  const wymiary = m.sessionsFilterDimensions(d.items, ["danaco-server", "danaco-nexus", "danaco-pusty"]);
  assert.deepEqual(wymiary.map((x) => x.id), ["stan", "uwaga", "serwer", "konto", "projekt", "model"]);
  const opcje = (id) => wymiary.find((x) => x.id === id).options;
  assert.deepEqual(opcje("stan").map((o) => o.value), ["active", "idle", "ended"]);
  assert.deepEqual(opcje("uwaga"), [{ value: "tak", label: "Wymaga uwagi" }]);
  assert.ok(opcje("serwer").some((o) => o.value === "danaco-pusty"), "serwer bez wpisów zostaje");
  assert.equal(opcje("projekt").find((o) => o.value === "brak").label, "Bez projektu");
  assert.ok(opcje("model").some((o) => o.value === "sonnet-5-5"));
  assert.equal(opcje("konto").find((o) => o.value === "danaco-nexus-agent").label, "danaco-nexus-agent");
  const bezUwagi = m.sessionsFilterDimensions(d.items.filter((i) => !i.attention), []);
  assert.deepEqual(bezUwagi.find((x) => x.id === "uwaga").options, []);
});

test("filtry z klocka listy: serwer, konto, projekt, stan, model i „wymaga uwagi” (wartości jednego wymiaru to „albo”, wymiary to „i”)", () => {
  const d = wejscie();
  const wymiary = m.sessionsFilterDimensions(d.items, []);
  const config = { text: m.sessionsSearchText, dimensions: wymiary };
  const ids = (stan, elementy) => filterItems(elementy || d.items, Object.assign({ q: "", filters: {} }, stan), config).map((i) => i.id).sort();
  assert.deepEqual(ids({ filters: { serwer: ["danaco-nexus"] } }), [U2]);
  assert.equal(ids({ filters: { konto: ["danaco-nexus-agent"] } }).length, 2);
  assert.ok(ids({ filters: { projekt: ["danaco-diagnostic"] } }).includes(U1));
  assert.deepEqual(ids({ filters: { projekt: ["brak"] } }, d.sessions), [U3]);
  assert.equal(ids({ filters: { stan: ["active"] } }, d.sessions).length, 1);
  assert.deepEqual(ids({ filters: { model: ["opus-5-5"] } }, d.sessions), [U1]);
  assert.equal(ids({ filters: { model: ["brak"] } }, d.sessions).length, 2);
  assert.deepEqual(ids({ filters: { uwaga: ["tak"] } }, d.sessions), ["proces:7200:1007200", U3].sort());
  assert.deepEqual(ids({ filters: { serwer: ["danaco-server"], stan: ["ended"] } }, d.sessions), [U3]);
  assert.equal(ids({ filters: { stan: ["active", "idle"] } }, d.sessions).length, 2);
});

test("szukanie obejmuje tytuł, projekt, konto, model, serwer, katalog i identyfikator", () => {
  const d = wejscie();
  const config = { text: m.sessionsSearchText, dimensions: [] };
  const ids = (q) => filterItems(d.sessions, { q, filters: {} }, config).map((i) => i.id);
  assert.deepEqual(ids("nexus-ai"), [U2]);
  assert.deepEqual(ids("OPUS"), [U1]);
  assert.deepEqual(ids("22222222"), [U2]);
  assert.equal(ids("nie-ma-takiego").length, 0);
  assert.equal(ids("  ").length, 4);
  assert.equal(m.sessionsSearchText(d.sessions.find((s) => s.id === U1)), m.sessionsSearchText(d.sessions.find((s) => s.id === U1)).toLowerCase());
});

test("kolejność domyślna: ostatnia aktywność od najnowszej, remis rozstrzyga klucz", () => {
  const d = wejscie();
  assert.deepEqual(m.sessionsByActivity(d.sessions).slice(0, 3).map((s) => s.id), [U1, U2, U3]);
  assert.equal(m.sessionsByActivity(d.sessions).at(-1).id, "proces:7200:1007200");
  const kopia = d.sessions.slice();
  m.sessionsByActivity(kopia);
  assert.deepEqual(kopia.map((s) => s.id), d.sessions.map((s) => s.id), "nie zmienia wejścia");
});

test("drzewo: podagenci pod sesją, sesja odfiltrowana zostawia podagenta samodzielnie", () => {
  const d = wejscie();
  const config = { text: m.sessionsSearchText, dimensions: m.sessionsFilterDimensions(d.items, []) };
  const przefiltruj = (stan) => filterItems(m.sessionsByActivity(d.items), Object.assign({ q: "", filters: {} }, stan), config);
  const wszystko = m.sessionsTreeRows(m.sessionsByActivity(d.items));
  const glebokosci = wszystko.map((w) => w.depth);
  assert.equal(wszystko.length, d.items.length);
  const pozycja = wszystko.findIndex((w) => w.item.id === U1);
  assert.deepEqual(wszystko.slice(pozycja + 1, pozycja + 4).map((w) => [w.depth, w.item.kind]), [[1, "agent"], [1, "agent"], [1, "agent"]]);
  assert.equal(glebokosci.filter((g) => g === 1).length, 3);
  const bezRodzica = m.sessionsTreeRows(przefiltruj({ filters: { stan: ["active"], konto: ["danaco-official"] } }).filter((i) => i.kind === "agent"));
  assert.ok(bezRodzica.length > 0 && bezRodzica.every((w) => w.depth === 0));
  const tylkoPracujace = m.sessionsTreeRows(przefiltruj({ filters: { stan: ["active"] } }));
  assert.equal(tylkoPracujace.filter((w) => w.depth === 1).length, 1);
});

test("statystyki: sesje, aktywne, uwaga, podagenci, koszt znany i pamięć", () => {
  const s = m.sessionsStats(wejscie().items);
  assert.deepEqual([s.sessions, s.active, s.idle, s.ended, s.agents, s.workingAgents], [4, 1, 1, 2, 4, 2]);
  assert.equal(s.attention, 3);
  assert.deepEqual([s.costUsd, s.costKnown, s.memoryB], [13.7, 2, 2097152]);
});

test("adresy: szczegóły z serwerem, szukanie elementu po serwerze, rodzaje identyfikatorów", () => {
  const d = wejscie();
  const s = d.sessions.find((x) => x.id === U1);
  assert.equal(m.sessionsDetailAddress(s), "#/sesje/" + U1 + "?serwer=danaco-server");
  const z = d.sessions.find((x) => x.id === "proces:7200:1007200");
  assert.equal(m.sessionsDetailAddress(z), "#/sesje/proces%3A7200%3A1007200?serwer=danaco-server");
  assert.equal(m.sessionsFindItem(d.items, U1, "danaco-server").key, s.key);
  assert.equal(m.sessionsFindItem(d.items, U1, "danaco-nexus"), null);
  assert.equal(m.sessionsFindItem(d.items, U1, null).key, s.key);
  assert.equal(m.sessionsKindOfId(U1), "session");
  assert.equal(m.sessionsKindOfId("konto/2026-10-01-deadbeef"), "session");
  assert.equal(m.sessionsKindOfId("proces:1:2"), "session");
  assert.equal(m.sessionsKindOfId("danaco-official:" + U1 + ":3"), "agent");
  assert.equal(m.sessionsKindOfId("../x"), null);
  assert.equal(m.sessionsKindOfId(null), null);
  assert.equal(m.sessionsCostAddress(), "#/koszty/zuzycie");
  assert.equal(m.sessionsOrdersAddress(), "#/zlecenia?karta=agenci");
});

test("odnośniki do Projektów i Gita istnieją tylko wtedy, gdy ich trasy są w rejestrze", () => {
  const s = wejscie().sessions.find((x) => x.id === U1);
  if (routes.project) assert.equal(m.sessionsProjectAddress(s), "#/projekty/danaco-diagnostic?serwer=danaco-server");
  else assert.equal(m.sessionsProjectAddress(s), null);
  if (routes["git-repo"]) assert.match(m.sessionsGitAddress(s), /^#\/git\/danaco-diagnostic\?katalog=%2Fdanaco-server%2Fdanaco-projects%2Fdanaco-diagnostic%2Frepository$/);
  else assert.equal(m.sessionsGitAddress(s), null);
  assert.equal(m.sessionsProjectAddress(Object.assign({}, s, { project: null })), null);
});

test("trasy Sesje są w rejestrze w temacie Agenci i z kartami w adresie", () => {
  assert.equal(routes.sessions.topic, "agents");
  assert.equal(routes.session.parent, "sessions");
  assert.deepEqual(routes.sessions.tabs.map((t) => t.id), m.SESSIONS_TABS.map((t) => t.id));
  assert.equal(routes.sessions.lazyPackage, "sessions");
});

test("teksty: czas trwania, koszt i opis kroku bez treści", () => {
  assert.equal(m.sessionsDuration(45), "45 s");
  assert.equal(m.sessionsDuration(3600 * 5 + 120), "5 godz. 2 min");
  assert.equal(m.sessionsDuration(86400 * 2 + 3600), "2 d 1 godz.");
  assert.equal(m.sessionsDuration(-1), null);
  assert.equal(m.sessionsDuration(null), null);
  assert.equal(m.sessionsCost(12.345), "$12,35");
  assert.equal(m.sessionsCost(null), null);
  assert.equal(m.sessionsStepsText({ role: "tool", tool: "Bash" }), "Narzędzie: Bash");
  assert.equal(m.sessionsStepsText({ role: "prompt", tool: null }), "Polecenie użytkownika");
});

test("model nie przenosi żadnej treści rozmowy: elementy nie mają pól z tekstem pytania ani odpowiedzi", () => {
  const d = m.sessionsBuild([wiersz("s", zapis(U1, { tytul: "Napraw token ghp_ABC", tytul_zrodlo: "pytanie", pierwsze_pytanie: "ghp_ABC", stan_opis: "ghp_ABC w opisie" }), null, "zapisana")], {}, TERAZ);
  const tekst = JSON.stringify(d.sessions.map((s) => Object.assign({}, s, { row: { tytul: s.row.tytul, kategoria: s.row.kategoria } })));
  assert.equal(tekst.includes("ghp_ABC"), false);
  assert.equal(d.sessions[0].row.tytul, "Sesja 11111111");
});
