// Scenariusze stron „Projekty” i „Repozytoria” w prawdziwej przeglądarce na serwerze próbnym API z mockiem `projects_mock.cjs` (odpowiedzi z prawdziwego kodu backendu):
// pakiet na żądanie, temat w nawigacji, lista projektów (kolumny, kandydat, adres, usługi, sesje, filtry, szukanie, sortowanie w adresie, odtworzenie stanu z adresu),
// szczegóły projektu (karty w adresie, „Podgląd” z linkami do wbudowanej przeglądarki, kandydaci, rejestr wydań, usługi, sesje, README, ten sam projekt na dwóch serwerach),
// lista repozytoriów (stan klonów, rozjazd, zmiany, CI, PR, linki do Git, Edytora i Eksploratora, filtry), szczegóły repozytorium (klony, PR, CI), błędy (GitHub, serwer,
// 500, pusto), telefon 400 px i axe-core. Uruchomienie: node projects.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./kolejka.cjs");
const { pomoce } = require("./pomoce-config.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, licznik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
const widok = (strona) => strona.locator("#widok");
const wiersze = (strona, tabela) => strona.locator("#" + tabela + " tbody tr");

async function otworzListe(przegladarka, trasa, tabela, opcje) {
  const o = await otworz(przegladarka, trasa, opcje);
  await o.strona.locator("#" + tabela).waitFor({ timeout: 15000 });
  await o.strona.waitForFunction(() => !document.querySelector("#widok .ladowanie"), null, { timeout: 15000 });
  return o;
}

async function otworzSzczegoly(przegladarka, trasa, opcje) {
  const o = await otworz(przegladarka, trasa, opcje);
  await o.strona.locator(".page-tabs").waitFor({ timeout: 15000 });
  await o.strona.waitForFunction(() => !document.querySelector("#widok .ladowanie"), null, { timeout: 15000 });
  return o;
}

const adres = (strona) => decodeURIComponent(strona.url().split("#")[1] || "");

/* ---------- Lista projektów ---------- */
async function scenariuszListyProjektow(przegladarka) {
  await ustaw({ projekty: "ok" });
  const { kontekst, strona, bledy } = await otworzListe(przegladarka, "#/projekty", "projects-tabela");
  wynik("projekty: tytuł strony i nagłówek", (await strona.locator("h1").textContent()).trim() === "Projekty" && (await strona.title()).includes("Projekty"), await strona.title());
  await strona.locator("#przycisk-panelu").click();
  const pozycja = strona.locator('#panel-nawigacji a[href="#/projekty"]').first();
  await pozycja.waitFor({ timeout: 5000 });
  wynik("nawigacja: „Projekty” w temacie Agenci panelu, oznaczona jako bieżąca", (await pozycja.getAttribute("aria-current")) === "page"
    && (await strona.locator('.panel-nawigacji-temat[data-temat="agents"] a[href="#/projekty"]').count()) === 1);
  wynik("nawigacja: „Repozytoria” obok „Projektów”", (await strona.locator('.panel-nawigacji-temat[data-temat="agents"] a[href="#/repozytoria"]').count()) === 1);
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "hidden", timeout: 5000 });
  wynik("projekty: wszystkie projekty obu serwerów w tabeli", (await wiersze(strona, "projects-tabela").count()) === 6, String(await wiersze(strona, "projects-tabela").count()));
  const app = await tekst(strona.locator('#projects-tabela tr[data-klucz="projects-tabela|danaco-server:danaco-app"]'));
  wynik("projekty: wersja produkcji, kandydat gotowy, adres i usługi", /2222bbbb/.test(app) && /Gotowy/.test(app) && /3333cccc/.test(app) && /app\.probna\.example/.test(app) && /1 z 2/.test(app), app);
  const diag = await tekst(strona.locator('#projects-tabela tr[data-klucz="projects-tabela|danaco-server:danaco-diag"]'));
  wynik("projekty: program diagnostyczny — wersja z rejestru i kandydat nieudany", /33333333/.test(diag) && /Nieudany/.test(diag) && /9d8c7b6a5/.test(diag) && /diag\.probna\.example/.test(diag), diag);
  const dane = await tekst(strona.locator('#projects-tabela tr[data-klucz="projects-tabela|danaco-server:danaco-data"]'));
  wynik("projekty: projekt tylko z danymi bez wydania i adresu", /brak wydania/.test(dane), dane);
  const multi = await tekst(strona.locator('#projects-tabela tr[data-klucz="projects-tabela|danaco-server:danaco-multi"]'));
  wynik("projekty: projekt z programami pokazuje wersje programów", /services bbbb2222/.test(multi) && /website aaaa1111/.test(multi), multi);
  wynik("projekty: sesje projektu z liczbą aktywnych", /2/.test(app) && /1 aktywnych/.test(app), app);
  wynik("projekty: link do repozytorium w wierszu", (await strona.locator('#projects-tabela a[href="#/repozytoria/danaco-app"]').count()) === 2);
  const liczby = await tekst(strona.locator(".statystyki"));
  wynik("projekty: liczby (projekty, z kandydatem, usługi, sesje)", /6\s*Projekty/i.test(liczby) && /3\s*Z kandydatem/i.test(liczby) && /2\s*Usługi nie działają/i.test(liczby) && /2\s*Aktywne sesje/i.test(liczby), liczby);
  const naglowki = (await strona.locator("#projects-tabela thead th").allInnerTexts()).filter(Boolean);
  wynik("projekty: nagłówki kolumn po polsku do trzech słów", naglowki.every((n) => n.split(/\s+/).length <= 3) && naglowki.map((n) => n.toLowerCase()).includes("produkcja") && naglowki.map((n) => n.toLowerCase()).includes("kandydat"), naglowki.join("|"));
  const duplikaty = await strona.locator('#projects-tabela a[href*="serwer="]').evaluateAll((a) => a.map((x) => x.getAttribute("href")));
  wynik("projekty: ta sama nazwa na dwóch serwerach dostaje ?serwer= w adresie", duplikaty.length === 2 && duplikaty.every((h) => /^#\/projekty\/danaco-app\?serwer=danaco-(server|nexus)$/.test(h)), duplikaty.join(","));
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
  const szukaj = strona.locator("input.pole-szukaj");
  await szukaj.fill("diag");
  await strona.waitForFunction(() => document.querySelectorAll("#projects-tabela tbody tr").length === 1, null, { timeout: 5000 });
  wynik("filtr: szukanie zawęża listę, a tekst jest w adresie (?q=)", /[?&]q=diag/.test(adres(strona)) && /danaco-diag/.test(await tekst(wiersze(strona, "projects-tabela").first())), adres(strona));
  wynik("filtr: znacznik aktywnego szukania i „Wyczyść”", (await strona.locator(".filtry-znacznik").count()) === 1 && (await strona.getByRole("button", { name: "Wyczyść" }).count()) === 1);
  await strona.getByRole("button", { name: "Wyczyść" }).click();
  await strona.waitForFunction(() => document.querySelectorAll("#projects-tabela tbody tr").length === 6, null, { timeout: 5000 });
  wynik("filtr: „Wyczyść” przywraca listę i usuwa parametr z adresu", !/q=/.test(adres(strona)) && !/filtr=/.test(adres(strona)), adres(strona));
  await strona.locator('select[aria-label="Pokaż"]').selectOption("z-kandydatem");
  await strona.waitForFunction(() => document.querySelectorAll("#projects-tabela tbody tr").length === 3, null, { timeout: 5000 });
  wynik("filtr: „Z kandydatem” zostawia trzy projekty z kandydatem i zapisuje stan w adresie", /filtr=stan:z-kandydatem/.test(adres(strona)) && /danaco-app/.test(await tekst(wiersze(strona, "projects-tabela").first())), adres(strona));
  await strona.locator('select[aria-label="Pokaż"]').selectOption("wszystkie");
  await strona.locator('select[aria-label="Serwer"]').selectOption("danaco-nexus");
  await strona.waitForFunction(() => document.querySelectorAll("#projects-tabela tbody tr").length === 2, null, { timeout: 5000 });
  wynik("filtr: serwer danaco-nexus pokazuje jego dwa projekty", /filtr=serwer:danaco-nexus/.test(adres(strona)));
  await strona.locator('select[aria-label="Pokaż"]').selectOption("bez-wydan");
  await strona.waitForFunction(() => document.querySelectorAll("#projects-tabela tbody tr").length === 1, null, { timeout: 5000 });
  wynik("filtr: dwa filtry naraz (serwer i „Bez wydań”)", /danaco-embed/.test(await tekst(wiersze(strona, "projects-tabela").first())) && /stan:bez-wydan,serwer:danaco-nexus/.test(adres(strona)), adres(strona));
  await strona.locator('select[aria-label="Pokaż"]').selectOption("usluga-stoi");
  await strona.waitForFunction(() => /Żaden projekt nie pasuje do filtrów/.test(document.querySelector("#projects-tabela").textContent), null, { timeout: 5000 });
  wynik("filtr: pusty wynik ma komunikat", true);
  await strona.getByRole("button", { name: "Wyczyść" }).click();
  await strona.locator('select[aria-label="Sortuj"]').selectOption("wydanie");
  await strona.waitForFunction(() => /sort=wydanie/.test(decodeURIComponent(location.hash)), null, { timeout: 5000 });
  const pierwszy = await tekst(wiersze(strona, "projects-tabela").first());
  wynik("sortowanie: „Ostatnie wydanie” — najnowsze pierwsze, stan w adresie", /danaco-diag/.test(pierwszy), pierwszy);
  await strona.locator('select[aria-label="Sortuj"]').selectOption("sesje");
  await strona.waitForFunction(() => /sort=sesje/.test(decodeURIComponent(location.hash)), null, { timeout: 5000 });
  wynik("sortowanie: „Sesje” — projekt z aktywną sesją pierwszy", /danaco-app/.test(await tekst(wiersze(strona, "projects-tabela").first())));
  await strona.goto(P.plik("zywa.html", "#/projekty?q=app&filtr=stan:z-kandydatem&sort=nazwa"));
  await strona.reload();
  await strona.locator("#projects-tabela").waitFor({ timeout: 15000 });
  await strona.waitForFunction(() => document.querySelectorAll("#projects-tabela tbody tr").length === 1, null, { timeout: 5000 });
  wynik("adres: stan filtrów odtwarza się po wejściu z adresu", (await szukaj.inputValue()) === "app" && (await strona.locator('select[aria-label="Pokaż"]').inputValue()) === "z-kandydatem");
  await strona.goto(P.plik("zywa.html", "#/projekty?q=x&filtr=stan:zly,serwer:..%2F&sort=zly"));
  await strona.reload();
  await strona.locator("#projects-tabela").waitFor({ timeout: 15000 });
  wynik("adres: niepoprawne wartości filtrów są pomijane", (await strona.locator('select[aria-label="Pokaż"]').inputValue()) === "wszystkie" && (await strona.locator('select[aria-label="Sortuj"]').inputValue()) === "nazwa");
  wynik("filtr: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Szczegóły projektu ---------- */
async function scenariuszSzczegolowProjektu(przegladarka) {
  await ustaw({ projekty: "ok" });
  const { kontekst, strona, bledy } = await otworzSzczegoly(przegladarka, "#/projekty/danaco-diag");
  wynik("projekt: tytuł, okruszki i karty z polskimi etykietami", (await strona.locator("h1").textContent()).trim() === "danaco-diag" && (await strona.title()).includes("danaco-diag")
    && (await strona.locator(".page-tabs-tab").allInnerTexts()).join("|") === "Przegląd|Wydania|Usługi|Sesje|Opis", (await strona.locator(".page-tabs-tab").allInnerTexts()).join("|"));
  const okruszki = await tekst(strona.locator(".naglowek-strony-okruszki"));
  wynik("projekt: okruszki Pulpit / Agenci / Projekty / projekt", /Pulpit/i.test(okruszki) && /Agenci/i.test(okruszki) && /Projekty/i.test(okruszki) && /danaco-diag/i.test(okruszki), okruszki);
  const przeglad = await tekst(widok(strona));
  wynik("projekt: podsumowanie z wersją produkcji, układem i repozytorium", /33333333/.test(przeglad) && /Rejestr i przedsionek/.test(przeglad) && /danaco-diag/.test(przeglad), przeglad.slice(0, 500));
  const podglad = strona.locator('section[data-klucz="blok|projects-podglad"] li');
  wynik("podgląd: produkcja i każdy kandydat mają pozycję", (await podglad.count()) === 3, String(await podglad.count()));
  const linki = await strona.locator('section[data-klucz="blok|projects-podglad"] a.przycisk').evaluateAll((a) => a.map((x) => decodeURIComponent(x.getAttribute("href"))));
  wynik("podgląd: link produkcji do wbudowanej przeglądarki", linki[0] === "#/przegladarka?url=https://diag.probna.example", linki.join(" | "));
  wynik("podgląd: link kandydata z przedsionka do wbudowanej przeglądarki", linki.includes("#/przegladarka?url=http://127.0.0.1:9195"), linki.join(" | "));
  wynik("podgląd: przedsionek bez nasłuchu ma powód zamiast działającego przycisku", /nie nasłuchuje/.test(await tekst(strona.locator('section[data-klucz="blok|projects-podglad"]'))));
  const akcjaGlowna = strona.locator('[data-akcja="podglad-produkcji"]');
  wynik("projekt: akcja główna „Podgląd produkcji” prowadzi do przeglądarki", (await akcjaGlowna.count()) === 1 && decodeURIComponent(await akcjaGlowna.getAttribute("href")) === "#/przegladarka?url=https://diag.probna.example");
  const kandydaci = await tekst(strona.locator("#projects-tabela-kandydatow"));
  wynik("projekt: kandydaci z wynikiem testu przedsionka", /9d8c7b6a5/.test(kandydaci) && /Nieudany/.test(kandydaci) && /2 OK, 1 błędów/.test(kandydaci) && /44444444/.test(kandydaci), kandydaci);
  const adresy = await tekst(strona.locator("#projects-tabela-adresow"));
  wynik("projekt: adresy z domeną z Caddy i adresem przedsionka", /diag\.probna\.example/.test(adresy) && /127\.0\.0\.1:9195/.test(adresy), adresy);
  await strona.locator('.page-tabs-tab[data-karta="wydania"]').click();
  await strona.locator("#projects-tabela-rejestru").waitFor({ timeout: 5000 });
  const rejestr = await tekst(strona.locator("#projects-tabela-rejestru"));
  wynik("wydania: rejestr z okresami, cofnięciem i nieudanymi próbami", /cofnięcie z 22222222/.test(rejestr) && /44444444/.test(rejestr) && /33333333/.test(rejestr) && /na produkcji/.test(rejestr), rejestr.slice(0, 500));
  wynik("wydania: karta zapisana w adresie (?karta=)", /karta=wydania/.test(adres(strona)), adres(strona));
  wynik("wydania: katalogi wydań na dysku", /33333333/.test(await tekst(strona.locator("#projects-tabela-wydan"))));
  await strona.locator('.page-tabs-tab[data-karta="uslugi"]').click();
  await strona.locator("#projects-tabela-uslug").waitFor({ timeout: 5000 });
  wynik("usługi: usługa projektu ze stanem i link do szczegółów", /danaco-diag/.test(await tekst(strona.locator("#projects-tabela-uslug"))) && (await strona.locator('#projects-tabela-uslug a[href^="#/serwer/danaco-server/uslugi/"]').count()) === 1);
  await strona.locator('.page-tabs-tab[data-karta="sesje"]').click();
  await strona.locator("#projects-tabela-sesji").waitFor({ timeout: 5000 });
  wynik("sesje: agent pracujący nad projektem", /Wydanie programu diagnostycznego/.test(await tekst(strona.locator("#projects-tabela-sesji"))));
  await strona.locator('.page-tabs-tab[data-karta="opis"]').click();
  await strona.locator(".projects-readme").waitFor({ timeout: 5000 });
  wynik("opis: README projektu", /Diagnostyka, https:\/\/diag\.probna\.example/.test(await tekst(strona.locator(".projects-readme"))));
  await strona.locator('.page-tabs-tab[data-karta="przeglad"]').click();
  await strona.locator('section[data-klucz="blok|projects-podglad"]').waitFor({ timeout: 5000 });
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
  wynik("repozytoria: GitHub i lokalne klony w jednej liście", (await wiersze(strona, "repos-tabela").count()) === 4, String(await wiersze(strona, "repos-tabela").count()));
  const app = await tekst(strona.locator('#repos-tabela tr[data-klucz="repos-tabela|danaco-app"]'));
  wynik("repozytoria: CI przechodzi, otwarty PR, klon ze zmianami i 2 klony", /Przechodzi/.test(app) && /1/.test(app) && /Zmiany/.test(app) && /2 klony/.test(app) && /Ostatni commit w danaco-app/.test(app), app);
  const api = await tekst(strona.locator('#repos-tabela tr[data-klucz="repos-tabela|danaco-api"]'));
  wynik("repozytoria: repozytorium bez klonu z CI, które nie przechodzi", /Nie przechodzi/.test(api) && /Bez klonu/.test(api), api);
  const lokalne = await tekst(strona.locator('#repos-tabela tr[data-klucz="repos-tabela|danaco-data"]'));
  wynik("repozytoria: klon bez GitHuba oznaczony jako tylko lokalny", /tylko lokalne, bez GitHuba/.test(lokalne) && /Czysty/.test(lokalne), lokalne);
  const git = await strona.locator('#repos-tabela tr[data-klucz="repos-tabela|danaco-app"] a', { hasText: "Git" }).getAttribute("href");
  wynik("repozytoria: link do strony Git z katalogiem klonu", /^#\/git\/danaco-app\?katalog=/.test(git) && decodeURIComponent(git).endsWith("/danaco-app/repository"), git);
  const eksplorator = await strona.locator('#repos-tabela tr[data-klucz="repos-tabela|danaco-app"] a', { hasText: "Eksplorator" }).getAttribute("href");
  wynik("repozytoria: link do Eksploratora katalogu klonu", /^#\/serwer\/danaco-server\/pliki\//.test(eksplorator), eksplorator);
  const edytor = await strona.locator('#repos-tabela tr[data-klucz="repos-tabela|danaco-app"] a', { hasText: "Edytor" }).getAttribute("href");
  wynik("repozytoria: link do Edytora README klonu", /^#\/serwer\/danaco-server\/edycja\/.*README\.md$/.test(decodeURIComponent(edytor)), edytor);
  const liczby = await tekst(strona.locator(".statystyki"));
  wynik("repozytoria: liczby (repozytoria, zmiany, rozjazd, PR)", /4\s*Repozytoria/i.test(liczby) && /1\s*Ze zmianami/i.test(liczby) && /1\s*Rozjazd/i.test(liczby) && /1\s*Otwarte PR/i.test(liczby), liczby);
  await strona.locator('select[aria-label="Pokaż"]').selectOption("zmiany");
  await strona.waitForFunction(() => document.querySelectorAll("#repos-tabela tbody tr").length === 1, null, { timeout: 5000 });
  wynik("filtr: „Niezatwierdzone zmiany” zostawia repozytorium z brudnym klonem, stan w adresie", /filtr=stan:zmiany/.test(adres(strona)) && /danaco-app/.test(await tekst(wiersze(strona, "repos-tabela").first())), adres(strona));
  await strona.locator('select[aria-label="Pokaż"]').selectOption("ci-nie");
  await strona.waitForFunction(() => /danaco-api/.test(document.querySelector("#repos-tabela tbody").textContent) && document.querySelectorAll("#repos-tabela tbody tr").length === 1, null, { timeout: 5000 });
  wynik("filtr: „CI nie przechodzi” zostawia danaco-api", true);
  await strona.locator('select[aria-label="Pokaż"]').selectOption("tylko-lokalne");
  await strona.waitForFunction(() => /danaco-data/.test(document.querySelector("#repos-tabela tbody").textContent) && document.querySelectorAll("#repos-tabela tbody tr").length === 1, null, { timeout: 5000 });
  wynik("filtr: „Tylko lokalne” zostawia klon bez origin", true);
  await strona.locator('select[aria-label="Pokaż"]').selectOption("bez-klonu");
  await strona.waitForFunction(() => document.querySelectorAll("#repos-tabela tbody tr").length === 2, null, { timeout: 5000 });
  wynik("filtr: „Bez klonu” zostawia repozytoria tylko z GitHuba", true);
  await strona.getByRole("button", { name: "Wyczyść" }).click();
  await strona.locator("input.pole-szukaj").fill("commit w danaco-lib");
  await strona.waitForFunction(() => document.querySelectorAll("#repos-tabela tbody tr").length === 1, null, { timeout: 5000 });
  wynik("szukanie: po treści ostatniego commita", /danaco-lib/.test(await tekst(wiersze(strona, "repos-tabela").first())) && /q=commit/.test(adres(strona)));
  await strona.getByRole("button", { name: "Wyczyść" }).click();
  await strona.locator('select[aria-label="Sortuj"]').selectOption("pr");
  await strona.waitForFunction(() => /sort=pr/.test(decodeURIComponent(location.hash)), null, { timeout: 5000 });
  wynik("sortowanie: „Otwarte PR” — repozytorium z PR pierwsze", /danaco-app/.test(await tekst(wiersze(strona, "repos-tabela").first())));
  await strona.getByRole("button", { name: "Wyczyść" }).count();
  await strona.locator('select[aria-label="Sortuj"]').selectOption("nazwa");
  await strona.waitForFunction(() => document.querySelectorAll("#repos-tabela tbody tr").length === 4, null, { timeout: 5000 });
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
  await strona.locator("#repos-tabela-klonow").waitFor({ timeout: 5000 });
  const klony = await strona.locator("#repos-tabela-klonow tbody tr").allInnerTexts();
  wynik("klony: dwa klony na dwóch serwerach", klony.length === 2 && klony.some((k) => /danaco-server/.test(k)) && klony.some((k) => /danaco-nexus/.test(k)), klony.join(" || ").slice(0, 400));
  const serwerowy = await tekst(strona.locator('#repos-tabela-klonow tr[data-klucz^="repos-tabela-klonow|danaco-server|"]'));
  wynik("klony: klon ze zmianami pokazuje stan i liczbę zmian", /Zmiany/.test(serwerowy) && /2 zmiany, w tym 1 nieśledzonych/.test(serwerowy), serwerowy.slice(0, 400));
  await strona.locator('#repos-tabela-klonow tr[data-klucz^="repos-tabela-klonow|danaco-server|"]').locator("summary").first().click();
  wynik("klony: lista zmienionych plików po rozwinięciu", /a\.txt/.test(await tekst(strona.locator('#repos-tabela-klonow tr[data-klucz^="repos-tabela-klonow|danaco-server|"]'))) && /nowy\.txt/.test(await tekst(strona.locator('#repos-tabela-klonow tr[data-klucz^="repos-tabela-klonow|danaco-server|"]'))));
  const drugi = await tekst(strona.locator('#repos-tabela-klonow tr[data-klucz^="repos-tabela-klonow|danaco-nexus|"]'));
  wynik("klony: klon przed originem z rozjazdem +1", /Przed originem/.test(drugi) && /\+1/.test(drugi), drugi.slice(0, 400));
  wynik("klony: commit klonu i czas pobrania origin", /commit tylko na drugim serwerze/.test(drugi));
  const linkiKlonu = await strona.locator('#repos-tabela-klonow tr[data-klucz^="repos-tabela-klonow|danaco-nexus|"]').locator("a").evaluateAll((a) => a.map((x) => decodeURIComponent(x.getAttribute("href"))));
  wynik("klony: linki Git, Edytor i Eksplorator przy klonie z serwera nexus", linkiKlonu.some((l) => /^#\/git\/danaco-app\?katalog=/.test(l)) && linkiKlonu.some((l) => /^#\/serwer\/danaco-nexus\/pliki\//.test(l)) && linkiKlonu.some((l) => /^#\/serwer\/danaco-nexus\/edycja\/.*README\.md$/.test(l)), linkiKlonu.join(" | "));
  await zrzut(strona, "repozytorium-klony");
  await strona.locator('.page-tabs-tab[data-karta="pr"]').click();
  await strona.locator("#repos-tabela-pr").waitFor({ timeout: 5000 });
  const pr = await tekst(strona.locator("#repos-tabela-pr"));
  wynik("pull requesty: otwarty PR z gałęziami, autorem i CI w toku", /#7 Dodaj widok projektów/.test(pr) && /feature\/projects → main/.test(pr) && /W toku/.test(pr) && /danaco-agent/.test(pr), pr);
  await strona.locator('.page-tabs-tab[data-karta="ci"]').click();
  await strona.locator("#repos-tabela-przebiegow").waitFor({ timeout: 5000 });
  const ci = await tekst(widok(strona));
  wynik("CI: sprawdzenia ostatniego commita i przebiegi Actions", /Testy/.test(ci) && /Lint/.test(ci) && /Udany/.test(ci), ci.slice(0, 400));
  await strona.locator('.page-tabs-tab[data-karta="przeglad"]').click();
  await strona.locator('section[data-klucz="blok|repos-fakty"]').waitFor({ timeout: 5000 });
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
  o = await otworzListe(przegladarka, "#/projekty", "projects-tabela");
  wynik("pusto: komunikat o braku projektów", /nie mają projektów|Serwery nie mają projektów/.test(await tekst(widok(o.strona))));
  await o.kontekst.close();
  o = await otworzListe(przegladarka, "#/repozytoria", "repos-tabela");
  wynik("pusto: komunikat o braku repozytoriów", /Nie znaleziono repozytoriów/.test(await tekst(widok(o.strona))));
  await o.kontekst.close();
  await ustaw({ projekty: "blad" });
  const kontekstBledu = await otworz(przegladarka, "#/projekty");
  await kontekstBledu.strona.waitForFunction(() => /Wystąpił nieoczekiwany błąd/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  wynik("błąd 500: komunikat usługi i przycisk „Spróbuj ponownie”", (await kontekstBledu.strona.getByRole("button", { name: "Spróbuj ponownie" }).count()) === 1);
  await ustaw({ projekty: "ok" });
  await kontekstBledu.strona.getByRole("button", { name: "Spróbuj ponownie" }).click();
  await kontekstBledu.strona.locator("#projects-tabela").waitFor({ timeout: 15000 });
  wynik("błąd 500: ponowienie pobiera listę", (await wiersze(kontekstBledu.strona, "projects-tabela").count()) === 6);
  wynik("błąd 500: brak błędów skryptu poza oczekiwanym 500", kontekstBledu.bledy.filter((b) => !/500/.test(b)).length === 0, JSON.stringify(kontekstBledu.bledy));
  await kontekstBledu.kontekst.close();
}

/* ---------- Telefon ---------- */
async function scenariuszTelefonu(przegladarka) {
  await ustaw({ projekty: "ok" });
  for (const [trasa, tabela, nazwa] of [["#/projekty", "projects-tabela", "projekty-lista"], ["#/projekty/danaco-diag", null, "projekt-szczegoly"], ["#/repozytoria", "repos-tabela", "repozytoria-lista"], ["#/repozytoria/danaco-app?karta=klony", null, "repozytorium-klony"]]) {
    const { kontekst, strona, bledy } = tabela ? await otworzListe(przegladarka, trasa, tabela, { szerokosc: 400, wysokosc: 800 }) : await otworzSzczegoly(przegladarka, trasa, { szerokosc: 400, wysokosc: 800 });
    wynik("telefon 400 px " + trasa + ": bez poziomego przewijania", await bezNadmiaru(strona));
    const male = await strona.evaluate(() => Array.from(document.querySelectorAll("#widok a[href], #widok button, #widok select, #widok input")).filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && (r.height < 24 || r.width < 24) && !e.closest(".tylko-czytnik, .naglowek-strony-okruszki") && !e.classList.contains("zaznaczanie-hurtowe-pole"); })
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
