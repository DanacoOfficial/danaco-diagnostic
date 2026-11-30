// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze zakładki Danaco Config w prawdziwej przeglądarce na serwerze próbnym API (etap C2, klocki widoków): uruchomienia (wychwytywanie, filtry, wiersz expandable), alarmy i kod,
// Scenariusze zakładki Danaco Config w prawdziwej przeglądarce na serwerze próbnym API (klocki widoków): uruchomienia (wychwytywanie, filtry, wiersz expandable), alarmy i kod,
// raport miejsc, wersje Code CLI (powrót do poprzedniej i przypięcie przez okno confirm), strona miejsca ze zgodnością, historia zmian z cofnięciem, zmiana konfiguracji
// (formularz `form` z paskiem `form-actions`, podgląd liczony sam, zapis jednym oknem potwierdzenia i wdrożenie na drugim serwerze), stany błędu i pusty, hooki, telefon i axe-core.
// Selektory po atrybutach `data-*` (`data-table`, `data-filter-list`, `data-filter`, `data-section`, `data-akcja`, `data-form`). Okno potwierdzenia to `#okno-potwierdzenia`.
// Odpowiedzi API pochodzą z pliku danaco-config.json zapisanego z prawdziwego kodu zaplecza (tests/config_data.py).
// Uruchomienie: node danaco-config.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");
const { przejmij } = require("./queue.cjs");
const { pomoce } = require("./config-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const DANE = JSON.parse(fs.readFileSync(path.join(katalog, "danaco-config.json"), "utf8"));
const P = pomoce(katalog, port);
const { wynik, licznik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
const ID = DANE.stale.identyfikator;
const KANCELARIA = DANE.stale.kancelaria;
const adresMiejsca = (id, edycja) => "#/danaco-config/miejsce/" + encodeURIComponent(id) + (edycja ? "/edycja" : "");
const wiersze = (strona, tabela) => strona.locator(`[data-table="${tabela}"] tbody tr.data-table-row`);
const chip = (strona, lista, filtr) => strona.locator(`[data-filter-list="${lista}"] [data-filter="${filtr}"]`);
const szukaj = (strona, lista) => strona.locator(`[data-filter-list="${lista}"] [data-akcja="list-search"]`);
const potwierdzenie = (strona) => strona.locator("#okno-potwierdzenia[open]");
const sekcja = (strona, klucz) => strona.locator(`[data-section="${klucz}"]`);
const pole = (id) => "#form-config-edycja-" + id.replace(/[^a-zA-Z0-9_-]/g, "-");

/* Sekcje strony miejsca są domyślnie zwinięte; klik w przełącznik sekcji (`section-toggle`) rozwija ją, o ile jest zwinięta. */
async function rozwinSekcje(strona, ...klucze) {
  for (const klucz of klucze) {
    const s = sekcja(strona, klucz);
    await s.waitFor({ state: "attached", timeout: 15000 });
    if ((await s.getAttribute("data-zwinieta")) === "true") await s.locator('[data-akcja="section-toggle"]').first().click();
  }
}

/* Grupy pól formularza poza pierwszą są zwijanymi `details` (klocek form, `form-advanced`); pole jest dostępne dopiero po ich rozwinięciu. */
async function poleDostepne(strona, id) {
  const lokalizator = strona.locator(pole(id));
  await lokalizator.waitFor({ state: "attached", timeout: 15000 });
  await strona.evaluate(() => { for (const d of document.querySelectorAll("details.form-advanced")) d.open = true; });
  await lokalizator.waitFor({ state: "visible", timeout: 15000 });
}

/* Lista naruszeń pokazuje 10 kart; wspólne „Pokaż kolejne” (`data-wiecej`) odsłania resztę. */
async function odslonListe(strona, klucz) {
  const wiecej = strona.locator(`[data-wiecej="${klucz}"]`);
  for (let i = 0; i < 20 && (await wiecej.count()) > 0; i += 1) await wiecej.first().click();
}

async function potwierdz(strona) {
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
  try {
    await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia[open]"), null, { timeout: 15000 });
  } catch (blad) {
    throw new Error("okno potwierdzenia nie zamknęło się: " + (await strona.evaluate(() => { const o = document.querySelector("#okno-potwierdzenia"); return o ? o.innerText.replace(/\s+/g, " ").slice(0, 400) : "brak"; })));
  }
}

/* ---------- Uruchomienia ---------- */

async function scenariuszUruchomien(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/danaco-config");
  await strona.locator('[data-table="config-uruchomienia-tabela"]').waitFor({ timeout: 15000 });
  const widok = await tekst(strona.locator("#widok"));
  wynik("uruchomienia: tytuł strony i nagłówek", (await strona.title()).includes("Danaco Config") && (await strona.locator("h1").innerText()) === "Danaco Config");
  const karty = await strona.locator("[data-karta]").allInnerTexts();
  wynik("uruchomienia: osiem kart w szkielecie strony, bieżąca to Uruchomienia", karty.length === 8 && /^Uruchomienia/.test(karty[0]) && (await strona.locator('[data-karta][aria-current="page"]').innerText()) === "Uruchomienia", JSON.stringify(karty));
  wynik("uruchomienia: licznik alarmów na karcie", (await tekst(strona.locator("[data-karta]", { hasText: "Alarmy" }))).includes(String(DANE.raport.naruszenia.length)));
  const p = DANE.raport.podsumowanie;
  const statystyki = await tekst(strona.locator(".statistics"));
  wynik("uruchomienia: liczby w skrócie", /miejsca/i.test(statystyki) && /działa inaczej/i.test(statystyki) && statystyki.includes(String(p.miejsc)), statystyki);
  const przechwytywanie = await tekst(strona.locator('[data-table="config-przechwytywanie"]'));
  wynik("przechwytywanie: oba serwery z trybem i licznikami", /danaco-nexus/.test(przechwytywanie) && /Zdarzenia jądra i przegląd co 5 s/.test(przechwytywanie) && /danaco-server/.test(przechwytywanie) && /Tylko przegląd co 5 s/.test(przechwytywanie), przechwytywanie);
  wynik("przechwytywanie: ostrzeżenie o ograniczonym trybie drugiego serwera", /ograniczonym trybie na: danaco-server/.test(widok), widok.slice(0, 400));
  const wszystkie = await wiersze(strona, "config-uruchomienia-tabela").allInnerTexts();
  wynik("lista: wszystkie grupy uruchomień, niezgodne na początku", wszystkie.length === p.miejsc && /Działa inaczej/.test(wszystkie[0]) && /Asystent klienta e-kancelarii/.test(wszystkie[0]), wszystkie[0]);
  wynik("lista: licznik „N z M” z filter-list", (await strona.locator('[data-filter-list="config-uruchomienia"] [data-licznik]').getAttribute("data-licznik")) === p.miejsc + "/" + p.miejsc);
  wynik("lista: miejsce z rejestru prowadzi do swojej strony", (await strona.locator(`[data-table="config-uruchomienia-tabela"] a[href="${adresMiejsca(KANCELARIA)}"]`).count()) === 1);
  wynik("lista: binarka i wersja z rejestru, nie „null”", !/null/.test(wszystkie.join(" ")) && /Code CLI/.test(wszystkie.join(" ")), wszystkie.join(" | ").slice(0, 300));
  await chip(strona, "config-uruchomienia", "zgodnosc.niezgodne").click();
  wynik("filtr: Działa inaczej (chip w adresie ?f=)", (await wiersze(strona, "config-uruchomienia-tabela").count()) === 1 && /f=zgodnosc\.niezgodne/.test(await strona.evaluate(() => location.hash)));
  await chip(strona, "config-uruchomienia", "zgodnosc.niezgodne").click();
  await chip(strona, "config-uruchomienia", "zgodnosc.poza-rejestrem").click();
  wynik("filtr: Poza rejestrem", (await wiersze(strona, "config-uruchomienia-tabela").count()) === 2);
  await chip(strona, "config-uruchomienia", "zgodnosc.poza-rejestrem").click();
  await chip(strona, "config-uruchomienia", "serwer.danaco-server").click();
  const naDrugim = await wiersze(strona, "config-uruchomienia-tabela").allInnerTexts();
  wynik("filtr: serwer danaco-server", naDrugim.length === 3 && naDrugim.every((w) => /danaco-server/.test(w)), naDrugim.join(" | ").slice(0, 200));
  await chip(strona, "config-uruchomienia", "serwer.danaco-server").click();
  await szukaj(strona, "config-uruchomienia").fill("opus");
  wynik("szukanie po modelu", (await wiersze(strona, "config-uruchomienia-tabela").count()) === 3);
  await szukaj(strona, "config-uruchomienia").fill("takiego-nie-ma");
  wynik("szukanie bez wyników: komunikat i czyszczenie filtra", /Nic nie pasuje do filtrów/.test(await tekst(strona.locator('[data-filter-list="config-uruchomienia"]'))));
  await strona.locator('[data-filter-list="config-uruchomienia"] [data-akcja="list-clear"]').first().click();
  wynik("czyszczenie filtra przywraca listę", (await wiersze(strona, "config-uruchomienia-tabela").count()) === p.miejsc);
  await chip(strona, "config-uruchomienia", "rejestr.nie").click();
  wynik("poza rejestrem: dwie pozycje (filtr „Poza rejestrem”)", (await wiersze(strona, "config-uruchomienia-tabela").count()) === 2);
  await wiersze(strona, "config-uruchomienia-tabela").first().locator('[data-akcja="table-toggle"]').click();
  const szczegoly = await tekst(strona.locator("[data-detail]"));
  wynik("poza rejestrem: szczegóły ostatniego uruchomienia z poleceniem i powodami w wierszu rozwijanym (?row=)", /Polecenie/.test(szczegoly) && /Numer procesu/.test(szczegoly) && /Kategoria/.test(szczegoly) && /row=/.test(await strona.evaluate(() => location.hash)), szczegoly.slice(0, 300));
  await pauza(6500);
  wynik("poza rejestrem: rozwinięcie przetrwało odświeżenie widoku", (await strona.locator('[data-row][data-rozwiniety="true"]').count()) >= 1);
  await dostepnosc(strona, "uruchomienia 1366 px");
  await zrzut(strona, "danaco-config-uruchomienia");
  wynik("uruchomienia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Alarmy, raport ---------- */

async function scenariuszAlarmowIRaportu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/danaco-config/alarmy");
  await strona.locator('[data-lista="config-alarmy"]').waitFor({ timeout: 15000 });
  await odslonListe(strona, "config-alarmy-naruszenia");
  const alarmy = await strona.locator('[data-lista="config-alarmy"] > li').allInnerTexts();
  wynik("alarmy: tyle kart, ile naruszeń w raporcie", alarmy.length === DANE.raport.naruszenia.length, alarmy.length + " z " + DANE.raport.naruszenia.length);
  wynik("alarmy: nazwa obszaru Danaco Config zamiast surowego „config”", (await tekst(strona.locator('[data-lista="config-alarmy"]'))).includes("Danaco Config") && !/Dotyczy: config/.test(await tekst(strona.locator('[data-lista="config-alarmy"]'))));
  wynik("alarmy: karta wskazuje serwer i prowadzi do szczegółów", (await strona.locator('[data-lista="config-alarmy"] a', { hasText: "danaco-server" }).count()) >= 1 && (await strona.locator('[data-lista="config-alarmy"] a[href*="/alarmy/config"]').count()) === alarmy.length);
  wynik("alarmy: rada nie odsyła do nieistniejących zakładek", !/Danaco Config › (Zgodność|Kod)\b/.test(await tekst(strona.locator('[data-lista="config-alarmy"]'))));
  const kod = await tekst(strona.locator('[data-table="config-kod-tresc-danaco-nexus"]'));
  wynik("kod: treść zapisana w kodzie z przykładami (data-table w sekcji zwijanej)", /e-kancelaria/.test(kod) && /SYSTEM_PROMPT/.test(kod), kod);
  const wywolania = await tekst(strona.locator('[data-table="config-kod-wywolania-danaco-nexus"]'));
  wynik("kod: wywołania z oznaczeniem, czy projekt jest w rejestrze", /raporty/.test(wywolania) && /Nie/.test(wywolania) && /Tak/.test(wywolania), wywolania);
  wynik("wyjątki: pusty stan z objaśnieniem", /Brak zatwierdzonych wyjątków/.test(await tekst(strona.locator('[data-table="config-wyjatki"]'))));
  await dostepnosc(strona, "alarmy 1366 px");
  await zrzut(strona, "danaco-config-alarmy");
  await strona.locator("[data-karta]", { hasText: "Raport" }).click();
  await strona.locator('[data-table="config-raport-tabela"]').waitFor({ timeout: 10000 });
  wynik("raport: wszystkie miejsca obu serwerów", (await wiersze(strona, "config-raport-tabela").count()) === DANE.raport.podsumowanie.miejsc);
  const raport = await tekst(strona.locator('[data-table="config-raport-tabela"]'));
  wynik("raport: model, konta Claude i zgodność w wierszu", /claude-opus-5-5/.test(raport) && /konto-1 › konto-2/.test(raport) && /Działa inaczej/.test(raport), raport.slice(0, 300));
  wynik("raport: binarka z wersją, bez „null”", !/null/.test(raport) && /2\.1\.296/.test(raport));
  const konta = await tekst(strona.locator('[data-table="config-konta"]'));
  wynik("raport: konta Claude w rotacji z limitem", /konto-1/.test(konta) && /konto-2/.test(konta) && /limit 5 godzin/.test(konta), konta);
  const wersje = await tekst(strona.locator('[data-table="config-raport-wersje"]'));
  wynik("raport: wersje Code CLI na serwerach", /2\.1\.299/.test(wersje) && /brak nowszej wersji/.test(wersje), wersje);
  await chip(strona, "config-raport", "zgodnosc.niezgodne").click();
  wynik("raport: filtr zgodności", (await wiersze(strona, "config-raport-tabela").count()) === 1);
  await dostepnosc(strona, "raport 1366 px");
  await zrzut(strona, "danaco-config-raport");
  wynik("alarmy i raport: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Wersje Code CLI ---------- */

/* ---------- Brama API · serwer (przełącznik połączenia bezpośredniego z silnikiem, akcje `api-direct-on` / `api-direct-off`) ---------- */

async function scenariuszBramyApi(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/danaco-config/wersje");
  const nexus = sekcja(strona, "config-brama-danaco-nexus");
  const server = sekcja(strona, "config-brama-danaco-server");
  await nexus.waitFor({ timeout: 15000 });
  const brama = DANE.raport.brama_api;
  wynik("brama API: dane próbne z kodu zaplecza (nexus tylko przez bramę, server z połączeniem bezpośrednim)", brama["danaco-nexus"].direct_requested === false && brama["danaco-server"].direct_requested === true);
  const tekstNexusa = await tekst(nexus);
  const tekstServera = await tekst(server);
  wynik("brama API: sekcja serwera z przełącznikiem w stanie „tylko przez bramę”", /Brama API · danaco-nexus/.test(tekstNexusa) && /Tylko przez bramę API/.test(tekstNexusa) && /Założona: połączenia z API dostawcy poza bramą są odrzucane/.test(tekstNexusa) && /Odczyt stanu/.test(tekstNexusa), tekstNexusa.slice(0, 300));
  wynik("brama API: sekcja drugiego serwera pokazuje włączone połączenie bezpośrednie i zdjętą zaporę", /Brama API · danaco-server/.test(tekstServera) && /Bezpośrednie \(poza bramą\)/.test(tekstServera) && /Zdjęta: połączenia z API dostawcy poza bramą nie są odrzucane/.test(tekstServera), tekstServera.slice(0, 300));
  wynik("brama API: stan przełącznika występuje w sekcji raz (badge w nagłówku, fakty niosą inną treść)", (tekstNexusa.match(/Tylko przez bramę API/g) || []).length === 1 && (tekstServera.match(/Bezpośrednie \(poza bramą\)/g) || []).length === 1 && (await nexus.locator("[data-fact]").count()) === 2, JSON.stringify([tekstNexusa, tekstServera]));
  wynik("brama API: przycisk zgodny ze stanem (Włącz tam, gdzie wyłączone; Wyłącz tam, gdzie włączone)", /^Włącz połączenie bezpośrednie$/i.test(await tekst(nexus.locator('[data-akcja="api-direct-on"]'))) && /^Wyłącz połączenie bezpośrednie$/i.test(await tekst(server.locator('[data-akcja="api-direct-off"]')))
    && (await nexus.locator('[data-akcja="api-direct-off"]').count()) === 0 && (await server.locator('[data-akcja="api-direct-on"]').count()) === 0,
    JSON.stringify([await tekst(nexus.locator('[data-akcja="api-direct-on"]')), await tekst(server.locator('[data-akcja="api-direct-off"]')), await nexus.locator('[data-akcja="api-direct-off"]').count(), await server.locator('[data-akcja="api-direct-on"]').count()]));
  wynik("brama API: nieświeży stan i rozbieżność nie pokazują ostrzeżeń przy świeżym, zgodnym odczycie", !/nie był odświeżany/.test(tekstNexusa + tekstServera) && !/nie zgadzają się/.test(tekstNexusa + tekstServera));
  await dostepnosc(strona, "brama API 1366 px");
  await zrzut(strona, "danaco-config-brama-api");
  await nexus.locator('[data-akcja="api-direct-on"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 10000 });
  const opisWlaczenia = await tekst(potwierdzenie(strona));
  wynik("włączenie: okno confirm z opisem skutku i ryzykiem wysokim", /Włączyć połączenie bezpośrednie z silnikiem/.test(opisWlaczenia) && /wysokie/i.test(opisWlaczenia) && /Zapora przestanie odrzucać/.test(opisWlaczenia), opisWlaczenia.slice(0, 300));
  wynik("włączenie: okno ma pole hasła i nie jest dawnym oknem akcji", (await strona.locator('#okno-potwierdzenia[open] [data-confirm="password-input"]').count()) === 1 && (await strona.locator("#okno-akcji[open]").count()) === 0);
  wynik("włączenie: przygotowanie poszło dla właściwej akcji i serwera, jeszcze bez wykonania", (await licznik()).config.przygotowania.some((x) => x.akcja === "api-direct-on" && x.serwer === "danaco-nexus") && (await licznik()).config.wykonania.length === 0);
  await strona.locator('#okno-potwierdzenia [data-confirm="password-input"]').fill("haslo-testowe");
  await potwierdz(strona);
  let l = await licznik();
  wynik("włączenie: do usługi poszła akcja api-direct-on z hasłem (przechwycona w stubie)", l.config.wykonania.length === 1 && l.config.wykonania[0].akcja === "api-direct-on" && l.config.wykonania[0].serwer === "danaco-nexus" && l.config.wykonania[0].z_haslem === true, JSON.stringify(l.config.wykonania));
  wynik("włączenie: wynik z komunikatem usługi w powiadomieniu", /Połączenie bezpośrednie z silnikiem jest włączone/.test(await tekst(strona.locator("#powiadomienia"))), await tekst(strona.locator("#powiadomienia")));
  await server.locator('[data-akcja="api-direct-off"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 10000 });
  const opisWylaczenia = await tekst(potwierdzenie(strona));
  wynik("wyłączenie: okno confirm z opisem skutku, ryzykiem średnim i polem hasła", /Wyłączyć połączenie bezpośrednie\?/.test(opisWylaczenia) && /Zapora znów będzie odrzucać/.test(opisWylaczenia) && /średnie|srednie/i.test(opisWylaczenia) && (await strona.locator('#okno-potwierdzenia[open] [data-confirm="password-input"]').count()) === 1, opisWylaczenia.slice(0, 300));
  await strona.locator('#okno-potwierdzenia [data-confirm="password-input"]').fill("haslo-testowe");
  await potwierdz(strona);
  l = await licznik();
  wynik("wyłączenie: do usługi poszła akcja api-direct-off z hasłem dla danaco-server", l.config.wykonania.length === 2 && l.config.wykonania[1].akcja === "api-direct-off" && l.config.wykonania[1].serwer === "danaco-server" && l.config.wykonania[1].z_haslem === true, JSON.stringify(l.config.wykonania));
  wynik("brama API: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszBramyApiTelefon(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/danaco-config/wersje", { szerokosc: 400, wysokosc: 800 });
  const nexus = sekcja(strona, "config-brama-danaco-nexus");
  await nexus.waitFor({ timeout: 15000 });
  await pauza(300);
  wynik("brama API 400 px: sekcja i przycisk widoczne", (await nexus.isVisible()) && (await nexus.locator('[data-akcja="api-direct-on"]').isVisible()));
  wynik("brama API 400 px: bez poziomego przewijania", await bezNadmiaru(strona));
  await nexus.locator('[data-akcja="api-direct-on"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 10000 });
  wynik("brama API 400 px: okno confirm z polem hasła, bez poziomego przewijania", (await strona.locator('#okno-potwierdzenia[open] [data-confirm="password-input"]').count()) === 1 && await bezNadmiaru(strona));
  await strona.keyboard.press("Escape");
  await dostepnosc(strona, "brama API 400 px");
  wynik("brama API 400 px: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszWersji(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/danaco-config/wersje");
  const nexus = sekcja(strona, "config-wersje-danaco-nexus");
  const server = sekcja(strona, "config-wersje-danaco-server");
  await nexus.waitFor({ timeout: 15000 });
  const tekstNexusa = await tekst(nexus);
  wynik("wersje: produkcja, staging i ocena aktualizacji (fact-list)", /Produkcja 2\.1\.296/.test(tekstNexusa) && /Staging 2\.1\.299/.test(tekstNexusa) && /Przetestowana, można wdrożyć/.test(tekstNexusa), tekstNexusa.slice(0, 300));
  wynik("wersje: ocena aktualizacji jest plakietką w nagłówku sekcji i nie powtarza się w faktach", (tekstNexusa.match(/Przetestowana, można wdrożyć/g) || []).length === 1 && (await nexus.locator('[data-fact="ocena"]').count()) === 0, tekstNexusa.slice(0, 300));
  wynik("wersje: wynik testu staging z pozycją do uwagi", /Zaliczony z uwagami/.test(tekstNexusa) && /claude-haiku-5-5/.test(tekstNexusa));
  wynik("wersje: przypięcie dostępne tylko tam, gdzie jest przetestowana wersja", (await nexus.locator('[data-akcja="pin"]').count()) === 1 && (await server.locator('[data-akcja="pin"]').count()) === 0);
  wynik("wersje: bez przycisku „Zainstaluj”, z wyjaśnieniem", (await strona.locator("button", { hasText: "Zainstaluj" }).count()) === 0 && /nie ma wersji do ręcznego przypięcia/i.test(await tekst(server)));
  wynik("wersje: powrót do poprzedniej z numerem wersji", /Wróć do 2\.1\.289/i.test(await tekst(server.locator('[data-akcja="rollback"]'))), await tekst(server.locator('[data-akcja="rollback"]')));
  await dostepnosc(strona, "wersje 1366 px");
  await zrzut(strona, "danaco-config-wersje");
  await server.locator('[data-akcja="rollback"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 10000 });
  const opis = await tekst(potwierdzenie(strona));
  wynik("okno cofnięcia: opis i ryzyko w oknie confirm, bez pola do wpisywania", /Wrócić do poprzedniej wersji/.test(opis) && /Ryzyko/i.test(opis) && (await strona.locator("#okno-potwierdzenie").count()) === 0, opis.slice(0, 300));
  await potwierdz(strona);
  wynik("okno cofnięcia: wynik z komunikatem usługi w powiadomieniu", /Produkcja wróciła do wersji Code CLI 2\.1\.289/.test(await tekst(strona.locator("#powiadomienia"))), await tekst(strona.locator("#powiadomienia")));
  await nexus.locator('[data-akcja="pin"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 10000 });
  wynik("okno przypięcia: ryzyko niskie, bez słowa potwierdzającego", /niskie/i.test(await tekst(potwierdzenie(strona))));
  await potwierdz(strona);
  wynik("okno przypięcia: wynik", /2\.1\.299 jest na produkcji/.test(await tekst(strona.locator("#powiadomienia"))), await tekst(strona.locator("#powiadomienia")));
  const l = await licznik();
  const wykonania = l.config.wykonania.map((w) => w.akcja + ":" + w.serwer + ":");
  wynik("wersje: do usługi poszły obie akcje z właściwymi serwerami", wykonania.includes("wroc-wersje-code-cli:danaco-server:") && wykonania.some((w) => w.startsWith("przypnij-wersje-code-cli:danaco-nexus")), JSON.stringify(wykonania));
  wynik("wersje: przygotowanie przypięcia niesie numer wersji", l.config.przygotowania.some((x) => x.akcja === "przypnij-wersje-code-cli" && x.cel.wersja === "2.1.299"));
  wynik("wersje: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Zmiana konfiguracji ---------- */

async function scenariuszKonfiguracji(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/danaco-config/konfiguracja");
  await strona.locator('[data-table="config-konfiguracja-tabela"]').waitFor({ timeout: 15000 });
  const lista = await wiersze(strona, "config-konfiguracja-tabela").allInnerTexts();
  wynik("konfiguracja: lista miejsc z rejestru bez powtórzeń", lista.length === 3 && /diagnostic\/asystent/.test(lista.join(" ")) && /danaco-nexus, danaco-server/.test(lista.join(" ")), lista.join(" | ").slice(0, 300));
  await dtKlikAkcje(strona.locator(`[data-table="config-konfiguracja-tabela"] a[href="${adresMiejsca(ID, true)}"]`));
  await poleDostepne(strona, ID + "-model");
  wynik("formularz: pola z wartościami z miejsca (form)", (await strona.locator(pole(ID + "-model")).inputValue()) === "claude-opus-5-5" && (await strona.locator(pole(ID + "-limity.kroki")).inputValue()) === "40");
  wynik("formularz: lista modeli z katalogu opcji", (await strona.locator(pole(ID + "-model") + " option").allInnerTexts()).join(",") === "claude-opus-5-5,claude-opus-4-8,claude-sonnet-5-5,claude-haiku-5-5");
  wynik("formularz: pasek form-actions bez zmian — „Zastosuj” nieaktywne", (await strona.locator('[data-form-actions] [data-akcja="apply"]').getAttribute("aria-disabled")) === "true" && /Brak zmian/.test(await tekst(strona.locator("[data-form-actions]"))));
  wynik("formularz: pola tylko do odczytu opisane z powodem", /12 pól|pól/.test(await tekst(sekcja(strona, "config-edycja-tylko-odczyt"))));
  await strona.locator(pole(ID + "-limity.czas_s")).fill("5");
  await strona.locator(pole(ID + "-limity.czas_s")).blur();
  wynik("formularz: pole liczbowe poza zakresem pokazuje błąd pod polem (aria-invalid)", /10/.test(await tekst(strona.locator('[data-pole="limity.czas_s"] [role="alert"]'))) && (await strona.locator(pole(ID + "-limity.czas_s")).getAttribute("aria-invalid")) === "true");
  await strona.locator(pole(ID + "-limity.czas_s")).fill("900");
  await strona.locator(pole(ID + "-model")).selectOption("claude-sonnet-5-5");
  wynik("formularz: wysiłek ograniczony do dostępnych dla modelu", (await strona.locator(pole(ID + "-wysilek") + " option").allInnerTexts()).includes("high"));
  await strona.locator(pole(ID + "-uprawnienia.tryb")).selectOption("plan");
  await poleDostepne(strona, ID + "-tresc:styl");
  await strona.locator(pole(ID + "-tresc:styl")).fill("Krótko i rzeczowo.");
  wynik("formularz: licznik zmian w pasku", (await strona.locator("[data-form-actions] [data-zmiany]").getAttribute("data-zmiany")) === "3", await tekst(strona.locator("[data-form-actions]")));
  await sekcja(strona, "config-edycja-podglad").locator("[data-stan-zasobu=ready]").waitFor({ timeout: 15000 });
  const podglad = await tekst(strona.locator('[data-table="config-podglad-pola"]'));
  wynik("podgląd: zmiany pól z wartością przed i po (liczony sam)", /Model/.test(podglad) && /claude-opus-5-5/.test(podglad) && /claude-sonnet-5-5/.test(podglad) && /bypassPermissions/.test(podglad) && /plan/.test(podglad), podglad);
  const blokPodgladu = await tekst(sekcja(strona, "config-edycja-podglad"));
  wynik("podgląd: ryzyko średnie z powodem i różnice złożonych plików", /Ryzyko: srednie/.test(blokPodgladu) && /ustawienia\.json/.test(blokPodgladu) && /Treść: Styl/.test(blokPodgladu), blokPodgladu.slice(0, 400));
  wynik("podgląd: różnice w złożonych plikach na zielono i czerwono", (await strona.locator(".differences-wiersz-dodany").count()) >= 1 && (await strona.locator(".differences-wiersz-usuniety").count()) >= 1);
  const l1 = await licznik();
  const poslany = l1.config.podglady[l1.config.podglady.length - 1];
  wynik("podgląd: do usługi poszły tylko zmienione pola, treść, autor i znacznik wersji", poslany.miejsce === ID && Object.keys(poslany.pola).sort().join() === "model,uprawnienia.tryb" && poslany.tresc.styl === "Krótko i rzeczowo." && poslany.autor === "danaco_official" && /^[0-9a-f]{40}$/.test(poslany.baza), JSON.stringify(poslany));
  await zrzut(strona, "danaco-config-edycja-podglad");
  await strona.locator('[data-form-actions] [data-akcja="apply"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 10000 }).catch(async (blad) => {
    const stan = (await tekst(strona.locator("[data-form-actions]"))) + " | błędy pól: " + (await strona.locator("[data-pole] [role='alert']").allInnerTexts()).join(";") + " | błędy strony: " + JSON.stringify(bledy) + " | powiadomienia: " + (await tekst(strona.locator("#powiadomienia")))
      + " | podgląd: " + (await strona.locator('[data-section="config-edycja-podglad"] [data-stan-zasobu]').first().getAttribute("data-stan-zasobu"));
    await strona.locator('[data-form-actions] [data-akcja="apply"]').click();
    await pauza(2000);
    throw new Error("okno zapisu się nie otworzyło: " + stan + " | po drugim kliknięciu otwarte: " + (await potwierdzenie(strona).count()) + " | " + String(blad.message).split("\n")[0]);
  });
  const oknoZapisu = await tekst(potwierdzenie(strona));
  wynik("okno zapisu: jedno okno confirm z „było → będzie” i ryzykiem z podglądu usługi", /Zapisać zmianę konfiguracji miejsca\?/.test(oknoZapisu) && /claude-opus-5-5/.test(oknoZapisu) && /claude-sonnet-5-5/.test(oknoZapisu) && /Ryzyko/i.test(oknoZapisu), oknoZapisu.slice(0, 400));
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
  await strona.waitForFunction(() => /Wdrożyć konfigurację/.test((document.querySelector("#okno-potwierdzenia[open]") || {}).innerText || ""), null, { timeout: 15000 });
  const oknoWdrozenia = await tekst(potwierdzenie(strona));
  wynik("okno wdrożenia: po zapisie od razu pytanie o wdrożenie na drugim serwerze (danaco-server)", /danaco-server/.test(oknoWdrozenia) && /Wdrożyć konfigurację na tym serwerze/.test(oknoWdrozenia), oknoWdrozenia.slice(0, 300));
  await potwierdz(strona);
  const l2 = await licznik();
  wynik("zapis i wdrożenie: dwie akcje z właściwymi celami", JSON.stringify(l2.config.wykonania.map((w) => w.akcja + "@" + w.serwer)) === JSON.stringify(["zapisz-konfiguracje-miejsca@danaco-nexus", "wdroz-konfiguracje-miejsca@danaco-server"]), JSON.stringify(l2.config.wykonania));
  wynik("po zapisie formularz jest odświeżony (bez wpisanych zmian)", /Brak zmian/.test(await tekst(strona.locator("[data-form-actions]"))) && (await strona.locator(pole(ID + "-model")).inputValue()) === "claude-opus-5-5");
  await dostepnosc(strona, "formularz konfiguracji 1366 px");
  await zrzut(strona, "danaco-config-edycja");
  wynik("konfiguracja: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKonfliktuPodgladu(przegladarka) {
  await ustaw({ config_podglad: "blad" });
  const { kontekst, strona } = await otworz(przegladarka, adresMiejsca(ID, true));
  await poleDostepne(strona, ID + "-pamiec.dni");
  await strona.locator(pole(ID + "-pamiec.dni")).fill("31");
  await sekcja(strona, "config-edycja-podglad").locator('[data-stan-zasobu="error"]').waitFor({ timeout: 15000 });
  wynik("konflikt wersji: komunikat usługi w podglądzie (stan error z zasobu)", /zmieniła się od chwili odczytu/.test(await tekst(sekcja(strona, "config-edycja-podglad"))));
  await strona.locator('[data-form-actions] [data-akcja="apply"]').click();
  await potwierdzenie(strona).waitFor({ timeout: 10000 });
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
  await strona.locator('#okno-potwierdzenia [data-confirm="error"]').waitFor({ timeout: 10000 });
  wynik("konflikt wersji: „Zastosuj” zostaje w oknie z błędem i prośbą o ponowienie", /zmieniła się od chwili odczytu/.test(await tekst(potwierdzenie(strona))));
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm-cancel"]').click();
  await strona.locator('[data-form-actions] [data-akcja="restore"]').click();
  wynik("konflikt wersji: „Przywróć wartości” cofa formularz do odczytu", (await strona.locator(pole(ID + "-pamiec.dni")).inputValue()) === "30");
  await kontekst.close();
  await ustaw({ config_wykonaj: "blad" });
  const drugi = await otworz(przegladarka, adresMiejsca(ID, true));
  const s2 = drugi.strona;
  await poleDostepne(s2, ID + "-pamiec.dni");
  await s2.locator(pole(ID + "-pamiec.dni")).fill("31");
  await sekcja(s2, "config-edycja-podglad").locator("[data-stan-zasobu=ready]").waitFor({ timeout: 15000 });
  await s2.locator('[data-form-actions] [data-akcja="apply"]').click();
  await potwierdzenie(s2).waitFor({ timeout: 10000 });
  await s2.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
  await s2.locator('#okno-potwierdzenia [data-confirm="error"]').waitFor({ timeout: 10000 });
  wynik("zapis nieudany: okno pokazuje powód z usługi, nie zamyka się i nie obiecuje wdrożenia", /nie przeszła próby Code CLI/.test(await tekst(potwierdzenie(s2))) && (await s2.locator("#okno-potwierdzenia [data-akcja=confirm]").count()) === 1, await tekst(potwierdzenie(s2)));
  await drugi.kontekst.close();
}

/* ---------- Strona miejsca i historia zmian ---------- */

async function scenariuszMiejscaIHistorii(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, adresMiejsca(KANCELARIA));
  await rozwinSekcje(strona, "config-miejsce-zgodnosc-danaco-server", "config-miejsce-pola");
  await strona.locator('[data-table="config-zgodnosc-danaco-server"]').waitFor({ timeout: 15000 });
  const elementy = (await wiersze(strona, "config-zgodnosc-danaco-server").allInnerTexts()).map((e) => e.trim());
  wynik("miejsce: piętnaście elementów profilu z wynikiem i powodem (data-table)", elementy.length === 15 && elementy.some((e) => /Niezgodny/.test(e)) && elementy.some((e) => /Zgodny/.test(e)), "elementów: " + elementy.length);
  const powodModelu = elementy.find((e) => /^Model/.test(e)) || "";
  wynik("miejsce: powód niezgodności modelu", /claude-sonnet-5-5/.test(powodModelu) && /claude-haiku-5-5/.test(powodModelu), powodModelu);
  wynik("miejsce: nagłówek z nazwą, okruszki i akcja zmiany", (await strona.locator("h1").innerText()) === "Asystent klienta e-kancelarii" && (await strona.locator(`a[href="${adresMiejsca(KANCELARIA, true)}"]`).count()) >= 1);
  wynik("miejsce: konto i miejsce jako karty (page-tabs)", (await strona.locator('[data-config="konta"] [data-karta]').count()) >= 2);
  const pola = await tekst(sekcja(strona, "config-miejsce-pola"));
  wynik("miejsce: pola z etykietami z katalogu opcji (fact-list)", /Model\s+claude-haiku-5-5/.test(pola) && /Konto systemowe\s+agent/.test(pola), pola.slice(0, 200));
  wynik("miejsce: sekcje treści z liczbą znaków", /Instrukcja.*Wypełniona, 39 znaków/.test(await tekst(sekcja(strona, "config-miejsce-tresc"))));
  await dostepnosc(strona, "miejsce 1366 px");
  await zrzut(strona, "danaco-config-miejsce");
  await kontekst.close();

  const druga = await otworz(przegladarka, adresMiejsca(DANE.stale.obsluga));
  const s = druga.strona;
  await s.locator('[data-table="config-miejsce-zmiany-tabela"] .data-table-row').first().waitFor({ timeout: 15000 });
  const pierwsza = wiersze(s, "config-miejsce-zmiany-tabela").first();
  wynik("historia miejsca: wpis właściciela z autorem i liczbą plików", /Właściciel/.test(await tekst(pierwsza)) && /1 plik/.test(await tekst(pierwsza)));
  await pierwsza.locator('[data-akcja="table-toggle"]').click();
  await s.locator(".differences-wiersz-dodany").first().waitFor({ timeout: 10000 });
  wynik("historia miejsca: różnice zatwierdzenia w wierszu rozwijanym, na zielono i czerwono ze znakami", (await s.locator(".differences-wiersz-usuniety .differences-znak").first().innerText()) === "−" && (await s.locator(".differences-wiersz-dodany .differences-znak").first().innerText()) === "+" && (await s.locator(".differences-wiersz-dodany .tylko-czytnik").first().innerText()).includes("dodany wiersz"));
  await dtKlikAkcje(pierwsza.locator('[data-akcja="table-action"]'));
  await potwierdzenie(s).waitFor({ timeout: 10000 });
  wynik("okno cofnięcia zmiany: miejsce i temat zmiany", /nexus\/obsluga-zapytan/.test(await tekst(potwierdzenie(s))) && /Cofana zmiana/.test(await tekst(potwierdzenie(s))));
  await potwierdz(s);
  wynik("okno cofnięcia zmiany: wynik z komunikatem usługi", /Cofnięto zmianę/.test(await tekst(s.locator("#powiadomienia"))), await tekst(s.locator("#powiadomienia")));
  await druga.kontekst.close();

  const trzecia = await otworz(przegladarka, "#/danaco-config/historia");
  const h = trzecia.strona;
  await h.locator('[data-table="config-zmiany-tabela"] .data-table-row').first().waitFor({ timeout: 15000 });
  const wpisy = await wiersze(h, "config-zmiany-tabela").allInnerTexts();
  wynik("historia: wszystkie zmiany z autorem (agent, właściciel, poza panelem)", wpisy.length === DANE.historia.zmiany.length && /Agent/.test(wpisy[0]) && /Właściciel/.test(wpisy[1]) && /Poza panelem/.test(wpisy[2]), wpisy.map((w) => w.slice(0, 60)).join(" | "));
  wynik("historia: filtr autora (filter-list) zostawia jeden wpis", await (async () => { await chip(h, "config-zmiany", "autor.Agent").click(); const n = await wiersze(h, "config-zmiany-tabela").count(); await chip(h, "config-zmiany", "autor.Agent").click(); return n === 1; })());
  wynik("historia: zatwierdzenie spoza panelu bez cofania (przycisk nieaktywny)", (await wiersze(h, "config-zmiany-tabela").nth(2).locator('[data-akcja="revert"]').getAttribute("aria-disabled")) === "true");
  await wiersze(h, "config-zmiany-tabela").nth(2).locator(".action-menu-toggle").click();
  await wiersze(h, "config-zmiany-tabela").nth(2).locator('[data-akcja="revert"]').click({ force: true });
  wynik("historia: powód blokady cofnięcia pokazany użytkownikowi", /więcej niż jednego miejsca/.test(await tekst(h.locator("#powiadomienia"))), await tekst(h.locator("#powiadomienia")));
  await h.locator('[data-akcja="publish"]').click();
  await potwierdzenie(h).waitFor({ timeout: 10000 });
  await potwierdz(h);
  wynik("historia: wypchnięcie zaległych zatwierdzeń przez okno potwierdzenia", /Wypchnięto konfigurację do repozytorium zdalnego/.test(await tekst(h.locator("#powiadomienia"))));
  await dostepnosc(h, "historia zmian 1366 px");
  await zrzut(h, "danaco-config-historia");
  const l = await licznik();
  wynik("historia: poszły odczyty miejsca i historii oraz dwie akcje", l.config.odczyty.some((o) => o.nazwa === "historia") && l.config.wykonania.map((w) => w.akcja).join() === "cofnij-zmiane-konfiguracji,opublikuj-konfiguracje", JSON.stringify(l.config.wykonania.map((w) => w.akcja)));
  wynik("miejsce i historia: brak błędów skryptu", trzecia.bledy.length === 0 && druga.bledy.length === 0 && bledy.length === 0, JSON.stringify([bledy, druga.bledy, trzecia.bledy]));
  await trzecia.kontekst.close();
}

/* ---------- Stany i telefon ---------- */

async function scenariuszStanow(przegladarka) {
  await ustaw({ config_raport: "blad" });
  const { kontekst, strona } = await otworz(przegladarka, "#/danaco-config");
  await strona.locator('[data-stan-zasobu="error"] [data-akcja="retry"]').waitFor({ timeout: 15000 });
  wynik("raport niedostępny: komunikat usługi (Resource) i ponowienie", /nie odpowiedział na czas/.test(await tekst(strona.locator("#widok"))));
  await ustaw();
  await strona.locator('[data-akcja="retry"]').click();
  await strona.locator('[data-table="config-uruchomienia-tabela"]').waitFor({ timeout: 15000 });
  wynik("raport niedostępny: ponowienie przywraca widok", true);
  await kontekst.close();
  await ustaw({ config_raport: "pusty" });
  const pusty = await otworz(przegladarka, "#/danaco-config/raport");
  await pusty.strona.locator('[data-table="config-raport-tabela"], [data-filter-list="config-raport"]').first().waitFor({ timeout: 15000 });
  wynik("raport pusty: komunikat zamiast tabeli", /Rejestr miejsc jest pusty/.test(await tekst(pusty.strona.locator("#widok"))));
  await pusty.kontekst.close();
  await ustaw();
  const brakMiejsca = await otworz(przegladarka, "#/danaco-config/miejsce/nie-ma%2Ftakiego");
  await brakMiejsca.strona.locator('[data-akcja="retry"]').waitFor({ timeout: 15000 });
  wynik("nieznane miejsce: komunikat usługi i ponowienie", /nie istnieje w rejestrze/.test(await tekst(brakMiejsca.strona.locator("#widok"))));
  await brakMiejsca.kontekst.close();
  await ustaw({ config_katalog: "blad" });
  const odczytyKatalogu = async () => ((await licznik()).config || { odczyty: [] }).odczyty.filter((o) => o.nazwa === "katalog").length;
  const przedKatalogiem = await odczytyKatalogu();
  const bezKatalogu = await otworz(przegladarka, adresMiejsca(ID));
  await bezKatalogu.strona.locator('[data-akcja="retry"]').waitFor({ timeout: 15000 });
  await pauza(2500);
  wynik("katalog opcji niedostępny: strona miejsca pokazuje błąd z ponowieniem i pyta o katalog jeden raz", /chwilowo niedostępny/.test(await tekst(bezKatalogu.strona.locator("#widok"))) && (await odczytyKatalogu()) === przedKatalogiem + 1, String((await odczytyKatalogu()) - przedKatalogiem));
  await bezKatalogu.strona.locator("a", { hasText: "Zmień konfigurację" }).first().click();
  await bezKatalogu.strona.locator('[data-akcja="retry"]').waitFor({ timeout: 15000 });
  await pauza(2500);
  wynik("katalog opcji niedostępny: formularz zmiany pokazuje błąd i nie ponawia odczytu sam", /chwilowo niedostępny/.test(await tekst(bezKatalogu.strona.locator("#widok"))) && (await odczytyKatalogu()) === przedKatalogiem + 1);
  await ustaw();
  const poUstawieniu = await odczytyKatalogu();
  await bezKatalogu.strona.locator('[data-akcja="retry"]').click();
  await poleDostepne(bezKatalogu.strona, ID + "-model");
  wynik("katalog opcji niedostępny: ponowienie przyciskiem przywraca formularz jednym odczytem katalogu", (await odczytyKatalogu()) === poUstawieniu + 1);
  await bezKatalogu.kontekst.close();
  await ustaw({ config_poza_lista: true });
  const pozaListy = await otworz(przegladarka, adresMiejsca(ID, true));
  const staryMcp = pozaListy.strona.locator('[data-pole^="narzedzia_mcp::"] input[type=checkbox]', { has: pozaListy.strona.locator("xpath=.") }).first();
  await pozaListy.strona.locator("[data-form]").waitFor({ timeout: 15000 });
  await pozaListy.strona.evaluate(() => { for (const d of document.querySelectorAll("details.form-advanced")) d.open = true; });
  const przelacznikSpoza = pozaListy.strona.locator('[data-pole]', { hasText: "stare-narzedzie (spoza listy opcji)" }).locator("input");
  const licznikZmian = () => pozaListy.strona.locator("[data-form-actions] [data-zmiany]").getAttribute("data-zmiany");
  wynik("pole wyboru: zapisana wartość spoza listy opcji jest widoczna i zaznaczona, bez zmian w formularzu", (await przelacznikSpoza.isChecked()) && (await licznikZmian()) === "0");
  await przelacznikSpoza.click();
  wynik("pole wyboru: odznaczenie wartości spoza listy jest zmianą i da się ją cofnąć", (await licznikZmian()) === "1" && !(await przelacznikSpoza.isChecked()));
  await przelacznikSpoza.click();
  wynik("pole wyboru: ponowne zaznaczenie przywraca stan z odczytu", (await licznikZmian()) === "0");
  void staryMcp;
  await pozaListy.kontekst.close();
  await ustaw();
  const zlyAdres = await otworz(przegladarka, "#/danaco-config/nie-ma");
  wynik("zły adres zakładki: strona „Nie ma takiej strony”", /Nie ma takiej strony/.test(await tekst(zlyAdres.strona.locator("#widok"))));
  await zlyAdres.kontekst.close();
}

// Karta Hooki: zainstalowane hooki polityki i miejsca, wywołania z 24 h, pusty stan własnych reguł i szablon w trybie „Tylko dziennik”.
const ZDARZENIA_HOOKOW = { PreToolUse: "Przed narzędziem", SessionStart: "Start sesji", CwdChanged: "Zmiana katalogu" };
function hookProbny(zdarzenie, matcher, polecenie, limit, zrodlo, opis, pominiety) {
  return { zdarzenie, zdarzenie_opis: ZDARZENIA_HOOKOW[zdarzenie], matcher, polecenie, program: polecenie.split(" ")[0].split("/").pop(), limit_s: limit, zrodlo, opis, pominiety: pominiety || null };
}
const POLITYKA_PROBNA = [
  hookProbny("PreToolUse", "*", "/usr/local/sbin/danaco-guard-hook narzedzie", 15, "polityka", "Straż serwera: odrzuca polecenia niezgodne z zasadami."),
  hookProbny("SessionStart", "", "/usr/local/sbin/danaco-language-hook", 10, "polityka", "Język: przypomina o pracy po polsku."),
];
const HOOKI_ZAINSTALOWANE = {
  ok: true, serwer: "danaco-server", zdarzenia: ZDARZENIA_HOOKOW,
  serwery: {
    "danaco-server": { polityka: POLITYKA_PROBNA, blad_polityki: null, miejsca: [{ id: "official/admin-terminal", z_polityki: true, pomijane: ["danaco-language-hook"], hooki: [
      { ...POLITYKA_PROBNA[0] }, { ...POLITYKA_PROBNA[1], pominiety: "pelny" },
      hookProbny("CwdChanged", "", "/usr/local/sbin/danaco-directory-hook", 5, "miejsce", "Katalog roboczy: pilnuje zmiany katalogu sesji.")] }] },
    "danaco-nexus": { polityka: [POLITYKA_PROBNA[0]], blad_polityki: null, miejsca: [] },
  },
  statystyki: {
    "danaco-server": { serwer: "danaco-server", pliki: 12, czesciowe: false, grupy: [
      { program: "danaco-guard-hook", zdarzenie: "PreToolUse", wywolania: 40, ok: 37, blokady: 3, bledy: 0, czas_ms_sredni: 18, czas_ms_maks: 70 },
      { program: "danaco-language-hook", zdarzenie: "SessionStart", wywolania: 9, ok: 8, blokady: 0, bledy: 1, czas_ms_sredni: 12, czas_ms_maks: 30 }] },
    "danaco-nexus": { blad: "Serwer nie odpowiada." },
  },
};
const HOOKI_REGULY = {
  ok: true, sciezka: "danaco-server-config/hooks/work-mode/hook-rules.json", baza: "b1", dokument: { format: 1, rules: [] }, schemat: {}, stan: {},
  zdarzenia: [{ nazwa: "PreToolUse", blokuje: true, zarejestrowane: true, limit_s: 15, akcje: ["block", "allow", "ask", "add_context", "run", "notify", "log"] },
    { nazwa: "SessionStart", blokuje: false, zarejestrowane: true, limit_s: 10, akcje: ["add_context", "run", "notify", "log"] }],
  akcje: [["block", "Zablokuj"], ["allow", "Zezwól"], ["ask", "Zapytaj"], ["add_context", "Dodaj kontekst"], ["run", "Uruchom"], ["notify", "Powiadom"], ["log", "Zapisz w dzienniku"]].map(([id, etykieta]) => ({ id, etykieta })),
  stale: [{ id: "kosz", nazwa: "Kasowanie tylko przez kosz" }], nieblokowalne: [], zmienne: ["tool", "command"], engine: { dostepny: true, powod: null }, serwer: "danaco-server", ryzyko: {}, potrzeby: null,
};
async function trasyHookow(kontekst) {
  await kontekst.route(/\/api\/danaco-config\/hooki\/zainstalowane(\?|$)/, (t) => t.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(HOOKI_ZAINSTALOWANE) }));
  await kontekst.route(/\/api\/danaco-config\/hooki\/scope(\?|$)/, (t) => t.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, miejsca: [], serwery: { "danaco-server": 39, "danaco-nexus": 30 } }) }));
  await kontekst.route(/\/api\/danaco-config\/hooki\/journal(\?|$)/, (t) => t.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, wpisy: [] }) }));
  await kontekst.route(/\/api\/danaco-config\/hooki(\?|$)/, (t) => t.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(HOOKI_REGULY) }));
}

