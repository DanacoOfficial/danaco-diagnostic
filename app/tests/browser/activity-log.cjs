// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze strony „Historia czynności” (#/historia-czynnosci) w prawdziwej przeglądarce na serwerze próbnym API: lista czynności obu serwerów z czytelnymi nazwami,
// filtry (rodzaj, wynik, osoba, serwer, daty, szukanie) z zapytaniami do usługi, sortowanie, stronicowanie, rozwijany wiersz ze szczegółami zapisany w adresie, odnośniki
// cofnięcia, eksport CSV, stany błędu i pusty, telefon i dostępność. Odpowiedzi serwera próbnego pochodzą z prawdziwego kodu usługi (`activity-log.json`).
// Uruchomienie: node activity-log.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const TRASA = "#/historia-czynnosci";
const TABELA = '[data-table="activity-log"]';
const PANEL = "[data-detail-panel]";
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const ZAKRES_HISTORII = '#widok [data-klucz="czynnosci|filtry"], [data-table="activity-log"]';
// Identyfikatory czynności z danych próbnych: żaden nie może trafić na stronę.
const IDENTYFIKATORY = ["restart-uslugi", "pliki-zapisz", "pliki-usun", "kosz-przywroc", "polecenie-podpisane", "odrzucone-zadanie", "powiadomienia-push", "wylacz-zadanie", "printer.print",
  "printer.config.apply", "release-run", "zapisz-konfiguracje-miejsca", "asystent-polecenie", "poczta-konto-utworz", "zablokuj-konto", "wylaczenie-serwera", "pomiar-katalogu"];
