// Testy modelu widoku Historii logowań bez DOM: filtry z adresu, parametry odczytu, sortowanie, kafelki, powody blokady, komentarz blokady, szczegóły zdarzenia.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as m from "../../szablon/komponenty/login-history/login-history-model.js";
import * as rejestr from "../../szablon/wspolne/route-registry.js";

test("filtry z pustego adresu to ustawienia domyślne", () => {
  const f = m.loginHistoryFilters({});
  assert.deepEqual(f, { service: "dostep", result: "", period: "7d", account: "", address: "", sortField: "czas", descending: true, page: 1, panel: null });
  assert.deepEqual(m.loginHistoryFilters(undefined), f);
  assert.deepEqual(m.loginHistoryFilters(null), f);
});

test("nieznane wartości filtrów wracają do domyślnych", () => {
  const f = m.loginHistoryFilters({ usluga: "telnet", wynik: "zle", okres: "rok", sort: "-haslo", strona: "-3" });
  assert.deepEqual([f.service, f.result, f.period, f.sortField, f.descending, f.page], ["dostep", "", "7d", "czas", true, 1]);
  assert.equal(m.loginHistoryFilters({ strona: "abc" }).page, 1);
  assert.equal(m.loginHistoryFilters({ strona: "99999999" }).page, 10000);
});

test("filtry z adresu: usługa, wynik, okres, konto, adres, sortowanie, strona i panel", () => {
  const f = m.loginHistoryFilters({ usluga: "ssh", wynik: "failed", okres: "24h", konto: "admin", adres: "198.51.100.", sort: "konto", strona: "3", panel: "a1b2c3d4e5f6" });
  assert.deepEqual(f, { service: "ssh", result: "failed", period: "24h", account: "admin", address: "198.51.100.", sortField: "konto", descending: false, page: 3, panel: "a1b2c3d4e5f6" });
  assert.equal(m.loginHistoryFilters({ sort: "-adres" }).descending, true);
});

test("parametry adresu pomijają wartości domyślne i wracają do tych samych filtrów", () => {
  assert.deepEqual(m.loginHistoryParams(m.loginHistoryFilters({})), { usluga: null, wynik: null, okres: null, konto: null, adres: null, sort: null, strona: null, panel: null });
  const pelne = m.loginHistoryFilters({ usluga: "wszystkie", wynik: "ok", okres: "30d", konto: "root", adres: "10.77.", sort: "-wynik", strona: "2", panel: "x1" });
  const parametry = m.loginHistoryParams(pelne);
  assert.deepEqual(parametry, { usluga: "wszystkie", wynik: "ok", okres: "30d", konto: "root", adres: "10.77.", sort: "-wynik", strona: "2", panel: "x1" });
  assert.deepEqual(m.loginHistoryFilters(parametry), pelne);
  assert.equal(m.loginHistoryParams(m.loginHistoryFilters({ sort: "czas" })).sort, "czas");
});

test("parametry odczytu: wszystkie usługi to pusty filtr, kierunek po polsku, rozmiar strony", () => {
  assert.deepEqual(m.loginHistoryRequest(m.loginHistoryFilters({})), {
    okres: "7d", usluga: "dostep", wynik: "", konto: "", adres: "", sortuj: "czas", kierunek: "malejaco", strona: 1, na_stronie: 50,
  });
  const r = m.loginHistoryRequest(m.loginHistoryFilters({ usluga: "wszystkie", sort: "adres", strona: "4" }));
  assert.deepEqual([r.usluga, r.sortuj, r.kierunek, r.strona], ["", "adres", "rosnaco", 4]);
});

