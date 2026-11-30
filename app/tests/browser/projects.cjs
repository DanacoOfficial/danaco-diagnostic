// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze stron „Projekty” i „Repozytoria” w prawdziwej przeglądarce na serwerze próbnym API z mockiem `projects_mock.cjs` (odpowiedzi z prawdziwego kodu backendu):
// pakiet na żądanie, temat w nawigacji, lista projektów (kolumny, kandydat, adres, usługi, sesje, filtry, szukanie, sortowanie w adresie, odtworzenie stanu z adresu),
// szczegóły projektu (karty w adresie, „Podgląd” z linkami do wbudowanej przeglądarki, kandydaci, rejestr wydań, usługi, sesje, README, ten sam projekt na dwóch serwerach),
// lista repozytoriów (stan klonów, rozjazd, zmiany, CI, PR, linki do Git, Edytora i Eksploratora, filtry), szczegóły repozytorium (klony, PR, CI), błędy (GitHub, serwer,
// 500, pusto), telefon 400 px i axe-core. Uruchomienie: node projects.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { pomoce } = require("./config-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, licznik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
const widok = (strona) => strona.locator("#widok");
const tabela = (klucz) => '[data-table="' + klucz + '"]';
const wiersze = (strona, klucz) => strona.locator(tabela(klucz) + " tbody tr.data-table-row");
const wiersz = (strona, klucz, id) => strona.locator(tabela(klucz) + ' tr.data-table-row[data-row="' + id + '"]');
const chip = (strona, lista, wartosc) => strona.locator('[data-filter-list="' + lista + '"] [data-filter="' + wartosc + '"]');
const wyczysc = (strona, lista) => strona.locator('[data-filter-list="' + lista + '"] [data-akcja="list-clear"]').first();
const sortuj = (strona, klucz, kolumna) => strona.locator(tabela(klucz) + ' [data-akcja="table-sort"][data-kolumna="' + kolumna + '"]');
const adres = (strona) => decodeURIComponent(strona.url().split("#")[1] || "");
const sekcja = (klucz) => '[data-section="' + klucz + '"]';

async function otworzListe(przegladarka, trasa, klucz, opcje) {
  const o = await otworz(przegladarka, trasa, opcje);
  await o.strona.locator(tabela(klucz)).waitFor({ timeout: 15000 });
  await o.strona.waitForFunction(() => !document.querySelector('#widok [data-stan-zasobu="loading"]'), null, { timeout: 15000 });
  return o;
}

async function otworzSzczegoly(przegladarka, trasa, opcje) {
  const o = await otworz(przegladarka, trasa, opcje);
  await o.strona.locator(".page-tabs").waitFor({ timeout: 15000 });
  await o.strona.waitForFunction(() => !document.querySelector('#widok [data-stan-zasobu="loading"]'), null, { timeout: 15000 });
  return o;
}

const liczbaWierszy = (strona, klucz, n) => strona.waitForFunction(([k, oczekiwana]) => document.querySelectorAll('[data-table="' + k + '"] tbody tr.data-table-row').length === oczekiwana, [klucz, n], { timeout: 5000 });

