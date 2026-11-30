// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze strony index.html w prawdziwej przeglądarce (Chromium z Playwright) na serwerze próbnym API.
// Uruchomienie: node scenarios.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; katalog zawiera zywa.html, offline.html i stan.json.
// Z <fd-gniazda> (gniazdo nasłuchujące na <port>, otwarte przez test) serwer próbny przejmuje to gniazdo zamiast wiązać port.
// Kod wyjścia: 0 wszystko w porządku, 1 nieudane sprawdzenia, 3 brak przeglądarki (test Pythona jest wtedy pomijany).
const { spawn } = require("child_process");
const { dtKlikAkcje, dtOtworzPanel } = require("./data-table-helpers.cjs");
const { opcjaFiltra } = require("./filter-helpers.cjs");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
// Selektory elementów bez atrybutu data-* (zgłoszone właścicielom komponentów); w stronie ten sam obiekt jest dostępny jako BEZ_DATA.
const { BEZ_DATA, wstrzyknijBezData } = require("./selectors-without-data-attributes.cjs");
// Zwarty pasek filtrów: wybór opcji listy rozwijanej po etykiecie (bez licznika w nawiasie); n — numer listy w pasku (0 = rodzaj/stan).
const filtrWybierzOpcje = (strona, tekst, n = 0) => strona.locator("[role=\"search\"] select").nth(n).evaluate((s, t) => {
  const opcja = [...s.options].find((x) => x.textContent.replace(/\s*\(\d+\)$/, "").trim() === t);
  if (!opcja) throw new Error("Brak opcji filtra: " + t);
  s.value = opcja.value;
  s.dispatchEvent(new Event("change", { bubbles: true }));
}, tekst);
const filtrEtykietyOpcji = (strona, n = 0) => strona.locator("[role=\"search\"] select").nth(n).evaluate((s) => [...s.options].map((x) => x.textContent.replace(/\s*\(\d+\)$/, "").trim()));

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED/;
const KOD_BRAK_PRZEGLADARKI = 3;
const SERWER = "danaco-nexus";
const TRASY = [
  "#/", "#/serwer/danaco-nexus", "#/serwer/danaco-server",
  ...["alarmy", "procesor", "pamiec", "dyski", "uslugi", "zadania", "automatyzacje", "kontenery", "procesy", "maszyny", "siec", "polaczenia", "sesje", "kosz", "kopie", "aktualizacje", "dostep", "uwierzytelnienia", "konta", "zapora", "dzienniki", "witryny", "trend", "centrum-napraw", "naprawy"].map((o) => "#/serwer/danaco-nexus/" + o),
  "#/serwer/danaco-nexus/pamiec/procesy", "#/serwer/danaco-nexus/pamiec/swap",
  "#/serwer/danaco-nexus/pamiec/grupy/" + encodeURIComponent("sesja:session-12.scope (admin)"),
  "#/serwer/danaco-nexus/procesy/7002-8002", "#/serwer/danaco-nexus/procesy/544015-545015",
  "#/serwer/danaco-nexus/uslugi/danaco-zapis-kontrola.service", "#/serwer/danaco-nexus/kontenery/nexus-minio-1",
  "#/serwer/danaco-nexus/zadania/danaco-aio-kopia.timer", "#/serwer/danaco-nexus/zadania/danaco-nexus-seo-agregaty.timer", "#/serwer/danaco-nexus/zadania/apt-daily.timer", "#/serwer/danaco-nexus/zadania/danaco-nie-ma.timer",
  "#/serwer/danaco-nexus/alarmy/" + encodeURIComponent("zadanie:danaco-aio-kopia.timer:blad:krytyczny"),
  "#/serwer/danaco-nexus/maszyny/linux-1", "#/serwer/danaco-nexus/sesje/7101-8101", "#/serwer/danaco-nexus/procesy/7001-8001", "#/serwer/danaco-nexus/uslugi/ssh.service",
  "#/serwer/danaco-nexus/alarmy/" + encodeURIComponent("usluga:danaco-zapis-kontrola.service:ostrzezenie"),
  "#/odwiedziny", "#/odwiedziny/wizyty", "#/odwiedziny/google", "#/odwiedziny/wizyty/" + encodeURIComponent("danaco-nexus:1"),
  "#/pomoc", "#/pomoc/slowniczek", "#/nie/ma/takiej", "#/serwer/nieznany",
];
const TRASY_STRON = ["#/strony", "#/strony/" + encodeURIComponent("https:e-kancelaria.app"), "#/strony/" + encodeURIComponent("poczta:mail.danaco-nexus.pl:587"), "#/strony/" + encodeURIComponent("https:danaco-lex.pl")];
TRASY.push(...TRASY_STRON, "#/strony/" + encodeURIComponent("https:nie-ma.test"));
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
// Czeka, aż warunek (funkcja asynchroniczna) będzie spełniony, najwyżej `ms`; zwraca jego ostatnią wartość, więc wynik może od razu trafić do sprawdzenia.
async function doczekaj(warunek, ms = 8000) {
  const koniec = Date.now() + ms;
  let spelniony = await warunek();
  while (!spelniony && Date.now() < koniec) {
    await new Promise((r) => setTimeout(r, 100));
    spelniony = await warunek();
  }
  return spelniony;
}
// Czeka, aż liczniki usługi próbnej spełnią warunek (najwyżej `ms`); wynik sprawdza potem samo sprawdzenie.
const czekajNaLicznik = (warunek, ms = 5000) => doczekaj(async () => warunek(await licznik()), ms);
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
// Edytor kodu leży w otwartym cieniu DOM, który selektory CSS Playwright przeszukują; treść to teksty wierszy.
const edytorPole = (strona) => strona.locator(".cm-content");
const edytorTresc = (strona) => strona.locator(".cm-line").evaluateAll((wiersze) => wiersze.map((w) => w.textContent).join("\n"));
async function edytorWpisz(strona, tekst) {
  await edytorPole(strona).click();
  await strona.keyboard.press("Control+a");
  await strona.keyboard.insertText(tekst);
}
// Zapis pliku jest czynnością z potwierdzeniem w oknie confirm: Ctrl+S i „Zapisz” otwierają okno z różnicami, a plik trafia na serwer dopiero po „Zapisz” (hasło tylko dla plików chronionych).
const EDYTOR_OKNO_ZAPISU = "#okno-potwierdzenia";
// Pole hasła klocka confirm (`password: true`).
const EDYTOR_POLE_HASLA = EDYTOR_OKNO_ZAPISU + " [data-confirm=password-input]";
async function edytorPotwierdzZapis(strona, haslo) {
  await strona.locator(EDYTOR_OKNO_ZAPISU + '[open] [data-akcja="confirm"]').waitFor({ timeout: 8000 });
  // Pliki w /etc są chronione hasłem (usługa próbna przyjmuje HASLO z stub-file-editor.cjs).
  if (haslo !== null && (await strona.locator(EDYTOR_POLE_HASLA).count())) await strona.locator(EDYTOR_POLE_HASLA).fill(haslo || "haslo-testowe-1234");
  await strona.locator(EDYTOR_OKNO_ZAPISU + ' [data-akcja="confirm"]').click();
  await strona.locator(EDYTOR_OKNO_ZAPISU + ":not([open])").waitFor({ state: "attached", timeout: 8000 });
}
const stanBazowy = () => JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8"));

async function otworz(przegladarka, opcje = {}) {
  const kontekst = await przegladarka.newContext({
    viewport: { width: opcje.szerokosc || 1366, height: opcje.wysokosc || 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw",
    colorScheme: opcje.schemat || "light", reducedMotion: opcje.ruch || "no-preference",
    ...(opcje.userAgent ? { userAgent: opcje.userAgent } : {}),
    ...(opcje.dotyk ? { hasTouch: true, isMobile: opcje.szerokosc < 800 } : {}),
  });
  await wstrzyknijBezData(kontekst);
  if (!opcje.bezSesji) {
    await kontekst.addInitScript(() => { try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ } });
  }
  const strona = await kontekst.newPage();
  // Po wczytaniu strony przeglądarka zgłasza kursor w punkcie (0, 0), czyli nad nagłówkiem, więc panel nawigacji wysuwa się nad treść; po każdym wczytaniu kursor wraca na margines.
  for (const nazwa of ["goto", "reload"]) {
    const oryginal = strona[nazwa].bind(strona);
    strona[nazwa] = async (...argumenty) => {
      const odpowiedz = await oryginal(...argumenty);
      await strona.mouse.move(4, 300);
      return odpowiedz;
    };
  }
  const bledy = [];
  strona.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text()); });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  return { kontekst, strona, bledy };
}
// Połączenie z usługą: „Bieżący”, a gdy dane próbne zestarzeją się w długim przebiegu — „Dane nieaktualne”.
const naZywo = (strona) => strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
// Chromium nie zachowuje pewnie sessionStorage stron file:// przy przeładowaniu (raz zostaje, raz znika), choć pod https
// karta go zachowuje. Pamięć karty przechodzi więc przez window.name i wraca do sessionStorage raz, na starcie nowego dokumentu.
const PAMIEC_KARTY_PREFIKS = "danaco-test-pamiec-karty:";
const pamiecKartyStrony = new WeakSet();
async function pamiecKartyPrzeladuj(strona) {
  if (!pamiecKartyStrony.has(strona)) {
    pamiecKartyStrony.add(strona);
    await strona.addInitScript((prefiks) => {
      if (!window.name.startsWith(prefiks)) return;
      const wpisy = JSON.parse(window.name.slice(prefiks.length));
      window.name = "";
      sessionStorage.clear();
      for (const [klucz, wartosc] of wpisy) sessionStorage.setItem(klucz, wartosc);
    }, PAMIEC_KARTY_PREFIKS);
  }
  await strona.evaluate((prefiks) => { window.name = prefiks + JSON.stringify(Object.entries(sessionStorage)); }, PAMIEC_KARTY_PREFIKS);
  await strona.reload();
}
const tytul = (strona) => strona.locator("#tytul-widoku").innerText();
const czekajNaTytul = (strona, wzor) => strona.waitForFunction((w) => new RegExp(w).test((document.querySelector("#tytul-widoku") || {}).textContent || ""), wzor.source, { timeout: 8000 });
// Wykres i przerwy celu strony przychodzą osobnym żądaniem po narysowaniu widoku; do tego czasu stoi w nich „Pobieram szczegóły…”.
const stronyCzekajNaSzczegoly = (strona) => strona.waitForFunction(() => { const w = document.querySelector("#widok"); return w && !w.querySelector('[data-stan-zasobu="loading"]') && !/Pobieram szczegóły/.test(w.textContent); }, null, { timeout: 8000 });
/* Kafelek obszaru na stronie serwera (klocek tile-group): kafelki „w normie” są za przyciskiem „Pokaż jeszcze N”, więc najpierw rozwija wszystkie grupy. */
async function obszaryKafelek(strona, id) {
  const zwiniete = strona.locator('[data-tile-group] [data-akcja="tile-more"][aria-expanded="false"]');
  while ((await zwiniete.count()) > 0) await zwiniete.first().click();
  return strona.locator(`[data-tile="${id}"]`);
}

async function przejdz(strona, trasa, czekajNaKosz) {
  await strona.evaluate((t) => { location.hash = t; }, trasa);
  await strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 });
  if (czekajNaKosz) await strona.locator('[data-table="kosz"]').waitFor({ timeout: 8000 });
}

/* Kosz na klockach: tabela `data-table="kosz"`, działania w jednym oknie potwierdzenia `#okno-potwierdzenia`. */
const koszWiersze = (strona) => strona.locator('[data-table="kosz"] tr[data-row]');
async function koszPotwierdzOkno(strona) {
  const okno = strona.locator("#okno-potwierdzenia");
  await okno.locator('[data-akcja="confirm"]').waitFor({ timeout: 8000 });
  await okno.locator('[data-akcja="confirm"]').click();
}
async function koszMenuWiersza(strona, wiersz, etykieta) {
  await wiersz.locator('[data-akcja="more"]').click();
  await strona.locator('[role="menu"]:not([hidden]) [role="menuitem"]', { hasText: etykieta }).click();
}

const PLIKI_AKCJE_STRONY = BEZ_DATA.stronaAkcje;
// Akcje strony edytora i listy (szkielet): „Więcej ▾” otwiera się tylko wtedy, gdy pozycji jeszcze nie widać.
async function plikiMenuStrony(strona, akcja) {
  const pozycja = strona.locator(PLIKI_AKCJE_STRONY + ' [role="menuitem"][data-akcja="' + akcja + '"]');
  if (!(await pozycja.isVisible())) await strona.locator(PLIKI_AKCJE_STRONY + ' [data-akcja="more"]').click();
  // Pozycja menu dostaje zdarzenie click wprost: po zapisie strona chwilę przewija się do komunikatu i sprawdzenie „stabilności” Playwright by czekało.
  await pozycja.dispatchEvent("click");
}
async function plikiPozycjeMenuStrony(strona) {
  await strona.locator(PLIKI_AKCJE_STRONY + ' [data-akcja="more"]').click();
  const pozycje = await strona.locator(PLIKI_AKCJE_STRONY + " [role=\"menuitem\"]").evaluateAll((p) => p.map((x) => x.getAttribute("data-akcja")));
  await strona.keyboard.press("Escape");
  return pozycje;
}
/* Lista plików to klocek data-table: wiersz po nazwie wpisu, akcje wiersza w menu „⋯”, zaznaczanie polem wiersza (c4). */
const plikiWiersz = (strona, nazwa) => strona.locator('tr[data-row="' + nazwa + '"]');
const plikiCzekajNaListe = (strona, limit = 8000) => strona.locator("tr[data-row]").first().waitFor({ timeout: limit });
const plikiPoleWiersza = (strona, nazwa) => plikiWiersz(strona, nazwa).locator('input[data-akcja="table-select"]');
async function plikiMenuWiersza(strona, nazwa, akcja) {
  await plikiWiersz(strona, nazwa).locator('[data-akcja="more"]').click();
  // Pozycja menu dostaje zdarzenie click wprost: lista odświeża się w tle (odczyt kopii), a sprawdzenie „stabilności” Playwright potrafi czekać bez końca.
  const pozycja = plikiWiersz(strona, nazwa).locator('[role="menuitem"][data-akcja="' + akcja + '"]');
  await pozycja.waitFor({ state: "visible", timeout: 8000 });
  await pozycja.dispatchEvent("click");
}
// Liczba wierszy listy z pozycją „Przywróć” w menu (w kopii: wpisy najwyższego poziomu woluminu).
async function kopieLiczbaWierszyZPrzywroceniem(strona) {
  const wiersze = strona.locator("tr[data-row]");
  let ile = 0;
  for (let i = 0; i < await wiersze.count(); i += 1) {
    if ((await wiersze.nth(i).locator('[data-akcja="more"]').count()) === 0) continue;
    await wiersze.nth(i).locator('[data-akcja="more"]').click();
    if (await wiersze.nth(i).locator('[role="menuitem"][data-akcja="restore"]').count()) ile += 1;
    await strona.keyboard.press("Escape");
  }
  return ile;
}

/* ---------- Stan z pliku (file://) bez usługi ---------- */

async function scenariuszOffline(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  // Obszary i szczegóły usług są w pakietach na żądanie, których z pliku nie da się pobrać, więc offline nie ma tam przycisków napraw do sprawdzenia
  // (wczytanie pakietu bez połączenia z usługą pozostaje otwartym zgłoszeniem); baner i brak aktywnych napraw sprawdzamy na stronie serwera z programu głównego.
  await strona.goto(plik("offline.html", "#/serwer/danaco-nexus"));
  await strona.waitForFunction(() => /Brak połączenia/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await strona.waitForFunction(() => document.querySelector("#tytul-widoku"), null, { timeout: 15000 });
  const baner = (await strona.locator("#baner").innerText()).replace(/\s+/g, " ");
  wynik("offline: baner z godziną stanu i informacją o wyłączonych naprawach", /Brak połączenia z usługą diagnostyki/.test(baner) && /stan zapisany o \d\d:\d\d/.test(baner) && /Naprawy są wyłączone/.test(baner), baner);
  const aktywne = await strona.locator('button:not([aria-disabled="true"]):text-matches("Zakończ|Uruchom ponownie|Zatrzymaj")').count();
  wynik("offline: żaden przycisk naprawy nie jest aktywny", aktywne === 0, "aktywnych: " + aktywne + " " + (await strona.locator("#widok").innerText()).replace(/\s+/g, " ").slice(400, 1300));
  await przejdz(strona, "#/serwer/danaco-nexus/naprawy");
  wynik("offline: historia napraw wymaga połączenia", /Historia napraw jest dostępna, gdy strona ma połączenie/.test(await strona.locator("#widok").innerText()));
  wynik("offline: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Każda trasa z pliku i na żywo ---------- */

async function trasyPrzebieg(przegladarka, nazwa, plikStrony) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  const naruszeniaCsp = [];
  strona.on("console", (m) => { if (/Content Security Policy/i.test(m.text())) naruszeniaCsp.push(m.text().slice(0, 120)); });
  await strona.goto(plik(plikStrony, "#/"));
  if (plikStrony === "zywa.html") await naZywo(strona);
  const puste = [];
  const zAwaria = [];
  for (const trasa of TRASY) {
    await przejdz(strona, trasa);
    const tekst = await strona.locator("body").innerText();
    if (!(await tytul(strona)).trim()) puste.push(trasa);
    if (/awari/i.test(tekst)) zAwaria.push(trasa);
    if (/undefined|NaN|\[object/.test(tekst)) puste.push(trasa + " (surowe wartości)");
  }
  wynik(`trasy ${nazwa}: każda z ${TRASY.length} tras ma tytuł i nie pokazuje surowych wartości`, puste.length === 0, puste.join(", "));
  wynik(`trasy ${nazwa}: w interfejsie nie ma słowa „awaria”`, zAwaria.length === 0, zAwaria.join(", "));
  await przejdz(strona, "#/nie/ma/takiej");
  wynik(`trasy ${nazwa}: nieznana trasa pokazuje „Nie ma takiej strony”`, /Nie ma takiej strony/.test(await tytul(strona)));
  await przejdz(strona, "#/serwer/nieznany/uslugi");
  wynik(`trasy ${nazwa}: nieznany serwer jest nazwany w komunikacie`, /Serwera nieznany nie ma w danych/.test(await strona.locator("#widok").innerText()));
  wynik(`trasy ${nazwa}: brak naruszeń polityki treści`, naruszeniaCsp.length === 0, naruszeniaCsp.join(" | "));
  wynik(`trasy ${nazwa}: brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}
const scenariuszTrasZPliku = (przegladarka) => trasyPrzebieg(przegladarka, "z pliku", "offline.html");
const scenariuszTrasNaZywo = (przegladarka) => trasyPrzebieg(przegladarka, "na żywo", "zywa.html");

/* ---------- Przejścia między podstronami i „wstecz” ---------- */

async function scenariuszPrzejsc(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  await strona.locator(`a[data-serwer][href="#/serwer/${SERWER}"]`).click();
  await czekajNaTytul(strona, /^danaco-nexus$/);
  wynik("przejścia: kafelek serwera otwiera stronę serwera", (await strona.evaluate(() => location.hash)) === "#/serwer/danaco-nexus");
  wynik("przejścia: fokus trafia na tytuł nowej strony", await strona.evaluate(() => document.activeElement && document.activeElement.id === "tytul-widoku"));
  const okruszki = await strona.locator(BEZ_DATA.okruszki + " li").allInnerTexts();
  wynik("przejścia: okruszki prowadzą od pulpitu przez temat Serwery", okruszki.length === 3 && /pulpit/i.test(okruszki[0]) && /serwery/i.test(okruszki[1]) && /danaco-nexus/i.test(okruszki[2]), okruszki.join(" / "));
  // Kafelki obszarów (klocek tile-group): „w normie” są schowane za „Pokaż jeszcze N”, więc przed wyborem kafelka rozwija się wszystkie grupy.
  while ((await strona.locator('[data-tile-group] [data-akcja="tile-more"][aria-expanded="false"]').count()) > 0) await strona.locator('[data-tile-group] [data-akcja="tile-more"][aria-expanded="false"]').first().click();
  await strona.locator("[data-tile-group] [data-tile] a", { hasText: "Usługi" }).click();
  await czekajNaTytul(strona, /^Usługi$/);
  await strona.locator('[data-filter-list="uslugi-danaco-nexus"] [data-filter="stan.Dziala"]').click();
  if (await strona.locator('[data-filter-list="uslugi-danaco-nexus"] [data-akcja="list-more"]').count()) await strona.locator('[data-filter-list="uslugi-danaco-nexus"] [data-akcja="list-more"]').click();
  const wierszePrzed = await strona.locator('[data-table="uslugi-danaco-nexus"] tbody tr[data-row]').count();
  // Po grupowaniu jednostek (dwadzieścia „danaco-praca-N” to jeden wiersz bez odnośnika) wiersze grup nie mają odnośnika, więc odnośników bywa mniej niż 13: bierze się najdalszy z pierwszych 13.
  const linkiUslug = strona.locator('[data-table="uslugi-danaco-nexus"] a' + BEZ_DATA.nazwaWiersza);
  const link = linkiUslug.nth(Math.max(0, Math.min(12, (await linkiUslug.count()) - 1)));
  await link.evaluate((a) => a.scrollIntoView({ block: "center" }));
  await strona.waitForTimeout(400);
  const przewinieciePrzed = await strona.evaluate(() => Math.round(window.scrollY));
  const nazwaUslugi = (await link.innerText()).trim();
  await link.click();
  await czekajNaTytul(strona, new RegExp("^" + nazwaUslugi.replace(/\./g, "\\.") + "$"));
  wynik("przejścia: nazwa w tabeli otwiera szczegóły usługi (nadtytuł to zakładka „Serwery”)", /^Serwery$/i.test((await strona.locator(BEZ_DATA.kicker).first().innerText()).trim()));
  await strona.goBack();
  await czekajNaTytul(strona, /^Usługi$/);
  await strona.waitForTimeout(200);
  const po = await strona.evaluate(() => ({
    przewiniecie: Math.round(window.scrollY), wiersze: document.querySelectorAll('[data-table="uslugi-danaco-nexus"] tbody tr[data-row]').length,
    filtr: location.hash,
  }));
  wynik("wstecz: wraca przewinięcie, filtr i liczba pokazanych wierszy", Math.abs(po.przewiniecie - przewinieciePrzed) <= 2 && po.wiersze === wierszePrzed && /f=stan\.Dziala/.test(po.filtr), JSON.stringify({ przewinieciePrzed, wierszePrzed, ...po }));
  await strona.goBack();
  await czekajNaTytul(strona, /^danaco-nexus$/);
  await strona.goBack();
  await czekajNaTytul(strona, /^Stan serwerów$/);
  wynik("wstecz: trzy kroki wstecz wracają na pulpit", (await strona.evaluate(() => location.hash)) === "#/");
  await strona.goForward();
  await czekajNaTytul(strona, /^danaco-nexus$/);
  wynik("naprzód: przycisk naprzód przeglądarki działa", (await strona.evaluate(() => location.hash.split("?")[0])) === "#/serwer/danaco-nexus");
  wynik("przejścia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const wejscie = await otworz(przegladarka);
  await wejscie.strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/procesy/7002-8002"));
  await naZywo(wejscie.strona);
  await wejscie.strona.locator('a[data-akcja="back"]').click();
  await czekajNaTytul(wejscie.strona, /^Procesy$/);
  wynik("wróć: link „Wróć” otwiera listę, gdy strona szczegółów była wejściem", (await wejscie.strona.evaluate(() => location.hash)) === "#/serwer/danaco-nexus/procesy");
  await wejscie.strona.locator('[data-table^="procesy"] a' + BEZ_DATA.nazwaWiersza, { hasText: /^node$/ }).first().click();
  await czekajNaTytul(wejscie.strona, /^node$/);
  await wejscie.strona.locator('a[data-akcja="back"]').click();
  await czekajNaTytul(wejscie.strona, /^Procesy$/);
  wynik("wróć: po przejściu z listy „Wróć” cofa historię", (await wejscie.strona.evaluate(() => history.length)) >= 3 && (await wejscie.strona.evaluate(() => location.hash)) === "#/serwer/danaco-nexus/procesy");
  await wejscie.kontekst.close();
  const ruch = await otworz(przegladarka, { ruch: "reduce" });
  await ruch.strona.goto(plik("zywa.html", "#/"));
  await ruch.strona.locator(`a[data-serwer][href="#/serwer/${SERWER}"]`).click();
  await czekajNaTytul(ruch.strona, /^danaco-nexus$/);
  const animacja = await ruch.strona.evaluate(() => getComputedStyle(document.querySelector("#widok")).animationName);
  wynik("przejścia: przy ograniczonym ruchu widok nie jest animowany", animacja === "none", animacja);
  await ruch.kontekst.close();
}

/* ---------- Stopniowe „Pokaż więcej” ---------- */

async function scenariuszPokazWiecej(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/pamiec/procesy"));
  await naZywo(strona);
  const KLUCZ = "pamiec-najwieksze-danaco-nexus";
  const wiersze = () => strona.locator(`[data-table="${KLUCZ}"] tbody tr[data-row]`).count();
  const stan = () => strona.locator(`[data-filter-list="${KLUCZ}"] ${BEZ_DATA.filtrWidoczne}`).innerText();
  const wiecej = strona.locator(`[data-filter-list="${KLUCZ}"] [data-akcja="list-more"]`);
  await strona.locator(`[data-table="${KLUCZ}"]`).waitFor({ timeout: 8000 });
  wynik("pokaż więcej: na start 20 z 45", (await wiersze()) === 20 && /Widoczne 20 z 45/.test(await stan()), await stan());
  await wiecej.click();
  await strona.waitForFunction((k) => document.querySelectorAll(`[data-table="${k}"] tbody tr[data-row]`).length === 40, KLUCZ, { timeout: 5000 });
  wynik("pokaż więcej: krok 20", /Widoczne 40 z 45/.test(await stan()), await stan());
  wynik("pokaż więcej: przycisk podaje liczbę kolejnych pozycji", /Pokaż kolejne 5/i.test(await wiecej.innerText()), await wiecej.innerText());
  await wiecej.click();
  await strona.waitForFunction((k) => document.querySelectorAll(`[data-table="${k}"] tbody tr[data-row]`).length === 45, KLUCZ, { timeout: 5000 });
  wynik("pokaż więcej: wszystkie 45 pozycji, bez przycisku „Pokaż kolejne”", (await wiecej.count()) === 0 && (await wiersze()) === 45);
  await strona.reload();
  await naZywo(strona);
  await strona.locator(`[data-table="${KLUCZ}"]`).waitFor({ timeout: 8000 });
  await wiecej.click();
  await strona.waitForTimeout(5600);
  wynik("pokaż więcej: odświeżenie co 5 s nie zwija listy", (await wiersze()) === 40, String(await wiersze()));
  wynik("pokaż więcej: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Szerokości, jasny wygląd przy każdym ustawieniu systemu, brak przycinania ---------- */

/* Wykonywane w stronie: poziome przewijanie, tabela szersza niż jej miejsce, przycisk działania poza tabelą, przycięta komórka,
   kolumna z nazwą ściśnięta poniżej 150 px oraz nakładające się elementy nagłówka aplikacji. */
function ukladProblemy() {
  const wynik0 = [];
  const widoczny = (el) => el.getClientRects().length > 0 && getComputedStyle(el).display !== "none";
  if (document.documentElement.scrollWidth > window.innerWidth) wynik0.push("strona " + document.documentElement.scrollWidth + " > " + window.innerWidth);
  for (const el of document.querySelectorAll("#widok *")) {
    if (el.closest(BEZ_DATA.tabelaOpakowanie + ", .tylko-czytnik, [data-table] thead") || !widoczny(el)) continue;
    if (el.getBoundingClientRect().right > window.innerWidth + 1) { wynik0.push("poza ekranem (ucięte): " + el.tagName.toLowerCase() + "." + String(el.className) + " «" + el.textContent.trim().slice(0, 40) + "»"); break; }
  }
  for (const op of document.querySelectorAll(BEZ_DATA.tabelaOpakowanie)) {
    const idTabeli = op.querySelector("table").id;
    if (op.scrollWidth > op.clientWidth + 1) wynik0.push("tabela " + idTabeli + " " + op.scrollWidth + " > " + op.clientWidth);
    const prawa = op.getBoundingClientRect().right;
    for (const el of op.querySelectorAll(BEZ_DATA.kolAkcja + " button, " + BEZ_DATA.kolAkcja + " " + BEZ_DATA.przyciskBlokada)) {
      if (widoczny(el) && el.getBoundingClientRect().right > prawa + 1) { wynik0.push("akcja poza tabelą " + idTabeli); break; }
    }
    for (const td of op.querySelectorAll("td")) {
      if (widoczny(td) && td.scrollWidth > td.clientWidth + 1) { wynik0.push("przycięta komórka " + td.getAttribute("data-klucz")); break; }
    }
    const glowna = op.querySelector("thead th" + BEZ_DATA.komorkaGlowna);
    const naglowekWidoczny = glowna && widoczny(glowna) && glowna.closest("thead").getBoundingClientRect().height > 1;
    if (naglowekWidoczny && glowna.getBoundingClientRect().width < 150) wynik0.push("ściśnięta kolumna główna " + idTabeli + " " + Math.round(glowna.getBoundingClientRect().width) + " px");
  }
  // Zakładki przewijanego paska liczą się tylko w jego widocznym polu (przewinięte poza pole są przycięte, nie nakładają się na przyciski).
  const pole = document.getElementById("nawigacja-glowna").getBoundingClientRect();
  const ramka = (el) => {
    const r = el.getBoundingClientRect();
    return el.matches("a[data-temat]") ? { left: Math.max(r.left, pole.left), right: Math.min(r.right, pole.right), top: r.top, bottom: r.bottom } : r;
  };
  const gora = [...document.querySelectorAll("#gora #logo, #gora a[data-temat], #gora #stan-polaczenia > *, #gora button[id^='przycisk-']")].filter(widoczny)
    .filter((el) => { const r = ramka(el); return r.right > r.left; });
  for (let i = 0; i < gora.length; i += 1) {
    for (let j = i + 1; j < gora.length; j += 1) {
      const a = ramka(gora[i]);
      const b = ramka(gora[j]);
      if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) wynik0.push("nakładanie w nagłówku: " + gora[i].className + " i " + gora[j].className);
    }
    if (ramka(gora[i]).right > window.innerWidth) wynik0.push("nagłówek poza ekranem: " + gora[i].className);
  }
  return wynik0;
}

// Strona ma tylko jasny wygląd: bez reguł zależnych od schematu systemu (CSS @media i matchMedia) układ przy ciemnym ustawieniu
// jest ten sam co przy jasnym, więc ciemne ustawienie wystarczy sprawdzić raz (wygląd, błędy skryptu). Gdy takie reguły się
// pojawią, układ i dostępność są znów sprawdzane przy obu ustawieniach na wszystkich szerokościach.
const ukladRegulyCiemnego = () => /prefers-color-scheme/.test(fs.readFileSync(path.join(katalog, "zywa.html"), "utf8"));

const UKLAD_TRASY = ["#/", "#/serwer/danaco-nexus", "#/serwer/danaco-nexus/dostep", "#/serwer/danaco-nexus/uslugi", "#/serwer/danaco-nexus/zadania", "#/serwer/danaco-nexus/zadania/danaco-aio-kopia.timer", "#/serwer/danaco-nexus/pamiec/procesy", "#/serwer/danaco-nexus/pamiec/swap", "#/serwer/danaco-nexus/procesy", "#/serwer/danaco-nexus/sesje", "#/serwer/danaco-nexus/maszyny", "#/serwer/danaco-nexus/siec", "#/serwer/danaco-nexus/kosz", "#/serwer/danaco-nexus/procesy/7002-8002", "#/serwer/danaco-nexus/aktualizacje",
  "#/serwer/danaco-nexus/alarmy/" + encodeURIComponent("dysk:/mnt/kopie_zapasowe/udzial_sieciowy_ovh_serwera_danaco:ostrzezenie"), ...TRASY_STRON];

async function scenariuszUkladu(przegladarka) {
  const trasy = UKLAD_TRASY;
  const ciemnyUklad = ukladRegulyCiemnego();
  for (const szerokosc of [400, 820, 1366, 1920]) {
    for (const schemat of ["light", "dark"]) {
      const pelny = schemat === "light" || ciemnyUklad;
      if (!pelny && szerokosc !== 1366) continue;
      const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc, schemat });
      await strona.goto(plik("zywa.html", "#/"));
      await naZywo(strona);
      const problemy = [];
      for (const trasa of pelny ? trasy : []) {
        await przejdz(strona, trasa, /\/kosz$/.test(trasa));
        for (const x of await strona.evaluate(ukladProblemy)) problemy.push(trasa + ": " + x);
      }
      const system = schemat === "dark" ? "system ciemny" : "system jasny";
      if (szerokosc === 1366) {
        const wyglad = await strona.evaluate(() => {
          const [r, g, b] = getComputedStyle(document.body).backgroundColor.match(/\d+/g).map(Number);
          return { jasnosc: Math.round(0.2126 * r + 0.7152 * g + 0.0722 * b), przelacznik: !!document.getElementById("przycisk-motyw") };
        });
        wynik(`wygląd 1366 px, ${system}: strona zawsze jasna, bez przełącznika motywu`, wyglad.jasnosc > 200 && !wyglad.przelacznik, JSON.stringify(wyglad));
      }
      if (pelny) wynik(`układ ${szerokosc} px, ${system}: brak poziomego przewijania, przyciętych komórek, ściśniętych nazw i ukrytej kolumny działań`, problemy.length === 0, problemy.slice(0, 4).join(" | "));
      if (szerokosc === 400) {
        await przejdz(strona, "#/serwer/danaco-nexus/uslugi");
        const karta = await strona.evaluate(() => getComputedStyle(document.querySelector('[data-table="uslugi-danaco-nexus"] tbody tr[data-row]')).display);
        wynik(`układ 400 px, ${system}: wiersze tabeli są kartami`, karta === "grid", karta);
      }
      wynik(`układ ${szerokosc} px, ${system}: brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
      await kontekst.close();
    }
  }
}

// Szerokości pośrednie w dwóch niezależnych scenariuszach (każdy zaczyna od 1460 px i zmienia rozmiar okna), żeby dzieliły się między procesy.
async function ukladSzerokosciPosrednie(przegladarka, szerokosci, opis) {
  const trasy = UKLAD_TRASY;
  const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc: 1460 });
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  const problemy = [];
  for (const szerokosc of szerokosci) {
    await strona.setViewportSize({ width: szerokosc, height: 900 });
    for (const trasa of trasy) {
      await przejdz(strona, trasa, /\/kosz$/.test(trasa));
      await strona.waitForTimeout(40);
      for (const x of await strona.evaluate(ukladProblemy)) problemy.push(szerokosc + " " + trasa + ": " + x);
    }
  }
  wynik(`układ: szerokości pośrednie ${opis} (także po zmianie rozmiaru okna) bez wystających tabel, ściśniętych nazw i nakładania w nagłówku`, problemy.length === 0, problemy.slice(0, 4).join(" | "));
  await przejdz(strona, "#/serwer/danaco-nexus/pamiec/swap");
  const swap = await strona.evaluate(() => ["Na dysku (swap)", "Pamięć"].map((k) => document.querySelector(`[data-table="pamiec-swap-danaco-nexus"] tbody tr[data-row] td[data-etykieta="${k}"]`).textContent.trim().replace(/\s+/g, " ")));
  wynik(`układ (${opis}): w widoku swap kolumna „Pamięć” pokazuje pamięć RAM, a nie ponownie swap`, swap[0] === "700 MiB" && swap[1].startsWith("250 MiB"), JSON.stringify(swap));
  wynik(`układ (szerokości pośrednie ${opis}): brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}
const scenariuszUkladuWaskiego = (przegladarka) => ukladSzerokosciPosrednie(przegladarka, [560, 640, 720, 1040], "560–1040 px");
const scenariuszUkladuSzerokiego = (przegladarka) => ukladSzerokosciPosrednie(przegladarka, [1120, 1200, 1240, 1460], "1120–1460 px");

/* ---------- Kroje osadzone jako data: ---------- */

async function scenariuszKrojow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("offline.html", "#/pomoc/slowniczek"));
  await strona.evaluate(() => document.fonts.ready);
  await strona.waitForTimeout(300);
  const stan = await strona.evaluate(async () => {
    const proba = document.createElement("p");
    proba.textContent = "Zażółć gęślą jaźń ZAŻÓŁĆ GĘŚLĄ JAŹŃ 0123456789";
    document.body.appendChild(proba);
    const wynik0 = {};
    for (const [nazwa, font] of [["Manrope", "600 16px Manrope"], ["Plus Jakarta Sans", '300 40px "Plus Jakarta Sans"'], ["DM Sans", '600 12px "DM Sans"']]) {
      await document.fonts.load(font, proba.textContent);
      const twarze = [...document.fonts].filter((f) => f.family.replace(/"/g, "") === nazwa);
      wynik0[nazwa] = { check: document.fonts.check(font, proba.textContent), zaladowane: twarze.filter((f) => f.status === "loaded").length, wszystkie: twarze.length };
    }
    proba.remove();
    return wynik0;
  });
  const ok = Object.values(stan).every((x) => x.check && x.zaladowane === 2 && x.wszystkie === 2);
  wynik("kroje: Manrope, Plus Jakarta Sans i DM Sans wczytane z obu podzbiorów (łaciński i polskie znaki)", ok, JSON.stringify(stan));
  wynik("kroje: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Dymki i klawiatura ---------- */

async function scenariuszDymkowIKlawiatury(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/uslugi"));
  await naZywo(strona);
  await strona.locator('[data-table="uslugi-danaco-nexus"] tbody [data-opis]').first().hover();
  await strona.waitForFunction(() => document.querySelector("#dymek") && !document.querySelector("#dymek").hidden, null, { timeout: 3000 });
  wynik("dymki: dymek po najechaniu na plakietkę stanu w tabeli", (await strona.locator("#dymek").innerText()).trim().length > 0);
  await strona.keyboard.press("Escape");
  wynik("dymki: Esc chowa dymek", await strona.locator("#dymek").isHidden());
  const bezOpisu = await strona.evaluate(() => [...document.querySelectorAll("#widok button, #gora button")].filter((b) => !b.closest("[data-opis]") && !b.closest("[data-opis-ref]") && !b.closest("[data-table], [data-filter-list], " + BEZ_DATA.sekcjaNaglowek + ", [aria-haspopup=\"menu\"], [role=\"menu\"]")).map((b) => b.textContent.trim() || b.getAttribute("aria-label")));
  wynik("dymki: każdy przycisk ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));
  wynik("dymki: każda kolumna ma opis", (await strona.evaluate(() => [...document.querySelectorAll("th")].filter((t) => !t.closest("[data-table]")).filter((t) => !t.hasAttribute("data-opis") && !t.hasAttribute("data-opis-ref")).length)) === 0);
  for (const trasa of ["#/serwer/danaco-nexus/pamiec/procesy", "#/serwer/danaco-nexus/procesy", "#/serwer/danaco-nexus/sesje", "#/serwer/danaco-nexus/siec", "#/serwer/danaco-nexus/kontenery", "#/serwer/danaco-nexus/naprawy"]) {
    await przejdz(strona, trasa);
    const refy = await strona.evaluate(() => [...document.querySelectorAll("#widok [data-opis-ref]")].filter((e) => e.getClientRects().length).map((e) => e.getAttribute("data-opis-ref")));
    const brakujace = [];
    for (const ref of new Set(refy)) {
      const el = strona.locator(`#widok [data-opis-ref="${ref}"]:visible`).first();
      await el.scrollIntoViewIfNeeded();
      await strona.keyboard.press("Shift");
      await el.focus();
      if (!(await strona.locator("#dymek").isVisible()) || !(await strona.locator("#dymek").innerText()).trim()) brakujace.push(ref);
    }
    wynik(`dymki ${trasa}: wszystkie odwołania do rejestru opisów dają dymek`, brakujace.length === 0, brakujace.join(", "));
  }
  await przejdz(strona, "#/serwer/danaco-nexus/pamiec/procesy");
  const pozycjaKrytycznego = strona.locator('[data-table^="pamiec-najwieksze"] tbody tr[data-row]', { hasText: "systemd" }).first().locator('[role="menuitem"][data-akcja="prc-end"]');
  wynik("klawiatura: pozycja „Zakończ” procesu krytycznego ma opis w dymku (data-opis)", ((await pozycjaKrytycznego.getAttribute("data-opis")) || "").length > 0);
  await przejdz(strona, "#/serwer/danaco-nexus/procesy");
  const wiszacy = strona.locator('[data-table^="procesy"] tbody tr[data-row]', { hasText: "tar" }).first();
  wynik("procesy: proces czekający na dysk ma „Zakończ” w menu i plakietkę „Czeka na dysk”", (await wiszacy.locator('[role="menuitem"][data-akcja="prc-end"]').count()) === 1 && /Czeka na dysk/.test(await wiszacy.innerText()));
  await strona.keyboard.press("Shift+?");
  await strona.locator("#okno-skrotow").waitFor({ state: "visible", timeout: 5000 });
  wynik("klawiatura: znak zapytania otwiera okno skrótów", /Skróty klawiszowe/.test(await strona.locator("#okno-skrotow").innerText()));
  await strona.locator("#okno-skrotow a", { hasText: "Pełna pomoc" }).click();
  await czekajNaTytul(strona, /Pomoc/);
  wynik("klawiatura: z okna skrótów do pełnej pomocy", (await strona.evaluate(() => location.hash)) === "#/pomoc");
  await strona.setViewportSize({ width: 820, height: 900 });
  await strona.locator("#przycisk-panelu").click();
  wynik("panel stron: przycisk otwiera panel ze wszystkimi stronami", await strona.locator("#panel-nawigacji").isVisible() && (await strona.locator("#przycisk-panelu").getAttribute("aria-expanded")) === "true");
  await strona.keyboard.press("Escape");
  wynik("panel stron: Esc zamyka panel i oddaje fokus", (await strona.locator("#panel-nawigacji").isHidden()) && (await strona.evaluate(() => document.activeElement.id)) === "przycisk-panelu");
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/pamiec"));
  await naZywo(strona);
  await strona.setViewportSize({ width: 400, height: 900 });
  const lista = strona.locator("#lista-obszarow");
  const ukryta = await lista.isHidden();
  await strona.locator("[aria-controls=\"lista-obszarow\"]").click();
  wynik("panel obszarów: na telefonie lista obszarów rozwija się przyciskiem", ukryta && (await lista.isVisible()));
  wynik("dymki i klawiatura: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Okno naprawy ---------- */

async function scenariuszOkienNaprawy(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/uslugi/danaco-nexus-api.service"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const tytulOkna = async () => (await okno.locator("h2").innerText()).trim();
  const tekst = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const otworzOkno = async () => { await strona.locator(BEZ_DATA.panelAkcji + " button", { hasText: "Uruchom ponownie" }).click(); };
  const zamknij = async () => { await strona.keyboard.press("Escape"); await okno.evaluate((d) => !d.open); };
  const bezOpisu = [];
  const sprawdzOpisyPrzyciskow = async (faza) => {
    for (const t of await okno.evaluate((d) => [...d.querySelectorAll("button")].filter((b) => !b.closest("[data-opis]")).map((b) => b.textContent.trim() || b.getAttribute("aria-label")))) bezOpisu.push(faza + ": " + t);
  };

  await stub("/_scenariusz", { przygotuj: "cel-zmienil-sie", wykonaj: "ok", wygasa_s: 120 });
  await otworzOkno();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  await sprawdzOpisyPrzyciskow("błąd");
  wynik("okno: odmowa przygotowania pokazuje komunikat usługi", (await tytulOkna()) === "Naprawa się nie udała" && /Komunikat usługi dla kodu cel-zmienil-sie/.test(await tekst()));
  await zamknij();

  await stub("/_scenariusz", { przygotuj: "smieci" });
  await otworzOkno();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("okno: odpowiedź nie-JSON nie pokazuje surowej treści", /nie rozumie/.test(await tekst()) && !/<html>/.test(await tekst()));
  await zamknij();

  await stub("/_scenariusz", { przygotuj: "zerwij" });
  await otworzOkno();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("okno: zerwane połączenie daje komunikat o braku łączności", /Nie udało się połączyć/.test(await tekst()));
  await zamknij();

  await stub("/_scenariusz", { przygotuj: "ok", wygasa_s: 3 });
  await otworzOkno();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  await sprawdzOpisyPrzyciskow("potwierdzenie");
  wynik("okno: zalogowany nie wpisuje hasła przy naprawie", (await okno.locator("input[type=password]").count()) === 0);
  wynik("okno: opis z usługi, ryzyko i możliwość cofnięcia", /Wykonać akcję restart-uslugi/.test(await tekst()) && /Ryzyko średnie/.test(await tekst()) && /Częściowo\./.test(await tekst()));
  await strona.waitForFunction(() => document.querySelector("#okno-akcji h2").textContent === "Czas na potwierdzenie minął", null, { timeout: 8000 });
  await sprawdzOpisyPrzyciskow("wygaśnięcie");
  await stub("/_scenariusz", { wygasa_s: 120 });
  await okno.locator("#okno-ponow").click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("okno: po wygaśnięciu można otworzyć potwierdzenie ponownie", /Potwierdź w ciągu/.test(await tekst()));
  await zamknij();

  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok" });
  await otworzOkno();
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  await sprawdzOpisyPrzyciskow("sukces");
  wynik("okno: sukces ze szczegółami po polsku", (await tytulOkna()) === "Naprawa wykonana" && /Stan po zmianie działa/.test(await tekst()) && !/\b(active|running)\b/.test(await tekst()), await tekst());
  await zamknij();
  wynik("okno: po zamknięciu fokus wraca do przycisku", /Uruchom ponownie/.test(await strona.evaluate(() => document.activeElement.textContent)));

  await stub("/_scenariusz", { wykonaj: "zerwij" });
  await otworzOkno();
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("okno: utrata połączenia w trakcie naprawy daje uczciwy komunikat", /Nie wiadomo, czy naprawa została wykonana/.test(await tekst()));
  await zamknij();
  wynik("okno: każdy przycisk okna naprawy ma opis we wszystkich fazach", bezOpisu.length === 0, bezOpisu.join(" | "));
  wynik("okno: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Zarządzanie usługami ---------- */

async function scenariuszZarzadzaniaUslugami(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/uslugi"));
  await naZywo(strona);
  // Lista na wspólnych klockach: `filter-list` (szukaj, chipy) i `data-table`; działanie główne `table-action`, reszta w menu „⋯” (`role=menuitem`).
  const KLUCZ = "uslugi-danaco-nexus";
  const tabela = strona.locator(`[data-table="${KLUCZ}"]`);
  const lista = strona.locator(`[data-filter-list="${KLUCZ}"]`);
  const wiersz = (nazwa) => tabela.locator(`tbody tr[data-row="${nazwa}"]`);
  const wyczysc = async () => { if (await lista.locator('[data-akcja="list-clear"]').count()) await lista.locator('[data-akcja="list-clear"]').first().click(); await strona.waitForTimeout(250); };
  const wybierzChip = async (wzorzec) => { await lista.locator("[data-filter]").filter({ hasText: wzorzec }).first().click(); await strona.waitForTimeout(250); };
  const nazwy = () => tabela.locator("tbody tr[data-row]").evaluateAll((el) => el.map((x) => x.getAttribute("data-row")));
  const szukaj = async (tekst) => { await lista.locator('[data-akcja="list-search"]').fill(tekst); await strona.waitForTimeout(300); };
  const menuWiersza = (nazwa) => wiersz(nazwa).locator('[role="menuitem"]').evaluateAll((el) => el.map((x) => x.getAttribute("data-akcja")).filter((a) => a && a !== "svc-journal" && a !== "table-action"));
  const glowna = (nazwa) => wiersz(nazwa).locator('[data-akcja="table-action"]').allTextContents().then((l) => l.map((t) => t.trim()));
  const przyciskiWiersza = async (nazwa) => JSON.stringify([await glowna(nazwa), await menuWiersza(nazwa)]);

  await lista.locator("[data-filter]").first().waitFor({ timeout: 10000 });
  const etykietyFiltrow = (await lista.locator("[data-filter]").allTextContents()).map((t) => t.replace(/\s*\(\d+\)$/, "").trim());
  wynik("usługi: chipy stanu, grupy i ważności (Błąd, Zatrzymana, Działa, Główne, Dodatkowe)", ["Błąd", "Zatrzymana", "Działa", "Główne", "Dodatkowe"].every((e) => etykietyFiltrow.includes(e)), etykietyFiltrow.join(", "));
  await wybierzChip(/^Błąd/);
  wynik("usługi: chip „Błąd” pokazuje tylko usługi z błędem", JSON.stringify(await nazwy()) === JSON.stringify(["danaco-zapis-kontrola.service"]), (await nazwy()).join(", "));
  await wyczysc();
  await wybierzChip(/^Zatrzymana/);
  const zatrzymane = await nazwy();
  wynik("usługi: chip „Zatrzymana” obejmuje także usługi dodatkowe (wyłączona, statyczna, zamaskowana)", ["danaco-kosz-czysc.service", "danaco-wylaczona-probna.service", "zablokowana-probna.service"].every((n) => zatrzymane.includes(n)), zatrzymane.join(", "));
  await wyczysc();
  await wybierzChip(/^Działa/);
  wynik("usługi: chip „Działa” nie pokazuje zatrzymanych", !(await nazwy()).includes("danaco-kosz-czysc.service") && (await nazwy()).includes("danaco-caddy.service"));
  await wyczysc();
  await szukaj("danaco-");
  wynik("usługi: szukanie „danaco-” pokazuje tylko usługi Danaco", (await nazwy()).length > 0 && (await nazwy()).every((n) => /^(grupa-)?danaco-/.test(n)));
  await wyczysc();
  await szukaj("zablokowana");
  wynik("usługi: szukanie po nazwie", JSON.stringify(await nazwy()) === JSON.stringify(["zablokowana-probna.service"]));
  wynik("usługi: zamaskowana ma etykietę z powodem zamiast działań", (await glowna("zablokowana-probna.service")).length === 0 && JSON.stringify(await menuWiersza("zablokowana-probna.service")) === JSON.stringify(["svc-blocked"]), await przyciskiWiersza("zablokowana-probna.service"));
  await wyczysc();

  await szukaj("danaco-nexus-api");
  wynik("usługi: działająca zwykła usługa ma „Restart” i „Zatrzymaj” w menu", await przyciskiWiersza("danaco-nexus-api.service") === JSON.stringify([["Restart"], ["svc-wylacz-usluge-przy-starcie", "svc-zatrzymaj-usluge"]]), await przyciskiWiersza("danaco-nexus-api.service"));
  await szukaj("ssh");
  wynik("usługi: SSH (usługa krytyczna) ma „Restart” i „Zatrzymaj”, bez etykiety „Chroniona”", !/Chroniona/.test(await wiersz("ssh.service").innerText()) && await przyciskiWiersza("ssh.service") === JSON.stringify([["Restart"], ["svc-wylacz-usluge-przy-starcie", "svc-zatrzymaj-usluge"]]), await przyciskiWiersza("ssh.service"));
  await szukaj("caddy");
  wynik("usługi: Caddy ma „Restart” i „Zatrzymaj”", await przyciskiWiersza("danaco-caddy.service") === JSON.stringify([["Restart"], ["svc-wylacz-usluge-przy-starcie", "svc-zatrzymaj-usluge"]]), await przyciskiWiersza("danaco-caddy.service"));
  await wyczysc();

  const okno = strona.locator("#okno-akcji");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const zamknij = async () => { await strona.keyboard.press("Escape"); await okno.evaluate((d) => !d.open); };

  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/danaco-nexus-api.service");
  const panel = strona.locator(BEZ_DATA.panelAkcji);
  const przyciskiPanelu = async () => (await panel.locator("button").allTextContents()).map((t) => t.trim());
  // Przy obciążonym serwerze testów panel wypełnia się po przejściu z opóźnieniem: warunek sprawdzamy do skutku, najdłużej 15 s.
  const doSkutku = async (warunek) => { for (let proba = 0; proba < 60 && !(await warunek()); proba += 1) await strona.waitForTimeout(250); return warunek(); };
  const panelMa = (oczekiwane) => doSkutku(async () => JSON.stringify((await przyciskiPanelu()).sort()) === JSON.stringify(oczekiwane));
  wynik("usługa działająca: panel „Co możesz zrobić” ma Uruchom ponownie, Zatrzymaj i Wyłącz przy starcie", await panelMa(["Uruchom ponownie", "Wyłącz przy starcie", "Zatrzymaj"]), (await przyciskiPanelu()).join("|"));
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120 });
  await panel.locator("button", { hasText: "Zatrzymaj" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const zapytanie = (await licznik()).ostatniePrzygotowanie;
  wynik("zatrzymanie: okno wysyła akcję i nazwę usługi", zapytanie && zapytanie.akcja === "zatrzymaj-usluge" && zapytanie.cel.jednostka === "danaco-nexus-api.service" && zapytanie.serwer === "danaco-nexus", JSON.stringify(zapytanie));
  wynik("zatrzymanie: okno pokazuje zależne usługi i witryny", /Zatrzymają się razem z nią danaco-worker-probny\.service/.test(await tekstOkna()) && /Witryny kierujące do niej ruch panel\.example\.pl/.test(await tekstOkna()), await tekstOkna());
  wynik("zatrzymanie: tytuł okna po polsku", (await okno.locator("h2").innerText()).trim() === "Zatrzymać usługę?");
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("zatrzymanie: wynik prostym językiem", (await okno.locator("h2").innerText()).trim() === "Naprawa wykonana" && /Akcja została wykonana/.test(await tekstOkna()));
  await zamknij();

  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/danaco-kosz-czysc.service");
  wynik("usługa zatrzymana: panel ma Uruchom i Włącz przy starcie", await panelMa(["Uruchom", "Włącz przy starcie"]),(await przyciskiPanelu()).join("|"));
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "blad-z-dziennikiem", wygasa_s: 120 });
  await panel.locator("button", { hasText: /^Uruchom$/ }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("uruchomienie: tytuł i przycisk okna po polsku", (await okno.locator("h2").innerText()).trim() === "Uruchomić usługę?" && (await okno.locator("#okno-wykonaj").textContent()).trim() === "Uruchom");
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("błąd startu: komunikat i ostatnie wiersze dziennika", /start zakończył się błędem/.test(await tekstOkna()) && /brak pliku ustawień/.test(await okno.locator(BEZ_DATA.dziennikBledu + " pre").innerText()), await tekstOkna());
  await zamknij();

  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/ssh.service");
  wynik("usługa krytyczna (SSH): panel ma uruchomienie ponowne, zatrzymanie i wyłączenie, bez napisu o ochronie", await panelMa(["Uruchom ponownie", "Wyłącz przy starcie", "Zatrzymaj"]) &&!/chronion|Zatrzymanie odcięłoby/i.test(await panel.innerText()), await panel.innerText());
  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/danaco-caddy.service");
  wynik("Caddy: uruchomienie ponowne i zatrzymanie jak każda usługa, bez powodu blokady", await doSkutku(async () => (await przyciskiPanelu()).includes("Uruchom ponownie") && (await przyciskiPanelu()).includes("Zatrzymaj")) &&!/chronion/i.test(await panel.innerText()), await panel.innerText());
  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/danaco-zadanie-statyczne.service");
  wynik("usługa statyczna: Uruchom, a włączanie z powodem", await panelMa(["Uruchom"]) &&/usługa wbudowana/.test(await panel.innerText()), await panel.innerText());
  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/zablokowana-probna.service");
  wynik("usługa zamaskowana: brak przycisków i powód", (await panel.locator("button").count()) === 0 && /zamaskowana/.test(await panel.innerText()), await panel.innerText());
  wynik("usługi: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszLogowania(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, { bezSesji: true });
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120 });
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/uslugi/danaco-nexus-api.service"));
  const ekran = strona.locator("#logowanie");
  const tekstEkranu = async () => (await ekran.innerText()).replace(/\s+/g, " ");
  const przycisk = strona.locator("#logowanie-zaloguj");
  await strona.waitForFunction(() => !document.querySelector("#logowanie-zaloguj")?.disabled, null, { timeout: 15000 });
  const ukryte = await strona.evaluate(() => ({ tresc: getComputedStyle(document.querySelector("#tresc")).display, nawigacja: getComputedStyle(document.querySelector("#nawigacja-glowna")).display }));
  wynik("logowanie: bez hasła widać tylko ekran logowania", (await ekran.isVisible()) && ukryte.tresc === "none" && ukryte.nawigacja === "none" && !/Połączono|nie odpowiada|null|undefined/.test(await tekstEkranu()), JSON.stringify(ukryte));
  wynik("logowanie: bez hasła strona nie pobiera stanu", (await licznik()).stan === 0);
  await przycisk.click();
  wynik("logowanie: puste hasło jest odrzucane", /Wpisz hasło/.test(await strona.locator("#logowanie-blad-tekst").innerText()));
  await strona.locator("#logowanie-haslo").fill("zle");
  await przycisk.click();
  await strona.waitForFunction(() => /nieprawidłowe/.test(document.querySelector("#logowanie-blad-tekst")?.textContent || ""), null, { timeout: 8000 });
  wynik("logowanie: złe hasło zostawia ekran logowania", await ekran.isVisible());
  await strona.locator("#logowanie-haslo").fill("dobre");
  await strona.locator("#logowanie-haslo").press("Enter");
  await strona.locator("#logowanie-wyslij-kod").waitFor({ timeout: 8000 });
  wynik("logowanie: po haśle drugi krok, bez danych", (await ekran.isVisible()) && /Potwierdź, że to Ty/.test(await tekstEkranu()) && (await licznik()).stan === 0);
  await strona.locator("#logowanie-wyslij-kod").click();
  await strona.locator("#logowanie-kod").waitFor({ timeout: 8000 });
  await strona.locator("#logowanie-kod").fill("000000");
  await strona.locator("#logowanie-kod").press("Enter");
  await strona.waitForFunction(() => /nieprawidłowy/.test(document.querySelector("#logowanie-blad-tekst")?.textContent || ""), null, { timeout: 8000 });
  wynik("logowanie: zły kod zostawia ekran logowania", await ekran.isVisible());
  await strona.locator("#logowanie-kod").fill("123456");
  await strona.locator("#logowanie-kod").press("Enter");
  await naZywo(strona);
  await czekajNaTytul(strona, /danaco-nexus-api/);
  wynik("logowanie: hasło i kod z e-maila otwierają stronę", !(await ekran.isVisible()) && /danaco-nexus-api/.test(await tytul(strona)));
  wynik("logowanie: stan pobierany z kluczem sesji", (await licznik()).autoryzacja === "Bearer sesja-2");

  const okno = strona.locator("#okno-akcji");
  await strona.locator(BEZ_DATA.panelAkcji + " button", { hasText: "Uruchom ponownie" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("logowanie: naprawa nie pyta o hasło", (await okno.locator("input[type=password]").count()) === 0);
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  const wyslane = (await licznik()).ostatnieWykonanie;
  wynik("logowanie: naprawa wysłana bez hasła, z kluczem sesji", wyslane && !wyslane.haslo && wyslane.autoryzacja === "Bearer sesja-2", JSON.stringify(wyslane));
  await strona.keyboard.press("Escape");

  await strona.reload();
  await naZywo(strona);
  wynik("logowanie: po odświeżeniu karta zostaje zalogowana", !(await ekran.isVisible()));

  await stub("/_scenariusz", { sesja: "wygasla" });
  await strona.waitForFunction(() => !document.querySelector("#logowanie").hidden, null, { timeout: 15000 });
  wynik("logowanie: wygaśnięcie sesji wraca do logowania z wyjaśnieniem", /Sesja wygasła/.test(await tekstEkranu()) && (await strona.evaluate(() => document.querySelectorAll("#widok table").length)) >= 0);
  await stub("/_scenariusz", { sesja: "ok" });
  await strona.locator("#logowanie-haslo").fill("dobre");
  await strona.locator("#logowanie-zaloguj").click();
  await strona.locator("#logowanie-wyslij-kod").click();
  await strona.locator("#logowanie-kod").fill("123456");
  await strona.locator("#logowanie-zaloguj").click();
  await naZywo(strona);
  await strona.locator("#przycisk-wyloguj").click();
  await strona.waitForFunction(() => !document.querySelector("#logowanie").hidden, null, { timeout: 8000 });
  // Strona najpierw wylogowuje się u siebie (ekran logowania), a dopiero potem wysyła wylogowanie do usługi.
  await czekajNaLicznik((l) => l.wyloguj >= 1);
  wynik("logowanie: kłódka wylogowuje i wysyła wylogowanie", (await licznik()).wyloguj === 1 && !(await strona.evaluate(() => sessionStorage.getItem("danaco-diagnostic-sesja"))));
  wynik("logowanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszBlokadyHasla(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, { bezSesji: true });
  await strona.goto(plik("zywa.html"));
  await strona.waitForFunction(() => !document.querySelector("#logowanie-zaloguj")?.disabled, null, { timeout: 15000 });
  await strona.locator("#logowanie-haslo").fill("zablokowane");
  await strona.locator("#logowanie-zaloguj").click();
  await strona.waitForFunction(() => /zablokowane/.test(document.querySelector("#logowanie-blad-tekst")?.textContent || ""), null, { timeout: 8000 });
  const przyciski = { zaloguj: await strona.locator("#logowanie-zaloguj").isDisabled(), niePamietam: await strona.locator("#logowanie-nie-pamietam").isDisabled() };
  wynik("blokada hasła: logowanie wyłączone, „Nie pamiętam hasła” dostępne", przyciski.zaloguj && !przyciski.niePamietam, JSON.stringify(przyciski));
  await strona.goto(plik("zywa.html", "?reset=bilet-1"));
  await strona.locator("#logowanie-nowe").waitFor({ timeout: 15000 });
  const formularz = { kod: await strona.locator("#logowanie-kod").count(), adres: await strona.evaluate(() => location.search) };
  wynik("blokada hasła: link z e-maila otwiera nowe hasło bez kodu i znika z adresu", formularz.kod === 0 && formularz.adres === "", JSON.stringify(formularz));
  await strona.locator("#logowanie-nowe").fill("odzyskane-1");
  await strona.locator("#logowanie-powtorz").fill("odzyskane-1");
  await strona.locator("#logowanie-zaloguj").click();
  await naZywo(strona);
  wynik("blokada hasła: nowe hasło z linku loguje od razu", !(await strona.locator("#logowanie").isVisible()) && (await licznik()).bilet === 1);
  wynik("blokada hasła: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}
// Formularze Profilu i Dodawania serwera stoją na klockach `form` + `form-actions`: pole to `#form-<formularz>-<pole>`, pasek akcji `[data-form-actions]`, a „Zastosuj” otwiera okno potwierdzenia.
const formPole = (strona, formularz, pole) => strona.locator("#form-" + formularz + "-" + pole);
const formZastosuj = (strona, formularz) => strona.locator(`[data-form-actions="${formularz}"] [data-akcja="apply"]`);
const formOkno = (strona) => strona.locator("#okno-potwierdzenia");
const formPotwierdz = async (strona) => {
  await formOkno(strona).waitFor({ state: "visible", timeout: 8000 });
  await formOkno(strona).locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 10000 });
};
const formToast = (strona, wzor) => strona.locator("#powiadomienia").filter({ hasText: wzor }).first().waitFor({ timeout: 8000 });
const profilKarta = (strona, karta) => strona.locator(`#widok a[data-karta="${karta}"]`).click();

async function scenariuszProfiluIResetu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120, sesja: "ok" });
  await strona.goto(plik("zywa.html", "#/profil"));
  await naZywo(strona);
  await strona.locator('[data-form="profile-password"]').waitFor({ timeout: 10000 });
  const karty = await strona.locator("#widok a[data-karta]").evaluateAll((el) => el.map((x) => x.getAttribute("data-karta")));
  wynik("profil: karty Konto, Urządzenia i Powiadomienia (karta w adresie)", karty.join() === "konto,urzadzenia,powiadomienia", karty.join());
  let widok = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("profil: karta Konto ma wygląd, hasło i adres e-mail", /Wygląd/.test(widok) && /Hasło/.test(widok) && /wlasciciel@example\.pl/.test(widok), widok.slice(0, 300));
  await formPole(strona, "profile-password", "obecne").fill("dobre");
  await formPole(strona, "profile-password", "nowe").fill("nowe-haslo-1");
  await formPole(strona, "profile-password", "powtorz").fill("inne-haslo-1");
  await strona.keyboard.press("Tab");
  await strona.locator('[data-pole="powtorz"] [role="alert"]').waitFor({ timeout: 5000 });
  wynik("profil: różne powtórzenie to błąd pod polem", /różnią/.test(await strona.locator('[data-pole="powtorz"] [role="alert"]').innerText()));
  await formZastosuj(strona, "profile-password").click();
  wynik("profil: różne powtórzenie nie otwiera okna i nic nie wysyła", !(await formOkno(strona).evaluate((d) => d.open)) && !(await licznik()).zmianaHasla);
  await formPole(strona, "profile-password", "powtorz").fill("nowe-haslo-1");
  await formZastosuj(strona, "profile-password").click();
  await formOkno(strona).waitFor({ state: "visible", timeout: 8000 });
  const podglad = (await formOkno(strona).innerText()).replace(/\s+/g, " ");
  wynik("profil: okno potwierdzenia pokazuje ryzyko, „Czy da się cofnąć” i ukryte hasła", /Zmienić hasło\?/.test(podglad) && /Ryzyko/i.test(podglad) && /Czy da się cofnąć/i.test(podglad) && /••••••••/.test(podglad) && !/nowe-haslo-1/.test(podglad), podglad.slice(0, 400));
  await formPotwierdz(strona);
  await formToast(strona, /Hasło zmienione/);
  wynik("profil: zmiana hasła wysłana i potwierdzona", (await licznik()).zmianaHasla.nowe === "nowe-haslo-1");
  wynik("profil: po zapisie pola haseł są puste", (await formPole(strona, "profile-password", "nowe").inputValue()) === "" && (await formPole(strona, "profile-password", "obecne").inputValue()) === "");
  await profilKarta(strona, "urzadzenia");
  await strona.locator('[data-table="profil-sesje"]').waitFor({ timeout: 8000 });
  widok = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("profil: karta Urządzenia ma klucze logowania i zalogowane urządzenia z tabel", /Komputer z Windows/.test(widok) && /To urządzenie/.test(widok) && (await strona.locator('[data-table="profil-klucze"]').count()) === 1, widok.slice(0, 300));
  await dtKlikAkcje(strona.locator('[data-table="profil-sesje"] tr[data-row="s2"] [data-akcja="table-action"]'));
  await formOkno(strona).waitFor({ state: "visible", timeout: 8000 });
  wynik("profil: wylogowanie innego urządzenia pyta w oknie potwierdzenia", /Wylogować urządzenie\?/.test(await formOkno(strona).innerText()) && (await licznik()).wylogowanaSesja === undefined);
  await formPotwierdz(strona);
  await formToast(strona, /Urządzenie wylogowane/);
  wynik("profil: wylogowanie innego urządzenia", (await licznik()).wylogowanaSesja === "s2");
  await strona.locator("#przycisk-wyloguj").click();
  await strona.locator("#logowanie-nie-pamietam").click();
  await strona.locator("#logowanie-nowe").waitFor({ timeout: 8000 });
  await strona.locator("#logowanie-kod").fill("123456");
  await strona.locator("#logowanie-nowe").fill("odzyskane-1");
  await strona.locator("#logowanie-powtorz").fill("odzyskane-1");
  await strona.locator("#logowanie-zaloguj").click();
  await strona.waitForFunction(() => document.querySelector("#logowanie").hidden || /nieprawid|różnią|Wpisz/.test(document.querySelector("#logowanie-blad-tekst")?.textContent || ""), null, { timeout: 8000 });
  const poResecie = { ekran: await strona.locator("#logowanie").isVisible(), reset: (await licznik()).reset, blad: await strona.evaluate(() => document.querySelector("#logowanie-blad-tekst")?.textContent || "") };
  wynik("reset: kod i nowe hasło logują od razu", !poResecie.ekran && poResecie.reset === 1, JSON.stringify(poResecie));
  wynik("profil i reset: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

// Aplikacja na telefon: manifest, service worker i sekcja „Telefon i powiadomienia”. Strona idzie z adresu http://127.0.0.1
// (kontekst bezpieczny), bo z dysku skrypt powiadomień się nie zarejestruje; subskrypcję push podmienia mock, bo prawdziwa
// wymaga usługi Google.
const TELEFON_MOCK_PUSH = () => {
  // Subskrypcja przeżywa odświeżenie strony jak prawdziwa: stan trzyma localStorage.
  const odczytaj = () => {
    if (!localStorage.getItem("mock-push")) return null;
    return {
      endpoint: "https://fcm.googleapis.com/fcm/send/probne-urzadzenie",
      options: { applicationServerKey: new Uint8Array(JSON.parse(localStorage.getItem("mock-push"))).buffer },
      toJSON() { return { endpoint: this.endpoint, expirationTime: null, keys: { p256dh: "BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8", auth: "BTBZMqHH6r4Tts7J_aSIgg" } }; },
      async unsubscribe() { localStorage.removeItem("mock-push"); return true; },
    };
  };
  const podmien = (nazwa, funkcja) => Object.defineProperty(PushManager.prototype, nazwa, { value: funkcja, configurable: true });
  podmien("getSubscription", async () => odczytaj());
  podmien("subscribe", async (opcje) => {
    localStorage.setItem("mock-push", JSON.stringify(Array.from(opcje.applicationServerKey)));
    return odczytaj();
  });
  Object.defineProperty(Notification, "requestPermission", { value: async () => "granted", configurable: true });
};
const TELEFON_UA_IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1";
const profilWidokTekst = async (strona) => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
// Dodawanie urządzenia z kluczem dostępu: wirtualny uwierzytelniacz Chromium zachowuje się jak Windows Hello. Strona idzie z
// http://localhost, bo identyfikator strony (rpId) nie może być adresem IP.
async function scenariuszKluczaDostepu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120, sesja: "ok", dodawanieUrzadzen: true });
  const cdp = await kontekst.newCDPSession(strona);
  await cdp.send("WebAuthn.enable");
  await cdp.send("WebAuthn.addVirtualAuthenticator", { options: { protocol: "ctap2", transport: "internal", hasResidentKey: true, hasUserVerification: true, isUserVerified: true, automaticPresenceSimulation: true } });
  await strona.goto(STUB.replace("127.0.0.1", "localhost") + "/#/profil?karta=urzadzenia");
  await naZywo(strona);
  const dodaj = strona.locator('[data-akcja="key-add"]');
  await dodaj.waitFor({ timeout: 10000 });
  await dodaj.click();
  await formOkno(strona).waitFor({ state: "visible", timeout: 8000 });
  wynik("klucz dostępu: dodanie urządzenia pyta w oknie potwierdzenia, nic nie trafia do usługi przed zgodą", /Dodać to urządzenie do logowania\?/.test(await formOkno(strona).innerText()) && !(await licznik()).urzadzenia);
  await formPotwierdz(strona);
  await formToast(strona, /Urządzenie dodane\./);
  wynik("klucz dostępu: pierwsze dodanie urządzenia trafia do usługi", (await licznik()).urzadzenia === 1);
  await strona.locator('[data-akcja="key-add"]').click();
  await formPotwierdz(strona);
  await formToast(strona, /To urządzenie jest już na liście\./);
  const widok = await profilWidokTekst(strona);
  wynik("klucz dostępu: to samo urządzenie dodane ponownie nie jest błędem i nie trafia drugi raz do usługi", (await licznik()).urzadzenia === 1 && !/Nie udało się dodać/.test(widok), widok.slice(0, 300));
  wynik("klucz dostępu: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszTelefonu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await kontekst.addInitScript(TELEFON_MOCK_PUSH);
  await strona.goto(STUB + "/#/profil?karta=powiadomienia");
  await strona.locator('[data-section="profil-telefon"]').waitFor({ timeout: 10000 });
  const manifest = await (await fetch(STUB + "/manifest.webmanifest")).json();
  const ikony = await Promise.all(manifest.icons.map(async (i) => { const r = await fetch(STUB + i.src); return r.status === 200 && r.headers.get("content-type") === "image/png"; }));
  wynik("telefon: manifest z nazwą, trybem aplikacji i dostępnymi ikonami", manifest.name === "Danaco Diagnostyka" && manifest.short_name === "Diagnostyka" && manifest.display === "standalone" && manifest.start_url === "/" && manifest.scope === "/"
    && manifest.icons.some((i) => i.sizes === "192x192") && manifest.icons.some((i) => i.sizes === "512x512") && manifest.icons.some((i) => i.purpose === "maskable") && ikony.every(Boolean), JSON.stringify(manifest));
  wynik("telefon: strona wskazuje manifest i ikonę dla iPhone'a", await strona.evaluate(() => document.querySelector('link[rel="manifest"]').getAttribute("href") === "/manifest.webmanifest" && document.querySelector('link[rel="apple-touch-icon"]').getAttribute("href") === "/ikony/apple-touch-ikona.png"));
  const skrypt = await strona.evaluate(async () => { const r = await navigator.serviceWorker.ready; return { adres: r.active.scriptURL, zakres: r.scope }; });
  wynik("telefon: service worker zarejestrowany i aktywny", skrypt.adres.endsWith("/service-worker.js") && skrypt.zakres === STUB + "/", JSON.stringify(skrypt));
  await strona.locator('[data-akcja="phone-enable"]').waitFor({ timeout: 10000 });
  let widok = await profilWidokTekst(strona);
  wynik("telefon: sekcja bez urządzeń i przycisk włączenia", /Powiadomienia nie są włączone na żadnym urządzeniu/.test(widok) && (await strona.locator('[data-akcja="phone-test"]').count()) === 0, widok.slice(0, 400));
  await strona.locator('[data-akcja="phone-enable"]').click();
  await formOkno(strona).waitFor({ state: "visible", timeout: 8000 });
  wynik("telefon: włączenie pyta w oknie potwierdzenia (ryzyko, „Czy da się cofnąć”), subskrypcja jeszcze nie idzie do usługi", /Włączyć powiadomienia na tym urządzeniu\?/.test(await formOkno(strona).innerText()) && !(await licznik()).subskrypcja);
  await formPotwierdz(strona);
  await formToast(strona, /Powiadomienia włączone na tym urządzeniu/);
  const zapis = (await licznik()).subskrypcja;
  wynik("telefon: subskrypcja wysłana do usługi z kluczami i nazwą urządzenia", !!zapis && zapis.subskrypcja.endpoint.startsWith("https://fcm.googleapis.com/") && !!zapis.subskrypcja.keys.p256dh && !!zapis.subskrypcja.keys.auth && zapis.nazwa.length > 0, JSON.stringify(zapis));
  await strona.waitForFunction(() => /To urządzenie/.test(document.querySelector('[data-table="telefon-urzadzenia"]')?.textContent || ""), null, { timeout: 8000 });
  wynik("telefon: urządzenie na liście i bez drugiego przycisku włączenia", (await strona.locator('[data-akcja="phone-enable"]').count()) === 0 && (await strona.locator('[data-akcja="phone-test"]').count()) === 1);
  await strona.locator('[data-akcja="phone-test"]').click();
  await formPotwierdz(strona);
  await formToast(strona, /Wysłano na 1 urządzenie/);
  wynik("telefon: próbne powiadomienie zlecone", (await licznik()).proba === 1);
  await strona.reload();
  await strona.waitForFunction(() => /To urządzenie/.test(document.querySelector('[data-table="telefon-urzadzenia"]')?.textContent || ""), null, { timeout: 10000 });
  wynik("telefon: po odświeżeniu strona rozpoznaje to urządzenie", true);
  await dtKlikAkcje(strona.locator('[data-table="telefon-urzadzenia"] [data-akcja="table-action"]').first());
  await formOkno(strona).waitFor({ state: "visible", timeout: 8000 });
  wynik("telefon: wyłączenie pyta w oknie potwierdzenia", /Wyłączyć powiadomienia na urządzeniu\?/.test(await formOkno(strona).innerText()) && !(await licznik()).usunietePowiadomienia);
  await formPotwierdz(strona);
  await strona.waitForFunction(() => /Powiadomienia nie są włączone na żadnym urządzeniu/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  // Lista urządzeń odświeża się równolegle z wyłączaniem subskrypcji w przeglądarce, więc jej treść nie oznacza końca wyłączania.
  const po = await doczekaj(() => strona.evaluate(async () => (await (await navigator.serviceWorker.ready).pushManager.getSubscription()) === null));
  wynik("telefon: usunięcie wyłącza też subskrypcję w przeglądarce", !!(await licznik()).usunietePowiadomienia && po);

  await strona.evaluate(() => window.dispatchEvent(Object.assign(new Event("beforeinstallprompt"), { prompt() {}, userChoice: Promise.resolve({ outcome: "accepted" }) })));
  await strona.locator('[data-akcja="phone-install"]').click();
  await formToast(strona, /Aplikacja zainstalowana/);
  wynik("telefon: przycisk instalacji aplikacji po zdarzeniu przeglądarki", true);
  wynik("telefon: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();

  const iphone = await otworz(przegladarka, { userAgent: TELEFON_UA_IPHONE, szerokosc: 390, wysokosc: 844 });
  await iphone.strona.goto(STUB + "/#/profil?karta=powiadomienia");
  await iphone.strona.locator('[data-section="profil-telefon"]').waitFor({ timeout: 10000 });
  await iphone.strona.locator("ol" + BEZ_DATA.telefonKroki).waitFor({ timeout: 10000 });
  widok = await profilWidokTekst(iphone.strona);
  wynik("telefon: iPhone w przeglądarce pokazuje 3 kroki dodania do ekranu początkowego", /Dodaj do ekranu początkowego/.test(widok) && (await iphone.strona.locator("ol" + BEZ_DATA.telefonKroki + " li").count()) === 3, widok.slice(0, 500));
  await iphone.kontekst.close();
  const aplikacjaIphone = await otworz(przegladarka, { userAgent: TELEFON_UA_IPHONE, szerokosc: 390, wysokosc: 844 });
  await aplikacjaIphone.kontekst.addInitScript(() => { Object.defineProperty(navigator, "standalone", { value: true }); });
  await aplikacjaIphone.strona.goto(STUB + "/#/profil?karta=powiadomienia");
  await aplikacjaIphone.strona.locator('[data-section="profil-telefon"]').waitFor({ timeout: 10000 });
  await aplikacjaIphone.strona.locator('[data-table="telefon-urzadzenia"]').waitFor({ timeout: 10000 });
  wynik("telefon: iPhone uruchomiony jako aplikacja bez instrukcji", (await aplikacjaIphone.strona.locator("ol" + BEZ_DATA.telefonKroki).count()) === 0);
  await aplikacjaIphone.kontekst.close();
}

async function scenariuszDodawaniaSerwera(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await kontekst.grantPermissions(["clipboard-read", "clipboard-write"]);
  await stub("/_scenariusz", { dodawanie: "ok" });
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  await strona.locator("a", { hasText: "Dodaj serwer" }).click();
  await formPole(strona, "server-add", "nazwa").waitFor({ timeout: 8000 });
  wynik("dodawanie: formularz z kontem danaco-official", (await formPole(strona, "server-add", "konto").inputValue()) === "danaco-official");
  await formPole(strona, "server-add", "nazwa").fill("Zła Nazwa");
  await formPole(strona, "server-add", "adres").fill("51.68.10.20");
  await strona.keyboard.press("Tab");
  await strona.locator('[data-pole="nazwa"] [role="alert"]').waitFor({ timeout: 5000 });
  wynik("dodawanie: błąd nazwy widoczny pod polem, jak w usłudze", /małe litery/.test(await strona.locator('[data-pole="nazwa"] [role="alert"]').innerText()));
  await formZastosuj(strona, "server-add").click();
  wynik("dodawanie: błędna nazwa nie otwiera okna potwierdzenia", !(await formOkno(strona).evaluate((d) => d.open)) && !(await licznik()).dodanie);
  await formPole(strona, "server-add", "nazwa").fill("danaco-backup");
  await formZastosuj(strona, "server-add").click();
  await formOkno(strona).waitFor({ state: "visible", timeout: 8000 });
  const okno = (await formOkno(strona).innerText()).replace(/\s+/g, " ");
  wynik("dodawanie: okno potwierdzenia z ryzykiem, skutkiem i podglądem nazwy", /Dodać serwer\?/.test(okno) && /danaco-backup/.test(okno) && /Ryzyko/i.test(okno) && /Czy da się cofnąć/i.test(okno), okno.slice(0, 400));
  await formPotwierdz(strona);
  await strona.waitForFunction(() => /dodany/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  const zrobione = await strona.locator('[data-section="dodawanie-postep"] [data-fact] ' + BEZ_DATA.plakietkaOk).count();
  wynik("dodawanie: trzy etapy zakończone i komunikat sukcesu", zrobione === 3 && (await licznik()).dodanie.nazwa === "danaco-backup", "zrobione: " + zrobione);
  await strona.locator('[data-akcja="more"]').click();
  await strona.locator('[role="menu"] [data-akcja="another"]').click();
  await stub("/_scenariusz", { dodawanie: "brak-dostepu" });
  await formPole(strona, "server-add", "nazwa").fill("danaco-backup");
  await formPole(strona, "server-add", "adres").fill("51.68.10.20");
  await formZastosuj(strona, "server-add").click();
  await formPotwierdz(strona);
  await strona.locator("[data-fact=\"key\"] pre").waitFor({ timeout: 10000 });
  wynik("dodawanie: brak dostępu SSH pokazuje klucz publiczny", /ssh-ed25519 AAAA/.test(await strona.locator("[data-fact=\"key\"] pre").innerText()));
  await strona.locator('[data-section="dodawanie-klucz"] [data-fact="key"] button').click();
  await strona.waitForFunction(() => /Skopiowano|ręcznie/.test(document.querySelector('[data-section="dodawanie-klucz"]').textContent), null, { timeout: 5000 });
  wynik("dodawanie: przycisk kopiowania klucza reaguje", true);
  await przejdz(strona, "#/serwer/danaco-server");
  // „Usuń serwer” stoi w menu „Więcej ▾” szkieletu strony; potwierdzenie to okno potwierdzenia z ryzykiem.
  await strona.locator('[data-akcja="more"]').click();
  await strona.locator('[role="menu"] [data-akcja="remove-server"]').click();
  await formOkno(strona).waitFor({ state: "visible", timeout: 8000 });
  wynik("usuwanie: okno potwierdzenia z wysokim ryzykiem, czerwonym przyciskiem i fokusem na „Anuluj”", /Usunąć serwer: danaco-server\?/.test(await formOkno(strona).innerText()) && (await formOkno(strona).locator('[data-akcja="confirm"].button-niebezpieczny').count()) === 1 && !(await licznik()).usuniety);
  await formPotwierdz(strona);
  await strona.waitForFunction(() => location.hash === "#/", null, { timeout: 8000 });
  wynik("usuwanie: potwierdzenie, wywołanie usługi i powrót na pulpit", (await licznik()).usuniety === "danaco-server");
  await przejdz(strona, "#/serwer/danaco-nexus");
  wynik("usuwanie: serwer naprawczy nie ma pozycji usunięcia", (await strona.locator('[data-akcja="remove-server"]').count()) === 0);
  wynik("dodawanie i usuwanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Kosz: przeglądanie i przywracanie ---------- */

async function scenariuszKosza(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await przejdz(strona, "#/serwer/danaco-nexus/kosz", true);
  const wiersze = koszWiersze(strona);
  const nazwy = async () => (await wiersze.locator(BEZ_DATA.plikNazwa).allInnerTexts()).map((x) => x.trim());
  wynik("kosz: lista wpisów, najnowsze usunięte na początku", JSON.stringify(await nazwy()) === JSON.stringify(["Caddyfile", "stary-projekt", "raport.txt", "dziennik-tygodnia.log"]), JSON.stringify(await nazwy()));
  const pierwszy = await wiersze.first().innerText();
  // Wpis mocka usunięto 3 godziny temu, więc tuż po północy czasu polskiego strona słusznie mówi „wczoraj”.
  const dzienPolski = (ms) => new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Warsaw" }).format(ms);
  const kiedyUsuniety = dzienPolski(Date.now() - 3 * 3600 * 1000) === dzienPolski(Date.now()) ? /dziś/ : /wczoraj/;
  // Kolumna „Skąd” ma niższy priorytet w data-table i przy 1366 px jest schowana (nie wchodzi do innerText), ale zostaje w DOM.
  const pelnyWiersz = await wiersze.first().textContent();
  wynik("kosz: skąd, kiedy, ile zajmuje i za ile zniknie", /\/etc\/caddy/.test(pelnyWiersz) && kiedyUsuniety.test(pierwszy) && /4\sKiB/.test(pierwszy) && /za \d+ godz/.test(pierwszy), pierwszy.replace(/\s+/g, " "));
  await strona.waitForFunction(() => /1\sMiB/.test(document.querySelector('[data-table="kosz"]')?.textContent || ""), null, { timeout: 8000 });
  wynik("kosz: rozmiar katalogu liczony osobno po wczytaniu listy", (await licznik()).rozmiaryKosza.length === 1);
  wynik("kosz: wpis tuż przed opróżnieniem wyróżniony", (await wiersze.filter({ hasText: "raport.txt" }).locator(BEZ_DATA.plakietkaUwaga).count()) === 1);

  await strona.locator('th button[data-kolumna="nazwa"]').click();
  wynik("kosz: sortowanie po nazwie", (await nazwy())[0] === "Caddyfile" && (await strona.locator("th[aria-sort=ascending]").count()) === 1, JSON.stringify(await nazwy()));
  await strona.locator('th button[data-kolumna="nazwa"]').click();
  wynik("kosz: drugie kliknięcie odwraca kolejność", (await nazwy())[0] === "stary-projekt", JSON.stringify(await nazwy()));
  await strona.locator('input[data-akcja="list-search"]').fill("RAPORT");
  wynik("kosz: szukanie po nazwie bez względu na wielkość liter", JSON.stringify(await nazwy()) === JSON.stringify(["raport.txt"]), JSON.stringify(await nazwy()));
  await strona.locator('input[data-akcja="list-search"]').fill("danaco-projects/x");
  wynik("kosz: szukanie po katalogu źródłowym", (await wiersze.count()) === 2);
  await strona.locator('[data-filter="usuniete.starsze"]').click();
  wynik("kosz: filtr bez wyników pokazuje stan pusty", /Nic nie pasuje do filtrów/.test(await strona.locator("#widok").innerText()));
  await strona.locator('#widok [data-akcja="list-clear"]').first().click();
  wynik("kosz: wyczyszczenie filtrów przywraca listę", (await wiersze.count()) === 4);

  await dtKlikAkcje(wiersze.filter({ hasText: "dziennik-tygodnia.log" }).locator('[data-akcja="trash-restore"]'));
  await koszPotwierdzOkno(strona);
  await strona.waitForFunction(() => /Przywrócono „dziennik-tygodnia\.log”: \/srv\/dane\/dziennik-tygodnia\.log/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  // Komunikat pojawia się przed odświeżeniem listy, więc liczba wierszy jest sprawdzana po odczekaniu na ponowne wczytanie.
  const liczbaWierszyPo = async (oczekiwana) => {
    const koniec = Date.now() + 8000;
    let liczba = await wiersze.count();
    while (liczba !== oczekiwana && Date.now() < koniec) {
      await strona.waitForTimeout(100);
      liczba = await wiersze.count();
    }
    return liczba;
  };
  wynik("kosz: przywrócenie jednym kliknięciem", (await licznik()).przywroc.konflikt === "zapytaj" && (await liczbaWierszyPo(3)) === 3);

  await dtKlikAkcje(wiersze.filter({ hasText: "raport.txt" }).locator('[data-akcja="trash-restore"]'));
  const okienkoPotwierdzenia = await strona.locator("#okno-potwierdzenia").innerText();
  wynik("kosz: przywrócenie pokazuje jedno okno potwierdzenia z ryzykiem i cofnięciem", /Przywrócić „raport\.txt”\?/.test(okienkoPotwierdzenia) && /Ryzyko/.test(okienkoPotwierdzenia) && /Czy da się cofnąć/i.test(okienkoPotwierdzenia), okienkoPotwierdzenia.replace(/\s+/g, " ").slice(0, 200));
  await koszPotwierdzOkno(strona);
  await strona.locator("#okno-kosza[open]").waitFor({ timeout: 8000 });
  const okno = await strona.locator("#okno-kosza").textContent();
  wynik("kosz: konflikt nazw pokazuje okno z trzema wyborami", /raport\.txt/.test(okno) && /Przywróć pod nową nazwą/.test(okno) && /Zamień — obecny trafi do kosza/.test(okno) && /Anuluj/.test(okno), okno.replace(/\s+/g, " "));
  await strona.locator("#okno-kosza button", { hasText: "Anuluj" }).click();
  wynik("kosz: anulowanie niczego nie zmienia", !(await strona.locator("#okno-kosza[open]").count()) && (await wiersze.count()) === 3 && (await licznik()).przywroc.konflikt === "zapytaj");
  await dtKlikAkcje(wiersze.filter({ hasText: "raport.txt" }).locator('[data-akcja="trash-restore"]'));
  await koszPotwierdzOkno(strona);
  await strona.locator("#okno-kosza[open]").waitFor({ timeout: 8000 });
  await strona.keyboard.press("Escape");
  wynik("kosz: Escape zamyka okno konfliktu bez zmian", !(await strona.locator("#okno-kosza[open]").count()) && (await wiersze.count()) === 3);
  await dtKlikAkcje(wiersze.filter({ hasText: "raport.txt" }).locator('[data-akcja="trash-restore"]'));
  await koszPotwierdzOkno(strona);
  await strona.locator("#okno-kosza[open]").waitFor({ timeout: 8000 });
  await strona.locator("#okno-kosza button", { hasText: "Przywróć pod nową nazwą" }).click();
  await strona.waitForFunction(() => /Przywrócono „raport\.txt”: \/danaco-nexus\/danaco-projects\/x\/raport \(przywrócone/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: przywrócenie pod nową nazwą", (await licznik()).przywroc.konflikt === "nowa-nazwa" && (await liczbaWierszyPo(2)) === 2);
  await dtKlikAkcje(wiersze.filter({ hasText: "Caddyfile" }).locator('[data-akcja="trash-restore"]'));
  await koszPotwierdzOkno(strona);
  await strona.locator("#okno-kosza[open]").waitFor({ timeout: 8000 });
  await strona.locator("#okno-kosza button", { hasText: "Zamień — obecny trafi do kosza" }).click();
  await strona.waitForFunction(() => /Przywrócono „Caddyfile”/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: zamiana istniejącego pliku", (await licznik()).przywroc.konflikt === "zamien" && (await liczbaWierszyPo(1)) === 1);

  await koszMenuWiersza(strona, wiersze.first(), "Usuń z kosza");
  await strona.locator("#okno-potwierdzenia").waitFor({ state: "visible", timeout: 8000 });
  wynik("kosz: usunięcie na stałe wymaga osobnego potwierdzenia z ostrzeżeniem o braku cofnięcia", /Usunąć .* na stałe\?/.test(await strona.locator("#okno-potwierdzenia").innerText()) && /Nie\./.test(await strona.locator("#okno-potwierdzenia").innerText()) && (await licznik()).usunietoZKosza === undefined);
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm-cancel"]').click();
  wynik("kosz: anulowanie usunięcia niczego nie usuwa", (await licznik()).usunietoZKosza === undefined && (await wiersze.count()) === 1);
  await koszMenuWiersza(strona, wiersze.first(), "Usuń z kosza");
  await koszPotwierdzOkno(strona);
  await strona.waitForFunction(() => /Kosz jest pusty/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: usunięcie na stałe po potwierdzeniu, pusty kosz", (await licznik()).usunietoZKosza.length === 1);
  wynik("kosz: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKoszaWielu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await przejdz(strona, "#/serwer/danaco-nexus/kosz", true);
  const wiersze = koszWiersze(strona);
  await wiersze.filter({ hasText: "dziennik-tygodnia.log" }).locator('[data-akcja="table-select"]').check();
  await wiersze.filter({ hasText: "stary-projekt" }).locator('[data-akcja="table-select"]').check();
  wynik("kosz: zaznaczanie kilku wpisów", (await strona.locator("[data-table] [data-zaznaczone]").getAttribute("data-zaznaczone")) === "2");
  await strona.locator('[data-akcja="trash-bulk-restore"]').click();
  const okienko = await strona.locator("#okno-potwierdzenia").innerText();
  wynik("kosz: jedno okno potwierdzenia dla wielu wpisów", /Przywrócić zaznaczone wpisy \(2\)\?/.test(okienko) && /dziennik-tygodnia\.log/.test(okienko) && /stary-projekt/.test(okienko), okienko.replace(/\s+/g, " ").slice(0, 200));
  await koszPotwierdzOkno(strona);
  await strona.waitForFunction(() => /Przywrócono: 2/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  // Komunikat pojawia się przed ponownym wczytaniem listy kosza (jak w scenariuszu kosza).
  wynik("kosz: przywracanie wielu naraz", (await licznik()).przywroc.wpisy.length === 2 && await doczekaj(async () => (await wiersze.count()) === 2));
  await wiersze.filter({ hasText: "Caddyfile" }).locator('[data-akcja="table-select"]').check();
  await wiersze.filter({ hasText: "raport.txt" }).locator('[data-akcja="table-select"]').check();
  await strona.locator('[data-akcja="trash-bulk-restore"]').click();
  await koszPotwierdzOkno(strona);
  await strona.locator("#okno-kosza[open]").waitFor({ timeout: 8000 });
  wynik("kosz: wiele konfliktów w jednym oknie", /Na tych miejscach coś już jest/.test(await strona.locator("#okno-kosza").innerText()) && (await strona.locator("#okno-kosza li").count()) === 2);
  await strona.locator("#okno-kosza button", { hasText: "Anuluj" }).click();
  await wiersze.filter({ hasText: "Caddyfile" }).locator('[data-akcja="table-select"]').check();
  await wiersze.filter({ hasText: "raport.txt" }).locator('[data-akcja="table-select"]').check();
  await strona.locator('[data-akcja="trash-bulk-delete"]').click();
  await koszPotwierdzOkno(strona);
  await strona.waitForFunction(() => /Usunięto z kosza na stałe: 2/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: usunięcie kilku wpisów na stałe po potwierdzeniu", (await licznik()).usunietoZKosza.length === 2);
  wynik("kosz (wielu): brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKoszaWyscigu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await przejdz(strona, "#/serwer/danaco-nexus/kosz", true);
  await stub("/_scenariusz", { kosz: "zniknal" });
  await dtKlikAkcje(koszWiersze(strona).filter({ hasText: "dziennik-tygodnia.log" }).locator('[data-akcja="trash-restore"]'));
  await koszPotwierdzOkno(strona);
  await strona.waitForFunction(() => /już zniknął z kosza/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: wpis, który zniknął w trakcie, daje zrozumiały komunikat", (await strona.locator(BEZ_DATA.poleBlad).count()) >= 1 && !/kod|wyjątek/i.test(await strona.locator(BEZ_DATA.poleBlad).first().innerText()));
  wynik("kosz (wyścig): brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKoszaPustegoIBezKosza(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await stub("/_scenariusz", { kosz: "pusty" });
  await strona.evaluate(() => { location.hash = "#/serwer/danaco-nexus/kosz"; });
  await strona.waitForFunction(() => /Kosz jest pusty/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: stan pusty", true);
  await stub("/_scenariusz", { kosz: "brak-kosza" });
  await strona.evaluate(() => { location.hash = "#/serwer/danaco-server/kosz"; });
  await strona.waitForFunction(() => /nie ma kosza/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: serwer bez kosza mówi o tym wprost", true);
  wynik("kosz (stany): brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKoszaWTelefonie(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc: 400 });
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await przejdz(strona, "#/serwer/danaco-nexus/kosz", true);
  const problemy = await strona.evaluate(ukladProblemy);
  wynik("kosz 400 px: bez poziomego przewijania i wystających elementów", problemy.length === 0, problemy.join(" | "));
  const etykiety = await strona.evaluate(() => [...document.querySelectorAll('[data-table="kosz"] tr[data-row]:first-child td[data-etykieta]')].map((td) => td.getAttribute("data-etykieta")));
  wynik("kosz 400 px: wiersz jako karta z datą, rozmiarem i terminem zniknięcia", ["Usunięto", "Rozmiar", "Zniknie za"].every((e) => etykiety.includes(e)) && (await koszWiersze(strona).first().locator('[data-akcja="trash-restore"]').count()) === 1, JSON.stringify(etykiety));
  await strona.locator('th button[data-kolumna="nazwa"]').first().click({ force: true }).catch(() => {});
  wynik("kosz 400 px: na karcie nazwa pierwszego wpisu jest widoczna", (await koszWiersze(strona).first().locator(BEZ_DATA.plikNazwa).innerText()).trim().length > 0);
  const axe = zrodloAxe();
  if (axe !== null) {
    await strona.evaluate(axe);
    const naruszenia = await strona.evaluate(async () => (await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")));
    wynik("kosz 400 px: dostępność (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
    await dtKlikAkcje(koszWiersze(strona).filter({ hasText: "raport.txt" }).locator('[data-akcja="trash-restore"]'));
    await koszPotwierdzOkno(strona);
    await strona.locator("#okno-kosza[open]").waitFor({ timeout: 8000 });
    await strona.evaluate(axe);
    const wOknie = await strona.evaluate(async () => (await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")));
    wynik("kosz 400 px: okno konfliktu bez naruszeń axe-core", wOknie.length === 0, wOknie.join("; "));
    await strona.keyboard.press("Escape");
  }
  wynik("kosz 400 px: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOkienKazdejNaprawy(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const przyciski = [
    ["zakończ proces (szczegóły procesu)", "#/serwer/danaco-nexus/procesy/7001-8001", BEZ_DATA.panelAkcji + " button"],
    ["zakończ program nadrzędny (lista procesów)", "#/serwer/danaco-nexus/procesy", { wiersz: '[data-table^="procesy"] tbody tr[data-row^="zombie:"]', pozycja: '[role="menuitem"][data-akcja="prc-end"]' }],
    ["uruchom ponownie usługę (lista usług)", "#/serwer/danaco-nexus/uslugi?q=nexus-api", '[data-table="uslugi-danaco-nexus"] tbody tr[data-row="danaco-nexus-api.service"] [data-akcja="table-action"]'],
    ["zwolnienie pamięci (naprawy)", "#/serwer/danaco-nexus/naprawy", '[data-akcja="repair-server-zwolnij-pamiec-podreczna"]'],
    ["zatrzymanie maszyny (szczegóły maszyny)", "#/serwer/danaco-nexus/maszyny/windows-1", BEZ_DATA.panelAkcji + " button"],
    ["restart serwera (naprawy)", "#/serwer/danaco-nexus/naprawy", '[data-akcja="repair-server-restart-serwera"]'],
    ["uruchom zadanie teraz (lista zadań)", "#/serwer/danaco-nexus/zadania", '[data-table="zadania-danaco-nexus"] tbody tr[data-row="danaco-kosz-czysc.timer"] [data-akcja="table-action"]'],
    ["wyłącz zadanie (szczegóły zadania)", "#/serwer/danaco-nexus/zadania/danaco-haslo-wyslij.timer", BEZ_DATA.panelAkcji + " button:text-is('Wyłącz zadanie'), " + BEZ_DATA.panelAkcji + " button[data-tekst='Wyłącz zadanie']"],
    ["włącz zadanie (szczegóły zadania)", "#/serwer/danaco-nexus/zadania/danaco-nexus-2-releases-intake.timer", BEZ_DATA.panelAkcji + " button:text-is('Włącz zadanie'), " + BEZ_DATA.panelAkcji + " button[data-tekst='Włącz zadanie']"],
  ];
  for (const [nazwa, trasa, selektor] of przyciski) {
    await przejdz(strona, trasa);
    let przycisk;
    if (typeof selektor === "string") przycisk = strona.locator(selektor).first();
    else {
      const wierszMenu = strona.locator(selektor.wiersz).first();
      await wierszMenu.scrollIntoViewIfNeeded();
      await wierszMenu.locator('[data-akcja="more"]').click();
      przycisk = wierszMenu.locator(selektor.pozycja);
    }
    await przycisk.first().scrollIntoViewIfNeeded().catch(() => {});
    await dtKlikAkcje(przycisk);
    await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
    const t = (await okno.innerText()).replace(/\s+/g, " ");
    const tlo = await okno.locator(BEZ_DATA.naprawaOcena + " " + BEZ_DATA.naprawaRyzyko).first().evaluate((e) => getComputedStyle(e).backgroundColor);
    wynik(`okno „${nazwa}”: co się stanie, ryzyko w kolorze i czy można cofnąć`, /Co się stanie/i.test(t) && /Ryzyko (niskie|średnie|wysokie)/.test(t) && /Czy można cofnąć/i.test(t) && tlo !== "rgba(0, 0, 0, 0)", tlo);
    await okno.getByRole("button", { name: "Anuluj" }).click();
  }
  wynik("okna każdej naprawy: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Zadania zaplanowane ---------- */

async function scenariuszZadan(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const wiersze = (klucz) => strona.locator(`[data-table="${klucz}"] tbody tr[data-row]`);

  const pulpit = await widok();
  wynik("zadania, pulpit: kafelek każdego serwera pokazuje liczbę zadań z błędem", (pulpit.match(/Zadania z błędem: 2/g) || []).length === 2, pulpit.slice(0, 300));
  wynik("zadania, pulpit: karta w skrócie sumuje zadania z błędem obu serwerów", /Zadania z błędem 4/.test(await strona.locator(BEZ_DATA.skrot).innerText().then((t) => t.replace(/\s+/g, " "))));
  const kafelki = await strona.locator("[data-tile-group]").count();
  await przejdz(strona, "#/serwer/danaco-nexus");
  wynik("zadania, strona serwera: kafelek obszaru „Zadania” z liczbą zadań i błędów", /Zadania\s+13 zadań, 2 z błędem, 1 spóźnione/.test((await strona.locator("[data-tile-group]").innerText()).replace(/\s+/g, " ")), String(kafelki));

  await przejdz(strona, "#/serwer/danaco-nexus/zadania");
  // Lista na wspólnych klockach: jedna tabela `zadania-<serwer>` (zadania Danaco przed systemowymi), chipy stanu i grupy, wiersz `tr[data-row=<timer>]`.
  const KLUCZ = "zadania-danaco-nexus";
  const tabelaZadan = strona.locator(`[data-table="${KLUCZ}"]`);
  const listaZadan = strona.locator(`[data-filter-list="${KLUCZ}"]`);
  const wierszZadania = (timer) => tabelaZadan.locator(`tbody tr[data-row="${timer}"]`);
  const idZadan = () => tabelaZadan.locator("tbody tr[data-row]").evaluateAll((el) => el.map((x) => x.getAttribute("data-row")));
  const wyczyscZadania = async () => { if (await listaZadan.locator('[data-akcja="list-clear"]').count()) await listaZadan.locator('[data-akcja="list-clear"]').first().click(); await strona.waitForTimeout(250); };
  const chipZadan = async (wzorzec) => { await listaZadan.locator("[data-filter]").filter({ hasText: wzorzec }).first().click(); await strona.waitForTimeout(250); };
  await tabelaZadan.waitFor({ timeout: 8000 });
  const fakt = async (id) => (await strona.locator(`[data-section="zadania-podsumowanie"] [data-fact="${id}"] ${BEZ_DATA.faktTekst}`).textContent()).replace(/\s+/g, " ").trim();
  wynik("zadania: podsumowanie — zadania, z błędem, spóźnione, trwają, wyłączone", (await fakt("razem")) === "13 (Danaco: 9)" && (await fakt("bledy")) === "2" && (await fakt("spoznione")) === "1" && (await fakt("trwaja")) === "1" && (await fakt("wylaczone")) === "1", [await fakt("razem"), await fakt("bledy"), await fakt("spoznione"), await fakt("trwaja"), await fakt("wylaczone")].join(" | "));
  const ids = await idZadan();
  wynik("zadania: wszystkie 13 zadań w jednej tabeli, najpierw z błędem i spóźnione", ids.length === 13 && ids[0] === "danaco-aio-kopia.timer" && ids[1] === "danaco-wtyczki-synchronizacja.timer", ids.join(", "));
  const kopia = (await wierszZadania("danaco-aio-kopia.timer").innerText()).replace(/\s+/g, " ");
  wynik("zadania: wiersz z błędem pokazuje wynik, przyczynę i harmonogram prostym językiem", /Błąd/.test(kopia) && /program zadania/i.test(kopia) && /codziennie o 21:15 UTC \(23:15 w Polsce\)/.test(kopia), kopia);
  wynik("zadania: zadanie spóźnione ma plakietkę „Spóźnione”", /Spóźnione/.test(await wierszZadania("danaco-wtyczki-synchronizacja.timer").innerText()));
  wynik("zadania: trwające zadanie nie ma przycisku, tylko „Trwa teraz”", /Trwa teraz/.test(await wierszZadania("danaco-nexus-seo-agregaty.timer").innerText()) && (await wierszZadania("danaco-nexus-seo-agregaty.timer").locator('[data-akcja="table-action"]').count()) === 0);
  wynik("zadania: zadanie bez możliwości uruchomienia ma w menu pozycję „Uruchomienie niedostępne”", (await wierszZadania("danaco-diagnostic-restart.timer").locator('[role="menuitem"][data-akcja="tsk-blocked"]').getAttribute("aria-disabled")) === "true");
  wynik("zadania: wyłączone zadanie ma plakietkę „Wyłączone”", /Wyłączone/.test(await wierszZadania("danaco-nexus-2-releases-intake.timer").textContent()));
  await chipZadan(/^Systemowe/);
  wynik("zadania: grupa „Systemowe” zostawia cztery zadania systemowe", (await idZadan()).length === 4, (await idZadan()).join(", "));
  await wyczyscZadania();
  await chipZadan(/^Błąd/);
  wynik("zadania: chip „Błąd” pokazuje błąd Danaco i błąd systemowy", JSON.stringify(await idZadan()) === JSON.stringify(["danaco-aio-kopia.timer", "e2scrub_all.timer"]), (await idZadan()).join(", "));
  await wyczyscZadania();
  await chipZadan(/^Danaco \(/);
  wynik("zadania: chip grupy „Danaco” ukrywa zadania systemowe", (await idZadan()).length === 9);
  await wyczyscZadania();
  await listaZadan.locator('[data-akcja="list-search"]').fill("kosz");
  await strona.waitForTimeout(300);
  wynik("zadania: szukanie po nazwie zawęża listę", JSON.stringify(await idZadan()) === JSON.stringify(["danaco-kosz-czysc.timer"]));
  await listaZadan.locator('[data-akcja="list-search"]').fill("zzzz");
  await strona.waitForTimeout(300);
  wynik("zadania: pusty wynik szukania daje podpowiedź z „Wyczyść filtr”", /Nic nie pasuje do filtrów/i.test(await listaZadan.locator(BEZ_DATA.filtrPusty).innerText()), await listaZadan.locator(BEZ_DATA.filtrPusty).innerText());
  await wyczyscZadania();

  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok" });
  await dtKlikAkcje(wierszZadania("danaco-kosz-czysc.timer").locator('[data-akcja="table-action"]'));
  const okno = strona.locator("#okno-akcji");
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("zadania: „Uruchom teraz” prosi usługę o przygotowanie akcji dla właściwego timera", przygotowanie && przygotowanie.akcja === "uruchom-zadanie-teraz" && przygotowanie.cel.jednostka === "danaco-kosz-czysc.timer" && przygotowanie.serwer === "danaco-nexus", JSON.stringify(przygotowanie));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("zadania: po potwierdzeniu akcja jest wykonana i okno pokazuje sukces", /Naprawa wykonana/.test(await okno.innerText()) && (await licznik()).wykonaj >= 1);
  await strona.keyboard.press("Escape");

  await przejdz(strona, "#/serwer/danaco-nexus/zadania/danaco-aio-kopia.timer");
  await strona.locator('[data-table="przebiegi-zadania"]').waitFor({ timeout: 8000 });
  const szczegoly = await widok();
  wynik("zadania, szczegóły: tytuł, harmonogram i wynik", /danaco-aio-kopia/.test(await tytul(strona)) && /codziennie o 21:15 UTC \(23:15 w Polsce\)/.test(szczegoly) && /Błąd/.test(szczegoly), szczegoly.slice(0, 200));
  wynik("zadania, szczegóły: przyczyna błędu z kodem wyjścia", /Co poszło nie tak.*kod wyjścia 3/.test(szczegoly) && /To kopia zapasowa/.test(szczegoly));
  wynik("zadania, szczegóły: historia ma trzy przebiegi z wynikami", (await wiersze("przebiegi-zadania").count()) === 3 && /Udany/.test(szczegoly) && /Bez wpisu o końcu/.test(szczegoly));
  const dziennik = await strona.locator(BEZ_DATA.dziennikZadania).innerText();
  wynik("zadania, szczegóły: dziennik ostatniego przebiegu z kolorami poziomów i bez sekretów", /pg_dump: error/.test(dziennik) && /password=•••/.test(dziennik) && !/hunter2/.test(dziennik)
    && (await strona.locator(BEZ_DATA.dziennikZadania + " " + BEZ_DATA.dziennikBlad).count()) === 2 && (await strona.locator(BEZ_DATA.dziennikZadania + " " + BEZ_DATA.dziennikUwaga).count()) === 1, dziennik.slice(0, 160));
  const zapytanie = (await licznik()).ostatnieSzczegolyZadania;
  wynik("zadania, szczegóły: strona pyta o właściwy serwer i zadanie", zapytanie && zapytanie.serwer === "danaco-nexus" && zapytanie.zadanie === "danaco-aio-kopia.timer", JSON.stringify(zapytanie));
  const panel = (await strona.locator(BEZ_DATA.panelAkcji).innerText()).replace(/\s+/g, " ");
  wynik("zadania, szczegóły: panel „Co możesz zrobić” ma przyciski uruchomienia i wyłączenia także dla kopii (zadanie krytyczne), bez etykiety „Chronione”", /Uruchom teraz/i.test(panel) && /Wyłącz zadanie/i.test(panel) && !/Chronione/i.test(panel), panel);
  wynik("zadania, szczegóły: ostrzeżenie o kopii w ryzyku", /Ryzyko średnie/.test(panel) || /średnie/.test(panel));
  const alarmPowiazany = await strona.locator("nav" + BEZ_DATA.szczegolyPowiazane + " a", { hasText: "Alarm" }).count();
  wynik("zadania, szczegóły: link do alarmu zadania w powiązanych", alarmPowiazany >= 1);

  await przejdz(strona, "#/serwer/danaco-nexus/zadania/man-db.timer");
  await strona.locator('[data-table="przebiegi-zadania"]').waitFor({ timeout: 8000 });
  await strona.locator(BEZ_DATA.panelAkcji + " button", { hasText: "Wyłącz zadanie" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const wylaczenie = (await licznik()).ostatniePrzygotowanie;
  wynik("zadania, szczegóły: „Wyłącz zadanie” dla zwykłego zadania prosi o właściwą akcję", wylaczenie && wylaczenie.akcja === "wylacz-zadanie" && wylaczenie.cel.jednostka === "man-db.timer", JSON.stringify(wylaczenie));
  await strona.keyboard.press("Escape");
  await przejdz(strona, "#/serwer/danaco-nexus/zadania/danaco-nexus-2-releases-intake.timer");
  wynik("zadania, szczegóły: wyłączone zadanie ma przycisk „Włącz zadanie”", (await strona.locator(BEZ_DATA.panelAkcji + " button", { hasText: "Włącz zadanie" }).count()) === 1);
  await przejdz(strona, "#/serwer/danaco-nexus/zadania/danaco-diagnostic-proba-zadania.timer");
  wynik("zadania, szczegóły: zadanie tymczasowe nie ma przełącznika włączenia", /Bez zmiany/i.test(await strona.locator(BEZ_DATA.panelAkcji).innerText()));
  await przejdz(strona, "#/serwer/danaco-nexus/zadania/danaco-nexus-seo-agregaty.timer");
  wynik("zadania, szczegóły: trwające zadanie nie ma przycisku uruchomienia", !/Uruchom teraz/i.test(await strona.locator(BEZ_DATA.panelAkcji).innerText()) && /Trwa teraz/i.test(await strona.locator(BEZ_DATA.panelAkcji).innerText()));
  await przejdz(strona, "#/serwer/danaco-nexus/zadania/danaco-nie-ma.timer");
  wynik("zadania, szczegóły: zadanie, którego już nie ma, daje komunikat zamiast pustej strony", /już nie ma na serwerze/.test(await widok()));

  await przejdz(strona, "#/serwer/danaco-nexus/alarmy");
  const wierszAlarmuZadania = strona.locator("#widok tr[data-row]", { hasText: "Kopia zapasowa nie została wykonana" });
  await wierszAlarmuZadania.waitFor({ timeout: 10000 });
  await wierszAlarmuZadania.locator('[data-akcja="table-toggle"]').click();
  await strona.locator("#widok tr[data-detail] [data-fact]").first().waitFor({ timeout: 8000 });
  wynik("zadania, alarmy: alarm zadania prowadzi do jego szczegółów (w rozwinięciu wiersza)", (await strona.locator('#widok tr[data-detail] a[href*="zadania/danaco-aio-kopia.timer"]').count()) >= 1 && /Kopia zapasowa nie została wykonana/.test(await widok()));

  await stub("/_scenariusz", { zadania: "blad" });
  await przejdz(strona, "#/serwer/danaco-nexus/zadania/danaco-wtyczki-synchronizacja.timer");
  await strona.getByText(/Brak połączenia SSH/).first().waitFor({ timeout: 10000 });
  wynik("zadania, szczegóły: błąd odczytu historii daje komunikat i przycisk „Spróbuj ponownie”", (await strona.getByRole("button", { name: "Spróbuj ponownie" }).count()) === 1);
  await stub("/_scenariusz", { zadania: "pusty" });
  await strona.getByRole("button", { name: "Spróbuj ponownie" }).click();
  await strona.locator('[data-table="przebiegi-zadania"]').waitFor({ timeout: 10000 });
  wynik("zadania, szczegóły: zadanie bez przebiegów pokazuje pustą historię i pusty dziennik", /nie ma jeszcze żadnych przebiegów/.test(await widok()) && /Dziennik ostatniego przebiegu jest pusty/.test(await widok()));
  await stub("/_scenariusz", { zadania: "ok" });

  await strona.setViewportSize({ width: 400, height: 900 });
  await przejdz(strona, "#/serwer/danaco-nexus/zadania");
  const karta = await strona.evaluate(() => getComputedStyle(document.querySelector('[data-table="zadania-danaco-nexus"] tbody tr[data-row]')).display);
  wynik("zadania, 400 px: wiersze tabeli są kartami", karta === "grid", karta);

  const offline = await otworz(przegladarka);
  await offline.strona.goto(plik("offline.html", "#/serwer/danaco-nexus/zadania/danaco-aio-kopia.timer"));
  await offline.strona.waitForFunction(() => /Brak połączenia/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  const tekstOffline = (await offline.strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("zadania, bez połączenia: historia i dziennik wymagają połączenia, a przyciski napraw są wyłączone", /Historia i dziennik są dostępne, gdy strona ma połączenie/.test(tekstOffline)
    && (await offline.strona.locator(BEZ_DATA.panelAkcji + ' button:not([aria-disabled="true"])').count()) === 0, tekstOffline.slice(0, 200));
  wynik("zadania: brak błędów skryptu", bledy.length === 0 && offline.bledy.length === 0, JSON.stringify([...bledy, ...offline.bledy]));
  await offline.kontekst.close();
  await kontekst.close();
}

async function scenariuszRestartuSerwera(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120 });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/naprawy"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  await dtKlikAkcje(strona.locator('[data-akcja="repair-server-restart-serwera"]'));
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("restart serwera: zwykłe okno z ryzykiem wysokim, bez hasła i bez pola do wpisywania nazwy serwera", (await okno.locator("input").count()) === 0 && /Ryzyko wysokie/.test(await okno.innerText()) && !/wpisz/i.test(await okno.innerText()));
  await strona.mouse.move(0, 0);
  const zaslonieta = await strona.evaluate(() => {
    const przycisk = document.querySelector("#okno-wykonaj");
    przycisk.scrollIntoView({ block: "center" });
    const r = przycisk.getBoundingClientRect();
    return !przycisk.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2));
  });
  wynik("restart serwera: przycisk zatwierdzenia nie jest zasłonięty dymkiem", !zaslonieta);
  wynik("restart serwera: samo otwarcie okna niczego nie wysyła", (await licznik()).wykonaj === 0);
  await okno.getByRole("button", { name: "Anuluj" }).click();
  const fokusPoAnulowaniu = await strona.evaluate(() => ({ znacznik: document.activeElement.tagName, klasa: String(document.activeElement.className), tekst: (document.activeElement.textContent || "").trim().slice(0, 60), etykieta: document.activeElement.getAttribute("aria-label") }));
  wynik("restart serwera: anulowanie zamyka okno i oddaje fokus przyciskowi", !(await okno.evaluate((d) => d.open)) && /Uruchom serwer ponownie/.test(fokusPoAnulowaniu.tekst + " " + (fokusPoAnulowaniu.etykieta || "")), JSON.stringify(fokusPoAnulowaniu));
  wynik("restart serwera: historia napraw z dziennika usługi", /Zwolnienie pamięci podręcznej/.test(await strona.locator('[data-table="naprawy"]').innerText()) && /Odmowa: złe hasło/.test(await strona.locator('[data-table="naprawy"]').innerText()));
  wynik("restart serwera: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Dostęp: sprawdzenie, wzorzec, przywracanie, obcy klucz, tunel ---------- */

async function scenariuszDostepu(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120, dostep: "nie-zapisany" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/dostep"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const bezOpisu = [];
  const opisyOkna = async (faza) => {
    for (const t of await okno.evaluate((d) => [...d.querySelectorAll("button")].filter((b) => !b.closest("[data-opis]")).map((b) => b.textContent.trim() || b.getAttribute("aria-label")))) bezOpisu.push(faza + ": " + t);
  };
  await strona.waitForFunction(() => /wzorzec nie jest jeszcze zapamiętany/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dostęp: bez wzorca strona mówi prosto, że wzorca nie ma", /Klucze logowania.*wzorzec nie jest jeszcze zapamiętany/.test(await widok()));
  const przywroc = strona.locator('button:text-is("Przywróć dostęp"), button[data-tekst="Przywróć dostęp"]');
  wynik("dostęp: przycisk „Przywróć dostęp” jest wyłączony bez wzorca", (await przywroc.getAttribute("aria-disabled")) === "true");
  await przywroc.click({ force: true });
  wynik("dostęp: kliknięcie wyłączonego przycisku podaje powód", /Najpierw zapamiętaj obecny dostęp jako wzorzec/.test(await strona.locator("#powiadomienia").innerText()));

  await stub("/_scenariusz", { dostep: "roznice" });
  await strona.locator('button:text-is("Sprawdź dostęp"), button[data-tekst="Sprawdź dostęp"]').click();
  await strona.waitForFunction(() => /1 brakuje/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const t = await widok();
  wynik("dostęp: stan w prostych słowach (klucze, tunel, komputer, dyski, sesje Claude)",
    /Klucze logowania.*1 brakuje, 1 obcy klucz/.test(t) && /Tunel między serwerami.*nie działa połączenie z danaco-server/.test(t) && /Komputer właściciela.*nie połączył się z tunelem/.test(t)
    && /Dyski sieciowe komputera.*ostatnie połączenie/.test(t) && /Sesje Claude.*hasło ustawione/.test(t), t.slice(0, 400));
  wynik("dostęp: przycisk „Przywróć dostęp” jest duży i aktywny przy różnicach", (await przywroc.getAttribute("aria-disabled")) === null && (await przywroc.evaluate((e) => e.getBoundingClientRect().height)) >= 60);
  // Klucze w tabeli (karta „Klucze”): brakujący i obcy klucz; usunięcie tylko dla obcego (w menu wiersza lub w zbiorczym pasku).
  await przejdz(strona, "#/serwer/danaco-nexus/dostep?karta=klucze");
  await strona.locator('[data-table="dostep-klucze"]').waitFor({ timeout: 10000 });
  const kluczeTekst = (await strona.locator('[data-table="dostep-klucze"]').innerText()).replace(/\s+/g, " ");
  const wierszeKluczy = strona.locator('[data-table="dostep-klucze"] tr[data-row]');
  const obcy = wierszeKluczy.filter({ hasText: "Obcy" });
  await obcy.locator('[data-akcja="more"]').click();
  const pozycjeObcego = await strona.locator('[role="menu"]:not([hidden]) [role="menuitem"]').allInnerTexts();
  await strona.keyboard.press("Escape");
  const brakujacy = wierszeKluczy.filter({ hasText: "Brakuje" });
  wynik("dostęp: tabela kluczy pokazuje brakujący i obcy klucz oraz usunięcie tylko dla obcego", /Brakuje/.test(kluczeTekst) && /Obcy/.test(kluczeTekst) && pozycjeObcego.some((p) => /Usuń obcy klucz/.test(p)) && (await brakujacy.locator('[role="menuitem"]', { hasText: "Usuń obcy klucz" }).count()) === 0, pozycjeObcego.join("|"));
  wynik("dostęp: odcisk jest skrócony, a treści klucza nie ma na stronie", !/ssh-ed25519 AAAA/.test(kluczeTekst) && /SHA256:[A-Za-z0-9+/]{4,}…/.test(kluczeTekst), kluczeTekst.slice(0, 300));
  await przejdz(strona, "#/serwer/danaco-nexus/dostep");

  await przywroc.click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  await opisyOkna("przywracanie");
  wynik("dostęp: przywracanie to zwykłe okno potwierdzenia, bez hasła i bez pola do wpisywania słowa", (await okno.locator("input").count()) === 0 && !/wpisz/i.test(await tekstOkna()));
  wynik("dostęp: samo otwarcie okna nie wysyła żądania", (await licznik()).wykonaj === 0);
  const przed = (await licznik()).dostep;
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  await opisyOkna("sukces");
  const sukces = await tekstOkna();
  wynik("dostęp: sukces wypisuje zmiany po polsku", /Gotowe/.test(sukces) && /Dostęp przywrócony \(2 zmiany\)/.test(sukces) && /Konto admin: dodano klucz danaco-admin@danaco-pc/.test(sukces) && /Przywrócono plik ustawień sshd/.test(sukces), sukces);
  wynik("dostęp: do usługi poszedł sam token, bez wpisanego słowa", JSON.stringify((await licznik()).wykonanieDostepu.pola) === JSON.stringify(["token"]), JSON.stringify((await licznik()).wykonanieDostepu));
  await strona.keyboard.press("Escape");
  await czekajNaLicznik((l) => l.dostep > przed);
  wynik("dostęp: po naprawie stan jest sprawdzany ponownie", (await licznik()).dostep > przed, String((await licznik()).dostep) + " > " + przed);

  await przejdz(strona, "#/serwer/danaco-nexus/dostep?karta=klucze");
  await strona.locator('[data-table="dostep-klucze"]').waitFor({ timeout: 10000 });
  await strona.locator('[data-table="dostep-klucze"] tr[data-row]', { hasText: "Obcy" }).locator('[data-akcja="more"]').click();
  await strona.locator('[role="menu"]:not([hidden]) [role="menuitem"]', { hasText: "Usuń obcy klucz" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("dostęp: usunięcie obcego klucza ma osobne okno z ryzykiem, bez słowa do wpisania", /Usunąć obcy klucz/.test(await tekstOkna()) && !/wpisz/i.test(await tekstOkna()) && (await okno.locator("input").count()) === 0);
  await opisyOkna("obcy klucz");
  await okno.getByRole("button", { name: "Anuluj" }).click();
  await przejdz(strona, "#/serwer/danaco-nexus/dostep");

  await strona.locator('button:text-is("Zapamiętaj wzorzec"), button[data-tekst="Zapamiętaj wzorzec"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("dostęp: zapamiętanie wzorca ma własne okno potwierdzenia", /Zapamiętać obecny dostęp jako wzorzec/.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Anuluj" }).click();

  await przejdz(strona, "#/serwer/danaco-nexus/dostep?karta=tunel");
  await strona.locator('[data-klucz="dostep|tunel|restart"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("dostęp: restart tunelu nie wymaga wpisywania słowa", (await okno.locator("input").count()) === 0 && /Uruchomić tunel ponownie/.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Anuluj" }).click();

  await przejdz(strona, "#/serwer/danaco-nexus");
  const kafelek = (await (await obszaryKafelek(strona, "dostep")).innerText()).replace(/\s+/g, " ");
  wynik("dostęp: kafelek serwera pokazuje, co jest do naprawy", /Klucze logowania/.test(kafelek) && /Wymaga reakcji/.test(kafelek), kafelek);

  await stub("/_scenariusz", { dostep: "zgodny" });
  await przejdz(strona, "#/serwer/danaco-server/dostep");
  await strona.waitForFunction(() => /Dostęp serwera danaco-server/.test(document.querySelector("#widok").textContent) && /Zapamiętany/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const zgodny = strona.locator('button:text-is("Przywróć dostęp"), button[data-tekst="Przywróć dostęp"]');
  wynik("dostęp: zgodny stan wyłącza przywracanie", (await zgodny.getAttribute("aria-disabled")) === "true" && /Klucze logowania.*w porządku/.test(await widok()));
  await zgodny.click({ force: true });
  wynik("dostęp: przycisk przy zgodnym stanie mówi, że nie ma czego przywracać", /nie ma czego przywracać/.test(await strona.locator("#powiadomienia").innerText()));

  await stub("/_scenariusz", { dostep: "blad" });
  await strona.locator('button:text-is("Sprawdź dostęp"), button[data-tekst="Sprawdź dostęp"]').click();
  await strona.waitForFunction(() => /Nie udało się sprawdzić dostępu/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dostęp: błąd sprawdzenia pokazany po polsku, bez surowej odpowiedzi", /Nie udało się sprawdzić dostępu/.test(await widok()) && !/blad-wykonania/.test(await widok()));
  wynik("dostęp: każdy przycisk okien ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));
  wynik("dostęp: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Aktualizacje systemu ---------- */

function aktualizacjeStan(zmiana) {
  const stan = stanBazowy();
  const nexus = stan.serwery["danaco-nexus"];
  zmiana(nexus.aktualizacje, nexus, stan);
  return stan;
}
const aktualizacjeZadanieProbne = (pola) => Object.assign({ stan: "trwa", rodzaj: "wszystkie", start: new Date(Date.now() - 90000).toISOString().replace(/\.\d+Z$/, "Z"), koniec: null, przyczyna: null, wiersze: ["Pobieranie: libsoup-3.0-0", "Rozpakowywanie libsoup-3.0-0"] }, pola);

// Wyłączony serwer (na produkcji danaco-system, danaco-web, danaco-data) nie ma czego odczytać: widoki mówią o tym same i nie pytają usługi
// (dotąd każde wejście dawało 404 z odczytu zarządzania albo 502 ze sprawdzenia dostępu i czerwony błąd w konsoli).
async function scenariuszWylaczonegoSerwera(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120, dostep: "roznice" });
  const stan = stanBazowy();
  stan.serwery["danaco-web"] = { serwer: "danaco-web", osiagalny: false, wylaczony: true, powod: "Serwer danaco-web jest wyłączony.", ostatni_stan: null };
  stan.kolejnosc = [...stan.kolejnosc, "danaco-web"];
  await stub("/_stan", stan);
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  try {
    await strona.goto(plik("zywa.html", "#/serwer/danaco-web/procesor"));
    await naZywo(strona);
    const przed = await licznik();
    for (const obszar of ["procesor", "pamiec", "dyski", "dostep", "kontenery", "konta"]) {
      await przejdz(strona, "#/serwer/danaco-web/" + obszar);
      await strona.waitForFunction(() => /wyłączony/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
    }
    await przejdz(strona, "#/serwer/danaco-web");
    await strona.waitForTimeout(500);
    const po = await licznik();
    wynik("wyłączony serwer: widoki mówią, że serwer jest wyłączony", /wyłączony/.test(await strona.locator("#widok").innerText()));
    wynik("wyłączony serwer: wejście w obszary nie pyta usługi o odczyty zarządzania", (po.odczytyZarzadzania || 0) === (przed.odczytyZarzadzania || 0), JSON.stringify([przed.odczytyZarzadzania, po.odczytyZarzadzania]));
    wynik("wyłączony serwer: wejście w dostęp nie pyta usługi o sprawdzenie dostępu", (po.dostep || 0) === (przed.dostep || 0), JSON.stringify([przed.dostep, po.dostep]));
    wynik("wyłączony serwer: brak błędów w konsoli", bledy.length === 0, bledy.join(" | "));
  } finally {
    await kontekst.close();
    await stub("/_stan", stanBazowy());
  }
}

async function scenariuszAktualizacji(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120 });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/aktualizacje"));
  await naZywo(strona);
  const widok = strona.locator("#widok");
  const tresc = async () => (await widok.innerText()).replace(/\s+/g, " ").toLowerCase();
  // Dziennik automatycznych aktualizacji przychodzi osobnym odczytem po narysowaniu widoku: test czeka na jego treść, zamiast czytać widok od razu.
  await strona.waitForFunction(() => /zainstalowano poprawki/i.test(document.querySelector("#widok").textContent), null, { timeout: 8000 }).catch(() => {});
  const t = await tresc();
  const pelna = (await widok.textContent()).replace(/\s+/g, " ").toLowerCase();
  const fakt = async (id) => (await strona.locator(`[data-section="aktualizacje-podsumowanie"] [data-fact="${id}"] ${BEZ_DATA.faktTekst}`).textContent()).replace(/\s+/g, " ").trim().toLowerCase();
  wynik("aktualizacje: liczby u góry (bezpieczeństwa, wszystkie, restart)", (await fakt("bezpieczenstwa")) === "3" && /6 i 1 wstrzymana/.test(await fakt("wszystkie")) && /potrzebny od/.test(await fakt("restart")), [await fakt("bezpieczenstwa"), await fakt("wszystkie"), await fakt("restart")].join(" | "));
  const liczbaWPanelu = await strona.locator("#lista-obszarow a", { hasText: "Aktualizacje" }).first().innerText();
  wynik("aktualizacje: liczba poprawek bezpieczeństwa w panelu obszarów", /3/.test(liczbaWPanelu), liczbaWPanelu);
  const tabela = (await strona.locator('[data-table="aktualizacje-danaco-nexus"]').innerText()).replace(/\s+/g, " ").toLowerCase();
  wynik("aktualizacje: tabela pakietów z wersjami i rodzajem", /libsoup-3\.0-0/.test(tabela) && /3\.6\.6-1 → 3\.6\.6-1ubuntu0\.1/.test(tabela) && /bezpieczeństwo/.test(tabela) && /nowy pakiet/.test(tabela) && /openssh-server.*wstrzymana/.test(tabela), tabela.slice(0, 500));
  wynik("aktualizacje: powód restartu i dziennik automatycznych aktualizacji", /powód: linux-base, linux-image-7\.0\.0-38-generic/.test(t) && /zainstalowano poprawki/.test(pelna) && /12 pakietów/.test(pelna));
  const nazwyPrzyciskow = (await widok.locator(BEZ_DATA.przyciskRzad + " button").allTextContents()).map((x) => x.trim());
  wynik("aktualizacje: cztery przyciski we wskazanej kolejności", JSON.stringify(nazwyPrzyciskow) === JSON.stringify(["Zainstaluj poprawki bezpieczeństwa", "Zainstaluj wszystkie", "Sprawdź teraz", "Uruchom ponownie serwer"]), nazwyPrzyciskow.join(" | "));

  const okno = strona.locator("#okno-akcji");
  for (const [przycisk, ryzyko] of [["Zainstaluj poprawki bezpieczeństwa", /ryzyko (średnie|niskie)/i], ["Zainstaluj wszystkie", /ryzyko (średnie|niskie)/i], ["Sprawdź teraz", /ryzyko (średnie|niskie)/i]]) {
    await widok.locator(BEZ_DATA.przyciskRzad + " button", { hasText: przycisk }).click();
    await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
    wynik(`aktualizacje: okno „${przycisk}” pokazuje skutek, ryzyko i cofnięcie`, /co się stanie/i.test(await okno.innerText()) && ryzyko.test(await okno.innerText()) && /czy można cofnąć/i.test(await okno.innerText()));
    await okno.getByRole("button", { name: "Anuluj" }).click();
  }
  await widok.locator(BEZ_DATA.przyciskRzad + " button", { hasText: "Uruchom ponownie serwer" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("aktualizacje: restart ostrzega o stronie i nie ma pola do wpisywania nazwy serwera", (await okno.locator("input").count()) === 0 && !/wpisz/i.test(await okno.innerText()) && /zniknie na kilka minut/i.test(await okno.innerText()) && /zalogować się ponownie/i.test(await okno.innerText()));
  wynik("aktualizacje: samo otwarcie okna restartu niczego nie wysyła", (await licznik()).wykonaj === 0);
  await okno.getByRole("button", { name: "Anuluj" }).click();
  await widok.locator(BEZ_DATA.przyciskRzad + " button", { hasText: "Zainstaluj poprawki bezpieczeństwa" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  const wyslane = await licznik();
  wynik("aktualizacje: potwierdzenie instalacji wysyła jedno wykonanie i pokazuje wynik", wyslane.wykonaj === 1 && /naprawa wykonana/i.test(await okno.innerText()), JSON.stringify(wyslane.ostatnieWykonanie));
  await okno.locator("#okno-zamknij-koncowe").click();

  await stub("/_stan", aktualizacjeStan((a) => { a.zadanie = aktualizacjeZadanieProbne({}); }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Instalacja wszystkich aktualizacji/.test(document.querySelector("#widok").innerText), null, { timeout: 8000 });
  const w1 = await tresc();
  const wylaczone = await widok.locator(BEZ_DATA.przyciskRzad + " button[aria-disabled=true]").count();
  wynik("aktualizacje: w trakcie instalacji widać stan „Trwa”, wiersze dziennika i wyłączone przyciski", /trwa od/.test(w1) && /rozpakowywanie libsoup-3\.0-0/.test(w1) && wylaczone === 4, `wyłączone: ${wylaczone}`);
  const przygotowanPrzed = (await licznik()).przygotuj;
  await widok.locator(BEZ_DATA.przyciskRzad + " button", { hasText: "Uruchom ponownie serwer" }).dispatchEvent("click");
  wynik("aktualizacje: restart w trakcie instalacji jest zablokowany z powodem, bez okna", (await licznik()).przygotuj === przygotowanPrzed && !(await okno.evaluate((d) => d.open)) && /Trwa instalacja aktualizacji/.test(await strona.locator("#powiadomienia").innerText()));

  await stub("/_stan", aktualizacjeStan((a) => { a.apt = { zajety: true, proces: "unattended-upgr" }; }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => !/instalacja wszystkich aktualizacji/i.test(document.querySelector("#widok").innerText) && document.querySelectorAll("#widok " + BEZ_DATA.przyciskRzad + " button[aria-disabled=true]").length === 4, null, { timeout: 8000 });
  await widok.locator(BEZ_DATA.przyciskRzad + " button", { hasText: "Sprawdź teraz" }).dispatchEvent("click");
  wynik("aktualizacje: zajęty apt wyłącza przyciski z komunikatem „Trwa inna instalacja”", /Trwa inna instalacja, spróbuj za kilka minut\./.test(await strona.locator("#powiadomienia").innerText()));

  await stub("/_stan", aktualizacjeStan((a) => { a.zadanie = aktualizacjeZadanieProbne({ stan: "blad", koniec: new Date().toISOString().replace(/\.\d+Z$/, "Z"), przyczyna: "Instalacja zakończyła się błędem (kod 100).", wiersze: ["E: Unable to correct problems"] }); a.restart = { potrzebny: false, od: null, pakiety: [] }; a.liczby = { wszystkie: 0, bezpieczenstwa: 0, wstrzymane: 0 }; a.pakiety = []; }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /zakończyła się błędem \(kod 100\)/.test(document.querySelector("#widok").innerText), null, { timeout: 8000 });
  const w2 = await tresc();
  wynik("aktualizacje: błąd instalacji, pusta lista i brak restartu", /błąd/.test(w2) && /brak pakietów do aktualizacji/.test(w2) && /restart\s*nie/.test((await widok.textContent()).toLowerCase()) && !/serwer czeka na ponowne uruchomienie/.test(w2));
  wynik("aktualizacje: bez poprawek przyciski instalacji są wyłączone z powodem", (await widok.locator(BEZ_DATA.przyciskRzad + " button[aria-disabled=true]").count()) >= 2);

  await stub("/_stan", aktualizacjeStan((a, nexus) => { nexus.aktualizacje = { dostepne: false, powod: "apt-get nie potrafi policzyć zmian: Broken packages", restart: { potrzebny: false, od: null, pakiety: [] }, zadanie: { stan: "brak", wiersze: [] }, apt: { zajety: false } }; }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Nie udało się odczytać: apt-get nie potrafi policzyć zmian/.test(document.querySelector("#widok").innerText), null, { timeout: 8000 });
  wynik("aktualizacje: niedostępna lista pokazuje powód, a przyciski zostają", (await widok.locator(BEZ_DATA.przyciskRzad + " button").count()) === 4 && !/undefined|NaN|\[object/.test(await tresc()));

  await stub("/_stan", aktualizacjeStan((a) => { a.zmierzono = null; a.pakiety = []; a.liczby = { wszystkie: 0, bezpieczenstwa: 0, wstrzymane: 0 }; }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Wczytuję dane o aktualizacjach/.test(document.querySelector("#widok").innerText), null, { timeout: 8000 });
  wynik("aktualizacje: przed pierwszym pomiarem strona mówi, że sprawdza, zamiast pokazywać zera", !/brak pakietów do aktualizacji/i.test(await tresc()) && (await widok.locator(BEZ_DATA.statystyki).count()) === 0);

  await stub("/_stan", aktualizacjeStan((a, nexus) => { delete nexus.aktualizacje; }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Brak danych o aktualizacjach/.test(document.querySelector("#widok").innerText), null, { timeout: 8000 });
  wynik("aktualizacje: serwer bez tej sekcji (starsza wersja) pokazuje brak danych", true);

  await stub("/_stan", aktualizacjeStan((a, nexus, stan) => {
    nexus.alarmy.unshift({ id: "aktualizacje:bezpieczenstwa:ostrzezenie", poziom: "ostrzezenie", obszar: "aktualizacje", tekst: "Na serwerze czeka 3 poprawki bezpieczeństwa, najdłużej od 4 dni. Automatyczna instalacja ich nie wykonała.", od: new Date(Date.now() - 4 * 86400000).toISOString().replace(/\.\d+Z$/, "Z"), cel: null, rada: "Zainstaluj je w obszarze Aktualizacje." });
  }));
  await przejdz(strona, "#/");
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /czeka 3 poprawki bezpieczeństwa/.test(document.querySelector("#widok").innerText), null, { timeout: 8000 });
  await strona.locator("#widok tr[data-row] a", { hasText: "Aktualizacje" }).first().click();
  await czekajNaTytul(strona, /Aktualizacje/);
  wynik("aktualizacje: alarm na pulpicie prowadzi do obszaru i jest ostrzeżeniem", /ostrzeżenie/.test(await tresc()) && /#\/serwer\/danaco-nexus\/aktualizacje/.test(await strona.evaluate(() => location.hash)));
  wynik("aktualizacje: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Dane zatrute, niepełne i znikające ---------- */

function odpornoscZatruj(wartosc, klucz) {
  const strukturalne = new Set(["serwer", "stan", "rodzaj", "poziom", "obszar", "droga", "zdrowie", "akcje", "zrodlo", "kolejnosc", "adresy_strony", "strefa", "pod_stan", "system_plikow", "od", "t", "zebrano", "wygenerowano", "rozruch", "najstarszy", "nastepne_czyszczenie", "zmierzono", "ostatni_kontakt", "ostatnia_aktywnosc", "ostatnie_uzgodnienie", "start", "ryzyko", "wersja", "adres", "punkt", "urzadzenie", "uruchomiono", "zakonczono", "utworzono"]);
  if (typeof wartosc === "string") return strukturalne.has(klucz) ? wartosc : '<img src=x onerror="window.__xss=1"><script>window.__xss=2</script>' + wartosc;
  if (Array.isArray(wartosc)) return wartosc.map((x) => odpornoscZatruj(x, klucz));
  if (wartosc && typeof wartosc === "object") return Object.fromEntries(Object.entries(wartosc).map(([k, v]) => [k, odpornoscZatruj(v, k)]));
  return wartosc;
}

async function scenariuszDanychZatrutych(przegladarka) {
  const bazowy = stanBazowy();
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  await stub("/_stan", odpornoscZatruj(bazowy, ""));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => document.body.innerText.includes("<img src=x onerror"), null, { timeout: 5000 });
  const problemy = [];
  for (const trasa of TRASY) {
    await przejdz(strona, trasa);
    const d = await strona.evaluate(() => ({ xss: window.__xss, obrazy: document.querySelectorAll('img[src="x"], script:not([id])').length }));
    if (d.xss !== undefined || d.obrazy) problemy.push(trasa + " " + JSON.stringify(d));
  }
  await przejdz(strona, "#/serwer/danaco-nexus/uslugi");
  const zatrutaNazwa = await strona.locator('[data-table^="uslugi"] a' + BEZ_DATA.nazwaWiersza).first().getAttribute("href");
  await strona.locator('[data-table^="uslugi"] a' + BEZ_DATA.nazwaWiersza).first().click();
  await strona.waitForTimeout(200);
  const d2 = await strona.evaluate(() => ({ xss: window.__xss, hash: location.hash }));
  wynik("dane zatrute: tekst wyświetlony dosłownie na wszystkich trasach, bez wykonania kodu", problemy.length === 0 && d2.xss === undefined && /%3Cimg/.test(zatrutaNazwa), problemy.join(" | ") + " " + zatrutaNazwa);
  wynik("dane zatrute: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await stub("/_stan", bazowy);
  await kontekst.close();
}

async function scenariuszDanychNiepelnych(przegladarka) {
  const bazowy = stanBazowy();
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  const bezSekcji = JSON.parse(JSON.stringify(bazowy));
  const nexus = bezSekcji.serwery["danaco-nexus"];
  for (const klucz of ["procesor", "pamiec", "kontenery", "maszyny", "siec", "sesje", "kosz", "procesy"]) nexus[klucz] = { dostepne: false, powod: `Źródło danych (${klucz}) nie odpowiada.` };
  nexus.uslugi = [];
  nexus.dyski = [];
  nexus.alarmy = [];
  nexus.trend = { krok_s: 60, punkty: [] };
  bezSekcji.serwery["danaco-server"] = { serwer: "danaco-server", osiagalny: false, powod: "Brak połączenia z danaco-server.", ostatni_stan: null };
  await stub("/_stan", bezSekcji);
  await przejdz(strona, "#/");
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Brak łączności/.test(document.body.innerText), null, { timeout: 5000 });
  const kafelek = (await strona.locator("a[data-serwer]").first().innerText()).replace(/\s+/g, " ");
  wynik("dane niepełne: kafelek nie twierdzi, że wszystko jest w porządku", !/Wszystko w porządku/.test(kafelek) && /brak danych/.test(kafelek), kafelek.slice(0, 160));
  const surowe = [];
  for (const trasa of TRASY) {
    await przejdz(strona, trasa);
    const tekst = await strona.locator("#widok").innerText();
    if (/undefined|NaN|\[object|\bnull\b/.test(tekst)) surowe.push(trasa);
  }
  wynik("dane niepełne: komunikaty po polsku, bez surowych wartości", surowe.length === 0, surowe.join(", "));
  await przejdz(strona, "#/serwer/danaco-nexus/pamiec");
  wynik("dane niepełne: obszar bez danych pokazuje powód", /Nie udało się odczytać pamięci: Źródło danych \(pamiec\) nie odpowiada/.test(await strona.locator("#widok").innerText()));
  wynik("dane niepełne: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));

  await stub("/_stan", bazowy);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/procesy/7001-8001"));
  await naZywo(strona);
  await strona.click("#przycisk-odswiez");
  await czekajNaTytul(strona, /^node$/);
  const bezProcesu =JSON.parse(JSON.stringify(bazowy));
  bezProcesu.serwery["danaco-nexus"].procesy.sieroty = [];
  await stub("/_stan", bezProcesu);
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Tej pozycji już nie ma na serwerze/.test(document.body.innerText), null, { timeout: 6000 });
  const t = await strona.locator("#widok").innerText();
  wynik("znikający element: komunikat, ostatnio widziane dane i brak przycisku naprawy", /Tej pozycji już nie ma/.test(t) && /Polecenie uruchomienia/.test(t) && (await strona.locator(BEZ_DATA.panelAkcji).count()) === 0, t.replace(/\s+/g, " ").slice(0, 300));
  wynik("znikający element: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await stub("/_stan", bazowy);
  await kontekst.close();
}

async function odpornoscPrzebieg(przegladarka, od, doN) {
  const bazowy = stanBazowy();
  const { kontekst, strona } = await otworz(przegladarka);
  const defekty = [];
  strona.on("console", (m) => { if (m.type() === "error" && /Nie udało się zbudować sekcji/.test(m.text())) defekty.push(m.text().slice(0, 160)); });
  strona.on("pageerror", (blad) => defekty.push("wyjątek: " + blad.message));
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  let ziarno = 4242;
  const los = () => { ziarno = (ziarno * 1103515245 + 12345) % 2147483648; return ziarno / 2147483648; };
  const sciezki = [];
  const zbierz = (w, prefiks) => { if (w && typeof w === "object") for (const k of Object.keys(w)) { sciezki.push(prefiks.concat(k)); zbierz(w[k], prefiks.concat(k)); } };
  zbierz(bazowy.serwery, ["serwery"]);
  const kandydaci = sciezki.filter((s) => s.length >= 3);
  const wartosci = [null, "tekst", 0, -5, [], {}, true, 1e99, "2026-13-45T99:99:99Z", [null], [{}], { x: 1 }];
  for (let i = 0; i < doN; i += 1) {
    const kopiaStanu = JSON.parse(JSON.stringify(bazowy));
    const sciezka = kandydaci[Math.floor(los() * kandydaci.length)];
    let cel = kopiaStanu;
    for (const k of sciezka.slice(0, -1)) cel = cel && cel[k];
    if (!cel || typeof cel !== "object") continue;
    const rodzaj = Math.floor(los() * (wartosci.length + 1));
    if (i < od) continue;
    if (rodzaj === wartosci.length) delete cel[sciezka[sciezka.length - 1]]; else cel[sciezka[sciezka.length - 1]] = JSON.parse(JSON.stringify(wartosci[rodzaj]));
    await stub("/_stan", kopiaStanu);
    if (i % 4 === 0) await przejdz(strona, TRASY[(i / 4) % TRASY.length]);
    await strona.click("#przycisk-odswiez");
    await strona.waitForTimeout(80);
  }
  wynik(`odporność: uszkodzone stany ${od + 1}–${doN} ze 120 na kolejnych trasach nie wywołują błędów`, defekty.length === 0, defekty.slice(0, 3).join(" | "));
  await stub("/_stan", bazowy);
  await kontekst.close();
}
const scenariuszOdpornosci = (przegladarka) => odpornoscPrzebieg(przegladarka, 0, 60);
const scenariuszOdpornosciDalszej = (przegladarka) => odpornoscPrzebieg(przegladarka, 60, 120);

/* ---------- Dostępność (axe-core) ---------- */

/* ---------- Uprawnienia plików i katalogów ---------- */

async function scenariuszUprawnien(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  const katalog = async (sciezka) => {
    await strona.evaluate((t) => { location.hash = t; }, "#/serwer/danaco-nexus/pliki/" + encodeURIComponent(sciezka));
    await plikiCzekajNaListe(strona);
  };
  const okno = strona.locator("#okno-wlasciwosci");
  const zapisane = async () => (await licznik()).uprawnienia || [];
  const zrzut = async (nazwa) => { if (process.env.DANACO_ZRZUTY_UPRAWNIEN) await okno.screenshot({ path: path.join(process.env.DANACO_ZRZUTY_UPRAWNIEN, nazwa + ".png") }); };
  await katalog("/srv/dane");
  await plikiMenuWiersza(strona, "projekt", "permissions");
  await okno.locator("select").first().waitFor({ timeout: 8000 });
  wynik("uprawnienia: okno z nazwą wpisu, właścicielem i prawami ósemkowo", /projekt/.test(await okno.locator("h2").innerText()) && (await okno.locator('select').first().inputValue()) === "admin"
    && (await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').inputValue()) === "755");
  await okno.locator('input[aria-label="Pozostali: odczyt"]').uncheck();
  await okno.locator('input[aria-label="Pozostali: wykonanie"]').uncheck();
  wynik("uprawnienia: pola wyboru praw aktualizują zapis ósemkowy", (await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').inputValue()) === "750");
  await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').fill("700");
  await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').press("Tab");
  wynik("uprawnienia: wpisanie ósemkowe ustawia pola wyboru", (await okno.locator('input[aria-label="Grupa: odczyt"]').isChecked()) === false && (await okno.locator('input[aria-label="Właściciel: wykonanie"]').isChecked()) === true);
  await okno.locator('select[data-klucz="upr|acl|nazwa"]').selectOption("agent");
  await okno.locator('input[data-klucz="upr|acl|nowy|2"]').check();
  await okno.locator("button", { hasText: "Dodaj wpis" }).first().click();
  wynik("uprawnienia: dodany wpis ACL widać w tabeli jako nowy", /Konto agent/.test(await okno.locator(BEZ_DATA.uprawnieniaTabela).innerText()) && /nowy/.test(await okno.locator(BEZ_DATA.uprawnieniaTabela).innerText()));
  await okno.locator(BEZ_DATA.uprawnieniaTabela).scrollIntoViewIfNeeded();
  await zrzut("acl");
  await okno.locator("button", { hasText: "Pokaż zmiany" }).click();
  await okno.locator(BEZ_DATA.uprawnieniaKarta).waitFor({ timeout: 8000 });
  await zrzut("podglad-zwykly");
  const bylo = await okno.locator(BEZ_DATA.uprawnieniaKarta + " dl").innerText();
  wynik("uprawnienia: także zwykła zmiana najpierw pokazuje „było → będzie”", /Było\s+admin:danaco-projekty · 0755/.test(bylo) && /Będzie\s+admin:danaco-projekty · 0700/.test(bylo) && (await zapisane()).length === 0, bylo.replace(/\s+/g, " "));
  await okno.locator("button", { hasText: "Zapisz zmiany" }).click();
  await okno.locator(BEZ_DATA.oknoSukces).waitFor({ timeout: 8000 });
  await zrzut("wynik");
  const pierwsza = (await zapisane())[0];
  wynik("uprawnienia: zmiana wysyła tylko to, co zmieniono", pierwsza.sciezka === "/srv/dane/projekt" && pierwsza.prawa === "700" && /^token-podgladu-/.test(pierwsza.token_podgladu) && !("wlasciciel" in pierwsza) && !pierwsza.rekurencja
    && JSON.stringify(pierwsza.acl) === JSON.stringify([{ dzialanie: "ustaw", rodzaj: "konto", nazwa: "agent", prawa: 6, domyslne: false }]), JSON.stringify(pierwsza));
  wynik("uprawnienia: wynik mówi, ile wpisów zmieniono", /zmieniono 1 wpis/.test(await okno.innerText()));
  await okno.locator("button", { hasText: "Zamknij" }).last().click();
  await plikiMenuWiersza(strona, "projekt", "permissions");
  await okno.locator("select").first().waitFor({ timeout: 8000 });
  wynik("uprawnienia: po ponownym otwarciu widać zapisany stan i wpis ACL", (await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').inputValue()) === "700" && /Konto agent/.test(await okno.locator(BEZ_DATA.uprawnieniaTabela).innerText()));
  await dtKlikAkcje(okno.locator("button", { hasText: "Usuń" }).first());
  wynik("uprawnienia: wpis ACL oznaczony do usunięcia można przywrócić", (await okno.locator("button", { hasText: "Przywróć" }).count()) === 1);
  await dtKlikAkcje(okno.locator("button", { hasText: "Przywróć" }));
  wynik("uprawnienia: bez zmian przycisk podglądu jest wyłączony", await okno.locator("button", { hasText: "Pokaż zmiany" }).isDisabled());
  await okno.getByLabel("Także zawartość katalogu").check();
  await okno.locator("button", { hasText: "Pliki 644, katalogi 755" }).click();
  wynik("uprawnienia: zawartość katalogu ma osobne prawa plików i katalogów", (await okno.locator('input[data-klucz="upr|pliki|oktalnie"]').inputValue()) === "644" && (await okno.locator('input[data-klucz="upr|katalogi|oktalnie"]').inputValue()) === "755");
  await okno.locator('input[data-klucz="upr|pliki|oktalnie"]').fill("600");
  await okno.locator('input[data-klucz="upr|pliki|oktalnie"]').press("Tab");
  await okno.locator("button", { hasText: "Pokaż zmiany" }).click();
  await okno.locator("button", { hasText: /^Zmień \d+ wpis/ }).waitFor({ timeout: 8000 });
  await zrzut("podglad");
  wynik("uprawnienia: rekurencja najpierw liczy zmiany i prosi o potwierdzenie", /Zmienisz 4 wpisy/.test(await okno.innerText()) && (await zapisane()).length === 1);
  const pominiete = await okno.locator(BEZ_DATA.uprawnieniaKarta + " dl").innerText();
  wynik("uprawnienia: podgląd opisuje pominięte wpisy z poprawną odmianą", /1 dowiązanie, 2 pliki z twardym dowiązaniem/.test(pominiete), pominiete.replace(/\s+/g, " "));
  await okno.locator("button", { hasText: "Wróć" }).click();
  await okno.locator("button", { hasText: "Pokaż zmiany" }).click();
  await okno.locator("button", { hasText: /^Zmień \d+ wpis/ }).click();
  await okno.locator(BEZ_DATA.poleBlad).waitFor({ timeout: 8000 });
  const tekstWyniku = await okno.innerText();
  wynik("uprawnienia: wynik z błędami wymienia ścieżkę i kod oraz plik cofania", /z błędami: 1/.test(tekstWyniku) && /glowny\.txt/.test(tekstWyniku) && /eperm/.test(tekstWyniku) && /uprawnienia-cofanie-probne\.jsonl/.test(tekstWyniku), tekstWyniku.replace(/\s+/g, " "));
  const druga = (await zapisane())[1];
  wynik("uprawnienia: potwierdzona rekurencja niesie token podglądu i prawa osobno", druga.rekurencja === true && !("podglad_wpisow" in druga) && /^token-podgladu-/.test(druga.token_podgladu) && druga.zawartosc.prawa_plikow === "600" && druga.zawartosc.prawa_katalogow === "755", JSON.stringify(druga));
  await strona.keyboard.press("Escape");
  wynik("uprawnienia: Esc zamyka okno", !(await okno.evaluate((o) => o.open)));
  await plikiPoleWiersza(strona, "notatki.txt").check();
  await plikiPoleWiersza(strona, "projekt").check();
  await strona.locator('[data-akcja="files-bulk-permissions"]').click();
  await okno.locator("select").first().waitFor({ timeout: 8000 });
  wynik("uprawnienia: wiele wpisów — bez zmian domyślnie, zapis wyłączony", /2 wpisy/.test(await okno.locator("h2").innerText()) && await okno.locator("button", { hasText: "Pokaż zmiany" }).isDisabled()
    && (await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').count()) === 0, JSON.stringify([await okno.locator("h2").innerText(), await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').count()]));
  await okno.locator('select[data-klucz="upr|grupa"]').selectOption("danaco-admini");
  await okno.locator("button", { hasText: "Pokaż zmiany" }).click();
  await okno.locator("button", { hasText: "Zapisz zmiany" }).click();
  await okno.locator(BEZ_DATA.oknoSukces).first().waitFor({ timeout: 8000 });
  const grupy = (await zapisane()).slice(2);
  wynik("uprawnienia: zmiana grupy trafia do każdego zaznaczonego wpisu", grupy.length === 2 && grupy.every((z) => z.grupa === "danaco-admini" && !("prawa" in z)), JSON.stringify(grupy));
  await okno.locator("button", { hasText: "Zamknij" }).last().click();
  await plikiMenuWiersza(strona, "notatki.txt", "permissions");
  await okno.locator("select").first().waitFor({ timeout: 8000 });
  await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').fill("777");
  await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').press("Tab");
  await okno.locator("button", { hasText: "Pokaż zmiany" }).click();
  await okno.locator(BEZ_DATA.komunikat).waitFor({ timeout: 8000 });
  wynik("uprawnienia: podgląd ostrzega o zdjęciu setuid i setgid", /Zdejmę bity setuid i setgid z 1 pliku/.test(await okno.innerText()));
  await okno.locator("button", { hasText: "Zapisz zmiany" }).click();
  await okno.locator('button[aria-label="Zamknij okno"]').click();
  const pytanie = await okno.locator(BEZ_DATA.uprawnieniaPytanie).innerText();
  wynik("uprawnienia: zamknięcie w trakcie pracy pyta o potwierdzenie", /trwa/.test(pytanie) && await okno.evaluate((o) => o.open), pytanie.replace(/\s+/g, " "));
  await okno.locator("button", { hasText: "Zostań" }).click();
  wynik("uprawnienia: „Zostań” zostawia okno otwarte", await okno.evaluate((o) => o.open) && (await okno.locator(BEZ_DATA.uprawnieniaPytanie).count()) === 0);
  await strona.keyboard.press("Escape");
  wynik("uprawnienia: Esc w trakcie pracy też pyta", (await okno.locator(BEZ_DATA.uprawnieniaPytanie).count()) === 1 && await okno.evaluate((o) => o.open));
  await okno.locator("button", { hasText: "Zamknij mimo to" }).click();
  wynik("uprawnienia: „Zamknij mimo to” zamyka okno", !(await okno.evaluate((o) => o.open)));
  await katalog("/etc");
  await plikiMenuWiersza(strona, "hosts", "permissions");
  await okno.locator(BEZ_DATA.komunikat).waitFor({ timeout: 8000 });
  wynik("uprawnienia: plik systemowy dostaje ostrzeżenie ze skutkami i formularz, bez odmowy", /plik systemowy/.test(await okno.innerText()) && (await okno.locator("select").count()) > 0);
  await strona.keyboard.press("Escape");
  const axe = zrodloAxe();
  if (axe !== null) {
    await katalog("/srv/dane");
    await plikiMenuWiersza(strona, "projekt", "permissions");
    await okno.locator("select").first().waitFor({ timeout: 8000 });
    await okno.getByLabel("Także zawartość katalogu").check();
    await strona.evaluate(axe);
    const naruszenia = await strona.evaluate(async () => (await window.axe.run(document.querySelector("#okno-wlasciwosci"), { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => v.id + " (" + v.nodes.length + ")"));
    wynik("uprawnienia: okno bez naruszeń dostępności axe-core", naruszenia.length === 0, naruszenia.join(", "));
    await zrzut("zawartosc");
    await strona.keyboard.press("Escape");
  }
  wynik("uprawnienia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszUprawnienWTelefonie(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc: 400, wysokosc: 800 });
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await strona.evaluate((t) => { location.hash = t; }, "#/serwer/danaco-nexus/pliki/" + encodeURIComponent("/srv/dane"));
  await plikiCzekajNaListe(strona);
  const okno = strona.locator("#okno-wlasciwosci");
  await plikiMenuWiersza(strona, "projekt", "permissions");
  await okno.locator("select").first().waitFor({ timeout: 8000 });
  await okno.getByLabel("Także zawartość katalogu").check();
  await okno.locator("button", { hasText: "Pliki 644, katalogi 755" }).click();
  const zmierz = () => okno.evaluate((o) => { const t = o.querySelector(BEZ_DATA.oknoTresc); return { okno: o.scrollWidth <= o.clientWidth, tresc: t.scrollWidth <= t.clientWidth, szerokosc: o.getBoundingClientRect().width }; });
  const miary = await zmierz();
  wynik("uprawnienia (telefon): okno mieści się w ekranie bez przewijania w poziomie", miary.okno && miary.tresc && miary.szerokosc <= 400, JSON.stringify(miary));
  if (process.env.DANACO_ZRZUTY_UPRAWNIEN) await okno.screenshot({ path: path.join(process.env.DANACO_ZRZUTY_UPRAWNIEN, "telefon.png") });
  wynik("uprawnienia (telefon): brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Właściwości plików i katalogów ---------- */

function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) {
    if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  }
  return null;
}

async function scenariuszDostepnosc(przegladarka) {
  const axe = zrodloAxe();
  if (axe === null) {
    console.log("POMIN  dostępność: brak biblioteki axe-core (ustaw AXE_CORE na ścieżkę axe.min.js)");
    return;
  }
  const naruszenia = async (strona) => {
    if (!(await strona.evaluate(() => !!window.axe))) await strona.evaluate(axe);
    return await strona.evaluate(async () => {
      const w = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } });
      return w.violations.map((v) => `${v.id} (${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")})`);
    });
  };
  const trasy = ["#/", "#/serwer/danaco-nexus", "#/serwer/danaco-nexus/dostep", "#/serwer/danaco-nexus/uslugi", "#/serwer/danaco-nexus/pamiec/procesy", "#/serwer/danaco-nexus/procesy", "#/serwer/danaco-nexus/sesje", "#/serwer/danaco-nexus/siec", "#/serwer/danaco-nexus/kosz", "#/serwer/danaco-nexus/naprawy", "#/serwer/danaco-nexus/aktualizacje", "#/serwer/danaco-nexus/procesy/7002-8002", "#/serwer/danaco-nexus/uslugi/danaco-zapis-kontrola.service", "#/serwer/danaco-nexus/kontenery/nexus-minio-1", "#/serwer/danaco-nexus/zadania", "#/serwer/danaco-nexus/zadania/danaco-aio-kopia.timer", "#/pomoc", "#/odwiedziny", "#/odwiedziny/wizyty", "#/odwiedziny/google", "#/odwiedziny/wizyty/" + encodeURIComponent("danaco-nexus:1")];
  trasy.push(...TRASY_STRON);
  for (const [schemat, szerokosc] of [["light", 1366], ...(ukladRegulyCiemnego() ? [["dark", 1366]] : []), ["light", 400]]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, { schemat, szerokosc });
    await strona.goto(plik("zywa.html", "#/"));
    await naZywo(strona);
    const wszystkie = [];
    for (const trasa of trasy) {
      await przejdz(strona, trasa, /\/kosz$/.test(trasa));
      for (const v of await naruszenia(strona)) wszystkie.push(trasa + " " + v);
    }
    const opis = `${schemat === "dark" ? "system ciemny" : "system jasny"}, ${szerokosc} px`;
    wynik(`dostępność (${opis}): ${trasy.length} stron bez naruszeń axe-core`, wszystkie.length === 0, wszystkie.slice(0, 6).join("; "));
    if (szerokosc === 1366) {
      await przejdz(strona, "#/serwer/danaco-nexus/uslugi/danaco-nexus-api.service");
      await strona.locator(BEZ_DATA.panelAkcji + " button", { hasText: "Uruchom ponownie" }).click();
      await strona.locator("#okno-akcji #okno-wykonaj").waitFor({ timeout: 10000 });
      const v2 = await naruszenia(strona);
      wynik(`dostępność (${opis}): okno potwierdzenia naprawy bez naruszeń axe-core`, v2.length === 0, v2.join("; "));
      await strona.keyboard.press("Escape");
    }
    wynik(`dostępność (${opis}): brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
}

/* ---------- Kopie zapasowe: restore points, podgląd kopii i przywracanie plików ---------- */

const KOPIE_KORZEN = "/danaco-nexus/danaco-projects/danaco-diagnostic/environments/production/data/backup-points/montaz";
const KOPIE_WOLUMIN = KOPIE_KORZEN + "/md5";
const kopieAdresKatalogu = (sciezka) => "#/serwer/danaco-nexus/pliki/" + encodeURIComponent(sciezka);

async function kopiePrzygotuj(przegladarka, opcje) {
  const otwarte = await otworz(przegladarka, opcje);
  const { strona } = otwarte;
  await stub("/_ustaw", { kopie: null, opoznienieMontowania: 0, opoznieniePrzywracania: 0, kopiaBezMiejsca: false });
  await stub("/_kopia-wygasla", {});
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/kopie"));
  await naZywo(strona);
  const okno = strona.locator("#okno-przywracania");
  const wiersz = (nazwa) => plikiWiersz(strona, nazwa);
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const zamontuj = async () => {
    await dtKlikAkcje(strona.locator("#widok button", { hasText: "Przeglądaj" }));
    await strona.locator("[data-files=\"path\"]").waitFor({ timeout: 10000 });
    await plikiCzekajNaListe(strona);
  };
  const otworzPrzywracanie = async (nazwa) => {
    await plikiMenuWiersza(strona, nazwa, "restore");
    await okno.locator("h2").waitFor({ timeout: 8000 });
    await okno.getByText("Sprawdzam miejsce przywrócenia", { exact: false }).waitFor({ state: "detached", timeout: 8000 });
  };
  const axe = zrodloAxe();
  const sprawdzAxe = async (opis, selektor) => {
    if (axe === null) return;
    await strona.evaluate(axe);
    const naruszenia = await strona.evaluate(async (sel) => (await window.axe.run(document.querySelector(sel), { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => `${v.id} (${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")})`), selektor);
    wynik("kopie: " + opis + " bez naruszeń dostępności axe-core", naruszenia.length === 0, naruszenia.join("; "));
  };
  return { ...otwarte, okno, wiersz, tekstOkna, zamontuj, otworzPrzywracanie, sprawdzAxe };
}

async function scenariuszKopiiPunktow(przegladarka) {
  const { kontekst, strona, bledy, okno, wiersz, tekstOkna, zamontuj, otworzPrzywracanie, sprawdzAxe } = await kopiePrzygotuj(przegladarka);
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  await strona.locator("#widok button", { hasText: "Przeglądaj" }).waitFor({ state: "attached", timeout: 8000 });
  const lista = await widok();
  wynik("kopie: lista punktów z datą, rodzajem i stanem", /Restore points/.test(lista) && /Pełna/.test(lista) && /Sprawny/.test(lista) && /Kopia z/i.test(lista), lista.slice(0, 600));
  wynik("kopie: uwaga o retencji (dziś 1 punkt, po 14 dniach 14)", /Dziś dostępny jest 1 punkt z \d+ \S+ 2026/.test(lista) && /po 14 dniach będzie ich 14/.test(lista) && /przechowywana 14 dni/.test(lista), lista.slice(0, 700));
  await sprawdzAxe("restore points", "#widok");

  await zamontuj();
  await strona.locator("[data-files=\"path\"]").waitFor({ timeout: 8000 });
  const wPunkcie = await widok();
  wynik("kopie: po zamontowaniu eksplorator otwiera wolumin kopii", strona.url().includes(encodeURIComponent(KOPIE_WOLUMIN)) && /etc/.test(wPunkcie) && /srv/.test(wPunkcie), strona.url());
  wynik("kopie: kopia jest oznaczona i tylko do odczytu, bez zmieniania", /To kopia z .*tylko do odczytu/.test(wPunkcie) && !/Nowy katalog|Nowy plik|Wyślij pliki|Zmień nazwę|Usuń|Uprawnienia/.test(wPunkcie), wPunkcie.slice(0, 400));
  wynik("kopie: wpisy najwyższego poziomu woluminu da się przywrócić", (await kopieLiczbaWierszyZPrzywroceniem(strona)) === 2);
  await przejdz(strona, kopieAdresKatalogu(KOPIE_KORZEN));
  await plikiCzekajNaListe(strona);
  wynik("kopie: na liście woluminów nie ma przycisku Przywróć (całego woluminu nie przywraca się)", (await kopieLiczbaWierszyZPrzywroceniem(strona)) === 0 && /md5/.test(await widok()));
  wynik("kopie: montowanie trafiło do usługi z identyfikatorem punktu", ((await licznik()).montowania || []).length === 1 && (await licznik()).montowania[0].id === "f90b2d6b-9679-4a79-938e-2e8b3bc149fc");

  await przejdz(strona, kopieAdresKatalogu(KOPIE_WOLUMIN + "/etc"));
  await plikiCzekajNaListe(strona);
  await otworzPrzywracanie("hosts");
  const plan = await tekstOkna();
  wynik("kopie: okno przywracania opisuje co, skąd, dokąd i los obecnej wersji", /Co hosts \(plik/.test(plan) && /Skąd kopia z .*\(pełna\)/.test(plan) && /Dokąd \/etc\/hosts/.test(plan) && /W tym miejscu jest teraz plik/.test(plan)
    && /Obecna wersja trafi do kosza serwera/.test(plan) && /obecna wersja trafi do kosza/.test(plan), plan);
  wynik("kopie: zastąpienie jest wybrane domyślnie, przycisk mówi co zrobi", (await okno.getByRole("radio", { name: /Zastąp ją wersją z kopii/ }).isChecked()) && (await okno.getByRole("button", { name: "Przywróć i zastąp" }).isEnabled()));
  await sprawdzAxe("okno przywracania", "#okno-przywracania");
  await okno.getByRole("radio", { name: /Zachowaj obie/ }).check();
  wynik("kopie: wybór „zachowaj obie” zmienia przycisk i opis", (await okno.getByRole("button", { name: "Przywróć", exact: true }).isEnabled()) && /pod nową nazwą/.test(await tekstOkna()));
  await okno.getByRole("radio", { name: /Zastąp ją wersją z kopii/ }).check();

  await okno.getByRole("button", { name: "Porównaj z obecną wersją" }).click();
  await okno.locator(BEZ_DATA.roznica).waitFor({ timeout: 8000 });
  const roznica = await okno.locator(BEZ_DATA.roznica).innerText();
  wynik("kopie: porównanie pokazuje linie z kopii i obecne", /-10\.0\.0\.5 stary-host/.test(roznica) && /obecny/.test(roznica) && /1 wiersz z kopii, których nie ma teraz/.test(await tekstOkna()), roznica);
  wynik("kopie: różnice oznaczone też znakami, nie tylko kolorem", (await okno.locator(BEZ_DATA.roznicaUsunieto).count()) === 1 && /^-/.test(await okno.locator(BEZ_DATA.roznicaUsunieto).innerText()));
  await sprawdzAxe("porównanie wersji", "#okno-przywracania");
  await okno.getByRole("button", { name: "Wróć do przywracania" }).click();
  await okno.getByRole("button", { name: "Przywróć i zastąp" }).click();
  await okno.getByText("Przywrócono", { exact: false }).first().waitFor({ timeout: 10000 });
  const wynikTekst = await tekstOkna();
  const przywrocenie = (await licznik()).przywracania.at(-1);
  wynik("kopie: przywrócenie wysyła katalog, decyzję o zastąpieniu i pokazuje wynik z koszem",
    przywrocenie.sciezka === KOPIE_WOLUMIN + "/etc/hosts" && przywrocenie.katalog === "/etc" && przywrocenie.konflikt === "zamien" && /Przywrócono „hosts” z kopii z .* do \/etc\/hosts/.test(wynikTekst) && /Poprzednia wersja jest w koszu/.test(wynikTekst), wynikTekst + JSON.stringify(przywrocenie));
  await okno.getByRole("link", { name: "Otwórz kosz" }).click();
  await strona.locator('[data-table="kosz"]').waitFor({ timeout: 8000 });
  wynik("kopie: obecna wersja leży w koszu serwera", (await strona.locator('[data-table="kosz"]').innerText()).includes("hosts"));

  await przejdz(strona, kopieAdresKatalogu(KOPIE_WOLUMIN + "/etc"));
  await plikiCzekajNaListe(strona);
  await otworzPrzywracanie("fstab");
  const krytyczny = await tekstOkna();
  wynik("kopie: plik krytyczny ma ostrzeżenie w oknie, a przycisk nie jest zablokowany", /plik krytyczny dla serwera/.test(krytyczny) && !(await okno.getByRole("button", { name: "Przywróć", exact: true }).isDisabled()) && !/Rozumiem i chcę przywrócić/.test(krytyczny), krytyczny);
  await okno.getByRole("button", { name: "Przywróć", exact: true }).click();
  await okno.getByText("Przywrócono", { exact: false }).first().waitFor({ timeout: 10000 });
  wynik("kopie: plik krytyczny jest przywracany po zatwierdzeniu przyciskiem, bez dodatkowego parametru", (await licznik()).przywracania.at(-1).potwierdzam_plik_krytyczny === undefined);
  await okno.getByRole("button", { name: "Zamknij" }).last().click();

  await przejdz(strona, kopieAdresKatalogu(KOPIE_WOLUMIN + "/etc/caddy"));
  await plikiCzekajNaListe(strona);
  await otworzPrzywracanie("Caddyfile");
  const bezKosza = await tekstOkna();
  wynik("kopie: wpis, który nie trafiłby do kosza, nie może być zastąpiony", /nie trafiłaby do kosza, więc nie zostanie zastąpiona/.test(bezKosza) && (await okno.getByRole("radio", { name: /Zastąp ją wersją z kopii/ }).isDisabled())
    && (await okno.getByRole("radio", { name: /Zachowaj obie/ }).isChecked()), bezKosza);
  await okno.getByRole("button", { name: "Przywróć", exact: true }).click();
  await okno.getByText("Przywrócono", { exact: false }).first().waitFor({ timeout: 10000 });
  const nowa = (await licznik()).przywracania.at(-1);
  wynik("kopie: bez kosza przywrócenie idzie pod nową nazwą, obecny plik zostaje", nowa.konflikt === "nowa-nazwa" && /\(kopia 2026-10-09 20-00\)\.?/.test(await tekstOkna()) && !/Poprzednia wersja jest w koszu/.test(await tekstOkna()), await tekstOkna());
  await okno.getByRole("button", { name: "Zamknij" }).last().click();

  await przejdz(strona, kopieAdresKatalogu(KOPIE_WOLUMIN + "/srv/dane"));
  await plikiCzekajNaListe(strona);
  await otworzPrzywracanie("zgubiony.txt");
  wynik("kopie: wpis, którego nie ma na serwerze, zostanie utworzony", /W tym miejscu nic teraz nie ma/.test(await tekstOkna()) && (await okno.getByRole("button", { name: "Przywróć", exact: true }).isEnabled()));
  const pole = okno.getByRole("textbox", { name: "Katalog docelowy" });
  await pole.fill("/nie/ma/takiego");
  await pole.press("Enter");
  await okno.getByText("Nie ma katalogu", { exact: false }).waitFor({ timeout: 8000 });
  wynik("kopie: nieistniejący katalog docelowy blokuje przywrócenie", await okno.getByRole("button", { name: "Przywróć", exact: true }).isDisabled());
  await pole.fill("/srv/dane/projekt");
  await pole.press("Enter");
  await okno.getByText("W tym miejscu nic teraz nie ma", { exact: false }).waitFor({ timeout: 8000 });
  await okno.getByRole("button", { name: "Przywróć", exact: true }).click();
  await okno.getByText("Przywrócono", { exact: false }).first().waitFor({ timeout: 10000 });
  wynik("kopie: przywrócenie do innego katalogu", (await licznik()).przywracania.at(-1).katalog === "/srv/dane/projekt" && /do \/srv\/dane\/projekt\/zgubiony\.txt/.test(await tekstOkna()), await tekstOkna());
  await okno.getByRole("button", { name: "Zamknij" }).last().click();

  await otworzPrzywracanie("program.sh");
  wynik("kopie: uwaga o bitach SUID i SGID w oknie przywracania", /Bity SUID i SGID tego pliku nie zostaną przywrócone/.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Anuluj" }).click();
  wynik("kopie: anulowanie zamyka okno bez przywracania", !(await okno.evaluate((o) => o.open)) && (await licznik()).przywracania.length === 4);

  await dtOtworzPanel(wiersz("notatki.txt").locator("[data-panel-opener]").first());
  const wl = strona.locator('[data-detail-panel="pliki"]');
  await wl.locator('[data-akcja="panel-restore"]').waitFor({ timeout: 8000 });
  const operacje = (await wl.innerText()).replace(/\s+/g, " ");
  wynik("kopie: Właściwości kopii: tylko pobranie i przywrócenie, bez zmiany nazwy, usuwania i przenoszenia", !/Zmień nazwę|Usuń do kosza|Przenieś|Kopiuj…|Spakuj do ZIP/i.test(operacje) && /Pobierz/i.test(operacje), operacje);
  await wl.locator('[data-akcja="panel-restore"]').click();
  await okno.getByRole("button", { name: "Porównaj z obecną wersją" }).waitFor({ timeout: 8000 });
  wynik("kopie: Właściwości przekazują do tego samego okna przywracania", /Co notatki\.txt/.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Porównaj z obecną wersją" }).click();
  await okno.locator(BEZ_DATA.roznica).waitFor({ timeout: 8000 });
  wynik("kopie: porównanie notatek", /-stara linia/.test(await okno.locator(BEZ_DATA.roznica).innerText()));
  await okno.getByRole("button", { name: "Zamknij" }).last().click();

  await wiersz("notatki.txt").locator('a[data-files="name"]').click();
  await edytorPole(strona).waitFor({ timeout: 8000 });
  const edycja = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("kopie: podgląd pliku z kopii bez zapisu, z przyciskami Przywróć i Porównaj", (await strona.locator("button", { hasText: /^Zapisz$/ }).count()) === 0 && /To kopia z .*tylko do odczytu/.test(edycja)
    && (await strona.locator(PLIKI_AKCJE_STRONY + ' [data-akcja="restore-file"]').count()) === 1 && (await plikiPozycjeMenuStrony(strona)).includes("compare-file") && (await edytorTresc(strona)) === "n\nstara linia\n", edycja.slice(0, 300));
  await plikiMenuStrony(strona, "compare-file");
  await okno.locator(BEZ_DATA.roznica).waitFor({ timeout: 8000 });
  wynik("kopie: porównanie z widoku pliku otwiera się od razu", /-stara linia/.test(await okno.locator(BEZ_DATA.roznica).innerText()) && (await okno.getByRole("button", { name: "Wróć do przywracania" }).count()) === 1);
  await okno.getByRole("button", { name: "Zamknij" }).last().click();

  await przejdz(strona, kopieAdresKatalogu(KOPIE_WOLUMIN + "/etc"));
  await plikiCzekajNaListe(strona);
  await plikiMenuWiersza(strona, "obraz.bin", "restore");
  await okno.getByText("Sprawdzam miejsce", { exact: false }).waitFor({ state: "detached", timeout: 8000 });
  await okno.getByRole("button", { name: "Porównaj z obecną wersją" }).click();
  await okno.getByText("To nie jest plik tekstowy", { exact: false }).waitFor({ timeout: 8000 });
  wynik("kopie: porównanie pliku binarnego kończy się czytelnym komunikatem", true);
  await okno.getByRole("button", { name: "Zamknij" }).last().click();

  await strona.locator("#widok button", { hasText: "Odmontuj kopię" }).click();
  await strona.locator("#widok").getByText("Odmontowano kopię", { exact: false }).waitFor({ timeout: 8000 });
  const poOdmontowaniu = await widok();
  wynik("kopie: odmontowanie wraca do punktów, zostawia komunikat i pozwala montować znowu", /Restore points/.test(poOdmontowaniu) && (await strona.locator("#widok button", { hasText: "Przeglądaj" }).isEnabled()) && (await licznik()).odmontowania === 1, poOdmontowaniu.slice(0, 300));
  wynik("kopie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKopiiBledowIWygasniecia(przegladarka) {
  const { kontekst, strona, bledy } = await kopiePrzygotuj(przegladarka);
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  await strona.locator("#widok button", { hasText: "Przeglądaj" }).waitFor({ state: "attached", timeout: 8000 });
  await stub("/_ustaw", { kopie: "fuse", opoznienieMontowania: 700 });
  await dtKlikAkcje(strona.locator("#widok button", { hasText: "Przeglądaj" }));
  await strona.getByText("Montuję kopię", { exact: false }).waitFor({ timeout: 4000 });
  wynik("kopie: w trakcie montowania widać postęp i wyłączone przyciski", await strona.locator("#widok button", { hasText: "Montuję…" }).isDisabled());
  await strona.locator("#widok " + BEZ_DATA.poleBlad).waitFor({ timeout: 8000 });
  const blad = await widok();
  wynik("kopie: niezgodna biblioteka FUSE ma zrozumiały komunikat i nie otwiera eksploratora", /serwer ma bibliotekę FUSE w wersji 3\.18, a agent oczekuje 3\.16/.test(blad) && !strona.url().includes("/pliki/") && !/Mount\.FuseLoopMount|veeamconfig/.test(blad), blad.slice(0, 500));
  wynik("kopie: po błędzie przycisk Przeglądaj znów działa", await strona.locator("#widok button", { hasText: "Przeglądaj" }).isEnabled());

  await stub("/_ustaw", { kopie: null, opoznienieMontowania: 0 });
  const stanZDrugimPunktem = stanBazowy();
  stanZDrugimPunktem.serwery[SERWER].kopie.punkty.unshift({ id: "a1b2c3d4-9679-4a79-938e-2e8b3bc149fc", kopia: "b4fa9aed-5ae7-4157-963d-43d8603ce3c8", zadanie: "vspc-danaco-nexus-14d_retention", utworzono: new Date(Date.now() - 3600000).toISOString().replace(/\.\d+Z$/, "Z"), rodzaj: "increment", uszkodzony: false });
  stanZDrugimPunktem.serwery[SERWER].kopie.punkty.push({ id: "dead0000-9679-4a79-938e-2e8b3bc149fc", kopia: "b4fa9aed-5ae7-4157-963d-43d8603ce3c8", zadanie: "vspc-danaco-nexus-14d_retention", utworzono: new Date(Date.now() - 86400000 * 3).toISOString().replace(/\.\d+Z$/, "Z"), rodzaj: "full", uszkodzony: true });
  await stub("/_stan", stanZDrugimPunktem);
  await strona.reload();
  await naZywo(strona);
  await strona.locator("#widok button", { hasText: "Przeglądaj" }).first().waitFor({ state: "attached", timeout: 8000 });
  const kilka = await widok();
  wynik("kopie: kilka punktów, przyrostowy i uszkodzony", /Przyrostowa/.test(kilka) && /Uszkodzony/.test(kilka) && /Dziś dostępne są 3 punkty z zakresu od/.test(kilka), kilka.slice(0, 600));
  wynik("kopie: uszkodzonego punktu nie da się zamontować", await strona.locator("tr", { hasText: "Uszkodzony" }).locator('[data-akcja="restore-point-mount"]').isDisabled());
  await dtKlikAkcje(strona.locator("tr", { hasText: "Przyrostowa" }).locator('[data-akcja="restore-point-mount"]'));
  await strona.locator("[data-files=\"path\"]").waitFor({ timeout: 8000 });
  await przejdz(strona, "#/serwer/danaco-nexus/kopie");
  await strona.locator("#widok " + BEZ_DATA.kopiaZamontowana).waitFor({ timeout: 8000 });
  const panel = await widok();
  wynik("kopie: panel zamontowanej kopii mówi o odmontowaniu po bezczynności", /Zamontowana jest kopia z .*przyrostowa.*tylko do odczytu\. Odmontuje się sama po 15 minutach bez czynności/.test(panel), panel.slice(0, 500));
  wynik("kopie: przy zamontowanej kopii inne punkty są wyłączone (jeden punkt na serwer)", (await strona.locator("tr", { hasText: "Pełna" }).first().locator('[data-akcja="restore-point-mount"]').isDisabled()) && (await strona.locator("tr", { hasText: "Przyrostowa" }).locator('a[data-akcja="table-action"]', { hasText: "Otwórz" }).count()) === 1);

  await strona.locator("#widok").getByRole("link", { name: "Otwórz w eksploratorze" }).click();
  await strona.locator("[data-files=\"path\"]").waitFor({ timeout: 8000 });
  await stub("/_kopia-wygasla", {});
  await strona.locator('#widok [data-akcja="refresh"]').first().click();
  await strona.locator("#widok").getByText("nie jest już zamontowany", { exact: false }).waitFor({ timeout: 8000 });
  wynik("kopie: po samoczynnym odmontowaniu przeglądanie mówi, że kopia nie jest już zamontowana", true);
  wynik("kopie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKopiiBezMiejscaIBezPolaczenia(przegladarka) {
  const { kontekst, strona, bledy, okno, wiersz, tekstOkna, zamontuj, otworzPrzywracanie } = await kopiePrzygotuj(przegladarka);
  await stub("/_ustaw", { kopiaBezMiejsca: true });
  await zamontuj();
  await przejdz(strona, kopieAdresKatalogu(KOPIE_WOLUMIN + "/srv/dane"));
  await plikiCzekajNaListe(strona);
  await plikiMenuWiersza(strona, "notatki.txt", "restore");
  await okno.getByText("Nie da się ustalić dawnego miejsca", { exact: false }).waitFor({ timeout: 8000 });
  wynik("kopie: bez ustalonego dawnego miejsca okno prosi o katalog i blokuje przywrócenie", await okno.getByRole("button", { name: "Przywróć", exact: true }).isDisabled() && (await okno.getByRole("button", { name: "Porównaj z obecną wersją" }).isDisabled()));
  const pole = okno.getByRole("textbox", { name: "Katalog docelowy" });
  await pole.fill("/srv/dane");
  await pole.press("Enter");
  await okno.getByText("W tym miejscu jest teraz plik", { exact: false }).waitFor({ timeout: 8000 });
  await okno.getByRole("button", { name: "Przywróć i zastąp" }).click();
  await okno.getByText("Przywrócono", { exact: false }).first().waitFor({ timeout: 10000 });
  wynik("kopie: katalog wpisany ręcznie jest używany", (await licznik()).przywracania.at(-1).katalog === "/srv/dane");
  await okno.getByRole("button", { name: "Zamknij" }).last().click();
  wynik("kopie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();

  const offline = await otworz(przegladarka);
  await offline.strona.goto(plik("offline.html", "#/serwer/danaco-nexus/kopie"));
  await offline.strona.waitForFunction(() => /Brak połączenia/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  const tekst = (await offline.strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("kopie: bez połączenia z usługą lista punktów jest widoczna, a przeglądanie wyłączone", /Restore points/.test(tekst) && /Dziś dostępny jest 1 punkt/.test(tekst) && (await offline.strona.locator("#widok button", { hasText: "Przeglądaj" }).count()) === 0
    && /dostępne, gdy strona ma połączenie z usługą diagnostyki/.test(tekst), tekst.slice(0, 500));
  wynik("kopie (bez połączenia): brak błędów skryptu", offline.bledy.length === 0, JSON.stringify(offline.bledy));
  await offline.kontekst.close();
}

async function scenariuszKopiiWTelefonie(przegladarka) {
  const bezPrzewijaniaStrony = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
  for (const szerokosc of [400, 1366]) {
    const { kontekst, strona, bledy, okno, zamontuj, otworzPrzywracanie, sprawdzAxe } = await kopiePrzygotuj(przegladarka, { szerokosc, dotyk: szerokosc < 800 });
    const opis = szerokosc + " px";
    wynik(`kopie (${opis}): strona punktów nie przewija się w poziomie`, await bezPrzewijaniaStrony(strona));
    wynik(`kopie (${opis}): tabela punktów mieści się w swojej ramce`, await strona.locator('[data-klucz="punkty-kopii-tabela"]').evaluate((r) => r.scrollWidth <= r.clientWidth + 1));
    await sprawdzAxe(`blok punktów (${opis})`, '[data-klucz="blok|punkty-kopii"]');
    await zamontuj();
    await przejdz(strona, kopieAdresKatalogu(KOPIE_WOLUMIN + "/etc"));
    await plikiCzekajNaListe(strona);
    wynik(`kopie (${opis}): podgląd kopii nie przewija strony w poziomie`, await bezPrzewijaniaStrony(strona));
    const przycisk = plikiWiersz(strona, "hosts").locator('[data-akcja="more"]');
    await przycisk.scrollIntoViewIfNeeded();
    const pole = await przycisk.boundingBox();
    wynik(`kopie (${opis}): przycisk Przywróć jest w obszarze ekranu i ma dość miejsca na dotyk`, pole !== null && pole.x >= 0 && pole.x + pole.width <= szerokosc + 1 && pole.height >= 16, JSON.stringify(pole));
    await sprawdzAxe(`informacja o kopii (${opis})`, '#widok [data-klucz="kopia|odmontuj"]');
    await otworzPrzywracanie("hosts");
    const miary = await okno.evaluate((o) => { const t = o.querySelector(BEZ_DATA.oknoTresc); const f = o.querySelector(BEZ_DATA.oknoStopka); return { okno: o.scrollWidth <= o.clientWidth, tresc: !t || t.scrollWidth <= t.clientWidth, stopka: !f || f.scrollWidth <= f.clientWidth, szerokosc: o.getBoundingClientRect().width }; });
    wynik(`kopie (${opis}): okno przywracania mieści się w ekranie`, miary.okno && miary.tresc && miary.stopka && miary.szerokosc <= szerokosc, JSON.stringify(miary));
    await sprawdzAxe(`okno przywracania (${opis})`, "#okno-przywracania");
    await okno.getByRole("button", { name: "Porównaj z obecną wersją" }).click();
    await okno.locator(BEZ_DATA.roznica).waitFor({ timeout: 8000 });
    wynik(`kopie (${opis}): porównanie nie rozpycha okna`, await okno.evaluate((o) => o.scrollWidth <= o.clientWidth));
    await sprawdzAxe(`porównanie wersji (${opis})`, "#okno-przywracania");
    await okno.getByRole("button", { name: "Zamknij" }).last().click();
    wynik(`kopie (${opis}): brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
}

/* ---------- Zarządzanie serwerem: konta, zapora, dzienniki, kontenery, witryny, dyski ---------- */

// Klocki widoków (tabela, lista z filtrami, panel, menu „⋯”, karty, nagłówek sekcji) mają własne etykiety i nazwy dla czytnika; reguła „każdy przycisk i pole ma opis” dotyczy przycisków i pól formularzy widoku.
const dostepnoscBezOpisuWWidoku = (strona) => strona.locator("#widok").evaluate((w) => [...w.querySelectorAll("button, select, input")]
  .filter((b) => !b.closest("[data-opis],[data-opis-ref]") && !b.closest("label") && !b.closest("[data-table], [data-filter-list], [data-detail-panel], [aria-haspopup=\"menu\"], [role=\"menu\"], [data-wybor], " + BEZ_DATA.sekcjaNaglowek + ", " + BEZ_DATA.sekcjaNaglowek + ", " + BEZ_DATA.pageTabs)).map((b) => (b.textContent.trim() || b.getAttribute("aria-label") || b.id)));

async function scenariuszKont(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", zarzadzanie: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/konta"));
  await naZywo(strona);
  const okno = strona.locator("#okno-potwierdzenia");
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  // Konta na klockach: `data-table="konta"`, działania w menu „⋯” wiersza, szczegóły w panelu `?panel=`, karty Grupy / Hasło / Nowe konto w `?karta=`.
  const wiersz = (nazwa) => strona.locator('[data-table="konta"] tr[data-row]').filter({ has: strona.getByText(new RegExp("^" + nazwa + "$")) });
  const koszMenuWiersza = async (nazwa) => {
    await wiersz(nazwa).locator('[data-akcja="more"]').click();
    const pozycje = await strona.locator('[role="menu"]:not([hidden]) [role="menuitem"]').allInnerTexts();
    return pozycje.map((p) => p.trim());
  };
  await strona.waitForFunction(() => /anna-kowalska/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const t = await widok();
  wynik("konta: lista z kontami, grupami i liczbą kluczy", /root/.test(t) && /anna-kowalska/.test(t) && /UID 1005/.test(t) && /docker/.test(t) && /druzyna/.test(t), t.slice(0, 300));
  const menuRoot = await koszMenuWiersza("root");
  await strona.keyboard.press("Escape");
  const menuAdmin = await koszMenuWiersza("admin");
  await strona.keyboard.press("Escape");
  wynik("konta: konta właściciela i usług mają te same działania co inne konta, bez etykiety „Chronione”",
    !(await wiersz("root").innerText()).includes("Chronione") && !(await wiersz("danaco-nexus-2-languagetool").innerText()).includes("Chronione")
    && menuAdmin.includes("Zablokuj konto") && menuAdmin.includes("Usuń konto") && menuRoot.includes("Ustaw hasło"), menuRoot.join("|"));
  wynik("konta: konto zablokowane ma plakietkę i „Odblokuj konto” w menu", (await wiersz("jan").innerText()).includes("Zablokowane") && (await koszMenuWiersza("jan")).includes("Odblokuj konto"));
  await strona.keyboard.press("Escape");
  wynik("konta: grupy o szerokich uprawnieniach są wyróżnione", (await wiersz("admin").locator(BEZ_DATA.kontaGrupaWrazliwa).count()) === 2);
  await dtKlikAkcje(wiersz("admin").locator('[data-akcja="table-action"]'));
  const panelKonta = strona.locator('[data-detail-panel="konta"]');
  await panelKonta.waitFor({ timeout: 5000 });
  wynik("konta: panel konta ma przejście do obszaru Dostęp (klucze SSH)", (await panelKonta.locator('a[href$="/dostep"]').count()) >= 1, (await panelKonta.innerText()).replace(/\s+/g, " ").slice(0, 200));
  await panelKonta.locator('[data-akcja="panel-close"]').click();

  await wiersz("anna-kowalska").locator('[data-akcja="more"]').click();
  await strona.locator('[role="menu"]:not([hidden]) [role="menuitem"]', { hasText: "Zablokuj konto" }).click();
  await okno.waitFor({ state: "visible", timeout: 10000 });
  wynik("konta: blokada ma okno `confirm` z pytaniem o zablokowanie konta", /Zablokować konto\?/.test(await tekstOkna()), await tekstOkna());
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("konta: do usługi poszedł cel z nazwą konta", przygotowanie.akcja === "zablokuj-konto" && przygotowanie.cel.konto === "anna-kowalska" && przygotowanie.serwer === "danaco-nexus", JSON.stringify(przygotowanie));
  const odczyty = (await licznik()).odczytyZarzadzania;
  await okno.locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 10000 });
  wynik("konta: po wykonaniu okno `confirm` się zamyka, a strona pobiera listę od nowa", !(await okno.evaluate((el) => el.open)));
  await strona.keyboard.press("Escape");
  await czekajNaLicznik((l) => l.odczytyZarzadzania > odczyty);
  wynik("konta: lista kont jest odświeżana po akcji", (await licznik()).odczytyZarzadzania > odczyty, String((await licznik()).odczytyZarzadzania) + " > " + odczyty);

  await przejdz(strona, "#/serwer/danaco-nexus/konta?karta=grupy");
  await strona.getByLabel("Konto", { exact: true }).waitFor({ timeout: 8000 });
  const wybierz = async (etykieta, wartosc) => strona.getByLabel(etykieta, { exact: true }).selectOption(wartosc);
  await wybierz("Konto", "anna-kowalska");
  await wybierz("Grupa", "docker");
  const dodaj = strona.locator('button:text-is("Dodaj do grupy"), button[data-tekst="Dodaj do grupy"]');
  const usun = strona.locator('button:text-is("Usuń z grupy"), button[data-tekst="Usuń z grupy"]');
  wynik("konta: konto już należące do grupy nie ma aktywnego „Dodaj do grupy”", (await dodaj.getAttribute("aria-disabled")) === "true" && (await usun.getAttribute("aria-disabled")) === null);
  await dodaj.click({ force: true });
  wynik("konta: kliknięcie wyłączonego przycisku podaje powód", /już należy do tej grupy/.test(await strona.locator("#powiadomienia").innerText()));
  await wybierz("Konto", "jan");
  await wybierz("Grupa", "sudo");
  wynik("konta: grupa z wpisem w sudoers nie jest zablokowana, a lista wyróżnia jej szerokie uprawnienia",
    (await dodaj.getAttribute("aria-disabled")) === null && /sudo \(szerokie uprawnienia\)/.test(await strona.getByLabel("Grupa", { exact: true }).innerText()));
  await wybierz("Grupa", "docker");
  const wykonaniaPrzed = (await licznik()).wykonaj;
  await dodaj.click();
  await okno.waitFor({ state: "visible", timeout: 10000 });
  wynik("konta: grupa o szerokich uprawnieniach otwiera zwykłe okno, bez pola do wpisywania nazwy konta", (await okno.locator("input").count()) === 0 && !/wpisz/i.test(await tekstOkna()) && /Ryzyko/.test(await tekstOkna()));
  wynik("konta: samo otwarcie okna grupy nie wysyła żądania", (await licznik()).wykonaj === wykonaniaPrzed);
  await okno.locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 10000 });
  wynik("konta: dodanie do grupy przeszło po zatwierdzeniu przyciskiem", (await licznik()).ostatniePrzygotowanie.cel.grupa === "docker" && (await licznik()).wykonaj === wykonaniaPrzed + 1);
  await strona.keyboard.press("Escape");

  await przejdz(strona, "#/serwer/danaco-nexus/konta?karta=nowe");
  await strona.getByLabel("Nazwa konta", { exact: true }).waitFor({ timeout: 8000 });
  const czyscPowiadomienia = () => strona.evaluate(() => document.querySelector("#powiadomienia").replaceChildren());
  const nazwa = strona.getByLabel("Nazwa konta", { exact: true });
  const zaloz = strona.locator('button:text-is("Załóż konto"), button[data-tekst="Załóż konto"]');
  wynik("konta: pusta nazwa blokuje zakładanie konta", (await zaloz.getAttribute("aria-disabled")) === "true");
  await nazwa.fill("Danaco-x");
  await czyscPowiadomienia();
  await zaloz.click({ force: true });
  wynik("konta: zła nazwa daje powód", /Nazwa konta jest niepoprawna/.test(await strona.locator("#powiadomienia").innerText()));
  await nazwa.fill("nexus-test");
  await czyscPowiadomienia();
  await zaloz.click({ force: true });
  wynik("konta: nazwa zarezerwowana dla usług jest odrzucona", /zarezerwowane dla kont usług/.test(await strona.locator("#powiadomienia").innerText()));
  await nazwa.fill("jan");
  await czyscPowiadomienia();
  await zaloz.click({ force: true });
  wynik("konta: istniejąca nazwa jest odrzucona", /już istnieje/.test(await strona.locator("#powiadomienia").innerText()));
  await nazwa.fill("nowy-uzytkownik");
  await strona.getByLabel("Powłoka", { exact: true }).selectOption("/usr/sbin/nologin");
  wynik("konta: poprawna nazwa odblokowuje przycisk", (await zaloz.getAttribute("aria-disabled")) === null);
  await zaloz.click();
  await okno.waitFor({ state: "visible", timeout: 10000 });
  const nowe = (await licznik()).ostatniePrzygotowanie;
  wynik("konta: założenie konta niesie nazwę i powłokę", nowe.akcja === "utworz-konto" && nowe.cel.konto === "nowy-uzytkownik" && nowe.cel.powloka === "/usr/sbin/nologin", JSON.stringify(nowe));
  await okno.locator('[data-akcja="confirm-cancel"]').click();

  const bezOpisu = await dostepnoscBezOpisuWWidoku(strona);
  wynik("konta: każdy przycisk i pole ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));
  await przejdz(strona, "#/serwer/danaco-nexus");
  const kafelek = (await (await obszaryKafelek(strona, "konta")).innerText()).replace(/\s+/g, " ");
  wynik("konta: kafelek serwera pokazuje liczbę kont", /Konta/.test(kafelek) && /5 kont/.test(kafelek), kafelek);

  await stub("/_scenariusz", { zarzadzanie: "blad" });
  await strona.reload();
  await naZywo(strona);
  await przejdz(strona, "#/serwer/danaco-nexus/dostep");
  await przejdz(strona, "#/serwer/danaco-server/konta");
  await strona.waitForFunction(() => /Brak połączenia SSH z serwerem danaco-server/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("konta: błąd pobrania pokazany po polsku z przyciskiem ponowienia", (await strona.locator('#widok [data-akcja="retry"]').count()) === 1 && !/serwer-niedostepny/.test(await widok()));
  wynik("konta: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszZapory(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", zarzadzanie: "ok", zapora: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/zapora"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  // Zapora na klockach: reguły w `data-table="zapora-reguly"` (usuwanie w menu „⋯” wiersza), formularz nowej reguły na karcie `?karta=nowa`.
  const wiersz = (cel) => strona.locator('[data-table="zapora-reguly"] tr[data-row]').filter({ has: strona.getByText(new RegExp("^" + cel + "$")) });
  const naLaczu = (cel) => cel.replace(" on ", " na łączu ");
  const czyscPowiadomienia = () => strona.evaluate(() => document.querySelector("#powiadomienia").replaceChildren());
  const menuRegul = async (w) => { await w.locator('[data-akcja="more"]').click(); const p = (await strona.locator('[role="menu"]:not([hidden]) [role="menuitem"]').allInnerTexts()).map((x) => x.trim()); await strona.keyboard.press("Escape"); return p; };
  await strona.waitForFunction(() => /80\/tcp/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const t = await widok();
  wynik("zapora: lista reguł z działaniem, źródłem i komentarzem", /80\/tcp/.test(t) && /Przepuszcza/.test(t) && /Caddy HTTP/.test(t) && /Każdy adres/.test(t) && /198\.51\.100\.0\/24/.test(t), t.slice(0, 300));
  wynik("zapora: stan zapory i domyślna polityka w statystykach", /Włączona\s+zapora/i.test(t) && /Blokuje\s+ruch przychodzący/i.test(t) && /6\s+reguły/i.test(t), t.slice(0, 260));
  for (const cel of ["22/tcp", "51820/udp", "9180/tcp on danaco-vrack"]) {
    wynik("zapora: reguła " + naLaczu(cel) + " ma usuwanie w menu i nie jest oznaczona jako chroniona", !(await wiersz(naLaczu(cel)).innerText()).includes("Chroniona") && (await menuRegul(wiersz(naLaczu(cel)))).includes("Usuń regułę"));
  }
  wynik("zapora: opisy reguł są po polsku („na łączu”), bez angielskiego „on”", /na łączu danaco-vrack/.test(t) && !/ on danaco-vrack/.test(t));
  wynik("zapora: każda reguła ma w menu usunięcie albo zdjęcie blokady", (await strona.locator('[data-table="zapora-reguly"] [data-akcja="more"]').count()) === (await strona.locator('[data-table="zapora-reguly"] tr[data-row]').count()));

  await wiersz("80/tcp").locator('[data-akcja="more"]').click();
  await strona.locator('[role="menu"]:not([hidden]) [role="menuitem"]', { hasText: "Usuń regułę" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const usuwanie = (await licznik()).ostatniePrzygotowanie;
  wynik("zapora: usunięcie niesie numery wierszy i opis reguły", usuwanie.akcja === "usun-regule-zapory" && JSON.stringify(usuwanie.cel.numery) === "[2,9]" && /^80\/tcp \| ALLOW IN/.test(usuwanie.cel.regula), JSON.stringify(usuwanie));
  wynik("zapora: usunięcie to zwykłe okno potwierdzenia, bez słów do wpisania", (await okno.locator("input").count()) === 0 && !/wpisz/i.test(await tekstOkna()));
  wynik("zapora: samo otwarcie okna nie wysyła żądania", (await licznik()).wykonaj === 0);
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("zapora: usunięcie kończy się komunikatem sukcesu", /Gotowe/.test(await tekstOkna()) && (await licznik()).wykonaj === 1);
  await strona.keyboard.press("Escape");

  await przejdz(strona, "#/serwer/danaco-nexus/zapora?karta=nowa");
  await strona.getByLabel("Port", { exact: true }).waitFor({ timeout: 8000 });
  const port = strona.getByLabel("Port", { exact: true });
  const dodaj = strona.locator('button:text-is("Dodaj regułę"), button[data-tekst="Dodaj regułę"]');
  const sprobuj = async (powod) => {
    await czyscPowiadomienia();
    await dodaj.dispatchEvent("click");
    const tekst = await strona.locator("#powiadomienia").innerText();
    return powod.test(tekst);
  };
  wynik("zapora: pusty port blokuje dodanie", (await dodaj.getAttribute("aria-disabled")) === "true" && await sprobuj(/Wpisz numer portu/));
  await port.fill("99999");
  wynik("zapora: port poza zakresem jest odrzucony", await sprobuj(/od 1 do 65535/));
  await port.fill("8000:8010");
  await strona.getByLabel("Protokół", { exact: true }).selectOption("dowolny");
  wynik("zapora: zakres portów wymaga protokołu", await sprobuj(/wymaga wskazania protokołu/));
  await strona.getByLabel("Protokół", { exact: true }).selectOption("tcp");
  await strona.getByLabel("Komentarz", { exact: true }).fill("biuro O'Brien");
  wynik("zapora: komentarz z apostrofem jest odrzucony", await sprobuj(/apostrofu/));
  await port.fill("8080");
  await strona.getByLabel("Źródło (puste: każdy adres)", { exact: true }).fill("198.51.100.0/24");
  await strona.getByLabel("Interfejs (puste: każdy)", { exact: true }).fill("eth0");
  await strona.getByLabel("Komentarz", { exact: true }).fill("biuro");
  wynik("zapora: poprawne pola odblokowują przycisk", (await dodaj.getAttribute("aria-disabled")) === null);
  await dodaj.click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const nowa = (await licznik()).ostatniePrzygotowanie;
  wynik("zapora: dodanie niesie port, protokół, źródło, interfejs i komentarz",
    nowa.akcja === "dodaj-regule-zapory" && JSON.stringify(nowa.cel) === JSON.stringify({ port: 8080, protokol: "tcp", zrodlo: "198.51.100.0/24", interfejs: "eth0", komentarz: "biuro" }), JSON.stringify(nowa));
  wynik("zapora: dodanie nie wymaga wpisywania numeru portu w oknie", (await okno.locator("input").count()) === 0 && !/wpisz/i.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Anuluj" }).click();

  const bezOpisu = await dostepnoscBezOpisuWWidoku(strona);
  wynik("zapora: każdy przycisk i pole ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));
  await przejdz(strona, "#/serwer/danaco-nexus");
  wynik("zapora: kafelek serwera pokazuje liczbę reguł", /Zapora włączona, 6 reguł/.test((await (await obszaryKafelek(strona, "zapora")).innerText()).replace(/\s+/g, " ")));

  await stub("/_scenariusz", { zapora: "wylaczona" });
  await strona.reload();
  await naZywo(strona);
  await przejdz(strona, "#/serwer/danaco-nexus/zapora");
  await strona.waitForFunction(() => /Zapora jest wyłączona/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  await przejdz(strona, "#/serwer/danaco-nexus/zapora?karta=nowa");
  await strona.getByLabel("Port", { exact: true }).fill("8080");
  wynik("zapora: wyłączona zapora blokuje dodawanie reguł", (await strona.locator('button:text-is("Dodaj regułę"), button[data-tekst="Dodaj regułę"]').getAttribute("aria-disabled")) === "true" && /Wyłączona/.test(await widok()));
  wynik("zapora: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszDziennikow(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", zarzadzanie: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/dzienniki"));
  await naZywo(strona);
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const czyscPowiadomienia = () => strona.evaluate(() => document.querySelector("#powiadomienia").replaceChildren());
  const wiersze = () => strona.locator('[data-table="dzienniki"] tr[data-row]').count();
  await strona.waitForFunction(() => /wpis próbny numer 1/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const komunikatyPorcji = async () => (await strona.locator('[data-klucz="dziennik|opis-porcji"]').innerText()).trim();
  wynik("dzienniki: po wejściu pierwsza porcja 100 najnowszych wpisów, na liście 25 wierszy i „Pokaż kolejne 25”", (await wiersze()) === 25 && /Widoczne 25 z 100/.test(await widok()) && (await strona.locator('[data-akcja="list-more"]').count()) === 1 && (await komunikatyPorcji()) === "100 najnowszych", await komunikatyPorcji());
  const wysokoscDzienniki = await strona.evaluate(() => document.documentElement.scrollHeight);
  wynik("dzienniki: strona przy 1366 px nie wyższa niż 3500 px", wysokoscDzienniki <= 3500, String(wysokoscDzienniki));
  const pierwsze = (await licznik()).ostatniOdczytZarzadzania;
  wynik("dzienniki: żądanie niesie domyślne filtry i limit pierwszej porcji", pierwsze.odczyt === "dziennik" && pierwsze.parametry.przedzial === "1h" && pierwsze.parametry.poziom === 7 && pierwsze.parametry.limit === 100 && pierwsze.parametry.strona === undefined, JSON.stringify(pierwsze));
  await strona.locator('[data-akcja="list-more"]').click();
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="dzienniki"] tr[data-row]').length === 50, null, { timeout: 5000 });
  wynik("dzienniki: „Pokaż kolejne” doczytuje z pobranej porcji bez nowego żądania do usługi", (await licznik()).ostatniOdczytZarzadzania.parametry.offset === undefined);
  wynik("dzienniki: kod HTML we wpisie jest tekstem, nie elementem", (await strona.locator('[data-table="dzienniki"] img').count()) === 0 && /<img src=x onerror=window.__xss=1>/.test(await widok()) && (await strona.evaluate(() => window.__xss)) === undefined);
  wynik("dzienniki: plakietki poziomów i maskowana treść", (await strona.locator('[data-table="dzienniki"] ' + BEZ_DATA.plakietkaKrytyczne).count()) > 0 && /password=•••/.test(await widok()));

  await strona.locator('[data-akcja="logs-older"]').click();
  await strona.waitForFunction(() => /200 najnowszych/.test(document.querySelector('[data-klucz="dziennik|opis-porcji"]').textContent), null, { timeout: 10000 });
  const druga = (await licznik()).ostatniOdczytZarzadzania;
  wynik("dzienniki: kolejna porcja niesie przesunięcie 100, ten sam zakres i zamrożony koniec przedziału", druga.parametry.offset === 100 && druga.parametry.limit === 100 && typeof druga.parametry.before === "string" && druga.parametry.przedzial === "1h" && druga.parametry.strona === undefined, JSON.stringify(druga));
  await strona.locator('[data-akcja="logs-older"]').click();
  await strona.waitForFunction(() => /Wszystkie: 230/.test(document.querySelector('[data-klucz="dziennik|opis-porcji"]').textContent), null, { timeout: 10000 });
  wynik("dzienniki: po ostatniej porcji opis „Wszystkie: 230” i brak przycisku starszych wpisów", (await strona.locator('[data-akcja="logs-older"]').count()) === 0);

  await strona.getByLabel("Jednostka (puste: cały system)", { exact: true }).fill("ssh.service");
  await strona.getByLabel("Poziom", { exact: true }).selectOption("3");
  await strona.getByLabel("Szukany tekst", { exact: true }).fill("próbny");
  await strona.locator('button:text-is("Pokaż dziennik"), button[data-tekst="Pokaż dziennik"]').click();
  await strona.waitForFunction(() => /100 najnowszych|Wszystkie: \d+/.test((document.querySelector('[data-klucz="dziennik|opis-porcji"]') || { textContent: "" }).textContent) && !/wpis próbny numer 1\b/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const filtr = (await licznik()).ostatniOdczytZarzadzania.parametry;
  wynik("dzienniki: filtry jednostki, poziomu i tekstu idą do usługi", filtr.jednostka === "ssh.service" && filtr.poziom === 3 && filtr.szukaj === "próbny" && filtr.limit === 100, JSON.stringify(filtr));
  wynik("dzienniki: wyniki spełniają filtr", (await strona.locator('[data-table="dzienniki"] tr[data-row] td[data-etykieta]').count()) > 0 && (await strona.locator('[data-table="dzienniki"] tr[data-row] ' + BEZ_DATA.badge + ':not(' + BEZ_DATA.plakietkaKrytyczne + ')').count()) === 0);

  await strona.locator('[data-filter="poziom.blad"]').click();
  await strona.waitForTimeout(200);
  wynik("dzienniki: filtr listy „Błąd” zawęża wpisy bez nowego żądania do usługi i zapisuje się w adresie", (await wiersze()) > 0 && (await strona.locator('[data-table="dzienniki"] tr[data-row] ' + BEZ_DATA.badge + ':not(' + BEZ_DATA.plakietkaKrytyczne + ')').count()) === 0 && (await strona.evaluate(() => location.hash)).includes("f=poziom.blad"));
  await strona.locator('#widok [data-akcja="list-clear"]').first().click();
  await dtKlikAkcje(strona.locator('[data-table="dzienniki"] tr[data-row] [data-akcja="table-action"]').first());
  await strona.locator('[data-detail-panel="dzienniki"]').waitFor({ timeout: 5000 });
  wynik("dzienniki: panel wpisu pokazuje pełną treść, źródło i czas", /Treść/.test(await strona.locator('[data-detail-panel="dzienniki"]').innerText()) && /Źródło/.test(await strona.locator('[data-detail-panel="dzienniki"]').innerText()));
  await strona.locator('[data-detail-panel="dzienniki"] [data-akcja="panel-close"]').click();

  await strona.getByLabel("Przedział czasu", { exact: true }).selectOption("dowolny");
  await czyscPowiadomienia();
  await strona.locator('button:text-is("Pokaż dziennik"), button[data-tekst="Pokaż dziennik"]').click();
  wynik("dzienniki: przedział dowolny bez początku jest odrzucony", /Podaj początek przedziału/.test(await strona.locator("#powiadomienia").innerText()));
  await strona.getByLabel("Od", { exact: true }).fill("2026-10-07T12:00");
  await strona.getByLabel("Do (puste: teraz)", { exact: true }).fill("2026-10-07T10:00");
  await czyscPowiadomienia();
  await strona.locator('button:text-is("Pokaż dziennik"), button[data-tekst="Pokaż dziennik"]').click();
  wynik("dzienniki: odwrócony przedział jest odrzucony", /wcześniejszy niż koniec/.test(await strona.locator("#powiadomienia").innerText()));
  await strona.getByLabel("Do (puste: teraz)", { exact: true }).fill("2026-10-07T13:00");
  await strona.locator('button:text-is("Pokaż dziennik"), button[data-tekst="Pokaż dziennik"]').click();
  await strona.waitForFunction(() => true);
  await strona.waitForTimeout(500);
  const zakres = (await licznik()).ostatniOdczytZarzadzania.parametry;
  wynik("dzienniki: przedział dowolny niesie daty w UTC", zakres.przedzial === "dowolny" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00Z$/.test(zakres.od) && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00Z$/.test(zakres.do), JSON.stringify(zakres));

  await strona.getByLabel("Szukany tekst", { exact: true }).fill("tego nie ma");
  await strona.locator('button:text-is("Pokaż dziennik"), button[data-tekst="Pokaż dziennik"]').click();
  await strona.waitForFunction(() => /Brak wpisów w tym przedziale/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dzienniki: pusty wynik ma komunikat", /Brak wpisów w tym przedziale/.test(await widok()));
  const bezOpisu = await dostepnoscBezOpisuWWidoku(strona);
  wynik("dzienniki: każdy przycisk i pole ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));

  await stub("/_scenariusz", { zarzadzanie: "blad" });
  await przejdz(strona, "#/serwer/danaco-server/dzienniki");
  await strona.waitForFunction(() => /Brak połączenia SSH z serwerem danaco-server/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dzienniki: błąd pobrania ma komunikat po polsku i przycisk ponowienia", (await strona.locator('#widok [data-akcja="retry"]').count()) === 1);
  await stub("/_scenariusz", { zarzadzanie: "ok" });
  await strona.locator('#widok [data-akcja="retry"]').click();
  await strona.waitForFunction(() => /wpis próbny numer/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dzienniki: ponowienie po błędzie pobiera wpisy", (await wiersze()) > 0);
  wynik("dzienniki: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKontenerow(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", zarzadzanie: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/kontenery"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const KLUCZ = "kontenery-danaco-nexus";
  const wiersz = (nazwa) => strona.locator(`[data-table="${KLUCZ}"] tbody tr[data-row="${nazwa}"]`);
  const przyciskiWiersza = async (nazwa) => JSON.stringify([await wiersz(nazwa).locator('[data-akcja="table-action"]').allTextContents().then((l) => l.map((t) => t.trim())), await wiersz(nazwa).locator('[role="menuitem"]').evaluateAll((el) => el.map((x) => x.getAttribute("data-akcja")).filter((a) => a && a !== "cnt-page" && a !== "table-action"))]);
  await strona.waitForFunction(() => /nexus-minio-1/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("kontenery: działający kontener ma „Restart” i „Zatrzymaj” w menu", await przyciskiWiersza("nexus-minio-1") === JSON.stringify([["Restart"], ["cnt-wstrzymaj-kontener", "cnt-zatrzymaj-kontener", "cnt-usun-kontener"]]), await przyciskiWiersza("nexus-minio-1"));
  wynik("kontenery: zatrzymany kontener ma „Start” i „Usuń”", await przyciskiWiersza("nexus-migracja-1") === JSON.stringify([["Start"], ["cnt-usun-kontener"]]), await przyciskiWiersza("nexus-migracja-1"));
  wynik("kontenery: kontener krytyczny ma „Restart” i „Zatrzymaj” jak każdy inny", /Restart/.test(await przyciskiWiersza("nexus-api-1")) && /cnt-zatrzymaj-kontener/.test(await przyciskiWiersza("nexus-api-1")), await przyciskiWiersza("nexus-api-1"));
  wynik("kontenery: kontener ciągle restartujący się można zatrzymać albo usunąć", await przyciskiWiersza("nexus-worker-1") === JSON.stringify([[], ["cnt-zatrzymaj-kontener", "cnt-usun-kontener"]]), await przyciskiWiersza("nexus-worker-1"));
  wynik("kontenery: strona nie twierdzi już, że kontenera nie da się zatrzymać", !/nie można zatrzymać ani uruchomić kontenera/.test(await widok()));
  await wiersz("nexus-minio-1").locator('[data-akcja="more"]').click();
  await wiersz("nexus-minio-1").locator('[role="menuitem"][data-akcja="cnt-zatrzymaj-kontener"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const zatrzymanie = (await licznik()).ostatniePrzygotowanie;
  wynik("kontenery: zatrzymanie niesie nazwę kontenera i ma okno potwierdzenia", zatrzymanie.akcja === "zatrzymaj-kontener" && zatrzymanie.cel.kontener === "nexus-minio-1" && /Zatrzymać kontener/.test(await tekstOkna()), JSON.stringify(zatrzymanie));
  wynik("kontenery: zatrzymanie nie wymaga wpisywania nazwy kontenera", (await okno.locator("input").count()) === 0 && !/wpisz/i.test(await tekstOkna()));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("kontenery: po wykonaniu okno pokazuje wynik", /Gotowe/.test(await tekstOkna()));
  await strona.keyboard.press("Escape");

  await przejdz(strona, "#/serwer/danaco-nexus/kontenery/nexus-minio-1");
  await strona.waitForFunction(() => /wiersz kontenera numer 299/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const t = await widok();
  wynik("kontenery: szczegóły mają przyciski w panelu i dziennik kontenera", /Co możesz zrobić/.test(t) && (await strona.locator(BEZ_DATA.panelAkcji + ' button:text-is("Zatrzymaj"), ' + BEZ_DATA.panelAkcji + ' button[data-tekst="Zatrzymaj"]').count()) === 1 && (await strona.locator(BEZ_DATA.panelAkcji + ' button:text-is("Uruchom ponownie"), ' + BEZ_DATA.panelAkcji + ' button[data-tekst="Uruchom ponownie"]').count()) === 1);
  wynik("kontenery: dziennik ma ostatnie wiersze, znaczek błędów i maskowanie", /wiersz kontenera numer 299/.test(t) && !/docker logs/.test(t) && (await strona.locator(BEZ_DATA.dziennikZadania + " " + BEZ_DATA.dziennikUwaga).count()) > 0);
  const pierwszy = (await licznik()).ostatniOdczytZarzadzania;
  wynik("kontenery: pierwsze pobranie dziennika ma domyślne 200 wierszy", pierwszy.odczyt === "kontener-dziennik" && pierwszy.parametry.kontener === "nexus-minio-1" && pierwszy.parametry.wiersze === 200, JSON.stringify(pierwszy));
  await strona.getByLabel("Liczba wierszy", { exact: true }).selectOption("50");
  await strona.getByLabel("Szukany tekst", { exact: true }).fill("numer 29");
  await strona.locator('button:text-is("Pobierz dziennik"), button[data-tekst="Pobierz dziennik"]').click();
  await strona.waitForFunction(() => !/numer 299\b/.test(document.querySelector("#widok").textContent) || /numer 290/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  // Warunek wyżej bywa spełniony jeszcze przed wysłaniem zapytania (wiersz „numer 290” jest już na stronie), więc czekamy na samo zapytanie z filtrem.
  for (const koniec = Date.now() + 8000; Date.now() < koniec && ((await licznik()).ostatniOdczytZarzadzania.parametry || {}).wiersze !== 50;) await new Promise((r) => setTimeout(r, 100));
  const filtr = (await licznik()).ostatniOdczytZarzadzania.parametry;
  wynik("kontenery: liczba wierszy i szukany tekst idą do usługi", filtr.wiersze === 50 && filtr.szukaj === "numer 29", JSON.stringify(filtr));
  await strona.getByLabel("Szukany tekst", { exact: true }).fill("tego nie ma");
  await strona.locator('button:text-is("Pobierz dziennik"), button[data-tekst="Pobierz dziennik"]').click();
  await strona.waitForFunction(() => /Żaden wiersz dziennika nie zawiera tego tekstu/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("kontenery: brak wyników ma komunikat", /Żaden wiersz dziennika nie zawiera tego tekstu/.test(await widok()));
  await strona.locator(BEZ_DATA.panelAkcji + ' button:text-is("Uruchom ponownie"), ' + BEZ_DATA.panelAkcji + ' button[data-tekst="Uruchom ponownie"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("kontenery: restart z panelu ma okno potwierdzenia", (await licznik()).ostatniePrzygotowanie.akcja === "restartuj-kontener" && /Uruchomić kontener ponownie/.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Anuluj" }).click();
  const bezOpisu = await dostepnoscBezOpisuWWidoku(strona);
  wynik("kontenery: każdy przycisk i pole ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));

  await przejdz(strona, "#/serwer/danaco-nexus/kontenery/nexus-migracja-1");
  wynik("kontenery: zatrzymany kontener oferuje uruchomienie", (await strona.locator(BEZ_DATA.panelAkcji + ' button:text-is("Uruchom"), ' + BEZ_DATA.panelAkcji + ' button[data-tekst="Uruchom"]').count()) === 1);
  await przejdz(strona, "#/serwer/danaco-nexus/kontenery/nexus-api-1");
  await strona.locator(BEZ_DATA.panelAkcji).waitFor({ timeout: 10000 });
  wynik("kontenery: panel kontenera krytycznego oferuje zatrzymanie i zapowiada opis skutku", (await strona.locator(BEZ_DATA.panelAkcji + ' button:text-is("Zatrzymaj"), ' + BEZ_DATA.panelAkcji + ' button[data-tekst="Zatrzymaj"]').count()) === 1 && /kontener krytyczny/.test(await strona.locator(BEZ_DATA.panelAkcji).innerText()));
  await strona.locator(BEZ_DATA.panelAkcji + ' button:text-is("Uruchom ponownie"), ' + BEZ_DATA.panelAkcji + ' button[data-tekst="Uruchom ponownie"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("kontenery: restart kontenera krytycznego pokazuje opis skutku, „Uruchom ponownie” i „Anuluj”, bez wpisywania nazwy",
    /Obiekt krytyczny dla serwera/.test(await tekstOkna()) && /przerwie połączenia/.test(await tekstOkna()) && (await okno.locator("input").count()) === 0 && (await okno.getByRole("button", { name: "Anuluj" }).count()) >= 1, await tekstOkna());
  await okno.getByRole("button", { name: "Anuluj" }).click();
  await stub("/_scenariusz", { zarzadzanie: "blad" });
  await przejdz(strona, "#/serwer/danaco-nexus/kontenery/nexus-test-1");
  await strona.waitForFunction(() => /Brak połączenia SSH z serwerem danaco-server/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("kontenery: błąd pobrania dziennika jest po polsku", !/serwer-niedostepny/.test(await widok()));
  wynik("kontenery: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszWitryn(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", zarzadzanie: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/witryny"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const tabelaCaddy = strona.locator('[data-table="witryny-caddy"]');
  const wiersze = () => tabelaCaddy.locator("tbody tr[data-row]");
  const hash = async () => decodeURIComponent(await strona.evaluate(() => location.hash));
  await strona.waitForFunction(() => /app\.example\.pl/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const t = await widok();
  wynik("witryny: lista witryn z celem i plikiem konfiguracji", (await wiersze().count()) === 5 && /127\.0\.0\.1:8100/.test(t) && /aplikacja\.caddy/.test(t) && /Przekazuje ruch do usługi/.test(t), t.slice(0, 300));
  wynik("witryny: certyfikaty z dniami do wygaśnięcia", /wygasł 3 dni temu/.test(t) && /wygasa za 9 dni/.test(t) && /ważny jeszcze 71 dni/.test(t) && /brak odczytu/.test(t) && /Bez sprawdzenia/.test(t), t.slice(0, 500));
  wynik("witryny: najpierw te, którym certyfikat kończy się najszybciej", /stara\.example\.pl/.test(await wiersze().first().innerText()));
  wynik("witryny: wiersze z problemem są oznaczone plakietką", (await tabelaCaddy.locator(BEZ_DATA.plakietkaKrytyczne).count()) === 1 && (await tabelaCaddy.locator(BEZ_DATA.plakietkaUwaga).count()) === 1);
  await wiersze().nth(1).locator('[data-akcja="table-toggle"]').click();
  await strona.waitForFunction(() => { const d = document.querySelector("tr[data-detail]"); return d && !d.querySelector('[data-stan-zasobu="loading"]'); }, null, { timeout: 6000 });
  const szczegolyWitryny = (await tabelaCaddy.locator("tr[data-detail]").innerText()).replace(/\s+/g, " ");
  wynik("witryny: wiersz rozwija adresy, plik, certyfikat każdego adresu i zapisuje się w ?row=", /Adresy/.test(szczegolyWitryny) && /aplikacja\.caddy/.test(szczegolyWitryny) && /Certyfikat www\.example\.pl/.test(szczegolyWitryny) && /row=/.test(await hash()), szczegolyWitryny.slice(0, 300));
  await wiersze().nth(1).locator('[data-akcja="table-toggle"]').click();
  wynik("witryny: statystyki pokazują najbliższe wygaśnięcie", /Najbliższe wygaśnięcie/i.test(t) && /Wygasł/.test(t) && /3 dni temu/.test(t) && !/-3|−3/.test(t) && /Wygasają w ciągu 14 dni\s*2|2\s*Wygasają w ciągu 14 dni/i.test(t), t.slice(0, 400));

  wynik("witryny: znaczek strony nie mówi „W normie” przy wygasłym certyfikacie", /Witryny\s+Wymaga reakcji/.test(t) && !/Witryny\s+W normie/.test(t), t.slice(0, 200));

  const chip = (wartosc) => strona.locator('[data-filter="certyfikat.' + wartosc + '"]');
  const wyczysc = () => strona.locator('[data-filter-list="witryny-caddy"] [data-akcja="list-clear"]').first().click();
  await chip("wygasajace").click();
  wynik("witryny: filtr „Wygasają wkrótce” i jego stan w adresie", (await wiersze().count()) === 2 && /f=certyfikat\.wygasajace/.test(await hash()), await hash());
  await wyczysc();
  await chip("bez-odczytu").click();
  wynik("witryny: filtr „Bez odczytu”", (await wiersze().count()) === 1 && /poczta\.example\.pl/.test(await wiersze().first().innerText()));
  await wyczysc();
  await chip("bez-certyfikatu").click();
  wynik("witryny: filtr „Bez certyfikatu”", (await wiersze().count()) === 1 && /127\.0\.0\.1:8079/.test(await wiersze().first().innerText()));
  await wyczysc();
  await strona.locator('[data-filter-list="witryny-caddy"] [data-akcja="list-search"]').fill("zdrowa");
  wynik("witryny: szukanie po adresie", (await wiersze().count()) === 1);
  await wyczysc();

  await strona.locator('button:text-is("Przeładuj Caddy"), button[data-tekst="Przeładuj Caddy"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("witryny: przeładowanie ma okno potwierdzenia", (await licznik()).ostatniePrzygotowanie.akcja === "przeladuj-caddy" && /Przeładować Caddy/.test(await tekstOkna()));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("witryny: po przeładowaniu okno pokazuje wynik", /Gotowe/.test(await tekstOkna()));
  await strona.keyboard.press("Escape");
  const bezNazwy = await strona.locator("#widok").evaluate((w) => [...w.querySelectorAll("button, select, input")].filter((b) => !(b.textContent.trim() || b.getAttribute("aria-label") || (b.labels && b.labels.length) || b.getAttribute("placeholder"))).map((b) => b.outerHTML.slice(0, 80)));
  wynik("witryny: każdy przycisk i pole ma nazwę dla czytnika", bezNazwy.length === 0, bezNazwy.join(" | "));

  await przejdz(strona, "#/serwer/danaco-nexus");
  const kafelek = (await (await obszaryKafelek(strona, "witryny")).innerText()).replace(/\s+/g, " ");
  wynik("witryny: kafelek serwera ostrzega o wygasłym certyfikacie", /Wymaga reakcji/.test(kafelek) && /certyfikat wygasł/.test(kafelek), kafelek);
  await przejdz(strona, "#/serwer/danaco-nexus/alarmy");
  const alarmy = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("witryny: strona nie zgłasza własnego alarmu o certyfikatach (robi to obszar Strony i usługi)", !/Certyfikat witryny/.test(alarmy) && (await strona.locator('a[href$="/witryny"]:has-text("Witryna ")').count()) === 0, alarmy.slice(0, 300));

  await stub("/_scenariusz", { zarzadzanie: "blad" });
  await przejdz(strona, "#/serwer/danaco-server/witryny");
  await strona.waitForFunction(() => /Brak połączenia SSH z serwerem danaco-server/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("witryny: błąd pobrania nie blokuje przycisku przeładowania", (await strona.locator('button:text-is("Przeładuj Caddy"), button[data-tekst="Przeładuj Caddy"]').count()) === 1);
  wynik("witryny: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszDyskow(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", zarzadzanie: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/dyski"));
  await naZywo(strona);
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const rozwin = async (klucz) => {
    const sekcja = strona.locator(`[data-section="${klucz}"]`);
    await sekcja.waitFor({ timeout: 10000 });
    if ((await sekcja.getAttribute("data-zwinieta")) === "true") await sekcja.locator('[data-akcja="section-toggle"]').first().click();
    await strona.waitForTimeout(200);
  };
  const montowania = () => strona.locator('[data-table="dyski-montowania-danaco-nexus"] tbody tr[data-row]');
  await rozwin("dyski-montowania");
  await montowania().first().waitFor({ timeout: 10000 });
  wynik("dyski: lista dysków w tabeli", (await strona.locator('[data-table="dyski-danaco-nexus"] tbody tr[data-row]').count()) >= 1);
  wynik("dyski: montowania bez systemów wirtualnych", (await montowania().count()) === 4 && !/sysfs/.test(await strona.locator('[data-table="dyski-montowania-danaco-nexus"]').innerText()));
  wynik("dyski: montowanie tylko do odczytu jest oznaczone", /Tylko odczyt/.test(await montowania().filter({ hasText: "/boot" }).first().innerText()));
  wynik("dyski: opcja noexec jest oznaczona", /Bez uruchamiania/.test(await montowania().filter({ hasText: "/danaco-nexus" }).first().innerText()));
  wynik("dyski: pominięte montowania kontenerów są policzone", /29 montowań kontenerów i sesji jest pominiętych/.test(await widok()));
  await rozwin("dyski-montowania-wirtualne");
  const wirtualne = strona.locator('[data-table="dyski-montowania-wirtualne-danaco-nexus"] tbody tr[data-row]');
  wynik("dyski: systemy wirtualne w osobnej tabeli (sysfs i proc)", (await wirtualne.count()) === 2 && /sysfs/.test(await strona.locator('[data-table="dyski-montowania-wirtualne-danaco-nexus"]').innerText()));

  const katalog = strona.getByLabel("Katalog", { exact: true });
  const zmierz = strona.locator('button:text-is("Zmierz katalog"), button[data-tekst="Zmierz katalog"]');
  await katalog.fill("dane");
  await zmierz.dispatchEvent("click");
  wynik("dyski: ścieżka niebezwzględna jest odrzucona", /ścieżkę bezwzględną/.test(await strona.locator("#powiadomienia").innerText()) && (await licznik()).odczytyZarzadzania > 0);
  await katalog.fill("/danaco-nexus");
  await zmierz.click();
  await strona.waitForFunction(() => /zajmuje 10\s+GiB/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  const t = await widok();
  wynik("dyski: wynik pomiaru ma sumę i pliki leżące bezpośrednio", /Katalog \/danaco-nexus zajmuje 10 GiB, z czego 1 GiB to pliki leżące bezpośrednio w nim/.test(t), t.slice(t.indexOf("Katalog /danaco")).slice(0, 200));
  wynik("dyski: podkatalogi są posortowane od największego z udziałem procentowym", /\/danaco-nexus\/projekty/.test(t) && /60%/.test(t) && (await strona.locator('[data-table^="dyski-pomiar"] tbody tr[data-row]').first().innerText()).includes("/danaco-nexus/projekty"), t.slice(-300));
  const wywolania = (await licznik()).odczytyZarzadzania;
  wynik("dyski: strona odpytuje o wynik, aż pomiar się skończy", wywolania >= 3, String(wywolania));

  await katalog.fill("/nie-ma");
  await zmierz.click();
  await strona.waitForFunction(() => /Tej ścieżki nie ma na serwerze/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dyski: błąd uruchomienia pomiaru jest po polsku", !/nie-katalog/.test(await widok()));
  await katalog.fill("/dlugi");
  await zmierz.click();
  await strona.waitForFunction(() => /Pomiar przerwano po przekroczeniu limitu czasu/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  wynik("dyski: przerwany pomiar jest oznaczony jako niepełny", true);
  const bezOpisu = await dostepnoscBezOpisuWWidoku(strona);
  wynik("dyski: każdy przycisk i pole ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));
  wynik("dyski: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Porządek procesów, sesje i opis usług ---------- */

async function scenariuszPorzadkuProcesow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/procesy?karta=grupy"));
  await naZywo(strona);
  const KLUCZ = "procesy-grupy-danaco-nexus";
  const tabela = strona.locator(`[data-table="${KLUCZ}"]`);
  await tabela.waitFor({ timeout: 10000 });
  const lista = strona.locator(`[data-filter-list="${KLUCZ}"]`);
  const wiersze = tabela.locator("tbody tr[data-row]");
  const tekstTabeli = async () => (await tabela.innerText()).replace(/\s+/g, " ");
  const wyczysc = async () => { if (await lista.locator('[data-akcja="list-clear"]').count()) await lista.locator('[data-akcja="list-clear"]').first().click(); await strona.waitForTimeout(250); };
  const chipFiltra = async (wzorzec) => { await lista.locator("[data-filter]").filter({ hasText: wzorzec }).first().click(); await strona.waitForTimeout(250); };
  const okno = strona.locator("#okno-akcji");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  wynik("porządek: blok z listą grup i podsumowaniem pozostałości", /3 grupy, 14 procesów/.test(await strona.locator('[data-section="procesy-grupy-info"]').innerText()), await strona.locator('[data-section="procesy-grupy-info"]').innerText());
  wynik("porządek: pierwsze 12 grup, pozostałości na początku listy", (await wiersze.count()) === 12 && /Pozostałość/.test(await wiersze.first().innerText()), String(await wiersze.count()));
  await chipFiltra(/^Pozostałość/);
  wynik("porządek: filtr pozostałości zostawia trzy grupy", (await wiersze.count()) === 3, String(await wiersze.count()));
  const t = await tekstTabeli();
  wynik("porządek: grupa ma sesję, jej stan i powód", /Przejęcie sesji danaco-server/.test(t) && /Sesja zakończona 20 godz\. temu · „Przejęcie sesji danaco-server”/.test(t), t.slice(0, 900));
  const trzecia = tabela.locator('tbody tr[data-row="sieroty:9999"]');
  wynik("porządek: grupa z procesami do kończenia pojedynczo ma zablokowane „Zakończ pozostałość” i nie jest zaznaczalna zbiorczo", (await trzecia.locator('[role="menuitem"][data-akcja="prv-end-remnant"]').getAttribute("aria-disabled")) === "true" && !/Chroniona/.test(await trzecia.innerText()));
  await wyczysc();
  await chipFiltra(/^Nexus 1\.0 \(2\)/);
  const poProjekcie = await tekstTabeli();
  wynik("porządek: filtr projektu pokazuje usługę i kontener Nexusa", (await wiersze.count()) === 2 && /danaco-nexus-api\.service/.test(poProjekcie) && /Kontener nexus-minio-1/.test(poProjekcie), poProjekcie.slice(0, 200));
  await wyczysc();
  await chipFiltra(/^Bez projektu \(1\)/);
  wynik("porządek: usługa bez projektu i oceny ma długą nazwę w jednej komórce", (await wiersze.count()) === 1, String(await wiersze.count()));
  await wyczysc();
  await chipFiltra(/^Pozostałość/);

  await tabela.locator('tbody tr[data-row="przegladarka:4100:1"]').locator('[data-akcja="more"]').click();
  await tabela.locator('tbody tr[data-row="przegladarka:4100:1"]').locator('[role="menuitem"][data-akcja="prv-end-remnant"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const podglad = await tekstOkna();
  wynik("porządek: podgląd wylicza procesy i pamięć, bez pola do wpisywania słowa", /Zakończyć 10 procesów/.test(podglad) && /PID 4000/.test(podglad) && /pamięć 90,0 MiB/.test(podglad) && !/wpisz/i.test(podglad) && (await okno.locator("input").count()) === 0, podglad.slice(0, 300));
  wynik("porządek: samo otwarcie podglądu niczego nie wykonuje", (await licznik()).wykonaj === 0);
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  const wykonanie = (await licznik()).zakonczPozostalosci;
  wynik("porządek: wykonanie dla jednej grupy niesie identyfikator grupy, bez wpisanego słowa", wykonanie && wykonanie.cel.grupa === "przegladarka:4100:1" && !wykonanie.pola.includes("potwierdzenie"), JSON.stringify(wykonanie));
  wynik("porządek: wynik pokazuje liczby po polsku", /Zakończono 11 procesów z 11/.test(await tekstOkna()) && /Zakończone siłą 1/.test(await tekstOkna()), await tekstOkna());
  await strona.keyboard.press("Escape");

  await strona.locator("button", { hasText: "Zakończ wszystkie pozostałości (2)" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("porządek: zbiorcze zakończenie pokazuje wszystkie procesy", /Zakończyć wszystkie|Zakończyć 11 procesów \(2 grup\)/.test(await tekstOkna()) && /PID 4000/.test(await tekstOkna()));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("porządek: zbiorcze wykonanie niesie „wszystkie”", ((await licznik()).zakonczPozostalosci || {}).cel && (await licznik()).zakonczPozostalosci.cel.wszystkie === true);
  await strona.keyboard.press("Escape");

  await przejdz(strona, "#/serwer/danaco-nexus/procesy");
  const statystyka = (await strona.locator('[data-section="procesy-podsumowanie"] [data-fact="pozostalosci"]').textContent()).replace(/\s+/g, " ");
  wynik("porządek: podsumowanie pozostałości w obszarze procesów", /4 grupy/.test(statystyka) && /24 procesy/.test(statystyka), statystyka);
  wynik("porządek: proces pozostawiony ma znacznik pozostałości na liście procesów", (await strona.locator('[data-table^="procesy"]').first().innerText()).includes("Pozostałość po sesji"));

  wynik("porządek: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();

  await stub("/_scenariusz", { porzadek: "blad" });
  const zBledem = await otworz(przegladarka);
  await zBledem.strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/procesy?karta=grupy"));
  await naZywo(zBledem.strona);
  const ponow = zBledem.strona.locator("button", { hasText: "Spróbuj ponownie" });
  await ponow.waitFor({ timeout: 10000 });
  wynik("porządek: błąd pobrania pokazuje komunikat usługi i przycisk ponowienia", /Brak połączenia SSH z serwerem danaco-server/.test(await zBledem.strona.locator("main").innerText()));
  await stub("/_scenariusz", { porzadek: "ok" });
  await ponow.click();
  await zBledem.strona.locator(`[data-table="${KLUCZ}"]`).waitFor({ timeout: 10000 });
  wynik("porządek: ponowienie po błędzie pokazuje listę", (await zBledem.strona.locator(`[data-table="${KLUCZ}"] tbody tr[data-row]`).count()) > 0);
  await zBledem.kontekst.close();

  const bezUslugi = await otworz(przegladarka);
  await bezUslugi.strona.goto(plik("offline.html", "#/serwer/danaco-nexus/procesy"));
  await bezUslugi.strona.waitForFunction(() => document.querySelector("#tytul-widoku"), null, { timeout: 8000 });
  await bezUslugi.strona.waitForFunction(() => /Brak połączenia/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await bezUslugi.strona.locator("[data-table]").first().waitFor({ timeout: 20000 }).catch(() => null);
  const tekstOffline = (await bezUslugi.strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("procesy bez połączenia: lista nie jest pusta (karty albo wyjaśnienie)", /Do przejrzenia|Wyszukiwanie|Wczytuję obszar Procesy|Brak połączenia z usługą: obszar Procesy|dostępna, gdy strona ma połączenie|Lista nie jest jeszcze pobrana/.test(tekstOffline), tekstOffline.slice(430, 900) + " " + JSON.stringify(bezUslugi.bledy));
  await bezUslugi.kontekst.close();
}

async function scenariuszOpisuUslugISesji(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/uslugi"));
  await naZywo(strona);
  const KLUCZ = "uslugi-danaco-nexus";
  const lista = strona.locator(`[data-filter-list="${KLUCZ}"]`);
  const wiersze = strona.locator(`[data-table="${KLUCZ}"] tbody tr[data-row]`);
  const wyczysc = async () => { if (await lista.locator('[data-akcja="list-clear"]').count()) await lista.locator('[data-akcja="list-clear"]').first().click(); await strona.waitForTimeout(250); };
  const chipFiltra = async (wzorzec) => { await lista.locator("[data-filter]").filter({ hasText: wzorzec }).first().click(); await strona.waitForTimeout(250); };
  await strona.locator(`[data-table="${KLUCZ}"]`).waitFor({ timeout: 8000 });
  const naglowki = (await strona.locator(`[data-table="${KLUCZ}"] thead`).textContent()).replace(/\s+/g, " ").toLowerCase();
  wynik("usługi: kolumny ważności i projektu", /ważność/.test(naglowki) && /projekt/.test(naglowki), naglowki);
  await lista.locator('[data-akcja="list-search"]').fill("ssh.service");
  await strona.waitForTimeout(300);
  const ssh = wiersze.first();
  wynik("usługi: SSH to system z opisem prostym językiem", /System/.test(await ssh.innerText()) && /Zdalne logowanie na serwer/.test(await ssh.innerText()), await ssh.innerText());
  await wyczysc();
  await chipFiltra(/^Nexus 1\.0/);
  wynik("usługi: filtr projektu zostawia usługi Nexusa 1.0 (z niewczytaną)", (await wiersze.count()) >= 1 && /danaco-nexus-api\.service/.test((await wiersze.allInnerTexts()).join(" ")), String(await wiersze.count()) + " " + (await lista.locator("[data-filter]").allTextContents()).join("|"));
  await wyczysc();
  await chipFiltra(/^Poczta/);
  wynik("usługi: filtr projektu Poczta zostawia usługę poczty", (await wiersze.count()) === 1 && /danaco-poczta\.service/.test(await wiersze.first().innerText()));
  await wyczysc();
  await chipFiltra(/^Projekt \(/);
  wynik("usługi: filtr ważności „Projekt” zostawia usługi działające dla klientów", (await wiersze.count()) >= 1 && !/ssh\.service/.test(await strona.locator(`[data-table="${KLUCZ}"]`).innerText()));
  await wyczysc();
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/uslugi/ssh.service"));
  await naZywo(strona);
  await strona.locator('[data-section="fakty"]').waitFor({ timeout: 15000 });
  const strony = (await strona.locator("main").innerText()).replace(/\s+/g, " ");
  wynik("usługi: strona usługi tłumaczy, do czego służy i jak ważna jest", /Do czego służy/.test(strony) && /System — nie ruszać/.test(strony));

  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/sesje"));
  await naZywo(strona);
  await strona.locator('[data-table="sesje-danaco-nexus"]').waitFor({ timeout: 8000 });
  const sesje = (await strona.locator('[data-table="sesje-danaco-nexus"]').innerText()).replace(/\s+/g, " ");
  wynik("sesje: stan aktywna i bezczynna od 3 godz. z celem sesji", /Aktywna/.test(sesje) && /Bezczynna od 3 godz\./.test(sesje) && /Rozbudowa asystenta w Nexusie/.test(sesje), sesje.slice(0, 300));
  wynik("sesje: podsumowanie pozostałości prowadzi do obszaru procesów", (await strona.locator('[data-section="sesje-podsumowanie"] [data-fact="pozostalosci"] a').first().getAttribute("href")) === "#/serwer/danaco-nexus/procesy");

  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/procesy/7001-8001"));
  await naZywo(strona);
  const proces = (await strona.locator("main").innerText()).replace(/\s+/g, " ");
  wynik("proces: strona pokazuje sesję i grupę, do której należy", /Sesja i grupa/.test(proces) && /Procesy zakończonej sesji/.test(proces) && /Stara próba logowania/.test(proces), proces.slice(0, 200));
  wynik("opis: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}
const edytorOtworzPlik = async (strona, sciezka) => {
  await przejdz(strona, "#/serwer/danaco-nexus/edycja/" + encodeURIComponent(sciezka));
  await edytorPole(strona).waitFor({ timeout: 8000 });
};
const edytorStan = (strona) => strona.locator(BEZ_DATA.edytorStan).innerText();

async function scenariuszEdytora(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/pliki/" + encodeURIComponent("/etc")));
  await naZywo(strona);
  await plikiCzekajNaListe(strona);

  // Odkrywalność: „Edytuj” przy plikach tekstowych, brak przy binarnych i katalogach, „Nowy plik” prowadzi do edytora.
  const pozycjeWiersza = async (nazwa) => {
    await plikiWiersz(strona, nazwa).locator('[data-akcja="more"]').click();
    const pozycje = await plikiWiersz(strona, nazwa).locator("[role=\"menuitem\"]").evaluateAll((p) => p.map((x) => x.getAttribute("data-akcja")));
    await strona.keyboard.press("Escape");
    return pozycje;
  };
  wynik("edytor: „Edytuj” w menu wiersza pliku tekstowego", (await pozycjeWiersza("hosts")).includes("edit"));
  wynik("edytor: brak „Edytuj” przy pliku binarnym, obrazie i katalogu",
    !(await pozycjeWiersza("obraz.bin")).includes("edit") && !(await pozycjeWiersza("logo.png")).includes("edit") && !(await pozycjeWiersza("caddy")).includes("edit"));
  await plikiMenuWiersza(strona, "hosts", "edit");
  await edytorPole(strona).waitFor({ timeout: 8000 });
  wynik("edytor: „Edytuj” otwiera plik w edytorze", (await edytorTresc(strona)) === "127.0.0.1 localhost\n" && /\/edycja\//.test(decodeURIComponent(await strona.evaluate(() => location.hash))));
  wynik("edytor: pasek stanu pokazuje wiersz, język i kodowanie", /Wiersz 1, kolumna 1/.test(await edytorStan(strona)) && /UTF-8/.test(await edytorStan(strona)));
  for (const nazwa of ["Cofnij", "Ponów", "Szukaj", "Zamień", "Przejdź do wiersza", "Zawijanie wierszy"]) {
    if ((await strona.locator("[role=\"toolbar\"] button", { hasText: nazwa }).count()) !== 1) wynik("edytor: narzędzie „" + nazwa + "”", false);
  }
  wynik("edytor: Szukaj / Zamień / Przejdź do wiersza / Zawijanie / Cofnij / Ponów na pasku", true);
  await plikiMenuStrony(strona, "close-tab");
  await plikiCzekajNaListe(strona);
  wynik("edytor: bez zmian zamknięcie nie pyta o nic", (await strona.locator("#okno-edytora[open]").count()) === 0);

  // Kliknięcie nazwy nadal otwiera plik.
  await strona.locator('tr[data-row="hosts"] a[data-files="name"]').click();
  await edytorPole(strona).waitFor({ timeout: 8000 });
  wynik("edytor: kliknięcie nazwy pliku nadal otwiera edytor", (await edytorTresc(strona)) === "127.0.0.1 localhost\n");

  // Edycja, cofnij i ponów, zapis klawiszem.
  await edytorPole(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("10.77.0.2 nexus");
  wynik("edytor: wpisany tekst i plakietka niezapisanych zmian", /10\.77\.0\.2 nexus/.test(await edytorTresc(strona)) && (await strona.locator(BEZ_DATA.edytorNiezapisane).count()) === 1);
  await strona.locator("[role=\"toolbar\"] button", { hasText: "Cofnij" }).click();
  wynik("edytor: cofnij przywraca treść", (await edytorTresc(strona)) === "127.0.0.1 localhost\n" && (await strona.locator(BEZ_DATA.edytorNiezapisane).count()) === 0);
  await strona.locator("[role=\"toolbar\"] button", { hasText: "Ponów" }).click();
  wynik("edytor: ponów przywraca zmianę", /10\.77\.0\.2 nexus/.test(await edytorTresc(strona)));

  // Szukaj i zamień (Ctrl+H), przejdź do wiersza (Ctrl+G).
  await strona.keyboard.press("Control+h");
  await strona.locator(".cm-search input[name=search]").fill("nexus");
  await strona.locator(".cm-search input[name=replace]").fill("nexus-1");
  await strona.locator(".cm-search button[name=replaceAll]").click();
  wynik("edytor: zamień wszystkie w panelu Ctrl+H", /10\.77\.0\.2 nexus-1/.test(await edytorTresc(strona)) && /Zamień wszystkie/i.test(await strona.locator(".cm-search button[name=replaceAll]").innerText()));
  await strona.keyboard.press("Escape");
  await edytorPole(strona).click();
  await strona.keyboard.press("Control+f");
  wynik("edytor: Ctrl+F otwiera szukanie z polskimi napisami", (await strona.locator(".cm-search input[name=search]").count()) === 1 && /Dalej/i.test(await strona.locator(".cm-search button[name=next]").innerText()));
  await strona.keyboard.press("Escape");
  await edytorPole(strona).click();
  await strona.keyboard.press("Control+g");
  await strona.locator(".cm-goto-line input").fill("2");
  await strona.keyboard.press("Enter");
  wynik("edytor: Ctrl+G przechodzi do wiersza", /Wiersz 2,/.test(await edytorStan(strona)));
  await strona.locator("[role=\"toolbar\"] button", { hasText: "Zawijanie wierszy" }).click();
  wynik("edytor: przełącznik zawijania wierszy", (await strona.locator("[role=\"toolbar\"] button", { hasText: "Zawijanie wierszy" }).getAttribute("aria-pressed")) === "true" && (await strona.locator(".cm-content.cm-lineWrapping").count()) === 1);
  await strona.locator("[role=\"toolbar\"] button", { hasText: "Zawijanie wierszy" }).click();
  await edytorPole(strona).click();
  await strona.keyboard.press("Control+s");
  await strona.locator(EDYTOR_OKNO_ZAPISU + '[open] [data-akcja="confirm"]').waitFor({ timeout: 8000 });
  const podglad =(await strona.locator(EDYTOR_OKNO_ZAPISU).innerText()).replace(/\s+/g, " ");
  wynik("edytor: Ctrl+S pokazuje podgląd różnic, a plik jeszcze nie jest zapisany", /Zapisać zmiany/i.test(podglad) && /10\.77\.0\.2 nexus-1/.test(podglad) && /\+1/.test(podglad) && !((await licznik()).zapis), podglad.slice(0, 300));
  wynik("edytor: plik w /etc wymaga hasła w oknie zapisu", (await strona.locator(EDYTOR_POLE_HASLA).count()) === 1);
  await strona.locator(EDYTOR_POLE_HASLA).fill("zle-haslo");
  await strona.locator(EDYTOR_OKNO_ZAPISU + ' [data-akcja="confirm"]').click();
  await strona.locator(EDYTOR_OKNO_ZAPISU + ' [data-confirm="error"]', { hasText: "Nieprawidłowe hasło" }).waitFor({ timeout: 8000 });
  wynik("edytor: złe hasło nie zapisuje i zostawia okno z komunikatem", !((await licznik()).zapis) && (await strona.locator(EDYTOR_OKNO_ZAPISU + "[open]").count()) === 1);
  await edytorPotwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: po zapisie suma SHA-256 jest zgodna, a poprzednia wersja w koszu", /Suma SHA-256 po zapisie zgodna/.test(await strona.locator("#widok").innerText()) && /poprzednia-20261021/.test(await strona.locator("#widok").innerText()));
  const zapis = (await licznik()).zapis;
  wynik("edytor: Ctrl+S zapisuje z czasem zmiany, plakietka znika", zapis.zmieniono_ns !== null && /nexus-1/.test(zapis.tresc) && (await strona.locator(BEZ_DATA.edytorNiezapisane).count()) === 0);

  // Ostrzeżenie o niezapisanych zmianach: przycisk Zamknij, menu i „Wstecz”.
  await edytorPole(strona).click();
  await strona.keyboard.type("zmiana");
  await plikiMenuStrony(strona, "close-tab");
  await strona.locator("#okno-edytora[open]").waitFor({ timeout: 4000 });
  wynik("edytor: Zamknij z niezapisanymi zmianami pyta o decyzję", /Masz niezapisane zmiany/.test(await strona.locator("#okno-edytora").innerText()) && (await strona.locator("#okno-edytora button").count()) === 4);
  await strona.locator("#okno-edytora button", { hasText: "Wróć do edycji" }).click();
  wynik("edytor: „Wróć do edycji” zostaje w edytorze z zachowaną treścią", (await strona.locator(".cm-content").count()) === 1 && /zmiana/.test(await edytorTresc(strona)));
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji a", { hasText: /^Pomoc/ }).click();
  await strona.locator("#okno-edytora[open]").waitFor({ timeout: 4000 });
  wynik("edytor: przejście do innej strony aplikacji też pyta", /\/edycja\//.test(decodeURIComponent(await strona.evaluate(() => location.hash))));
  await strona.keyboard.press("Escape");
  await strona.locator("#okno-edytora:not([open])").waitFor({ state: "attached", timeout: 4000 });
  await strona.evaluate(() => history.back());
  await strona.locator("#okno-edytora[open]").waitFor({ timeout: 4000 });
  wynik("edytor: przycisk Wstecz też pyta, a adres wraca do edytora", /\/edycja\//.test(decodeURIComponent(await strona.evaluate(() => location.hash))));
  await strona.locator("#okno-edytora button", { hasText: "Zapisz i wyjdź" }).click();
  await edytorPotwierdzZapis(strona);
  await plikiCzekajNaListe(strona);
  wynik("edytor: „Zapisz i wyjdź” zapisuje po potwierdzeniu w oknie zapisu i opuszcza edytor", /zmiana/.test((await licznik()).zapis.tresc));
  await edytorOtworzPlik(strona, "/etc/hosts");
  await edytorPole(strona).click();
  await strona.keyboard.type("x");
  await plikiMenuStrony(strona, "close-tab");
  await strona.locator("#okno-edytora button", { hasText: "Odrzuć zmiany" }).click();
  await plikiCzekajNaListe(strona);
  await edytorOtworzPlik(strona, "/etc/hosts");
  wynik("edytor: „Odrzuć zmiany” nie zapisuje, a ponowne otwarcie czyta plik z serwera", !/x$/m.test((await edytorTresc(strona)).split("\n")[0]) && (await strona.locator(BEZ_DATA.edytorNiezapisane).count()) === 0);

  // Konflikt zmiany na dysku (okno „Porównaj i zapisz”, kopia na komputer, wczytanie wersji z serwera) sprawdza file-editor.cjs.

  // Limit 2 MiB z komunikatem, co zrobić.
  await edytorPole(strona).click();
  await strona.keyboard.press("Control+a");
  await strona.keyboard.insertText("a".repeat(2 * 1024 * 1024 + 10));
  await strona.keyboard.press("Control+s");
  await strona.locator("button", { hasText: "Zapisz kopię na komputerze" }).waitFor({ timeout: 8000 });
  wynik("edytor: za duży tekst nie jest wysyłany, komunikat podaje wyjście", /limit edycji na stronie \(2 MiB\)/.test(await strona.locator("#widok").innerText()) && (await licznik()).zapis.tresc.length < 1000);
  await plikiMenuStrony(strona, "close-tab");
  await strona.locator("#okno-edytora button", { hasText: "Odrzuć zmiany" }).click();
  await plikiCzekajNaListe(strona);

  // Nowy plik prosto do edytora, kolorowanie składni.
  await plikiMenuStrony(strona, "new-file");
  await strona.locator("[data-files=\"new-entry\"] input").fill("skrypt.py");
  wynik("edytor: przycisk tworzący nowy plik zapowiada edytor", (await strona.locator("[data-files=\"new-entry\"] button", { hasText: "Utwórz i edytuj" }).count()) === 1);
  await strona.locator("[data-files=\"new-entry\"] input").press("Enter");
  await edytorPole(strona).waitFor({ timeout: 8000 });
  wynik("edytor: nowy plik otwiera pusty edytor z rozpoznanym językiem", /Nowy plik/.test(await strona.locator("#widok").innerText()) && /Python/.test(await edytorStan(strona)));
  await edytorPole(strona).click();
  await strona.keyboard.type("def liczba(x):");
  await strona.keyboard.press("Enter");
  await strona.keyboard.type("return 42  # odpowiedz");
  const kolory = await strona.locator(".cm-line span").evaluateAll((el) => el.map((e) => ({ t: e.textContent, k: getComputedStyle(e).color })));
  const kolorTekstu = await strona.locator(".cm-line").first().evaluate((e) => getComputedStyle(e).color);
  const kolorDla = (t) => (kolory.find((x) => x.t === t) || {}).k;
  wynik("edytor: kolorowanie składni Pythona (słowo kluczowe, liczba, komentarz)", kolorDla("def") && kolorDla("def") !== kolorTekstu && kolorDla("42") && kolorDla("42") !== kolorDla("def") && (kolory.find((x) => /odpowiedz/.test(x.t)) || {}).k !== kolorTekstu, JSON.stringify(kolory.slice(0, 6)));
  wynik("edytor: automatyczne wcięcie po dwukropku", /^ {4}return 42/.test((await edytorTresc(strona)).split("\n")[1]));
  await strona.keyboard.press("Control+s");
  await edytorPotwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  const nowyZapis = (await licznik()).zapis;
  wynik("edytor: zapis nowego pliku bez czasu zmiany", nowyZapis.sciezka === "/etc/skrypt.py" && nowyZapis.zmieniono_ns === null);

  // Inne języki: rozpoznanie po nazwie.
  const jezyki = { "/etc/ustawienia.json": "JSON", "/etc/uslugi.yml": "YAML", "/etc/danaco.service": "Jednostka systemd", "/etc/caddy/Caddyfile": "Caddyfile", "/etc/skrypt.sh": "Bash", "/etc/README.md": "Markdown", "/etc/zapytanie.sql": "SQL", "/etc/styl.css": "CSS", "/etc/pyproject.toml": "TOML", "/etc/plik.conf": "INI / conf", "/etc/strona.html": "HTML" };
  for (const [sciezka, jezyk] of Object.entries(jezyki)) {
    await stub("/_plik", { sciezka, tresc: "x\n" });
    await przejdz(strona, "#/serwer/danaco-nexus/edycja/" + encodeURIComponent(sciezka));
    await edytorPole(strona).waitFor({ timeout: 8000 });
    if (!(await edytorStan(strona)).includes(jezyk)) wynik("edytor: język " + jezyk + " dla " + sciezka, false, await edytorStan(strona));
  }
  wynik("edytor: rozpoznawanie języków po nazwie pliku", true);
  wynik("edytor: pakiet pobrany raz na sesję", (await licznik()).pakietEdytora === 1, String((await licznik()).pakietEdytora));
  wynik("edytor: brak błędów skryptu i naruszeń polityki treści", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszEdytoraBezPakietu(przegladarka) {
  await stub("/_scenariusz", { edytor: "brak" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/edycja/" + encodeURIComponent("/etc/hosts")));
  await naZywo(strona);
  await strona.locator("#edytor-pliku").waitFor({ timeout: 8000 });
  wynik("edytor: bez pakietu działa prosty edytor tekstu z komunikatem", /Edytor kodu się nie wczytał/.test(await strona.locator("#widok").innerText()) && (await strona.locator("#edytor-pliku").inputValue()) === "127.0.0.1 localhost\n");
  await strona.locator("#edytor-pliku").fill("a\nb\n");
  await strona.locator("#edytor-pliku").press("Control+s");
  await edytorPotwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: prosty edytor zapisuje", (await licznik()).zapis.tresc === "a\nb\n" && (await strona.locator(BEZ_DATA.edytorNiezapisane).count()) === 0);
  await stub("/_plik", { sciezka: "/etc/crlf.txt", tresc: "a\r\nb\r\n" });
  await przejdz(strona, "#/serwer/danaco-nexus/edycja/" + encodeURIComponent("/etc/crlf.txt"));
  await strona.locator("#edytor-pliku").waitFor({ timeout: 8000 });
  await strona.locator("#edytor-pliku").fill("a\nb\nc\n");
  await strona.locator("#edytor-pliku").press("Control+s");
  await edytorPotwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: prosty edytor przywraca CRLF przy zapisie", (await licznik()).zapis.tresc === "a\r\nb\r\nc\r\n", JSON.stringify((await licznik()).zapis.tresc));
  await strona.locator("#edytor-pliku").fill("c\n");
  await plikiMenuStrony(strona, "close-tab");
  await strona.locator("#okno-edytora[open]").waitFor({ timeout: 4000 });
  wynik("edytor: prosty edytor też pyta o niezapisane zmiany", true);
  await kontekst.close();
  wynik("edytor bez pakietu: brak błędów skryptu", bledy.filter((b) => !/404|Not Found/.test(b)).length === 0, JSON.stringify(bledy));
}

async function scenariuszEdytoraDostepnosci(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await edytorOtworzPlik(strona, "/etc/hosts");
  const axe = zrodloAxe();
  if (axe === null) console.log("POMIN  edytor: dostępność (brak biblioteki axe-core)");
  else {
    await strona.evaluate(axe);
    const naruszenia = await strona.evaluate(async () => {
      const w = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } });
      return w.violations.map((v) => `${v.id} (${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")})`);
    });
    wynik("edytor: widok edycji bez naruszeń axe-core", naruszenia.length === 0, naruszenia.join("; "));
  }
  wynik("edytor: pole edycji ma etykietę z nazwą pliku", (await edytorPole(strona).getAttribute("aria-label")) === "Treść pliku /etc/hosts");
  await edytorPole(strona).focus();
  wynik("edytor: klawiatura dochodzi do pola edycji", await strona.evaluate(() => !!document.querySelector(BEZ_DATA.edytorMiejsce).shadowRoot.activeElement));
  await strona.keyboard.press("Escape");
  await strona.keyboard.press("Tab");
  wynik("edytor: Escape i Tab opuszczają pole edycji (bez pułapki klawiatury)", await strona.evaluate(() => !document.querySelector(BEZ_DATA.edytorMiejsce).shadowRoot.activeElement));
  await kontekst.close();
  wynik("edytor: dostępność bez błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
}

async function scenariuszEdytoraPoprawek(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  strona.on("dialog", (d) => d.accept());
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  const komunikatStrony = () => strona.locator("#widok").innerText();

  // Zakończenia wierszy: CRLF i CR wracają bajt w bajt, mieszane pytają o ujednolicenie.
  await stub("/_plik", { sciezka: "/etc/crlf.txt", tresc: "a\r\nb\r\n" });
  await edytorOtworzPlik(strona, "/etc/crlf.txt");
  wynik("edytor: pasek stanu podaje CRLF", /UTF-8, CRLF/.test(await edytorStan(strona)) && (await edytorTresc(strona)) === "a\nb\n" || /UTF-8, CRLF/.test(await edytorStan(strona)));
  await edytorPole(strona).click();
  await strona.keyboard.press("Control+Home");
  await strona.keyboard.press("End");
  await strona.keyboard.type("X");
  await strona.keyboard.press("Control+s");
  await edytorPotwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: plik CRLF po edycji jednego znaku zostaje CRLF bajt w bajt", (await licznik()).zapis.tresc === "aX\r\nb\r\n", JSON.stringify((await licznik()).zapis.tresc));
  await stub("/_plik", { sciezka: "/etc/cr.txt", tresc: "a\rb\r" });
  await edytorOtworzPlik(strona, "/etc/cr.txt");
  await edytorPole(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("Y");
  await strona.keyboard.press("Control+s");
  await edytorPotwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: plik z samymi CR zostaje z CR", (await licznik()).zapis.tresc === "a\rb\rY", JSON.stringify((await licznik()).zapis.tresc));
  await stub("/_plik", { sciezka: "/etc/mieszany.txt", tresc: "a\r\nb\nc\n" });
  await edytorOtworzPlik(strona, "/etc/mieszany.txt");
  wynik("edytor: mieszane zakończenia wierszy mają ostrzeżenie", /mieszane zakończenia wierszy/.test(await komunikatStrony()) && (await strona.locator(BEZ_DATA.edytorNiezapisane).count()) === 0);
  await edytorPole(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("d");
  const probyPrzed = (await licznik()).proby;
  await strona.keyboard.press("Control+s");
  await strona.locator(EDYTOR_OKNO_ZAPISU + '[open] [data-akcja="confirm"]').waitFor({ timeout: 8000 });
  wynik("edytor: mieszane zakończenia: podgląd zapowiada zmianę zakończeń wierszy", /zmieni zakończenia wierszy/.test(await strona.locator(EDYTOR_OKNO_ZAPISU).innerText()));
  await strona.locator(EDYTOR_OKNO_ZAPISU + ' [data-akcja="confirm-cancel"]').click();
  await strona.locator(EDYTOR_OKNO_ZAPISU + ":not([open])").waitFor({ state: "attached", timeout: 4000 });
  wynik("edytor: mieszane zakończenia: bez potwierdzenia nic nie jest wysyłane", (await licznik()).proby === probyPrzed);
  await strona.keyboard.press("Control+s");
  await edytorPotwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: mieszane zakończenia: po potwierdzeniu zapis z LF", (await licznik()).zapis.tresc === "a\nb\nc\nd");

  // Plik krytyczny: ostrzeżenie, potwierdzenie przy zapisie, odmowa walidatora zostawia zmiany w edytorze.
  await stub("/_plik", { sciezka: "/etc/sudoers.d/admin", tresc: "admin ALL=(ALL) NOPASSWD: ALL\n" });
  await edytorOtworzPlik(strona, "/etc/sudoers.d/admin");
  wynik("edytor: plik krytyczny ma ostrzeżenie przy otwarciu", /Plik krytyczny dla serwera/.test(await komunikatStrony()));
  await edytorPole(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("# nowy");
  await strona.keyboard.press("Control+s");
  await strona.locator(EDYTOR_OKNO_ZAPISU + '[open] [data-akcja="confirm"]').waitFor({ timeout: 8000 });
  const oknoKrytyczne = await strona.locator(EDYTOR_OKNO_ZAPISU).innerText();
  wynik("edytor: zapis pliku krytycznego opisuje skutek, ocenia ryzyko jako wysokie i prosi o hasło", /Plik wpływa na działanie serwera/.test(oknoKrytyczne) && /Ryzyko wysokie/.test(oknoKrytyczne) && (await strona.locator(EDYTOR_POLE_HASLA).count()) === 1);
  const przedProba = (await licznik()).proby || 0;
  await strona.locator(EDYTOR_OKNO_ZAPISU + ' [data-akcja="confirm-cancel"]').click();
  await strona.locator(EDYTOR_OKNO_ZAPISU + ":not([open])").waitFor({ state: "attached", timeout: 4000 });
  wynik("edytor: anulowanie potwierdzenia niczego nie wysyła", ((await licznik()).proby || 0) === przedProba);
  await strona.keyboard.press("Control+s");
  await edytorPotwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: zapis pliku krytycznego po zatwierdzeniu w oknie nie niesie dodatkowego parametru potwierdzenia", (await licznik()).zapis.potwierdzam_plik_krytyczny === undefined && (await licznik()).zapis.haslo_podane === true);
  await edytorPole(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("BŁĄD");
  await strona.keyboard.press("Control+s");
  await strona.locator(EDYTOR_OKNO_ZAPISU + "[open] [data-confirm=password-input]").fill("haslo-testowe-1234");
  await strona.locator(EDYTOR_OKNO_ZAPISU + ' [data-akcja="confirm"]').click();
  await strona.locator(EDYTOR_OKNO_ZAPISU + ' [data-confirm="error"]', { hasText: "visudo" }).waitFor({ timeout: 8000 });
  const oknoOdmowy = await strona.locator(EDYTOR_OKNO_ZAPISU).innerText();
  wynik("edytor: odmowa walidatora pokazuje jego wynik w oknie, a zmiany zostają w edytorze", /visudo/.test(oknoOdmowy) && /błąd składni/.test(oknoOdmowy) && /BŁĄD/.test(await edytorTresc(strona)) && (await strona.locator(BEZ_DATA.edytorNiezapisane).count()) === 1);
  await strona.locator(EDYTOR_OKNO_ZAPISU + ' [data-akcja="confirm-cancel"]').click();
  await strona.locator(EDYTOR_OKNO_ZAPISU + ":not([open])").waitFor({ state: "attached", timeout: 4000 });
  await plikiMenuStrony(strona, "close-tab");
  await strona.locator("#okno-edytora button", { hasText: "Odrzuć zmiany" }).click();

  // Historia: wyjście po „Wstecz” nie dodaje wpisu, „Dalej” wraca do edytora.
  await przejdz(strona, "#/serwer/danaco-nexus/pliki/" + encodeURIComponent("/etc"));
  await plikiCzekajNaListe(strona);
  await plikiMenuWiersza(strona, "hosts", "edit");
  await edytorPole(strona).waitFor({ timeout: 8000 });
  const dlugosc = await strona.evaluate(() => history.length);
  await edytorPole(strona).click();
  await strona.keyboard.type("q");
  await strona.evaluate(() => history.back());
  await strona.locator("#okno-edytora[open]").waitFor({ timeout: 4000 });
  await strona.locator("#okno-edytora button", { hasText: "Odrzuć zmiany" }).click();
  await plikiCzekajNaListe(strona);
  wynik("edytor: „Wstecz” i „Odrzuć zmiany” lądują na liście bez nowego wpisu historii", /\/pliki\//.test(decodeURIComponent(await strona.evaluate(() => location.hash))) && (await strona.evaluate(() => history.length)) === dlugosc);
  await strona.evaluate(() => history.forward());
  await edytorPole(strona).waitFor({ timeout: 8000 });
  wynik("edytor: „Dalej” wraca do edytora bez pytania, treść z serwera", (await strona.locator("#okno-edytora[open]").count()) === 0 && !/q/.test((await edytorTresc(strona)).split("\n")[0].slice(-1)));
  await strona.evaluate(() => history.back());
  await plikiCzekajNaListe(strona);
  await strona.evaluate(() => history.forward());
  await edytorPole(strona).waitFor({ timeout: 8000 });
  await edytorPole(strona).click();
  await strona.keyboard.type("z");
  await strona.evaluate(() => history.back());
  await strona.locator("#okno-edytora[open]").waitFor({ timeout: 4000 });
  await strona.locator("#okno-edytora button", { hasText: "Zapisz i wyjdź" }).click();
  await edytorPotwierdzZapis(strona);
  await plikiCzekajNaListe(strona);
  wynik("edytor: „Wstecz” i „Zapisz i wyjdź” też nie dodają wpisu, dwukrotne Wstecz i Dalej działają", (await strona.evaluate(() => history.length)) === dlugosc && /z/.test((await licznik()).zapis.tresc));
  await strona.evaluate(() => history.forward());
  await edytorPole(strona).waitFor({ timeout: 8000 });
  wynik("edytor: po zapisie „Dalej” otwiera zapisany plik", /z/.test(await edytorTresc(strona)));

  // Szkic na telefon: przy ukryciu karty zmiany idą do sessionStorage i wracają po ponownym otwarciu.
  await stub("/_plik", { sciezka: "/etc/szkic.txt", tresc: "pierwotna\n" });
  await edytorOtworzPlik(strona, "/etc/szkic.txt");
  await edytorPole(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("moj szkic");
  await strona.evaluate(() => { Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true }); document.dispatchEvent(new Event("visibilitychange")); });
  await pamiecKartyPrzeladuj(strona);
  await naZywo(strona);
  await strona.locator("button", { hasText: "Przywróć szkic" }).waitFor({ timeout: 10000 });
  wynik("edytor: po ponownym otwarciu pliku strona proponuje przywrócenie szkicu", /niezapisane zmiany z poprzedniego otwarcia/.test(await komunikatStrony()) && !/zmienił się na serwerze/.test(await komunikatStrony()));
  await strona.locator("button", { hasText: "Przywróć szkic" }).click();
  wynik("edytor: przywrócony szkic wraca do edytora jako niezapisana zmiana", /moj szkic/.test(await edytorTresc(strona)) && (await strona.locator(BEZ_DATA.edytorNiezapisane).count()) === 1 && (await strona.locator("button", { hasText: "Przywróć szkic" }).count()) === 0);
  await strona.evaluate(() => { Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true }); document.dispatchEvent(new Event("visibilitychange")); });
  await stub("/_plik", { sciezka: "/etc/szkic.txt", tresc: "ktos zmienil\n" });
  await pamiecKartyPrzeladuj(strona);
  await naZywo(strona);
  await strona.locator("button", { hasText: "Przywróć szkic" }).waitFor({ timeout: 10000 });
  wynik("edytor: szkic starszy od wersji pliku ostrzega o zmianie na serwerze", /zmienił się na serwerze od zapisania szkicu/.test(await komunikatStrony()));
  await strona.locator("button", { hasText: "Przywróć szkic" }).click();
  await edytorPole(strona).click();
  await strona.keyboard.press("Control+s");
  await strona.locator(EDYTOR_OKNO_ZAPISU + "[open]").waitFor({ timeout: 8000 });
  wynik("edytor: zapis przywróconego szkicu starszej wersji zgłasza konflikt", /zmienił się na serwerze/.test(await strona.locator(EDYTOR_OKNO_ZAPISU).innerText()));
  await strona.locator(EDYTOR_OKNO_ZAPISU + ' [data-akcja="confirm-cancel"]').click();
  await strona.locator(EDYTOR_OKNO_ZAPISU + ":not([open])").waitFor({ state: "attached", timeout: 4000 });
  await strona.locator('#widok [data-akcja="file-load-server"]').click();
  await strona.waitForFunction(() => /Wczytano wersję z serwera/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  await pamiecKartyPrzeladuj(strona);
  await naZywo(strona);
  await edytorPole(strona).waitFor({ timeout: 8000 });
  wynik("edytor: po zapisie lub wczytaniu wersji szkic nie wraca", (await strona.locator("button", { hasText: "Przywróć szkic" }).count()) === 0);
  wynik("edytor (poprawki): brak błędów skryptu i naruszeń polityki treści", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszEdytoraWTelefonie(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc: 400, wysokosc: 800 });
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await edytorOtworzPlik(strona, "/etc/hosts");
  await edytorPole(strona).click();
  await strona.keyboard.press("Control+h");
  const szerPanelu = await strona.locator(".cm-panel.cm-search").evaluate((p) => p.getBoundingClientRect().width);
  const szerPola = await strona.locator(".cm-search input[name=search]").evaluate((p) => p.getBoundingClientRect().width);
  const wysokosc = await strona.locator(".cm-panel.cm-search").evaluate((p) => p.getBoundingClientRect().height);
  wynik("edytor w telefonie: pola szukaj i zamień na całą szerokość panelu", szerPola > szerPanelu * 0.8, `${szerPola} z ${szerPanelu}`);
  wynik("edytor w telefonie: panel szukaj i zamień zajmuje niewiele miejsca", wysokosc < 230, String(wysokosc));
  const szerokosci = await strona.evaluate(() => ({ strona: document.documentElement.scrollWidth, okno: document.documentElement.clientWidth }));
  wynik("edytor w telefonie: strona nie przewija się poziomo", szerokosci.strona <= szerokosci.okno, JSON.stringify(szerokosci));
  wynik("edytor w telefonie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  await kontekst.close();
}

/* ---------- Poczta: domeny, konta, skrzynki, przekazywanie (klocki data-table, filter-list, form, confirm, Resource, detail-panel; selektory po atrybutach data-*) ---------- */

// Sprawdza treść strony (#widok), bez nagłówka z miernikiem połączenia, który przy „Dane nieaktualne” wystaje poza ekran telefonu niezależnie od poczty.
const pocztaBezPoziomegoPrzewijania = (strona) => strona.evaluate(() => { const w = document.querySelector("#widok"); return w.scrollWidth <= w.clientWidth + 1 && w.getBoundingClientRect().right <= document.documentElement.clientWidth + 1; });
const POCZTA_WIERSZ = (id) => `tr[data-row="${id}"]`;
const POCZTA_OKNO_POTWIERDZENIA = "#okno-potwierdzenia[open]";
// Zrzuty widoków Poczty (cały widok, nie tylko ekran) do katalogu z DANACO_ZRZUTY.
async function pocztaZrzut(strona, nazwa) {
  const katalogZrzutow = process.env.DANACO_ZRZUTY || null;
  if (!katalogZrzutow) return;
  fs.mkdirSync(katalogZrzutow, { recursive: true });
  await strona.screenshot({ path: path.join(katalogZrzutow, "poczta-" + nazwa + ".png"), fullPage: true });
}
async function pocztaCzekajNaTekst(strona, wzor) {
  try {
    await strona.waitForFunction((w) => new RegExp(w).test(document.querySelector("#widok").textContent), wzor.source, { timeout: 8000 });
  } catch (blad) {
    console.log("OCZEKIWANO " + wzor + "; STRONA: " + (await profilWidokTekst(strona)).slice(0, 700));
    throw blad;
  }
}
// Powiadomienia (toasty) po zmianie: tekst z kontenera #powiadomienia.
async function pocztaCzekajNaPowiadomienie(strona, wzor) {
  try {
    await strona.waitForFunction((w) => new RegExp(w).test(document.querySelector("#powiadomienia").textContent), wzor.source, { timeout: 8000 });
  } catch (blad) {
    console.log("OCZEKIWANO POWIADOMIENIA " + wzor + "; JEST: " + (await strona.locator("#powiadomienia").innerText()).slice(0, 400));
    throw blad;
  }
}
async function pocztaWejdz(strona, trasa) {
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  await przejdz(strona, trasa || "#/poczta");
  await strona.waitForFunction(() => !document.querySelector('#widok [data-stan-zasobu="loading"]'), null, { timeout: 8000 }).catch(() => {});
}
// Okno potwierdzenia: czeka na otwarcie, zwraca jego tekst; `potwierdz` klika czasownik, `anuluj` rezygnuje.
async function pocztaOknoPotwierdzenia(strona) {
  await strona.locator(POCZTA_OKNO_POTWIERDZENIA).waitFor({ timeout: 8000 });
  return (await strona.locator(POCZTA_OKNO_POTWIERDZENIA).innerText()).replace(/\s+/g, " ");
}
const pocztaPotwierdzOkno = async (strona) => { await strona.locator(POCZTA_OKNO_POTWIERDZENIA + ' [data-akcja="confirm"]').click(); };
const pocztaAnulujOkno = async (strona) => { await strona.locator(POCZTA_OKNO_POTWIERDZENIA + ' [data-akcja="confirm-cancel"]').click(); await strona.locator("#okno-potwierdzenia:not([open])").waitFor({ state: "attached", timeout: 5000 }); };
async function pocztaCzekajNaZamkniecie(strona) {
  await strona.locator("#okno-potwierdzenia:not([open])").waitFor({ state: "attached", timeout: 8000 });
}
const pocztaWywolania = async (operacja) => ((await licznik()).poczta || []).filter((w) => w.adres === "/api/poczta/" + operacja);
const pocztaTabela = (strona, klucz) => strona.locator(`[data-table="${klucz}"]`);
const pocztaWierszeTabeli = (strona, klucz) => strona.locator(`[data-table="${klucz}"] tbody tr[data-row]`);
const pocztaPole = (strona, formularz, pole) => strona.locator(`[data-form^="${formularz}"] [data-pole="${pole}"]`);
async function pocztaWypelnijPole(strona, formularz, pole, wartosc) {
  const kontrolka = pocztaPole(strona, formularz, pole).locator("input, select, textarea").first();
  if ((await kontrolka.evaluate((el) => el.tagName)) === "SELECT") await kontrolka.selectOption(wartosc); else await kontrolka.fill(wartosc);
}
// „Zastosuj” bez zmian ma aria-disabled (podpowiedź „Brak zmian…”), ale nadal sprawdza pola, więc klik wymuszony pokazuje błędy wymaganych pól.
const pocztaZastosujFormularz = (strona, formularz) => strona.locator(`[data-form-actions^="${formularz}"] [data-akcja="apply"]`).click({ force: true });
const pocztaZaznaczWiersz = (strona, klucz, id) => strona.locator(`[data-table="${klucz}"] ${POCZTA_WIERSZ(id)} [data-akcja="table-select"]`).check();
const pocztaMenuWiersza = async (strona, klucz, id, pozycja) => {
  await strona.locator(`[data-table="${klucz}"] ${POCZTA_WIERSZ(id)} [data-akcja="more"]`).click();
  await strona.locator(`[data-table="${klucz}"] ${POCZTA_WIERSZ(id)} [data-akcja="${pozycja}"]`).click();
};
const pocztaMenuStrony = async (strona, pozycja) => {
  await strona.locator(BEZ_DATA.stronaAkcje + ' [data-akcja="more"]').click();
  await strona.locator(`${BEZ_DATA.stronaAkcje} [data-akcja="${pozycja}"]`).click();
};

async function scenariuszPoczty(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  await strona.locator('#nawigacja-glowna a[data-temat="office"]').click();
  await czekajNaTytul(strona, /^Poczta$/);
  await pocztaTabela(strona, "mail-accounts").waitFor({ timeout: 8000 });
  const tekst = await strona.locator("#widok").textContent();
  wynik("poczta: lista kont z rozmiarem, limitem i aliasami", /danaco-group\.pl/.test(tekst) && /support@danaco-core\.pl/.test(tekst) && /4,5\sMiB z 5\sMiB\s\(90%\)/.test(tekst) && /1\salias/.test(tekst), tekst.replace(/\s+/g, " ").slice(-700));
  wynik("poczta: konto administracyjne i prawie pełna skrzynka są oznaczone", /Administrator/.test(tekst) && /Prawie pełne/.test(tekst));
  wynik("poczta: zakładka Biuro w nawigacji jest bieżąca", /biuro/i.test(await strona.locator('#nawigacja-glowna a[aria-current="page"]').innerText()));
  wynik("poczta: wiersze kont i licznik „N z M”", (await pocztaWierszeTabeli(strona, "mail-accounts").count()) === 4 && (await strona.locator('[data-filter-list="mail-accounts"] [data-licznik]').getAttribute("data-licznik")) === "4/4");
  const kartyStrony = async () => (await strona.locator("a[data-karta]").allInnerTexts()).map((t) => t.replace(/\s+/g, "")).join("|");
  wynik("poczta: karty Konta, Domeny i Przekazywanie z licznikami, domyślna Konta", (await doczekaj(async () => (await kartyStrony()) === "Konta4|Domeny3|Przekazywanie1")) && (await strona.locator('a[data-karta][aria-current="page"]').getAttribute("data-karta")) === "konta", await kartyStrony());
  wynik("poczta: podtytuł podsumowuje domeny, konta i zajęte miejsce", /3 domeny · 4 konta · zajęte/.test(await strona.locator("#widok " + BEZ_DATA.stronaNaglowek).innerText()));
  await pocztaZrzut(strona, "konta-1366");

  // szukanie i filtry (stan w adresie)
  const szukaj = strona.locator('[data-filter-list="mail-accounts"] [data-akcja="list-search"]');
  await szukaj.fill("postmaster");
  wynik("poczta: szukanie znajduje konto po aliasie i chowa pozostałe", (await pocztaWierszeTabeli(strona, "mail-accounts").count()) === 1 && /dariusz@danaco-group\.pl/.test(await profilWidokTekst(strona)) && /q=postmaster/.test(await strona.evaluate(() => location.hash)));
  await szukaj.fill("nie-ma-takiego");
  wynik("poczta: brak wyników szukania ma komunikat i „Wyczyść”", /Nic nie pasuje do filtrów/.test(await profilWidokTekst(strona)) && (await strona.locator('[data-akcja="list-clear"]').count()) >= 1);
  await strona.locator('[data-filter-list="mail-accounts"] [role="search"] [data-akcja="list-clear"]').click();
  wynik("poczta: „Wyczyść” przywraca wszystkie konta", (await pocztaWierszeTabeli(strona, "mail-accounts").count()) === 4 && !/q=/.test(await strona.evaluate(() => location.hash)));
  await strona.locator('[data-filter="stan.prawie-pelne"]').click();
  wynik("poczta: filtr stanu „Prawie pełne” zostawia jedno konto", (await pocztaWierszeTabeli(strona, "mail-accounts").count()) === 1 && /f=stan\.prawie-pelne/.test(await strona.evaluate(() => location.hash)));
  await strona.locator('[data-filter="stan.prawie-pelne"]').click();
  await strona.locator('[data-filter="domena.b"]').click();
  wynik("poczta: filtr domeny zostawia konta jednej domeny", (await pocztaWierszeTabeli(strona, "mail-accounts").count()) === 3);
  await strona.locator('[data-filter="rozmiar.do-1-gib"]').click();
  wynik("poczta: filtr rozmiaru łączy się z filtrem domeny („i”)", (await pocztaWierszeTabeli(strona, "mail-accounts").count()) === 1 && /dariusz/.test(await profilWidokTekst(strona)));
  await strona.locator('[data-filter-list="mail-accounts"] [role="search"] [data-akcja="list-clear"]').click();
  await strona.locator('[data-table="mail-accounts"] th button[data-kolumna="size"]').click();
  await strona.locator('[data-table="mail-accounts"] th button[data-kolumna="size"]').click();
  wynik("poczta: sortowanie malejąco po zajętym miejscu zapisane w adresie", /sort=-size/.test(await strona.evaluate(() => location.hash)) && (await pocztaWierszeTabeli(strona, "mail-accounts").first().getAttribute("data-row")) === "k");

  // rozwijany wiersz
  await strona.locator(`[data-table="mail-accounts"] ${POCZTA_WIERSZ("k")} [data-akcja="table-toggle"]`).click();
  await strona.locator('[data-table="mail-accounts"] [data-detail="k"]').waitFor({ timeout: 5000 });
  wynik("poczta: wiersz konta rozwija aliasy w miejscu (?row=)", /postmaster@danaco-core\.pl/.test(await strona.locator('[data-table="mail-accounts"] [data-detail="k"]').innerText()) && /row=k/.test(await strona.evaluate(() => location.hash)));
  await strona.locator(`[data-table="mail-accounts"] ${POCZTA_WIERSZ("k")} [data-akcja="table-toggle"]`).click();

  // działania zbiorcze: jedno okno, administrator pominięty
  await pocztaZaznaczWiersz(strona, "mail-accounts", "a");
  await pocztaZaznaczWiersz(strona, "mail-accounts", "f");
  await pocztaZaznaczWiersz(strona, "mail-accounts", "k");
  wynik("poczta: pasek zbiorczy pokazuje liczbę zaznaczonych kont", /Zaznaczone: 3/.test(await strona.locator("[data-zaznaczone]").innerText()));
  await strona.locator('[data-akcja="mail-bulk-disable"]').click();
  let okno = await pocztaOknoPotwierdzenia(strona);
  wynik("poczta: wyłączenie zbiorcze to jedno okno z kontami i pominiętym administratorem", /Wyłączyć konta \(2\)\?/.test(okno) && /noreply@danaco-group\.pl/.test(okno) && /dariusz@danaco-group\.pl/.test(okno) && /Pominięte\s*admin@danaco-group\.pl \(konto administracyjne\)/.test(okno) && (await strona.locator(POCZTA_OKNO_POTWIERDZENIA).count()) === 1, okno.slice(0, 300));
  await pocztaAnulujOkno(strona);
  wynik("poczta: anulowanie nie zmienia żadnego konta", (await pocztaWywolania("konto-wlacz")).length === 0);
  await strona.locator('[data-akcja="mail-bulk-disable"]').click();
  await pocztaOknoPotwierdzenia(strona);
  await pocztaPotwierdzOkno(strona);
  await pocztaCzekajNaZamkniecie(strona);
  await pocztaCzekajNaPowiadomienie(strona, /Wyłączono 2 konta/);
  const wylaczenia = await pocztaWywolania("konto-wlacz");
  wynik("poczta: potwierdzone wyłączenie wysyła po jednej zmianie na konto, bez administratora", wylaczenia.length === 2 && wylaczenia.every((w) => w.cialo.wlaczone === false && w.cialo.id !== "a"), JSON.stringify(wylaczenia.map((w) => w.cialo)));
  wynik("poczta: wyłączone konta mają stan „Wyłączone” po odświeżeniu listy", await doczekaj(async () => (await strona.locator('[data-table="mail-accounts"] tbody tr', { hasText: "Wyłączone" }).count()) === 2));
  await strona.locator('[data-filter="stan.wylaczone"]').click();
  wynik("poczta: filtr „Wyłączone” pokazuje dwa konta", (await pocztaWierszeTabeli(strona, "mail-accounts").count()) === 2);
  await strona.locator('[data-akcja="table-select-all"]').check();
  await strona.locator('[data-akcja="mail-bulk-enable"]').click();
  okno = await pocztaOknoPotwierdzenia(strona);
  wynik("poczta: włączenie zbiorcze zaznaczonych kont", /Włączyć konta \(2\)\?/.test(okno), okno.slice(0, 200));
  await pocztaPotwierdzOkno(strona);
  await pocztaCzekajNaZamkniecie(strona);
  wynik("poczta: włączenie zbiorcze wysyła dwie zmiany", await doczekaj(async () => (await pocztaWywolania("konto-wlacz")).filter((w) => w.cialo.wlaczone === true).length === 2));
  await strona.locator('[data-filter-list="mail-accounts"] [role="search"] [data-akcja="list-clear"]').click();
  await strona.locator('[data-akcja="table-clear-selection"]').click();
  wynik("poczta: „Odznacz” czyści zaznaczenie i pasek zbiorczy znika", (await strona.locator("[data-zaznaczone]").count()) === 0);
  await pocztaZaznaczWiersz(strona, "mail-accounts", "f");
  await strona.locator('[data-akcja="mail-bulk-delete"]').click();
  okno = await pocztaOknoPotwierdzenia(strona);
  wynik("poczta: usunięcie zbiorcze ma czerwony przycisk i pokazuje ryzyko oraz brak cofnięcia", /Usunąć konta \(1\)\?/.test(okno) && /Ryzyko/i.test(okno) && /Czy da się cofnąć\s*Nie/i.test(okno) && (await strona.locator(POCZTA_OKNO_POTWIERDZENIA + ' [data-akcja="confirm"]').getAttribute("class")).includes("przycisk-niebezpieczny"), okno.slice(0, 300));
  wynik("poczta: samo otwarcie okna niczego nie usuwa", !((await licznik()).pocztaUsuniecia || []).length);
  await pocztaAnulujOkno(strona);

  // pojedyncze konto z menu wiersza
  await pocztaMenuWiersza(strona, "mail-accounts", "j", "toggle");
  okno = await pocztaOknoPotwierdzenia(strona);
  wynik("poczta: wyłączenie jednego konta z menu wiersza przez okno potwierdzenia", /Wyłączyć konto\?/.test(okno) && /support@danaco-core\.pl/.test(okno));
  await pocztaAnulujOkno(strona);
  await strona.locator(`[data-table="mail-accounts"] ${POCZTA_WIERSZ("a")} [data-akcja="more"]`).click();
  wynik("poczta: konto administracyjne ma w menu wiersza zablokowane zmiany (zmienia się je na jego stronie)", (await strona.locator(`[data-table="mail-accounts"] ${POCZTA_WIERSZ("a")} [data-akcja="delete"]`).getAttribute("aria-disabled")) === "true");
  await strona.keyboard.press("Escape");

  // nowe konto: formularz, walidacja, błędy usługi w oknie, jednorazowe hasło
  await strona.locator(BEZ_DATA.stronaAkcje + ' [data-akcja="add-account"]').click();
  await strona.locator('[data-form^="mail-new-account"]').waitFor({ timeout: 5000 });
  // Fokus jest ustawiany po narysowaniu formularza (kolejna klatka), więc krótko czekamy zamiast sprawdzać natychmiast.
  wynik("poczta: otwarcie formularza przenosi fokus na nazwę konta", await strona.waitForFunction(() => document.activeElement && document.activeElement.closest('[data-pole="name"]') !== null, null, { timeout: 3000 }).then(() => true, () => false));
  wynik("poczta: pole hasła jest ukryte, a przycisk pokazuje i chowa wpisywany tekst", (await pocztaPole(strona, "mail-new-account", "password").locator("input").getAttribute("type")) === "password");
  // Pole nazwy traci fokus przy kliknięciu i pokazuje błąd „wymagane”, co przesuwa przycisk między naciśnięciem a puszczeniem myszy; sprawdzamy więc samo przełączenie (klik programowy).
  const przelaczHaslo = () => strona.evaluate(() => document.querySelector('[data-akcja="mail-reveal"]').click());
  await przelaczHaslo();
  wynik("poczta: po „Pokaż hasło” pole jest jawne, a przycisk zmienia nazwę", (await pocztaPole(strona, "mail-new-account", "password").locator("input").getAttribute("type")) === "text" && (await strona.locator('[data-akcja="mail-reveal"]').textContent()) === "Ukryj hasło");
  await przelaczHaslo();
  await pocztaZastosujFormularz(strona, "mail-new-account");
  wynik("poczta: pusta nazwa konta jest zgłoszona przy polu, bez okna", /To pole jest wymagane/.test(await pocztaPole(strona, "mail-new-account", "name").innerText()) && (await strona.locator(POCZTA_OKNO_POTWIERDZENIA).count()) === 0);
  await pocztaWypelnijPole(strona, "mail-new-account", "name", "Zły Adres");
  await pocztaWypelnijPole(strona, "mail-new-account", "domain", "c");
  await pocztaWypelnijPole(strona, "mail-new-account", "password", "krótkie");
  await pocztaZastosujFormularz(strona, "mail-new-account");
  wynik("poczta: za krótkie hasło jest odrzucone na stronie (12 do 128 znaków)", /od 12 do 128/.test(await pocztaPole(strona, "mail-new-account", "password").innerText()));
  await pocztaWypelnijPole(strona, "mail-new-account", "password", "");
  await pocztaZastosujFormularz(strona, "mail-new-account");
  okno = await pocztaOknoPotwierdzenia(strona);
  wynik("poczta: zapis pokazuje podgląd „było → będzie” z hasłem ukrytym", /Utworzyć konto\?/.test(okno) && /Nazwa przed @/.test(okno) && /Zły Adres/.test(okno) && !/krótkie/.test(okno), okno.slice(0, 300));
  await pocztaPotwierdzOkno(strona);
  await strona.locator(POCZTA_OKNO_POTWIERDZENIA + ' [data-confirm="error"]').waitFor({ timeout: 8000 });
  wynik("poczta: błąd nazwy z usługi zostaje w oknie potwierdzenia", /małe litery, cyfry/.test(await strona.locator(POCZTA_OKNO_POTWIERDZENIA + ' [data-confirm="error"]').innerText()));
  await pocztaAnulujOkno(strona);
  await pocztaWypelnijPole(strona, "mail-new-account", "name", "support");
  await pocztaZastosujFormularz(strona, "mail-new-account");
  await pocztaOknoPotwierdzenia(strona);
  await pocztaPotwierdzOkno(strona);
  await strona.locator(POCZTA_OKNO_POTWIERDZENIA + ' [data-confirm="error"]').waitFor({ timeout: 8000 });
  wynik("poczta: zajęty adres jest zgłoszony w oknie", /jest już zajęty/.test(await strona.locator(POCZTA_OKNO_POTWIERDZENIA + ' [data-confirm="error"]').innerText()));
  await pocztaAnulujOkno(strona);
  await pocztaWypelnijPole(strona, "mail-new-account", "name", "nowe.konto");
  await pocztaWypelnijPole(strona, "mail-new-account", "description", "Konto próbne");
  await pocztaWypelnijPole(strona, "mail-new-account", "limit", "25");
  await pocztaZastosujFormularz(strona, "mail-new-account");
  await pocztaOknoPotwierdzenia(strona);
  await pocztaPotwierdzOkno(strona);
  await strona.locator('[data-mail-password="value"]').waitFor({ timeout: 8000 });
  const haslo = await strona.locator('[data-mail-password="value"]').inputValue();
  const wywolanie = (await pocztaWywolania("konto-utworz")).pop().cialo;
  wynik("poczta: nowe konto pokazuje wygenerowane hasło do skopiowania i nie wysyła hasła, gdy go nie wpisano", /^ProbneHaslo/.test(haslo) && wywolanie.haslo === null && wywolanie.limit_b === 26214400 && wywolanie.domena_id === "c" && wywolanie.nazwa === "nowe.konto", JSON.stringify(wywolanie));
  wynik("poczta: nowe konto jest na liście, a formularz zniknął", (await doczekaj(async () => /nowe\.konto@danaco-core\.pl/.test(await pocztaTabela(strona, "mail-accounts").textContent()))) && (await strona.locator('[data-form^="mail-new-account"]').count()) === 0);
  await pocztaZrzut(strona, "haslo-jednorazowe");
  await strona.locator('[data-section="mail-password"] button', { hasText: "Kopiuj" }).click();
  await strona.waitForFunction(() => /Skopiowano|ręcznie/.test(document.querySelector('[data-section="mail-password"]').textContent), null, { timeout: 5000 });
  wynik("poczta: przycisk kopiowania hasła reaguje", true);
  await strona.locator('[data-akcja="mail-password-done"]').click();
  wynik("poczta: hasło znika ze strony po zamknięciu i nie zostaje w drzewie DOM", (await strona.locator('[data-mail-password="value"]').count()) === 0 && !(await strona.content()).includes(haslo));
  // formularz zamykany bez zapisu pyta o zgodę, gdy ma wpisane dane
  await strona.locator(BEZ_DATA.stronaAkcje + ' [data-akcja="add-account"]').click();
  await pocztaWypelnijPole(strona, "mail-new-account", "name", "tymczasowe");
  await strona.locator('[data-akcja="mail-form-close"]').click();
  okno = await pocztaOknoPotwierdzenia(strona);
  wynik("poczta: zamknięcie formularza z wpisanymi danymi pyta o zgodę", /Odrzucić wpisane dane\?/.test(okno));
  await pocztaPotwierdzOkno(strona);
  await pocztaCzekajNaZamkniecie(strona);
  wynik("poczta: po odrzuceniu formularz znika", (await strona.locator('[data-form^="mail-new-account"]').count()) === 0);
  wynik("poczta: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  // Karta Domeny ma osobną funkcję scenariusza, uruchamianą tu na świeżym stanie próbnym (lista scenariuszy w pliku zostaje bez zmian).
  await stub("/_scenariusz", { poczta: null });
  await scenariuszDomenPoczty(przegladarka);
}

async function scenariuszDomenPoczty(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await pocztaWejdz(strona, "#/poczta?karta=domeny");
  await pocztaTabela(strona, "mail-domains").waitFor({ timeout: 8000 });
  const tekst = await pocztaTabela(strona, "mail-domains").textContent();
  wynik("domeny: lista domen z liczbą kont, miejscem i stanem", /danaco-group\.pl/.test(tekst) && /pusta\.pl/.test(tekst) && /Włączona/.test(tekst) && (await pocztaWierszeTabeli(strona, "mail-domains").count()) === 3, tekst.replace(/\s+/g, " ").slice(0, 300));
  wynik("domeny: karta Domeny jest bieżąca, tytuł strony ją nazywa", (await strona.locator('a[data-karta][aria-current="page"]').getAttribute("data-karta")) === "domeny" && /Poczta · Domeny/.test(await strona.title()));
  await strona.locator('[data-filter="konta.puste"]').click();
  wynik("domeny: filtr „Bez kont” zostawia domenę pusta.pl", (await pocztaWierszeTabeli(strona, "mail-domains").count()) === 1 && /pusta\.pl/.test(await profilWidokTekst(strona)));
  await strona.locator('[data-filter-list="mail-domains"] [role="search"] [data-akcja="list-clear"]').click();
  await strona.locator('[data-filter="stan.wlaczona"]').click();
  wynik("domeny: filtr stanu „Włączona” pokazuje wszystkie trzy domeny, „Wyłączona” ma licznik 0", (await pocztaWierszeTabeli(strona, "mail-domains").count()) === 3 && /Wyłączona \(0\)/.test(await strona.locator('[data-filter-list="mail-domains"]').innerText()));
  await strona.locator('[data-filter-list="mail-domains"] [role="search"] [data-akcja="list-clear"]').click();
  await pocztaZrzut(strona, "domeny-1366");

  // menu wiersza: konta domeny i dodanie konta w tej domenie
  await strona.locator(`[data-table="mail-domains"] ${POCZTA_WIERSZ("b")} [data-akcja="more"]`).click();
  wynik("domeny: domena z kontami ma zablokowane usuwanie z powodem w menu", (await strona.locator(`[data-table="mail-domains"] ${POCZTA_WIERSZ("b")} [data-akcja="delete"]`).getAttribute("aria-disabled")) === "true");
  await strona.locator(`[data-table="mail-domains"] ${POCZTA_WIERSZ("b")} [data-akcja="accounts"]`).click();
  await pocztaTabela(strona, "mail-accounts").waitFor({ timeout: 8000 });
  wynik("domeny: „Pokaż konta” otwiera listę kont z filtrem domeny", /f=domena\.b/.test(await strona.evaluate(() => location.hash)) && (await pocztaWierszeTabeli(strona, "mail-accounts").count()) === 3);
  await przejdz(strona, "#/poczta?karta=domeny");
  await pocztaTabela(strona, "mail-domains").waitFor({ timeout: 8000 });
  await pocztaMenuWiersza(strona, "mail-domains", "c", "add-account");
  await strona.locator('[data-form^="mail-new-account"]').waitFor({ timeout: 5000 });
  wynik("domeny: „Dodaj konto…” z domeny otwiera formularz na karcie Konta z tą domeną", (await pocztaPole(strona, "mail-new-account", "domain").locator("select").inputValue()) === "c" && (await strona.locator('a[data-karta][aria-current="page"]').getAttribute("data-karta")) === "konta");
  await strona.locator('[data-akcja="mail-form-close"]').click();
  await przejdz(strona, "#/poczta?karta=domeny");
  await pocztaTabela(strona, "mail-domains").waitFor({ timeout: 8000 });

  // nowa domena
  await strona.locator(BEZ_DATA.stronaAkcje + ' [data-akcja="add-domain"]').click();
  await strona.locator('[data-form^="mail-new-domain"]').waitFor({ timeout: 5000 });
  await pocztaWypelnijPole(strona, "mail-new-domain", "name", "zła domena");
  await pocztaZastosujFormularz(strona, "mail-new-domain");
  wynik("domeny: niepoprawna nazwa domeny jest zgłoszona przy polu, bez okna", /np\. przyklad\.pl/.test(await pocztaPole(strona, "mail-new-domain", "name").innerText()) && (await strona.locator(POCZTA_OKNO_POTWIERDZENIA).count()) === 0);
  await pocztaWypelnijPole(strona, "mail-new-domain", "name", "przyklad.pl");
  await pocztaZastosujFormularz(strona, "mail-new-domain");
  const okno = await pocztaOknoPotwierdzenia(strona);
  wynik("domeny: zapis nowej domeny pokazuje podgląd i potwierdzenie", /Dodać domenę\?/.test(okno) && /przyklad\.pl/.test(okno), okno.slice(0, 250));
  await pocztaPotwierdzOkno(strona);
  await czekajNaTytul(strona, /^przyklad\.pl$/);
  await pocztaCzekajNaTekst(strona, /Serwer pocztowy nie podaje rekordów: MX, SPF, DKIM, DMARC/);
  wynik("domeny: dodana domena otwiera swoją stronę z informacją o brakujących rekordach", true);
  await pocztaCzekajNaPowiadomienie(strona, /Domena dodana/);
  await pocztaZrzut(strona, "domena-pusta");
  await pocztaMenuStrony(strona, "delete-domain");
  const oknoUsuniecia = await pocztaOknoPotwierdzenia(strona);
  wynik("domeny: usunięcie domeny pokazuje ostrzeżenie w oknie, bez pola do wpisywania nazwy", /Usunąć domenę\?/.test(oknoUsuniecia) && (await strona.locator(POCZTA_OKNO_POTWIERDZENIA + " input").count()) === 0 && /Czy da się cofnąć/i.test(oknoUsuniecia), oknoUsuniecia.slice(0, 250));
  wynik("domeny: samo otwarcie okna niczego nie usuwa", !((await licznik()).pocztaUsuniecia || []).length);
  await pocztaPotwierdzOkno(strona);
  await czekajNaTytul(strona, /^Poczta/);
  await pocztaCzekajNaPowiadomienie(strona, /Usunięto domenę przyklad\.pl/);
  wynik("domeny: po usunięciu wraca lista domen bez tej domeny", await doczekaj(async () => !/przyklad\.pl/.test(await pocztaTabela(strona, "mail-domains").textContent())) && /karta=domeny/.test(await strona.evaluate(() => location.hash)));

  // działania zbiorcze: domena z kontami jest pominięta
  await pocztaZaznaczWiersz(strona, "mail-domains", "b");
  await pocztaZaznaczWiersz(strona, "mail-domains", "e");
  await strona.locator('[data-akcja="mail-bulk-delete-domains"]').click();
  const oknoZbiorcze = await pocztaOknoPotwierdzenia(strona);
  wynik("domeny: usunięcie zbiorcze to jedno okno, domena z kontami jest pominięta", /Usunąć domeny \(1\)\?/.test(oknoZbiorcze) && /pusta\.pl/.test(oknoZbiorcze) && /Pominięte\s*danaco-group\.pl \(ma jeszcze 3 konta\)/.test(oknoZbiorcze), oknoZbiorcze.slice(0, 300));
  await pocztaPotwierdzOkno(strona);
  await pocztaCzekajNaZamkniecie(strona);
  await pocztaCzekajNaPowiadomienie(strona, /Usunięto 1 domenę/);
  const usuniete = await pocztaWywolania("domena-usun");
  wynik("domeny: zbiorcze usunięcie wysyła tylko pustą domenę", usuniete.length === 2 && usuniete[1].cialo.id === "e", JSON.stringify(usuniete.map((w) => w.cialo)));

  // strona domeny z rekordami DNS
  await przejdz(strona, "#/poczta/domena/c");
  await pocztaTabela(strona, "mail-dns").waitFor({ timeout: 8000 });
  const dns = await profilWidokTekst(strona);
  wynik("domeny: strona domeny pokazuje MX, SPF, DKIM i DMARC do ustawienia u dostawcy", /10 mail\.danaco-group\.pl\./.test(dns) && /v=spf1 mx -all/.test(dns) && /_domainkey\.danaco-core\.pl/.test(dns) && /v=DMARC1/.test(dns), dns.replace(/\s+/g, " ").slice(0, 300));
  wynik("domeny: rekordy DNS mają filtr rodzaju z licznikami", (await strona.locator('[data-filter-list="mail-dns"] [data-filter^="rodzaj."]').count()) === 5);
  await strona.locator('[data-filter="rodzaj.spf"]').click();
  wynik("domeny: filtr rodzaju zostawia rekord SPF", (await pocztaWierszeTabeli(strona, "mail-dns").count()) === 1);
  wynik("domeny: domena z kontami nie ma aktywnego usuwania, powód w menu", (await (async () => { await strona.locator(BEZ_DATA.stronaAkcje + ' [data-akcja="more"]').click(); return strona.locator(BEZ_DATA.stronaAkcje + ' [data-akcja="delete-domain"]').getAttribute("aria-disabled"); })()) === "true");
  await strona.keyboard.press("Escape");
  await strona.locator('[data-table="mail-dns"] button', { hasText: "Kopiuj" }).first().click();
  await pocztaZrzut(strona, "domena-dns");
  wynik("domeny: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKontaPoczty(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await pocztaWejdz(strona, "#/poczta/konto/j");
  await czekajNaTytul(strona, /^support@danaco-core\.pl$/);
  const tekst = await profilWidokTekst(strona);
  wynik("konto poczty: rozmiar, limit i stan", /4,5 MiB/.test(tekst) && /z 5\sMiB/.test(tekst) && /Prawie pełne/.test(tekst), tekst.replace(/\s+/g, " ").slice(0, 200));
  wynik("konto poczty: Wstecz ze szkieletu i karty Ustawienia, Aliasy", (await strona.locator('[data-akcja="back"]').count()) === 1 && (await strona.locator("a[data-karta]").allInnerTexts()).map((t) => t.replace(/\s+/g, "")).join("|") === "Ustawienia|Aliasy0");
  await pocztaZrzut(strona, "konto-1366");

  // limit i hasło w jednym formularzu
  wynik("konto poczty: limit w formularzu to bieżąca wartość w MiB", (await pocztaPole(strona, "mail-settings-j", "limit").locator("input").inputValue()) === "5");
  await pocztaWypelnijPole(strona, "mail-settings", "limit", "abc");
  await pocztaZastosujFormularz(strona, "mail-settings");
  wynik("konto poczty: limit niebędący liczbą jest odrzucony przy polu, bez okna", /Podaj liczbę/.test(await pocztaPole(strona, "mail-settings", "limit").innerText()) && (await strona.locator(POCZTA_OKNO_POTWIERDZENIA).count()) === 0);
  await pocztaWypelnijPole(strona, "mail-settings", "limit", "10");
  wynik("konto poczty: licznik zmian i przywracanie wartości", /1 zmiana/.test(await strona.locator("[data-form-actions] [data-zmiany]").innerText()));
  await pocztaZastosujFormularz(strona, "mail-settings");
  let okno = await pocztaOknoPotwierdzenia(strona);
  wynik("konto poczty: zmiana limitu pokazuje podgląd „było → będzie”", /Zapisać ustawienia konta\?/.test(okno) && /Limit \(MiB\)\s*było: 5\s*→\s*będzie: 10/.test(okno), okno.slice(0, 300));
  await pocztaPotwierdzOkno(strona);
  await pocztaCzekajNaZamkniecie(strona);
  await pocztaCzekajNaPowiadomienie(strona, /Ustawienia konta zapisane/);
  wynik("konto poczty: zmiana limitu", (await pocztaWywolania("konto-limit")).pop().cialo.limit_b === 10485760);
  await pocztaWypelnijPole(strona, "mail-settings", "limit", "");
  await pocztaZastosujFormularz(strona, "mail-settings");
  await pocztaOknoPotwierdzenia(strona);
  await pocztaPotwierdzOkno(strona);
  await pocztaCzekajNaZamkniecie(strona);
  wynik("konto poczty: zdjęcie limitu (puste pole)", (await pocztaWywolania("konto-limit")).pop().cialo.limit_b === null && await doczekaj(async () => !/ z 10\sMiB/.test(await profilWidokTekst(strona))));
  await pocztaWypelnijPole(strona, "mail-settings", "password", "krótkie");
  await pocztaZastosujFormularz(strona, "mail-settings");
  wynik("konto poczty: za krótkie hasło jest odrzucone na stronie", /od 12 do 128/.test(await pocztaPole(strona, "mail-settings", "password").innerText()) && (await strona.locator(POCZTA_OKNO_POTWIERDZENIA).count()) === 0);
  await pocztaWypelnijPole(strona, "mail-settings", "password", "Wlasne-Haslo-12345");
  await pocztaZastosujFormularz(strona, "mail-settings");
  okno = await pocztaOknoPotwierdzenia(strona);
  wynik("konto poczty: podgląd zmiany hasła ukrywa hasło", /Nowe hasło/.test(okno) && !/Wlasne-Haslo-12345/.test(okno) && /Dotychczasowe hasło przestaje działać/.test(okno), okno.slice(0, 300));
  await pocztaPotwierdzOkno(strona);
  await strona.locator('[data-section="mail-password"]').waitFor({ timeout: 8000 });
  wynik("konto poczty: wpisane hasło nie jest pokazywane z powrotem", /Hasło, które wpisałeś/.test(await profilWidokTekst(strona)) && !(await strona.content()).includes("Wlasne-Haslo-12345") && (await pocztaPole(strona, "mail-settings", "password").locator("input").inputValue()) === "");
  await strona.locator('[data-akcja="mail-password-done"]').click();
  await pocztaMenuStrony(strona, "generate-password");
  okno = await pocztaOknoPotwierdzenia(strona);
  wynik("konto poczty: generowanie hasła przez okno z ryzykiem", /Wygenerować nowe hasło\?/.test(okno) && /Dotychczasowe hasło przestaje działać/.test(okno));
  await pocztaPotwierdzOkno(strona);
  await strona.locator('[data-mail-password="value"]').waitFor({ timeout: 8000 });
  wynik("konto poczty: wygenerowane hasło pojawia się raz do skopiowania", /^NoweProbneHaslo/.test(await strona.locator('[data-mail-password="value"]').inputValue()));
  await strona.locator('[data-akcja="mail-password-done"]').click();

  // aliasy
  await strona.locator('a[data-karta="aliasy"]').click();
  await pocztaTabela(strona, "mail-aliases").waitFor({ timeout: 5000 });
  wynik("konto poczty: karta Aliasy w adresie, pusta lista ma komunikat", /karta=aliasy/.test(await strona.evaluate(() => location.hash)) && /To konto nie ma aliasów/.test(await pocztaTabela(strona, "mail-aliases").innerText()));
  await pocztaWypelnijPole(strona, "mail-alias", "name", "biuro");
  await pocztaWypelnijPole(strona, "mail-alias", "domain", "b");
  await pocztaZastosujFormularz(strona, "mail-alias");
  await pocztaOknoPotwierdzenia(strona);
  await pocztaPotwierdzOkno(strona);
  await pocztaCzekajNaZamkniecie(strona);
  await pocztaCzekajNaPowiadomienie(strona, /Alias dodany/);
  wynik("konto poczty: alias dodany i widoczny na liście", await doczekaj(async () => /biuro@danaco-group\.pl/.test(await pocztaTabela(strona, "mail-aliases").innerText())));
  // Po zapisie lista domen wraca do domeny konta (wartości formularza odświeżają się z danych), więc domenę wybieramy znów.
  await pocztaWypelnijPole(strona, "mail-alias", "name", "biuro");
  await pocztaWypelnijPole(strona, "mail-alias", "domain", "b");
  await pocztaZastosujFormularz(strona, "mail-alias");
  await pocztaOknoPotwierdzenia(strona);
  await pocztaPotwierdzOkno(strona);
  await strona.locator(POCZTA_OKNO_POTWIERDZENIA + ' [data-confirm="error"]').waitFor({ timeout: 8000 });
  wynik("konto poczty: zajęty alias jest zgłoszony w oknie", /jest już zajęty/.test(await strona.locator(POCZTA_OKNO_POTWIERDZENIA + ' [data-confirm="error"]').innerText()));
  await pocztaAnulujOkno(strona);
  // Wpisana, niezapisana nazwa aliasu chroni przed opuszczeniem strony (okno „Opuścić stronę bez zapisu?”), więc pole czyścimy.
  await pocztaWypelnijPole(strona, "mail-alias", "name", "");
  await pocztaWypelnijPole(strona, "mail-alias", "domain", "c");
  await pocztaMenuWiersza(strona, "mail-aliases", "biuro@danaco-group.pl", "delete");
  okno = await pocztaOknoPotwierdzenia(strona);
  wynik("konto poczty: usunięcie aliasu wymaga potwierdzenia w oknie", /Usunąć alias\?/.test(okno) && /biuro@danaco-group\.pl/.test(okno));
  await pocztaPotwierdzOkno(strona);
  await pocztaCzekajNaPowiadomienie(strona, /Usunięto alias biuro@danaco-group\.pl/);
  wynik("konto poczty: alias znika po usunięciu", await doczekaj(async () => /To konto nie ma aliasów/.test(await pocztaTabela(strona, "mail-aliases").innerText())) && (await pocztaWywolania("alias-usun")).length === 1);

  // wyłączenie i włączenie
  await strona.locator('a[data-karta="ustawienia"]').click();
  await strona.locator('[data-akcja="mail-toggle-account"]').click();
  okno = await pocztaOknoPotwierdzenia(strona);
  wynik("konto poczty: wyłączenie przez okno z opisem skutku", /Wyłączyć konto\?/.test(okno) && /poczta nadal dochodzi/.test(okno));
  await pocztaPotwierdzOkno(strona);
  await pocztaCzekajNaPowiadomienie(strona, /Wyłączono konto/);
  wynik("konto poczty: wyłączenie zmienia stan i przycisk", await doczekaj(async () => /Wyłączone/.test(await profilWidokTekst(strona)) && (await strona.locator('[data-akcja="mail-toggle-account"]').textContent()) === "Włącz konto…"));
  await strona.locator('[data-akcja="mail-toggle-account"]').click();
  await pocztaOknoPotwierdzenia(strona);
  await pocztaPotwierdzOkno(strona);
  await pocztaCzekajNaPowiadomienie(strona, /Włączono konto/);

  // usunięcie przez okno potwierdzenia
  await pocztaMenuStrony(strona, "delete-account");
  okno = await pocztaOknoPotwierdzenia(strona);
  wynik("konto poczty: usunięcie pokazuje ryzyko, brak cofnięcia i aktywny przycisk, bez pola do wpisywania adresu", /Usunąć konto\?/.test(okno) && /Konta i jego wiadomości nie da się odzyskać/.test(okno) && (await strona.locator(POCZTA_OKNO_POTWIERDZENIA + " input").count()) === 0);
  wynik("konto poczty: samo otwarcie potwierdzenia niczego nie usuwa", !((await licznik()).pocztaUsuniecia || []).length);
  await pocztaAnulujOkno(strona);
  wynik("konto poczty: anulowanie zamyka okno bez usuwania", !((await licznik()).pocztaUsuniecia || []).length);
  await pocztaMenuStrony(strona, "delete-account");
  await pocztaOknoPotwierdzenia(strona);
  await pocztaPotwierdzOkno(strona);
  await czekajNaTytul(strona, /^Poczta$/).catch(async (blad) => {
    console.log("PO USUNIĘCIU KONTA: " + (await strona.evaluate(() => location.hash)) + " okno: " + (await strona.locator("#okno-potwierdzenia").innerText()).replace(/\s+/g, " ").slice(0, 300) + " widok: " + (await profilWidokTekst(strona)).slice(0, 300));
    throw blad;
  });
  await pocztaCzekajNaPowiadomienie(strona, /Usunięto konto support@danaco-core\.pl/);
  wynik("konto poczty: po usunięciu wraca przegląd bez tego konta", await doczekaj(async () => (await strona.locator(`[data-table="mail-accounts"] ${POCZTA_WIERSZ("j")}`).count()) === 0 && (await pocztaWierszeTabeli(strona, "mail-accounts").count()) === 3));

  // konto administracyjne ma ostrzeżenie i te same zmiany
  await przejdz(strona, "#/poczta/konto/a");
  await czekajNaTytul(strona, /^admin@danaco-group\.pl$/);
  wynik("konto poczty: konto administracyjne ma ostrzeżenie o skutku i te same przyciski zmian", /konto administracyjne/i.test(await profilWidokTekst(strona)) && /odetnie diagnostykę/.test(await profilWidokTekst(strona)) && (await strona.locator('[data-akcja="mail-toggle-account"]').count()) === 1);
  await przejdz(strona, "#/poczta/konto/nie-ma");
  await pocztaCzekajNaTekst(strona, /Nie ma takiego konta/);
  wynik("konto poczty: nieznane konto ma komunikat", true);
  wynik("konto poczty: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszSkrzynkiPoczty(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await kontekst.grantPermissions(["clipboard-read", "clipboard-write"]);
  await pocztaWejdz(strona, "#/poczta/skrzynka/j");
  await pocztaTabela(strona, "mail-messages").waitFor({ timeout: 8000 });
  const foldery = (await strona.locator("a[data-karta]").allInnerTexts()).map((t) => t.replace(/\s+/g, " ").trim());
  wynik("skrzynka: foldery jako karty z licznikiem nieprzeczytanych", foldery.length === 4 && /^Odebrane\s*1$/.test(foldery[0]) && /Faktury/.test(foldery[1]) && /Wysłane/.test(foldery[2]) && /Archiwum/.test(foldery[3]), JSON.stringify(foldery));
  wynik("skrzynka: otwiera się folder Odebrane, a nieprzeczytana wiadomość jest wyróżniona", (await strona.locator(BEZ_DATA.pocztaNieprzeczytana).count()) === 1 && /Odebrane/.test(await strona.locator('a[data-karta][aria-current="page"]').innerText()));
  wynik("skrzynka: Wstecz ze szkieletu i podtytuł „tylko do odczytu”", (await strona.locator('[data-akcja="back"]').count()) === 1 && /Tylko do odczytu/.test(await strona.locator("#widok " + BEZ_DATA.stronaNaglowek).innerText()));
  wynik("skrzynka: temat z kodem HTML jest tylko tekstem", (await strona.locator('[data-table="mail-messages"] tbody button').first().innerText()).includes("<b>pilne</b>") && (await strona.locator('[data-table="mail-messages"] tbody b').count()) === 0);
  await pocztaZrzut(strona, "skrzynka-lista");
  await strona.locator('[data-filter="stan.nieprzeczytane"]').click();
  wynik("skrzynka: filtr „Nieprzeczytane” zostawia jedną wiadomość", (await pocztaWierszeTabeli(strona, "mail-messages").count()) === 1);
  await strona.locator('[data-filter-list="mail-messages"] [role="search"] [data-akcja="list-clear"]').click();

  // wiadomość w panelu szczegółów
  await strona.locator('[data-table="mail-messages"] tbody button', { hasText: "Zapytanie ofertowe" }).click();
  await strona.locator('[data-detail-panel="mail-message"] ' + BEZ_DATA.pocztaRamka).waitFor({ timeout: 8000 });
  wynik("skrzynka: wiadomość otwiera się w panelu obok listy, adres ma ?panel=", /panel=m1/.test(await strona.evaluate(() => location.hash)) && (await strona.locator('[data-detail-panel="mail-message"] ' + BEZ_DATA.panelTytul).innerText()).includes("Zapytanie ofertowe"));
  const ramka = strona.locator(BEZ_DATA.pocztaRamka);
  wynik("skrzynka: treść HTML jest w sandboxie bez skryptów", (await ramka.getAttribute("sandbox")) === "allow-popups allow-popups-to-escape-sandbox" && !/allow-scripts|allow-same-origin/.test(await ramka.getAttribute("sandbox")));
  const wnetrze = await (await ramka.elementHandle()).contentFrame();
  await wnetrze.locator("#tresc-html").waitFor({ timeout: 5000 });
  wynik("skrzynka: skrypt z wiadomości nie wykonał się, a obrazu z internetu nie pobrano", (await wnetrze.evaluate(() => window.hacked === undefined)) && (await strona.evaluate(() => window.xss === undefined && window.hacked === undefined)));
  wynik("skrzynka: nadawca z kodem HTML jest tylko tekstem", /Jan <img src=x onerror=window\.xss=1>/.test(await strona.locator("[data-detail-panel]").innerText()) && (await strona.locator("[data-detail-panel] [data-fact] img").count()) === 0);
  await pocztaZrzut(strona, "skrzynka-panel");
  await strona.locator('[data-akcja="mail-message-mode"]').click();
  wynik("skrzynka: widok tekstowy zamiast ramki", /Treść wiadomości w wersji tekstowej/.test(await strona.locator(BEZ_DATA.pocztaTekst).innerText()) && (await strona.locator(BEZ_DATA.pocztaRamka).count()) === 0);
  const pobranie = strona.waitForEvent("download", { timeout: 8000 });
  await strona.locator('[data-detail-panel] [data-akcja="mail-attachment-0"]').click();
  const plikZalacznika = await pobranie;
  wynik("skrzynka: załącznik z panelu jest pobierany jako plik z prawdziwą nazwą", plikZalacznika.suggestedFilename() === "oferta.pdf" && (await licznik()).zalacznik.blob === "blob1");
  await strona.keyboard.press("Escape");
  wynik("skrzynka: Esc zamyka panel, a fokus wraca na temat", (await strona.locator("[data-detail-panel]").count()) === 0 && !/panel=/.test(await strona.evaluate(() => location.hash)) && await strona.evaluate(() => document.activeElement && document.activeElement.getAttribute("data-panel-opener") === "m1"));

  // wiadomość jako osobna strona
  await strona.locator('[data-table="mail-messages"] tbody button', { hasText: "Zapytanie ofertowe" }).click();
  await strona.locator('[data-detail-panel="mail-message"] [data-akcja="panel-page"]').click();
  // Tryb „jako tekst” wybrany w panelu jest pamiętany dla tej wiadomości, więc strona może ją pokazać jako tekst.
  await strona.locator('[data-section^="mail-wiadomosc-"] ' + BEZ_DATA.pocztaTresc).waitFor({ timeout: 8000 }).catch(async (blad) => {
    console.log("STRONA WIADOMOŚCI: " + (await strona.evaluate(() => location.hash)) + " " + (await profilWidokTekst(strona)).slice(0, 500));
    throw blad;
  });
  await strona.locator('[data-akcja="mail-message-mode"]').click();
  await strona.locator('[data-section^="mail-wiadomosc-"] ' + BEZ_DATA.pocztaRamka).waitFor({ timeout: 8000 });
  wynik("skrzynka: „Otwórz jako stronę” pokazuje pełną wiadomość pod adresem folderu i wiadomości", /#\/poczta\/skrzynka\/j\/i1\/m1$/.test(await strona.evaluate(() => location.hash)) && /Zapytanie ofertowe/.test(await strona.locator('[data-section^="mail-wiadomosc-"] ' + BEZ_DATA.sekcjaTytul).innerText()));
  wynik("skrzynka: załączniki na stronie wiadomości", (await strona.locator(BEZ_DATA.pocztaZalaczniki + " li").count()) === 1);
  await pocztaZrzut(strona, "skrzynka-wiadomosc");
  await strona.locator('[data-akcja="back"]').click();
  await pocztaTabela(strona, "mail-messages").waitFor({ timeout: 8000 });
  wynik("skrzynka: Wstecz wraca do listy folderu", /#\/poczta\/skrzynka\/j/.test(await strona.evaluate(() => location.hash)));
  await strona.locator('[data-table="mail-messages"] tbody button', { hasText: "Zwykły tekst" }).click();
  await strona.locator("[data-detail-panel] " + BEZ_DATA.pocztaTekst).waitFor({ timeout: 8000 });
  wynik("skrzynka: wiadomość tylko tekstowa pokazuje zawartość bez przełącznika", /Sam tekst\nbez formatowania/.test(await strona.locator(BEZ_DATA.pocztaTekst).innerText()) && (await strona.locator('[data-akcja="mail-message-mode"]').count()) === 0);
  await strona.keyboard.press("Escape");

  // duży folder: strony, szukanie w usłudze
  await strona.locator('a[data-karta]', { hasText: "Archiwum" }).click();
  await strona.locator('[data-table="mail-messages"] tbody tr[data-row]').first().waitFor({ timeout: 8000 });
  await pocztaCzekajNaTekst(strona, /Wiadomości 1–50 z 120/);
  wynik("skrzynka: pierwsza strona folderu ma 50 z 120 wiadomości", await doczekaj(async () => (await pocztaWierszeTabeli(strona, "mail-messages").count()) === 50), String(await pocztaWierszeTabeli(strona, "mail-messages").count()));
  await strona.locator('[data-akcja="mail-older"]').click();
  await pocztaCzekajNaTekst(strona, /Wiadomości 51–100 z 120/);
  wynik("skrzynka: starsze wiadomości na kolejnej stronie", await doczekaj(async () => /Archiwalna 51/.test(await profilWidokTekst(strona))));
  await strona.locator('[data-filter-list="mail-messages"] [data-akcja="list-search"]').fill("Archiwalna 7");
  await pocztaCzekajNaTekst(strona, /Wiadomości 1–11 z 11/);
  wynik("skrzynka: szukanie w folderze idzie do usługi i wraca na pierwszą stronę wyników (?q=)", /q=Archiwalna/.test(await strona.evaluate(() => location.hash)));
  wynik("skrzynka: ułożenie bez poziomego przewijania", await pocztaBezPoziomegoPrzewijania(strona));
  // Przeglądarka zgłasza w konsoli zablokowany skrypt i obraz z treści wiadomości: to oczekiwany skutek sandboxu.
  const nieoczekiwane = bledy.filter((b) => !/Blocked script execution|violates the following Content Security Policy|Refused to|Failed to execute 'postMessage'/.test(b));
  wynik("skrzynka: brak błędów skryptu poza zablokowanymi elementami wiadomości", nieoczekiwane.length === 0 && bledy.length >= 1, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszPrzekazywaniaPoczty(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await pocztaWejdz(strona, "#/poczta?karta=przekazywanie");
  await pocztaTabela(strona, "mail-rules").waitFor({ timeout: 8000 });
  const tekst = await profilWidokTekst(strona);
  wynik("przekazywanie: strefa Cloudflare z regułą i adresami docelowymi", /e-kancelaria\.app/.test(tekst) && /kontakt@e-kancelaria\.app/.test(tekst) && /wlasciciel@example\.pl/.test(tekst) && /Czeka na potwierdzenie/.test(tekst), tekst.replace(/\s+/g, " ").slice(-500));
  wynik("przekazywanie: strefy ze stanem przekazywania i pozostałą pocztą", /Przekazywanie włączone/.test(await pocztaTabela(strona, "mail-zones").textContent()));
  await pocztaZrzut(strona, "przekazywanie-1366");
  await strona.locator(BEZ_DATA.stronaAkcje + ' [data-akcja="add-rule"]').click();
  await strona.locator('[data-form^="mail-new-rule"]').waitFor({ timeout: 5000 });
  wynik("przekazywanie: do wyboru są tylko potwierdzone adresy", (await strona.locator('[data-form^="mail-new-rule"] input[role="switch"]').count()) === 1);
  await pocztaWypelnijPole(strona, "mail-new-rule", "local", "biuro");
  await pocztaZastosujFormularz(strona, "mail-new-rule");
  wynik("przekazywanie: reguła bez adresu docelowego jest odrzucona na stronie", /Zaznacz co najmniej jeden adres docelowy/.test(await strona.locator('[data-form^="mail-new-rule"]').innerText()) && (await strona.locator(POCZTA_OKNO_POTWIERDZENIA).count()) === 0);
  await strona.locator('[data-form^="mail-new-rule"] input[role="switch"]').check();
  await pocztaZastosujFormularz(strona, "mail-new-rule");
  let okno = await pocztaOknoPotwierdzenia(strona);
  wynik("przekazywanie: zapis reguły pokazuje podgląd i potwierdzenie", /Dodać regułę\?/.test(okno) && /biuro@e-kancelaria\.app/.test(okno), okno.slice(0, 250));
  await pocztaPotwierdzOkno(strona);
  await pocztaCzekajNaZamkniecie(strona);
  await pocztaCzekajNaPowiadomienie(strona, /Reguła przekazywania dodana/);
  wynik("przekazywanie: nowa reguła trafia do usługi i na listę", (await doczekaj(async () => /biuro@e-kancelaria\.app/.test(await pocztaTabela(strona, "mail-rules").textContent()))) && (await pocztaWywolania("cloudflare/regula-dodaj")).pop().cialo.cele[0] === "wlasciciel@example.pl");
  await pocztaMenuWiersza(strona, "mail-rules", "c".repeat(32), "delete");
  okno = await pocztaOknoPotwierdzenia(strona);
  wynik("przekazywanie: usunięcie reguły wymaga potwierdzenia w oknie", /Usunąć regułę\?/.test(okno) && /kontakt@e-kancelaria\.app/.test(okno) && /Dokąd/.test(okno));
  await pocztaPotwierdzOkno(strona);
  await pocztaCzekajNaPowiadomienie(strona, /Usunięto regułę/);
  // Komunikat pojawia się przed ponownym wczytaniem reguł Cloudflare.
  wynik("przekazywanie: reguła znika po usunięciu", await doczekaj(async () => !/kontakt@e-kancelaria\.app/.test(await pocztaTabela(strona, "mail-rules").textContent())));
  await pocztaMenuStrony(strona, "add-address");
  await strona.locator('[data-form^="mail-new-address"]').waitFor({ timeout: 5000 });
  await pocztaWypelnijPole(strona, "mail-new-address", "email", "to-nie-adres");
  await pocztaZastosujFormularz(strona, "mail-new-address");
  wynik("przekazywanie: niepoprawny adres e-mail jest odrzucony przy polu", /poprawny adres e-mail/.test(await pocztaPole(strona, "mail-new-address", "email").innerText()));
  await pocztaWypelnijPole(strona, "mail-new-address", "email", "nowy@example.pl");
  await pocztaZastosujFormularz(strona, "mail-new-address");
  await pocztaOknoPotwierdzenia(strona);
  await pocztaPotwierdzOkno(strona);
  await pocztaCzekajNaZamkniecie(strona);
  await pocztaCzekajNaPowiadomienie(strona, /link potwierdzający/);
  wynik("przekazywanie: nowy adres docelowy czeka na potwierdzenie", await doczekaj(async () => /nowy@example\.pl/.test(await pocztaTabela(strona, "mail-targets").textContent())));

  // zbiorcze usunięcie adresów docelowych
  await strona.locator('[data-table="mail-targets"] [data-akcja="table-select-all"]').check();
  await strona.locator('[data-akcja="mail-bulk-delete-targets"]').click();
  okno = await pocztaOknoPotwierdzenia(strona);
  wynik("przekazywanie: usunięcie zbiorcze adresów to jedno okno z liczbą", /Usunąć adresy docelowe \(3\)\?/.test(okno), okno.slice(0, 200));
  await pocztaPotwierdzOkno(strona);
  await pocztaCzekajNaZamkniecie(strona);
  wynik("przekazywanie: wszystkie zaznaczone adresy usunięte po jednym wywołaniu na adres", await doczekaj(async () => (await pocztaWywolania("cloudflare/adres-usun")).length === 3));
  await stub("/_scenariusz", { poczta: "bez-tokenu" });
  await strona.locator('[data-akcja="refresh"]').click();
  await pocztaCzekajNaTekst(strona, /Brak tokenu Cloudflare do poczty/);
  wynik("przekazywanie: brak tokenu daje komunikat z miejscem wpisania", /cloudflare-poczta\.token/.test(await profilWidokTekst(strona)));
  await przejdz(strona, "#/poczta");
  wynik("przekazywanie: konta pocztowe nadal działają bez tokenu Cloudflare", (await pocztaTabela(strona, "mail-accounts").waitFor({ timeout: 8000 }), /support@danaco-core\.pl/.test(await profilWidokTekst(strona))));
  wynik("przekazywanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszBledowPoczty(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await stub("/_scenariusz", { poczta: "blad" });
  await pocztaWejdz(strona);
  await pocztaCzekajNaTekst(strona, /Serwer pocztowy nie odpowiada/);
  wynik("poczta w błędzie: komunikat z usługi i przycisk ponowienia", /Nie udało się pobrać listę domen i kont: Serwer pocztowy nie odpowiada/.test(await profilWidokTekst(strona)) && (await strona.locator('#widok [data-akcja="retry"]').count()) >= 1);
  await pocztaZrzut(strona, "blad");
  await stub("/_scenariusz", { poczta: null });
  await strona.locator('#widok [data-akcja="retry"]').first().click();
  await pocztaTabela(strona, "mail-accounts").waitFor({ timeout: 8000 });
  wynik("poczta w błędzie: ponowienie wczytuje dane", true);
  await stub("/_scenariusz", { poczta: "pusta-skrzynka" });
  await przejdz(strona, "#/poczta/skrzynka/k");
  await pocztaCzekajNaTekst(strona, /Brak folderów/);
  wynik("poczta w błędzie: skrzynka bez folderów ma stan pusty", true);
  await stub("/_scenariusz", { poczta: null });
  await przejdz(strona, "#/poczta/skrzynka/j/i1/nie-ma");
  await pocztaCzekajNaTekst(strona, /Nie ma takiej wiadomości/);
  wynik("poczta w błędzie: nieistniejąca wiadomość ma komunikat z usługi, Wstecz i ponowienie", (await strona.locator('[data-akcja="back"]').count()) === 1 && (await strona.locator('#widok [data-akcja="retry"]').count()) >= 1);
  await przejdz(strona, "#/poczta/nie/ma");
  wynik("poczta w błędzie: nieznana podstrona to „Nie ma takiej strony”", /Nie ma takiej strony/.test(await tytul(strona)));
  wynik("poczta w błędzie: brak błędów skryptu", bledy.length === 0 || bledy.every((b) => /Failed to load resource|status of 5\d\d/.test(b)), JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszPocztyWTelefonieIDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  const trasy = ["#/poczta", "#/poczta?karta=domeny", "#/poczta?karta=przekazywanie", "#/poczta/konto/j", "#/poczta/konto/j?karta=aliasy", "#/poczta/konto/a", "#/poczta/domena/c", "#/poczta/skrzynka/j", "#/poczta/skrzynka/j/i1?panel=m1", "#/poczta/skrzynka/j/i1/m1"];
  for (const [schemat, szerokosc] of [["light", 400], ["light", 1366], ["dark", 1366]]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, { schemat, szerokosc });
    await pocztaWejdz(strona);
    const wszystkie = [];
    const poziome = [];
    for (const trasa of trasy) {
      await przejdz(strona, trasa);
      await strona.waitForTimeout(500);
      await strona.waitForFunction(() => !document.querySelector('#widok [data-stan-zasobu="loading"]'), null, { timeout: 8000 }).catch(() => {});
      if (!(await pocztaBezPoziomegoPrzewijania(strona))) poziome.push(trasa);
      if (axe !== null) {
        await strona.evaluate(axe);
        const naruszenia = await strona.evaluate(async () => {
          const w = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } });
          return w.violations.map((v) => `${v.id} (${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")})`);
        });
        for (const n of naruszenia) wszystkie.push(trasa + " " + n);
      }
    }
    const opis = `${schemat === "dark" ? "system ciemny" : "system jasny"}, ${szerokosc} px`;
    wynik(`poczta (${opis}): strony bez poziomego przewijania`, poziome.length === 0, poziome.join(", "));
    if (szerokosc === 400) {
      await przejdz(strona, "#/poczta");
      await pocztaTabela(strona, "mail-accounts").waitFor({ timeout: 8000 });
      const karta = await strona.evaluate(() => { const tr = document.querySelector('[data-table="mail-accounts"] tbody tr[data-row]'); const td = tr.querySelector("td[data-etykieta]"); return { komorka: getComputedStyle(td).display, tabela: getComputedStyle(tr.closest("table")).display, adres: td.scrollWidth <= td.clientWidth + 1 }; });
      wynik("poczta (telefon): tabela kont jest kartami z pełnym adresem, bez ucinania", karta.tabela === "block" && karta.adres, JSON.stringify(karta));
      // Akcja główna („Skrzynka”) jest w menu „⋯” (poniżej 1600 px), więc czytamy też tekst pozycji menu (textContent obejmuje listę ukrytą).
      const stanKarty = await strona.locator('[data-table="mail-accounts"] tbody tr[data-row]').first().evaluate((el) => el.textContent.replace(/\s+/g, " "));
      wynik("poczta (telefon): karta konta ma opisane pola i działanie", /Administrator/i.test(stanKarty) && /Skrzynka/i.test(stanKarty), stanKarty.replace(/\s+/g, " "));
      const cele = await strona.evaluate(() => Array.from(document.querySelectorAll('[data-table="mail-accounts"] tbody tr[data-row] [data-akcja="table-action"], [data-table="mail-accounts"] tbody tr[data-row] [data-akcja="more"]')).filter((el) => el.offsetParent !== null).map((el) => Math.round(Math.min(el.getBoundingClientRect().height, el.getBoundingClientRect().width))));
      wynik("poczta (telefon): przyciski działań w karcie konta mają co najmniej 24 px (cel dotyku)", cele.length > 0 && cele.every((wymiar) => wymiar >= 24), JSON.stringify(cele));
      await pocztaZrzut(strona, "konta-400");
      await przejdz(strona, "#/poczta?karta=domeny");
      await pocztaZrzut(strona, "domeny-400");
      await przejdz(strona, "#/poczta/skrzynka/j/i1?panel=m1");
      await strona.locator("[data-detail-panel]").waitFor({ timeout: 8000 });
      await pocztaZrzut(strona, "skrzynka-panel-400");
    }
    if (axe !== null) wynik(`poczta (${opis}): ${trasy.length} stron bez naruszeń axe-core`, wszystkie.length === 0, wszystkie.slice(0, 6).join("; "));
    const nieoczekiwane = bledy.filter((b) => !/Blocked script execution|violates the following Content Security Policy|Refused to|Failed to execute 'postMessage'/.test(b));
    wynik(`poczta (${opis}): brak błędów skryptu poza zablokowanymi elementami wiadomości`, nieoczekiwane.length === 0, JSON.stringify(nieoczekiwane));
    await kontekst.close();
  }
}

/* ---------- Strony i usługi firmy ---------- */

async function scenariuszStron(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  const kafelek = (await strona.locator(BEZ_DATA.kafelekStron).innerText()).replace(/\s+/g, " ");
  wynik("strony: kafelek na pulpicie mówi, co nie działa", /Strony i usługi/.test(kafelek) && /1 nie działa/.test(kafelek) && /e-kancelaria\.app/.test(kafelek), kafelek);
  const pozycja = strona.locator("a[data-temat]", { hasText: /^Witryny/ });
  wynik("strony: zakładka „Witryny” w nawigacji ma znacznik z liczbą niedziałających", /1/.test(await pozycja.innerText()), await pozycja.innerText());
  const alarm = strona.locator('[data-section="uwaga-pulpit"] tr[data-row]', { hasText: "e-kancelaria.app" }).first();
  wynik("strony: alarm o stronie jest w „Co wymaga uwagi” z linkiem do szczegółów", (await alarm.locator('a[href^="#/strony/"]').count()) === 1, await alarm.innerText());
  await pozycja.click();
  await czekajNaTytul(strona, /^Strony i usługi$/);
  const tabela = strona.locator('[data-table="strony"]');
  const wiersze = tabela.locator("tbody tr[data-row]");
  const hash = async () => decodeURIComponent(await strona.evaluate(() => location.hash));
  await tabela.locator("tbody tr[data-row]").first().waitFor({ timeout: 10000 });
  const tekstyWierszy = (await wiersze.allInnerTexts()).map((t) => t.replace(/\s+/g, " "));
  wynik("strony: wszystkie pozycje są w jednej tabeli z licznikiem „13 z 13”", tekstyWierszy.length === 13 && (await strona.locator('[data-filter-list="strony"] [data-licznik]').getAttribute("data-licznik")) === "13/13", String(tekstyWierszy.length));
  const pierwszy = tekstyWierszy[0];
  wynik("strony: niedziałająca strona jest pierwsza i opisana prostym językiem", /e-kancelaria\.app/.test(pierwszy) && /Nie działa/.test(pierwszy), pierwszy);
  wynik("strony: pozycje testowe są na końcu listy", /naharnowicz\.com\.pl/.test(tekstyWierszy[tekstyWierszy.length - 2]) && /test\.danaco-nexus\.pl/.test(tekstyWierszy[tekstyWierszy.length - 1]), tekstyWierszy.slice(-2).join(" | "));
  wynik("strony: certyfikat bliski wygaśnięcia i domena bez witryny są widoczne w tabeli", tekstyWierszy.some((t) => /danaco-lex\.pl.*Wymaga uwagi.*9 dni/.test(t)) && tekstyWierszy.some((t) => /danaco-core\.pl.*Nie odpowiada/.test(t)), tekstyWierszy.join(" | "));
  wynik("strony: tabela pokazuje dostępność z 24 godzin i 7 dni (30 dni jest w szczegółach wiersza)", /98,3%/.test(pierwszy) && /99,7%/.test(pierwszy), pierwszy);
  await strona.locator('[data-filter="grupa.testowe"]').click();
  wynik("strony: filtr grupy „Testowe i zaparkowane” zostawia dwie pozycje i zapisuje się w adresie", (await wiersze.count()) === 2 && /f=grupa\.testowe/.test(await hash()), await hash());
  await strona.click("#przycisk-odswiez");
  await strona.waitForTimeout(300);
  wynik("strony: filtr zostaje po odświeżeniu stanu", (await wiersze.count()) === 2);
  await strona.locator('[data-akcja="list-clear"]').first().click();
  await strona.locator('[data-akcja="list-search"]').fill("danaco-lex");
  wynik("strony: szukanie po nazwie zostawia jedną pozycję i wpisuje ?q= do adresu", (await wiersze.count()) === 1 && /q=danaco-lex/.test(await hash()), await hash());
  await strona.locator('[data-akcja="list-clear"]').first().click();
  wynik("strony: „Wyczyść” przywraca wszystkie pozycje", (await wiersze.count()) === 13 && !/q=|f=/.test(await hash()));
  await tabela.locator('[data-akcja="table-sort"][data-kolumna="name"]').click();
  wynik("strony: sortowanie po nazwie zapisuje się w adresie", /sort=name/.test(await hash()) && /danaco-core\.pl/.test((await wiersze.first().innerText()).replace(/\s+/g, " ")), await hash());
  await tabela.locator('[data-akcja="table-sort"][data-kolumna="name"]').click();
  await tabela.locator('[data-akcja="table-sort"][data-kolumna="name"]').click();
  const wierszLex = tabela.locator('tr[data-row="https:danaco-lex.pl"]');
  await wierszLex.locator('[data-akcja="table-toggle"]').click();
  await tabela.locator("tr[data-detail]").waitFor({ timeout: 6000 });
  await strona.waitForFunction(() => { const d = document.querySelector("tr[data-detail]"); return d && !d.querySelector('[data-stan-zasobu="loading"]'); }, null, { timeout: 6000 });
  const rozwiniety = (await tabela.locator("tr[data-detail]").innerText()).replace(/\s+/g, " ");
  wynik("strony: wiersz rozwija szczegóły (oczekiwany stan, adres, certyfikat, przerwy) i jest w adresie jako ?row=", /Oczekiwany stan/.test(rozwiniety) && /Certyfikat/.test(rozwiniety) && /Przerw/.test(rozwiniety) && /row=https:danaco-lex\.pl/.test(await hash()), rozwiniety.slice(0, 300));
  await wierszLex.locator('[data-akcja="table-toggle"]').click();
  wynik("strony: ponowne kliknięcie zwija wiersz", (await tabela.locator("tr[data-detail]").count()) === 0);
  await dtKlikAkcje(tabela.locator('tr[data-row="https:e-kancelaria.app"] [data-akcja="table-action"]'));
  const panel = strona.locator('[data-detail-panel="strony"]');
  await panel.waitFor({ timeout: 4000 });
  const tekstPanelu = (await panel.innerText()).replace(/\s+/g, " ");
  wynik("strony: „Szczegóły” otwiera panel obok listy z faktami i adresem ?panel=", /e-kancelaria\.app/.test(tekstPanelu) && /Serwer odmówił połączenia/.test(tekstPanelu) && /98,3%/.test(tekstPanelu) && /panel=https:e-kancelaria\.app/.test(await hash()), tekstPanelu.slice(0, 300));
  wynik("strony: w panelu jest „Sprawdź teraz” i „Otwórz jako stronę”", (await panel.locator('[data-akcja="check-now"]').count()) === 1 && (await panel.locator('[data-akcja="panel-page"]').count()) === 1);
  await strona.keyboard.press("Escape");
  wynik("strony: Esc zamyka panel", (await strona.locator("[data-detail-panel]").count()) === 0 && !/panel=/.test(await hash()));
  await dtKlikAkcje(tabela.locator('tr[data-row="https:e-kancelaria.app"] [data-akcja="table-action"]'));
  await panel.waitFor({ timeout: 4000 });
  await panel.locator('[data-akcja="panel-page"]').click();
  await czekajNaTytul(strona, /^e-kancelaria\.app$/);
  await stronyCzekajNaSzczegoly(strona);
  const szczegoly = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("strony: szczegóły pokazują stan, dostępność, powód i trwającą przerwę", /Nie działa/.test(szczegoly) && /98,3%/.test(szczegoly) && /Serwer odmówił połączenia/.test(szczegoly) && /Trwa/.test(szczegoly), szczegoly.slice(0, 400));
  wynik("strony: wykres czasu odpowiedzi to SVG z oznaczeniem sprawdzeń bez odpowiedzi", (await strona.locator("figure[data-klucz] svg polyline").count()) >= 1 && (await strona.locator("figure[data-klucz] svg " + BEZ_DATA.wykresAwaria).count()) >= 7);
  await strona.locator('[data-akcja="more"]').first().click();
  const otwarcie = kontekst.waitForEvent("page", { timeout: 6000 });
  await strona.locator('[data-akcja="open-site"]').click();
  const nowa = await otwarcie;
  wynik("strony: „Otwórz stronę” otwiera witrynę w nowej karcie bez przekazywania powiązania", /^https:\/\/e-kancelaria\.app\//.test(nowa.url()) || nowa.url() === "about:blank", nowa.url());
  await nowa.close();
  const okruszki = await strona.locator(BEZ_DATA.okruszki + " li").allInnerTexts();
  wynik("strony: okruszki prowadzą z pulpitu przez temat i listę", okruszki.length === 4 && /^witryny$/i.test(okruszki[1].trim()) && /^strony$/i.test(okruszki[2].trim()), okruszki.join(" / "));
  wynik("strony: szczegóły są pobierane osobną trasą, a nie ze stanu zbiorczego", (await licznik()).szczegoly >= 1);
  await stub("/_scenariusz", { szczegoly: "blad" });
  await przejdz(strona, "#/strony/" + encodeURIComponent("https:danaco-lex.pl"));
  await strona.waitForFunction(() => /Nie udało się pobrać wykresu i przerw/.test((document.querySelector("#widok") || {}).textContent || ""), null, { timeout: 6000 }).catch(() => null);
  const bezSzczegolow = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("strony: błąd pobrania szczegółów zastępuje wykres komunikatem z „Spróbuj ponownie”, a reszta widoku zostaje", /Nie udało się pobrać wykresu i przerw/.test(bezSzczegolow) && /Sprawdzenia/.test(bezSzczegolow) && (await strona.locator('[data-akcja="retry"]').count()) >= 1 && (await strona.locator("figure[data-klucz]").count()) === 0, bezSzczegolow.slice(600, 1500));
  await stub("/_scenariusz", { szczegoly: "ok" });
  await strona.goBack();
  await czekajNaTytul(strona, /^e-kancelaria\.app$/);
  await strona.goBack();
  await czekajNaTytul(strona, /^Strony i usługi$/);
  await przejdz(strona, "#/strony/" + encodeURIComponent("poczta:mail.danaco-nexus.pl:587"));
  await stronyCzekajNaSzczegoly(strona);
  const poczta = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("strony: szczegóły usługi pocztowej pokazują port, serwer i brak przerw", /Port 587/.test(poczta) && /danaco-nexus/.test(poczta) && /Nie było żadnej przerwy/.test(poczta), poczta.slice(0, 300));
  await przejdz(strona, "#/strony/" + encodeURIComponent("https:nie-ma.test"));
  wynik("strony: nieznana pozycja ma czytelny komunikat", /Nie ma takiej pozycji/.test(await tytul(strona)));
  await przejdz(strona, "#/");
  await strona.locator('[data-section="uwaga-pulpit"] a', { hasText: "Strona lub usługa" }).first().click();
  await czekajNaTytul(strona, /^e-kancelaria\.app$/);
  wynik("strony: link z alarmu prowadzi do szczegółów strony", true);
  wynik("strony: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszStronBezAwarii(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  const zdrowy = stanBazowy();
  for (const serwer of Object.values(zdrowy.serwery)) {
    for (const w of serwer.strony.wyniki) { w.stan = "ok"; w.potwierdzony = "ok"; w.powody = []; w.poziom_alarmu = null; w.nieudane_z_rzedu = 0; w.certyfikat_dni = 60; }
    serwer.alarmy = serwer.alarmy.filter((a) => a.obszar !== "strony");
  }
  await stub("/_stan", zdrowy);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Wszystko działa/.test((document.querySelector(BEZ_DATA.kafelekStron) || {}).textContent || ""), null, { timeout: 6000 });
  wynik("strony bez awarii: kafelek mówi, że wszystko działa", /Wszystko działa/.test(await strona.locator(BEZ_DATA.kafelekStron).innerText()));
  wynik("strony bez awarii: zakładka „Witryny” w nawigacji bez znacznika", (await strona.locator("a[data-temat]", { hasText: /^Witryny/ }).locator(BEZ_DATA.znacznikLiczby).count()) === 0);
  await przejdz(strona, "#/strony");
  wynik("strony bez awarii: nagłówek mówi, że wszystko działa", /Wszystkie strony i usługi firmy działają/.test(await strona.locator("#widok").innerText()));

  const bezSekcji = stanBazowy();
  for (const serwer of Object.values(bezSekcji.serwery)) delete serwer.strony;
  await stub("/_stan", bezSekcji);
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Brak danych/.test((document.querySelector("#widok") || {}).textContent || ""), null, { timeout: 6000 });
  const brak = await strona.locator("#widok").innerText();
  wynik("strony bez sekcji: widok mówi o braku danych, bez surowych wartości", /Brak danych o stronach i usługach/.test(brak) && !/undefined|NaN|\[object|\bnull\b/.test(brak), brak.slice(0, 200));
  await przejdz(strona, "#/");
  wynik("strony bez sekcji: kafelek na pulpicie nie twierdzi, że wszystko działa", !/Wszystko działa/.test(await strona.locator(BEZ_DATA.kafelekStron).innerText()));

  const nieaktualne = stanBazowy();
  nieaktualne.serwery["danaco-server"] = { serwer: "danaco-server", osiagalny: false, powod: "Brak połączenia z danaco-server.", ostatni_stan: nieaktualne.serwery["danaco-server"] };
  await stub("/_stan", nieaktualne);
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Brak łączności/.test(document.body.innerText), null, { timeout: 6000 });
  await przejdz(strona, "#/strony/" + encodeURIComponent("https:danaco-lex.pl"));
  wynik("strony, serwer sprawdzający nie odpowiada: wynik jest oznaczony jako nieaktualny", /nieaktualny/.test(await strona.locator("#widok").innerText()) || /nieaktualne/.test(await strona.locator("#widok").innerText()));
  wynik("strony, ostatnie scenariusze: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Odwiedziny ---------- */

const stubOstatniePytanie = async (fragment) => ((await licznik()).odwiedziny || []).filter((w) => w.includes(fragment)).pop() || "";
async function stubCzekajNaPytanie(strona, fragment) {
  const koniec = Date.now() + 8000;
  while (Date.now() < koniec) {
    if (((await licznik()).odwiedziny || []).some((w) => w.includes(fragment))) return;
    await strona.waitForTimeout(100);
  }
  throw new Error("Usługa nie dostała zapytania: " + fragment);
}

/* Grupy zestawień przeglądu Odwiedzin są domyślnie zwinięte (stan w adresie `?sekcje=`); test rozwija wskazane albo wszystkie. */
async function odwiedzinyOtworzGrupy(strona, ktore) {
  for (const id of ktore || ["zrodla", "odwiedzajacy", "bledy", "roboty"]) {
    const przycisk = strona.locator(`[data-section="odw-grupa-${id}"] [data-akcja="section-toggle"]`).first();
    if ((await przycisk.getAttribute("aria-expanded")) === "false") await przycisk.click();
    await strona.waitForFunction((i) => { const b = document.querySelector(`[data-section="odw-grupa-${i}"] [data-akcja="section-toggle"]`); return !!b && b.getAttribute("aria-expanded") === "true"; }, id, { timeout: 5000 });
  }
}

async function scenariuszOdwiedzin(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  await strona.locator("#przycisk-panelu").click();
  wynik("odwiedziny: pozycja „Odwiedziny” w panelu stron", (await strona.locator('#panel-nawigacji a' + BEZ_DATA.panelLink + '[href="#/odwiedziny"]').count()) === 1);
  await strona.locator('#panel-nawigacji a' + BEZ_DATA.panelLink + '[href="#/odwiedziny"]').click();
  await czekajNaTytul(strona, /^Odwiedziny$/);
  const hash = async () => decodeURIComponent(await strona.evaluate(() => location.hash));
  wynik("odwiedziny: tytuł strony i okruszek to „Odwiedziny”, a nie „Analityka”", /^(\(\d+\) )?Odwiedziny/.test(await strona.title()) && /Odwiedziny/i.test(await strona.locator(BEZ_DATA.okruszki).innerText()) && !/Analityka/i.test(await strona.locator(BEZ_DATA.okruszki).innerText()), await strona.title());
  await strona.locator(BEZ_DATA.metryki + " [data-fact]").first().waitFor({ timeout: 8000 });
  await strona.locator('[data-table="odw-teraz"]').waitFor({ timeout: 8000 });
  const metryki = await strona.locator(BEZ_DATA.metryki + " [data-fact]").evaluateAll((w) => w.map((x) => [x.querySelector("dt").textContent, x.querySelector(BEZ_DATA.faktTekst).textContent.replace(/\s/g, ""), (x.querySelector(BEZ_DATA.faktPodpowiedz) || { textContent: "" }).textContent.replace(/\s/g, " ")]));
  wynik("odwiedziny: liczby u góry jako lista faktów", ["Odwiedziny", "Niepewni", "Unikalni goście", "Odsłony stron", "Średni czas", "Odsetek odrzuceń", "Roboty"].every((e) => metryki.some((m) => m[0] === e)) && metryki.length === 7, JSON.stringify(metryki));
  wynik("odwiedziny: wartości liczb (odwiedziny, goście, średni czas, odrzucenia)", metryki[0][1] === "1234" && metryki[1][1] === "300" && metryki[2][1] === "987" && /^2min$/.test(metryki[4][1]) && /^37/.test(metryki[5][1]), JSON.stringify(metryki));
  wynik("odwiedziny: liczby pokazują zmianę względem poprzedniego okresu", metryki[0][2].includes("+23% wobec poprzedniego okresu") && metryki[1][2].includes("+20% wobec poprzedniego okresu") && metryki[3][2].includes("+15% wobec poprzedniego okresu")
    && metryki[4][2].includes("+56% wobec poprzedniego okresu") && metryki[5][2].includes("−8 p.p. wobec poprzedniego okresu") && metryki[6][2].includes("+23% wobec poprzedniego okresu"), JSON.stringify(metryki.map((m) => m[2])));
  await strona.locator("#przycisk-panelu").click();
  wynik("odwiedziny: nawigacja zaznacza bieżącą zakładkę i pozycję panelu", (await strona.locator('#nawigacja-glowna a[aria-current="page"]').innerText()).trim().toLowerCase().startsWith("statystyka") && (await strona.locator('#panel-nawigacji ' + BEZ_DATA.panelLink + '[aria-current="page"]').innerText()).trim().toLowerCase().startsWith("odwiedziny"));
  await strona.keyboard.press("Escape");
  const teraz = (await strona.locator('[data-section="odw-teraz"]').innerText()).replace(/\s+/g, " ");
  wynik("odwiedziny: „Teraz na stronach” pokazuje wizyty z ostatnich 30 minut", /W ostatnich 30 minutach: wizyt 2, gości 2\./.test(teraz) && (await strona.locator('[data-table="odw-teraz"] tbody tr[data-row]').count()) === 2 && /Warszawa, Polska/.test(teraz) && /\/cennik/.test(teraz), teraz);
  const fakty = await strona.evaluate(() => Object.fromEntries([...document.querySelectorAll('[data-section="odw-najwazniejsze"] [data-fact]')].map((d) => [d.querySelector("dt").textContent, d.querySelector(BEZ_DATA.faktTekst).textContent])));
  wynik("odwiedziny: sekcja „Najważniejsze w tym okresie” odpowiada na skąd, kto, co i czego szukali", fakty["Najczęstsze źródło"] === "Wejście bezpośrednie · 600 odwiedzin" && fakty["Najczęstsza kampania"] === "wiosna (Google Ads) · 15 odwiedzin"
    && fakty["Najczęstsze miasto"] === "Warszawa, Polska · 300 odwiedzin" && fakty["Najczęstszy kraj"] === "Polska · 900 odwiedzin" && fakty["Najczęściej oglądana strona"] === "/instytucje/jednostka/1000 · 40 odsłon"
    && fakty["Najczęstsza fraza z Google"] === "kancelaria online · 10 kliknięć" && fakty["Odsetek telefonów"] === "42%", JSON.stringify(fakty));
  wynik("odwiedziny: lista „Najważniejsze” stoi pod liczbami", await strona.evaluate(() => document.querySelector(BEZ_DATA.metryki).getBoundingClientRect().top < document.querySelector('[data-section="odw-najwazniejsze"]').getBoundingClientRect().top));
  const opisLiczby = await strona.locator(BEZ_DATA.metryki + ' [data-fact="Odwiedziny"] dt').getAttribute("data-opis");
  wynik("odwiedziny: dymek liczby „Odwiedziny” wylicza, czego nie liczymy", /Niepewne wizyty \(300\) są osobno\. Zalogowani w aplikacji \(7\) też\. Nie liczymy: ruch własny 40, centra danych 0, automaty z chmury z przeglądarką 120, prawdopodobne automaty 0, pozostałe roboty i programy 9\s?716/i.test(opisLiczby), String(opisLiczby));
  const coLiczymy = strona.locator('[data-section="odw-co-liczymy"]');
  wynik("odwiedziny: „Co liczymy jako ludzi?” jest zwinięte", (await coLiczymy.getAttribute("data-zwinieta")) === "true");
  await coLiczymy.locator('[data-akcja="section-toggle"]').click();
  const coTekst = await coLiczymy.innerText();
  wynik("odwiedziny: rozwinięcie „Co liczymy jako ludzi?” pokazuje liczby każdej grupy", (await coLiczymy.locator("li").count()) === 5 && /Ruch własny[^:]*: 40 wizyt/.test(coTekst) && /Niepewne, osobno: 300 wizyt/.test(coTekst) && /Zalogowani w aplikacji, osobno: 7 wizyt/.test(coTekst), coTekst);
  wynik("odwiedziny: na szerokim ekranie filtry nie są zwinięte", (await strona.locator(BEZ_DATA.odwiedzinyFiltryZwijane).count()) === 0);
  const hosty = strona.locator('[data-table="odw-hosty"]');
  // Tabela hostów pokazuje porcje po 3 wiersze: „Pokaż kolejne” klikamy do końca listy.
  while (await strona.locator('[data-filter-list="odw-hosty"] [data-akcja="list-more"]').count()) await strona.locator('[data-filter-list="odw-hosty"] [data-akcja="list-more"]').first().click();
  const wierszeHostow = (await hosty.locator("tbody tr[data-row]").allInnerTexts()).map((t) => t.replace(/\s+/g, " "));
  wynik("odwiedziny: zestawienie hostów pokazuje odwiedziny, gości i odsłony obok siebie", wierszeHostow.length === 8 && /danaco-nexus\.pl.*800.*600.*2.?400/.test(wierszeHostow[0]) && /e-kancelaria\.app.*434.*387/.test(wierszeHostow[1]), wierszeHostow.join(" || "));
  wynik("odwiedziny: host bez dziennika jest w zestawieniu z dopiskiem, bez liczb", wierszeHostow.some((t) => /bez-ruchu\.example\.pl.*brak dziennika/.test(t)), wierszeHostow.join(" || "));
  await strona.locator('[data-filter="kategoria.testowe"]').click();
  wynik("odwiedziny: filtr rodzaju hosta zawęża tabelę i zapisuje się w adresie", (await hosty.locator("tbody tr[data-row]").count()) === 1 && /test\.example\.pl/.test(await hosty.locator("tbody tr[data-row]").first().innerText()) && /f=kategoria\.testowe/.test(await hash()), await hash());
  await strona.locator('[data-filter-list="odw-hosty"] [data-akcja="list-clear"]').first().click();
  await hosty.locator('tr[data-row="danaco-nexus.pl"] [data-akcja="table-toggle"]').click();
  await hosty.locator("tr[data-detail]").waitFor({ timeout: 6000 });
  await strona.waitForFunction(() => { const d = document.querySelector("tr[data-detail]"); return d && !d.querySelector('[data-stan-zasobu="loading"]'); }, null, { timeout: 6000 });
  const rozwiniety = (await hosty.locator("tr[data-detail]").innerText()).replace(/\s+/g, " ");
  wynik("odwiedziny: wiersz hosta rozwija usługi domeny z odwiedzinami, gośćmi i odsłonami", /Usługa panel\.example\.pl/.test(rozwiniety) && /12 odwiedzin, goście 10, 30 odsłon/.test(rozwiniety) && /row=danaco-nexus\.pl/.test(await hash()), rozwiniety);
  await hosty.locator('tr[data-row="danaco-nexus.pl"] [data-akcja="table-toggle"]').click();
  const svg = strona.locator("svg[data-wykres]").first();
  wynik("odwiedziny: wykres z opisem dla czytników ekranu", /Odwiedziny/.test((await svg.getAttribute("aria-label")) || ""));
  await svg.hover({ position: { x: 60, y: 40 } });
  await strona.waitForFunction(() => document.querySelector("#dymek") && !document.querySelector("#dymek").hidden, null, { timeout: 3000 });
  wynik("odwiedziny: najechanie na wykres pokazuje wartości punktu", /odwiedzin/.test(await strona.locator("#dymek").innerText()));
  wynik("odwiedziny: wykres ma drugi przebieg z poprzedniego okresu i podpis w legendzie", (await svg.locator("polyline" + BEZ_DATA.wykresLinia3).count()) === 1 && /poprzednio: \d+/.test(await strona.locator("#dymek").innerText())
    && /Poprzedni okres/.test(await strona.locator("figure[data-klucz] " + BEZ_DATA.wykresLegenda).first().innerText()));
  await strona.mouse.move(5, 5);
  wynik("odwiedziny: wykres daje się przeglądać strzałkami", await (async () => {
    await strona.keyboard.press("Shift");
    await svg.focus();
    await strona.keyboard.press("ArrowLeft");
    return /odwiedzin/.test(await strona.locator("#dymek").innerText());
  })());
  wynik("odwiedziny: zestawienia są w czterech zwiniętych grupach z jednozdaniowym podsumowaniem", await strona.evaluate(() => {
    const g = Array.from(document.querySelectorAll('[data-section^="odw-grupa-"]'));
    return g.length === 4 && g.every((x) => x.getAttribute("data-zwinieta") === "true" && x.querySelector(BEZ_DATA.sekcjaPodtytul) && x.querySelector(BEZ_DATA.sekcjaPodtytul).textContent.trim().length > 10);
  }));
  // Próg 2600 px dotyczył tabeli hostów z pierwszą porcją 3 wierszy; test rozwija ją do końca (8 wierszy), więc każdy dodatkowy wiersz dostaje zapas 50 px.
  wynik("odwiedziny: przegląd przy zwiniętych grupach ma najwyżej 2600 px wysokości (było ok. 7000)", (await strona.evaluate(() => document.documentElement.scrollHeight)) <= 2600 + Math.max(0, wierszeHostow.length - 3) * 50, String(await strona.evaluate(() => document.documentElement.scrollHeight)) + " przy " + wierszeHostow.length + " wierszach hostów");
  await odwiedzinyOtworzGrupy(strona, ["zrodla"]);
  wynik("odwiedziny: rozwinięcie grupy zapisuje ją w adresie (?sekcje=)", /sekcje=zrodla/.test(await hash()), await hash());
  await odwiedzinyOtworzGrupy(strona);
  const wiersze = async (id) => strona.locator(`[data-table="odw-${id}"] tbody tr[data-row]`).allInnerTexts();
  wynik("odwiedziny: tabela „Skąd przyszli” z polskimi nazwami", (await wiersze("zrodla")).some((w) => /Google \(wyszukiwarka\)/.test(w)) && (await wiersze("zrodla")).some((w) => /Wejście bezpośrednie/.test(w)));
  wynik("odwiedziny: zestawienie „Ruch do sprawdzenia” pokazuje kraj", /Chiny/.test((await wiersze("podejrzany")).join()));
  wynik("odwiedziny: kraje i miasta po polsku", /Polska/.test((await wiersze("kraje")).join()) && /Warszawa, Polska/.test((await wiersze("miasta")).join()));
  wynik("odwiedziny: roboty osobno", /Googlebot/.test((await wiersze("roboty")).join()) && /wyszukiwarka/.test((await wiersze("rodzaje-robotow")).join()));
  wynik("odwiedziny: ruch wewnętrzny jest osobnym rodzajem poza ludźmi", /ruch wewnętrzny/.test((await wiersze("rodzaje-robotow")).join()));
  await strona.locator('[data-table="odw-kampanie"] [data-akcja="table-sort"][data-kolumna="kampanie-ile"]').click();
  wynik("odwiedziny: sortowanie zestawienia po nagłówku zapisuje się w adresie", /sort=kampanie-ile/.test(await hash()), await hash());
  await strona.locator('[data-table="odw-kampanie"] [data-akcja="table-sort"][data-kolumna="kampanie-ile"]').click();
  await strona.locator('[data-table="odw-kampanie"] [data-akcja="table-sort"][data-kolumna="kampanie-ile"]').click();
  wynik("odwiedziny: długa lista pokazuje 5 pozycji i „Pokaż kolejne”", (await strona.locator('[data-table="odw-strony"] tbody tr[data-row]').count()) === 5 && (await strona.locator('[data-akcja="odw-wiecej"][data-lista="strony"]').count()) === 1);
  await strona.locator('[data-akcja="odw-wiecej"][data-lista="strony"]').click();
  wynik("odwiedziny: „Pokaż kolejne” dokłada pozycje", (await strona.locator('[data-table="odw-strony"] tbody tr[data-row]').count()) === 14);
  const licencja = strona.locator('a[href="https://db-ip.com"]');
  wynik("odwiedziny: podpis licencji DB-IP z odnośnikiem", (await licencja.count()) === 1 && /IP geolocation by DB-IP/.test(await licencja.innerText()) && (await licencja.getAttribute("rel")) === "noopener noreferrer");
  const bezNazwy = await strona.locator("#widok").evaluate((w) => [...w.querySelectorAll("button, select, input, summary")].filter((b) => !(b.textContent.trim() || b.getAttribute("aria-label") || (b.labels && b.labels.length) || b.getAttribute("placeholder"))).map((b) => b.outerHTML.slice(0, 80)));
  wynik("odwiedziny: każdy przycisk i pole ma nazwę dla czytnika", bezNazwy.length === 0, bezNazwy.join(" | "));

  // Okres, grupa, witryna i własny zakres.
  await strona.evaluate(() => window.scrollTo(0, 0));
  await strona.getByRole("button", { name: "30 dni", exact: true }).click();
  await stubCzekajNaPytanie(strona, "przeglad?okres=30");
  wynik("odwiedziny: zmiana okresu trafia do adresu i do zapytania", /okres=30/.test(await strona.evaluate(() => location.hash)) && (await strona.locator('button[aria-pressed="true"]', { hasText: "30 dni" }).count()) === 1);
  await strona.getByRole("button", { name: "Usługi", exact: true }).click();
  await stubCzekajNaPytanie(strona, "grupa=uslugi");
  const opcje = await strona.locator("#odw-witryna option").allTextContents();
  wynik("odwiedziny: lista witryn zawiera tylko witryny wybranej grupy", opcje.includes("panel.example.pl") && !opcje.includes("danaco-nexus.pl") && !opcje.includes("test.example.pl") && !opcje.includes("bez-ruchu.example.pl"), opcje.join(", "));
  await strona.getByRole("button", { name: "Witryny", exact: true }).click();
  await stubCzekajNaPytanie(strona, "grupa=witryny");
  const opcjeWitryn = await strona.locator("#odw-witryna option").allTextContents();
  wynik("odwiedziny: witryna bez dziennika jest na liście z dopiskiem", opcjeWitryn.includes("bez-ruchu.example.pl — brak dziennika") && opcjeWitryn.includes("danaco-nexus.pl"), opcjeWitryn.join(", "));
  await strona.locator("#odw-witryna").selectOption("bez-ruchu.example.pl");
  await stubCzekajNaPytanie(strona, "witryna=bez-ruchu.example.pl");
  await strona.waitForFunction(() => /Brak dziennika dla tej witryny/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  const widokBezDziennika = await strona.locator("#widok").innerText();
  wynik("odwiedziny: wybrana witryna bez dziennika mówi o tym zamiast pokazywać zera", (await strona.locator(BEZ_DATA.metryki).count()) === 0 && !/Odsetek odrzuceń/.test(widokBezDziennika) && (await strona.locator('[data-table="odw-teraz"]').count()) === 0);
  await strona.locator("#odw-witryna").selectOption("");
  await strona.getByRole("button", { name: "Usługi", exact: true }).click();
  await stubCzekajNaPytanie(strona, "grupa=uslugi");
  await strona.locator("#odw-witryna").selectOption("panel.example.pl");
  await stubCzekajNaPytanie(strona, "witryna=panel.example.pl");
  wynik("odwiedziny: wybrana witryna trafia do adresu", /witryna=panel\.example\.pl/.test(await strona.evaluate(() => location.hash)));
  await strona.getByRole("button", { name: "Testowe", exact: true }).click();
  await stubCzekajNaPytanie(strona, "grupa=testowe");
  wynik("odwiedziny: zmiana grupy czyści wybraną witrynę", !/witryna=/.test(await strona.evaluate(() => location.hash)));
  await strona.getByRole("button", { name: "Własny", exact: true }).click();
  await strona.locator("#odw-od").waitFor({ timeout: 4000 });
  await strona.locator("#odw-od").fill("2026-09-01");
  await strona.locator("#odw-do").fill("2026-09-30");
  await stubCzekajNaPytanie(strona, "od=2026-09-01");
  wynik("odwiedziny: własny zakres dat trafia do zapytania", /od=2026-09-01/.test(await stubOstatniePytanie("przeglad?")) && /do=2026-09-30/.test(await stubOstatniePytanie("przeglad?")));
  await strona.getByRole("button", { name: "Dziś", exact: true }).click();
  await stubCzekajNaPytanie(strona, "okres=dzis");
  await strona.waitForFunction(() => document.querySelectorAll("svg[data-wykres] rect" + BEZ_DATA.wykresSlupek).length === 24, null, { timeout: 8000 }).catch(() => null);
  wynik("odwiedziny: okres „Dziś” rysuje wykres godzinowy", (await strona.locator("svg[data-wykres]").first().evaluate((e) => e.querySelectorAll("rect" + BEZ_DATA.wykresSlupek).length)) === 24);
  wynik("odwiedziny: zmiany filtrów nie zapełniają historii przeglądarki („wstecz” wraca na pulpit)", await (async () => {
    await strona.goBack();
    await czekajNaTytul(strona, /Stan serwerów|danaco-nexus|Pulpit/).catch(() => null);
    return (await strona.evaluate(() => location.hash)) === "#/" || (await strona.evaluate(() => location.hash)) === "";
  })());
  wynik("odwiedziny: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOdwiedzinWizyt(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await stub("/_scenariusz", { odwiedziny: "wiele" });
  await strona.goto(plik("zywa.html", "#/odwiedziny/wizyty"));
  await naZywo(strona);
  await czekajNaTytul(strona, /^Wizyty$/);
  const tabela = strona.locator('[data-table="odw-wizyty"]');
  const wiersze = tabela.locator("tbody tr[data-row]");
  const hash = async () => decodeURIComponent(await strona.evaluate(() => location.hash));
  await wiersze.first().waitFor({ timeout: 8000 });
  wynik("wizyty: 25 wizyt na stronie i licznik zakresu", (await wiersze.count()) === 25 && /Wizyty 1–25 z 60/.test(await strona.locator(BEZ_DATA.odwiedzinyStronyStan).innerText()));
  wynik("wizyty: przycisk „Poprzednia” wyłączony na pierwszej stronie", await strona.locator('[data-akcja="odw-poprzednia"]').isDisabled());
  await strona.locator('[data-akcja="odw-nastepna"]').click();
  await stubCzekajNaPytanie(strona, "strona=2");
  await strona.waitForFunction(() => /Wizyty 26–50 z 60/.test((document.querySelector(BEZ_DATA.odwiedzinyStronyStan) || { textContent: "" }).textContent), null, { timeout: 8000 });
  wynik("wizyty: „Następna” pobiera kolejną stronę i zapisuje ją w adresie", /strona=2/.test(await hash()));
  await strona.locator('[data-akcja="odw-poprzednia"]').click();
  await strona.waitForFunction(() => /Wizyty 1–25 z 60/.test((document.querySelector(BEZ_DATA.odwiedzinyStronyStan) || { textContent: "" }).textContent), null, { timeout: 8000 });
  await stub("/_scenariusz", { odwiedziny: "ok" });
  await strona.getByRole("button", { name: "Wszyscy", exact: true }).click();
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="odw-wizyty"] tbody tr[data-row]').length === 3, null, { timeout: 8000 });
  const tekst = await tabela.innerText();
  wynik("wizyty: wiersz pokazuje adres IP, miejsce, firmę i odsłony", /91\.201\.1\.1/.test(tekst) && /Warszawa, Polska/.test(tekst) && /Orange Polska/.test(tekst) && /Windows/.test(tekst));
  wynik("wizyty: robot z niepotwierdzonym adresem jest oznaczony", /Googlebot \(niepotwierdzony\)/.test(tekst));
  await tabela.locator('[data-akcja="table-sort"][data-kolumna="who"]').click();
  wynik("wizyty: sortowanie strony po nagłówku zachowuje filtry zakresu w adresie", /sort=who/.test(await hash()) && /kto=wszyscy/.test(await hash()), await hash());
  await tabela.locator('[data-akcja="table-sort"][data-kolumna="who"]').click();
  await tabela.locator('[data-akcja="table-sort"][data-kolumna="who"]').click();
  await strona.locator("#widok input[type=\"search\"]").fill("googlebot");
  await stubCzekajNaPytanie(strona, "q=googlebot");
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="odw-wizyty"] tbody tr[data-row]').length === 1, null, { timeout: 8000 });
  wynik("wizyty: szukanie zawęża listę po krótkiej zwłoce", /q=googlebot/.test(await hash()));
  await strona.locator("#widok input[type=\"search\"]").fill("");
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="odw-wizyty"] tbody tr[data-row]').length === 3, null, { timeout: 8000 });
  await strona.locator("summary", { hasText: "Więcej filtrów" }).click();
  await strona.locator("#odw-miasto").fill("Warszawa");
  await stubCzekajNaPytanie(strona, "miasto=Warszawa");
  wynik("wizyty: dodatkowe filtry trafiają do zapytania", /miasto=Warszawa/.test(await stubOstatniePytanie("wizyty?")), await stubOstatniePytanie("wizyty?"));
  await strona.locator("#odw-miasto").fill("");
  await strona.waitForFunction(() => !/miasto=/.test(location.hash), null, { timeout: 8000 });

  // Wiersz rozwijany, panel szczegółów i karta wizyty.
  const pierwszy = tabela.locator("tbody tr[data-row]").first();
  const idPierwszej = await pierwszy.getAttribute("data-row");
  await pierwszy.locator('[data-akcja="table-toggle"]').click();
  await tabela.locator("tr[data-detail]").waitFor({ timeout: 6000 });
  await strona.waitForFunction(() => { const d = document.querySelector("tr[data-detail]"); return d && !d.querySelector('[data-stan-zasobu="loading"]'); }, null, { timeout: 6000 });
  const kroki = (await tabela.locator("tr[data-detail]").innerText()).replace(/\s+/g, " ");
  wynik("wizyty: wiersz rozwija strony wizyty i jest w adresie jako ?row=", /\/cennik/.test(kroki) && /\/nie-ma/.test(kroki) && /row=/.test(await hash()), kroki);
  await pierwszy.locator('[data-akcja="table-toggle"]').click();
  await dtKlikAkcje(pierwszy.locator('[data-akcja="table-action"]'));
  const panel = strona.locator('[data-detail-panel="odw-wizyty"]');
  await panel.waitFor({ timeout: 4000 });
  await strona.waitForFunction(() => /Co oglądał/.test((document.querySelector("[data-detail-panel]") || { textContent: "" }).textContent), null, { timeout: 6000 });
  const tekstPanelu = (await panel.innerText()).replace(/\s+/g, " ");
  wynik("wizyty: „Szczegóły” otwiera panel z faktami, stronami wizyty i adresem ?panel=", /91\.201\.1\./.test(tekstPanelu) && /Co oglądał/.test(tekstPanelu) && /panel=/.test(await hash()), tekstPanelu.slice(0, 300));
  wynik("wizyty: w panelu jest „Zablokuj adres” i „Otwórz jako stronę”", (await panel.locator('[data-akcja="block-address"]').count()) === 1 && (await panel.locator('[data-akcja="panel-page"]').count()) === 1);
  await panel.locator('[data-akcja="panel-page"]').click();
  await czekajNaTytul(strona, /Warszawa, Polska/);
  await strona.locator('[data-table="odw-sciezka-wizyty"] tbody tr[data-row]').first().waitFor({ timeout: 6000 });
  const karta = await strona.locator("#widok").innerText();
  wynik("karta wizyty: szczegóły i ścieżka stron", /91\.201\.1\./.test(karta) && /\/cennik/.test(karta) && /\/nie-ma/.test(karta) && (await strona.locator('[data-table="odw-sciezka-wizyty"] tbody tr[data-row]').count()) === 3);
  wynik("karta wizyty: błąd 404 oznaczony plakietką", (await strona.locator('[data-table="odw-sciezka-wizyty"] ' + BEZ_DATA.plakietka).first().innerText()).includes("404"));
  wynik("karta wizyty: okruszki prowadzą do odwiedzin", /odwiedziny/i.test(await strona.locator(BEZ_DATA.okruszki).innerText()));
  await strona.locator('[data-akcja="more"]').first().click();
  wynik("karta wizyty: menu „Więcej” ma przejścia i „Zablokuj adres”", (await strona.locator('[role="menu"] [data-akcja="block-address"]').count()) === 1 && (await strona.locator('[role="menu"] [data-akcja="visit-ip"]').count()) === 1);
  await strona.keyboard.press("Escape");
  await strona.locator('a[data-akcja="back"]').click();
  await czekajNaTytul(strona, /^Wizyty$/);
  await strona.goto(plik("zywa.html", "#/odwiedziny/wizyty/" + encodeURIComponent("danaco-nexus:999")));
  await naZywo(strona);
  await strona.waitForFunction(() => /nie ma już w bazie/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("karta wizyty: brak szczegółów po 90 dniach tłumaczy powód", true);
  await przejdz(strona, "#/odwiedziny/wizyty?kto=roboty");
  await strona.waitForFunction(() => /Googlebot/.test((document.querySelector('[data-table="odw-wizyty"]') || { textContent: "" }).textContent), null, { timeout: 8000 });
  wynik("wizyty: filtr „Roboty” z adresu jest zaznaczony i trafia do zapytania", (await strona.locator('button[aria-pressed="true"]', { hasText: "Roboty" }).count()) === 1 && /kto=roboty/.test(await stubOstatniePytanie("wizyty?")));
  wynik("wizyty: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOdwiedzinEksportu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  const fs = require("fs");
  const pobierz = async (klik) => {
    const [pobranie] = await Promise.all([strona.waitForEvent("download", { timeout: 8000 }), klik()]);
    return { nazwa: pobranie.suggestedFilename(), tresc: fs.readFileSync(await pobranie.path(), "utf8") };
  };
  await stub("/_scenariusz", { odwiedziny: "ok" });
  await strona.goto(plik("zywa.html", "#/odwiedziny?sekcje=zrodla"));
  await naZywo(strona);
  await strona.locator('[data-table="odw-zrodla"]').waitFor({ timeout: 8000 });
  const zestawienie = await pobierz(() => strona.locator('[data-section="odw-zrodla"]').getByRole("button", { name: "Pobierz CSV" }).click());
  const wierszeZestawienia = zestawienie.tresc.split("\r\n").filter(Boolean);
  wynik("eksport: zestawienie trafia do pliku CSV z nagłówkiem i polskimi nazwami", /^odwiedziny-zrodla-2026-10-01_2026-10-07\.csv$/.test(zestawienie.nazwa) && zestawienie.tresc.startsWith("\ufeffŹródło;Odwiedziny;Odsłony")
    && wierszeZestawienia.includes("Google (wyszukiwarka);400;1200") && wierszeZestawienia.length === 5, zestawienie.nazwa + " " + JSON.stringify(wierszeZestawienia));
  const witryny = await pobierz(() => strona.locator('[data-section="odw-hosty"]').getByRole("button", { name: "Pobierz CSV" }).click());
  wynik("eksport: zestawienie hostów ma grupę i domenę nadrzędną oraz zaznacza brak dziennika", /Host;Grupa;Domena nadrzędna;Odwiedziny;Goście;Odsłony;Niepewni;Roboty;Dziennik Caddy/.test(witryny.tresc) && /bez-ruchu\.example\.pl;witryny;;;;;;;brak/.test(witryny.tresc)
    && /danaco-nexus\.pl;witryny;;800;600;2400;20;5000;jest/.test(witryny.tresc) && /panel\.example\.pl;uslugi;danaco-nexus\.pl;12;10;30;1;40;jest/.test(witryny.tresc), witryny.tresc);
  await stub("/_scenariusz", { odwiedziny: "wiele" });
  await strona.goto("about:blank");
  await strona.goto(plik("zywa.html", "#/odwiedziny/wizyty"));
  await naZywo(strona);
  await strona.locator('[data-table="odw-wizyty"] tbody tr[data-row]').first().waitFor({ timeout: 8000 });
  const wizyty = await pobierz(() => strona.getByRole("button", { name: "Pobierz CSV" }).click());
  const wiersze = wizyty.tresc.split("\r\n").filter(Boolean);
  wynik("eksport: lista wizyt pobiera wszystkie wizyty, nie tylko widoczną stronę", /^odwiedziny-wizyty-\d{4}-\d{2}-\d{2}\.csv$/.test(wizyty.nazwa) && wiersze.length === 61, wizyty.nazwa + " wierszy " + wiersze.length);
  wynik("eksport: pole zaczynające się od znaku formuły jest zabezpieczone apostrofem, a cudzysłów i średnik zapisane w cudzysłowie", wiersze.some((w) => w.includes(`;'=HYPERLINK(""x"";""y"")`.replace(/;(?=')/, ";\"")) || w.includes(";\"'=HYPERLINK(\"\"x\"\";\"\"y\"\")\";")), wiersze[2]);
  wynik("eksport: wiersz wizyty ma adres IP, miejsce, źródło i czas", wiersze[0].startsWith("\ufeffPoczątek;Witryna;Adres IP") && /91\.201\.1\.1;Polska;Warszawa;Orange Polska;Google;3;1;120;nie/.test(wiersze[1]), wiersze[1]);
  const pytania = ((await licznik()).odwiedziny || []).filter((w) => w.startsWith("wizyty?") && /na_stronie=100/.test(w));
  wynik("eksport: wizyty pobierane są stronami po 100 z tymi samymi filtrami", pytania.length === 1 && /strona=1/.test(pytania[0]) && /okres=7/.test(pytania[0]), JSON.stringify(pytania));
  await strona.locator("#widok " + BEZ_DATA.odwiedzinyEksport).waitFor({ timeout: 4000 });
  wynik("eksport: po pobraniu strona podaje, ile wizyt trafiło do pliku", /Pobrano plik z wizytami\. Wizyt w pliku: 60\./.test(await strona.locator("#widok " + BEZ_DATA.odwiedzinyEksport).innerText()));
  await stub("/_scenariusz", { odwiedziny: "pusto" });
  await strona.goto("about:blank");
  await strona.goto(plik("zywa.html", "#/odwiedziny/wizyty"));
  await naZywo(strona);
  await strona.locator('[data-table="odw-wizyty"]').waitFor({ timeout: 8000 });
  wynik("eksport: pusta lista wizyt ma wyłączony przycisk pobierania", await strona.getByRole("button", { name: "Pobierz CSV" }).isDisabled());
  wynik("eksport: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await stub("/_scenariusz", { odwiedziny: "ok" });
  await kontekst.close();
}

async function scenariuszOdwiedzinGoogle(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  const odswiez = async (trasa, plikStrony = "zywa.html") => {
    await strona.goto("about:blank");
    await strona.goto(plik(plikStrony, trasa));
  };
  await odswiez("#/odwiedziny");
  await naZywo(strona);
  await strona.locator("a[data-karta]", { hasText: "Google" }).click();
  await czekajNaTytul(strona, /^Google$/);
  await strona.locator('[data-table="odw-google-zapytania"] tbody tr[data-row]').first().waitFor({ timeout: 8000 });
  const etykiety = await strona.locator(BEZ_DATA.metryki + " [data-fact] dt").allTextContents();
  wynik("google: kliknięcia, wyświetlenia, CTR i pozycja jako lista faktów", ["Kliknięcia", "Wyświetlenia", "CTR", "Średnia pozycja"].every((e) => etykiety.includes(e)), etykiety.join(", "));
  wynik("google: wyszukiwane hasła z liczbami", /kancelaria online/.test(await strona.locator('[data-table="odw-google-zapytania"]').innerText()) && /Polska/.test(await strona.locator('[data-table="odw-google-kraje"]').innerText()) && /Telefon/.test(await strona.locator('[data-table="odw-google-urzadzenia"]').innerText()));
  const wlasciwosci = strona.locator('[data-section="odw-google-stan"] [data-fact]');
  wynik("google: stan właściwości z brakiem dostępu", /Brak dostępu/.test(await wlasciwosci.nth(1).innerText()) && /Dane do/.test(await wlasciwosci.first().innerText()));
  await strona.locator("#odw-wlasciwosc").selectOption("sc-domain:danaco-nexus.pl");
  await stubCzekajNaPytanie(strona, "wlasciwosc=sc-domain%3Adanaco-nexus.pl");
  wynik("google: wybór właściwości trafia do zapytania", /wlasciwosc=sc-domain/.test(await strona.evaluate(() => location.hash)));
  await stub("/_scenariusz", { google: "brak" });
  await odswiez("#/odwiedziny/google?okres=30");
  await naZywo(strona);
  await strona.waitForFunction(() => /nie jest ustawione/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("google: bez konfiguracji strona mówi, że połączenie nie jest ustawione", true);
  await stub("/_scenariusz", { google: "ok", odwiedziny: "pusto" });
  await odswiez("#/odwiedziny/google?okres=30");
  await naZywo(strona);
  await strona.waitForFunction(() => /Nie ma jeszcze danych z Google/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("google: pusty wynik pokazuje komunikat o opóźnieniu danych", true);
  wynik("google: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOdwiedzinStanow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  const odswiez = async (trasa, plikStrony = "zywa.html") => {
    await strona.goto("about:blank");
    await strona.goto(plik(plikStrony, trasa));
  };
  await stub("/_scenariusz", { odwiedziny: "ok", odwiedzinyOpoznienie_ms: 1500 });
  await odswiez("#/odwiedziny");
  await naZywo(strona);
  await strona.locator('[data-stan-zasobu="loading"]').first().waitFor({ timeout: 4000 });
  wynik("stany: ładowanie pokazuje szkielet zasobu i komunikat dla czytnika", /Wczytuję statystyk/.test(await strona.locator('[data-stan-zasobu="loading"]').first().innerText()));
  await strona.locator(BEZ_DATA.metryki + " [data-fact]").first().waitFor({ timeout: 8000 });
  await strona.waitForFunction(() => document.querySelectorAll('[data-stan-zasobu="loading"]').length === 0, null, { timeout: 8000 });
  wynik("stany: po wczytaniu pojawiają się liczby", (await strona.locator(BEZ_DATA.metryki + " [data-fact]").count()) === 7);
  await stub("/_scenariusz", { odwiedziny: "blad", odwiedzinyOpoznienie_ms: 0 });
  await odswiez("#/odwiedziny?okres=90");
  await naZywo(strona);
  await strona.locator(BEZ_DATA.komunikatKrytyczne).first().waitFor({ timeout: 8000 });
  wynik("stany: błąd usługi mówi, co się stało, i daje „Spróbuj ponownie”", /nie odpowiedział na czas/.test(await strona.locator(BEZ_DATA.komunikat).first().innerText()) && (await strona.locator('[data-akcja="retry"]').count()) >= 1);
  await stub("/_scenariusz", { odwiedziny: "ok" });
  await strona.locator('[data-akcja="retry"]').first().click();
  await strona.locator(BEZ_DATA.metryki + " [data-fact]").first().waitFor({ timeout: 8000 });
  wynik("stany: ponowienie po błędzie pokazuje dane", (await strona.locator(BEZ_DATA.komunikatKrytyczne).count()) === 0);
  await stub("/_scenariusz", { odwiedziny: "pusto" });
  await odswiez("#/odwiedziny?okres=30");
  await naZywo(strona);
  await strona.waitForFunction(() => /nie ma odwiedzin/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("stany: pusty okres mówi, że nie ma odwiedzin, i nie pokazuje „NaN”", !/NaN|undefined/.test(await strona.locator("#widok").innerText()));
  await stub("/_scenariusz", { odwiedziny: "wczytywanie" });
  await odswiez("#/odwiedziny?okres=7");
  await naZywo(strona);
  await strona.waitForFunction(() => /Trwa wczytywanie historii/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("stany: trwające wczytywanie historii jest zaznaczone", true);
  await stub("/_scenariusz", { odwiedziny: "brak-serwera" });
  await odswiez("#/odwiedziny?okres=30");
  await naZywo(strona);
  await strona.waitForFunction(() => /Brak danych z serwera danaco-server/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("stany: brak odpowiedzi drugiego serwera nie ukrywa danych pierwszego", (await strona.locator(BEZ_DATA.metryki + " [data-fact]").count()) > 0);
  await przejdz(strona, "#/odwiedziny?okres=wlasny");
  wynik("stany: własny okres bez dat prosi o wybór dat", /Wybierz datę/.test(await strona.locator("#widok").innerText()));
  await stub("/_scenariusz", { odwiedziny: "ok" });
  await odswiez("#/odwiedziny", "offline.html");
  await strona.waitForFunction(() => /dostępne, gdy strona ma połączenie/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  wynik("stany: strona otwarta z pliku mówi, że statystyki wymagają połączenia", true);
  wynik("stany: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOdwiedzinHierarchii(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/odwiedziny"));
  await naZywo(strona);
  const hosty = strona.locator('[data-table="odw-hosty"]');
  await hosty.waitFor({ timeout: 8000 });
  while (await strona.locator('[data-filter-list="odw-hosty"] [data-akcja="list-more"]').count()) await strona.locator('[data-filter-list="odw-hosty"] [data-akcja="list-more"]').first().click();
  const wiersze = (await hosty.locator("tbody tr[data-row]").allInnerTexts()).map((t) => t.replace(/\s+/g, " ").trim());
  wynik("hierarchia: tabela hostów ma witryny z dziennikiem i domenę usług bez witryny na początku", wiersze.length === 8 && /^danaco-nexus\.pl/.test(wiersze[0]) && /^e-kancelaria\.app/.test(wiersze[1]) && /^example\.org domena bez witryny, tylko usługi/.test(wiersze[2]), wiersze.join(" || "));
  wynik("hierarchia: alias jest doliczony do witryny głównej i nie ma własnego wiersza", /razem z: www\.danaco-nexus\.pl/.test(wiersze[0]) && !wiersze.some((w) => /^www\.danaco-nexus\.pl/.test(w)) && /800/.test(wiersze[0]), wiersze[0]);
  const chipy = await strona.locator('[data-filter-list="odw-hosty"] [data-filter]').allInnerTexts();
  wynik("hierarchia: filtry rodzaju z liczbami: witryny, testowe, techniczne, zaparkowane i bez dziennika", chipy.map((c) => c.replace(/\s+/g, " ")).join("|") === "Witryny (3)|Testowe (1)|Techniczne (1)|Bez dziennika (3)", chipy.join("|"));
  await strona.locator('[data-filter="kategoria.bez-dziennika"]').click();
  const brak = (await hosty.locator("tbody").innerText()).replace(/\s+/g, " ");
  wynik("hierarchia: hosty bez dziennika wymieniają grupę każdego hosta", /bez-ruchu\.example\.pl brak dziennika \(witryna\)/.test(brak) && /autoconfig\.example\.pl brak dziennika \(techniczny\)/.test(brak) && /parkowana\.example\.pl brak dziennika \(zaparkowany\)/.test(brak), brak);
  await strona.locator('[data-filter-list="odw-hosty"] [data-akcja="list-clear"]').first().click();
  const kpi = await strona.locator(BEZ_DATA.metryki + " [data-fact] dt").allTextContents();
  wynik("hierarchia: niepewni są osobną liczbą obok odwiedzin", kpi[0] === "Odwiedziny" && kpi[1] === "Niepewni" && (await strona.locator(BEZ_DATA.metryki + " [data-fact] " + BEZ_DATA.faktTekst).nth(1).innerText()).trim() === "300");
  await odwiedzinyOtworzGrupy(strona);
  const uwaga = await strona.locator("#widok").innerText();
  wynik("hierarchia: zmiana źródła danych (Cloudflare) jest opisana nad liczbami", /Uwaga do porównania okresów \(e-kancelaria\.app, od 7 paź\)[^.]*: Od 7 października witryna jest za Cloudflare/.test(uwaga.replace(/\s+/g, " ")), uwaga.slice(0, 300));
  wynik("hierarchia: próby błędnych adresów robotów są osobno od wizyt robotów", /Skaner podatności/.test(await strona.locator('[data-table="odw-proby"]').innerText()) && /7\s?000/.test(await strona.locator('[data-table="odw-proby"]').innerText())
    && /Wizyty niepewne/.test(await strona.locator("#widok").innerText()) && /Zagraniczne wejście bezpośrednie/.test(await strona.locator('[data-table="odw-niepewni"]').innerText()));
  wynik("hierarchia: kampania Google Ads ma rozbicie na kampanie", /wiosna \(Google Ads\)/.test(await strona.locator('[data-table="odw-kampanie"]').innerText()));
  wynik("hierarchia: nazwa kampanii z kodem HTML jest wyświetlana jako tekst i nie wykonuje skryptu", (await strona.locator('[data-table="odw-kampanie"] script').count()) === 0
    && /<script>window\.__xss=1<\/script> \(Google Ads\)/.test(await strona.locator('[data-table="odw-kampanie"]').innerText()) && (await strona.evaluate(() => window.__xss)) === undefined);
  const przyciski = await strona.locator('[aria-label="Grupa witryn"] button').allTextContents();
  wynik("hierarchia: przełącznik zakresu zawiera grupy techniczne i zaparkowane", przyciski.join("|") === "Witryny|Usługi|Witryny i usługi|Testowe|Techniczne|Zaparkowane", przyciski.join("|"));
  await strona.getByRole("button", { name: "Techniczne", exact: true }).click();
  await stubCzekajNaPytanie(strona, "grupa=techniczne");
  wynik("hierarchia: zakres „Techniczne” trafia do zapytania", /grupa=techniczne/.test(await stubOstatniePytanie("przeglad?")));
  await przejdz(strona, "#/odwiedziny/wizyty");
  await strona.locator('[data-table="odw-wizyty"]').waitFor({ timeout: 8000 });
  const kto = await strona.locator('[aria-label="Kto"] button').allTextContents();
  wynik("hierarchia: lista wizyt ma filtry „Niepewni” i „Próby”", kto.join("|") === "Ludzie|Niepewni|Zalogowani|Roboty|Próby|Wszyscy", kto.join("|"));
  wynik("hierarchia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOdwiedzinWTelefonie(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc: 400 });
  for (const trasa of ["#/odwiedziny", "#/odwiedziny/wizyty", "#/odwiedziny/google", "#/odwiedziny/wizyty/" + encodeURIComponent("danaco-nexus:1")]) {
    await strona.goto(plik("zywa.html", trasa));
    await naZywo(strona);
    await strona.waitForFunction(() => !document.querySelector(BEZ_DATA.loading) && !document.querySelector('[data-stan-zasobu="loading"]') && document.querySelector("#tytul-widoku"), null, { timeout: 8000 });
    await strona.evaluate(() => document.fonts.ready);
    await strona.waitForTimeout(300);
    const przewijanie = await strona.evaluate(() => ({
      szerokosc: document.querySelector("#tresc").scrollWidth, okno: window.innerWidth,
      szeroki: [...document.querySelectorAll("#tresc *")].filter((e) => e.getBoundingClientRect().right > window.innerWidth + 1 && e.getClientRects().length).slice(0, 4).map((e) => e.tagName + "." + e.className),
    }));
    wynik(`telefon ${trasa}: strona nie przewija się w poziomie`, przewijanie.szerokosc <= przewijanie.okno + 1, JSON.stringify(przewijanie));
  }
  await strona.goto(plik("zywa.html", "#/odwiedziny?sekcje=zrodla"));
  await naZywo(strona);
  await strona.locator('[data-table="odw-zrodla"]').waitFor({ timeout: 8000 });
  const zwiniete = await strona.evaluate(() => { const d = document.querySelector("details" + BEZ_DATA.odwiedzinyFiltryZwijane); return d ? { otwarte: d.open, tekst: d.querySelector("summary").textContent, licznik: document.querySelector(BEZ_DATA.metryki).getBoundingClientRect().top } : null; });
  wynik("telefon: filtry są zwinięte w jeden przycisk „Filtry”, a liczby zaczynają się wysoko", !!zwiniete && !zwiniete.otwarte && /^Filtry/.test(zwiniete.tekst) && zwiniete.licznik < 800, JSON.stringify(zwiniete));
  await strona.locator("details" + BEZ_DATA.odwiedzinyFiltryZwijane + " summary").click();
  wynik("telefon: przycisk „Filtry” rozwija okres, grupę i witrynę", (await strona.getByRole("button", { name: "30 dni", exact: true }).isVisible()) && (await strona.locator("#odw-witryna").isVisible()));
  wynik("telefon: tabele zestawień przechodzą w karty", await strona.evaluate(() => getComputedStyle(document.querySelector('[data-table="odw-zrodla"] thead')).position === "absolute" && getComputedStyle(document.querySelector('[data-table="odw-zrodla"] tbody td')).display === "flex"));
  wynik("telefon: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Nagłówek: tematy główne i panel ze wszystkimi stronami ---------- */

// Dziesięć zakładek z rejestru tras (jedno słowo każda); grupy zakładki „Serwery”: Sprzęt, System, Łączność i Bezpieczeństwo.
const NAGLOWEK_TEMATY_PASKA = [["pulpit", "Pulpit"], ["serwery", "Serwery"], ["maintenance", "Utrzymanie"], ["files", "Pliki"], ["witryny", "Witryny"], ["statistics", "Statystyka"], ["office", "Biuro"],
  ["agents", "Agenci"], ["configuration", "Konfiguracja"], ["settings", "Ustawienia"]];
const NAGLOWEK_OBSZARY_SERWERA = ["alarmy", "procesor", "pamiec", "dyski", "uslugi", "zadania", "automatyzacje", "kontenery", "procesy", "maszyny", "siec", "polaczenia", "sesje", "agenci", "kosz", "kopie", "aktualizacje",
  "dostep", "uwierzytelnienia", "konta", "zapora", "dzienniki", "witryny", "danaco-too", "trend", "centrum-napraw", "naprawy"];
const ZRZUT_KATALOG = process.env.DANACO_ZRZUTY || null;
const zrzutZapisz = async (strona, nazwa) => { if (ZRZUT_KATALOG) await strona.screenshot({ path: path.join(ZRZUT_KATALOG, nazwa + ".png") }); };

// Chwile wejścia kursora, otwarcia, wyjścia i zamknięcia panelu mierzone w przeglądarce, bo opóźnienia to dziesiątki milisekund.
const naglowekCzasyPanelu = (strona) => strona.evaluate(() => {
  const gora = document.getElementById("gora");
  const panel = document.getElementById("panel-nawigacji");
  window.__czasyPanelu = { wejscie: null, otwarty: null, wyjscie: null, zamkniety: null };
  gora.addEventListener("pointerenter", () => { window.__czasyPanelu.wejscie = performance.now(); });
  gora.addEventListener("pointerleave", () => { window.__czasyPanelu.wyjscie = performance.now(); });
  new MutationObserver(() => { window.__czasyPanelu[panel.hidden ? "zamkniety" : "otwarty"] = performance.now(); }).observe(panel, { attributes: true, attributeFilter: ["hidden"] });
});
const naglowekUkladPanelu = (strona) => strona.evaluate(() => {
  const panel = document.getElementById("panel-nawigacji");
  const okno = document.documentElement.clientWidth;
  const problemy = [];
  if (document.documentElement.scrollWidth > window.innerWidth) problemy.push("strona " + document.documentElement.scrollWidth + " > " + window.innerWidth);
  if (panel.scrollWidth > panel.clientWidth + 1) problemy.push("panel " + panel.scrollWidth + " > " + panel.clientWidth);
  for (const el of panel.querySelectorAll("*")) {
    if (el.getClientRects().length && el.getBoundingClientRect().right > okno + 1) { problemy.push("poza oknem: " + el.className + " «" + el.textContent.trim().slice(0, 30) + "»"); break; }
  }
  const r = panel.getBoundingClientRect();
  return { problemy, lewy: Math.round(r.left), szerokosc: Math.round(r.width), okno, wysokosc: Math.round(r.height), tlo: getComputedStyle(panel).backgroundColor, animacja: getComputedStyle(panel).animationName };
});

async function scenariuszNaglowka(przegladarka) {
  // Okno wysokie (1300 px): pełna mapa menu ma ok. 860 px, więc kursor „poza nagłówkiem i panelem” leży poniżej niej.
  const { kontekst, strona, bledy } = await otworz(przegladarka, { wysokosc: 1300 });
  const panel = strona.locator("#panel-nawigacji");
  const przycisk = strona.locator("#przycisk-panelu");
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  const serwery = stanBazowy().kolejnosc;
  const [pierwszy, drugi] = serwery;
  const tematy = await strona.evaluate(() => [...document.querySelectorAll("#nawigacja-glowna a")].map((a) => [a.getAttribute("data-temat"), a.firstChild.textContent.trim()]));
  wynik("nagłówek: w pasku tylko zakładki główne w ustalonej kolejności", JSON.stringify(tematy) === JSON.stringify(NAGLOWEK_TEMATY_PASKA), JSON.stringify(tematy));
  wynik("nagłówek: panel jest domyślnie zamknięty, przycisk ma aria-expanded i aria-controls", (await panel.isHidden()) && (await przycisk.getAttribute("aria-expanded")) === "false" && (await przycisk.getAttribute("aria-controls")) === "panel-nawigacji");
  wynik("nagłówek: na pulpicie bieżący jest temat Pulpit", (await strona.locator('#nawigacja-glowna a[aria-current="page"]').allInnerTexts()).map((t) => t.trim().toLowerCase()).join("|") === "pulpit");
  await zrzutZapisz(strona, "naglowek-1366-zamkniety");

  // Najechanie kursorem na pasek wysuwa panel po ok. 150 ms, zjechanie zamyka go po ok. 250 ms.
  await naglowekCzasyPanelu(strona);
  await strona.mouse.move(700, 1100);
  await strona.mouse.move(600, 36);
  await panel.waitFor({ state: "visible", timeout: 3000 });
  const czasy1 = await strona.evaluate(() => window.__czasyPanelu);
  const opoznienieOtwarcia = czasy1.otwarty - czasy1.wejscie;
  wynik("nagłówek: najechanie na pasek wysuwa panel po krótkim opóźnieniu (ok. 150 ms)", opoznienieOtwarcia >= 100 && opoznienieOtwarcia <= 500, Math.round(opoznienieOtwarcia) + " ms");
  wynik("nagłówek: otwarty panel ustawia aria-expanded na true", (await przycisk.getAttribute("aria-expanded")) === "true");
  const uklad = await naglowekUkladPanelu(strona);
  wynik("nagłówek: panel zajmuje całą szerokość okna, ma pełne tło i nie wywołuje przewijania w poziomie", uklad.lewy === 0 && uklad.szerokosc === uklad.okno && !/rgba\(0, 0, 0, 0\)/.test(uklad.tlo) && uklad.problemy.length === 0, JSON.stringify(uklad));
  wynik("nagłówek: pełna mapa mieści się w oknie 1080 px bez własnego przewijania (najwyżej 1008 px pod nagłówkiem)", uklad.wysokosc <= 1008 && await panel.evaluate((el) => el.scrollHeight <= el.clientHeight), uklad.wysokosc + " px");
  await zrzutZapisz(strona, "naglowek-1366-otwarty");

  const tresc = await strona.evaluate(() => ({
    adresy: [...document.querySelectorAll("#panel-nawigacji a[href]")].map((a) => a.getAttribute("href")),
    bezOpisu: [...document.querySelectorAll("#panel-nawigacji " + BEZ_DATA.panelLink)].filter((a) => !a.querySelector(BEZ_DATA.panelLinkOpis).textContent.trim()).map((a) => a.textContent),
    etykiety: [...document.querySelectorAll("#panel-nawigacji h3")].map((e) => e.textContent.trim()),
    naglowki: [...document.querySelectorAll("#panel-nawigacji " + BEZ_DATA.panelTematLink)].map((a) => a.firstChild.textContent.trim()),
    serwery: [...document.querySelectorAll("#panel-nawigacji button[aria-pressed]")].map((b) => [b.querySelector(BEZ_DATA.panelSerwerNazwa).textContent.trim(), b.getAttribute("aria-pressed")]),
  }));
  // „Naprawy”, „Sesje Claude” i „Agenci i konta modelu” nie mają własnych pozycji: są scalone z „Naprawy” (Centrum napraw) i „Sesje” (strona #/sesje); adresy obszarów działają.
  const oczekiwane = [...NAGLOWEK_OBSZARY_SERWERA.filter((o) => !["agenci", "naprawy", "sesje"].includes(o)).map((o) => "#/serwer/" + pierwszy + "/" + o), "#/sesje", "#/serwer/" + pierwszy, "#/serwer/" + pierwszy + "/pliki", "#/serwer/" + pierwszy + "/konfiguracja", "#/dodaj-serwer", "#/", "#/strony",
    "#/odwiedziny", "#/odwiedziny/wizyty", "#/odwiedziny/google", "#/poczta", "#/pomoc", "#/profil", "#/drukarka", "#/zlecenia", "#/koszty", "#/konta-modelu", "#/danaco-config", "#/dostepy", "#/wydania"];
  const brakujace = oczekiwane.filter((a) => !tresc.adresy.includes(a));
  wynik("nagłówek: panel zawiera wszystkie obszary serwera (poza dwoma scalonymi) i pozostałe strony programu", brakujace.length === 0, "brakuje: " + brakujace.join(", "));
  wynik("nagłówek: każda pozycja panelu ma jednozdaniowy opis", tresc.bezOpisu.length === 0, tresc.bezOpisu.join(" | "));
  // Kolejność nagłówków kolumn wynika z układu pełnej mapy w rejestrze tras (`MENU_LAYOUT`), a nie ze stałej listy w teście.
  const rejestr = await import(require("url").pathToFileURL(path.join(__dirname, "..", "..", "template", "common", "route-registry.js")).href);
  const naglowkiMapy = rejestr.MENU_LAYOUT.flat().map((tematId) => rejestr.TOPICS.find((x) => x.id === tematId).label);
  wynik("nagłówek: panel grupuje serwer na Sprzęt, System, Łączność i Bezpieczeństwo, a zakładki mają nagłówki-skróty", ["Sprzęt", "System", "Łączność", "Bezpieczeństwo"].every((g) => tresc.etykiety.includes(g))
    && tresc.naglowki.join("|") === naglowkiMapy.join("|"), JSON.stringify([tresc.etykiety, tresc.naglowki, naglowkiMapy]));
  wynik("nagłówek: wybór serwera w panelu ma wszystkie serwery, domyślnie pierwszy", JSON.stringify(tresc.serwery) === JSON.stringify(serwery.map((n, i) => [n, i === 0 ? "true" : "false"])), JSON.stringify(tresc.serwery));
  wynik("nagłówek: pozycje Sprzętu to procesor, pamięć, dyski i ostatnia godzina", await panel.locator("[data-grupa]", { has: strona.locator("h3", { hasText: /^Sprzęt$/ }) }).locator(BEZ_DATA.panelLinkGora).allInnerTexts().then((t) => t.map((x) => x.trim()).join("|") === "Procesor|Pamięć|Dyski|Ostatnia godzina"));

  // Przejście kursora z paska do panelu nie zamyka go.
  await strona.mouse.move(600, 300, { steps: 6 });
  await strona.waitForTimeout(500);
  wynik("nagłówek: przejście kursora z paska do panelu nie zamyka panelu", await panel.isVisible());

  // Wybór serwera zmienia obszary, ale nie zamyka panelu.
  await panel.locator("button[aria-pressed]", { hasText: drugi }).click();
  const poWyborze = await strona.evaluate(() => [...document.querySelectorAll("#panel-nawigacji a[href]")].map((a) => a.getAttribute("href")));
  wynik("nagłówek: wybór serwera przełącza adresy obszarów i zostawia panel otwarty", poWyborze.includes("#/serwer/" + drugi + "/dyski") && !poWyborze.includes("#/serwer/" + pierwszy + "/dyski") && (await panel.isVisible()) && (await panel.locator("button[aria-pressed=true]").innerText()).includes(drugi));
  wynik("nagłówek: skrót Serwery w pasku prowadzi do serwera wybranego w panelu", (await strona.locator('#nawigacja-glowna a[data-temat="serwery"]').getAttribute("href")) === "#/serwer/" + drugi);

  // Wybór pozycji przechodzi do trasy i zamyka panel.
  await panel.locator('a[href="#/serwer/' + drugi + '/dyski"]').click();
  await panel.waitFor({ state: "hidden", timeout: 3000 });
  await czekajNaTytul(strona, /Dyski/);
  wynik("nagłówek: wybór pozycji przechodzi do trasy i zamyka panel", (await strona.evaluate(() => location.hash)) === "#/serwer/" + drugi + "/dyski" && (await przycisk.getAttribute("aria-expanded")) === "false");
  await strona.waitForTimeout(500);
  wynik("nagłówek: po wyborze pozycji panel nie otwiera się sam, choć kursor jest nad paskiem lub panelem", await panel.isHidden());
  wynik("nagłówek: na stronie obszaru bieżący jest temat Serwery", (await strona.locator('#nawigacja-glowna a[aria-current="page"]').allInnerTexts()).map((t) => t.replace(/\d+$/, "").trim().toLowerCase()).join("|") === "serwery");

  await strona.mouse.move(700, 1100);
  await strona.mouse.move(600, 36);
  await panel.waitFor({ state: "visible", timeout: 3000 });
  wynik("nagłówek: w panelu bieżąca pozycja ma aria-current, a serwer trasy jest wybrany", (await panel.locator('a[aria-current="page"]').evaluateAll((a) => a.map((x) => x.getAttribute("href")))).includes("#/serwer/" + drugi + "/dyski") && (await panel.locator("button[aria-pressed=true]").innerText()).includes(drugi));
  await strona.mouse.move(700, 1200);
  await panel.waitFor({ state: "hidden", timeout: 3000 });
  const czasy2 = await strona.evaluate(() => window.__czasyPanelu);
  const opoznienieZamkniecia = czasy2.zamkniety - czasy2.wyjscie;
  wynik("nagłówek: zjechanie kursorem z nagłówka zamyka panel po krótkim opóźnieniu (ok. 250 ms)", opoznienieZamkniecia >= 200 && opoznienieZamkniecia <= 800, Math.round(opoznienieZamkniecia) + " ms");
  const poZamknieciu = await strona.evaluate(() => ({ display: getComputedStyle(document.getElementById("panel-nawigacji")).display, nad: !!document.elementFromPoint(683, 200).closest("#panel-nawigacji") }));
  wynik("nagłówek: zamknięty panel nie przykrywa treści", poZamknieciu.display === "none" && !poZamknieciu.nad, JSON.stringify(poZamknieciu));

  // Skróty tematów w pasku.
  await strona.locator('#nawigacja-glowna a[data-temat="serwery"]').click();
  await czekajNaTytul(strona, new RegExp(drugi));
  wynik("nagłówek: temat Serwery w pasku jest skrótem do bieżącego serwera", (await strona.evaluate(() => location.hash)) === "#/serwer/" + drugi);
  await strona.locator('#nawigacja-glowna a[data-temat="witryny"]').click();
  await czekajNaTytul(strona, /^Strony i usługi$/);
  wynik("nagłówek: temat Witryny i ruch w pasku prowadzi do stron i ma znacznik niedziałających", (await strona.evaluate(() => location.hash)) === "#/strony" && /1/.test(await strona.locator('#nawigacja-glowna a[data-temat="witryny"]').innerText()));
  await strona.locator('#nawigacja-glowna a[data-temat="pulpit"]').click();
  await czekajNaTytul(strona, /./);
  wynik("nagłówek: temat Pulpit w pasku prowadzi na pulpit", (await strona.evaluate(() => location.hash)) === "#/");
  await strona.mouse.move(700, 1100);
  await strona.waitForTimeout(500);

  // Klawiatura: strzałka w dół na temacie otwiera panel w jego kolumnie, Esc zamyka i oddaje fokus.
  await strona.locator('#nawigacja-glowna a[data-temat="office"]').focus();
  await strona.keyboard.press("ArrowDown");
  await panel.waitFor({ state: "visible", timeout: 3000 });
  wynik("nagłówek: strzałka w dół na zakładce otwiera panel i ustawia fokus w jej kolumnie", await strona.evaluate(() => { const k = document.activeElement.closest("[data-temat]"); return !!k && k.getAttribute("data-temat") === "office" && document.getElementById("panel-nawigacji").contains(document.activeElement); }));
  await strona.keyboard.press("Escape");
  wynik("nagłówek: Esc zamyka panel i oddaje fokus na zakładkę, z której go otwarto", (await panel.isHidden()) && (await strona.evaluate(() => document.activeElement.getAttribute("data-temat"))) === "office" && (await przycisk.getAttribute("aria-expanded")) === "false");
  await przycisk.focus();
  await strona.keyboard.press("Enter");
  await panel.waitFor({ state: "visible", timeout: 3000 });
  const pierwszyFokus = await strona.evaluate(() => document.activeElement.getAttribute("href"));
  await strona.keyboard.press("Tab");
  const drugiFokus = await strona.evaluate(() => ({ href: document.activeElement.getAttribute("href"), wPanelu: document.getElementById("panel-nawigacji").contains(document.activeElement) }));
  wynik("nagłówek: Enter na przycisku otwiera panel, a Tab przechodzi po jego pozycjach", (await przycisk.getAttribute("aria-expanded")) === "true" && !!pierwszyFokus && drugiFokus.wPanelu && drugiFokus.href !== pierwszyFokus, pierwszyFokus + " -> " + drugiFokus.href);
  await strona.keyboard.press("Escape");
  wynik("nagłówek: Esc po otwarciu przyciskiem oddaje fokus przyciskowi", (await panel.isHidden()) && (await strona.evaluate(() => document.activeElement.id)) === "przycisk-panelu");
  await strona.keyboard.press("Enter");
  await panel.waitFor({ state: "visible", timeout: 3000 });
  await panel.locator("a[href]").last().focus();
  await strona.keyboard.press("Tab");
  wynik("nagłówek: Tab za ostatnią pozycją wyprowadza z panelu i zamyka go", await panel.isHidden());

  // Kliknięcie poza nagłówkiem zamyka panel otwarty przyciskiem; przycisk działa też jako przełącznik.
  await przycisk.click();
  await panel.waitFor({ state: "visible", timeout: 3000 });
  await strona.mouse.move(700, 1100);
  await strona.waitForTimeout(500);
  wynik("nagłówek: panel otwarty przyciskiem nie zamyka się po zjechaniu kursorem", await panel.isVisible());
  await strona.evaluate(() => document.getElementById("tresc").click());
  wynik("nagłówek: kliknięcie poza nagłówkiem zamyka panel", await panel.isHidden());
  await przycisk.click();
  await panel.waitFor({ state: "visible", timeout: 3000 });
  await przycisk.click();
  wynik("nagłówek: przycisk działa jak przełącznik", await panel.isHidden());

  await strona.mouse.move(700, 1100);
  await strona.locator("#logo").hover();
  await panel.waitFor({ state: "visible", timeout: 3000 });
  await strona.keyboard.press("Escape");
  wynik("nagłówek: Esc zamyka także panel otwarty najechaniem", await panel.isHidden());
  // Najechanie na przyciski po prawej (odśwież, wyloguj, stan) nie otwiera panelu; logo i pasek tematów tak.
  await strona.mouse.move(700, 1100);
  const odswiez = await strona.locator("#przycisk-odswiez").boundingBox();
  await strona.mouse.move(odswiez.x + odswiez.width / 2, odswiez.y + odswiez.height / 2, { steps: 4 });
  await strona.mouse.move(odswiez.x + 3 + odswiez.width / 2, odswiez.y + odswiez.height / 2, { steps: 4 });
  await strona.waitForTimeout(500);
  wynik("nagłówek: najechanie na przyciski po prawej nie otwiera panelu", await panel.isHidden());
  const temat = await strona.locator('#nawigacja-glowna a[data-temat="office"]').boundingBox();
  await strona.mouse.move(temat.x + temat.width / 2, temat.y + temat.height / 2, { steps: 6 });
  await panel.waitFor({ state: "visible", timeout: 3000 });
  wynik("nagłówek: dojechanie z przycisków po prawej na pasek tematów otwiera panel", true);
  await strona.mouse.move(700, 1200);
  await panel.waitFor({ state: "hidden", timeout: 3000 });

  // Dostępność: tematy i grupy jako nagłówki, sekcje z nazwami, opis pozycji poza nazwą linku.
  await przycisk.click();
  await panel.waitFor({ state: "visible", timeout: 3000 });
  const dostepnosc = await strona.evaluate(() => {
    const p = document.getElementById("panel-nawigacji");
    const ids = [...p.querySelectorAll("[id]")].map((e) => e.id);
    return {
      naglowki: [...p.querySelectorAll("h2, h3")].map((n) => n.tagName.toLowerCase() + ":" + n.textContent.trim().replace(/\d+$/, "")),
      landmarkiTematow: p.querySelectorAll("section").length,
      grupyBezNazwy: [...p.querySelectorAll('[role="group"]')].filter((g) => !document.getElementById(g.getAttribute("aria-labelledby"))).length,
      opisyZleOdwolane: [...p.querySelectorAll("a" + BEZ_DATA.panelLink)].filter((a) => { const d = document.getElementById(a.getAttribute("aria-describedby")); return !d || !d.textContent.trim(); }).length,
      powtorzoneId: ids.length - new Set(ids).size,
    };
  });
  wynik("nagłówek: zakładki (h2) i grupy (h3) panelu są nagłówkami, zakładki nie są dodatkowymi landmarkami, grupy mają nazwy, opisy i identyfikatory są poprawne",
    dostepnosc.naglowki.filter((n) => n.startsWith("h2:")).length === 10 && ["h3:Serwer", "h3:Sprzęt", "h3:System", "h3:Łączność", "h3:Bezpieczeństwo"].every((n) => dostepnosc.naglowki.includes(n))
    && dostepnosc.landmarkiTematow === 0 && dostepnosc.grupyBezNazwy === 0 && dostepnosc.opisyZleOdwolane === 0 && dostepnosc.powtorzoneId === 0, JSON.stringify(dostepnosc));
  wynik("nagłówek: nazwa linku pozycji to sam tytuł, a opis jest opisem dostępnościowym", (await panel.getByRole("link", { name: "Dyski", exact: true }).count()) === 1
    && (await panel.getByRole("link", { name: "Dyski", exact: true }).first().getAttribute("aria-describedby")) !== null);
  const strony = await strona.evaluate(() => {
    const a = [...document.querySelectorAll("#panel-nawigacji a" + BEZ_DATA.panelLink)].find((x) => x.getAttribute("href") === "#/strony");
    const t = a.querySelector(BEZ_DATA.panelLinkGora);
    const tytul = t.firstChild;
    const r = document.createRange();
    r.selectNodeContents(tytul);
    return { tytulPrawy: Math.round(r.getBoundingClientRect().right), znacznikLewy: Math.round(t.querySelector(BEZ_DATA.znacznikLiczby).getBoundingClientRect().left) };
  });
  wynik("nagłówek: znacznik przy pozycji Strony leży tuż obok tytułu", strony.znacznikLewy - strony.tytulPrawy < 24, JSON.stringify(strony));
  const sumaPlakietek = await strona.evaluate(() => [...document.querySelectorAll("#panel-nawigacji button[aria-pressed] " + BEZ_DATA.znacznikLiczby)].reduce((a, e) => a + (e.textContent === "!" ? 1 : Number(e.textContent)), 0));
  wynik("nagłówek: plakietka tematu Serwery to suma plakietek serwerów w panelu", Number(await strona.locator('#nawigacja-glowna a[data-temat="serwery"] ' + BEZ_DATA.znacznikLiczby).innerText()) === sumaPlakietek && sumaPlakietek > 0, String(sumaPlakietek));

  // Ctrl i inne modyfikatory nie zamykają panelu; wybór serwera bez przejścia nie zmienia skrótu po zamknięciu.
  await strona.evaluate(() => document.addEventListener("click", (e) => e.preventDefault(), { once: true }));
  await panel.locator('a[href="#/serwer/' + pierwszy + '/dyski"]').dispatchEvent("click", { ctrlKey: true, bubbles: true, cancelable: true });
  wynik("nagłówek: kliknięcie pozycji z Ctrl nie zamyka panelu", await panel.isVisible());
  await panel.locator("button[aria-pressed]", { hasText: drugi }).click();
  await strona.keyboard.press("Escape");
  wynik("nagłówek: wybór serwera w panelu bez przejścia nie zmienia skrótu Serwery po zamknięciu", (await panel.isHidden()) && (await strona.locator('#nawigacja-glowna a[data-temat="serwery"]').getAttribute("href")) === "#/serwer/" + pierwszy);
  wynik("nagłówek: brak błędów skryptu (kursor i klawiatura)", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();

  for (const schemat of ["light", "dark"]) {
    const ctx = await otworz(przegladarka, { schemat });
    await ctx.strona.goto(plik("zywa.html", "#/serwer/" + pierwszy + "/uslugi"));
    await naZywo(ctx.strona);
    await ctx.strona.locator("#przycisk-panelu").click();
    await ctx.strona.locator("#panel-nawigacji").waitFor({ state: "visible" });
    const u = await naglowekUkladPanelu(ctx.strona);
    // Kontrast liczy się dopiero po zakończeniu animacji wejścia, bo w jej trakcie panel jest półprzezroczysty.
    await ctx.strona.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished)));
    wynik(`nagłówek (${schemat === "dark" ? "system ciemny" : "system jasny"}): panel bez przepełnienia, z pełnym tłem i animacją wejścia`, u.problemy.length === 0 && !/rgba\(0, 0, 0, 0\)/.test(u.tlo) && u.animacja === "panel-wejscie", JSON.stringify(u));
    await zrzutZapisz(ctx.strona, "naglowek-1366-" + schemat);
    const axe = zrodloAxe();
    if (axe !== null) {
      await ctx.strona.evaluate(axe);
      const naruszenia = await ctx.strona.evaluate(async () => {
        const w = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } });
        return w.violations.map((v) => `${v.id} (${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")})`);
      });
      wynik(`nagłówek (${schemat === "dark" ? "system ciemny" : "system jasny"}): otwarty panel bez naruszeń axe-core`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await ctx.kontekst.close();
  }

  const ruch = await otworz(przegladarka, { ruch: "reduce" });
  await ruch.strona.goto(plik("zywa.html", "#/"));
  await naZywo(ruch.strona);
  await ruch.strona.locator("#przycisk-panelu").click();
  await ruch.strona.locator("#panel-nawigacji").waitFor({ state: "visible" });
  wynik("nagłówek: przy ograniczonym ruchu panel pojawia się bez animacji", (await naglowekUkladPanelu(ruch.strona)).animacja === "none");
  await ruch.kontekst.close();

  // Telefon: panel jako pełnoekranowa lista ze zwijanymi grupami.
  const tel = await otworz(przegladarka, { szerokosc: 400, wysokosc: 800, dotyk: true });
  const p2 = tel.strona.locator("#panel-nawigacji");
  const przycisk2 = tel.strona.locator("#przycisk-panelu");
  await tel.strona.goto(plik("zywa.html", "#/"));
  await naZywo(tel.strona);
  wynik("nagłówek (400 px): pasek tematów jest ukryty, a przycisk panelu widoczny", (await tel.strona.locator("#nawigacja-glowna").isHidden()) && (await przycisk2.isVisible()));
  await przycisk2.tap();
  await p2.waitFor({ state: "visible" });
  const u2 = await naglowekUkladPanelu(tel.strona);
  wynik("nagłówek (400 px): dotknięcie przycisku otwiera panel na cały ekran bez przewijania w poziomie", (await przycisk2.getAttribute("aria-expanded")) === "true" && u2.problemy.length === 0 && u2.szerokosc === 400 && u2.wysokosc >= 800 - 60 - 2, JSON.stringify(u2));
  const przyciskiTematow = tel.strona.locator(BEZ_DATA.panelTematPrzycisk);
  wynik("nagłówek (400 px): zakładki z podstronami to zwijane grupy (akordeon), Pulpit to zwykła pozycja", (await przyciskiTematow.count()) === 9 && (await p2.locator("[data-temat] > a").allInnerTexts()).length === 1);
  const stanGrup = () => przyciskiTematow.evaluateAll((b) => b.map((x) => x.getAttribute("aria-expanded")).join(","));
  const ROZWINIETE = (...numery) => Array.from({ length: 9 }, (_, i) => (numery.includes(i) ? "true" : "false")).join(",");
  wynik("nagłówek (400 px): domyślnie rozwinięta jest grupa Serwery", (await stanGrup()) === ROZWINIETE(0) && (await p2.getByRole("link", { name: /^Dyski/ }).isVisible()) && !(await p2.getByRole("link", { name: /^Strony/ }).isVisible()));
  await zrzutZapisz(tel.strona, "naglowek-400-otwarty");
  await przyciskiTematow.nth(3).tap();
  wynik("nagłówek (400 px): dotknięcie nagłówka grupy rozwija ją", (await stanGrup()) === ROZWINIETE(0, 3) && (await p2.getByRole("link", { name: /^Strony/ }).isVisible()));
  await przyciskiTematow.nth(3).tap();
  await przyciskiTematow.nth(0).tap();
  wynik("nagłówek (400 px): ponowne dotknięcie zwija grupę", (await stanGrup()) === ROZWINIETE() && !(await p2.getByRole("link", { name: /^Dyski/ }).isVisible()));
  await przyciskiTematow.nth(0).tap();
  await zrzutZapisz(tel.strona, "naglowek-400-serwery");
  const wTele = await naglowekUkladPanelu(tel.strona);
  wynik("nagłówek (400 px): rozwinięta grupa Serwery mieści się bez przewijania w poziomie", wTele.problemy.length === 0, JSON.stringify(wTele));
  await p2.getByRole("link", { name: /^Dyski/ }).tap();
  await p2.waitFor({ state: "hidden", timeout: 3000 });
  wynik("nagłówek (400 px): dotknięcie pozycji przechodzi do trasy i zamyka panel", (await tel.strona.evaluate(() => location.hash)) === "#/serwer/" + pierwszy + "/dyski");
  await przycisk2.tap();
  await p2.waitFor({ state: "visible" });
  await przycisk2.tap();
  wynik("nagłówek (400 px): dotknięcie przycisku zamyka otwarty panel", await p2.isHidden());
  wynik("nagłówek (400 px): brak błędów skryptu", tel.bledy.length === 0, JSON.stringify(tel.bledy));
  await tel.kontekst.close();

  // Ekran dotykowy z szerokim oknem: dotknięcie tematu w pasku tylko otwiera panel, a nagłówek kolumny prowadzi do skrótu.
  const tablet = await otworz(przegladarka, { szerokosc: 1366, wysokosc: 900, dotyk: true });
  const p3 = tablet.strona.locator("#panel-nawigacji");
  await tablet.strona.goto(plik("zywa.html", "#/"));
  await naZywo(tablet.strona);
  const bezNajechania = await tablet.strona.evaluate(() => window.matchMedia("(hover: none)").matches);
  if (bezNajechania) {
    await tablet.strona.locator('#nawigacja-glowna a[data-temat="witryny"]').tap();
    await p3.waitFor({ state: "visible" });
    wynik("nagłówek (ekran dotykowy 1366 px): dotknięcie tematu w pasku otwiera panel zamiast przechodzić", (await tablet.strona.evaluate(() => location.hash)) === "#/");
    await tablet.strona.locator('#nawigacja-glowna a[data-temat="witryny"]').tap();
    wynik("nagłówek (ekran dotykowy 1366 px): kolejne dotknięcie zamyka panel", await p3.isHidden());
    await tablet.strona.locator('#nawigacja-glowna a[data-temat="witryny"]').tap();
    await p3.waitFor({ state: "visible" });
    await p3.locator(BEZ_DATA.panelTematLink, { hasText: "Witryny" }).tap();
    await czekajNaTytul(tablet.strona, /Strony/);
    wynik("nagłówek (ekran dotykowy 1366 px): nagłówek zakładki jest skrótem do jej strony głównej", (await tablet.strona.evaluate(() => location.hash)) === "#/strony" && (await p3.isHidden()));
  } else {
    console.log("POMIN  nagłówek: emulacja dotyku nie ustawia hover: none, pominięto sprawdzenie dotknięcia w szerokim oknie");
  }
  wynik("nagłówek (ekran dotykowy 1366 px): brak błędów skryptu", tablet.bledy.length === 0, JSON.stringify(tablet.bledy));
  await tablet.kontekst.close();

  // Progi nagłówka liczą się od jego szerokości: pełny pasek od 1330 px, wariant kompaktowy od 1024 px, a otwarty panel asystenta zawęża nagłówek.
  // Dziesięć zakładek mieści się bez przewijania od 1220 px (w tym w 1366 px); węższy pasek przewija się poziomo, ale zakładki zostają w jednym wierszu.
  const opisProgow = async (strona) => strona.evaluate(() => {
    const widoczny = (el) => el.getClientRects().length > 0 && getComputedStyle(el).display !== "none";
    const nav = document.getElementById("nawigacja-glowna");
    const linki = [...nav.querySelectorAll("a")].filter(widoczny);
    const witryny = nav.querySelector('[data-temat="witryny"]');
    const tekstStanu = document.querySelector("#stan-polaczenia " + BEZ_DATA.stanTekst);
    return {
      gora: Math.round(document.getElementById("gora").getBoundingClientRect().width), tematy: linki.length, przepelnienie: nav.scrollWidth - nav.clientWidth,
      wiersze: new Set(linki.map((a) => Math.round(a.getBoundingClientRect().top))).size,
      witryny: witryny ? witryny.innerText.replace(/\d+$/, "").trim() : null, tekstStanuWidoczny: !!tekstStanu && tekstStanu.getBoundingClientRect().width > 2,
    };
  });
  for (const szerokosc of [1024, 1100, 1219, 1279, 1280, 1329, 1330, 1366, 1399, 1449, 1450, 1920]) {
    const ctx = await otworz(przegladarka, { szerokosc });
    await ctx.strona.goto(plik("zywa.html", "#/"));
    await naZywo(ctx.strona);
    // Zwykły stan połączenia: od 1366 px dziesięć zakładek mieści się w pasku bez przewijania.
    const zwykly = await opisProgow(ctx.strona);
    wynik(`nagłówek (${szerokosc} px): dziesięć zakładek w jednym wierszu${szerokosc >= 1220 ? " i bez przewijania paska" : " (węższy pasek się przewija)"}`, zwykly.tematy === 10 && zwykly.wiersze === 1 && (szerokosc < 1220 || zwykly.przepelnienie <= 0), JSON.stringify(zwykly));
    // Najdłuższy napis stanu połączenia, żeby sprawdzić najgorszy przypadek (po minucie przebiegu strona sama pokazuje „Dane nieaktualne”): bez nakładania, pasek w razie potrzeby się przewija.
    await ctx.strona.evaluate(() => { document.querySelector("#stan-polaczenia " + BEZ_DATA.stanTekst).textContent = "Dane nieaktualne"; });
    const o = await opisProgow(ctx.strona);
    const problemy = await ctx.strona.evaluate(ukladProblemy);
    const kompaktowy = szerokosc < 1330;
    wynik(`nagłówek (${szerokosc} px): dziesięć zakładek w jednym wierszu, bez nakładania, ${kompaktowy ? "wariant kompaktowy" : "pełny wariant"}`,
      o.tematy === 10 && o.wiersze === 1 && problemy.length === 0 && o.witryny.toLowerCase() === "witryny" && o.tekstStanuWidoczny === (szerokosc >= 1450), JSON.stringify({ o, problemy }));
    const wyrownanie = await ctx.strona.evaluate(() => ({ logo: Math.round(document.querySelector("#logo").getBoundingClientRect().left), tresc: Math.round((() => { const o = document.querySelector("#widok " + BEZ_DATA.opakowanie); return o.getBoundingClientRect().left + parseFloat(getComputedStyle(o).paddingLeft); })()) }));
    wynik(`nagłówek (${szerokosc} px): logo leży w osi lewej krawędzi treści strony`, Math.abs(wyrownanie.logo - wyrownanie.tresc) <= 1, JSON.stringify(wyrownanie));
    if ([1024, 1280, 1366].includes(szerokosc)) await zrzutZapisz(ctx.strona, "naglowek-zamkniety-" + szerokosc);
    await ctx.kontekst.close();
  }
  const waski = await otworz(przegladarka, { szerokosc: 1000 });
  await waski.strona.goto(plik("zywa.html", "#/"));
  await naZywo(waski.strona);
  wynik("nagłówek (1000 px): poniżej 1024 px zostaje tylko przycisk panelu", (await opisProgow(waski.strona)).tematy === 0 && (await waski.strona.locator("#przycisk-panelu").isVisible()));
  await waski.kontekst.close();

  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, zadania: "ok", kosz: null, edytor: null, odwiedziny: "ok", google: "ok", odwiedzinyOpoznienie_ms: 0, poczta: null, porzadek: "ok", zarzadzanie: "ok", zapora: "ok", asystent: "ok", asystent_odpowiedz: "zwykla", sesja: "ok" });
  const asyst = await otworz(przegladarka);
  await asyst.strona.goto(plik("zywa.html", "#/"));
  await naZywo(asyst.strona);
  await asyst.strona.locator("#przycisk-asystent").waitFor({ state: "visible", timeout: 10000 });
  await asyst.strona.locator("#przycisk-asystent").click();
  await asyst.strona.waitForFunction(() => document.body.classList.contains("assistant-panel-otwarty") && document.getElementById("gora").getBoundingClientRect().width < 1024, null, { timeout: 5000 });
  await asyst.strona.waitForTimeout(500);
  const zAsystentem = await opisProgow(asyst.strona);
  const nakladanie = await asyst.strona.evaluate(ukladProblemy);
  const przyciski = await asyst.strona.evaluate(() => ["przycisk-asystent", "przycisk-wyloguj", "przycisk-odswiez", "przycisk-panelu"].map((idp) => {
    const el = document.getElementById(idp);
    const r = el.getBoundingClientRect();
    const nad = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return [idp, !!nad && el.contains(nad)];
  }));
  wynik("nagłówek (1366 px, otwarty panel asystenta): nagłówek ma poniżej 1024 px, tematy ustępują, a przyciski są klikalne i nie nakładają się", zAsystentem.tematy === 0 && nakladanie.length === 0 && przyciski.every((x) => x[1]), JSON.stringify({ zAsystentem, nakladanie, przyciski }));
  await zrzutZapisz(asyst.strona, "naglowek-1366-z-asystentem");
  const axeAsyst = zrodloAxe();
  if (axeAsyst !== null) {
    await asyst.strona.evaluate(axeAsyst);
    const naruszeniaAsyst = await asyst.strona.evaluate(async () => {
      const w = await window.axe.run(document.getElementById("gora"), { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } });
      return w.violations.map((v) => `${v.id} (${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")})`);
    });
    wynik("nagłówek (1366 px, otwarty panel asystenta): nagłówek bez naruszeń axe-core, w tym rozmiaru celu", naruszeniaAsyst.length === 0, naruszeniaAsyst.join("; "));
  }
  await asyst.strona.locator("#przycisk-panelu").click();
  await asyst.strona.locator("#panel-nawigacji").waitFor({ state: "visible", timeout: 3000 });
  const ukladZAsystentem = await naglowekUkladPanelu(asyst.strona);
  wynik("nagłówek (1366 px, otwarty panel asystenta): panel stron otwiera się przyciskiem i nie wychodzi poza okno", ukladZAsystentem.problemy.length === 0, JSON.stringify(ukladZAsystentem));
  await asyst.strona.keyboard.press("Escape");
  wynik("nagłówek (1366 px, otwarty panel asystenta): brak błędów skryptu", asyst.bledy.length === 0, JSON.stringify(asyst.bledy));
  await asyst.kontekst.close();

  // Tryb głosowy asystenta: panel boczny się chowa, nagłówek liczy miejsce od pełnej szerokości, a pływające okno nie zasłania nagłówka ani panelu stron.
  const przyciskiNaglowka = (strona) => strona.evaluate(() => ["przycisk-asystent", "przycisk-wyloguj", "przycisk-odswiez", "przycisk-panelu"].map((idp) => {
    const el = document.getElementById(idp);
    const r = el.getBoundingClientRect();
    const nad = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return [idp, !!nad && el.contains(nad)];
  }));
  const oknoPodNaglowkiem = (strona) => strona.evaluate(() => {
    const k = document.getElementById("asystent-karta").getBoundingClientRect();
    return { gora: Math.round(k.top), dolNaglowka: Math.ceil(document.getElementById("gora").getBoundingClientRect().bottom), szer: Math.round(k.width) };
  });
  const glos = await otworz(przegladarka);
  await glos.strona.goto(plik("zywa.html", "#/"));
  await naZywo(glos.strona);
  await glos.strona.locator("#przycisk-asystent").waitFor({ state: "visible", timeout: 10000 });
  await glos.strona.locator("#przycisk-asystent").click();
  await glos.strona.locator("[data-asystent-tryb-glosowy]").click();
  await glos.strona.locator("#asystent-karta").waitFor({ state: "visible", timeout: 5000 });
  await glos.strona.waitForTimeout(500);
  const wTrybieGlosowym = await opisProgow(glos.strona);
  const naglowekGlos = await glos.strona.evaluate(() => ({ szer: Math.round(document.getElementById("gora").getBoundingClientRect().width), okno: document.documentElement.clientWidth, panel: document.body.classList.contains("assistant-panel-otwarty"), dopelnienie: parseFloat(getComputedStyle(document.body).paddingRight) }));
  wynik("nagłówek (1366 px, tryb głosowy): panel boczny nie zabiera miejsca, nagłówek ma całą szerokość i dziesięć zakładek, bez nakładania", !naglowekGlos.panel && naglowekGlos.dopelnienie === 0 && naglowekGlos.szer === naglowekGlos.okno && wTrybieGlosowym.tematy === 10 && (await glos.strona.evaluate(ukladProblemy)).length === 0, JSON.stringify({ naglowekGlos, wTrybieGlosowym }));
  wynik("nagłówek (1366 px, tryb głosowy): przyciski nagłówka są klikalne, a okno kontekstu leży pod nagłówkiem", (await przyciskiNaglowka(glos.strona)).every((x) => x[1]) && (await oknoPodNaglowkiem(glos.strona)).gora >= (await oknoPodNaglowkiem(glos.strona)).dolNaglowka);
  await zrzutZapisz(glos.strona, "naglowek-1366-tryb-glosowy");
  for (let i = 0; i < 3; i += 1) await glos.strona.locator("#asystent-karta [data-asystent-przypnij]").click();
  const wRogu = await oknoPodNaglowkiem(glos.strona);
  wynik("nagłówek (1366 px, tryb głosowy): okno przypięte w prawym górnym rogu zostaje pod nagłówkiem i nie zasłania jego przycisków", wRogu.gora >= wRogu.dolNaglowka && wRogu.gora - wRogu.dolNaglowka <= 12 && (await przyciskiNaglowka(glos.strona)).every((x) => x[1]), JSON.stringify(wRogu));
  await zrzutZapisz(glos.strona, "naglowek-1366-tryb-glosowy-prawy-gorny");
  await glos.strona.locator("#przycisk-panelu").click();
  await glos.strona.locator("#panel-nawigacji").waitFor({ state: "visible", timeout: 3000 });
  wynik("nagłówek (1366 px, tryb głosowy): panel stron otwiera się nad oknem, mieści się w oknie i go zasłania", (await naglowekUkladPanelu(glos.strona)).problemy.length === 0 && await glos.strona.evaluate(() => {
    const k = document.getElementById("asystent-karta").getBoundingClientRect();
    const nad = document.elementFromPoint(k.left + k.width / 2, k.top + 24);
    return !!nad && !!nad.closest("#panel-nawigacji");
  }));
  await glos.strona.keyboard.press("Escape");
  const axeGlos = zrodloAxe();
  if (axeGlos !== null) {
    await glos.strona.evaluate(axeGlos);
    const naruszeniaGlos = await glos.strona.evaluate(async () => {
      const w = await window.axe.run(document.getElementById("gora"), { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } });
      return w.violations.map((v) => `${v.id} (${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")})`);
    });
    wynik("nagłówek (1366 px, tryb głosowy): nagłówek bez naruszeń axe-core", naruszeniaGlos.length === 0, naruszeniaGlos.join("; "));
  }
  wynik("nagłówek (1366 px, tryb głosowy): brak błędów skryptu", glos.bledy.length === 0, JSON.stringify(glos.bledy));
  await glos.kontekst.close();

  const glosTel = await otworz(przegladarka, { szerokosc: 400, wysokosc: 800, dotyk: true });
  await glosTel.strona.goto(plik("zywa.html", "#/"));
  await naZywo(glosTel.strona);
  await glosTel.strona.locator("#przycisk-asystent").tap();
  await glosTel.strona.locator("[data-asystent-tryb-glosowy]").tap();
  await glosTel.strona.locator("#asystent-karta").waitFor({ state: "visible", timeout: 5000 });
  const pasek = await oknoPodNaglowkiem(glosTel.strona);
  const przewiniecieTel = await glosTel.strona.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  wynik("nagłówek (400 px, tryb głosowy): okno jest paskiem u dołu pod nagłówkiem, a przyciski nagłówka są klikalne i się nie nakładają", pasek.szer === 400 && pasek.gora > pasek.dolNaglowka && przewiniecieTel <= 0 && (await przyciskiNaglowka(glosTel.strona)).every((x) => x[1]) && (await glosTel.strona.evaluate(ukladProblemy)).length === 0, JSON.stringify({ pasek, przewiniecieTel }));
  await zrzutZapisz(glosTel.strona, "naglowek-400-tryb-glosowy");
  await glosTel.kontekst.close();

  // Przemiatanie szerokości okna 1000–2000 px bez asystenta i z panelem asystenta w najwęższej, domyślnej i najszerszej postaci:
  // żaden element nagłówka nie może się nakładać ani wychodzić poza ekran, a zakładki w pasku zostają w jednym wierszu (pasek, gdy nie mieści zakładek, przewija się).
  const szerokosciPanelu = [null, 320, 400, 720];
  const wazne = [1440, 1680, 1700, 1920];
  const przemiatane = [...new Set([...Array.from({ length: 26 }, (_, i) => 1000 + i * 40), ...wazne])].sort((x, y) => x - y);
  for (const panelAsystenta of szerokosciPanelu) {
    const sw = await otworz(przegladarka, { szerokosc: 1000, wysokosc: 900 });
    await sw.strona.goto(plik("zywa.html", "#/"));
    await naZywo(sw.strona);
    if (panelAsystenta !== null) {
      await sw.strona.locator("#przycisk-asystent").waitFor({ state: "visible", timeout: 10000 });
      await sw.strona.locator("#przycisk-asystent").click();
      await sw.strona.waitForFunction(() => document.body.classList.contains("assistant-panel-otwarty"), null, { timeout: 5000 });
      await sw.strona.evaluate((px) => document.documentElement.style.setProperty("--asystent-szerokosc", px + "px"), panelAsystenta);
      if (panelAsystenta === 400) for (const sz of [1440, 1680]) { await sw.strona.setViewportSize({ width: sz, height: 900 }); await zrzutZapisz(sw.strona, "naglowek-" + sz + "-z-asystentem"); }
    }
    // Najgorszy przypadek: najdłuższy napis stanu i trzycyfrowe plakietki w pasku.
    await sw.strona.evaluate(() => {
      document.querySelector("#stan-polaczenia " + BEZ_DATA.stanTekst).textContent = "Dane nieaktualne";
      for (const z of document.querySelectorAll("#nawigacja-glowna " + BEZ_DATA.znacznikLiczby)) z.textContent = "100";
    });
    const zle = [];
    for (const szerokosc of przemiatane) {
      await sw.strona.setViewportSize({ width: szerokosc, height: 900 });
      const wynikUkladu = (await sw.strona.evaluate(ukladProblemy)).filter((x) => /nagłówk/.test(x));
      const opis = await opisProgow(sw.strona);
      if (wynikUkladu.length || (opis.tematy > 0 && opis.wiersze !== 1)) zle.push(szerokosc + " (nagłówek " + opis.gora + "): " + wynikUkladu.concat(opis.wiersze !== 1 && opis.tematy > 0 ? ["zakładki w " + opis.wiersze + " wierszach"] : []).join(", "));
    }
    wynik(`nagłówek: brak nakładania i łamania zakładek w przemiataniu 1000–2000 px, ${panelAsystenta === null ? "bez asystenta" : "panel asystenta " + panelAsystenta + " px"}`, zle.length === 0, zle.slice(0, 4).join(" | "));
    await sw.kontekst.close();
  }
}

async function czekajNaSerwerProbny() {
  for (let proba = 0; proba < 50; proba += 1) {
    try {
      await licznik();
      return;
    } catch {
      await new Promise((gotowe) => setTimeout(gotowe, 100));
    }
  }
  throw new Error("Serwer próbny API nie odpowiedział w ciągu 5 sekund.");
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
    await czekajNaSerwerProbny();
    const wszystkie = { scenariuszOffline, scenariuszTrasZPliku, scenariuszTrasNaZywo, scenariuszPrzejsc, scenariuszPokazWiecej, scenariuszUkladu, scenariuszUkladuWaskiego, scenariuszUkladuSzerokiego, scenariuszKrojow, scenariuszDymkowIKlawiatury, scenariuszOkienNaprawy, scenariuszZarzadzaniaUslugami, scenariuszLogowania, scenariuszBlokadyHasla, scenariuszProfiluIResetu, scenariuszKluczaDostepu, scenariuszTelefonu, scenariuszDodawaniaSerwera, scenariuszUprawnien, scenariuszUprawnienWTelefonie, scenariuszEdytora, scenariuszEdytoraBezPakietu, scenariuszEdytoraDostepnosci, scenariuszEdytoraPoprawek, scenariuszEdytoraWTelefonie, scenariuszKosza, scenariuszKoszaWielu, scenariuszKoszaWyscigu, scenariuszKoszaPustegoIBezKosza, scenariuszKoszaWTelefonie, scenariuszKopiiPunktow, scenariuszKopiiBledowIWygasniecia, scenariuszKopiiBezMiejscaIBezPolaczenia, scenariuszKopiiWTelefonie, scenariuszOkienKazdejNaprawy, scenariuszRestartuSerwera, scenariuszPorzadkuProcesow, scenariuszOpisuUslugISesji, scenariuszZadan, scenariuszAktualizacji, scenariuszWylaczonegoSerwera, scenariuszDostepu, scenariuszKont, scenariuszZapory, scenariuszDziennikow, scenariuszKontenerow, scenariuszWitryn, scenariuszDyskow, scenariuszDanychZatrutych, scenariuszDanychNiepelnych, scenariuszOdpornosci, scenariuszOdpornosciDalszej, scenariuszOdwiedzin, scenariuszOdwiedzinWizyt, scenariuszOdwiedzinGoogle, scenariuszOdwiedzinStanow, scenariuszOdwiedzinWTelefonie, scenariuszOdwiedzinHierarchii, scenariuszDostepnosc, scenariuszStron, scenariuszStronBezAwarii, scenariuszPoczty, scenariuszKontaPoczty, scenariuszSkrzynkiPoczty, scenariuszPrzekazywaniaPoczty, scenariuszBledowPoczty, scenariuszPocztyWTelefonieIDostepnosci, scenariuszOdwiedzinEksportu, scenariuszNaglowka };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, zadania: "ok", kosz: null, edytor: null, odwiedziny: "ok", google: "ok", odwiedzinyOpoznienie_ms: 0, wlasciwosci: null, rozmiar: null, suma: null, historia: null, opoznienieOperacji: 0, kopie: null, opoznienieMontowania: 0, opoznieniePrzywracania: 0, kopiaBezMiejsca: false, poczta: null, porzadek: "ok", zarzadzanie: "ok", zapora: "ok" });
      await stub("/_stan", stanBazowy());
      const poczatek = performance.now();
      try {
        await scenariusz(przegladarka);
      } catch (blad) {
        wynik(nazwa + ": scenariusz przerwany wyjątkiem", false, String(blad.stack).split("\n").slice(0, 8).join(" / "));
      }
      console.log(`CZAS  ${nazwa} ${((performance.now() - poczatek) / 1000).toFixed(1)} s`);
    }
  } finally {
    await przegladarka.close();
    serwerProbny.kill();
  }
  process.exitCode = nieudane ? 1 : 0;
})();