test("zmiana filtra wraca na pierwszą stronę i zamyka panel, zmiana strony zamyka panel, otwarcie panelu nie rusza strony", () => {
  const f = m.loginHistoryFilters({ strona: "5", panel: "abc" });
  assert.deepEqual([m.loginHistoryChange(f, { service: "ssh" }).page, m.loginHistoryChange(f, { service: "ssh" }).panel], [1, null]);
  const dalej = m.loginHistoryChange(f, { page: 6 });
  assert.deepEqual([dalej.page, dalej.panel], [6, null]);
  const otwarte = m.loginHistoryChange(m.loginHistoryFilters({ strona: "5" }), { panel: "zzz" });
  assert.deepEqual([otwarte.page, otwarte.panel], [5, "zzz"]);
  assert.equal(m.loginHistoryChange(f, { account: "x" }).page, 1);
});

test("kolejność: jedna wartość listy wyboru („kolumna” albo „-kolumna”), zmiana wraca na pierwszą stronę", () => {
  const f = m.loginHistoryFilters({});
  assert.equal(m.loginHistoryOrder(f), "-czas");
  const poKoncie = m.loginHistoryOrderChange(Object.assign({}, f, { page: 3, panel: "x" }), "konto");
  assert.deepEqual([poKoncie.sortField, poKoncie.descending, poKoncie.page, poKoncie.panel], ["konto", false, 1, null]);
  assert.equal(m.loginHistoryOrder(poKoncie), "konto");
  const malejaco = m.loginHistoryOrderChange(poKoncie, "-konto");
  assert.deepEqual([malejaco.sortField, malejaco.descending, m.loginHistoryOrder(malejaco)], ["konto", true, "-konto"]);
  assert.deepEqual([m.loginHistoryOrderChange(poKoncie, "-czas").sortField, m.loginHistoryOrderChange(poKoncie, "-czas").descending], ["czas", true]);
  assert.equal(m.loginHistoryOrderChange(f, "haslo"), f);
  assert.deepEqual(m.LOGIN_HISTORY_ORDERS.map((o) => o.id), ["-czas", "czas", "usluga", "konto", "metoda", "adres", "wynik", "-usluga", "-konto", "-metoda", "-adres", "-wynik"]);
  for (const opcja of m.LOGIN_HISTORY_ORDERS) assert.equal(m.loginHistoryOrder(m.loginHistoryOrderChange(f, opcja.id)), opcja.id);
});

test("aktywne filtry mają znaczniki i sposób zdjęcia", () => {
  assert.deepEqual(m.loginHistoryActiveFilters(m.loginHistoryFilters({})), []);
  const aktywne = m.loginHistoryActiveFilters(m.loginHistoryFilters({ usluga: "sudo", wynik: "failed", okres: "24h", konto: "web", adres: "203.0.113.0/24" }));
  assert.deepEqual(aktywne.map((a) => a.text), ["Usługa: sudo", "Wynik: Nieudane", "Okres: 24 godziny", "Konto: web", "Adres: 203.0.113.0/24"]);
  assert.deepEqual(aktywne[0].reset, { service: "dostep" });
  assert.deepEqual(aktywne[4].reset, { address: "" });
});

test("klucz odczytu zależy od serwera i filtrów", () => {
  const a = m.loginHistoryResourceKey("s1", m.loginHistoryFilters({}));
  assert.notEqual(a, m.loginHistoryResourceKey("s2", m.loginHistoryFilters({})));
  assert.notEqual(a, m.loginHistoryResourceKey("s1", m.loginHistoryFilters({ strona: "2" })));
  assert.equal(a, m.loginHistoryResourceKey("s1", m.loginHistoryFilters({})));
});

test("wynik zdarzenia ma poziom plakietki i tekst", () => {
  assert.deepEqual([m.loginHistoryResultView("ok").level, m.loginHistoryResultView("ok").text], ["ok", "Udane"]);
  assert.deepEqual([m.loginHistoryResultView("failed").level, m.loginHistoryResultView("failed").text], ["krytyczne", "Nieudane"]);
  assert.equal(m.loginHistoryResultView("info").level, "neutralna");
  assert.equal(m.loginHistoryResultView("coś").text, "Informacja");
});

