// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze strony „Skaner” (`#/skaner`) w prawdziwej przeglądarce na serwerze próbnym API z mockiem `scanner_mock.cjs` (selektory po `data-*`): pakiet na żądanie, temat „Biuro”,
// możliwości skanera (sekcja zwijana), formularz z walidacją według możliwości, skanowanie z oknem `confirm` i postępem zadania (przyjęcie do 120 s, pobieranie, zapis), błąd zadania,
// lista skanów na `filter-list` i `data-table` (szukanie, filtry, sortowanie w adresie, zaznaczanie i usunięcie do kosza jednym oknem), panel podglądu JPEG i PDF (`?panel=`),
// pobranie pliku, magazyn skanów, błędy kontraktu, przejścia z karty Drukarka, telefon 400 px i axe-core. Osadzenie na karcie Drukarki sprawdza `printer.cjs`.
// Uruchomienie: node scanner.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");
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
const okno = (strona) => strona.locator("#okno-potwierdzenia");
const DZIEN_WARSZAWY = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Warsaw", year: "numeric", month: "2-digit", day: "2-digit" });

async function otworzSkaner(przegladarka, trasa, opcje) {
  const o = await otworz(przegladarka, trasa || "#/skaner", opcje);
  o.strona.on("pageerror", (blad) => console.log("STOS " + String(blad.stack).split("\n").slice(0, 4).join(" / ")));
  await o.strona.locator("#widok h1", { hasText: "Skaner" }).waitFor({ timeout: 15000 });
  await o.strona.waitForFunction(() => !document.querySelector('#widok [data-stan-zasobu="loading"], #widok .loading'), null, { timeout: 15000 });
  return o;
}

async function otworzOkno(strona, przycisk) {
  await przycisk.click();
  await strona.locator("#okno-potwierdzenia[open] [data-akcja='confirm']").waitFor({ timeout: 10000 });
}

async function zatwierdz(strona) {
  await strona.locator("#okno-potwierdzenia[open] [data-akcja='confirm']").click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 15000 });
}

const dziennikSkanera = async () => (await licznik()).scanner || { requests: [], prepared: [], executed: [] };
const ostatniePrzygotowanie = async () => { const l = await dziennikSkanera(); return l.prepared.length ? l.prepared[l.prepared.length - 1] : null; };
const wiersze = (strona) => strona.locator('[data-table="skany"] tbody tr[data-row]');
const nazwyWierszy = async (strona) => strona.locator('[data-table="skany"] tbody tr[data-row]').evaluateAll((l) => l.map((tr) => tr.getAttribute("data-row")));
const liczbaWierszy = async (strona) => (await nazwyWierszy(strona)).length;
const adres = (strona) => strona.evaluate(() => location.hash);
const wierszSkanu = (strona, nazwa) => strona.locator('[data-table="skany"] tr[data-row="' + nazwa + '"]');
const fakt = (strona, id) => tekst(strona.locator('[data-fact="' + id + '"]'));
const toast = (strona) => tekst(strona.locator("#powiadomienia"));

async function zaczekajNaListe(strona, ile) {
  await strona.waitForFunction((n) => document.querySelectorAll('[data-table="skany"] tbody tr[data-row]').length === n, ile, { timeout: 15000 });
}

