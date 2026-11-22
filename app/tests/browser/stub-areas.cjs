// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Odczyty obszarów serwera w serwerze próbnym API (etap C3a): „agenci-modelu” (podagenci, konta modelu, znaczniki sesji, historia) i stan Danaco Too (GET /api/danaco-too/stan).
// Odczyty obszarów serwera w serwerze próbnym API: „agenci-modelu” (podagenci, konta modelu, znaczniki sesji, historia) i stan Danaco Too (GET /api/danaco-too/stan).
// Kształty odpowiadają odczytom `danaco_diagnostic/model_agents.py` i `danaco_too.py` (pola, których używa widok). Wariant: scenariusz.agenci = "blad" (odczyt kończy się błędem).
const iso = (minuty) => new Date(Date.now() - minuty * 60000).toISOString().replace(/\.\d+Z$/, "Z");

function agenci() {
  return {
    ok: true, pobrano: iso(0),
    agenci: [
      { sesja: "6d66cf5f-fcac-4c65-9af2-1215149d8b26", nr: 1, typ: "podagent", opis: "Przebudowa listy usług na wspólne klocki", miejsce: "danaco-diagnostic", stan_widoczny: "pracuje", konto_systemowe: "danaco-official", konto_modelu: "account-1", model: "model-a",
        start: iso(40), koniec: null, czas_s: 2400, zatrzymanie_zlecone: false, blad: null, zuzycie: { tury: 12, wyjscie: 48000, cache_odczyt: 2200000, koszt_usd: 1.25 } },
      { sesja: "6d66cf5f-fcac-4c65-9af2-1215149d8b26", nr: 2, typ: "podagent", opis: "Testy przeglądarkowe obszarów", miejsce: "danaco-diagnostic", stan_widoczny: "bez-procesu", konto_systemowe: "danaco-official", konto_modelu: "account-2", model: "model-a",
        start: iso(180), koniec: null, czas_s: 10800, zatrzymanie_zlecone: false, blad: null, zuzycie: { tury: 40, wyjscie: 120000, cache_odczyt: 9000000, koszt_usd: 4.1 } },
      { sesja: "aaaaaaaa-1111-4222-8333-444444444444", nr: 1, typ: "podagent", opis: "Przegląd dokumentacji", miejsce: "danaco-config", stan_widoczny: "zakonczony", konto_systemowe: "danaco-official", konto_modelu: "account-1", model: "model-b",
        start: iso(900), koniec: iso(840), czas_s: 3600, zatrzymanie_zlecone: false, blad: null, zuzycie: { tury: 7, wyjscie: 21000, cache_odczyt: 800000, koszt_usd: 0.4 } },
      { sesja: "cccccccc-1111-4222-8333-555555555555", nr: 3, typ: "podagent", opis: "Naprawa testu", miejsce: "danaco-diagnostic", stan_widoczny: "blad", konto_systemowe: "danaco-official", konto_modelu: "account-2", model: "model-b",
        start: iso(1500), koniec: iso(1490), czas_s: 600, zatrzymanie_zlecone: false, blad: "kod wyjścia 2", zuzycie: null },
    ],
    podsumowanie: { pracuje: 1, bez_procesu: 1, koszt_usd: 5.75, pracuja_na_kontach_modelu: { "account-1": 1 } },
    konta_modelu: {
      zmierzono: Math.floor(Date.now() / 1000) - 300, nieaktualny: false, rejestr_dostepny: true, nastepne: "account-1",
      konta: [
        { nazwa: "account-1", w_rejestrze: true, zmieniono: iso(5000), state: "ok", stan_opis: "Dostępne", util_5h: 0.31, reset_5h: Math.floor(Date.now() / 1000) + 7200, util_7d: 0.12, reset_7d: Math.floor(Date.now() / 1000) + 400000 },
        { nazwa: "account-2", w_rejestrze: true, zmieniono: iso(5000), state: "limited", stan_opis: "Limit", util_5h: 0.98, reset_5h: Math.floor(Date.now() / 1000) + 1800, util_7d: 0.55, reset_7d: Math.floor(Date.now() / 1000) + 300000 },
      ],
    },
    systemd: { dostepne: true, zakresy: [{ zakres: "danaco-agent-danaco-diagnostic-1.scope" }] },
    znaczniki: [
      { zakres: "danaco-agent-danaco-diagnostic-6d66cf5f.scope", czas: iso(60), konto: "danaco-official", miejsce: "danaco-diagnostic", pochodzenie: "panel", zawsze_odblokowane: false, odblokowana_do: Math.floor(Date.now() / 1000) + 3600, proces_dziala: true },
      { zakres: "danaco-agent-danaco-config-aaaa1111.scope", czas: iso(900), konto: "danaco-official", miejsce: "danaco-config", pochodzenie: "root", zawsze_odblokowane: true, odblokowana_do: null, proces_dziala: false },
    ],
    historia: [
      { czas: iso(40), sesja: "6d66cf5f-fcac-4c65-9af2-1215149d8b26", nr: 1, typ: "podagent", konto_systemowe: "danaco-official", konto_modelu: "account-1", kod: null, wznowienie: false },
      { czas: iso(900), sesja: "aaaaaaaa-1111-4222-8333-444444444444", nr: 1, typ: "podagent", konto_systemowe: "danaco-official", konto_modelu: "account-1", kod: 0, wznowienie: false },
      { czas: iso(1500), sesja: "cccccccc-1111-4222-8333-555555555555", nr: 3, typ: "podagent", konto_systemowe: "danaco-official", konto_modelu: "account-2", kod: 2, wznowienie: true },
    ],
  };
}