/* ---------- Lista projektów ---------- */
async function scenariuszListyProjektow(przegladarka) {
  await ustaw({ projekty: "ok" });
  const { kontekst, strona, bledy } = await otworzListe(przegladarka, "#/projekty", "projects-tabela");
  wynik("projekty: tytuł strony i nagłówek", (await strona.locator("h1").textContent()).trim() === "Projekty" && (await strona.title()).includes("Projekty"), await strona.title());
  wynik("projekty: nadtytuł to nazwa zakładki „Agenci”", (await strona.locator(".k-kicker").first().textContent()).trim().toLowerCase() === "agenci");
  await strona.locator("#przycisk-panelu").click();
  const pozycja = strona.locator('#panel-nawigacji a[href="#/projekty"]').first();
  await pozycja.waitFor({ timeout: 5000 });
  wynik("nawigacja: „Projekty” w temacie Agenci panelu, oznaczona jako bieżąca", (await pozycja.getAttribute("aria-current")) === "page"
    && (await strona.locator('.navigation-panel-temat[data-temat="agents"] a[href="#/projekty"]').count()) === 1);
  wynik("nawigacja: „Repozytoria” obok „Projektów”", (await strona.locator('.navigation-panel-temat[data-temat="agents"] a[href="#/repozytoria"]').count()) === 1);
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "hidden", timeout: 5000 });
  wynik("projekty: wszystkie projekty obu serwerów w tabeli", (await wiersze(strona, "projects-tabela").count()) === 6, String(await wiersze(strona, "projects-tabela").count()));
  wynik("projekty: filter-list z licznikiem „6 z 6”", (await strona.locator('[data-filter-list="projects-lista"] [data-licznik]').getAttribute("data-licznik")) === "6/6");
  const app = await tekst(wiersz(strona, "projects-tabela", "danaco-server:danaco-app"));
  wynik("projekty: wersja produkcji, kandydat gotowy, adres i usługi", /2222bbbb/.test(app) && /Gotowy/.test(app) && /3333cccc/.test(app) && /app\.probna\.example/.test(app) && /1 z 2/.test(app), app);
  const diag = await tekst(wiersz(strona, "projects-tabela", "danaco-server:danaco-diag"));
  wynik("projekty: program diagnostyczny — wersja z rejestru i kandydat nieudany", /33333333/.test(diag) && /Nieudany/.test(diag) && /9d8c7b6a5/.test(diag) && /diag\.probna\.example/.test(diag), diag);
  const dane = await tekst(wiersz(strona, "projects-tabela", "danaco-server:danaco-data"));
  wynik("projekty: projekt tylko z danymi bez wydania i adresu", /brak wydania/.test(dane), dane);
  const multi = await tekst(wiersz(strona, "projects-tabela", "danaco-server:danaco-multi"));
  wynik("projekty: projekt z programami pokazuje wersje programów", /services bbbb2222/.test(multi) && /website aaaa1111/.test(multi), multi);
  wynik("projekty: sesje projektu z liczbą aktywnych", /2/.test(app) && /1 aktywnych/.test(app), app);
  wynik("projekty: link do repozytorium w wierszu", (await strona.locator(tabela("projects-tabela") + ' a[data-akcja="repository-open"][href="#/repozytoria/danaco-app"]').count()) === 2);
  const liczby = await tekst(strona.locator(".statistics"));
  wynik("projekty: liczby (projekty, z kandydatem, usługi, sesje)", /6\s*Projekty/i.test(liczby) && /3\s*Z kandydatem/i.test(liczby) && /2\s*Usługi nie działają/i.test(liczby) && /2\s*Aktywne sesje/i.test(liczby), liczby);
  const naglowki = (await strona.locator(tabela("projects-tabela") + " thead th").allInnerTexts()).filter(Boolean);
  wynik("projekty: nagłówki kolumn po polsku do trzech słów", naglowki.every((n) => n.split(/\s+/).length <= 3) && naglowki.map((n) => n.toLowerCase()).includes("produkcja") && naglowki.map((n) => n.toLowerCase()).includes("kandydat"), naglowki.join("|"));
  const duplikaty = await strona.locator(tabela("projects-tabela") + ' a[data-akcja="project-open"][href*="serwer="]').evaluateAll((a) => a.map((x) => x.getAttribute("href")));
  wynik("projekty: ta sama nazwa na dwóch serwerach dostaje ?serwer= w adresie", duplikaty.length === 2 && duplikaty.every((h) => /^#\/projekty\/danaco-app\?serwer=danaco-(server|nexus)$/.test(h)), duplikaty.join(","));
  await wiersz(strona, "projects-tabela", "danaco-server:danaco-app").locator('[data-akcja="table-toggle"]').click();
  await strona.locator(tabela("projects-tabela") + " .data-table-detail").waitFor({ timeout: 5000 });
  wynik("projekty: wiersz rozwijany (?row=) pokazuje katalog, adres i usługi projektu", /Katalog projektu/.test(await tekst(strona.locator(".data-table-detail"))) && /[?&]row=danaco-server:danaco-app/.test(adres(strona)), adres(strona));
  await wiersz(strona, "projects-tabela", "danaco-server:danaco-app").locator('[data-akcja="table-toggle"]').click();
  wynik("projekty: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  const zapytania = (await licznik()).projekty.requests;
  wynik("projekty: jeden odczyt listy", zapytania.filter((z) => z === "GET /api/projects").length === 1, zapytania.join(", "));
  await dostepnosc(strona, "projekty lista 1366 px");
  await zrzut(strona, "projekty-lista");
  wynik("projekty: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Filtry, szukanie i sortowanie w adresie ---------- */
async function scenariuszFiltrowProjektow(przegladarka) {
  await ustaw({ projekty: "ok" });
  const { kontekst, strona, bledy } = await otworzListe(przegladarka, "#/projekty", "projects-tabela");
  const szukaj = strona.locator('[data-akcja="list-search"]');
  await szukaj.fill("diag");
  await liczbaWierszy(strona, "projects-tabela", 1);
  wynik("filtr: szukanie zawęża listę, a tekst jest w adresie (?q=)", /[?&]q=diag/.test(adres(strona)) && /danaco-diag/.test(await tekst(wiersze(strona, "projects-tabela").first())), adres(strona));
  wynik("filtr: „Wyczyść” widoczne przy aktywnym szukaniu", (await wyczysc(strona, "projects-lista").count()) === 1);
  await wyczysc(strona, "projects-lista").click();
  await liczbaWierszy(strona, "projects-tabela", 6);
  wynik("filtr: „Wyczyść” przywraca listę i usuwa parametr z adresu", !/q=/.test(adres(strona)) && !/f=/.test(adres(strona)), adres(strona));
  await chip(strona, "projects-lista", "kandydat.tak").click();
  await liczbaWierszy(strona, "projects-tabela", 3);
  wynik("filtr: „Z kandydatem” zostawia trzy projekty z kandydatem i zapisuje stan w adresie", /[?&]f=kandydat\.tak/.test(adres(strona)) && /danaco-app/.test(await tekst(wiersze(strona, "projects-tabela").first())), adres(strona));
  await chip(strona, "projects-lista", "kandydat.tak").click();
  await chip(strona, "projects-lista", "serwer.danaco-nexus").click();
  await liczbaWierszy(strona, "projects-tabela", 2);
  wynik("filtr: serwer danaco-nexus pokazuje jego dwa projekty", /f=serwer\.danaco-nexus/.test(adres(strona)));
  await chip(strona, "projects-lista", "wydania.tak").click();
  await liczbaWierszy(strona, "projects-tabela", 1);
  wynik("filtr: dwa filtry naraz (serwer i „Bez wydań”)", /danaco-embed/.test(await tekst(wiersze(strona, "projects-tabela").first())) && /wydania\.tak/.test(adres(strona)) && /serwer\.danaco-nexus/.test(adres(strona)), adres(strona));
  await chip(strona, "projects-lista", "uslugi.tak").click();
  await strona.waitForFunction(() => /Nic nie pasuje do filtrów/.test(document.querySelector('[data-filter-list="projects-lista"]').textContent), null, { timeout: 5000 });
  wynik("filtr: pusty wynik ma komunikat z czyszczeniem filtra", (await wyczysc(strona, "projects-lista").count()) === 1);
  await wyczysc(strona, "projects-lista").click();
  await sortuj(strona, "projects-tabela", "wydanie").click();
  await sortuj(strona, "projects-tabela", "wydanie").click();
  await strona.waitForFunction(() => /sort=-wydanie/.test(decodeURIComponent(location.hash)), null, { timeout: 5000 });
  const pierwszy = await tekst(wiersze(strona, "projects-tabela").first());
  wynik("sortowanie: „Wydanie” malejąco — najnowsze pierwsze, stan w adresie", /danaco-diag/.test(pierwszy), pierwszy);
  await sortuj(strona, "projects-tabela", "sesje").click();
  await sortuj(strona, "projects-tabela", "sesje").click();
  await strona.waitForFunction(() => /sort=-sesje/.test(decodeURIComponent(location.hash)), null, { timeout: 5000 });
  wynik("sortowanie: „Sesje” malejąco — projekt z aktywną sesją pierwszy", /danaco-app/.test(await tekst(wiersze(strona, "projects-tabela").first())));
  await strona.goto(P.plik("zywa.html", "#/projekty?q=app&f=kandydat.tak&sort=projekt"));
  await strona.reload();
  await strona.locator(tabela("projects-tabela")).waitFor({ timeout: 15000 });
  await liczbaWierszy(strona, "projects-tabela", 1);
  wynik("adres: stan filtrów odtwarza się po wejściu z adresu", (await szukaj.inputValue()) === "app" && (await chip(strona, "projects-lista", "kandydat.tak").getAttribute("aria-pressed")) === "true");
  await strona.goto(P.plik("zywa.html", "#/projekty?q=x&f=stan.zly&sort=zly"));
  await strona.reload();
  await strona.locator('[data-filter-list="projects-lista"]').waitFor({ timeout: 15000 });
  wynik("adres: nieznane wartości filtrów i sortowania nie psują strony", (await strona.locator("h1").textContent()).trim() === "Projekty");
  wynik("filtr: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Szczegóły projektu ---------- */
async function scenariuszSzczegolowProjektu(przegladarka) {
  await ustaw({ projekty: "ok" });
  const { kontekst, strona, bledy } = await otworzSzczegoly(przegladarka, "#/projekty/danaco-diag");
  wynik("projekt: tytuł, okruszki i karty z polskimi etykietami", (await strona.locator("h1").textContent()).trim() === "danaco-diag" && (await strona.title()).includes("danaco-diag")
    && (await strona.locator(".page-tabs-tab").allInnerTexts()).join("|") === "Przegląd|Wydania|Usługi|Sesje|Opis", (await strona.locator(".page-tabs-tab").allInnerTexts()).join("|"));
  wynik("projekt: nadtytuł to nazwa zakładki „Agenci”", (await strona.locator(".k-kicker").first().textContent()).trim().toLowerCase() === "agenci");
  const okruszki = await tekst(strona.locator(".header-strony-okruszki"));
  wynik("projekt: okruszki Pulpit / Agenci / Projekty / projekt", /Pulpit/i.test(okruszki) && /Agenci/i.test(okruszki) && /Projekty/i.test(okruszki) && /danaco-diag/i.test(okruszki), okruszki);
  const przeglad = await tekst(widok(strona));
  wynik("projekt: podsumowanie z wersją produkcji, układem i repozytorium", /33333333/.test(przeglad) && /Rejestr i staging/.test(przeglad) && /danaco-diag/.test(przeglad), przeglad.slice(0, 500));
  wynik("podgląd: produkcja i każdy kandydat mają pozycję", (await wiersze(strona, "projects-podglad").count()) === 3, String(await wiersze(strona, "projects-podglad").count()));
  const linki = await strona.locator(tabela("projects-podglad") + " a[data-podglad]").evaluateAll((a) => a.map((x) => decodeURIComponent(x.getAttribute("href"))));
  wynik("podgląd: link produkcji do wbudowanej przeglądarki", linki[0] === "#/przegladarka?url=https://diag.probna.example", linki.join(" | "));
  wynik("podgląd: link kandydata ze stagingu do wbudowanej przeglądarki", linki.includes("#/przegladarka?url=http://127.0.0.1:9195"), linki.join(" | "));
  wynik("podgląd: staging bez nasłuchu ma powód zamiast działającego przycisku", /nie nasłuchuje/.test(await tekst(strona.locator(sekcja("projects-podglad")))));
  const akcjaGlowna = strona.locator('[data-akcja="podglad-produkcji"]');
  wynik("projekt: akcja główna „Podgląd produkcji” prowadzi do przeglądarki", (await akcjaGlowna.count()) === 1 && decodeURIComponent(await akcjaGlowna.getAttribute("href")) === "#/przegladarka?url=https://diag.probna.example");
  const kandydaci = await tekst(strona.locator(tabela("projects-kandydaci")));
  wynik("projekt: kandydaci z wynikiem testu stagingu", /9d8c7b6a5/.test(kandydaci) && /Nieudany/.test(kandydaci) && /2 OK, 1 błędów/.test(kandydaci) && /44444444/.test(kandydaci), kandydaci);
  const adresy = await tekst(strona.locator(tabela("projects-adresy")));
  wynik("projekt: adresy z domeną z Caddy i adresem stagingu", /diag\.probna\.example/.test(adresy) && /127\.0\.0\.1:9195/.test(adresy), adresy);
  await strona.locator('.page-tabs-tab[data-karta="wydania"]').click();
  await strona.locator(tabela("projects-rejestr")).waitFor({ timeout: 5000 });
  const rejestr = await tekst(strona.locator(tabela("projects-rejestr")));
  wynik("wydania: rejestr z okresami, cofnięciem i nieudanymi próbami", /cofnięcie z 22222222/.test(rejestr) && /44444444/.test(rejestr) && /33333333/.test(rejestr) && /na produkcji/.test(rejestr), rejestr.slice(0, 500));
  wynik("wydania: karta zapisana w adresie (?karta=)", /karta=wydania/.test(adres(strona)), adres(strona));
  wynik("wydania: katalogi wydań na dysku", /33333333/.test(await tekst(strona.locator(tabela("projects-wydania")))));
  await strona.locator('.page-tabs-tab[data-karta="uslugi"]').click();
  await strona.locator(tabela("projects-uslugi")).waitFor({ timeout: 5000 });
  wynik("usługi: usługa projektu ze stanem i link do szczegółów", /danaco-diag/.test(await tekst(strona.locator(tabela("projects-uslugi")))) && (await strona.locator(tabela("projects-uslugi") + ' a[href^="#/serwer/danaco-server/uslugi/"]').count()) === 1);
  await strona.locator('.page-tabs-tab[data-karta="sesje"]').click();
  await strona.locator(tabela("projects-sesje")).waitFor({ timeout: 5000 });
  wynik("sesje: agent pracujący nad projektem", /Wydanie programu diagnostycznego/.test(await tekst(strona.locator(tabela("projects-sesje")))));
  await strona.locator('.page-tabs-tab[data-karta="opis"]').click();
  await strona.locator(sekcja("projects-opis") + " pre").waitFor({ timeout: 5000 });
  wynik("opis: README projektu", /Diagnostyka, https:\/\/diag\.probna\.example/.test(await tekst(strona.locator(sekcja("projects-opis") + " pre"))));
  await strona.locator('.page-tabs-tab[data-karta="przeglad"]').click();
  await strona.locator(sekcja("projects-podglad")).waitFor({ timeout: 5000 });
  await dostepnosc(strona, "projekt szczegóły 1366 px");
  await zrzut(strona, "projekt-szczegoly");
  wynik("projekt: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  wynik("projekt: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszProjektuNaDwochSerwerach(przegladarka) {
  await ustaw({ projekty: "ok" });
  const nexus = await otworzSzczegoly(przegladarka, "#/projekty/danaco-app?serwer=danaco-nexus");
  wynik("dwa serwery: ?serwer= wybiera projekt z danaco-nexus", /0a0a0a0a/.test(await tekst(widok(nexus.strona))) && /Serwer danaco-nexus/.test(await tekst(widok(nexus.strona))), (await tekst(widok(nexus.strona))).slice(0, 300));
  const karta = await nexus.strona.locator('.page-tabs-tab[data-karta="wydania"]').getAttribute("href");
  wynik("dwa serwery: adresy kart zachowują ?serwer=", /serwer=danaco-nexus/.test(karta), karta);
  wynik("dwa serwery: brak błędów skryptu (nexus)", nexus.bledy.length === 0, JSON.stringify(nexus.bledy));
  await nexus.kontekst.close();
  const domyslny = await otworzSzczegoly(przegladarka, "#/projekty/danaco-app");
  const zapytania = (await licznik()).projekty.requests;
  wynik("dwa serwery: bez ?serwer= strona bierze pierwszy serwer z listy", /2222bbbb/.test(await tekst(widok(domyslny.strona))) && zapytania.some((z) => /detail\?server=danaco-server&id=danaco-app/.test(z)), zapytania.join(", "));
  await domyslny.kontekst.close();
  const nieznany = await otworz(przegladarka, "#/projekty/nie-ma-takiego");
  await nieznany.strona.waitForFunction(() => /Nie ma projektu/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  wynik("dwa serwery: nieznany projekt daje komunikat, nie pustą stronę", true);
  await nieznany.kontekst.close();
}

/* ---------- Lista repozytoriów ---------- */
async function scenariuszListyRepozytoriow(przegladarka) {
  await ustaw({ projekty: "ok" });
  const { kontekst, strona, bledy } = await otworzListe(przegladarka, "#/repozytoria", "repos-tabela");
  wynik("repozytoria: tytuł strony i nagłówek", (await strona.locator("h1").textContent()).trim() === "Repozytoria" && (await strona.title()).includes("Repozytoria"), await strona.title());
  wynik("repozytoria: nadtytuł to nazwa zakładki „Agenci”", (await strona.locator(".k-kicker").first().textContent()).trim().toLowerCase() === "agenci");
  wynik("repozytoria: GitHub i lokalne klony w jednej liście", (await wiersze(strona, "repos-tabela").count()) === 4, String(await wiersze(strona, "repos-tabela").count()));
  const app = await tekst(wiersz(strona, "repos-tabela", "danaco-app"));
  wynik("repozytoria: CI przechodzi, otwarty PR, klon ze zmianami i 2 klony", /Przechodzi/.test(app) && /1/.test(app) && /Zmiany/.test(app) && /2 klony/.test(app) && /Ostatni commit w danaco-app/.test(app), app);
  const api = await tekst(wiersz(strona, "repos-tabela", "danaco-api"));
  wynik("repozytoria: repozytorium bez klonu z CI, które nie przechodzi", /Nie przechodzi/.test(api) && /Bez klonu/.test(api), api);
  const lokalne = await tekst(wiersz(strona, "repos-tabela", "danaco-data"));
  wynik("repozytoria: klon bez GitHuba oznaczony jako tylko lokalny", /tylko lokalne, bez GitHuba/.test(lokalne) && /Czysty/.test(lokalne), lokalne);
  const wierszApp = wiersz(strona, "repos-tabela", "danaco-app");
  const git = await wierszApp.locator('a[data-link="git"]').getAttribute("href");
  wynik("repozytoria: działanie główne „Git” prowadzi do strony Git z katalogiem klonu", /^#\/git\/danaco-app\?katalog=/.test(git) && decodeURIComponent(git).endsWith("/danaco-app/repository"), git);
  const eksplorator = await wierszApp.locator('[data-akcja="repo-eksplorator"]').getAttribute("href");
  wynik("repozytoria: menu z linkiem do Eksploratora katalogu klonu", /^#\/serwer\/danaco-server\/pliki\//.test(eksplorator), eksplorator);
  const edytor = await wierszApp.locator('[data-akcja="repo-edytor"]').getAttribute("href");
  wynik("repozytoria: menu z linkiem do Edytora README klonu", /^#\/serwer\/danaco-server\/edycja\/.*README\.md$/.test(decodeURIComponent(edytor)), edytor);
  const liczby = await tekst(strona.locator(".statistics"));
  wynik("repozytoria: liczby (repozytoria, zmiany, rozjazd, PR)", /4\s*Repozytoria/i.test(liczby) && /1\s*Ze zmianami/i.test(liczby) && /1\s*Rozjazd/i.test(liczby) && /1\s*Otwarte PR/i.test(liczby), liczby);
  await chip(strona, "repos-lista", "zmiany.tak").click();
  await liczbaWierszy(strona, "repos-tabela", 1);
  wynik("filtr: „Niezatwierdzone” zostawia repozytorium z brudnym klonem, stan w adresie", /f=zmiany\.tak/.test(adres(strona)) && /danaco-app/.test(await tekst(wiersze(strona, "repos-tabela").first())), adres(strona));
  await chip(strona, "repos-lista", "zmiany.tak").click();
  await chip(strona, "repos-lista", "ci.tak").click();
  await strona.waitForFunction(() => /danaco-api/.test(document.querySelector('[data-table="repos-tabela"] tbody').textContent) && document.querySelectorAll('[data-table="repos-tabela"] tbody tr.data-table-row').length === 1, null, { timeout: 5000 });
  wynik("filtr: „CI nie przechodzi” zostawia danaco-api", true);
  await chip(strona, "repos-lista", "ci.tak").click();
  await chip(strona, "repos-lista", "zrodlo.tak").click();
  await strona.waitForFunction(() => /danaco-data/.test(document.querySelector('[data-table="repos-tabela"] tbody').textContent) && document.querySelectorAll('[data-table="repos-tabela"] tbody tr.data-table-row').length === 1, null, { timeout: 5000 });
  wynik("filtr: „Tylko lokalne” zostawia klon bez origin", true);
  await chip(strona, "repos-lista", "zrodlo.tak").click();
  await chip(strona, "repos-lista", "klon.tak").click();
  await liczbaWierszy(strona, "repos-tabela", 2);
  wynik("filtr: „Bez klonu” zostawia repozytoria tylko z GitHuba", true);
  await chip(strona, "repos-lista", "klon.tak").click();
  await chip(strona, "repos-lista", "serwer-danaco-nexus.tak").click();
  await liczbaWierszy(strona, "repos-tabela", 1);
  wynik("filtr: serwer danaco-nexus zostawia repozytorium z klonem na tym serwerze", /danaco-app/.test(await tekst(wiersze(strona, "repos-tabela").first())) && /f=serwer-danaco-nexus\.tak/.test(adres(strona)), adres(strona));
  await wyczysc(strona, "repos-lista").click();
  await strona.locator('[data-akcja="list-search"]').fill("commit w danaco-lib");
  await liczbaWierszy(strona, "repos-tabela", 1);
  wynik("szukanie: po treści ostatniego commita", /danaco-lib/.test(await tekst(wiersze(strona, "repos-tabela").first())) && /q=commit/.test(adres(strona)));
  await wyczysc(strona, "repos-lista").click();
  await sortuj(strona, "repos-tabela", "pr").click();
  await sortuj(strona, "repos-tabela", "pr").click();
  await strona.waitForFunction(() => /sort=-pr/.test(decodeURIComponent(location.hash)), null, { timeout: 5000 });
  wynik("sortowanie: „PR” malejąco — repozytorium z PR pierwsze", /danaco-app/.test(await tekst(wiersze(strona, "repos-tabela").first())));
  await sortuj(strona, "repos-tabela", "pr").click();
  await liczbaWierszy(strona, "repos-tabela", 4);
  wynik("repozytoria: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  await dostepnosc(strona, "repozytoria lista 1366 px");
  await zrzut(strona, "repozytoria-lista");
  const zapytania = (await licznik()).projekty.requests;
  wynik("repozytoria: jeden odczyt listy (filtry nie pobierają od nowa)", zapytania.filter((z) => z.startsWith("GET /api/repositories")).length === 1, zapytania.join(", "));
  wynik("repozytoria: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Szczegóły repozytorium ---------- */
async function scenariuszSzczegolowRepozytorium(przegladarka) {
  await ustaw({ projekty: "ok" });
  const { kontekst, strona, bledy } = await otworzSzczegoly(przegladarka, "#/repozytoria/danaco-app");
  wynik("repozytorium: tytuł i karty z polskimi etykietami do trzech słów", (await strona.locator("h1").textContent()).trim() === "danaco-app"
    && (await strona.locator(".page-tabs-tab").allInnerTexts()).join("|") === "Przegląd|Klony|Pull requesty|Przebiegi CI", (await strona.locator(".page-tabs-tab").allInnerTexts()).join("|"));
  const przeglad = await tekst(widok(strona));
  wynik("repozytorium: podsumowanie z GitHubem, gałęzią domyślną i ostatnim commitem", /DanacoGroup\/danaco-app/.test(przeglad) && /Ostatni commit w danaco-app/.test(przeglad) && /prywatne/.test(przeglad), przeglad.slice(0, 500));
  const glowna = strona.locator('[data-akcja="git"]');
  wynik("repozytorium: akcja główna „Git” prowadzi do strony Git", (await glowna.count()) === 1 && /^#\/git\/danaco-app/.test(await glowna.getAttribute("href")));
  await strona.locator('.page-tabs-tab[data-karta="klony"]').click();
  await strona.locator(tabela("repos-klony")).waitFor({ timeout: 5000 });
  const klony = await wiersze(strona, "repos-klony").allInnerTexts();
  wynik("klony: dwa klony na dwóch serwerach", klony.length === 2 && klony.some((k) => /danaco-server/.test(k)) && klony.some((k) => /danaco-nexus/.test(k)), klony.join(" || ").slice(0, 400));
  const wierszSerwera = strona.locator(tabela("repos-klony") + ' tr.data-table-row[data-row^="danaco-server:"]');
  const serwerowy = await tekst(wierszSerwera);
  wynik("klony: klon ze zmianami pokazuje stan i liczbę zmian", /Zmiany/.test(serwerowy) && /\b2\b/.test(serwerowy), serwerowy.slice(0, 400));
  await wierszSerwera.locator('[data-akcja="table-toggle"]').click();
  await strona.locator(tabela("repos-klony") + " .data-table-detail").waitFor({ timeout: 5000 });
  const szczegoly = await tekst(strona.locator(tabela("repos-klony") + " .data-table-detail"));
  wynik("klony: lista zmienionych plików po rozwinięciu wiersza", /2 zmiany, w tym 1 nieśledzonych/.test(szczegoly) && /a\.txt/.test(szczegoly) && /nowy\.txt/.test(szczegoly), szczegoly);
  await wierszSerwera.locator('[data-akcja="table-toggle"]').click();
  const drugi = await tekst(strona.locator(tabela("repos-klony") + ' tr.data-table-row[data-row^="danaco-nexus:"]'));
  wynik("klony: klon przed originem z rozjazdem +1", /Przed originem/.test(drugi) && /\+1/.test(drugi), drugi.slice(0, 400));
  wynik("klony: commit klonu", /commit tylko na drugim serwerze/.test(drugi));
  const linkiKlonu = await strona.locator(tabela("repos-klony") + ' tr.data-table-row[data-row^="danaco-nexus:"] a').evaluateAll((a) => a.map((x) => decodeURIComponent(x.getAttribute("href"))));
  wynik("klony: linki Git, Edytor i Eksplorator przy klonie z serwera nexus", linkiKlonu.some((l) => /^#\/git\/danaco-app\?katalog=/.test(l)) && linkiKlonu.some((l) => /^#\/serwer\/danaco-nexus\/pliki\//.test(l)) && linkiKlonu.some((l) => /^#\/serwer\/danaco-nexus\/edycja\/.*README\.md$/.test(l)), linkiKlonu.join(" | "));
  await zrzut(strona, "repozytorium-klony");
  await strona.locator('.page-tabs-tab[data-karta="pr"]').click();
  await strona.locator(tabela("repos-pr")).waitFor({ timeout: 5000 });
  const pr = await tekst(strona.locator(tabela("repos-pr")));
  wynik("pull requesty: otwarty PR z gałęziami, autorem i CI w toku", /#7 Dodaj widok projektów/.test(pr) && /feature\/projects → main/.test(pr) && /W toku/.test(pr) && /danaco-nexus-agent/.test(pr), pr);
  await strona.locator('.page-tabs-tab[data-karta="ci"]').click();
  await strona.locator(tabela("repos-przebiegi")).waitFor({ timeout: 5000 });
  const ci = await tekst(widok(strona));
  wynik("CI: sprawdzenia ostatniego commita i przebiegi Actions", /Testy/.test(ci) && /Lint/.test(ci) && /Udany/.test(ci), ci.slice(0, 400));
  await strona.locator('.page-tabs-tab[data-karta="przeglad"]').click();
  await strona.locator(sekcja("repos-fakty")).waitFor({ timeout: 5000 });
  await dostepnosc(strona, "repozytorium szczegóły 1366 px");
  await zrzut(strona, "repozytorium-szczegoly");
  wynik("repozytorium: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  wynik("repozytorium: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const lokalne = await otworzSzczegoly(przegladarka, "#/repozytoria/danaco-data");
  const tekstLokalnego = await tekst(widok(lokalne.strona));
  wynik("repozytorium lokalne bez GitHuba: opis i brak zmyślonych danych GitHuba", /tylko lokalne|bez odpowiednika na GitHubie/.test(tekstLokalnego) && /brak \(repozytorium tylko lokalne\)/.test(tekstLokalnego), tekstLokalnego.slice(0, 300));
  await lokalne.kontekst.close();
}

/* ---------- Błędy i stany pustych danych ---------- */
async function scenariuszBledow(przegladarka) {
  await ustaw({ projekty: "github-blad" });
  let o = await otworzListe(przegladarka, "#/repozytoria", "repos-tabela");
  const uwaga = await tekst(widok(o.strona));
  wynik("błąd GitHuba: komunikat i lista tylko lokalnych klonów", /GitHub: GitHub nie odpowiada/.test(uwaga) && (await wiersze(o.strona, "repos-tabela").count()) === 2, uwaga.slice(0, 300));
  wynik("błąd GitHuba: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  await o.kontekst.close();
  o = await otworzSzczegoly(przegladarka, "#/repozytoria/danaco-app");
  wynik("błąd GitHuba: szczegóły pokazują komunikat i dane klonów", /GitHub: GitHub nie odpowiada/.test(await tekst(widok(o.strona))));
  await o.kontekst.close();
  await ustaw({ projekty: "serwer-blad" });
  o = await otworzListe(przegladarka, "#/projekty", "projects-tabela");
  wynik("błąd serwera: komunikat z nazwą serwera i projekty drugiego serwera", /Serwer danaco-nexus: Brak połączenia SSH/.test(await tekst(widok(o.strona))) && (await wiersze(o.strona, "projects-tabela").count()) === 4);
  await zrzut(o.strona, "projekty-blad-serwera");
  await o.kontekst.close();
  await ustaw({ projekty: "pusto" });
  o = await otworz(przegladarka, "#/projekty");
  await o.strona.locator('[data-filter-list="projects-lista"]').waitFor({ timeout: 15000 });
  wynik("pusto: komunikat o braku projektów", /nie mają projektów|Serwery nie mają projektów/.test(await tekst(widok(o.strona))));
  await o.kontekst.close();
  o = await otworz(przegladarka, "#/repozytoria");
  await o.strona.locator('[data-filter-list="repos-lista"]').waitFor({ timeout: 15000 });
  wynik("pusto: komunikat o braku repozytoriów", /Nie znaleziono repozytoriów/.test(await tekst(widok(o.strona))));
  await o.kontekst.close();
  await ustaw({ projekty: "blad" });
  const kontekstBledu = await otworz(przegladarka, "#/projekty");
  await kontekstBledu.strona.waitForFunction(() => /Wystąpił nieoczekiwany błąd/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  wynik("błąd 500: komunikat usługi i przycisk „Spróbuj ponownie”", (await kontekstBledu.strona.locator('#widok [data-akcja="retry"]').count()) === 1);
  await ustaw({ projekty: "ok" });
  await kontekstBledu.strona.locator('#widok [data-akcja="retry"]').click();
  await kontekstBledu.strona.locator(tabela("projects-tabela")).waitFor({ timeout: 15000 });
  wynik("błąd 500: ponowienie pobiera listę", (await wiersze(kontekstBledu.strona, "projects-tabela").count()) === 6);
  wynik("błąd 500: brak błędów skryptu poza oczekiwanym 500", kontekstBledu.bledy.filter((b) => !/500/.test(b)).length === 0, JSON.stringify(kontekstBledu.bledy));
  await kontekstBledu.kontekst.close();
}

/* ---------- Telefon ---------- */
async function scenariuszTelefonu(przegladarka) {
  await ustaw({ projekty: "ok" });
  for (const [trasa, klucz, nazwa] of [["#/projekty", "projects-tabela", "projekty-lista"], ["#/projekty/danaco-diag", null, "projekt-szczegoly"], ["#/repozytoria", "repos-tabela", "repozytoria-lista"], ["#/repozytoria/danaco-app?karta=klony", null, "repozytorium-klony"]]) {
    const { kontekst, strona, bledy } = klucz ? await otworzListe(przegladarka, trasa, klucz, { szerokosc: 400, wysokosc: 800 }) : await otworzSzczegoly(przegladarka, trasa, { szerokosc: 400, wysokosc: 800 });
    wynik("telefon 400 px " + trasa + ": bez poziomego przewijania", await bezNadmiaru(strona));
    const male = await strona.evaluate(() => Array.from(document.querySelectorAll("#widok a[href], #widok button, #widok select, #widok input")).filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && (r.height < 24 || r.width < 24) && !e.closest(".tylko-czytnik, .header-strony-okruszki"); })
      .map((e) => e.tagName.toLowerCase() + "." + (e.getAttribute("class") || "") + " " + Math.round(e.getBoundingClientRect().width) + "x" + Math.round(e.getBoundingClientRect().height) + " " + (e.textContent || "").trim().slice(0, 20)));
    wynik("telefon 400 px " + trasa + ": cele dotykowe co najmniej 24 px", male.length === 0, male.slice(0, 5).join(" | "));
    wynik("telefon 400 px " + trasa + ": brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    await dostepnosc(strona, "projekty " + nazwa + " 400 px");
    await zrzut(strona, nazwa + "-telefon");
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
    const wszystkie = { scenariuszListyProjektow, scenariuszFiltrowProjektow, scenariuszSzczegolowProjektu, scenariuszProjektuNaDwochSerwerach, scenariuszListyRepozytoriow, scenariuszSzczegolowRepozytorium, scenariuszBledow, scenariuszTelefonu };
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