test("miejsce i dostawca adresu", () => {
  assert.equal(m.loginHistoryPlace({ kraj: "PL", kraj_nazwa: "Polska", miasto: "Warszawa" }), "Polska, Warszawa");
  assert.equal(m.loginHistoryPlace({ kraj: "PL", kraj_nazwa: "", miasto: "" }), "PL");
  assert.equal(m.loginHistoryPlace({}), "");
  assert.equal(m.loginHistoryProvider({ firma: "OVH SAS", asn: 16276 }), "OVH SAS (AS16276)");
  assert.equal(m.loginHistoryProvider({ firma: "OVH SAS", asn: null }), "OVH SAS");
  assert.equal(m.loginHistoryProvider({}), "");
  assert.equal(m.loginHistoryAddressType("zewnetrzny"), null);
  assert.match(m.loginHistoryAddressType("wewnetrzny").text, /własny/);
  assert.match(m.loginHistoryAddressType("wlasciciel").text, /właściciela/);
});

test("kafelki podsumowania: cztery liczniki i nowe adresy, brak danych daje null", () => {
  const kafelki = m.loginHistoryTiles({ logowania: { "24h": { ok: 8, failed: 10 }, "7d": { ok: 10, failed: 12 } }, nowe_adresy_razem: 6 });
  assert.deepEqual(kafelki.map((k) => [k.label, k.value]), [["Udane · 24 h", 8], ["Nieudane · 24 h", 10], ["Udane · 7 dni", 10], ["Nieudane · 7 dni", 12], ["Nowe adresy", 6]]);
  assert.deepEqual(m.loginHistoryTiles(undefined).map((k) => k.value), [null, null, null, null, null]);
  for (const k of kafelki) assert.ok(k.label.split(/\s+/).length <= 4 && k.hint.length > 20);
});

test("podsumowanie strony listy", () => {
  assert.equal(m.loginHistoryPageSummary({ razem: 120, strona: 2, na_stronie: 50, wiersze: new Array(50).fill({}) }), "Zdarzenia 51–100 z 120");
  assert.equal(m.loginHistoryPageSummary({ razem: 3, strona: 1, na_stronie: 50, wiersze: [{}, {}, {}] }), "Zdarzenia 1–3 z 3");
  assert.equal(m.loginHistoryPageSummary({ razem: 0, strona: 1, na_stronie: 50, wiersze: [] }), "Brak zdarzeń");
  assert.equal(m.loginHistoryPageSummary(undefined), "Brak zdarzeń");
  assert.equal(m.loginHistoryPageCount({ stron: 4 }), 4);
  assert.equal(m.loginHistoryPageCount({}), 1);
});

test("blokada adresu: brak adresu, adres własny i powód z serwera wyłączają przycisk, adres zewnętrzny go zostawia", () => {
  assert.match(m.loginHistoryBlockReason(null, false, null), /nie ma adresu/);
  assert.match(m.loginHistoryBlockReason("10.77.0.2", true, null), /adres własny/);
  assert.equal(m.loginHistoryBlockReason("198.51.100.7", false, "Trwa łączenie."), "Trwa łączenie.");
  assert.equal(m.loginHistoryBlockReason("198.51.100.7", false, null), null);
  assert.equal(m.loginHistoryBlockable({ adres: "198.51.100.7", adres_wlasny: false }), true);
  assert.equal(m.loginHistoryBlockable({ adres: "10.77.0.2", adres_wlasny: true }), false);
  assert.equal(m.loginHistoryBlockable({ adres: null }), false);
  assert.equal(m.loginHistoryBlockable(null), false);
});

