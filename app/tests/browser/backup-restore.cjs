// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze strony Przywracanie (`#/przywracanie`) i bloków obszaru Kopie zapasowe w prawdziwej przeglądarce na serwerze próbnym API z mockiem `stub-backup-restore.cjs`:
// pakiet na żądanie i temat Utrzymanie w nawigacji, karta Kopie (zadania z „Uruchom kopię teraz”, źródła, macierz dni, oś czasu z filtrami w adresie), Przeglądanie
// (katalogi, podgląd z ukrytymi sekretami, porównanie z obecnym plikiem, zaznaczanie wielu wpisów i jedno okno przywracania), obraz maszyny (otwieranie punktu, przywracanie na miejsce),
// Szukanie we wszystkich kopiach, Historia, bloki w obszarze Kopie zapasowe, błąd z ponowieniem, telefon 400 px i axe-core.
// Tabele to `data-table` (br-zadania, br-zrodla, br-punkty, br-wpisy|<punkt>|<epoka>, br-wyniki|<punkt>|<epoka>, br-historia), sekcje `data-section`.
// Uruchomienie: node backup-restore.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");
const { pomoce } = require("./config-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, licznik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc } = P;
const dane = JSON.parse(fs.readFileSync(path.join(katalog, "backup-restore.json"), "utf8"));
const widok = (strona) => strona.locator("#widok");
const SERWER = "danaco-nexus";
const VEEAM_PUNKT = "veeam:816bb4df-d6d7-478b-b34a-1150ac0e7861";
const WPISY = '[data-table^="br-wpisy"]';
const PUNKTY = '[data-table="br-punkty"]';
const punktZrodla = (zrodlo, indeks = 0) => dane.points.points.filter((p) => p.source === zrodlo)[indeks];
const adres = (karta, parametry = {}) => {
  const p = new URLSearchParams({ ...(karta && karta !== "kopie" ? { karta } : {}), ...parametry });
  return "#/przywracanie" + (p.toString() ? "?" + p.toString() : "");
};
const wpis = (strona, sciezka) => strona.locator(`${WPISY} tr[data-row="${sciezka}"]`);
const wpisPrefiks = (strona, prefiks) => strona.locator(`${WPISY} tr[data-row^="${prefiks}"]`).first();
const wierszePunktow = (strona) => strona.locator(`${PUNKTY} tr[data-row]`);
/* Oś czasu pokazuje 10 punktów, a wspólne „Pokaż kolejne” (`data-wiecej`) odsłania resztę. */
async function kopieRozwinPunkty(strona) {
  const wiecej = strona.locator('[data-wiecej^="br-punkty"]');
  for (let i = 0; i < 20 && (await wiecej.count()) > 0; i += 1) await wiecej.first().click();
}
/* Czynność z menu „⋯” wiersza tabeli (np. „br-podglad”, „br-porownaj”). */
async function zMenu(wiersz, akcja) {
  await wiersz.locator('[data-akcja="more"]').click();
  await wiersz.locator(`[data-akcja="${akcja}"]`).click();
}

async function czekajBezLadowania(strona) {
  await strona.waitForFunction(() => !document.querySelector('#widok [data-stan-zasobu="loading"]'), null, { timeout: 20000 });
}

async function otworzStrone(przegladarka, trasa, opcje) {
  const o = await otworz(przegladarka, trasa, opcje);
  await o.strona.locator(".page-tabs").waitFor({ timeout: 20000 });
  await czekajBezLadowania(o.strona);
  return o;
}

async function otworzOkno(strona, przycisk) {
  await przycisk.click();
  await strona.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
}

async function wykonajWOknie(strona) {
  await strona.locator("#okno-wykonaj").click();
  await strona.locator("#okno-zamknij-koncowe").waitFor({ timeout: 15000 });
  const tresc = await tekst(strona.locator("#okno-akcji"));
  await strona.locator("#okno-zamknij-koncowe").click();
  await strona.waitForFunction(() => !document.querySelector("#okno-akcji").open);
  return tresc;
}

const url = (strona) => decodeURIComponent(strona.url().split("#")[1] || "");

/* ---------- Karta Kopie ---------- */
async function scenariuszKopii(przegladarka) {
  await ustaw({ br_montowanie: true });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, adres("kopie"));
  wynik("kopie: nagłówek i tytuł strony", (await strona.locator("h1").textContent()).trim() === "Przywracanie" && (await strona.title()).includes("Przywracanie · Kopie"), await strona.title());
  const karty = await strona.locator(".page-tabs-tab").allInnerTexts();
  wynik("kopie: cztery karty z etykietami do trzech słów", karty.join("|") === "Kopie|Przeglądanie|Szukanie|Historia" && karty.every((k) => k.split(/\s+/).length <= 3), karty.join("|"));
  wynik("kopie: bieżąca karta oznaczona aria-current", (await strona.locator('.page-tabs-tab[aria-current="page"]').innerText()) === "Kopie");
  await strona.locator("#przycisk-panelu").click();
  const pozycja = strona.locator('#panel-nawigacji a[href="#/przywracanie"]').first();
  await pozycja.waitFor({ timeout: 5000 });
  wynik("nawigacja: „Przywracanie” w temacie Utrzymanie panelu", (await strona.locator('.navigation-panel-temat[data-temat="maintenance"] a[href="#/przywracanie"]').count()) === 1);
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "hidden", timeout: 5000 });
  const liczby = await tekst(strona.locator(".statistics"));
  wynik("kopie: liczby (punkty, ostatnia kopia, zajęte miejsce, zadania z błędem)", /punkty kopii/i.test(liczby) && /ostatnia kopia/i.test(liczby) && /zajęte miejsce/i.test(liczby) && /1 zadania z błędem/i.test(liczby), liczby);
  const zadania = await tekst(strona.locator('[data-section="br-zadania"]'));
  const uruchom = strona.locator('[data-section="br-zadania"] [data-akcja="br-uruchom"][data-zadanie="danaco-aio-kopia.timer"]');
  wynik("zadania kopii: zadanie z błędem pokazuje przyczynę i przycisk uruchomienia", /danaco-aio-kopia/.test(zadania) && /kod wyjścia 3/.test(zadania) && (await uruchom.count()) === 1, zadania.slice(0, 300));
  wynik("zadania kopii: zadania spoza kopii nie są na liście", !/danaco-kosz-czysc/.test(zadania));
  const zrodla = await tekst(strona.locator('[data-section="br-zrodla"]'));
  wynik("źródła: obraz maszyny i kopie plikowe z formatem i retencją", /Obraz maszyny \(Veeam\)/.test(zrodla) && /Baza Danaco AiO/.test(zrodla) && /Nextcloud danaco-core/.test(zrodla) && /pg_dump -Fc/.test(zrodla) && /retencja/i.test(zrodla), zrodla.slice(0, 300));
  wynik("źródła: obraz maszyny bez uruchamiania (zadaniem zarządza portal)", /portal kopii/.test(await tekst(strona.locator('[data-table="br-zrodla"] tr[data-row="veeam"]'))));
  const macierz = strona.locator('[data-klucz="br|macierz"] table');
  wynik("oś czasu: macierz 14 dni ze źródłem w każdym wierszu", (await macierz.locator("thead th").count()) === 15 && (await macierz.locator("tbody tr").count()) === 4, String(await macierz.locator("tbody tr").count()));
  wynik("oś czasu: dni w macierzy mają kropkę przy istniejącej kopii i kreskę przy braku", (await macierz.locator('td[data-kopia="tak"]').count()) >= 10 && (await macierz.locator('td[data-kopia="nie"]').count()) >= 10);
  await kopieRozwinPunkty(strona);
  const wszystkie = await wierszePunktow(strona).count();
  wynik("oś czasu: punkty w tabeli od najnowszego", wszystkie >= 5, String(wszystkie));
  const pierwszyPunkt = await tekst(wierszePunktow(strona).first());
  wynik("oś czasu: punkt z godziną, typem i rozmiarem", /\d{1,2}:\d{2}/.test(pierwszyPunkt) && /(pełna|przyrostowa|pliki|katalog|obraz)/i.test(pierwszyPunkt) && /\d\s?(B|KiB|MiB|GiB|KB|MB|GB|kB)|przesłano/.test(pierwszyPunkt), pierwszyPunkt);
  const uszkodzony = strona.locator(`${PUNKTY} tr[data-row="veeam:dead0000-9679-4a79-938e-2e8b3bc149fc"]`);
  wynik("oś czasu: uszkodzony punkt obrazu jest oznaczony i nie ma przeglądania", /Uszkodzony/.test(await tekst(uszkodzony)) && /Nie do przeglądania/.test(await tekst(uszkodzony)));
  await strona.locator('select[data-klucz="br|filtr|zrodlo"]').selectOption("aio-baza");
  await czekajBezLadowania(strona);
  const poZrodle = await wierszePunktow(strona).count();
  wynik("filtr źródła: zostają tylko kopie tego źródła, a wybór jest w adresie", poZrodle === 5 && url(strona).includes("zrodlo=aio-baza") && poZrodle < wszystkie, poZrodle + " / " + wszystkie + " / " + url(strona));
  await strona.locator('select[data-klucz="br|filtr|okres"]').selectOption("7");
  wynik("filtr okresu: 7 dni w adresie", url(strona).includes("okres=7"), url(strona));
  await strona.locator('input[data-klucz="br|filtr|q"]').fill("nie-ma-takiej-kopii");
  await strona.locator(`${PUNKTY} .data-table-empty`).waitFor({ timeout: 5000 });
  wynik("filtr tekstu: brak wyników mówi to wprost, tekst w adresie (?q=)", /Żadna kopia nie pasuje do filtrów/.test(await tekst(widok(strona))) && url(strona).includes("q=nie-ma-takiej-kopii"), url(strona));
  await strona.locator('a[data-klucz="br|filtr|wyczysc"]').click();
  await czekajBezLadowania(strona);
  for (let i = 0; i < 40 && (await wierszePunktow(strona).count()) !== wszystkie; i += 1) {
    await kopieRozwinPunkty(strona);
    await strona.waitForTimeout(150);
  }
  await strona.waitForFunction((n) => document.querySelectorAll('[data-table="br-punkty"] tr[data-row]').length === n, wszystkie, { timeout: 10000 }).catch(() => null);
  wynik("filtry: „Wyczyść filtry” przywraca pełną oś czasu", (await wierszePunktow(strona).count()) === wszystkie && !url(strona).includes("zrodlo="), (await wierszePunktow(strona).count()) + " / " + wszystkie + " / " + url(strona));
  await dtKlikAkcje(uruchom);
  await strona.locator("#okno-akcji[open] #okno-wykonaj").waitFor({ timeout: 10000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("uruchom kopię teraz: istniejąca akcja zadania z oknem potwierdzenia", przygotowanie && przygotowanie.akcja === "uruchom-zadanie-teraz" && przygotowanie.cel.jednostka === "danaco-aio-kopia.timer" && /Uruchomić zadanie teraz/.test(await tekst(strona.locator("#okno-akcji"))), JSON.stringify(przygotowanie));
  await strona.locator("#okno-akcji .window-stopka button", { hasText: "Anuluj" }).click();
  await strona.waitForFunction(() => !document.querySelector("#okno-akcji").open);
  const przyciski = await strona.locator(`${PUNKTY} [data-akcja="br-przegladaj"], ${PUNKTY} [data-akcja="br-otworz"]`).allInnerTexts();
  wynik("oś czasu: przyciski Przeglądaj i Otwórz przy punktach", przyciski.some((x) => /przeglądaj/i.test(x)) && przyciski.some((x) => /otwórz/i.test(x)), przyciski.join("|"));
  wynik("kopie: bez poziomego przewijania przy 1366 px", await bezNadmiaru(strona));
  await dostepnosc(strona, "przywracanie: kopie 1366 px");
  await zrzut(strona, "przywracanie-kopie");
  wynik("kopie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Przeglądanie kopii plikowej, podgląd, porównanie, wiele wpisów, historia ---------- */
async function scenariuszPrzegladania(przegladarka) {
  await ustaw({});
  const archiwum = punktZrodla("archiwum-testowe");
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, adres("przegladanie", { panel: archiwum.id, serwer: SERWER }));
  await wpis(strona, "/etc").waitFor({ timeout: 15000 });
  const naglowek = await tekst(strona.locator('[data-section="br-punkt"]'));
  wynik("przeglądanie: nagłówek kopii z źródłem, datą i rozmiarem", /Archiwum katalogów/.test(naglowek) && /katalog/.test(naglowek), naglowek);
  wynik("przeglądanie: korzeń kopii z katalogami etc i home", (await wpis(strona, "/home").count()) === 1 && (await strona.locator('[data-klucz="br|okruszki"] li').count()) === 1);
  await wpis(strona, "/etc").locator("a").first().click();
  await wpis(strona, "/etc/hosts").waitFor({ timeout: 15000 });
  wynik("przeglądanie: wejście w katalog zapisuje ścieżkę w adresie (?katalog=) i pokazuje okruszki", url(strona).includes("katalog=/etc") && (await strona.locator('[data-klucz="br|okruszki"] li').count()) === 2, url(strona));
  await zMenu(wpis(strona, "/etc/hosts"), "br-podglad");
  await strona.locator('pre[data-klucz="br|podglad|tresc"]').waitFor({ timeout: 10000 });
  wynik("podgląd: treść pliku z kopii, rozmiar i suma SHA-256", /10\.77\.0\.1 danaco-server/.test(await tekst(strona.locator('pre[data-klucz="br|podglad|tresc"]'))) && /SHA-256/.test(await tekst(strona.locator('[data-section="br-podglad"]'))));
  await zMenu(wpis(strona, "/etc/hosts"), "br-porownaj");
  await strona.locator('input[data-klucz="br|podglad|cel-pole"]').waitFor({ timeout: 10000 });
  wynik("porównanie: kopia bez odpowiednika prosi o wskazanie pliku", /nie ma odpowiednika/.test(await tekst(strona.locator('[data-section="br-podglad"]'))));
  await strona.locator('input[data-klucz="br|podglad|cel-pole"]').fill(dane.live.hosts);
  await strona.locator('[data-section="br-podglad"] button', { hasText: "Porównaj" }).click();
  await strona.locator('pre[data-klucz="br|roznica"]').waitFor({ timeout: 10000 });
  const roznica = await tekst(strona.locator('pre[data-klucz="br|roznica"]'));
  wynik("porównanie: różnica z obecnym plikiem (usunięte i dopisane wiersze)", /danaco-server/.test(roznica) && /danaco-nowy/.test(roznica) && (await strona.locator(".backup-restore-roznica-dodano").count()) >= 1 && (await strona.locator(".backup-restore-roznica-usunieto").count()) >= 1, roznica);
  await wpis(strona, "/etc/hosts").locator('input[data-akcja="table-select"]').check();
  await wpis(strona, "/etc/hostname").locator('input[data-akcja="table-select"]').check();
  await strona.locator(`${WPISY} [data-zaznaczone="2"]`).waitFor({ timeout: 5000 });
  wynik("zaznaczanie: pasek z liczbą wpisów, trybami i katalogiem docelowym", (await strona.locator('[data-klucz="br|wybor-pasek"] input[name="br-tryb"]').count()) === 2 && (await strona.locator('input[name="br-tryb"]:checked').getAttribute("value")) === "obok"
    && (await strona.locator('input[data-klucz="br|katalog-docelowy"]').count()) === 1);
  await strona.locator('input[data-klucz="br|katalog-docelowy"]').fill("/tmp/odzysk");
  await otworzOkno(strona, strona.locator('button[data-klucz="br|przywroc-zaznaczone"]'));
  const cel = (await licznik()).przygotowaniaPrzywracania.at(-1);
  wynik("przywracanie: jedno okno dla dwóch wpisów, cel z punktem, ścieżkami, trybem i katalogiem", cel.paths.length === 2 && cel.mode === "obok" && cel.directory === "/tmp/odzysk" && cel.point === archiwum.id, JSON.stringify(cel));
  const okno = await tekst(strona.locator("#okno-akcji"));
  wynik("przywracanie: okno opisuje skutek, ryzyko niskie i cofnięcie", /Przywrócić 2 wpisów z kopii/.test(okno) && /Niskie ryzyko|niskie/i.test(okno) && /przywrocone/.test(okno) && /Nic nie jest nadpisywane/.test(okno), okno.slice(0, 400));
  const koniec = await wykonajWOknie(strona);
  wynik("przywracanie: wynik z liczbą wpisów i sumą kontrolną", /Przywrócono 2 wpisów/.test(koniec) && /SHA-256/.test(koniec), koniec.slice(0, 300));
  wynik("przywracanie: po sukcesie zaznaczenie jest czyszczone", (await strona.locator(`${WPISY} [data-zaznaczone]`).count()) === 0);
  await strona.locator('.page-tabs-tab[data-karta="historia"]').click();
  await strona.locator('[data-table="br-historia"] tr[data-row]').first().waitFor({ timeout: 10000 });
  await czekajBezLadowania(strona);
  const wiersze = await strona.locator('[data-table="br-historia"] tr[data-row]').allInnerTexts();
  wynik("historia: nowe przywrócenie i wcześniejsze wpisy z wynikiem, trybem i opisem", wiersze.length === 2 && /Przywrócono/.test(wiersze[0]) && /obok/.test(wiersze[0]) && /2 wpisów/.test(wiersze[0]), wiersze.join(" | ").slice(0, 300));
  await zrzut(strona, "przywracanie-historia");
  wynik("przeglądanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Sekrety w podglądzie kopii pliku konfiguracji ---------- */
async function scenariuszSekretow(przegladarka) {
  await ustaw({});
  const cloud = punktZrodla("nextcloud-core");
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, adres("przegladanie", { panel: cloud.id, serwer: SERWER }));
  const config = wpisPrefiks(strona, "/config-");
  await config.waitFor({ timeout: 15000 });
  await zMenu(config, "br-podglad");
  await strona.locator('pre[data-klucz="br|podglad|tresc"]').waitFor({ timeout: 10000 });
  const tresc = await tekst(strona.locator('[data-section="br-podglad"]'));
  wynik("sekrety: wartość hasła ukryta w podglądzie, reszta pliku widoczna, uwaga o ukryciu", !/tajne-haslo-z-kopii/.test(tresc) && /ukryte/.test(tresc) && /nextcloud/.test(tresc), tresc.slice(0, 300));
  await zMenu(wpisPrefiks(strona, "/nextcloud-"), "br-podglad");
  await strona.locator('[data-section="br-podglad"] .message', { hasText: "To nie jest plik tekstowy" }).waitFor({ timeout: 10000 });
  const binarny = await tekst(strona.locator('[data-section="br-podglad"]'));
  wynik("podgląd: plik binarny pokazuje rodzaj pg_dump i SHA-256 zamiast treści", /pg_restore/.test(binarny) && /SHA-256/.test(binarny) && /To nie jest plik tekstowy/.test(binarny), binarny.slice(0, 300));
  await zMenu(wpisPrefiks(strona, "/config-"), "br-porownaj");
  await strona.locator('pre[data-klucz="br|roznica"]').waitFor({ timeout: 10000 });
  const roznica = await tekst(strona.locator('pre[data-klucz="br|roznica"]'));
  wynik("porównanie: odpowiednik config.php z kopii bez wskazywania celu, wartości sekretów ukryte w różnicy", /ukryte/.test(roznica) && !/inne-haslo|tajne-haslo-z-kopii/.test(roznica) && /nowa\.example\.pl/.test(roznica), roznica.slice(0, 400));
  wynik("sekrety: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Obraz maszyny: otwarcie punktu, przywracanie na miejsce ---------- */
async function scenariuszObrazuMaszyny(przegladarka) {
  await ustaw({ br_montowanie: true, opoznienieMontowania: 400 });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, adres("przegladanie", { panel: VEEAM_PUNKT, serwer: SERWER }));
  await strona.locator('button[data-klucz="br|otworz-punkt"]').waitFor({ timeout: 15000 });
  wynik("obraz maszyny: punkt zamknięty prosi o otwarcie i wyjaśnia czas łączenia", /To obraz całej maszyny/.test(await tekst(widok(strona))) && /kilka minut/.test(await tekst(widok(strona))));
  await strona.locator('button[data-klucz="br|otworz-punkt"]').click();
  await strona.locator('[data-klucz="br|message"]', { hasText: "Otwieram kopię" }).waitFor({ timeout: 5000 });
  wynik("obraz maszyny: w trakcie otwierania przycisk jest zablokowany", await strona.locator('button[data-klucz="br|otworz-punkt"]').isDisabled());
  await wpis(strona, "/etc").waitFor({ timeout: 15000 });
  const zamontowane = (await licznik()).montowaniaPrzywracania;
  wynik("obraz maszyny: otwarcie istniejącą trasą montowania z identyfikatorem punktu", zamontowane && zamontowane.length === 1 && zamontowane[0].id === "816bb4df-d6d7-478b-b34a-1150ac0e7861" && zamontowane[0].serwer === SERWER, JSON.stringify(zamontowane));
  wynik("obraz maszyny: otwarty punkt ma plakietkę i przycisk odmontowania", /Otwarty tylko do odczytu/.test(await tekst(widok(strona))) && (await strona.locator('button[data-klucz="br|odmontuj"]').count()) === 1);
  await wpis(strona, "/etc").locator("a").first().click();
  await wpis(strona, "/etc/fstab").waitFor({ timeout: 15000 });
  await zMenu(wpis(strona, "/etc/fstab"), "br-porownaj");
  await strona.locator('pre[data-klucz="br|roznica"]').waitFor({ timeout: 10000 });
  wynik("obraz maszyny: porównanie z obecnym plikiem bez wskazywania celu", /zmienione od czasu kopii/.test(await tekst(strona.locator('pre[data-klucz="br|roznica"]'))));
  await wpis(strona, "/etc/fstab").locator('input[data-akcja="table-select"]').check();
  await wpis(strona, "/etc/hosts").locator('input[data-akcja="table-select"]').check();
  await strona.locator('input[name="br-tryb"][value="na-miejsce"]').check();
  wynik("tryb na miejsce: katalog docelowy znika, pojawia się opis kosza", (await strona.locator('input[data-klucz="br|katalog-docelowy"]').count()) === 0 && /trafia do kosza serwera/.test(await tekst(strona.locator('[data-klucz="br|wybor-pasek"]'))));
  await otworzOkno(strona, strona.locator('button[data-klucz="br|przywroc-zaznaczone"]'));
  const okno = await tekst(strona.locator("#okno-akcji"));
  const cel = (await licznik()).przygotowaniaPrzywracania.at(-1);
  wynik("przywracanie na miejsce: okno z ryzykiem średnim, koszem i sumą kontrolną", cel.mode === "na-miejsce" && cel.paths.length === 2 && /Średnie ryzyko|średnie/i.test(okno) && /trafi do kosza serwera/.test(okno) && /SHA-256/.test(okno), okno.slice(0, 400));
  const koniec = await wykonajWOknie(strona);
  wynik("przywracanie na miejsce: wynik z poprzednimi wersjami w koszu", /Przywrócono 2 wpisów/.test(koniec) && /w koszu/i.test(koniec), koniec.slice(0, 300));
  await strona.locator('button[data-klucz="br|odmontuj"]').click();
  await strona.locator('button[data-klucz="br|otworz-punkt"]').waitFor({ timeout: 15000 });
  wynik("obraz maszyny: po odmontowaniu punkt znów wymaga otwarcia", /Kopia została odmontowana/.test(await tekst(widok(strona))));
  wynik("obraz maszyny: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Szukanie we wszystkich kopiach ---------- */
async function scenariuszSzukania(przegladarka) {
  await ustaw({ br_montowanie: true });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, adres("szukanie", { serwer: SERWER }));
  const grupy = strona.locator('[data-section^="br-grupa-"]');
  wynik("szukanie: bez wzoru jest podpowiedź", /co najmniej dwa znaki/.test(await tekst(widok(strona))));
  await strona.locator('input[data-klucz="br|szukaj-pole"]').fill("a");
  await strona.locator('button[data-klucz="br|szukaj-przycisk"]').click();
  wynik("szukanie: zbyt krótki wzór nie wysyła zapytania", ((await licznik()).odczytyPrzywracania || []).filter((o) => o.operacja === "szukaj").length === 0);
  await strona.locator('input[data-klucz="br|szukaj-pole"]').fill("config");
  await strona.locator('button[data-klucz="br|szukaj-przycisk"]').click();
  await grupy.first().waitFor({ timeout: 15000 });
  wynik("szukanie: wynik pogrupowany według kopii, wzór w adresie (?q=)", (await grupy.count()) === 5 && url(strona).includes("q=config"), url(strona) + " / " + (await grupy.count()));
  wynik("szukanie: podsumowanie liczb i uwaga o nieotwartych punktach obrazu", /Przeszukano/.test(await tekst(widok(strona))) && /Nie przeszukano 3 punktów obrazu maszyny/.test(await tekst(widok(strona))));
  const pierwsza = grupy.first();
  await pierwsza.locator('input[data-akcja="table-select"]').first().check();
  await otworzOkno(strona, pierwsza.locator("button", { hasText: "Przywróć zaznaczone" }));
  const cel = (await licznik()).przygotowaniaPrzywracania.at(-1);
  wynik("szukanie: przywrócenie zaznaczonego wyniku jednym oknem z punktem tej kopii", cel.paths.length === 1 && /^\/config-/.test(cel.paths[0]) && cel.point.startsWith("nextcloud-core:"), JSON.stringify(cel));
  await strona.locator("#okno-akcji .window-stopka button", { hasText: "Anuluj" }).click();
  await strona.locator('input[data-klucz="br|szukaj-pole"]').fill("nic-takiego");
  await strona.locator('button[data-klucz="br|szukaj-przycisk"]').click();
  await strona.locator("p.message-pusty").waitFor({ timeout: 10000 });
  wynik("szukanie: brak wyników mówi to wprost", /Nie znaleziono pliku o takiej nazwie/.test(await tekst(widok(strona))));
  await strona.goto(P.plik("zywa.html", adres("szukanie", { serwer: SERWER, q: "hosts" })));
  await grupy.first().waitFor({ timeout: 20000 });
  wynik("szukanie: wzór z adresu uruchamia szukanie po wejściu na stronę", (await grupy.count()) === 2 && /\/etc\/hosts/.test(await tekst(widok(strona))));
  wynik("szukanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Obszar Kopie zapasowe ---------- */
async function scenariuszObszaruKopie(przegladarka) {
  await ustaw({});
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/serwer/" + SERWER + "/kopie");
  await strona.locator('[data-section="br-wejscie"]').waitFor({ timeout: 25000 });
  await czekajBezLadowania(strona).catch(() => null);
  const tresc = await tekst(widok(strona));
  wynik("obszar Kopie: bloki z pakietu (zadania, źródła, oś czasu, wejście do Przywracania)", /Zadania kopii/.test(tresc) && /Gdzie leżą kopie/.test(tresc) && /Oś czasu kopii/.test(tresc) && /Przywracanie plików/.test(tresc));
  wynik("obszar Kopie: dotychczasowe bloki zostają (ostatnie kopie Veeam i restore points)", (await strona.locator('[data-section="sesje-kopii"]').count()) === 1 && (await strona.locator('section[data-klucz="blok|punkty-kopii"]').count()) === 1);
  wynik("obszar Kopie: „Uruchom kopię teraz” przy zadaniu kopii", (await strona.locator('[data-section="br-zadania"] [data-akcja="br-uruchom"][data-zadanie="danaco-aio-kopia.timer"]').count()) === 1);
  wynik("obszar Kopie: informacja, że obraz maszyny prowadzi harmonogram agenta", /Obraz maszyny uruchamia harmonogram agenta Veeam/.test(tresc));
  await strona.locator('a[data-klucz="br|wejscie|link"]').click();
  await strona.locator(".page-tabs").waitFor({ timeout: 20000 });
  wynik("obszar Kopie: przycisk otwiera stronę Przywracanie dla tego serwera", url(strona).startsWith("/przywracanie") && url(strona).includes("serwer=" + SERWER) && (await strona.locator("h1").textContent()).trim() === "Przywracanie", url(strona));
  wynik("obszar Kopie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Błędy: odczyt nie powiódł się, ponowienie ---------- */
async function scenariuszBledow(przegladarka) {
  await ustaw({ br: "blad" });
  const { kontekst, strona, bledy } = await otworzStrone(przegladarka, adres("kopie", { serwer: SERWER }));
  await strona.locator("button", { hasText: "Spróbuj ponownie" }).first().waitFor({ timeout: 15000 });
  wynik("błąd: odczyt kopii kończy się komunikatem z przyczyną i ponowieniem", /Brak połączenia SSH z serwerem/.test(await tekst(widok(strona))));
  await ustaw({ br: null });
  await strona.locator("button", { hasText: "Spróbuj ponownie" }).first().click();
  await wierszePunktow(strona).first().waitFor({ timeout: 15000 });
  wynik("błąd: po ponowieniu pojawia się oś czasu", (await wierszePunktow(strona).count()) > 5);
  await ustaw({ br_wykonaj: "blad" });
  await strona.goto(P.plik("zywa.html", adres("przegladanie", { panel: punktZrodla("aio-baza").id, serwer: SERWER })));
  const plikAio = wpisPrefiks(strona, "/danaco_aio-");
  await plikAio.waitFor({ timeout: 20000 });
  await plikAio.locator('input[data-akcja="table-select"]').check();
  await otworzOkno(strona, strona.locator('button[data-klucz="br|przywroc-zaznaczone"]'));
  await strona.locator("#okno-wykonaj").click();
  await strona.locator("#okno-zamknij-koncowe").waitFor({ timeout: 15000 });
  wynik("błąd: nieudane przywrócenie pokazuje, co się nie udało, a okno można zamknąć", /Nie udało się/.test(await tekst(strona.locator("#okno-akcji"))) && /Brak miejsca na dysku/.test(await tekst(strona.locator("#okno-akcji"))));
  await strona.locator("#okno-zamknij-koncowe").click();
  wynik("błąd: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Telefon 400 px ---------- */
async function scenariuszTelefonu(przegladarka) {
  await ustaw({ br_montowanie: true });
  const archiwum = punktZrodla("archiwum-testowe");
  let o = await otworzStrone(przegladarka, adres("kopie", { serwer: SERWER }), { szerokosc: 400, wysokosc: 800 });
  await wierszePunktow(o.strona).first().waitFor({ timeout: 15000 });
  wynik("telefon: karta Kopie bez przewijania strony w poziomie", await bezNadmiaru(o.strona));
  const przycisk = await o.strona.locator('[data-section="br-zadania"] .data-table-actions .action-menu-toggle').first().boundingBox();
  wynik("telefon: przycisk menu działań zadania kopii ma wysokość do dotyku", przycisk && przycisk.height >= 28, JSON.stringify(przycisk));
  await dostepnosc(o.strona, "przywracanie: kopie 400 px");
  await zrzut(o.strona, "przywracanie-kopie-telefon");
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, adres("przegladanie", { panel: archiwum.id, serwer: SERWER, katalog: "/etc" }), { szerokosc: 400, wysokosc: 800 });
  await wpis(o.strona, "/etc/hosts").waitFor({ timeout: 15000 });
  await wpis(o.strona, "/etc/hosts").locator('input[data-akcja="table-select"]').check();
  await o.strona.locator('[data-klucz="br|wybor-pasek"]').waitFor({ timeout: 5000 });
  wynik("telefon: przeglądanie z paskiem zaznaczenia bez przewijania w poziomie", await bezNadmiaru(o.strona));
  await dostepnosc(o.strona, "przywracanie: przeglądanie 400 px");
  await zrzut(o.strona, "przywracanie-przegladanie-telefon");
  await o.kontekst.close();
  o = await otworzStrone(przegladarka, adres("szukanie", { serwer: SERWER, q: "config" }), { szerokosc: 400, wysokosc: 800 });
  await o.strona.locator('[data-section^="br-grupa-"]').first().waitFor({ timeout: 15000 });
  wynik("telefon: szukanie bez przewijania w poziomie", await bezNadmiaru(o.strona));
  await dostepnosc(o.strona, "przywracanie: szukanie 400 px");
  await o.kontekst.close();
}

/* ---------- Dostępność i zrzuty 1366 px ---------- */
async function scenariuszDostepnosci(przegladarka) {
  await ustaw({ br_montowanie: true });
  const archiwum = punktZrodla("archiwum-testowe");
  for (const [nazwa, trasa] of [["przeglądanie", adres("przegladanie", { panel: archiwum.id, serwer: SERWER, katalog: "/etc" })], ["szukanie", adres("szukanie", { serwer: SERWER, q: "config" })], ["historia", adres("historia", { serwer: SERWER })]]) {
    const o = await otworzStrone(przegladarka, trasa);
    await o.strona.waitForTimeout(600);
    wynik(nazwa + ": bez poziomego przewijania przy 1366 px", await bezNadmiaru(o.strona));
    await dostepnosc(o.strona, "przywracanie: " + nazwa + " 1366 px");
    await zrzut(o.strona, "przywracanie-" + nazwa.replace("ą", "a").replace("ń", "n"));
    wynik(nazwa + ": brak błędów skryptu", o.bledy.length === 0, JSON.stringify(o.bledy));
    await o.kontekst.close();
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
    const wszystkie = { scenariuszKopii, scenariuszPrzegladania, scenariuszSekretow, scenariuszObrazuMaszyny, scenariuszSzukania, scenariuszObszaruKopie, scenariuszBledow, scenariuszTelefonu, scenariuszDostepnosci };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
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