async function scenariuszHookow(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/danaco-config/hooki", { przedWejsciem: trasyHookow });
  await strona.getByText("Zainstalowane hooki").first().waitFor({ timeout: 20000 });
  await strona.getByText("Nie ma jeszcze własnych reguł").waitFor({ timeout: 20000 });
  const widok = await tekst(strona.locator("#widok"));
  wynik("hooki: polityka serwera z poleceniem, limitem i opisem po polsku",
    /danaco-guard-hook narzedzie/.test(widok) && /15 s/.test(widok) && /Straż serwera/.test(widok) && /Przed narzędziem/.test(widok), widok.slice(0, 400));
  wynik("hooki: wywołania z 24 h z blokadami i błędami", /Wywołania w 24 h/.test(widok) && /40/.test(widok) && /18 ms/.test(widok));
  await strona.locator("select").filter({ hasText: "official/admin-terminal" }).selectOption("official/admin-terminal");
  await pauza(300);
  const miejsce = await tekst(strona.locator("#widok"));
  wynik("hooki: miejsce pokazuje hook pominięty i hook dodatkowy miejsca", /Pominięty/i.test(miejsce) && /danaco-directory-hook/.test(miejsce) && /Zmień w edytorze miejsca/i.test(miejsce), miejsce.slice(0, 1500));
  await strona.getByRole("button", { name: "danaco-nexus", exact: true }).click();
  await pauza(300);
  wynik("hooki: drugi serwer z komunikatem o niedostępnych wywołaniach", /Serwer nie odpowiada/.test(await tekst(strona.locator("#widok"))));
  wynik("hooki: stan pusty własnych reguł z „Dodaj regułę” i szablonami", await strona.getByRole("button", { name: "Dodaj regułę" }).count() === 1 && await strona.locator('[data-akcja="hooks-szablon"]').count() >= 5);
  await zrzut(strona, "hooki-zainstalowane");
  await strona.locator('[data-akcja="hooks-szablon"]', { hasText: "Wymuszony push w git" }).click();
  await pauza(400);
  const formularz = await tekst(strona.locator("#widok"));
  wynik("hooki: szablon wypełnia formularz w trybie „Tylko dziennik” z niezapisanymi zmianami",
    /Tylko dziennik/.test(formularz) && await strona.locator("#config-hooks-niezapisane").isVisible() && /git push --force/.test(formularz), formularz.slice(-600));
  await dostepnosc(strona, "karta hooki");
  // Historia reguł: przejście do karty „Instrukcje i polityka” › Historia z filtrem „Reguły hooków”, różnice zapisu i cofnięcie przez okno.
  await kontekst.route(/\/api\/danaco-config\/historia-zasobow(\?|$)/, (t) => t.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, zmiany: [
    { commit: "a1b2c3d", pelny: "a1b2c3d".padEnd(40, "0"), temat: "Panel: reguły hooków — git-push-force", czas: "2026-10-14T18:00:00Z", autor: "danaco_official", zakres: "hook-rules/hooki", pliki: ["danaco-server-config/hooks/work-mode/hook-rules.json"], mozna_cofnac: true },
    { commit: "b2c3d4e", pelny: "b2c3d4e".padEnd(40, "0"), temat: "Panel: narzędzia MCP — danaco-lex/agent", czas: "2026-10-14T17:00:00Z", autor: "danaco_official", zakres: "mcp/danaco-lex/agent", pliki: ["danaco-mcp-config/serwery.tsv"], mozna_cofnac: true },
  ] }) }));
  await kontekst.route(/\/api\/danaco-config\/zmiana-zasobu(\?|$)/, (t) => t.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true, roznice: "--- a/hook-rules.json\n+++ b/hook-rules.json\n+  \"id\": \"git-push-force\"\n", przyciete: false }) }));
  await strona.getByRole("button", { name: "Historia i cofanie" }).click();
  await strona.getByText("Panel: reguły hooków — git-push-force").waitFor({ timeout: 15000 });
  const historia = await tekst(strona.locator("#widok"));
  wynik("hooki: „Historia i cofanie” otwiera historię z filtrem „Reguły hooków” w adresie", (await chip(strona, "config-historia-zasobow", "rodzaj.hook-rules").getAttribute("aria-pressed")) === "true"
    && !/narzędzia MCP — danaco-lex/.test(historia), historia.slice(0, 400));
  await wiersze(strona, "config-historia-zasobow-tabela").first().locator('[data-akcja="table-toggle"]').click();
  await strona.locator('[data-roznice="zapis"]').waitFor({ timeout: 8000 });
  wynik("hooki: historia pokazuje różnice zapisu w wierszu rozwijanym i przycisk cofnięcia", /git-push-force/.test(await tekst(strona.locator('[data-roznice="zapis"]'))) && (await strona.locator('[data-table="config-historia-zasobow-tabela"] [data-akcja="table-action"]', { hasText: "Cofnij" }).count()) === 1);
  await strona.locator('[data-filter-list="config-historia-zasobow"] [data-akcja="list-clear"]').first().click();
  wynik("historia: wyczyszczenie filtra pokazuje zmiany wszystkich rodzajów", /narzędzia MCP — danaco-lex/.test(await tekst(strona.locator("#widok"))));
  await dostepnosc(strona, "historia zmian z filtrem");
  wynik("hooki: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszTelefonu(przegladarka) {
  await ustaw();
  for (const trasa of ["#/danaco-config", "#/danaco-config/alarmy", "#/danaco-config/raport", "#/danaco-config/wersje", "#/danaco-config/konfiguracja", "#/danaco-config/historia", adresMiejsca(KANCELARIA), adresMiejsca(ID, true)]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, trasa, { szerokosc: 400, wysokosc: 800 });
    await strona.locator("h1").waitFor({ timeout: 15000 });
    await strona.waitForFunction(() => !document.querySelector("#widok .loading, #widok [data-stan-zasobu=loading]"), null, { timeout: 15000 });
    await pauza(300);
    wynik("telefon 400 px " + trasa + ": bez poziomego przewijania", await bezNadmiaru(strona));
    wynik("telefon 400 px " + trasa + ": brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    if (trasa === "#/danaco-config") {
      await dostepnosc(strona, "uruchomienia 400 px");
      await zrzut(strona, "danaco-config-telefon");
    }
    await kontekst.close();
  }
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
    const wszystkie = { scenariuszUruchomien, scenariuszAlarmowIRaportu, scenariuszBramyApi, scenariuszBramyApiTelefon, scenariuszWersji, scenariuszKonfiguracji, scenariuszKonfliktuPodgladu, scenariuszMiejscaIHistorii, scenariuszStanow, scenariuszHookow, scenariuszTelefonu };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await P.stub("/_stan", JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8")));
      const poczatek = performance.now();
      try {
        await scenariusz(przegladarka);
      } catch (blad) {
        wynik(nazwa + ": scenariusz przerwany wyjątkiem", false, String(blad.stack).split("\n").slice(0, 6).join(" / "));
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