test("blokada adresu: adres już zablokowany w Fail2ban albo zaporze wyłącza przycisk z powodem i ma plakietkę „Zablokowany”", () => {
  assert.equal(m.loginHistoryBlockedWhere(null), null);
  assert.equal(m.loginHistoryBlockedWhere({ fail2ban: [], zapora: false }), null);
  assert.equal(m.loginHistoryBlockedWhere({ fail2ban: ["sshd"], zapora: false }), "Fail2ban (sshd)");
  assert.equal(m.loginHistoryBlockedWhere({ fail2ban: [], zapora: true }), "zapora");
  assert.equal(m.loginHistoryBlockedWhere({ fail2ban: ["sshd", "caddy"], zapora: true }), "Fail2ban (sshd, caddy) i zapora");
  assert.equal(m.loginHistoryBlockReason("198.51.100.7", false, null, { fail2ban: ["sshd"], zapora: false }), "Ten adres jest już zablokowany: Fail2ban (sshd).");
  assert.equal(m.loginHistoryBlockReason("198.51.100.7", false, "Trwa łączenie.", { fail2ban: [], zapora: true }), "Ten adres jest już zablokowany: zapora.");
  assert.equal(m.loginHistoryBlockReason("198.51.100.7", false, null, null), null);
  assert.equal(m.loginHistoryBlockReason("198.51.100.7", false, "Trwa łączenie.", null), "Trwa łączenie.");
  assert.match(m.loginHistoryBlockReason("10.77.0.2", true, null, { fail2ban: ["sshd"], zapora: false }), /adres własny/);
  assert.equal(m.loginHistoryBlockedInfo(null), null);
  assert.deepEqual(m.loginHistoryBlockedInfo({ fail2ban: ["sshd"], zapora: true }), { text: "Zablokowany", description: "Ten adres jest już zablokowany: Fail2ban (sshd) i zapora." });
});

test("nazwa konta zastąpiona opisem: pełna nazwa tylko po odsłonięciu w szczegółach", () => {
  const wiersz = { usluga: "ssh", serwer: "s", konto: "(nieprawidłowa nazwa, 5 znaków)", konto_pelne: "Admin", wynik: "failed", adres: "198.51.100.7", adres_typ: "zewnetrzny" };
  assert.equal(m.loginHistoryAccountHidden(wiersz), true);
  assert.equal(m.loginHistoryAccountHidden({ konto: "root" }), false);
  assert.equal(m.loginHistoryAccountHidden(null), false);
  assert.equal(Object.fromEntries(m.loginHistoryDetailRows(wiersz, false))["Konto"], "(nieprawidłowa nazwa, 5 znaków)");
  assert.equal(Object.fromEntries(m.loginHistoryDetailRows(wiersz))["Konto"], "(nieprawidłowa nazwa, 5 znaków)");
  assert.equal(Object.fromEntries(m.loginHistoryDetailRows(wiersz, true))["Konto"], "Admin");
  assert.equal(Object.fromEntries(m.loginHistoryDetailRows({ usluga: "ssh", serwer: "s", konto: "root", wynik: "ok" }, true))["Konto"], "root");
});

test("komunikaty o blokadach: niedostępny odczyt Fail2ban lub zapory to informacja, sprawdzone bez błędów nic nie dodaje", () => {
  const dane = { blokady: { sprawdzone: true, fail2ban: { dostepne: false, powod: "Fail2ban nie jest zainstalowany na tym serwerze." }, zapora: { dostepne: true, powod: null } } };
  assert.deepEqual(m.loginHistoryNotices(dane), [{ level: "info", text: "Nie sprawdzono blokad Fail2ban: Fail2ban nie jest zainstalowany na tym serwerze." }]);
  assert.deepEqual(m.loginHistoryNotices({ blokady: { sprawdzone: false } }), []);
  assert.deepEqual(m.loginHistoryNotices({ blokady: { sprawdzone: true, fail2ban: { dostepne: true }, zapora: { dostepne: true } } }), []);
  assert.match(m.loginHistoryNotices({ blokady: { sprawdzone: true, fail2ban: { dostepne: true }, zapora: { dostepne: false, powod: "ERROR: You need to be root" } } })[0].text, /^Nie sprawdzono blokad zapory: ERROR: You need to be root\.$/);
});

