// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze historii napraw w prawdziwej przeglądarce na serwerze próbnym API: czytelne nazwy akcji, cel z przejściem do elementu,
// seria kosza jako jeden wpis z listą elementów, filtry akcji, serwera i wyniku, eksport CSV, odnośnik z Pulpitu do historii właściwego
// serwera, stany ładowania, pusty i błędu, telefon i dostępność. Każdy scenariusz otwiera własną kartę, a serwer próbny jest zerowany przed każdym.
// Uruchomienie: node repair-history.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const NAPRAWY = "#/serwer/danaco-nexus/naprawy";
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const ZAKRES_HISTORII = '#widok [data-section="historia-napraw"]';
// Identyfikatory akcji z mocka dziennika: żaden nie może trafić na stronę.
const IDENTYFIKATORY = ["asystent-polecenie", "sprawdz-dostep", "porzadek-procesow", "kosz-usun", "pliki-usun", "pliki-zapisz", "restart-uslugi", "zwolnij-pamiec-podreczna", "zakoncz-proces", "uruchom-zadanie-teraz"];
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
// Zrzuty ekranu do przeglądu wyglądu (katalog w DANACO_ZRZUTY); bez zmiennej nic nie jest zapisywane.
async function zrzut(strona, nazwa) {
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "historia-napraw-" + nazwa + ".png"), fullPage: true });
}

function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}