const odpowiedzi = JSON.parse(fs.readFileSync(path.join(katalog, "activity-log.json"), "utf8"));
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
// Klucz odpowiedzi: zapytanie jako posortowany obiekt JSON (jak w stub-api.cjs i w teście Pythona).
const klucz = (pola) => JSON.stringify(Object.fromEntries(Object.entries(pola).sort(([a], [b]) => (a < b ? -1 : 1))));
// Strona pokazuje domyślnie 15 czynności (wysokość strony ≤ 3500 px); scenarios, które czytają całą próbną historię (32 czynności), otwierają trasę z ?na_stronie=50.
const DOMYSLNE = { sortuj: "time", kierunek: "desc", strona: "1", na_stronie: "15" };
const TRASA_PELNA = TRASA + "?na_stronie=50";
const oczekiwana = (pola) => odpowiedzi[klucz(Object.assign({}, DOMYSLNE, pola))];
async function zrzut(strona, nazwa) {
  if (process.env.DANACO_ZRZUTY) fs.mkdirSync(process.env.DANACO_ZRZUTY, { recursive: true });
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "activity-log-" + nazwa + ".png"), fullPage: true });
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
const czekajNaTabele = (strona) => strona.locator(TABELA).waitFor({ timeout: 15000 });
const wiersze = (strona) => strona.locator(TABELA + " tr[data-row]");
const otworzSzczegoly = (wiersz) => dtKlikAkcje(wiersz.locator('[data-akcja="table-action"]'));
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
const numerStrony = (strona) => strona.locator('[data-klucz="czynnosci|numer"]').innerText();
const tekstTabeli = (strona) => strona.locator(TABELA).evaluate((el) => el.textContent.replace(/\s+/g, " "));
const tekstWiersza = (wiersz) => wiersz.evaluate((el) => el.textContent.replace(/\s+/g, " "));
async function zapytania() {
  return (await licznik()).zapytaniaHistoriiCzynnosci || [];
}
async function czekajNaZapytanie(fragment, ms = 8000) {
  for (const koniec = Date.now() + ms; Date.now() < koniec;) {
    if ((await zapytania()).some((x) => x.includes(fragment))) return true;
    await pauza(100);
  }
  return false;
}
// Po zmianie filtra widok pokazuje stare wiersze do czasu odpowiedzi: czekanie na liczbę wierszy z odpowiedzi próbnej.
async function czekajNaLiczbeWierszy(strona, oczekiwane, ms = 8000) {
  for (const koniec = Date.now() + ms; Date.now() < koniec;) {
    if ((await wiersze(strona).count()) === oczekiwane && !(await strona.locator('#widok [data-stan-zasobu="refreshing"]').count())) return true;
    await pauza(100);
  }
  return false;
}
async function wybierz(strona, pole, wartosc, fragment) {
  await strona.locator("#zarz-czynnosci-" + pole).selectOption(wartosc);
  if (fragment) await czekajNaZapytanie(fragment);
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

async function scenariuszListy(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA_PELNA);
  await czekajNaTabele(strona);
  const domyslna = oczekiwana({ na_stronie: "50" });
  wynik("lista: wszystkie czynności obu serwerów na jednej stronie (50 na stronie)", (await wiersze(strona).count()) === domyslna.razem && domyslna.razem === 32 && /Strona 1 z 1 · 32 czynności/.test(await numerStrony(strona)), await numerStrony(strona));
  const tekst = await strona.locator("#widok").innerText();
  const techniczne = IDENTYFIKATORY.filter((n) => tekst.includes(n));
  wynik("nazwy: żaden identyfikator czynności nie trafia na stronę", techniczne.length === 0, techniczne.join(", "));
  const nazwy = ["Wyłączenie zadania", "Zapis pliku", "Usunięcie do kosza", "Przywrócenie z kosza", "Wydruk", "Zmiana konfiguracji drukarki", "Wydanie wersji na produkcję", "Zapis konfiguracji miejsca",
    "Polecenie asystenta", "Utworzenie konta pocztowego", "Logowanie", "Wylogowanie", "Polecenie od serwera", "Odrzucone żądanie", "Powiadomienia na telefonie", "Oznaczenie serwera jako wyłączonego"];
  const brakujace = nazwy.filter((n) => !tekst.includes(n));
  wynik("nazwy: czytelne nazwy czynności z dziennika akcji i ze zdarzeń", brakujace.length === 0, brakujace.join(", "));
  const pierwszy = wiersze(strona).first();
  wynik("kolejność: od najnowszej, z serwerem pod czasem prowadzącym do jego strony", /Wyłączenie zadania/.test(await pierwszy.innerText()) && (await pierwszy.getByRole("link", { name: "danaco-nexus" }).getAttribute("href")) === "#/serwer/danaco-nexus", await pierwszy.innerText());
  wynik("lista: wpisy obu serwerów", (await strona.locator(TABELA).innerText()).includes("danaco-server") && (await strona.locator(TABELA).innerText()).includes("danaco-nexus"));
  const statystyki = await strona.locator(".statistics").innerText();
  wynik("statystyki: liczba czynności i błędów z odpowiedzi usługi", /32\s+Czynności/i.test(statystyki) && /6\s+Błędy i odmowy/i.test(statystyki), statystyki.replace(/\s+/g, " "));
  const wynikiTekst = await tekstTabeli(strona);
  wynik("wyniki: wykonane, częściowe, błąd i odmowa z powodem", ["Wykonano", "Wykonano częściowo", "Błąd: plik zmieniony", "Odmowa: złe hasło", "Odmowa: zły podpis"].every((n) => wynikiTekst.includes(n)));
  // Kolumny „Osoba” i „Rodzaj” mają niższy priorytet i bywają ukryte przy tej szerokości, więc czytana jest treść tabeli.
  const osoby = await tekstTabeli(strona);
  wynik("osoby: właściciel, asystent, agent lokalny, serwer i nieuwierzytelniony", ["Właściciel", "Asystent AI", "Agent lokalny", "Serwer danaco-server", "Nieuwierzytelniony"].every((n) => osoby.includes(n)));
  const opcje = await strona.locator("#zarz-czynnosci-rodzaj option").allInnerTexts();
  wynik("filtr rodzaju: czytelne nazwy z liczbą wpisów", opcje.includes("Pliki (4)") && opcje.includes("Drukarka (2)") && opcje.includes("Polecenia serwerów (3)") && !opcje.some((o) => /[a-z]+-[a-z]+/.test(o)), opcje.join(" | "));
  await zrzut(strona, "lista");
  wynik("lista: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszFiltrow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA);
  await czekajNaTabele(strona);
  await wybierz(strona, "rodzaj", "file", "rodzaj=file");
  wynik("filtr rodzaju: zapytanie do usługi, same pliki i adres z filtrem", (await czekajNaLiczbeWierszy(strona, oczekiwana({ rodzaj: "file" }).wpisy.length)) && (await strona.evaluate(() => location.hash)) === TRASA + "?rodzaj=file",
    await strona.evaluate(() => location.hash));
  await wybierz(strona, "wynik", "failed", "wynik=failed");
  wynik("filtry łączone: rodzaj i wynik", (await czekajNaLiczbeWierszy(strona, oczekiwana({ rodzaj: "file", wynik: "failed" }).wpisy.length)) && /Błąd: plik zmieniony/.test(await wiersze(strona).first().innerText()));
  await wybierz(strona, "rodzaj", "printer", "rodzaj=printer");
  wynik("filtry: brak wyników z przyciskiem czyszczenia", (await czekajNaLiczbeWierszy(strona, 0)) && /Brak czynności/.test(await strona.locator("#widok").innerText()) && (await strona.getByRole("button", { name: "Wyczyść filtry" }).count()) >= 1);
  await strona.getByRole("button", { name: "Wyczyść filtry" }).first().click();
  wynik("filtry: „Wyczyść filtry” przywraca całą historię i goły adres", (await czekajNaLiczbeWierszy(strona, oczekiwana({}).wpisy.length)) && (await strona.evaluate(() => location.hash)) === TRASA);
  await wybierz(strona, "wynik", "denied", "wynik=denied");
  wynik("filtr wyniku: tylko odmowy", (await czekajNaLiczbeWierszy(strona, oczekiwana({ wynik: "denied" }).wpisy.length)) && (await wiersze(strona).allInnerTexts()).every((t) => /Odmowa/.test(t)));
  await wybierz(strona, "wynik", "");
  await wybierz(strona, "osoba", "server:danaco-server", "osoba=server%3Adanaco-server");
  wynik("filtr osoby: czynności zlecone przez drugi serwer", (await czekajNaLiczbeWierszy(strona, oczekiwana({ osoba: "server:danaco-server" }).wpisy.length)) && /Polecenie od serwera|Ponowne uruchomienie usługi/.test(await wiersze(strona).first().innerText()));
  const opcjeOsob = await strona.locator("#zarz-czynnosci-osoba option").allInnerTexts();
  wynik("filtr osoby: czytelne nazwy z liczbami", opcjeOsob.some((o) => /^Serwer danaco-server \(\d+\)$/.test(o)) && opcjeOsob.some((o) => /^Właściciel \(\d+\)$/.test(o)), opcjeOsob.join(" | "));
  await wybierz(strona, "osoba", "");
  await wybierz(strona, "serwer", "danaco-server", "serwer=danaco-server");
  wynik("filtr serwera: czynności dotyczące drugiego serwera", (await czekajNaLiczbeWierszy(strona, oczekiwana({ serwer: "danaco-server" }).wpisy.length)) && (await wiersze(strona).allInnerTexts()).every((t) => /danaco-server/.test(t)));
  await wybierz(strona, "serwer", "");
  await strona.locator("#activity-log-q").fill("biuro@");
  await strona.locator("#activity-log-q").press("Enter");
  await czekajNaZapytanie("q=biuro");
  wynik("szukanie: tekst w celu czynności i adres z ?q=", (await czekajNaLiczbeWierszy(strona, 1)) && /Utworzenie konta pocztowego/.test(await wiersze(strona).first().innerText()) && /q=biuro%40/.test(await strona.evaluate(() => location.hash)),
    await strona.evaluate(() => location.hash));
  await strona.getByRole("button", { name: "Wyczyść filtry" }).first().click();
  await czekajNaLiczbeWierszy(strona, oczekiwana({}).wpisy.length);
  await strona.locator("#activity-log-od").fill("2026-10-21");
  await czekajNaZapytanie("od=2026-10-21");
  await pauza(300);
  await strona.locator("#activity-log-do").fill("2026-10-21");
  await czekajNaZapytanie("do=2026-10-21");
  wynik("zakres dat: dzień od i do w zapytaniu i w adresie", (await czekajNaLiczbeWierszy(strona, oczekiwana({ od: "2026-10-21", do: "2026-10-21" }).wpisy.length)) && /od=2026-10-21&do=2026-10-21/.test(await strona.evaluate(() => location.hash)),
    await strona.evaluate(() => location.hash));
  await strona.goto(plik("zywa.html", TRASA + "?rodzaj=trash&wynik=ok"));
  await czekajNaWidok(strona);
  await czekajNaTabele(strona);
  wynik("adres: filtry z linku ustawiają listy i zapytanie", (await strona.locator("#zarz-czynnosci-rodzaj").inputValue()) === "trash" && (await strona.locator("#zarz-czynnosci-wynik").inputValue()) === "ok"
    && (await czekajNaLiczbeWierszy(strona, oczekiwana({ rodzaj: "trash", wynik: "ok" }).wpisy.length)), await strona.locator("#zarz-czynnosci-rodzaj").inputValue());
  wynik("filtry: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszSortowaniaIStron(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA_PELNA);
  await czekajNaTabele(strona);
  await wybierz(strona, "kolejnosc", "result:asc", "sortuj=result&kierunek=asc");
  await czekajNaLiczbeWierszy(strona, 32);
  await pauza(300);
  wynik("sortowanie: wynik rosnąco jak lista wyników (wykonane pierwsze), adres z ?sortuj=", /Wykonano/.test(await wiersze(strona).first().innerText()) && /Odmowa/.test(await wiersze(strona).last().innerText())
    && (await strona.evaluate(() => location.hash)) === TRASA + "?sortuj=result&kierunek=asc&na_stronie=50", await wiersze(strona).first().innerText());
  await wybierz(strona, "kolejnosc", "time:desc");
  await pauza(400);
  wynik("sortowanie: czas od najnowszej zaczyna od najnowszej, a adres wraca do samego rozmiaru strony", /Wyłączenie zadania/.test(await wiersze(strona).first().innerText()) && (await strona.evaluate(() => location.hash)) === TRASA_PELNA);
  await wybierz(strona, "kolejnosc", "time:asc", "sortuj=time&kierunek=asc");
  await pauza(400);
  wynik("sortowanie: czas rosnąco zaczyna od najstarszej", /Zakończenie procesu/.test(await wiersze(strona).first().innerText()), await wiersze(strona).first().innerText());
  await wybierz(strona, "kolejnosc", "source:asc", "sortuj=source&kierunek=asc");
  await pauza(400);
  wynik("sortowanie: rodzaj w kolejności listy rodzajów (naprawy pierwsze)", /Naprawy/.test(await tekstWiersza(wiersze(strona).first())), await tekstWiersza(wiersze(strona).first()));
  await strona.goto(plik("zywa.html", TRASA));
  await czekajNaWidok(strona);
  await czekajNaTabele(strona);
  await czekajNaLiczbeWierszy(strona, 15);
  wynik("strony: 15 na stronie, „Strona 1 z 3”, „Nowsze” wyłączone", /Strona 1 z 3 · 32 czynności/.test(await numerStrony(strona)) && (await strona.getByRole("button", { name: "Nowsze" }).isDisabled()), await numerStrony(strona));
  await strona.getByRole("button", { name: "Starsze" }).click();
  await czekajNaZapytanie("strona=2");
  wynik("strony: „Starsze” pokazuje kolejną stronę, a numer strony jest w adresie", (await czekajNaLiczbeWierszy(strona, 15)) && /Strona 2 z 3/.test(await numerStrony(strona)) && /strona=2/.test(await strona.evaluate(() => location.hash)) && (await strona.getByRole("button", { name: "Starsze" }).isEnabled()),
    await numerStrony(strona));
  await strona.getByRole("button", { name: "Starsze" }).click();
  await czekajNaZapytanie("strona=3");
  wynik("strony: ostatnia strona ma resztę, „Starsze” wyłączone", (await czekajNaLiczbeWierszy(strona, 2)) && /Strona 3 z 3/.test(await numerStrony(strona)) && (await strona.getByRole("button", { name: "Starsze" }).isDisabled()), await numerStrony(strona));
  await strona.getByRole("button", { name: "Nowsze" }).click();
  wynik("strony: „Nowsze” wraca na poprzednią", (await czekajNaLiczbeWierszy(strona, 15)) && /Strona 2 z 3/.test(await numerStrony(strona)));
  await wybierz(strona, "na-stronie", "50", "na_stronie=50");
  await czekajNaLiczbeWierszy(strona, 32);
  wynik("strony: 50 na stronie pokazuje wszystko na jednej stronie", /Strona 1 z 1 · 32 czynności/.test(await numerStrony(strona)), await numerStrony(strona));
  wynik("sortowanie i strony: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszSzczegolowICofniec(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA_PELNA);
  await czekajNaTabele(strona);
  const wiersz = wiersze(strona).filter({ hasText: "Polecenie od serwera" });
  await otworzSzczegoly(wiersz);
  await strona.locator(PANEL).waitFor({ timeout: 5000 });
  const szczegoly = await strona.locator(PANEL).innerText();
  wynik("szczegóły: pełny czas, serwer, osoba, wynik z powodem, komunikat i adres źródła", ["Czas", "Serwer", "Osoba", "Nieuwierzytelniony", "Odmowa: zły podpis", "Podpis polecenia jest niepoprawny.", "Adres źródła", "10.77.0.2"].every((n) => szczegoly.includes(n)), szczegoly.replace(/\s+/g, " "));
  const hash = await strona.evaluate(() => location.hash);
  wynik("szczegóły: otwarty wiersz jest w adresie (?panel=)", /panel=danaco-nexus%3A[0-9a-f]{16}/.test(hash), hash);
  await strona.reload();
  await czekajNaWidok(strona);
  await czekajNaTabele(strona);
  await strona.locator(PANEL).waitFor({ timeout: 8000 });
  wynik("szczegóły: po odświeżeniu strony panel nadal otwarty", (await strona.locator(PANEL).count()) === 1);
  const drugi = wiersze(strona).filter({ hasText: "Usunięcie do kosza" });
  await otworzSzczegoly(drugi);
  await pauza(300);
  wynik("szczegóły: otwarcie drugiego wiersza zastępuje poprzedni panel", (await strona.locator(PANEL).count()) === 1 && /Dane celu|sciezka/.test(await strona.locator(PANEL).innerText()),
    await strona.locator(PANEL).innerText());
  await otworzSzczegoly(drugi);
  await pauza(300);
  wynik("szczegóły: ponowne kliknięcie zamyka panel i czyści adres", (await strona.locator(PANEL).count()) === 0 && !/panel=/.test(await strona.evaluate(() => location.hash)));
  // Kolumna „Cofnięcie” ma niski priorytet i bywa ukryta przy tej szerokości, więc odnośniki czytane są z drzewa, nie z widocznego tekstu.
  const odnosniki = await strona.locator(TABELA + ' a[data-akcja="activity-link"]').evaluateAll((a) => a.map((x) => x.textContent.trim() + "=" + x.getAttribute("href")));
  const maOdnosnik = (tekst, adres) => odnosniki.includes(tekst + "=" + adres);
  wynik("cofnięcie: plik usunięty do kosza prowadzi do kosza serwera", maOdnosnik("Przywróć z kosza", "#/serwer/danaco-nexus/kosz"), odnosniki.join(" | "));
  wynik("cofnięcie: zmiana w repozytorium konfiguracji prowadzi do jego historii", maOdnosnik("Cofnij zmianę", "#/serwer/danaco-nexus/konfiguracja"));
  wynik("cofnięcie: zapis w Danaco Config prowadzi do historii zmian", maOdnosnik("Cofnij zmianę", "#/danaco-config/historia"));
  wynik("cofnięcie: wydanie prowadzi do Wydań", maOdnosnik("Cofnij wydanie", "#/wydania"));
  wynik("cofnięcie: zmiana konfiguracji drukarki prowadzi do drukarki", maOdnosnik("Cofnij w drukarce", "#/drukarka/konfiguracja"));
  wynik("cofnięcie: konto zablokowane — odwrotna czynność w obszarze Konta", maOdnosnik("Cofnij w obszarze", "#/serwer/danaco-nexus/konta"));
  wynik("cofnięcie: czynność bez cofnięcia nie ma odnośnika", (await wiersze(strona).filter({ hasText: "Wylogowanie" }).first().locator('a[data-akcja="activity-link"]').count()) === 0);
  wynik("cofnięcie: tyle odnośników, ile czynności z istniejącym mechanizmem cofania", odnosniki.filter((o) => /^(Przywróć|Cofnij|Odmontuj)/.test(o)).length === 7, String(odnosniki.length));
  wynik("cofnięcie: wyłączone zadanie — odwrotna czynność w obszarze Zadania", maOdnosnik("Cofnij w obszarze", "#/serwer/danaco-nexus/zadania"));
  wynik("przejście: naprawa usługi prowadzi do strony usługi", odnosniki.some((o) => /^Pokaż usługę=#\/serwer\/danaco-(nexus|server)\/uslugi\/danaco-/.test(o)), odnosniki.join(" | "));
  await wiersze(strona).filter({ hasText: "Usunięcie do kosza" }).first().getByRole("link", { name: "Przywróć z kosza" }).click();
  await czekajNaWidok(strona);
  wynik("cofnięcie: odnośnik otwiera istniejący mechanizm (kosz)", (await strona.evaluate(() => location.hash)) === "#/serwer/danaco-nexus/kosz");
  wynik("szczegóły i cofnięcia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszEksportu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA);
  await czekajNaTabele(strona);
  const [pobranie] = await Promise.all([strona.waitForEvent("download", { timeout: 8000 }), strona.getByRole("button", { name: "Pobierz CSV" }).click()]);
  const tresc = fs.readFileSync(await pobranie.path(), "utf8");
  const linie = tresc.split("\r\n").filter(Boolean);
  wynik("eksport: plik CSV z nagłówkiem, 32 czynnościami i czytelnymi nazwami", /^activity-log-wszystkie-serwery-\d{4}-\d{2}-\d{2}\.csv$/.test(pobranie.suggestedFilename())
    && linie[0] === "﻿Czas;Czas UTC;Serwer;Osoba;Rodzaj;Czynność;Cel;Wynik;Komunikat;Adres źródła;Cofnięcie" && linie.length === 33
    && linie.some((l) => l.includes(";danaco-nexus;Właściciel;Kosz;Usunięcie do kosza;/srv/dane/stary.txt;Wykonano;;10.77.0.10;Przywróć z kosza"))
    && linie.some((l) => l.includes(";Nieuwierzytelniony;Polecenia serwerów;Polecenie od serwera;;Odmowa: zły podpis;Podpis polecenia jest niepoprawny.;10.77.0.2;"))
    && !IDENTYFIKATORY.some((n) => tresc.includes(";" + n + ";")), pobranie.suggestedFilename() + " " + JSON.stringify(linie.slice(0, 2)));
  const zapytania1 = await zapytania();
  wynik("eksport: jedno zapytanie z eksport=1 bez stronicowania", zapytania1.some((z) => /eksport=1/.test(z) && !/strona=/.test(z) && !/na_stronie=/.test(z)), JSON.stringify(zapytania1));
  await wybierz(strona, "rodzaj", "file", "rodzaj=file");
  await czekajNaLiczbeWierszy(strona, oczekiwana({ rodzaj: "file" }).wpisy.length);
  const [filtrowany] = await Promise.all([strona.waitForEvent("download", { timeout: 8000 }), strona.getByRole("button", { name: "Pobierz CSV" }).click()]);
  const liniePlikow = fs.readFileSync(await filtrowany.path(), "utf8").split("\r\n").filter(Boolean);
  wynik("eksport: tylko czynności pasujące do filtrów", liniePlikow.length === 1 + oczekiwana({ rodzaj: "file" }).wpisy.length && liniePlikow.slice(1).every((l) => l.includes(";Pliki;")), String(liniePlikow.length));
  wynik("eksport: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszStanow(przegladarka) {
  await stub("/_ustaw", { activity_log: "blad" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA);
  await strona.getByRole("button", { name: "Spróbuj ponownie" }).waitFor({ timeout: 8000 });
  wynik("stan błędu: komunikat i przycisk ponowienia", /Nie udało się pobrać historię czynności/.test(await strona.locator("#widok").innerText()));
  await stub("/_ustaw", { activity_log: "pusty" });
  await strona.getByRole("button", { name: "Spróbuj ponownie" }).click();
  await strona.locator('#widok [data-stan-zasobu="empty"]').waitFor({ timeout: 8000 });
  wynik("stan pusty: komunikat o braku czynności i wyłączony eksport", /Brak czynności/.test(await strona.locator("#widok").innerText()) &&(await strona.getByRole("button", { name: "Pobierz CSV" }).getAttribute("aria-disabled")) === "true");
  await zrzut(strona, "pusta");
  await stub("/_ustaw", { activity_log: null });
  await strona.locator('[data-akcja="refresh"]').click();
  wynik("stan ładowania: odświeżenie pobiera listę od nowa", await czekajNaLiczbeWierszy(strona, 15));
  wynik("stany: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszTelefonuIDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  for (const szerokosc of [400, 1366]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA_PELNA, { szerokosc });
    await czekajNaTabele(strona);
    await otworzSzczegoly(wiersze(strona).filter({ hasText: "Polecenie od serwera" }));
    await strona.locator(PANEL).waitFor({ timeout: 5000 });
    wynik(`telefon ${szerokosc} px: bez przewijania w poziomie po otwarciu panelu`, await bezNadmiaru(strona));
    if (szerokosc === 400) {
      await strona.locator('[data-akcja="panel-close"]').click();
      const wysokosc = await wiersze(strona).first().locator('.data-table-actions .action-menu-toggle').evaluate((el) => el.getBoundingClientRect().height);
      // Przycisk wiersza `data-table` ma 36 px (wymiar wspólnego klocka; konwencja strony na telefonie to 44 px — rozbieżność zgłoszona właścicielowi klocka).
      wynik("telefon 400 px: przycisk menu działań ma co najmniej 36 px", wysokosc >= 36, String(wysokosc));
      const kolumny = await strona.locator('[data-klucz="czynnosci|filtry"]').evaluate((el) => getComputedStyle(el).gridTemplateColumns.split(" ").length);
      wynik("telefon 400 px: filtry jeden pod drugim", kolumny === 1, String(kolumny));
      await zrzut(strona, "telefon");
    } else {
      await zrzut(strona, "szczegoly");
    }
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe, ZAKRES_HISTORII);
      wynik(`dostępność ${szerokosc} px: filtry i tabela historii czynności`, naruszenia.length === 0, naruszenia.join("; "));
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
    const wszystkie = { scenariuszListy, scenariuszFiltrow, scenariuszSortowaniaIStron, scenariuszSzczegolowICofniec, scenariuszEksportu, scenariuszStanow, scenariuszTelefonuIDostepnosci };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", activity_log: null });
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