test("komentarz blokady: bez apostrofu i znaków sterujących, najwyżej 80 znaków, z przedrostkiem", () => {
  assert.equal(m.loginHistoryBlockComment("it's\nzłe"), "Historia logowań: its złe");
  const długi = m.loginHistoryBlockComment("x".repeat(200));
  assert.equal(długi.length, 80);
  assert.ok(długi.startsWith("Historia logowań: xxx") && długi.endsWith("…"));
  assert.equal(m.loginHistorySourceComment({ nieudane_24h: 66, nieudane_7d: 90 }), "Historia logowań: 66 nieudanych prób w 24 h");
  assert.equal(m.loginHistorySourceComment({ nieudane_24h: 0, nieudane_7d: 4 }), "Historia logowań: 4 nieudanych prób w 7 dniach");
});

test("szczegóły zdarzenia pomijają puste pola i nie pokazują niczego spoza odpowiedzi", () => {
  const wiersze = m.loginHistoryDetailRows({
    usluga: "sudo", serwer: "danaco-nexus", konto: "admin", metoda: "sudo", adres: null, adres_typ: null, wynik: "failed", powod: "wymagane hasło", cel: "root", program: "apt", terminal: "pts/0",
    kraj: "", kraj_nazwa: "", miasto: "", firma: "", asn: null,
  });
  assert.deepEqual(wiersze.map((w) => w[0]), ["Usługa", "Serwer", "Konto", "Metoda", "Wynik", "Powód", "Konto docelowe", "Program", "Terminal"]);
  const ssh = Object.fromEntries(m.loginHistoryDetailRows({
    usluga: "ssh", serwer: "s", konto: "root", metoda: "—", adres: "198.51.100.7", adres_typ: "zewnetrzny", wynik: "ok", powod: null, kraj: "PL", kraj_nazwa: "Polska", miasto: "Warszawa", firma: "Orange", asn: 5617,
    port: 41000, klucz: "ED25519 SHA256:x",
  }));
  assert.equal(ssh["Rodzaj adresu"], "zewnętrzny");
  assert.equal(ssh["Miejsce"], "Polska, Warszawa");
  assert.equal(ssh["Dostawca"], "Orange (AS5617)");
  assert.equal(ssh["Port źródłowy"], "41000");
  assert.equal(ssh["Metoda"], undefined);
});

test("komunikaty o źródłach: niedostępne źródło to uwaga, ostrzeżenia z odczytu to informacje", () => {
  const uwagi = m.loginHistoryNotices({
    zrodla: [{ nazwa: "sudo", dostepne: false, powod: "Polecenie journalctl nie jest zainstalowane." }, { nazwa: "SSH", dostepne: true }],
    ostrzezenia: ["Brak baz lokalizacji adresów."],
  });
  assert.deepEqual(uwagi.map((u) => u.level), ["uwaga", "info"]);
  assert.match(uwagi[0].text, /„sudo”: Polecenie journalctl nie jest zainstalowane\./);
  assert.deepEqual(m.loginHistoryNotices(undefined), []);
  assert.match(m.loginHistoryNewAddressNote({ dni: 30, najstarszy_wpis: "2026-10-14T14:04:21Z" }), /30 dni \(najstarszy wpis w dzienniku: 2026-10-14\)/);
  assert.match(m.loginHistoryNewAddressNote(undefined), /30 dni\./);
});

test("trasa Historii logowań w rejestrze: adres, temat, grupa, pakiet na żądanie i okruszki", () => {
  const trasa = rejestr.routes["login-history"];
  assert.equal(trasa.pattern, "/serwer/:server/logowania");
  assert.deepEqual([trasa.topic, trasa.group, trasa.parent, trasa.view], ["serwery", "security", "server", "logowania"]);
  assert.deepEqual([trasa.lazyPackage, trasa.loader], ["login-history", "loginHistoryView"]);
  assert.ok(trasa.menu.description.length <= 50);
  assert.equal(rejestr.routeAddress("login-history", { server: "danaco-nexus" }), "#/serwer/danaco-nexus/logowania");
  const dopasowanie = rejestr.matchSegments(["serwer", "danaco-server", "logowania"]);
  assert.equal(dopasowanie.route.id, "login-history");
  assert.equal(rejestr.routeStateFromMatch(dopasowanie).serwer, "danaco-server");
  const stan = rejestr.routeStateFromMatch(dopasowanie);
  assert.deepEqual(rejestr.breadcrumbs(stan, null, "danaco-server").map((o) => o.label), ["Pulpit", "Serwery", "danaco-server", "Historia logowań"]);
  assert.equal(rejestr.parentAddress(stan), "#/serwer/danaco-server");
  assert.ok(rejestr.menuRoutes("serwery", "security").some((p) => p.route.id === "login-history" && p.label === "Historia logowań"));
});