async function otworz(przegladarka, trasa, opcje = {}) {
  const szerokosc = opcje.szerokosc || 1366;
  const kontekst = await przegladarka.newContext({
    viewport: { width: szerokosc, height: szerokosc < 600 ? 800 : 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light", acceptDownloads: true,
  });
  await kontekst.addInitScript(() => { try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ } });
  const strona = await kontekst.newPage();
  const bledy = [];
  strona.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text()); });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  await strona.goto(plik("zywa.html", trasa || "#/"));
  await strona.mouse.move(4, 300);
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await czekajNaWidok(strona);
  return { kontekst, strona, bledy };
}
const czekajNaWidok = (strona) => strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 });
// Strona „Naprawy” (`data-table="naprawy"`) i Pulpit (`data-table="ostatnie-naprawy"`) stoją na tym samym klocku.
const czekajNaTabele = (strona, idTabeli = "naprawy") => strona.locator(`[data-table="${idTabeli}"]`).waitFor({ timeout: 8000 });
const wierszeTabeli = (strona, idTabeli = "naprawy") => strona.locator(`[data-table="${idTabeli}"] tr[data-row]`);
const tekstHistorii = (strona) => strona.locator('#widok [data-section="historia-napraw"]').innerText();
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
async function czekajNaZapytanie(fragment, ms = 8000) {
  for (const koniec = Date.now() + ms; Date.now() < koniec;) {
    const z = (await licznik()).zapytaniaDziennika || [];
    if (z.some((x) => x.includes(fragment))) return true;
    await pauza(100);
  }
  return false;
}
async function czekajNaLicznikDziennika(przed, ms = 8000) {
  for (const koniec = Date.now() + ms; Date.now() < koniec && (await licznik()).dziennik <= przed;) await pauza(100);
}
// Filtry listy to chipy (`data-filter="wymiar.wartość"`); rodzaj, wynik i queue filtruje przeglądarka, więc bez nowego zapytania do usługi.
async function wybierz(strona, wymiar, wartosc) {
  await strona.locator(`[data-filter="${wymiar}.${wartosc}"]`).click();
  await pauza(200);
}
async function naruszeniaAxe(strona, axe, zakres) {
  await strona.mouse.move(4, 300);
  await strona.evaluate(() => window.scrollTo(0, 0));
  await pauza(400);
  await strona.evaluate(axe);
  return strona.evaluate(async ([znaczniki, selektor]) => (await window.axe.run({ include: [selektor] }, { runOnly: { type: "tag", values: znaczniki } }))
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")), [ZNACZNIKI_AXE, zakres]);
}

async function scenariuszNazwICelow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, NAPRAWY);
  await czekajNaTabele(strona);
  const tekst = await tekstHistorii(strona);
  wynik("nazwy: polecenie asystenta, sprawdzenie dostępu, porządek procesów, usunięcie z kosza", ["Polecenie asystenta", "Sprawdzenie dostępu", "Przegląd porządku procesów", "Usunięcie z kosza na stałe", "Usunięcie do kosza", "Zapis pliku"]
    .every((n) => tekst.includes(n)), tekst.slice(0, 300));
  const widok = await strona.locator("#widok").innerText();
  const techniczne = IDENTYFIKATORY.filter((n) => widok.includes(n));
  wynik("nazwy: żaden identyfikator akcji nie trafia na stronę", techniczne.length === 0, techniczne.join(", "));
  wynik("historia: tylko naprawy tego serwera, bez przygotowań", (await wierszeTabeli(strona).count()) === 9 && (await czekajNaZapytanie("serwer=danaco-nexus")), String(await wierszeTabeli(strona).count()));
  const usuniety = wierszeTabeli(strona).filter({ hasText: "Usunięcie do kosza" });
  const linkKatalogu = await usuniety.getByRole("link", { name: /Otwórz katalog/ }).getAttribute("href");
  const linkKosza = await usuniety.getByRole("link", { name: /Otwórz: Kosz/ }).getAttribute("href");
  wynik("cel: usunięty plik ma ścieżkę, katalog w eksploratorze i kosz", /\/srv\/dane\/stary\.log/.test(await usuniety.innerText()) && linkKatalogu === "#/serwer/danaco-nexus/pliki/%2Fsrv%2Fdane"
    && linkKosza === "#/serwer/danaco-nexus/kosz", linkKatalogu + " " + linkKosza);
  const usluga = await wierszeTabeli(strona).filter({ hasText: "Ponowne uruchomienie usługi" }).first().getByRole("link", { name: /Pokaż usługę/ }).getAttribute("href");
  wynik("cel: naprawa usługi prowadzi do strony usługi", usluga === "#/serwer/danaco-nexus/uslugi/danaco-poczta.service", usluga);
  const zapis = wierszeTabeli(strona).filter({ hasText: "Zapis pliku" });
  wynik("cel: zapisany plik ma element ścieżki z działaniami", (await zapis.locator('[data-element-sciezki="/srv/dane/notatki.txt"]').count()) === 1);
  const asystent = wierszeTabeli(strona).filter({ hasText: "Polecenie asystenta" });
  // Kolumna „Źródło” ma niski priorytet i bywa ukryta przy tej szerokości, więc sprawdzana jest treść wiersza, nie widoczny tekst.
  const tekstAsystenta = await asystent.evaluate((el) => el.textContent);
  wynik("cel: polecenie asystenta i źródło „Asystent”", /systemctl status danaco-poczta\.service/.test(tekstAsystenta) && /Asystent/.test(tekstAsystenta), tekstAsystenta);
  const dostep = await wierszeTabeli(strona).filter({ hasText: "Sprawdzenie dostępu" }).getByRole("link", { name: /Otwórz: Dostęp/ }).getAttribute("href");
  wynik("cel: sprawdzenie dostępu prowadzi do obszaru Dostęp", dostep === "#/serwer/danaco-nexus/dostep", dostep);
  const seria = wierszeTabeli(strona).filter({ hasText: "Usunięcie z kosza na stałe" });
  wynik("seria kosza: jeden wpis z liczbą elementów i wynikiem częściowym", (await seria.count()) === 1 && /1210 elementów, nieudane: 1/.test(await seria.innerText()) && /Wykonano częściowo/.test(await seria.innerText()), await seria.innerText());
  await seria.locator("summary").click();
  const elementy = seria.locator(".repair-history-element");
  wynik("seria kosza: lista elementów po rozwinięciu, błąd elementu i informacja o reszcie", (await elementy.count()) === 3 && /\/srv\/dane\/zniknal\.txt/.test(await elementy.nth(2).innerText())
    && /Błąd/.test(await elementy.nth(2).innerText()) && /Pokazano 3 z 1210/.test(await seria.innerText()));
  wynik("seria kosza: odnośnik do kosza serwera", (await seria.getByRole("link", { name: /Otwórz: Kosz/ }).getAttribute("href")) === "#/serwer/danaco-nexus/kosz");
  const przed = (await licznik()).dziennik;
  await strona.locator("#przycisk-odswiez").click();
  await czekajNaLicznikDziennika(przed);
  await pauza(300);
  wynik("seria kosza: rozwinięcie przetrwa odświeżenie danych", (await seria.locator("details").getAttribute("open")) !== null);
  await zrzut(strona, "naprawy");
  wynik("nazwy i cele: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszFiltrowIEksportu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, NAPRAWY);
  await czekajNaTabele(strona);
  const opcje = await strona.locator('[data-wymiar="akcja"] .filter-list-chip').allInnerTexts();
  wynik("filtr rodzaju: czytelne nazwy z liczbą wpisów", opcje.includes("Polecenie asystenta (1)") && opcje.includes("Usunięcie z kosza na stałe (1)") && !opcje.some((o) => /[a-z]+-[a-z]+/.test(o)), opcje.join(" | "));
  await wybierz(strona, "akcja", "kosz-usun");
  wynik("filtr rodzaju: jeden wpis, licznik w adresie", (await wierszeTabeli(strona).count()) === 1 && /Usunięcie z kosza na stałe/.test(await wierszeTabeli(strona).first().innerText()) && (await strona.evaluate(() => location.hash)).includes("f=akcja.kosz-usun"));
  await wybierz(strona, "akcja", "kosz-usun");
  await wybierz(strona, "wynik", "nieudane");
  wynik("filtr wyniku: tylko nieudane", (await wierszeTabeli(strona).count()) === 1 && /Odmowa: złe hasło/.test(await wierszeTabeli(strona).first().innerText()));
  await wybierz(strona, "wynik", "nieudane");
  await wybierz(strona, "akcja", "restart-uslugi");
  await wybierz(strona, "wynik", "czesciowo");
  const pusty = await strona.locator("#widok").innerText();
  wynik("filtr: brak wyników z przyciskiem czyszczenia", /Nic nie pasuje do filtrów/.test(pusty) && (await strona.locator('[data-akcja="list-clear"]').count()) === 2, pusty.slice(-300));
  await strona.locator('[data-akcja="list-clear"]').first().click();
  await czekajNaTabele(strona);
  await pauza(300);
  wynik("filtr: „Wyczyść” przywraca całą historię serwera", (await wierszeTabeli(strona).count()) === 9);
  const przedZakresem = (await licznik()).zapytaniaDziennika.length;
  await strona.locator('[data-wybor="serwer"] [data-wartosc="wszystkie"]').click();
  await czekajNaZapytanie("limit=300");
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="naprawy"] tr[data-row]').length >= 11, null, { timeout: 8000 });
  const drugi = wierszeTabeli(strona).filter({ hasText: "Zakończenie procesu" });
  wynik("zakres „Wszystkie”: nowe zapytanie bez serwera i wpisy obu serwerów z nazwą serwera", (await licznik()).zapytaniaDziennika.length > przedZakresem && (await wierszeTabeli(strona).count()) === 11 && /danaco-server/.test(await drugi.innerText()), String(await wierszeTabeli(strona).count()));
  const zadanie = await wierszeTabeli(strona).filter({ hasText: "Uruchomienie zadania" }).getByRole("link", { name: /Pokaż zadanie/ }).getAttribute("href");
  wynik("cel: zadanie na drugim serwerze prowadzi do jego strony", zadanie === "#/serwer/danaco-server/zadania/danaco-aio-kopia.timer", zadanie);
  const [pobranie] = await Promise.all([strona.waitForEvent("download", { timeout: 8000 }), strona.getByRole("button", { name: "Pobierz CSV" }).click()]);
  const tresc = fs.readFileSync(await pobranie.path(), "utf8");
  const wiersze = tresc.split("\r\n").filter(Boolean);
  wynik("eksport: plik CSV z nagłówkiem, nazwami akcji i elementami serii", /^historia-napraw-wszystkie-serwery-\d{4}-\d{2}-\d{2}\.csv$/.test(pobranie.suggestedFilename())
    && wiersze[0] === "\ufeffCzas;Serwer;Naprawa;Cel;Wynik;Weryfikacja;Komunikat;Źródło;Elementy" && wiersze.length === 12
    && wiersze.some((w) => w.includes(";Polecenie asystenta;systemctl status danaco-poczta.service --no-pager;Wykonano;;;Asystent;"))
    && wiersze.some((w) => w.includes("/srv/dane/stary-projekt; /srv/dane/raport.pdf; /srv/dane/zniknal.txt"))
    && !IDENTYFIKATORY.some((n) => tresc.includes(";" + n + ";")), pobranie.suggestedFilename() + " " + JSON.stringify(wiersze.slice(0, 3)));
  wynik("filtry: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszPulpitu(przegladarka) {
  let { kontekst, strona, bledy } = await otworz(przegladarka, "#/");
  await czekajNaTabele(strona, "ostatnie-naprawy");
  const blok = strona.locator('[data-section="ostatnie-naprawy"]');
  wynik("pulpit: pięć ostatnich napraw z jednego zapytania", (await wierszeTabeli(strona, "ostatnie-naprawy").count()) === 5 && (await czekajNaZapytanie("limit=5")));
  wynik("pulpit: ostatnie naprawy bez pól zaznaczania (jedno zaznaczanie na stronie — w tabelach alarmów)", (await blok.locator('[data-akcja="table-select-all"], [data-akcja="table-select"]').count()) === 0);
  const naglowki = await blok.locator("thead th").allInnerTexts();
  const komorkiWeryfikacji = naglowki.includes("Weryfikacja") ? await blok.locator('tbody td[data-etykieta="Weryfikacja"]').allInnerTexts() : [];
  wynik("pulpit: kolumna „Weryfikacja” tylko gdy któryś wpis ma wynik kontroli", naglowki.includes("Weryfikacja") ? komorkiWeryfikacji.some((t) => t.trim() !== "—") : true, naglowki.join("|") + " / " + komorkiWeryfikacji.join("|"));
  wynik("pulpit: odnośnik „Historia czynności” prowadzi do jednej historii obu serwerów", (await blok.getByRole("link", { name: "Historia czynności" }).getAttribute("href")) === "#/historia-czynnosci");
  await kontekst.close();
  await stub("/_ustaw", { dziennik: "drugi-serwer" });
  ({ kontekst, strona } = await otworz(przegladarka, "#/"));
  await czekajNaTabele(strona, "ostatnie-naprawy");
  const blokDrugi = strona.locator('[data-section="ostatnie-naprawy"]');
  wynik("pulpit: wpisy drugiego serwera też prowadzą do Historii czynności", (await blokDrugi.getByRole("link", { name: "Historia czynności" }).getAttribute("href")) === "#/historia-czynnosci");
  await kontekst.close();
  await stub("/_ustaw", { dziennik: "oba" });
  ({ kontekst, strona } = await otworz(przegladarka, "#/"));
  await czekajNaTabele(strona, "ostatnie-naprawy");
  const blokOba = strona.locator('[data-section="ostatnie-naprawy"]');
  await blokOba.getByRole("link", { name: "Historia czynności" }).click();
  await czekajNaWidok(strona);
  wynik("pulpit: przejście otwiera Historię czynności", (await strona.evaluate(() => location.hash)) === "#/historia-czynnosci");
  wynik("pulpit: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszStanow(przegladarka) {
  await stub("/_ustaw", { dziennik: "blad" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, NAPRAWY);
  await strona.locator('#widok [data-section="historia-napraw"] [data-akcja="retry"]').waitFor({ timeout: 8000 });
  wynik("stan błędu: komunikat i przycisk ponowienia", /Nie udało się pobrać historię napraw/.test(await tekstHistorii(strona)), (await tekstHistorii(strona)).slice(0, 200));
  await stub("/_ustaw", { dziennik: "pusty" });
  await strona.locator('#widok [data-section="historia-napraw"] [data-akcja="retry"]').click();
  await strona.locator('#widok [data-section="historia-napraw"] [data-stan-zasobu="empty"]').waitFor({ timeout: 8000 });
  wynik("stan pusty: komunikat o braku napraw i wyłączony eksport", /Brak napraw/.test(await tekstHistorii(strona))
    && (await strona.getByRole("button", { name: "Pobierz CSV" }).isDisabled()));
  await stub("/_ustaw", { dziennik: null });
  await strona.locator("#przycisk-odswiez").click();
  await czekajNaTabele(strona);
  await wybierz(strona, "wynik", "ok");
  wynik("filtr wyniku „Wykonane”: tylko udane wpisy", (await wierszeTabeli(strona).count()) === 7, String(await wierszeTabeli(strona).count()));
  wynik("stany: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszTelefonuIDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  for (const szerokosc of [400, 1366]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, NAPRAWY, { szerokosc });
    await czekajNaTabele(strona);
    const seria = wierszeTabeli(strona).filter({ hasText: "Usunięcie z kosza na stałe" });
    await seria.locator("summary").click();
    wynik(`telefon ${szerokosc} px: bez przewijania w poziomie po rozwinięciu serii`, await bezNadmiaru(strona));
    if (szerokosc === 400) {
      const wysokosc = await seria.locator("summary").evaluate((el) => el.getBoundingClientRect().height);
      wynik("telefon 400 px: przełącznik listy elementów ma co najmniej 44 px", wysokosc >= 44, String(wysokosc));
      const wysokoscChipow = await strona.locator(".filter-list-chip").evaluateAll((l) => l.filter((x) => x.getBoundingClientRect().height < 24).length);
      wynik("telefon 400 px: chipy filtrów mają co najmniej 24 px", wysokoscChipow === 0, String(wysokoscChipow));
      await zrzut(strona, "telefon");
    }
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe, ZAKRES_HISTORII);
      wynik(`dostępność ${szerokosc} px: filtry i tabela historii napraw`, naruszenia.length === 0, naruszenia.join("; "));
    }
    wynik(`telefon ${szerokosc} px: brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
}

async function czekajNaSerwerProbny() {
  for (let i = 0; i < 100; i += 1) {
    try { await licznik(); return; } catch (_) { await pauza(100); }
  }
  throw new Error("serwer próbny nie odpowiada");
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
    const wszystkie = { scenariuszNazwICelow, scenariuszFiltrowIEksportu, scenariuszPulpitu, scenariuszStanow, scenariuszTelefonuIDostepnosci };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", dziennik: null });
      await stub("/_stan", JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8")));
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
  console.log(nieudane === 0 ? "\nWszystkie sprawdzenia przeszły." : `\nNieudane sprawdzenia: ${nieudane}.`);
  process.exitCode = nieudane === 0 ? 0 : 1;
})();