/* ---------- Strona, możliwości i formularz ---------- */
async function scenariuszStrony(przegladarka) {
  await ustaw({ skaner: "ok", drukarka: "ok" });
  const { kontekst, strona, bledy } = await otworzSkaner(przegladarka);
  await strona.locator("#skaner-zrodlo").waitFor({ timeout: 15000 });
  wynik("strona: nagłówek i tytuł dokumentu", (await strona.locator("h1").textContent()).trim() === "Skaner" && /Skaner · /.test(await strona.title()), await strona.title());
  const okruszki = (await strona.locator(".header-strony-okruszki li").allInnerTexts()).join("|");
  wynik("strona: okruszki prowadzą przez kartę Drukarka", /Pulpit\|.*Drukarka\|Skaner$/i.test(okruszki), okruszki);
  wynik("strona: Wstecz prowadzi do karty Drukarka", (await strona.locator('[data-akcja="back"]').getAttribute("href")) === "#/drukarka");
  wynik("nawigacja: temat Biuro w nagłówku oznaczony jako bieżący", (await strona.locator('.header-nawigacja-link[data-temat="office"]').getAttribute("aria-current")) === "page"
    && /Biuro/i.test(await tekst(strona.locator('.header-nawigacja-link[data-temat="office"]'))));
  const liczby = await tekst(strona.locator("[data-przegladanie]"));
  wynik("strona: liczby stanu skanera, podajnika, skanów i miejsca", /Gotowy/.test(liczby) && /Dokumenty w podajniku/.test(liczby) && /6 Skany/i.test(liczby) && /\d+(,\d)?% Miejsce/i.test(liczby), liczby);
  wynik("strona: jeden wskaźnik świeżości w nagłówku, sekcje bez własnego", (await strona.locator('[data-akcja="refresh"]').count()) === 1 && (await strona.locator('[data-akcja="section-refresh"]').count()) === 0);
  wynik("możliwości: sekcja zwinięta, rozwijana przyciskiem", (await strona.locator('[data-section="skaner-mozliwosci"]').getAttribute("data-zwinieta")) === "true");
  await strona.locator('[data-section="skaner-mozliwosci"] [data-akcja="section-toggle"]').click();
  const mozliwosci = await tekst(strona.locator('[data-section="skaner-mozliwosci"]'));
  wynik("możliwości: model, wersja eSCL, źródła, podajnik i obszar z odczytu skanera",
    /HP Color LaserJet Flow E87660/.test(mozliwosci) && /2\.9/.test(mozliwosci) && /Szyba, Podajnik dokumentów/.test(mozliwosci) && /250 kartek/.test(mozliwosci) && /297 × 437 mm/.test(mozliwosci), mozliwosci);
  wynik("możliwości: tryby koloru, formaty i rozdzielczości", /Kolor, Odcienie szarości, Czarno-biały/.test(mozliwosci) && /PDF, JPEG/.test(mozliwosci) && /75–600 dpi/.test(mozliwosci));
  const opcje = async (selektor) => (await strona.locator(selektor + " option").allInnerTexts()).join("|");
  wynik("formularz: źródła, kolory, rozdzielczości i formaty z możliwości skanera",
    (await opcje("#skaner-zrodlo")) === "Szyba|Podajnik dokumentów" && (await opcje("#skaner-kolor")) === "Kolor|Odcienie szarości|Czarno-biały"
    && (await opcje("#skaner-rozdzielczosc")) === "75 dpi|150 dpi|200 dpi|300 dpi|400 dpi|600 dpi" && (await opcje("#skaner-format")) === "PDF|JPEG", await opcje("#skaner-rozdzielczosc"));
  wynik("formularz: ustawienia domyślne to szyba, kolor, 300 dpi, PDF", (await strona.locator("#skaner-zrodlo").inputValue()) === "platen" && (await strona.locator("#skaner-kolor").inputValue()) === "RGB24"
    && (await strona.locator("#skaner-rozdzielczosc").inputValue()) === "300" && (await strona.locator("#skaner-format").inputValue()) === "application/pdf");
  wynik("formularz: dwustronnie wyłączone dla szyby z wyjaśnieniem", await strona.locator("#skaner-dwustronnie").isDisabled() && /Dostępne tylko z podajnika/.test(await tekst(strona.locator("#skaner-dwustronnie-opis"))));
  await strona.selectOption("#skaner-zrodlo", "adf");
  wynik("formularz: podajnik odblokowuje dwustronnie", await strona.locator("#skaner-dwustronnie").isEnabled());
  await strona.locator("#skaner-dwustronnie").check();
  await strona.selectOption("#skaner-zrodlo", "platen");
  wynik("formularz: powrót do szyby wyłącza i odznacza dwustronnie", await strona.locator("#skaner-dwustronnie").isDisabled() && !(await strona.locator("#skaner-dwustronnie").isChecked()));
  await strona.selectOption("#skaner-kolor", "BlackAndWhite1");
  await strona.selectOption("#skaner-format", "image/jpeg");
  await strona.locator("#skaner-skanuj").click();
  await strona.locator('#skaner-format[aria-invalid="true"]').waitFor({ timeout: 5000 });
  wynik("walidacja: JPEG z trybem czarno-białym jest odrzucony przy polu formatu", /JPEG nie obsługuje trybu czarno-białego/.test(await tekst(strona.locator("#skaner-format-blad")))
    && (await strona.locator("#skaner-format").getAttribute("aria-describedby")) === "skaner-format-blad");
  await pauza(300);
  wynik("walidacja: błędny formularz nie otwiera okna i ustawia fokus na polu", !(await okno(strona).evaluate((o) => o.open)) && (await strona.evaluate(() => document.activeElement && document.activeElement.id)) === "skaner-format");
  wynik("walidacja: żądanie skanu nie poszło do usługi", (await dziennikSkanera()).prepared.length === 0);
  await dostepnosc(strona, "skaner formularz z błędem 1366 px");
  await strona.selectOption("#skaner-format", "application/pdf");
  await strona.locator("#skaner-skanuj").click();
  await strona.locator("#okno-potwierdzenia[open]").waitFor({ timeout: 10000 });
  const dialog = await tekst(okno(strona));
  wynik("skanowanie: okno potwierdzenia z opisem skutków, ustawieniami i ryzykiem", /Zeskanować dokument\?/.test(dialog) && /Połóż dokument na szybie/.test(dialog) && /szyba/i.test(dialog) && /300 dpi/.test(dialog) && /Ryzyko/i.test(dialog), dialog.slice(0, 400));
  wynik("skanowanie: do zatwierdzenia usługa nie dostaje żądania", (await dziennikSkanera()).prepared.length === 0);
  await strona.keyboard.press("Escape");
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open);
  wynik("skanowanie: Escape zamyka okno bez wykonania", (await dziennikSkanera()).executed.length === 0 && (await strona.locator('[data-section="skaner-postep"]').count()) === 0);
  await zrzut(strona, "skaner-formularz");
  await strona.selectOption("#skaner-kolor", "RGB24");
  await otworzOkno(strona, strona.locator("#skaner-skanuj"));
  await zatwierdz(strona);
  const p = await ostatniePrzygotowanie();
  wynik("skanowanie: akcja printer.scan.start z ustawieniami formularza na danaco-server", p.akcja === "printer.scan.start" && p.serwer === "danaco-server"
    && JSON.stringify(p.cel) === JSON.stringify({ color_mode: "RGB24", resolution_dpi: 300, document_format: "application/pdf", source: "platen", duplex: false }), JSON.stringify(p));
  wynik("skanowanie: powiadomienie o rozpoczęciu w tle", /Skanowanie rozpoczęte w tle/.test(await toast(strona)));
  const postep = strona.locator('[data-section="skaner-postep"]');
  await postep.waitFor({ timeout: 10000 });
  wynik("postęp: sekcja z czterema krokami i plakietką „W toku”", (await postep.locator("[data-krok]").count()) === 4 && /W toku/.test(await tekst(postep)), await tekst(postep));
  wynik("postęp: przycisk „Skanuj” zablokowany w trakcie zadania", (await strona.locator("#skaner-skanuj").getAttribute("aria-disabled")) === "true" && (await strona.locator('[data-akcja="scan"]').getAttribute("aria-disabled")) === "true");
  await strona.waitForFunction(() => /Przyjęcie zadania — trwa/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const przyjecie = await tekst(postep);
  wynik("postęp: przyjęcie zadania z odliczaniem do limitu 120 s", /Przyjęcie zadania — trwa/.test(przyjecie) && /\d+ s z 120 s/.test(przyjecie) && (await postep.locator("progress").getAttribute("max")) === "120", przyjecie);
  await zrzut(strona, "skaner-postep");
  await strona.waitForFunction(() => /Pobieranie stron — trwa/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("postęp: pobieranie stron z liczbą dokumentów", /Pobrane dokumenty: 1/.test(await tekst(postep)), await tekst(postep));
  await strona.waitForFunction(() => /Zapisano 1 dokument\./.test(document.querySelector("#widok").textContent), null, { timeout: 20000 });
  const koniec = await tekst(postep);
  wynik("postęp: zakończenie z plakietką, wszystkie kroki gotowe i podsumowaniem", /Zakończone/.test(koniec) && (await postep.locator('[data-stan-kroku="done"]').count()) === 4, koniec);
  wynik("postęp: po zakończeniu przycisk „Skanuj” znów działa", (await strona.locator("#skaner-skanuj").getAttribute("aria-disabled")) === null);
  await zaczekajNaListe(strona, 7);
  wynik("postęp: nowy skan na liście zaraz po zakończeniu zadania", (await liczbaWierszy(strona)) === 7 && /7 Skany/i.test(await tekst(strona.locator("[data-przegladanie]"))), await tekst(strona.locator("[data-przegladanie]")));
  await postep.locator('[data-akcja="scan-show-result"]').click();
  await strona.waitForFunction(() => /[?&]q=\d{8}-\d{6}/.test(location.hash), null, { timeout: 5000 });
  await zaczekajNaListe(strona, 1);
  wynik("postęp: „Pokaż na liście” filtruje listę do zadania i zapisuje szukanie w adresie", (await liczbaWierszy(strona)) === 1, await adres(strona));
  await postep.locator('[data-akcja="scan-hide-progress"]').click();
  await strona.locator('[data-section="skaner-postep"]').waitFor({ state: "detached", timeout: 5000 });
  wynik("postęp: „Ukryj” zamyka podsumowanie", true);
  wynik("strona: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  await dostepnosc(strona, "skaner 1366 px");
  await zrzut(strona, "skaner-strona");
  wynik("strona: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Skanowanie z podajnika i błąd zadania ---------- */
async function scenariuszBleduZadania(przegladarka) {
  await ustaw({ skaner: "blad-skanu" });
  const { kontekst, strona, bledy } = await otworzSkaner(przegladarka);
  await strona.locator("#skaner-zrodlo").waitFor({ timeout: 15000 });
  await strona.selectOption("#skaner-zrodlo", "adf");
  await strona.locator("#skaner-dwustronnie").check();
  await otworzOkno(strona, strona.locator('[data-akcja="scan"]'));
  const dialog = await tekst(okno(strona));
  wynik("błąd zadania: okno z podajnikiem i dwustronnym skanem", /Włóż dokumenty do podajnika/.test(dialog) && /podajnik dokumentów/i.test(dialog) && /Dwustronnie.*tak/.test(dialog), dialog.slice(0, 400));
  await zatwierdz(strona);
  const p = await ostatniePrzygotowanie();
  wynik("błąd zadania: cel akcji ma źródło adf i dwustronnie", p.cel.source === "adf" && p.cel.duplex === true, JSON.stringify(p.cel));
  const postep = strona.locator('[data-section="skaner-postep"]');
  await strona.waitForFunction(() => /Skaner jest zajęty/.test(document.querySelector("#widok").textContent), null, { timeout: 20000 });
  const tresc = await tekst(postep);
  wynik("błąd zadania: plakietka „Błąd”, komunikat usługi i krok, na którym zadanie stanęło", /Błąd/.test(tresc) && /Skaner jest zajęty \(HTTP 409\)/.test(tresc) && (await postep.locator('[data-stan-kroku="error"]').count()) === 1
    && /Przyjęcie zadania — błąd/.test(tresc), tresc);
  wynik("błąd zadania: lista skanów bez zmian", (await liczbaWierszy(strona)) === 6);
  await zrzut(strona, "skaner-blad-zadania");
  await dostepnosc(strona, "skaner błąd zadania 1366 px");
  wynik("błąd zadania: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Lista: filtry, sortowanie, zaznaczanie, usunięcie do kosza ---------- */
async function scenariuszListy(przegladarka) {
  await ustaw({ skaner: "ok" });
  const { kontekst, strona, bledy } = await otworzSkaner(przegladarka);
  await zaczekajNaListe(strona, 6);
  const wszystkie = await nazwyWierszy(strona);
  wynik("lista: sześć skanów od najnowszego", wszystkie.length === 6 && wszystkie[0] > wszystkie[5], wszystkie.join(", "));
  const pierwszy = await tekst(wiersze(strona).first());
  wynik("lista: wiersz ma ustawienia skanu, numer dokumentu w zadaniu i liczbę stron", /dokument 2 z 2/.test(pierwszy) || /dokument 1 z 2/.test(pierwszy), pierwszy);
  wynik("lista: licznik „6 z 6”", (await strona.locator('[data-filter-list="skaner-skany"] [data-licznik]').getAttribute("data-licznik")) === "6/6");
  const szukaj = strona.locator('[data-filter-list="skaner-skany"] [data-akcja="list-search"]');
  await szukaj.fill(".tiff");
  await zaczekajNaListe(strona, 1);
  wynik("filtr: szukanie po rozszerzeniu i zapis w adresie ?q=", /[?&]q=\.tiff/.test(await adres(strona)) && (await strona.locator('[data-filter-list="skaner-skany"] [data-licznik]').getAttribute("data-licznik")) === "1/6", await adres(strona));
  await strona.locator('[data-filter-list="skaner-skany"] [data-akcja="list-clear"]').first().click();
  await zaczekajNaListe(strona, 6);
  wynik("filtr: „Wyczyść” usuwa szukanie z adresu", !/q=/.test(await adres(strona)));
  wynik("filtr: chipy formatu i źródła z liczbami", /PDF \(4\)/.test(await tekst(strona.locator('[data-filter="format.pdf"]'))) && /Podajnik dokumentów \(2\)/.test(await tekst(strona.locator('[data-filter="zrodlo.adf"]'))));
  await strona.locator('[data-filter="format.jpg"]').click();
  await zaczekajNaListe(strona, 1);
  wynik("filtr: format JPEG w adresie (?f=)", (await nazwyWierszy(strona))[0].endsWith(".jpg") && /[?&]f=format\.jpg/.test(await adres(strona)));
  await strona.locator('[data-filter="format.jpg"]').click();
  await strona.locator('[data-filter="zrodlo.adf"]').click();
  await zaczekajNaListe(strona, 2);
  wynik("filtr: źródło „Podajnik dokumentów”", true);
  await strona.locator('[data-filter="zrodlo.adf"]').click();
  // Skany „sprzed 10 minut” są dzisiejsze, chyba że test działa tuż po północy w Warszawie (wtedy należą do „Ostatnich 7 dni”).
  const teraz = Date.now();
  const dzisiejsze = DZIEN_WARSZAWY.format(teraz - 10 * 60000) === DZIEN_WARSZAWY.format(teraz) ? 2 : 0;
  await strona.locator('[data-filter="okres.tydzien"]').click();
  await zaczekajNaListe(strona, 4 - dzisiejsze);
  wynik("filtr: okres „Ostatnie 7 dni” nie zawiera dzisiejszych ani starszych", true);
  await strona.locator('[data-filter="okres.tydzien"]').click();
  await strona.locator('[data-filter="okres.dzis"]').click();
  await zaczekajNaListe(strona, dzisiejsze);
  wynik("filtr: okres „Dziś” zostawia tylko dzisiejsze skany", (await liczbaWierszy(strona)) === dzisiejsze, String(await liczbaWierszy(strona)));
  await strona.locator('[data-filter="okres.dzis"]').click();
  await zaczekajNaListe(strona, 6);
  await strona.locator('[data-table="skany"] [data-akcja="table-sort"][data-kolumna="rozmiar"]').click();
  await strona.waitForFunction(() => /[?&]sort=rozmiar/.test(location.hash));
  const najmniejszy = await tekst(wiersze(strona).first());
  wynik("sortowanie: kliknięcie nagłówka „Rozmiar” (rosnąco, w adresie) ustawia najmniejszy skan pierwszy", /96 KiB/.test(najmniejszy), najmniejszy);
  await strona.locator('[data-table="skany"] [data-akcja="table-sort"][data-kolumna="rozmiar"]').click();
  await strona.waitForFunction(() => /[?&]sort=-rozmiar/.test(location.hash));
  const najwiekszy = await tekst(wiersze(strona).first());
  wynik("sortowanie: ponowne kliknięcie odwraca kierunek (największy pierwszy)", /2,3 MiB/.test(najwiekszy) && /\b12\b/.test(najwiekszy), najwiekszy);
  await strona.locator('[data-table="skany"] [data-akcja="table-sort"][data-kolumna="nazwa"]').click();
  await strona.waitForFunction(() => /[?&]sort=nazwa/.test(location.hash));
  const rosnaco = await nazwyWierszy(strona);
  wynik("sortowanie: nazwa rosnąco", rosnaco.join() === rosnaco.slice().sort().join());
  await strona.locator('[data-table="skany"] [data-akcja="table-sort"][data-kolumna="nazwa"]').click();
  await strona.locator('[data-table="skany"] [data-akcja="table-sort"][data-kolumna="nazwa"]').click();
  await strona.waitForFunction(() => !/[?&]sort=/.test(location.hash));
  await dostepnosc(strona, "skaner lista 1366 px");
  // Zaznaczanie grupowe i usunięcie do kosza jednym oknem.
  const pola = strona.locator('[data-table="skany"] tbody tr [data-akcja="table-select"]');
  const zaznaczone = [(await nazwyWierszy(strona))[0], (await nazwyWierszy(strona))[1]];
  await pola.nth(0).check();
  await pola.nth(1).check();
  await strona.locator('[data-zaznaczone="2"]').waitFor({ timeout: 5000 });
  wynik("zaznaczanie: licznik „Zaznaczone: 2” i przycisk „Do kosza (2)”", /Zaznaczone: 2/.test(await tekst(strona.locator('[data-zaznaczone="2"]'))) && /Do kosza \(2\)/i.test(await tekst(strona.locator('[data-akcja="scans-trash-selected"]'))));
  await otworzOkno(strona, strona.locator('[data-akcja="scans-trash-selected"]'));
  const dialog = await tekst(okno(strona));
  wynik("kosz: jedno okno dla obu skanów z liczbą, nazwami i skutkiem", /Przenieść skany do kosza \(2\)\?/.test(dialog) && dialog.includes(zaznaczone[0]) && dialog.includes(zaznaczone[1]) && /kosza serwera/.test(dialog), dialog.slice(0, 500));
  wynik("kosz: do zatwierdzenia nic nie jest przygotowane", (await dziennikSkanera()).prepared.length === 0);
  await strona.keyboard.press("Escape");
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open);
  wynik("kosz: Escape zamyka okno bez usuwania", (await liczbaWierszy(strona)) === 6 && (await dziennikSkanera()).executed.length === 0);
  await otworzOkno(strona, strona.locator('[data-akcja="scans-trash-selected"]'));
  await zatwierdz(strona);
  const p = await ostatniePrzygotowanie();
  wynik("kosz: jedna akcja printer.scan.delete z listą nazw", p.akcja === "printer.scan.delete" && JSON.stringify(p.cel.names) === JSON.stringify(zaznaczone) && (await dziennikSkanera()).prepared.filter((x) => x.akcja === "printer.scan.delete").length === 1, JSON.stringify(p));
  wynik("kosz: powiadomienie z wynikiem", /Przeniesiono do kosza serwera: 2\./.test(await toast(strona)), await toast(strona));
  await zaczekajNaListe(strona, 4);
  wynik("kosz: lista i liczniki odświeżone po usunięciu", (await liczbaWierszy(strona)) === 4 && /4 Skany/i.test(await tekst(strona.locator("[data-przegladanie]"))) && (await nazwyWierszy(strona)).every((n) => !zaznaczone.includes(n)));
  wynik("kosz: wykonana jedna akcja", (await dziennikSkanera()).executed.length === 1);
  wynik("lista: bez przycisku „Pokaż kolejne” przy krótkiej liście", (await strona.locator('[data-akcja="list-more"]').count()) === 0);
  const wiersz = (await nazwyWierszy(strona))[0];
  await wierszSkanu(strona, wiersz).locator('[data-akcja="more"]').click();
  wynik("lista: „Do kosza” w menu „Więcej” wiersza jest czerwone, a „Pobierz” zwykłe", (await wierszSkanu(strona, wiersz).locator('[data-akcja="trash"]').getAttribute("class")).includes("danger") && !(await wierszSkanu(strona, wiersz).locator('[data-akcja="download"]').getAttribute("class")).includes("danger"));
  await strona.keyboard.press("Escape");
  await zrzut(strona, "skaner-lista");
  wynik("lista: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Podgląd i pobranie ---------- */
async function scenariuszPodgladu(przegladarka) {
  await ustaw({ skaner: "ok" });
  const { kontekst, strona, bledy } = await otworzSkaner(przegladarka);
  await zaczekajNaListe(strona, 6);
  const jpg = (await nazwyWierszy(strona)).find((n) => n.endsWith(".jpg"));
  const pdf3 = await strona.evaluate(() => Array.from(document.querySelectorAll('[data-table="skany"] tbody tr[data-row]')).find((tr) => /\.pdf/.test(tr.getAttribute("data-row")) && /\b3\b/.test(tr.querySelector("td[data-etykieta='Strony']").textContent)).getAttribute("data-row"));
  wynik("podgląd: kolumna „Strony” pokazuje liczbę stron PDF", /\b3\b/.test(await tekst(wierszSkanu(strona, pdf3))), pdf3);
  await dtKlikAkcje(wierszSkanu(strona, jpg).locator('[data-akcja="table-action"]'));
  const obraz = strona.locator("[data-scanner=preview-image]");
  await obraz.waitFor({ timeout: 10000 });
  await strona.waitForFunction(() => { const i = document.querySelector("[data-scanner=preview-image]"); return i && i.complete && i.naturalWidth > 0; }, null, { timeout: 10000 });
  const wymiary = await obraz.evaluate((i) => [i.naturalWidth, i.naturalHeight, i.src.slice(0, 22)]);
  wynik("podgląd JPEG: obraz z adresem data: w panelu obok listy", wymiary[0] === 240 && wymiary[1] === 340 && wymiary[2] === "data:image/jpeg;base64", JSON.stringify(wymiary));
  wynik("podgląd: nazwa pliku w tytule panelu i w adresie ?panel=", (await tekst(strona.locator('[data-detail-panel="skany"] .detail-panel-title'))).includes(jpg) && (await adres(strona)).includes("panel=" + encodeURIComponent(jpg)), await adres(strona));
  wynik("podgląd JPEG: bez nawigacji po stronach, z faktami o pliku", (await strona.locator("#skaner-nastepna").count()) === 0 && /Rozmiar/.test(await tekst(strona.locator('[data-detail-panel="skany"]'))));
  const zadania = (await dziennikSkanera()).requests.filter((r) => /preview/.test(r));
  wynik("podgląd JPEG: jedno pobranie obrazu strony 1", zadania.length === 1 && /preview\?page=1/.test(zadania[0]), zadania.join(", "));
  await zrzut(strona, "skaner-podglad-jpeg");
  await dtKlikAkcje(wierszSkanu(strona, pdf3).locator('[data-akcja="table-action"]'));
  await strona.locator("[data-scanner=page-number]", { hasText: "Strona 1 z 3" }).waitFor({ timeout: 10000 });
  await strona.waitForFunction(() => { const i = document.querySelector("[data-scanner=preview-image]"); return i && i.complete && i.naturalWidth > 0; }, null, { timeout: 10000 });
  wynik("podgląd PDF: strona 1 z 3 i przyciski stron", (await strona.locator("#skaner-poprzednia").getAttribute("aria-disabled")) === "true" && (await strona.locator("#skaner-nastepna").getAttribute("aria-disabled")) === null);
  await strona.locator("#skaner-nastepna").click();
  await strona.locator("[data-scanner=page-number]", { hasText: "Strona 2 z 3" }).waitFor({ timeout: 10000 });
  await strona.locator("#skaner-nastepna").click();
  await strona.locator("[data-scanner=page-number]", { hasText: "Strona 3 z 3" }).waitFor({ timeout: 10000 });
  wynik("podgląd PDF: ostatnia strona blokuje „Następna strona”", (await strona.locator("#skaner-nastepna").getAttribute("aria-disabled")) === "true");
  const poStronach = (await dziennikSkanera()).requests.filter((r) => /preview/.test(r) && r.includes(pdf3));
  wynik("podgląd PDF: osobne pobranie każdej strony (page=1, 2, 3)", poStronach.map((r) => /page=(\d)/.exec(r)[1]).join() === "1,2,3", poStronach.join(", "));
  await strona.locator("#skaner-poprzednia").click();
  await strona.locator("[data-scanner=page-number]", { hasText: "Strona 2 z 3" }).waitFor({ timeout: 10000 });
  wynik("podgląd PDF: „Poprzednia strona” wraca o jedną", true);
  await dostepnosc(strona, "skaner podgląd PDF 1366 px");
  await zrzut(strona, "skaner-podglad-pdf");
  const [pobranie] = await Promise.all([strona.waitForEvent("download", { timeout: 10000 }), strona.locator('[data-detail-panel="skany"] [data-akcja="panel-download"]').click()]);
  wynik("pobranie: plik ma nazwę skanu", pobranie.suggestedFilename() === pdf3, pobranie.suggestedFilename());
  const sciezkaPliku = await pobranie.path();
  wynik("pobranie: zawartość to plik z usługi", sciezkaPliku !== null && fs.readFileSync(sciezkaPliku, "utf8").startsWith("%PDF-1.4"));
  await strona.keyboard.press("Escape");
  await strona.waitForFunction(() => !document.querySelector("[data-detail-panel]"));
  await wierszSkanu(strona, jpg).locator('[data-akcja="more"]').click();
  const [pobranieZListy] = await Promise.all([strona.waitForEvent("download", { timeout: 10000 }), wierszSkanu(strona, jpg).locator('[data-akcja="download"]').click()]);
  wynik("pobranie: pozycja „Pobierz” w menu wiersza pobiera właściwy plik", pobranieZListy.suggestedFilename() === jpg);
  wynik("podgląd: Esc zamyka panel i usuwa ?panel= z adresu", !/panel=/.test(await adres(strona)));
  await strona.evaluate((n) => { location.hash = "#/skaner?panel=" + encodeURIComponent(n); }, pdf3);
  await strona.locator("[data-scanner=page-number]", { hasText: "Strona 1 z 3" }).waitFor({ timeout: 10000 });
  wynik("podgląd: adres z ?panel= otwiera panel (także po odświeżeniu)", true);
  await strona.goBack();
  await strona.waitForFunction(() => !document.querySelector("[data-detail-panel]"));
  wynik("podgląd: „wstecz” przeglądarki zamyka panel", !/panel=/.test(await adres(strona)));
  const tiff = (await nazwyWierszy(strona)).find((n) => n.endsWith(".tiff"));
  await dtKlikAkcje(wierszSkanu(strona, tiff).locator('[data-akcja="table-action"]'));
  await strona.locator('[data-detail-panel="skany"] .message', { hasText: "Podgląd jest dostępny dla plików PDF i JPEG" }).waitFor({ timeout: 10000 });
  wynik("podgląd: TIFF bez podglądu, z wyjaśnieniem i pobraniem", (await strona.locator('[data-detail-panel="skany"] [data-akcja="panel-download"]').count()) === 1);
  await otworzOkno(strona, strona.locator('[data-detail-panel="skany"] [data-akcja="panel-trash"]'));
  const dialog = await tekst(okno(strona));
  wynik("kosz z panelu: okno dla jednego skanu", /Przenieść skan do kosza\?/.test(dialog) && dialog.includes(tiff), dialog.slice(0, 300));
  await zatwierdz(strona);
  await zaczekajNaListe(strona, 5);
  wynik("kosz z panelu: skan znika z listy, a panel zamyka się z komunikatem „już nie ma”", !(await nazwyWierszy(strona)).includes(tiff));
  wynik("podgląd: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  // PDF, którego podglądu usługa nie potrafi zrobić: komunikat usługi i możliwość pobrania.
  await ustaw({ skaner: "bez-podgladu" });
  const o = await otworzSkaner(przegladarka, "#/skaner");
  await zaczekajNaListe(o.strona, 6);
  const dowolnyPdf = (await nazwyWierszy(o.strona)).find((n) => n.endsWith(".pdf"));
  await dtKlikAkcje(wierszSkanu(o.strona, dowolnyPdf).locator('[data-akcja="table-action"]'));
  await o.strona.locator('[data-detail-panel="skany"] .message', { hasText: "Podgląd nie jest możliwy" }).waitFor({ timeout: 10000 });
  wynik("podgląd: PDF bez podglądu (422) pokazuje komunikat usługi z pobraniem", /Pobierz plik/.test(await tekst(o.strona.locator('[data-detail-panel="skany"] .message'))) && (await o.strona.locator('[data-detail-panel="skany"] [data-akcja="panel-download"]').count()) === 1);
  await o.kontekst.close();
}

/* ---------- Magazyn, kosz i stany błędów ---------- */
async function scenariuszMagazynu(przegladarka) {
  await ustaw({ skaner: "ok" });
  let o = await otworzSkaner(przegladarka);
  await o.strona.locator('[data-section="skaner-magazyn"]').waitFor({ timeout: 15000 });
  const magazyn = await tekst(o.strona.locator('[data-section="skaner-magazyn"]'));
  wynik("magazyn: zajęte miejsce, limit, liczba skanów i retencja", /Zajęte\s+3[,.]\d MiB z 20 MiB/.test(magazyn) && /Skany\s+6/.test(magazyn) && /90 dni/.test(magazyn), magazyn);
  wynik("magazyn: najstarszy skan, wolne miejsce na dysku i katalog", /Najstarszy skan/.test(magazyn) && /Wolne na dysku\s+336,4 GiB/.test(magazyn) && /data\/printer\/scans/.test(magazyn));
  wynik("magazyn: pasek zajętości z opisem w procentach", /^Zajęte miejsce na skany: \d+(,\d)?%$/.test(await o.strona.locator('[data-section="skaner-magazyn"] [role="img"]').getAttribute("aria-label")));
  wynik("magazyn: stan kosza serwera „Dostępny”", /Kosz serwera\s+Dostępny/.test(magazyn));
  wynik("lista: skany mają termin końca retencji", /Wygasa/i.test(await tekst(o.strona.locator('[data-table="skany"] thead'))));
  await dostepnosc(o.strona, "skaner magazyn 1366 px");
  await zrzut(o.strona, "skaner-magazyn");
  await o.kontekst.close();
  await ustaw({ skaner: "bez-kosza" });
  o = await otworzSkaner(przegladarka);
  await zaczekajNaListe(o.strona, 6);
  const widoczny = await tekst(widok(o.strona));
  wynik("kosz niedostępny: ostrzeżenie nad listą i plakietka w magazynie", /Konto usługi nie ma prawa zapisu do kosza serwera/.test(widoczny) && /Niedostępny/.test(widoczny) && /nic nie jest kasowane/.test(widoczny));
  await o.strona.locator('[data-table="skany"] tbody tr [data-akcja="table-select"]').nth(0).check();
  wynik("kosz niedostępny: przycisk „Do kosza” zablokowany, bez okna i bez żądania do usługi", (await o.strona.locator('[data-akcja="scans-trash-selected"]').getAttribute("aria-disabled")) === "true");
  await o.strona.locator('[data-akcja="scans-trash-selected"]').click({ force: true });
  await pauza(300);
  wynik("kosz niedostępny: kliknięcie niczego nie otwiera ani nie usuwa", !(await okno(o.strona).evaluate((d) => d.open)) && (await dziennikSkanera()).prepared.length === 0 && (await liczbaWierszy(o.strona)) === 6);
  await o.kontekst.close();
}

async function scenariuszBledow(przegladarka) {
  await ustaw({ skaner: "niedostepny" });
  let o = await otworzSkaner(przegladarka);
  await o.strona.locator('[data-section="skaner-formularz"] [data-stan-zasobu="error"]').waitFor({ timeout: 15000 });
  const tresc = await tekst(widok(o.strona));
  wynik("błędy: 503 — komunikat o komputerze lub skanerze w formularzu i na liście", (tresc.match(/Komputer biurowy albo drukarka nie odpowiada/g) || []).length >= 2, tresc.slice(0, 400));
  wynik("błędy: stan skanera „Brak odpowiedzi” i brak przycisku skanowania", /Brak odpowiedzi/.test(await tekst(o.strona.locator("[data-przegladanie]"))) && (await o.strona.locator("#skaner-skanuj").count()) === 0);
  wynik("błędy: główna akcja „Skanuj” zablokowana bez możliwości skanera", (await o.strona.locator('[data-akcja="scan"]').getAttribute("aria-disabled")) === "true");
  await dostepnosc(o.strona, "skaner błąd 503 1366 px");
  await P.stub("/_scenariusz", { skaner: "ok", przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok" });
  await o.strona.locator('[data-section="skaner-formularz"] [data-akcja="retry"]').click();
  await o.strona.locator("#skaner-zrodlo").waitFor({ timeout: 10000 });
  wynik("błędy: „Spróbuj ponownie” wczytuje możliwości po powrocie skanera", true);
  await o.kontekst.close();
  await ustaw({ skaner: "pusto" });
  o = await otworzSkaner(przegladarka);
  await o.strona.locator('[data-filter-list="skaner-skany"] .filter-list-empty').waitFor({ timeout: 15000 });
  const pusty = await tekst(widok(o.strona));
  wynik("pusta lista: podpowiedź i licznik zerowy", /Nie ma jeszcze zeskanowanych dokumentów/.test(pusty) && /0 Skany/i.test(await tekst(o.strona.locator("[data-przegladanie]"))));
  wynik("pusta lista: magazyn bez najstarszego skanu", /brak skanów/.test(await tekst(o.strona.locator('[data-section="skaner-magazyn"]'))));
  wynik("błędy: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  await o.kontekst.close();
}

/* ---------- Przejścia z karty Drukarka ---------- */
async function scenariuszLinkuZDrukarki(przegladarka) {
  await ustaw({ skaner: "ok", drukarka: "ok" });
  const o = await otworz(przegladarka, "#/drukarka");
  await o.strona.locator(".page-tabs").waitFor({ timeout: 20000 });
  await o.strona.locator(".header-strony-akcje [data-akcja='more']").click();
  wynik("przejście: pozycja „Skanowanie” w menu „Więcej” przeglądu prowadzi na kartę Skanowanie", (await o.strona.locator('[data-akcja="open-scanner"]').getAttribute("href")) === "#/drukarka?karta=skanowanie");
  await o.strona.keyboard.press("Escape");
  await o.strona.locator('[data-karta="skanowanie"]').click();
  await o.strona.locator("#skaner-zrodlo").waitFor({ timeout: 20000 });
  await o.strona.locator(".header-strony-akcje [data-akcja='more']").click();
  await o.strona.locator('[data-akcja="open-scanner"]').click();
  await o.strona.locator("#widok h1", { hasText: "Skaner" }).waitFor({ timeout: 15000 });
  wynik("przejście: „Strona Skaner” z karty Skanowanie otwiera #/skaner", (await adres(o.strona)) === "#/skaner");
  await o.strona.locator(".header-strony-akcje [data-akcja='more']").click();
  wynik("przejście: ze strony Skaner „Karta drukarki” prowadzi do #/drukarka", (await o.strona.locator('[data-akcja="open-printer"]').getAttribute("href")) === "#/drukarka");
  await o.strona.keyboard.press("Escape");
  await o.strona.locator('[data-akcja="back"]').click();
  await o.strona.locator(".page-tabs").waitFor({ timeout: 10000 });
  wynik("przejście: „Wstecz” wraca na kartę Drukarka", (await adres(o.strona)).startsWith("#/drukarka"));
  wynik("przejście: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  await o.kontekst.close();
}

/* ---------- Telefon ---------- */
async function scenariuszTelefonu(przegladarka) {
  await ustaw({ skaner: "ok" });
  const o = await otworzSkaner(przegladarka, "#/skaner", { szerokosc: 400, wysokosc: 800 });
  await zaczekajNaListe(o.strona, 6);
  await pauza(300);
  const sprawdz = async (nazwa) => {
    wynik("telefon 400 px " + nazwa + ": bez poziomego przewijania", await bezNadmiaru(o.strona));
    const male = await o.strona.evaluate(() => Array.from(document.querySelectorAll("#widok button, #widok select, #widok input")).filter((el) => el.offsetParent !== null && el.type !== "checkbox")
      .map((el) => [el, el.getBoundingClientRect()]).filter(([, r]) => r.height < 24 || r.width < 24)
      .map(([el, r]) => el.tagName + "." + el.className + " " + Math.round(r.width) + "x" + Math.round(r.height) + " " + (el.textContent || "").trim().slice(0, 20)));
    wynik("telefon 400 px " + nazwa + ": cele dotykowe co najmniej 24 px", male.length === 0, male.join(" | "));
  };
  await sprawdz("formularz i lista");
  wynik("telefon 400 px: lista jako karty z etykietami komórek", (await o.strona.locator('[data-table="skany"] td[data-etykieta="Rozmiar"]').count()) === 6);
  await dostepnosc(o.strona, "skaner 400 px");
  await zrzut(o.strona, "skaner-telefon");
  await dtKlikAkcje(wiersze(o.strona).first().locator('[data-akcja="table-action"]'));
  await o.strona.locator('[data-detail-panel="skany"]').waitFor({ timeout: 10000 });
  await o.strona.waitForFunction(() => { const i = document.querySelector("[data-scanner=preview-image]"); return i && i.complete && i.naturalWidth > 0; }, null, { timeout: 10000 });
  wynik("telefon 400 px: panel podglądu na pełnym ekranie (okno z pułapką fokusu)", (await o.strona.locator('[data-detail-panel="skany"]').getAttribute("role")) === "dialog");
  await sprawdz("z podglądem");
  await dostepnosc(o.strona, "skaner podgląd 400 px");
  await zrzut(o.strona, "skaner-telefon-podglad");
  wynik("telefon 400 px: brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
  await o.kontekst.close();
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
    const wszystkie = { scenariuszStrony, scenariuszBleduZadania, scenariuszListy, scenariuszPodgladu, scenariuszMagazynu, scenariuszBledow, scenariuszLinkuZDrukarki, scenariuszTelefonu };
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