/* ---------- Porcje listy zdarzeń ---------- */
function portionRows(from, to) {
  const rows = [];
  for (let i = from; i <= to; i += 1) rows.push({ id: "id" + String(i).padStart(4, "0"), czas: "2026-10-21T10:00:00Z", usluga: "ssh", konto: "admin", wynik: "ok" });
  return rows;
}

/* Zastępnik usługi: `total` zdarzeń od najnowszych; odpowiada jak `login_history.odczytaj` w trybie porcji. */
function portionService(total, calls) {
  return async (url, body, timeoutMs) => {
    calls.push({ url, body, timeoutMs });
    const p = body.parametry;
    const offset = p.offset || 0;
    const rows = portionRows(offset + 1, Math.min(total, offset + p.limit));
    return { ok: true, dane: { serwer: body.serwer, lista: { wiersze: rows, razem: total, total, offset, limit: p.limit, has_more: offset + p.limit < total, before: p.before || "2026-10-21T12:00:00Z" } } };
  };
}

test("parametry porcji: filtry jak w odczycie, ale limit, offset i before zamiast strony", () => {
  const filters = m.loginHistoryFilters({ usluga: "ssh", wynik: "failed", okres: "24h", konto: "admin", sort: "-konto", strona: "4" });
  assert.deepEqual(m.loginHistoryPortionRequest(filters, {}), { okres: "24h", usluga: "ssh", wynik: "failed", konto: "admin", adres: "", sortuj: "konto", kierunek: "malejaco", limit: 50 });
  assert.deepEqual(m.loginHistoryPortionRequest(filters, { limit: 25, offset: 75, before: "2026-10-21T12:00:00Z" }), {
    okres: "24h", usluga: "ssh", wynik: "failed", konto: "admin", adres: "", sortuj: "konto", kierunek: "malejaco", limit: 25, offset: 75, before: "2026-10-21T12:00:00Z",
  });
  assert.equal(m.loginHistoryPortionRequest(filters, { limit: 5000 }).limit, m.LOGIN_HISTORY_PORTION_MAX);
  assert.equal(m.loginHistoryPortionRequest(filters, { limit: 10, offset: 0, before: "" }).offset, undefined);
  assert.equal(m.loginHistoryRequest(filters).strona, 4);
});

test("kolejne porcje składają się na całą listę zdarzeń bez powtórzeń", async () => {
  const calls = [];
  const read = portionService(120, calls);
  const filters = m.loginHistoryFilters({});
  const first = await m.loginHistoryPortionLoad(read, "danaco-nexus", filters, null, {});
  assert.deepEqual([first.ok, first.fetched, first.data.lista.loaded, calls[0].url, calls[0].body.odczyt, calls[0].body.serwer], [true, true, 50, "/api/zarzadzanie/odczyt", "logowania", "danaco-nexus"]);
  assert.equal(calls[0].body.parametry.before, undefined);
  assert.equal(m.loginHistoryPortionText(first.data), "50 najnowszych z 120");
  const second = await m.loginHistoryPortionLoad(read, "danaco-nexus", filters, first.data, {});
  assert.deepEqual([calls[1].body.parametry.offset, calls[1].body.parametry.before], [50, "2026-10-21T12:00:00Z"]);
  const third = await m.loginHistoryPortionLoad(read, "danaco-nexus", filters, second.data, {});
  assert.equal(third.data.lista.loaded, 120);
  assert.equal(m.loginHistoryPortionHasMore(third.data), false);
  assert.equal(m.loginHistoryPortionText(third.data), "Wszystkie: 120");
  assert.deepEqual(third.data.lista.wiersze.map((x) => x.id), portionRows(1, 120).map((x) => x.id));
  const done = await m.loginHistoryPortionLoad(read, "danaco-nexus", filters, third.data, {});
  assert.deepEqual([done.fetched, done.data === third.data, calls.length], [false, true, 3]);
});