function danacoToo() {
  const teraz = Math.floor(Date.now() / 1000);
  return {
    ok: true,
    jednostki: [
      { jednostka: "danaco-too.service", stan: "active", od: teraz - 86400, restarty: 0, pamiec_b: 180 * 1048576 },
      { jednostka: "danaco-too-worker.service", stan: "failed", od: teraz - 7200, restarty: 3, pamiec_b: 0 },
      { jednostka: "danaco-too-proxy.service", stan: "active", od: teraz - 40000, restarty: 1, pamiec_b: 64 * 1048576 },
    ],
    zdrowie: { ok: true, version: "1.4.2" },
    wydania: { dostepne: true, wersja: "1.4.2", data: iso(2000), strona: "https://too.example/pobierz", pliki: [
      { plik: "too-1.4.2-windows.exe", nazwa: "Danaco Too dla Windows", adres: "https://too.example/too-1.4.2.exe", podpisany: true, rozmiar: 90 * 1048576, sha256: "0123456789abcdef0123456789abcdef" },
      { plik: "too-1.4.2-linux.AppImage", nazwa: "Danaco Too dla Linuksa", adres: "https://too.example/too-1.4.2.AppImage", podpisany: false, rozmiar: 85 * 1048576, sha256: "fedcba9876543210fedcba9876543210" },
    ] },
    rdzen: { modelAccounts: { mode: "normalny", available: 3, total: 4, switches24h: 2, queue: [], recent: [] }, conversations: 5, pendingDecisions: 0, activeAgents: 1 },
    konta_pomiar: { available: 3, queue: [{ account: "account-1", state: "ok", util5h: 0.31, util7d: 0.12, resetAt: teraz + 7200 }, { account: "account-2", state: "limited", util5h: 0.98, util7d: 0.55, resetAt: teraz + 1800 }] },
    polaczenie: { polaczony: true, nazwa: "Panel Danaco Diagnostic", deviceId: "9f1c2d3e-aaaa-bbbb-cccc-111122223333", od: teraz - 500000, blad: null },
    urzadzenia: [{ id: "dev-1", name: "Telefon właściciela", type: "mobile", level: "owner", lastSeenAt: iso(30), revokedAt: null }],
    dziennik: ["22:01 worker: zadanie 41 zakończone", "22:03 rdzeń: połączenie z panelem"],
  };
}

function obsluz(zadanie, wynik, adres, cialo, tresc, pomocnicy) {
  const { odpowiedz, scenariusz } = pomocnicy;
  if (adres === "/api/danaco-too/stan" && zadanie.method === "GET") {
    odpowiedz(zadanie, wynik, 200, danacoToo());
    return true;
  }
  if (cialo && adres === "/api/zarzadzanie/odczyt" && cialo.odczyt === "agenci-modelu") {
    if (scenariusz.agenci === "blad") odpowiedz(zadanie, wynik, 502, { ok: false, kod: "blad-wykonania", komunikat: "Nie udało się odczytać agentów." });
    else odpowiedz(zadanie, wynik, 200, agenci());
    return true;
  }
  return false;
}

module.exports = { obsluz };
