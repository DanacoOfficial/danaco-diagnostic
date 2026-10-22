// Scenariusze widoków narzędzi Danaco Config na klockach widoków (etap C2): Centrum zleceń, Wydania, Koszty i limity, Konta modelu i Dostępy.
// Listy to `data-table` z `filter-list`, szczegóły w `detail-panel` (?panel=) i wierszu rozwijanym (?row=), potwierdzenia przez okno `confirm` (#okno-potwierdzenia),
// czynności z hasłem przez dawne okno (#okno-akcji), stany odczytów przez `Resource`. Odpowiedzi API to mocki tras przeglądarki (kontekst.route), akcje liczą wywołania.
// Selektory po atrybutach `data-*` (`data-table`, `data-akcja`, `data-filter`, `data-section`). Uruchomienie: node config-narzedzia.cjs <katalog-z-plikami> <port> [<fd-gniazda>].
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { dtKlikAkcje } = require("./data-table-pomoc.cjs");
const { przejmij } = require("./kolejka.cjs");
const { pomoce } = require("./pomoce-config.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
const teraz = () => new Date().toISOString();
const wTabeli = (strona, klucz) => strona.locator(`[data-table="${klucz}"] tbody tr.data-table-row`);
const potwierdzenie = (strona) => strona.locator("#okno-potwierdzenia[open]");
const json = (cialo, status) => ({ status: status || 200, contentType: "application/json", body: JSON.stringify(cialo) });

/* ---------- dane próbne ---------- */
const ZLECENIA = {
  ok: true, dostepne: true, serwer: "danaco-server", silnik: true, limit_agentow: 5, zmierzono: teraz(),
  statystyki: { aktywne: 1, wstrzymane: 1, czeka_na_decyzje: 1, agenci_pracujacy: 2, koszt_dzis_usd: 12.4 },
  zlecenia: [
    { id: "z1", tytul: "Audyt interfejsu", stan: "pracuje", stan_nazwa: "Pracuje", zrodlo: "work-orders", konto: "danaco-official", sesja: "ded0ab6c-1111", pracujacych: 2, agenci: ["a1", "a2"], koszt_usd: 3.2, budzet_usd: 15, czas_s: 1800,
      limit_minut: 120, tury: 40, role: [{ agent: "a1", rola: "rozpoznanie", typ: "rozpoznanie" }, { agent: "a2", rola: "wykonawca", typ: "wykonawca" }], warunki: { brak_postepu_tur: 5 }, zlecajacy: "Danaco Official" },
    { id: "z2", tytul: "Porządki w repozytorium", stan: "wstrzymane", stan_nazwa: "Wstrzymane", zrodlo: "work-orders", konto: "danaco-agent", sesja: "aaaa0000-2222", pracujacych: 0, agenci: ["a3"], koszt_usd: 0.4, budzet_usd: 5, czas_s: 600,
      limit_minut: 60, tury: 5, role: [{ agent: "a3", rola: "wykonawca", typ: "wykonawca" }], warunki: {}, zlecajacy: "Danaco Official" },
  ],
  agenci: [
    { id: "a1", nr: 1, typ: "rozpoznanie", stan: "pracuje", stan_nazwa: "Pracuje", konto: "danaco-official", sesja: "ded0ab6c-1111", konto_modelu: "account-1", koszt_usd: 1.6, model: "claude-opus", tur: 20, max_tur: 100, ostatni_krok: "Read", opis: "Rozpoznanie" },
    { id: "a2", nr: 2, typ: "wykonawca", stan: "pracuje", stan_nazwa: "Pracuje", konto: "danaco-official", sesja: "ded0ab6c-1111", konto_modelu: "account-2", koszt_usd: 1.6, model: "claude-opus", tur: 20, max_tur: 100, ostatni_krok: "Edit", opis: "Wykonanie" },
    { id: "a3", nr: 1, typ: "wykonawca", stan: "wstrzymany", stan_nazwa: "Wstrzymany", konto: "danaco-agent", sesja: "aaaa0000-2222", konto_modelu: "account-1", koszt_usd: 0.4, model: "claude-sonnet", tur: 5, max_tur: 50, ostatni_krok: "Bash", opis: "Porządki" },
  ],
  sprawy: [
    { plik: "s1.md", id: "1", tytul: "Zatwierdzić zakres?", otwarta: true, stan: "czeka", tresc: "Agent prosi o zgodę na zapis poza zakresem.", sesja: "ded0ab6c-1111", agent: "a1", rodzaj: "zakres", utworzono: teraz() },
    { plik: "s2.md", id: "2", tytul: "Przekroczony limit", otwarta: false, stan: "rozstrzygnieta", tresc: "Limit przekroczony.", sesja: "aaaa0000-2222", agent: "a3", rodzaj: "limit", utworzono: teraz() },
  ],
  kolejka: [{ id: "k1", cel: "Zadanie w kolejce" }],
};

const WYDANIA = {
  ok: true, dostepne: true, produkcja: { wersja: "1.2.3", od: teraz() }, poprzednia: "1.2.2", przed_githubem: 2, blokada_zajeta: false, zadanie: null,
  gotowa: { wersja: "1.2.4", czas: teraz(), test: "ok" },
  kroki: [{ id: "kontrola", etykieta: "Kontrola", stan: "gotowy" }, { id: "przygotowanie", etykieta: "Przygotowanie", stan: "gotowy" }, { id: "podglad", etykieta: "Podgląd", stan: "biezacy" }, { id: "wydanie", etykieta: "Wydanie", stan: "czeka" }, { id: "po", etykieta: "Po wydaniu", stan: "czeka" }],
  kontrola: { zmierzono: teraz(), pozycje: [{ klucz: "drzewo", nazwa: "Drzewo robocze", stan: "ok", tekst: "czyste" }, { klucz: "pamiec", nazwa: "Pamięć usług", stan: "uwaga", tekst: "81 %" }] },
  historia: [
    { wersja: "1.2.3", od: "2026-10-20T10:00:00Z", do: null, test: "ok", czas_s: 150, byla_na_produkcji: true, na_produkcji: true },
    { wersja: "1.2.2", od: "2026-10-18T10:00:00Z", do: "2026-10-20T10:00:00Z", test: "ok", czas_s: 140, byla_na_produkcji: true, na_produkcji: false },
    { wersja: "1.2.1", od: "2026-10-16T10:00:00Z", do: "2026-10-18T10:00:00Z", test: "bez-testow", czas_s: 90, byla_na_produkcji: true, na_produkcji: false },
  ],
};
const PODGLAD_WYDANIA = { ok: true, wersja: "1.2.4", liczba_commitow: 2, pliki: 3, dodane: 10, usuniete: 2, ryzyko: { poziom: "niskie", powod: "Zmiany tylko w interfejsie." }, staging: { zgodny: true, udane: 5, nieudane: 0, zrzuty: [] },
  commity: [{ sha: "abc1234", temat: "Zmiana A" }, { sha: "def5678", temat: "Zmiana B" }] };

const KONTA_KOSZTOW = { ok: true, dostepne: true, host: "danaco-server", zaktualizowano: teraz(), stare: false, dostepne_konta: 1, alarmy: [],
  konta: [{ id: "account-1", wolne: true, stan: "ok", util_5h: 0.12, util_7d: 0.4, reset_5h: teraz(), reset_7d: teraz(), agenci_usd: 1.2 }, { id: "account-2", wolne: false, stan: "limited", util_5h: 1, util_7d: 0.98, reset_5h: teraz(), reset_7d: teraz(), agenci_usd: 0 }] };
const ZUZYCIE = { ok: true, brak_danych: false, od: "2026-10-15", do: "2026-10-21", razem_usd: 12.5, stare: false, cennik: { zrodlo: "cennik.json" },
  pozycje: [{ id: "s1", etykieta: "Sesja ded0ab6c", usd: 8, tury: 120, stan: "aktywna" }, { id: "s2", etykieta: "Sesja aaaa0000", usd: 4.5, tury: 40, projekt: "danaco-diagnostic" }] };
const LIMITY = { ok: true, alarmy: [], pozycje: [{ id: "p1", etykieta: "Sesja ded0ab6c", udzial: 0.9, poziom: "uwaga", zuzycie_usd: 9, limit_usd: 10 }, { id: "p2", etykieta: "Agenci w tle", udzial: 0.2, poziom: "ok", zuzycie_usd: 2, limit_usd: 10 }],
  sprawy: [{ tytul: "Limit sesji", stan: "czeka", plik: "l1.md" }],
  konfiguracja: { baza: "baza-limitow", schemat: "danaco-config", pola: [
    { pole: "limits.session_usd", tytul: "Limit sesji (USD)", opis: "Najwyższy koszt jednej sesji.", typ: "number", grupa: "Sesje", min: 0, minWylacznie: true, max: 1000, wartosc: 10, jawna: true, dopuszczaNull: false },
    { pole: "limits.day_usd", tytul: "Limit dnia (USD)", opis: "Najwyższy koszt doby.", typ: "number", grupa: "Dni", min: 0, minWylacznie: true, max: 5000, wartosc: null, jawna: false, dopuszczaNull: true, domyslna: 100 }] } };
const PODGLAD_LIMITOW = { ok: true, propozycja: "p".repeat(32), rodzaj: "limits", zakres: "limits", wygasa_s: 1800, autor: "wlasciciel", baza: "baza-limitow", miejsca: [], miejsca_sprawdzone: [],
  roznice: [{ etykieta: "Limit sesji (USD)", bylo: 10, jest: 12 }], ryzyko: { poziom: "niskie", powod: "Nowe wartości dostanie następna sesja." }, uwagi: [], roznice_zlozone: {} };
const KONTA_MODELU = {
  ok: true, serwer: "danaco-nexus", host: "danaco-nexus", zaktualizowano: teraz(), stare: false, pomocnik: { dostepny: true }, alarmy: [],
  konta: [
    { id: "account-1", etykieta: "@danaco-group.pl", stan: "ok", util_5h: 0.12, util_7d: 0.4, reset_5h: teraz(), reset_7d: teraz(), organizacja: "org-aaaa", ta_sama_organizacja: ["account-2"], grupa_organizacji: "A", agenci: 1, maska: "sk-…abcd", wylaczone: false, rezerwa: false, wolne: true, token: { exists: true } },
    { id: "account-2", etykieta: "@danaco-group.pl", stan: "limited", util_5h: 1, util_7d: 0.98, reset_5h: teraz(), reset_7d: teraz(), organizacja: "org-aaaa", ta_sama_organizacja: ["account-1"], grupa_organizacji: "A", agenci: 0, maska: "sk-…wxyz", wylaczone: false, rezerwa: true, wolne: false, token: { exists: true } },
  ],
  reguly: { baza: "baza-regul", order: ["account-1", "account-2"], threshold: 0.9, max_state_age_s: 600, interval_s: 60, disabled: [], reserved: ["account-2"], pinned: {}, labels: { "account-1": "@danaco-group.pl", "account-2": "@danaco-group.pl" },
    pola: [{ pole: "threshold", tytul: "Próg przełączenia", min: 0.5, max: 1, calkowite: false }, { pole: "max_state_age_s", tytul: "Maksymalny wiek stanu (s)", min: 30, max: 3600, calkowite: true }, { pole: "interval_s", tytul: "Interwał pomiaru (s)", min: 10, max: 600, calkowite: true }] },
};

/* ---------- mocki tras ---------- */
let dziennik;
const resetDziennika = () => { dziennik = { przygotowania: [], wykonania: [], podglady: [], tokeny: 0 }; };
resetDziennika();

/* Akcje usługi: „przygotuj” zwraca token i opis (hasło wymagane dla akcji z listy), „wykonaj” zapisuje wywołanie; `wariant` zmienia odpowiedzi (np. błąd wykonania). */
async function mockiNarzedzi(kontekst, wariant) {
  const w = wariant || {};
  const haslo = new Set(w.haslo || ["model-account-reveal", "zastosuj-dostepy"]);
  await kontekst.route("**/api/akcje/przygotuj", (t) => {
    const cialo = t.request().postDataJSON();
    dziennik.przygotowania.push(cialo);
    const numer = ++dziennik.tokeny;
    return t.fulfill(json({ ok: true, token: "tok-" + numer, opis: "Wykonać " + cialo.akcja + "?", skutek: "", ostrzezenia: ["Skutek testowy " + cialo.akcja + "."], ryzyko: cialo.akcja === "stop-all-agents" ? "wysokie" : "niskie",
      ryzyko_opis: "Ryzyko — powód usługi dla " + cialo.akcja + ".", odwracalne: "tak", cofniecie: "Tak, w teście.", szczegoly: [], wygasa_s: 120, wymaga_hasla: haslo.has(cialo.akcja) }));
  });
  await kontekst.route("**/api/akcje/wykonaj", (t) => {
    const cialo = t.request().postDataJSON();
    dziennik.wykonania.push(cialo);
    if (w.wykonanie === "blad") return t.fulfill(json({ ok: false, kod: "blad-wykonania", komunikat: "Usługa odmówiła wykonania." }, 500));
    return t.fulfill(json({ ok: true, komunikat: "Wykonano czynność.", szczegoly: w.szczegoly || {}, wiersze: [] }));
  });
  await kontekst.route("**/api/danaco-config/podglad-zasobu", (t) => {
    dziennik.podglady.push(t.request().postDataJSON());
    return t.fulfill(json(PODGLAD_LIMITOW));
  });
  await kontekst.route("**/api/orders/list**", (t) => (w.zlecenia === "blad" ? t.fulfill(json({ ok: false, kod: "blad-odczytu", komunikat: "Stan agentów jest chwilowo niedostępny." }, 500)) : t.fulfill(json(ZLECENIA))));
  await kontekst.route("**/api/orders/trace**", (t) => t.fulfill(json({ ok: true, zdarzenia: [{ rodzaj: "tool", tekst: "Read plik.js" }, { rodzaj: "text", tekst: "Analizuję zakres" }], przesuniecie: 100 })));
  await kontekst.route("**/api/releases/state**", (t) => t.fulfill(json(WYDANIA)));
  await kontekst.route("**/api/releases/preview**", (t) => t.fulfill(json(PODGLAD_WYDANIA)));
  await kontekst.route("**/api/costs/accounts**", (t) => t.fulfill(json(KONTA_KOSZTOW)));
  await kontekst.route("**/api/costs/usage**", (t) => t.fulfill(json(ZUZYCIE)));
  await kontekst.route("**/api/costs/limits**", (t) => t.fulfill(json(LIMITY)));
  await kontekst.route("**/api/model-accounts", (t) => t.fulfill(json(KONTA_MODELU)));
}

let ostatnieBledy = [];
let ostatniaStrona = null;
const otworzNarzedzia = async (przegladarka, trasa, opcje, wariant) => {
  const o = await otworz(przegladarka, trasa, Object.assign({ przedWejsciem: (k) => mockiNarzedzi(k, wariant) }, opcje || {}));
  ostatnieBledy = o.bledy;
  ostatniaStrona = o.strona;
  return o;
};

/* ---------- Centrum zleceń ---------- */
async function scenariuszZlecen(przegladarka) {
  await ustaw();
  resetDziennika();
  const { kontekst, strona, bledy } = await otworzNarzedzia(przegladarka, "#/zlecenia");
  await strona.locator('[data-table="zlecenia-tabela"]').waitFor({ timeout: 15000 });
  const karty = await strona.locator(".page-tabs-tab").allInnerTexts();
  wynik("zlecenia: karty Zlecenia, Agenci, Decyzje w adresie (szkielet strony)", karty.length === 3 && (await strona.locator('.page-tabs-tab[aria-current="page"]').getAttribute("data-karta")) === "zlecenia", JSON.stringify(karty));
  wynik("zlecenia: lista na data-table z filter-list — dwa zlecenia, licznik „2 z 2”", (await wTabeli(strona, "zlecenia-tabela").count()) === 2 && (await strona.locator('[data-filter-list="zlecenia-lista"] [data-licznik]').getAttribute("data-licznik")) === "2/2");
  wynik("zlecenia: statystyki w pasmie i etykieta kolejki zespołu bez słowa „silnik”", /aktywne/i.test(await tekst(strona.locator(".statystyki"))) && !/silnik/i.test(await tekst(strona.locator("#widok"))));
  await strona.locator('[data-filter-list="zlecenia-lista"] [data-filter="stan.wstrzymane"]').click();
  wynik("zlecenia: chip stanu zostawia jedno zlecenie, filtr jest w adresie (?f=)", (await wTabeli(strona, "zlecenia-tabela").count()) === 1 && /[?&]f=stan\.wstrzymane/.test(await strona.evaluate(() => location.hash)));
  await strona.locator('[data-filter-list="zlecenia-lista"] [data-akcja="list-clear"]').first().click();
  // Wiersz rozwijany: role zespołu i przebieg wybranego agenta.
  await wTabeli(strona, "zlecenia-tabela").first().locator('[data-akcja="table-toggle"]').click();
  await strona.locator('[data-section="przebieg"]').waitFor({ timeout: 8000 });
  await strona.locator("pre.config-orders-przebieg").waitFor({ timeout: 8000 });
  wynik("zlecenia: wiersz rozwijany (?row=) pokazuje role zespołu i przebieg pierwszego pracującego agenta", /rozpoznanie/.test(await tekst(strona.locator(".data-table-detail"))) && /Read plik\.js/.test(await tekst(strona.locator("pre.config-orders-przebieg"))));
  // Panel szczegółów z działaniami; Wstrzymaj przez okno confirm.
  await dtKlikAkcje(wTabeli(strona, "zlecenia-tabela").first().locator('[data-akcja="table-action"]'));
  await strona.locator("[data-detail-panel]").waitFor({ timeout: 8000 });
  wynik("zlecenia: szczegóły w panelu (?panel=) z faktami, rolami i działaniami", /panel=z1/.test(await strona.evaluate(() => location.hash)) && /Budżet/.test(await tekst(strona.locator("[data-detail-panel]"))) && (await strona.locator('[data-detail-panel] [data-akcja="pause"]').count()) === 1);
  await strona.locator('[data-detail-panel] [data-akcja="pause"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 8000 });
  const okno = await tekst(potwierdzenie(strona));
  wynik("zlecenia: Wstrzymaj otwiera okno potwierdzenia z ryzykiem i „Czy da się cofnąć”", /Wstrzymać pracę\?/.test(okno) && /Ryzyko/i.test(okno) && /Czy da się cofnąć/i.test(okno) && /Skutek testowy pause-order/.test(okno), okno.slice(0, 300));
  wynik("zlecenia: nic nie wykonano przed potwierdzeniem (tylko przygotowanie)", dziennik.przygotowania.length === 1 && dziennik.wykonania.length === 0 && dziennik.przygotowania[0].akcja === "pause-order");
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia[open]"), null, { timeout: 8000 });
  wynik("zlecenia: po potwierdzeniu poszło jedno wykonanie z tokenem z przygotowania", dziennik.wykonania.length === 1 && dziennik.wykonania[0].token === "tok-1");
  await strona.keyboard.press("Escape");
  // Działanie zbiorcze jednym oknem.
  await strona.evaluate(() => { location.hash = "#/zlecenia"; });
  await strona.locator('[data-table="zlecenia-tabela"]').waitFor({ timeout: 8000 });
  await strona.locator('[data-table="zlecenia-tabela"] [data-akcja="table-select-all"]').check();
  wynik("zlecenia: zaznaczanie grupowe pokazuje pasek działań zbiorczych", (await strona.locator(".data-table-bulk").getAttribute("data-zaznaczone")) === "2");
  resetDziennika();
  await strona.locator('.data-table-bulk [data-akcja="bulk-zatrzymaj"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 8000 });
  wynik("zlecenia: Zatrzymaj zaznaczone — jedno okno dla zleceń, w których ruch jest możliwy (1 z 2)", /Zatrzymaj \(1\)\?/.test(await tekst(potwierdzenie(strona))) && dziennik.przygotowania.length === 0, await tekst(potwierdzenie(strona)));
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia[open]"), null, { timeout: 8000 });
  wynik("zlecenia: seria wykonała przygotuj → wykonaj dla każdego zlecenia", dziennik.przygotowania.length === 1 && dziennik.wykonania.length === 1 && dziennik.przygotowania[0].akcja === "stop-order");
  // „Zatrzymaj wszystko” tylko w menu Więcej, czerwone, z oknem confirm.
  await strona.locator('[data-akcja="more"]').first().click();
  await strona.locator('.action-menu-item[data-akcja="stop-all"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 8000 });
  wynik("zlecenia: „Zatrzymaj wszystko” z menu Więcej ma czerwony przycisk potwierdzenia (ryzyko wysokie)", await strona.locator('#okno-potwierdzenia [data-akcja="confirm"]').evaluate((e) => e.classList.contains("przycisk-niebezpieczny")));
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm-cancel"]').click();
  await dostepnosc(strona, "zlecenia 1366 px");
  await zrzut(strona, "c2-zlecenia");
  wynik("zlecenia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszZlecenAgenciDecyzjeNowe(przegladarka) {
  await ustaw();
  resetDziennika();
  const { kontekst, strona, bledy } = await otworzNarzedzia(przegladarka, "#/zlecenia?karta=agenci");
  await strona.locator('[data-table="agenci-tabela"]').waitFor({ timeout: 15000 });
  wynik("agenci: trzy wiersze, filtr stanu i konta", (await wTabeli(strona, "agenci-tabela").count()) === 3 && (await strona.locator('[data-filter-list="agenci-lista"] [data-filter]').count()) >= 4);
  await wTabeli(strona, "agenci-tabela").first().locator('[data-akcja="table-toggle"]').click();
  await strona.locator('[data-section="wiadomosc-a1"]').waitFor({ timeout: 8000 });
  const wyslij = strona.locator('[data-section="wiadomosc-a1"] [data-akcja="send-message"]');
  wynik("agenci: wiersz rozwijany to formularz wiadomości (form) z wyłączonym „Wyślij…” bez treści", (await wyslij.getAttribute("aria-disabled")) === "true");
  await strona.locator('[data-section="wiadomosc-a1"] textarea').fill("Zawęź zakres do config-*");
  await wyslij.click();
  await potwierdzenie(strona).waitFor({ timeout: 8000 });
  wynik("agenci: Wyślij… otwiera okno potwierdzenia z treścią wiadomości", /Zawęź zakres do config-\*/.test(await tekst(potwierdzenie(strona))) && /Wysłać wiadomość/.test(await tekst(potwierdzenie(strona))));
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia[open]"), null, { timeout: 8000 });
  wynik("agenci: wiadomość poszła przez message-agent z treścią w celu", dziennik.wykonania.length === 1 && dziennik.przygotowania[0].akcja === "message-agent" && dziennik.przygotowania[0].cel.text === "Zawęź zakres do config-*", JSON.stringify(dziennik.przygotowania));
  await dtKlikAkcje(strona.locator('[data-table="agenci-tabela"] .data-table-row').nth(1).locator('[data-akcja="table-action"]'));
  await strona.locator("[data-detail-panel]").waitFor({ timeout: 8000 });
  wynik("agenci: panel agenta z faktami i działaniami", /Konto modelu/.test(await tekst(strona.locator("[data-detail-panel]"))) && (await strona.locator('[data-detail-panel] [data-akcja="agent-stop"]').count()) === 1);
  await strona.keyboard.press("Escape");
  await dostepnosc(strona, "zlecenia: agenci 1366 px");
  await zrzut(strona, "c2-zlecenia-agenci");
  await kontekst.close();

  const decyzje = await otworzNarzedzia(przegladarka, "#/zlecenia?karta=decyzje");
  await decyzje.strona.locator('[data-table="decyzje-tabela"]').waitFor({ timeout: 15000 });
  await decyzje.strona.locator('[data-filter-list="decyzje-lista"] [data-filter="stan.czeka"]').click();
  wynik("decyzje: filtr „Czeka” zostawia jedną sprawę", (await wTabeli(decyzje.strona, "decyzje-tabela").count()) === 1);
  await wTabeli(decyzje.strona, "decyzje-tabela").first().locator('[data-akcja="table-toggle"]').click();
  await decyzje.strona.locator('[data-akcja="show-in-session"]').click();
  wynik("decyzje: wiersz rozwijany z treścią sprawy i instrukcją „Pokaż w sesji”", /nadzor-decyzje/.test(await tekst(decyzje.strona.locator(".data-table-detail"))) && /zapis poza zakresem/.test(await tekst(decyzje.strona.locator(".data-table-detail"))));
  await decyzje.kontekst.close();

  const nowe = await otworzNarzedzia(przegladarka, "#/zlecenia?karta=nowe");
  const s = nowe.strona;
  await s.locator('[data-form="zlecenie-nowe"]').waitFor({ timeout: 15000 });
  const zastosuj = s.locator('[data-form-actions] [data-akcja="apply"]');
  wynik("nowe zlecenie: formularz (form) z przyklejonym paskiem form-actions, „Zastosuj” nieaktywne bez zmian", (await zastosuj.getAttribute("aria-disabled")) === "true" && (await s.locator("[data-form-actions]").count()) === 1);
  await s.locator("#form-zlecenie-nowe-budzet").fill("20");
  await zastosuj.click();
  await s.waitForFunction(() => document.querySelector(".form-error"), null, { timeout: 5000 });
  wynik("nowe zlecenie: „Zastosuj” sprawdza pola — brak celu daje błąd pod polem i nie otwiera okna", /wymagane/.test(await tekst(s.locator(".form-error").first())) && (await potwierdzenie(s).count()) === 0);
  await s.locator("#form-zlecenie-nowe-cel").fill("Przejrzeć widoki Danaco Config i zgłosić rozbieżności.");
  resetDziennika();
  await zastosuj.click();
  await potwierdzenie(s).waitFor({ timeout: 8000 });
  wynik("nowe zlecenie: okno potwierdzenia z podglądem „było → będzie” (cel, budżet)", /Cel/.test(await tekst(potwierdzenie(s))) && /Budżet/.test(await tekst(potwierdzenie(s))) && /Zapisać zlecenie w kolejce zespołu\?/.test(await tekst(potwierdzenie(s))));
  await s.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
  await s.waitForFunction(() => !document.querySelector("#okno-potwierdzenia[open]"), null, { timeout: 8000 });
  const cel = dziennik.przygotowania[0] && dziennik.przygotowania[0].cel;
  wynik("nowe zlecenie: do usługi poszło run-order z celem, budżetem i rolą", dziennik.przygotowania[0].akcja === "run-order" && cel.goal.startsWith("Przejrzeć widoki") && cel.budget_usd === 20 && cel.roles.join() === "wykonawca" && dziennik.wykonania.length === 1, JSON.stringify(dziennik.przygotowania));
  await dostepnosc(s, "zlecenia: nowe zlecenie 1366 px");
  await zrzut(s, "c2-zlecenia-nowe");
  wynik("zlecenia: karty Agenci, Decyzje i Nowe zlecenie bez błędów skryptu", bledy.length === 0 && decyzje.bledy.length === 0 && nowe.bledy.length === 0, JSON.stringify([bledy, decyzje.bledy, nowe.bledy]));
  await nowe.kontekst.close();
}

async function scenariuszStanowZlecen(przegladarka) {
  await ustaw();
  resetDziennika();
  const { kontekst, strona } = await otworzNarzedzia(przegladarka, "#/zlecenia", null, { zlecenia: "blad" });
  await strona.locator('[data-stan-zasobu="error"]').waitFor({ timeout: 15000 });
  wynik("zlecenia: błąd odczytu — komunikat Resource z powodem i przyciskiem „Spróbuj ponownie”", /Nie udało się pobrać zlecenia i agentów/.test(await tekst(strona.locator("#widok"))) && (await strona.locator('[data-akcja="retry"]').count()) === 1);
  await kontekst.close();
  const telefon = await otworzNarzedzia(przegladarka, "#/zlecenia", { szerokosc: 400, wysokosc: 800 });
  await telefon.strona.locator('[data-table="zlecenia-tabela"]').waitFor({ timeout: 15000 });
  await pauza(300);
  wynik("zlecenia 400 px: bez poziomego przewijania, wiersze jako karty", await bezNadmiaru(telefon.strona));
  await dostepnosc(telefon.strona, "zlecenia 400 px");
  await zrzut(telefon.strona, "c2-zlecenia-400");
  await telefon.kontekst.close();
}

/* ---------- Wydania ---------- */
async function scenariuszWydan(przegladarka) {
  await ustaw();
  resetDziennika();
  const { kontekst, strona, bledy } = await otworzNarzedzia(przegladarka, "#/wydania");
  await strona.locator('[data-table="wydania-historia-tabela"]').waitFor({ timeout: 15000 });
  wynik("wydania: kroki, kontrola (fact-list), podgląd z commitami (data-table) i historia (data-table)", (await strona.locator(".config-releases-krok").count()) === 5 && /Drzewo robocze/.test(await tekst(strona.locator('[data-section="wydania-kontrola"]'))) && (await wTabeli(strona, "wydania-commity-tabela").count()) === 2 && (await wTabeli(strona, "wydania-historia-tabela").count()) === 3);
  wynik("wydania: akcja główna „Wydaj” w szkielecie, a Przygotuj/Wypchnij/Cofnij w menu Więcej", (await strona.locator('.naglowek-strony-akcje [data-akcja="release-run"]').count()) === 1 && (await strona.locator('.naglowek-strony-akcje [data-akcja="more"]').count()) === 1);
  await strona.locator('[data-filter-list="wydania-historia"] [data-filter="test.bez-testow"]').click();
  wynik("wydania: filtr testu w historii zostawia jedno wydanie", (await wTabeli(strona, "wydania-historia-tabela").count()) === 1);
  await strona.locator('[data-filter-list="wydania-historia"] [data-akcja="list-clear"]').first().click();
  await dtKlikAkcje(wTabeli(strona, "wydania-historia-tabela").nth(1).locator('[data-akcja="table-action"]'));
  await potwierdzenie(strona).waitFor({ timeout: 8000 });
  wynik("wydania: „Cofnij tu” w historii otwiera okno potwierdzenia z wersją docelową", /1\.2\.2/.test(await tekst(potwierdzenie(strona))) && dziennik.przygotowania[0].akcja === "release-rollback" && dziennik.przygotowania[0].cel.wersja === "1.2.2");
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm-cancel"]').click();
  resetDziennika();
  await strona.locator('.naglowek-strony-akcje [data-akcja="release-run"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 8000 });
  wynik("wydania: Wydaj → okno z wersją 1.2.4 i skutkami; bez potwierdzenia nic się nie wykonuje", /Wydać wersję 1\.2\.4 na produkcję\?/.test(await tekst(potwierdzenie(strona))) && dziennik.wykonania.length === 0);
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm-cancel"]').click();
  await strona.locator('[data-akcja="more"]').first().click();
  wynik("wydania: „Cofnij” w menu Więcej jest czerwone", await strona.locator('.action-menu-item[data-akcja="release-rollback"]').evaluate((e) => e.classList.contains("action-menu-item-danger")));
  await strona.keyboard.press("Escape");
  await dostepnosc(strona, "wydania 1366 px");
  await zrzut(strona, "c2-wydania");
  wynik("wydania: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const telefon = await otworzNarzedzia(przegladarka, "#/wydania", { szerokosc: 400, wysokosc: 800 });
  await telefon.strona.locator('[data-table="wydania-historia-tabela"]').waitFor({ timeout: 15000 });
  wynik("wydania 400 px: bez poziomego przewijania", await bezNadmiaru(telefon.strona));
  await zrzut(telefon.strona, "c2-wydania-400");
  await telefon.kontekst.close();
}

/* ---------- Koszty i limity ---------- */
async function scenariuszKosztow(przegladarka) {
  await ustaw();
  resetDziennika();
  const { kontekst, strona, bledy } = await otworzNarzedzia(przegladarka, "#/koszty");
  await strona.locator('[data-table="koszty-konta-tabela"]').waitFor({ timeout: 15000 });
  wynik("koszty: konta modelu jako data-table (dwa konta) z filtrem stanu i linkiem „Zarządzaj”", (await wTabeli(strona, "koszty-konta-tabela").count()) === 2 && (await strona.locator('[data-table="koszty-konta-tabela"] a[href="#/konta-modelu"]').count()) >= 2);
  await strona.goto(P.plik("zywa.html", "#/koszty/zuzycie"));
  await strona.locator('[data-table="koszty-zuzycie-tabela"]').waitFor({ timeout: 15000 });
  wynik("koszty: zużycie — tabela z udziałem, USD i turami, domyślnie malejąco po USD", (await wTabeli(strona, "koszty-zuzycie-tabela").count()) === 2 && /Sesja ded0ab6c/.test(await tekst(wTabeli(strona, "koszty-zuzycie-tabela").first())));
  await strona.locator("#config-costs-grupa").selectOption("agent");
  wynik("koszty: zmiana grupowania odświeża odczyt (wybór pozostaje)", (await strona.locator("#config-costs-grupa").inputValue()) === "agent");
  await strona.goto(P.plik("zywa.html", "#/koszty/limity"));
  await strona.locator('[data-form="koszty-limity"]').waitFor({ timeout: 15000 });
  wynik("koszty: limity — zużycie wobec limitów i sprawy jako data-table, formularz ze schematu (form)", (await wTabeli(strona, "koszty-wobec-limitow-tabela").count()) === 2 && (await wTabeli(strona, "koszty-sprawy-tabela").count()) === 1 && (await strona.locator('[data-form="koszty-limity"] .form-field').count()) === 2);
  const zastosuj = strona.locator('[data-form-actions] [data-akcja="apply"]');
  wynik("koszty: pasek form-actions bez zmian — „Zastosuj” nieaktywne", (await zastosuj.getAttribute("aria-disabled")) === "true");
  await strona.locator("#form-koszty-limity-limits-session_usd").fill("12");
  await strona.waitForFunction(() => document.querySelector('[data-section="config-podglad-zasobu-limity"]'), null, { timeout: 8000 });
  await strona.locator('[data-section="config-podglad-zasobu-limity"] .fact-row').first().waitFor({ timeout: 8000 });
  wynik("koszty: podgląd liczy się sam po zmianie pola i wysyła tylko zmienione pole z bazą", dziennik.podglady.length >= 1 && dziennik.podglady[dziennik.podglady.length - 1].rodzaj === "limits" && dziennik.podglady[dziennik.podglady.length - 1]["limits.session_usd"] === 12 && !("limits.day_usd" in dziennik.podglady[dziennik.podglady.length - 1]), JSON.stringify(dziennik.podglady));
  await strona.locator("#form-koszty-limity-limits-session_usd").fill("0");
  await strona.locator("#form-koszty-limity-limits-session_usd").blur();
  wynik("koszty: wartość równa dolnej granicy wyłącznej daje błąd walidacji pod polem", /większa niż 0/.test(await tekst(strona.locator('[data-pole="limits.session_usd"] .form-error'))));
  await strona.locator("#form-koszty-limity-limits-session_usd").fill("12");
  resetDziennika();
  await zastosuj.click();
  await potwierdzenie(strona).waitFor({ timeout: 8000 });
  wynik("koszty: „Zastosuj” — jedno okno z „było → będzie” i ryzykiem z podglądu usługi", /10 → 12|10.*12/.test(await tekst(potwierdzenie(strona))) && /Zapisać zmiany limitów\?/.test(await tekst(potwierdzenie(strona))));
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia[open]"), null, { timeout: 8000 });
  wynik("koszty: zapis poszedł akcją zapisz-zasob-konfiguracji z propozycją z podglądu", dziennik.przygotowania.length === 1 && dziennik.przygotowania[0].akcja === "zapisz-zasob-konfiguracji" && dziennik.przygotowania[0].cel.propozycja === "p".repeat(32) && dziennik.wykonania.length === 1, JSON.stringify(dziennik.przygotowania));
  await dostepnosc(strona, "koszty: limity 1366 px");
  await zrzut(strona, "c2-koszty-limity");
  wynik("koszty: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const telefon = await otworzNarzedzia(przegladarka, "#/koszty/limity", { szerokosc: 400, wysokosc: 800 });
  await telefon.strona.locator('[data-form="koszty-limity"]').waitFor({ timeout: 15000 });
  wynik("koszty 400 px: limity bez poziomego przewijania", await bezNadmiaru(telefon.strona));
  await zrzut(telefon.strona, "c2-koszty-400");
  await telefon.kontekst.close();
}

/* ---------- Konta modelu ---------- */
async function scenariuszKontModelu(przegladarka) {
  await ustaw();
  resetDziennika();
  const { kontekst, strona, bledy } = await otworzNarzedzia(przegladarka, "#/konta-modelu");
  await strona.locator('[data-table="konta-tabela"]').waitFor({ timeout: 15000 });
  wynik("konta modelu: lista kont jako data-table z filter-list (dwa konta)", (await wTabeli(strona, "konta-tabela").count()) === 2 && (await strona.locator('[data-filter-list="konta-lista"]').count()) === 1);
  await dtKlikAkcje(wTabeli(strona, "konta-tabela").first().locator('[data-akcja="table-action"]'));
  await strona.locator("[data-detail-panel]").waitFor({ timeout: 8000 });
  wynik("konta modelu: szczegóły konta w panelu (?panel=) — okna, odnowienia, organizacja, maska", /Okno 5 godzin/.test(await tekst(strona.locator("[data-detail-panel]"))) && /org-aaaa/.test(await tekst(strona.locator("[data-detail-panel]"))));
  await strona.keyboard.press("Escape");
  await wTabeli(strona, "konta-tabela").first().locator('td[data-etykieta="Konto"]').click({ position: { x: 4, y: 4 } });
  await strona.locator("[data-detail-panel]").waitFor({ timeout: 8000 });
  wynik("konta modelu: kliknięcie wiersza (rowClick, akcja „Szczegóły”) otwiera panel szczegółów", (await strona.locator("[data-detail-panel]").count()) === 1);
  await strona.keyboard.press("Escape");
  await strona.locator('.naglowek-strony-akcje [data-akcja="measure"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 8000 });
  wynik("konta modelu: „Zmierz teraz” przez okno confirm (czynność bez hasła)", /Zmierzyć konta teraz\?/.test(await tekst(potwierdzenie(strona))) && dziennik.przygotowania[0].akcja === "model-account-check");
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia[open]"), null, { timeout: 8000 });
  wynik("konta modelu: pomiar wykonany jednym wykonaniem", dziennik.wykonania.length === 1);
  resetDziennika();
  await wTabeli(strona, "konta-tabela").first().locator('[data-akcja="more"]').click();
  await wTabeli(strona, "konta-tabela").first().locator('.action-menu-item[data-akcja="reveal-token"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 8000 });
  wynik("konta modelu: pokazanie tokenu (wymaga hasła) w oknie confirm z polem hasła, bez dawnego okna", (await strona.locator('#okno-potwierdzenia[open] [data-confirm="password-input"]').count()) === 1 && (await strona.locator("#okno-akcji[open]").count()) === 0);
  await strona.locator('#okno-potwierdzenia [data-confirm="password-input"]').fill("haslo-testowe");
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia[open]"), null, { timeout: 8000 });
  wynik("konta modelu: wykonanie odsłonięcia niesie hasło z okna confirm", dziennik.wykonania.length === 1 && dziennik.wykonania[0].haslo === "haslo-testowe" && dziennik.wykonania[0].token === "tok-1", JSON.stringify(dziennik.wykonania));
  await dostepnosc(strona, "konta modelu 1366 px");
  await zrzut(strona, "c2-konta-modelu");
  wynik("konta modelu: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Dostępy ---------- */
async function scenariuszDostepow(przegladarka) {
  await ustaw();
  resetDziennika();
  const { kontekst, strona, bledy } = await otworzNarzedzia(przegladarka, "#/dostepy");
  await strona.getByRole("heading", { name: "Terminal panelu" }).waitFor({ timeout: 15000 });
  wynik("dostępy: karty jako section, lista kont komputera i kluczy SSH jako data-table", (await strona.locator('[data-section="dostepy-terminal"]').count()) === 1 && (await strona.locator('[data-table="dostepy-komputer-tabela"]').count()) === 1);
  await strona.getByText("Klucze SSH", { exact: true }).click();
  await strona.locator('[data-table="dostepy-klucze-tabela"]').waitFor({ timeout: 8000 });
  wynik("dostępy: klucze SSH na data-table z filtrem stanu („Do wygenerowania” 1 z 2)", (await wTabeli(strona, "dostepy-klucze-tabela").count()) === 2 && /Do wygenerowania/.test(await tekst(strona.locator('[data-filter-list="dostepy-klucze"]'))));
  await strona.locator('[data-filter-list="dostepy-klucze"] [data-filter="stan.do-wygenerowania"]').click();
  wynik("dostępy: filtr „Do wygenerowania” zostawia jeden klucz", (await wTabeli(strona, "dostepy-klucze-tabela").count()) === 1);
  await strona.getByRole("checkbox", { name: "Konsola Python włączona" }).check();
  await strona.waitForFunction(() => [...document.querySelectorAll("button")].some((b) => b.textContent === "Zastosuj…" && !b.disabled), null, { timeout: 8000 });
  await strona.getByRole("button", { name: "Zastosuj…" }).click();
  await potwierdzenie(strona).waitFor({ timeout: 8000 });
  wynik("dostępy: zastosowanie wymaga hasła, więc okno confirm ma pole hasła (bez dawnego okna)", (await strona.locator('#okno-potwierdzenia[open] [data-confirm="password-input"]').count()) === 1 && (await strona.locator("#okno-akcji[open]").count()) === 0, (await tekst(potwierdzenie(strona))).slice(0, 300) + " | " + JSON.stringify(dziennik.przygotowania));
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
  wynik("dostępy: puste hasło nie wysyła czynności", (await tekst(potwierdzenie(strona))).includes("To pole jest wymagane") && dziennik.wykonania.length === 0);
  await strona.locator('#okno-potwierdzenia [data-confirm="password-input"]').fill("haslo-testowe");
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia[open]"), null, { timeout: 8000 });
  wynik("dostępy: zastosowanie wysłane z hasłem", dziennik.wykonania.length === 1 && dziennik.wykonania[0].haslo === "haslo-testowe", JSON.stringify(dziennik.wykonania));
  await dostepnosc(strona, "dostępy 1366 px");
  wynik("dostępy: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

(async () => {
  let przegladarka;
  try {
    przegladarka = await chromium.launch();
  } catch (blad) {
    console.log("POMIN  brak przeglądarki Chromium dla Playwright: " + String(blad.message).split("\n")[0]);
    process.exitCode = KOD_BRAK_PRZEGLADARKI;
    return;
  }
  const nasluch = gniazdo === undefined ? port : "fd:3";
  const wejscia = gniazdo === undefined ? "inherit" : ["inherit", "inherit", "inherit", Number(gniazdo)];
  const serwerProbny = spawn("node", [path.join(__dirname, "stub-api.cjs"), nasluch, path.join(katalog, "stan.json")], { stdio: wejscia });
  const wybrane = process.env.DANACO_SCENARIUSZE ? process.env.DANACO_SCENARIUSZE.split(",") : null;
  try {
    await P.czekajNaSerwerProbny();
    const wszystkie = { scenariuszZlecen, scenariuszZlecenAgenciDecyzjeNowe, scenariuszStanowZlecen, scenariuszWydan, scenariuszKosztow, scenariuszKontModelu, scenariuszDostepow };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await P.stub("/_stan", JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8")));
      const poczatek = performance.now();
      try {
        await scenariusz(przegladarka);
      } catch (blad) {
        const widok = ostatniaStrona ? await ostatniaStrona.locator("#widok").innerText().then((t) => t.replace(/\s+/g, " ").slice(300, 1100)).catch(() => "?") : "";
        if (ostatniaStrona && process.env.DANACO_ZRZUTY) await ostatniaStrona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "blad-" + nazwa + ".png"), fullPage: true }).catch(() => null);
        wynik(nazwa + ": scenariusz przerwany wyjątkiem", false, String(blad.stack).split("\n").slice(0, 6).join(" / ") + " | błędy strony: " + JSON.stringify(ostatnieBledy.slice(0, 4)) + " | widok: " + widok);
      }
      console.log(`CZAS  ${nazwa} ${((performance.now() - poczatek) / 1000).toFixed(1)} s`);
    }
  } finally {
    serwerProbny.kill();
    await przegladarka.close();
  }
  const nieudane = P.nieudane();
  console.log(nieudane === 0 ? "\nWszystkie sprawdzenia przeszły." : `\nNieudane sprawdzenia: ${nieudane}.`);
  process.exitCode = nieudane === 0 ? 0 : 1;
})();