test("porcja po pierwszej stronie w trybie stron: offset z liczby wierszy, before z odpowiedzi", async () => {
  const calls = [];
  const read = portionService(80, calls);
  const page = { lista: { wiersze: portionRows(1, 50), razem: 80, total: 80, strona: 1, na_stronie: 50, stron: 2, offset: 0, limit: 50, has_more: true, before: "2026-10-21T11:59:00Z" } };
  const next = await m.loginHistoryPortionLoad(read, "s", m.loginHistoryFilters({}), page, {});
  assert.deepEqual([calls[0].body.parametry.offset, calls[0].body.parametry.before, next.data.lista.loaded], [50, "2026-10-21T11:59:00Z", 80]);
});

test("lista sięga 20000 zdarzeń, ostatnia porcja jest krótsza", async () => {
  const calls = [];
  const read = portionService(50000, calls);
  let data = null;
  for (let i = 0; i < 120; i += 1) {
    const r = await m.loginHistoryPortionLoad(read, "s", m.loginHistoryFilters({}), data, { limit: 200 });
    data = r.data;
    if (!r.fetched) break;
  }
  assert.equal(data.lista.loaded, m.LOGIN_HISTORY_PORTION_REACH);
  assert.equal(calls.length, 100);
});

test("błąd usługi wraca z komunikatem i kodem", async () => {
  const bad = async () => ({ ok: false, blad: "Pole limit musi być liczbą całkowitą od 1 do 200.", kod: "zle-zadanie" });
  assert.deepEqual(await m.loginHistoryPortionLoad(bad, "s", m.loginHistoryFilters({}), null, {}), { ok: false, error: "Pole limit musi być liczbą całkowitą od 1 do 200.", code: "zle-zadanie" });
  const r = await m.loginHistoryPortionLoad(async () => ({ ok: false }), "s", m.loginHistoryFilters({}), null, {});
  assert.match(r.error, /kolejnych zdarzeń/);
});

test("scalanie porcji pomija powtórzone zdarzenia i nie zmienia poprzedniej odpowiedzi", () => {
  const previous = { lista: { wiersze: portionRows(1, 3) } };
  const merged = m.loginHistoryPortionMerge(previous, { serwer: "s", lista: { wiersze: portionRows(3, 5), total: 5, has_more: false } });
  assert.deepEqual(merged.lista.wiersze.map((x) => x.id), ["id0001", "id0002", "id0003", "id0004", "id0005"]);
  assert.deepEqual([merged.lista.loaded, merged.lista.total, merged.serwer, previous.lista.wiersze.length], [5, 5, "s", 3]);
  assert.equal(m.loginHistoryPortionMerge(null, null).lista.loaded, 0);
});

test("opis liczby zdarzeń: formy liczebnika, cała lista i brak zdarzeń", () => {
  const text = (loaded, total, more) => m.loginHistoryPortionText({ lista: { wiersze: portionRows(1, loaded), total, has_more: more } });
  assert.equal(text(1, 9, true), "1 najnowsze z 9");
  assert.equal(text(3, 9, true), "3 najnowsze z 9");
  assert.equal(text(50, 183, true), "50 najnowszych z 183");
  assert.equal(text(7, 7, false), "Wszystkie: 7");
  assert.equal(m.loginHistoryPortionText({ lista: { wiersze: [], total: 0 } }), "Brak zdarzeń");
  assert.equal(m.loginHistoryPortionText(null), "Brak zdarzeń");
});
