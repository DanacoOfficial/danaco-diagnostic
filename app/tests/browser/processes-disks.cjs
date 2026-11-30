// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze paczki „procesy i dyski” w prawdziwej przeglądarce na serwerze próbnym API: pełna lista procesów na żądanie (wyszukiwanie po nazwie,
// koncie i poleceniu, zasłonięte sekrety, wątki jądra, ucięcie, błąd z ponowieniem, zakończenie procesu z listy, strona szczegółów procesu spoza stanu),
// pomiar katalogów w głąb z „Otwórz” i „Usuń do kosza” przy wierszu (zwykłe okno potwierdzenia, ponowny pomiar po usunięciu), stan macierzy RAID
// i dysków (sprawny serwer, zdegradowana macierz z alarmem oraz dyski, które przestały odpowiadać), telefon 400 px i axe-core.
// Uruchomienie: node processes-disks.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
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
const PROCESY = "#/serwer/danaco-nexus/procesy?karta=szukaj";
const PROCESY_DRUGIEGO = "#/serwer/danaco-server/procesy?karta=szukaj";
const DYSKI = "#/serwer/danaco-nexus/dyski";
const ALARMY = "#/serwer/danaco-nexus/alarmy";
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const ZAKRES = '#widok [data-section="procesy-szukaj"], #widok [data-section="dyski-zdrowie"], #widok [data-section="dyski-pomiar"]';
const SEKRETY = ["ghp_", "tajnehaslo", "abcd1234secret"];
const SCENARIUSZ_POCZATKOWY = { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", procesyLista: "ok" };
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
const wczytajStan = (nazwa) => JSON.parse(fs.readFileSync(path.join(katalog, nazwa), "utf8"));
async function zrzut(strona, nazwa, blok) {
  if (process.env.DANACO_ZRZUTY && blok) await blok.scrollIntoViewIfNeeded();
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "procesy-dyski-" + nazwa + ".png"), fullPage: false });
}
async function czekajNaLicznik(warunek, ms = 8000) {
  for (const koniec = Date.now() + ms; Date.now() < koniec && !warunek(await licznik());) await pauza(100);
}
function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}
const czekajNaWidok = (strona) => strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 });
async function otworz(przegladarka, trasa, opcje = {}) {
  const szerokosc = opcje.szerokosc || 1366;
  const kontekst = await przegladarka.newContext({
    viewport: { width: szerokosc, height: szerokosc < 600 ? 800 : 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light",
    hasTouch: szerokosc < 600, isMobile: szerokosc < 600,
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
async function przejdz(strona, trasa) {
  await strona.evaluate((t) => { location.hash = t; }, trasa);
  await czekajNaWidok(strona);
}
const hash = (strona) => strona.evaluate(() => location.hash);
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
const tekst = async (lokator) => (await lokator.innerText()).replace(/\s+/g, " ");
// Lista na wspólnych klockach: wynik wyszukiwania procesów i tabele dysków to `data-table`, wiersze `tr[data-row]`, czynności niszczące w menu „⋯” (`role=menuitem`).
const KLUCZ_LISTY = "procesy-lista-danaco-nexus";
const KLUCZ_POMIARU = "dyski-pomiar-danaco-nexus";
const KLUCZ_MACIERZY = "dyski-macierze-danaco-nexus";
const KLUCZ_DYSKOW = "dyski-fizyczne-danaco-nexus";
const blokListy = (strona) => strona.locator('[data-section="procesy-szukaj"]');
const wynikListy = (strona) => strona.locator('[data-section="procesy-wynik"]');
const wierszeListy = (strona) => strona.locator('[data-table^="procesy-lista"] tbody tr[data-row]');
const pole = (strona) => strona.locator("#zarz-procesy-lista-szukaj");
const przyciskSzukaj = (strona) => strona.locator('button[data-klucz="procesy-lista|szukaj"]');
const odczytListy = async () => (await licznik()).ostatniOdczytZarzadzania;
const menuProcesu = (wiersz) => wiersz.locator('[role="menuitem"]').evaluateAll((el) => el.map((x) => [x.getAttribute("data-akcja"), x.getAttribute("aria-disabled")]));
const zMenu = async (wiersz, akcja) => {
  await wiersz.locator('[data-akcja="more"]').click();
  await wiersz.locator(`[role="menuitem"][data-akcja="${akcja}"]`).click();
};
const rozwinSekcje = async (strona, klucz) => {
  const sekcja = strona.locator(`[data-section="${klucz}"]`);
  await sekcja.waitFor({ timeout: 8000 });
  if ((await sekcja.getAttribute("data-zwinieta")) === "true") await sekcja.locator('[data-akcja="section-toggle"]').first().click();
  await pauza(200);
};
async function szukaj(strona, tekstSzukany) {
  await pole(strona).fill(tekstSzukany);
  await pole(strona).press("Enter");
  await czekajNaLicznik((l) => l.ostatniOdczytZarzadzania && l.ostatniOdczytZarzadzania.odczyt === "procesy-lista" && l.ostatniOdczytZarzadzania.parametry.szukaj === tekstSzukany.trim());
  await strona.waitForFunction(() => { const b = document.querySelector('button[data-klucz="procesy-lista|szukaj"]'); return b && !/Pobieram/.test(b.textContent); }, null, { timeout: 8000 });
  await pauza(200);
}
async function naruszeniaAxe(strona, axe) {
  await strona.evaluate(() => window.scrollTo(0, 0));
  await strona.mouse.move(4, 300);
  await pauza(400);
  await strona.evaluate(axe);
  return strona.evaluate(async ([znaczniki, selektor]) => (await window.axe.run({ include: [selektor] }, { runOnly: { type: "tag", values: znaczniki } }))
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ") + " (" + String(n.failureSummary).replace(/\s+/g, " ").slice(0, 200) + ")").join(", ")), [ZNACZNIKI_AXE, ZAKRES]);
}

/* ---------- Procesy: pełna lista na żądanie z wyszukiwaniem ---------- */

async function scenariuszListyProcesow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, PROCESY);
  const blok = blokListy(strona);
  await blok.waitFor({ timeout: 8000 });
  wynik("lista: blok ma tytuł i podpowiedź, a lista nie jest jeszcze pobrana", /Wyszukiwanie procesów/.test(await tekst(blok)) && /Lista nie jest jeszcze pobrana/.test(await tekst(strona.locator("#widok"))));
  wynik("lista: bez kliknięcia nie ma odczytu listy", !((await odczytListy()) && (await odczytListy()).odczyt === "procesy-lista"));
  wynik("lista: przycisk i pole mają etykiety dla czytnika ekranu", (await przyciskSzukaj(strona).getAttribute("aria-label")) === "Pobierz listę procesów serwera danaco-nexus"
    && (await strona.locator('form[role="search"]').getAttribute("aria-label")) === "Wyszukiwanie procesów serwera danaco-nexus");
  await przyciskSzukaj(strona).click();
  await wierszeListy(strona).first().waitFor({ timeout: 8000 });
  let odczyt = await odczytListy();
  wynik("lista: pierwsze pobranie idzie odczytem na ten serwer, bez filtra i bez wątków jądra", odczyt.odczyt === "procesy-lista" && odczyt.serwer === "danaco-nexus" && JSON.stringify(odczyt.parametry) === JSON.stringify({ szukaj: "", jadro: false }), JSON.stringify(odczyt));
  wynik("lista: wynik w jednej tabeli z zaznaczaniem, wszystkie 54 wiersze", (await wierszeListy(strona).count()) === 54 && (await strona.locator('[data-table^="procesy-lista"] [data-akcja="table-select"]').count()) === 54, String(await wierszeListy(strona).count()));
  wynik("lista: podsumowanie podaje liczby i godzinę pobrania", /Pokazano 54 z 54 pasujących procesów \(na serwerze jest ich 54\)\. Pobrano /.test(await tekst(wynikListy(strona))), await tekst(wynikListy(strona)));
  wynik("lista: informacja o zasłoniętych sekretach", /Hasła, tokeny i klucze w poleceniach są zasłonięte znakami •••\./.test(await tekst(strona.locator("#widok"))));
  const tresc = await strona.locator("#widok").innerText();
  wynik("lista: strona nie pokazuje żadnego sekretu", SEKRETY.every((s) => !tresc.includes(s)) && /--token •••/.test(tresc));
  await zrzut(strona, "lista-1366", blok);

  await szukaj(strona, "nginx");
  wynik("lista: szukanie po nazwie", (await wierszeListy(strona).count()) === 1 && /nginx/.test(await tekst(wierszeListy(strona).first())));
  wynik("lista: szukanie jest wysyłane z tekstem i bez wątków jądra", JSON.stringify((await odczytListy()).parametry) === JSON.stringify({ szukaj: "nginx", jadro: false }));
  await szukaj(strona, "postgres");
  wynik("lista: szukanie po koncie", (await wierszeListy(strona).count()) === 1 && /psql/.test(await tekst(wierszeListy(strona).first())));
  await szukaj(strona, "port 3000");
  wynik("lista: szukanie po fragmentach polecenia (każde słowo musi pasować)", (await wierszeListy(strona).count()) === 1 && /node serwer\.js/.test(await tekst(wierszeListy(strona).first())));
  await szukaj(strona, "4003");
  wynik("lista: szukanie po numerze procesu", (await wierszeListy(strona).count()) === 1 && /psql/.test(await tekst(wierszeListy(strona).first())));

  await szukaj(strona, "nie-ma-takiego-procesu");
  const pusty = strona.locator('[data-table^="procesy-lista"] tbody .data-table-empty');
  wynik("lista: brak wyników pokazuje komunikat z „Wyczyść wyszukiwanie”", /Żaden proces nie pasuje do wyszukiwania\./.test(await tekst(pusty)) && (await pusty.locator("button", { hasText: "Wyczyść wyszukiwanie" }).count()) === 1, await tekst(wynikListy(strona)));
  await pusty.locator("button", { hasText: "Wyczyść wyszukiwanie" }).click();
  await czekajNaLicznik((l) => l.ostatniOdczytZarzadzania.parametry.szukaj === "");
  await wierszeListy(strona).first().waitFor({ timeout: 8000 });
  wynik("lista: „Wyczyść wyszukiwanie” czyści pole i pobiera pełną listę", (await pole(strona).inputValue()) === "" && (await wierszeListy(strona).count()) >= 25);

  await strona.locator("#zarz-procesy-lista-rodzaj").selectOption("tak");
  await szukaj(strona, "kthreadd");
  const jadro = wierszeListy(strona).first();
  wynik("lista: wątki jądra tylko na żądanie, z zablokowanym zakończeniem", JSON.stringify((await odczytListy()).parametry) === JSON.stringify({ szukaj: "kthreadd", jadro: true })
    && (await wierszeListy(strona).count()) === 1 && JSON.stringify(await menuProcesu(jadro)).includes('["prc-end","true"]'), JSON.stringify(await menuProcesu(jadro)));
  wynik("lista: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Procesy: zakończenie z listy, szczegóły procesu spoza stanu, drugi serwer ---------- */

async function scenariuszZakonczeniaZListy(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, PROCESY);
  await przyciskSzukaj(strona).click();
  await wierszeListy(strona).first().waitFor({ timeout: 8000 });
  await szukaj(strona, "node");
  const wiersz = wierszeListy(strona).first();
  await zMenu(wiersz, "prc-end");
  const okno = strona.locator("#okno-akcji");
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  let l = await licznik();
  wynik("zakończenie: okno potwierdzenia dla procesu z listy (ta sama akcja co dotąd)", l.ostatniePrzygotowanie.akcja === "zakoncz-proces" && l.ostatniePrzygotowanie.cel.pid === 4002 && l.ostatniePrzygotowanie.cel.start === "94002" && l.ostatniePrzygotowanie.serwer === "danaco-nexus", JSON.stringify(l.ostatniePrzygotowanie));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  await okno.locator("#okno-zamknij-koncowe").click();
  l = await licznik();
  wynik("zakończenie: usługa dostała numer i czas startu procesu", l.zakonczProces && l.zakonczProces.length === 1 && l.zakonczProces[0].pid === 4002, JSON.stringify(l.zakonczProces));
  await strona.waitForFunction(() => document.querySelectorAll('[data-table^="procesy-lista"] tbody .data-table-empty').length === 1, null, { timeout: 10000 });
  wynik("zakończenie: lista odświeża się sama i nie ma już zakończonego procesu", (await tekst(strona.locator('[data-table^="procesy-lista"] tbody'))).includes("Żaden proces nie pasuje do wyszukiwania"));

  await szukaj(strona, "nginx");
  const krytyczny = wierszeListy(strona).first();
  wynik("zakończenie: proces krytycznej usługi ma dostępne „Zakończ” i nie ma napisu o ochronie", JSON.stringify(await menuProcesu(krytyczny)).includes('["prc-end",null]') && !/chronion/i.test(await tekst(krytyczny)), JSON.stringify(await menuProcesu(krytyczny)));
  await zMenu(krytyczny, "prc-end");
  const oknoKrytyczne = strona.locator("#okno-akcji");
  await oknoKrytyczne.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("zakończenie: okno procesu krytycznego opisuje skutek, ma „Zakończ” i „Anuluj” i nie prosi o wpisanie słów",
    /Obiekt krytyczny dla serwera/.test(await tekst(oknoKrytyczne.locator(".repair-window-krytyczne"))) && /obsługę stron/.test(await tekst(oknoKrytyczne))
    && (await oknoKrytyczne.locator("#okno-wykonaj", { hasText: "Zakończ" }).count()) === 1 && (await oknoKrytyczne.locator("button", { hasText: "Anuluj" }).count()) >= 1
    && (await oknoKrytyczne.locator("#okno-potwierdzenie").count()) === 0, await tekst(oknoKrytyczne));
  await oknoKrytyczne.locator("button", { hasText: "Anuluj" }).first().click();
  await strona.waitForFunction(() => { const o = document.querySelector("#okno-akcji"); return !o || !o.querySelector("#okno-wykonaj") || o.hidden || o.open === false; }, null, { timeout: 5000 });

  await szukaj(strona, "psql");
  await wierszeListy(strona).first().locator("a.table-nazwa-wiersza").click();
  // Widok listy też spełnia warunek `czekajNaWidok`, a strona procesu rysuje się chwilę po zmianie adresu.
  await strona.waitForFunction(() => /psql/.test((document.querySelector("#tytul-widoku") || {}).innerText || ""), null, { timeout: 8000 });
  await czekajNaWidok(strona);
  wynik("szczegóły: nazwa z listy prowadzi do strony procesu spoza stanu serwera", (await hash(strona)) === "#/serwer/danaco-nexus/procesy/4003-94003", await hash(strona));
  const widok = await tekst(strona.locator("#widok"));
  wynik("szczegóły: strona pokazuje polecenie, katalog roboczy i przycisk zakończenia", /Polecenie uruchomienia/.test(widok) && /psql -h baza\.example/.test(widok) && /Katalog roboczy/.test(widok)
    && (await strona.locator('#widok [data-element-sciezki="/srv/dane/psql"]').count()) === 1 && (await strona.locator("#widok button", { hasText: "Zakończ proces" }).count()) === 1, widok.slice(0, 300));
  const eksplorator = await strona.locator('#widok [data-element-sciezki="/srv/dane/psql"] [data-dzialanie-sciezki="eksplorator"]').first().getAttribute("href");
  wynik("szczegóły: katalog roboczy ma link do eksploratora", eksplorator === "#/serwer/danaco-nexus/pliki/" + encodeURIComponent("/srv/dane/psql"), eksplorator);
  await strona.goBack();
  await czekajNaWidok(strona);
  wynik("szczegóły: powrót zachowuje pobraną listę i wyszukiwanie", (await pole(strona).inputValue()) === "psql" && (await wierszeListy(strona).count()) === 1);

  await przejdz(strona, PROCESY_DRUGIEGO);
  await przyciskSzukaj(strona).click();
  await czekajNaLicznik((l2) => l2.ostatniOdczytZarzadzania && l2.ostatniOdczytZarzadzania.serwer === "danaco-server");
  await wierszeListy(strona).first().waitFor({ timeout: 8000 });
  wynik("drugi serwer: lista idzie odczytem na danaco-server, osobno od pierwszego", (await odczytListy()).serwer === "danaco-server" && (await pole(strona).inputValue()) === "");
  await szukaj(strona, "pomocnik-3");
  await zMenu(wierszeListy(strona).first(), "prc-end");
  await strona.locator("#okno-akcji #okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("drugi serwer: zakończenie idzie akcją na danaco-server", (await licznik()).ostatniePrzygotowanie.serwer === "danaco-server");
  await strona.keyboard.press("Escape");
  wynik("zakończenie: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Procesy: stany błędu, ucięcia i ponowienia ---------- */

async function scenariuszStanowListy(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, PROCESY);
  await stub("/_ustaw", { procesyLista: "blad" });
  await przyciskSzukaj(strona).click();
  const wynikSekcji = wynikListy(strona);
  await wynikSekcji.locator('[data-resource-state="error"], .message, [role="alert"]').first().waitFor({ timeout: 8000 });
  wynik("stany: błąd odczytu z komunikatem po polsku i „Spróbuj ponownie”", /Nie udało się odczytać listy procesów z systemu\./.test(await tekst(wynikSekcji)) && (await wynikSekcji.locator("button", { hasText: /Spróbuj ponownie|Ponów/ }).count()) === 1, await tekst(wynikSekcji));
  await stub("/_ustaw", { procesyLista: "ok" });
  await wynikSekcji.locator("button", { hasText: /Spróbuj ponownie|Ponów/ }).click();
  await wierszeListy(strona).first().waitFor({ timeout: 8000 });
  wynik("stany: ponowienie pobiera listę", (await wierszeListy(strona).count()) === 54 && !/Nie udało się odczytać listy procesów/.test(await tekst(wynikSekcji)));
  await stub("/_ustaw", { procesyLista: "blad" });
  await przyciskSzukaj(strona).click();
  await strona.waitForFunction(() => /Nie udało się odczytać listy procesów/.test((document.querySelector('[data-section="procesy-wynik"]') || {}).textContent || ""), null, { timeout: 8000 });
  wynik("stany: błąd przy odświeżaniu zostawia poprzednią listę", (await wierszeListy(strona).count()) === 54 && /sprzed|poprzedni/i.test(await tekst(wynikSekcji)), await tekst(wynikSekcji));
  await stub("/_ustaw", { procesyLista: "ucieta" });
  await przyciskSzukaj(strona).click();
  await strona.waitForFunction(() => /Zawęż wyszukiwanie/.test((document.querySelector('[data-section="procesy-wynik"]') || {}).textContent || ""), null, { timeout: 8000 });
  wynik("stany: ucięta lista mówi, ile pasuje, i prosi o zawężenie", /Pokazano 54 z 604 pasujących procesów/.test(await tekst(wynikSekcji)) && /Zawęż wyszukiwanie/.test(await tekst(strona.locator("#widok"))), await tekst(wynikSekcji));
  wynik("stany: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Dyski: pomiar w głąb, otwieranie i usuwanie do kosza ---------- */

const tabelaPomiaru = (strona) => strona.locator('[data-table^="dyski-pomiar"]');
const wierszePomiaru = (strona) => tabelaPomiaru(strona).locator("tbody tr[data-row]");
const wierszKatalogu = (strona, sciezka) => wierszePomiaru(strona).filter({ has: strona.locator(`[data-element-sciezki="${sciezka}"]`) });
async function zmierz(strona, sciezka) {
  const pole0 = strona.locator("#zarz-sciezka-pomiaru");
  await pole0.fill(sciezka);
  await strona.locator('button[data-klucz="dyski|zmierz"]').click();
  await tabelaPomiaru(strona).waitFor({ timeout: 15000 });
}

async function scenariuszPomiaruWGlab(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, DYSKI);
  await zmierz(strona, "/");
  wynik("pomiar: wynik ma trzy podkatalogi z działaniami przy wierszu", (await wierszePomiaru(strona).count()) === 3 && (await tabelaPomiaru(strona).locator('[data-akcja="table-action"]').count()) === 3 && (await tabelaPomiaru(strona).locator('[data-akcja="table-select"]').count()) === 3);
  const wiersz = wierszKatalogu(strona, "/projekty");
  const dzialania = [await wiersz.locator('[data-akcja="table-action"]').allTextContents().then((l) => l.map((t) => t.trim())), await wiersz.locator('[role="menuitem"]').evaluateAll((el) => el.map((x) => x.getAttribute("data-akcja")).filter((a) => a !== "table-action"))];
  wynik("pomiar: przy wierszu „Zmierz głębiej”, „Otwórz” i „Usuń do kosza”", JSON.stringify(dzialania) === JSON.stringify([["Zmierz głębiej"], ["dsk-open", "dsk-remove"]]), JSON.stringify(dzialania));
  const otworz0 = await wiersz.locator('a[data-akcja="dsk-open"]').getAttribute("href");
  wynik("pomiar: „Otwórz” prowadzi do katalogu w eksploratorze", otworz0 === "#/serwer/danaco-nexus/pliki/" + encodeURIComponent("/projekty"), otworz0);
  wynik("pomiar: „Wyżej” nie ma dla korzenia, a „Otwórz ten katalog” jest", (await strona.locator('button[data-klucz="dyski|pomiar|wyzej"]').count()) === 0 && (await strona.locator('a[data-klucz="dyski|pomiar|otworz"]').getAttribute("href")) === "#/serwer/danaco-nexus/pliki");

  await dtKlikAkcje(wiersz.locator('[data-akcja="table-action"]'));
  await czekajNaLicznik((l) => l.ostatniOdczytZarzadzania.odczyt === "pomiar-wynik");
  await strona.waitForFunction(() => document.querySelector('[data-element-sciezki="/projekty/projekty"]'), null, { timeout: 15000 });
  const start = (await licznik()).ostatniOdczytZarzadzania;
  wynik("pomiar: „Zmierz głębiej” mierzy wybrany podkatalog i wpisuje go w pole", /Katalog \/projekty zajmuje/.test(await tekst(strona.locator("#widok"))) && (await strona.locator("#zarz-sciezka-pomiaru").inputValue()) === "/projekty" && start.serwer === "danaco-nexus");
  const wyzej = strona.locator('button[data-klucz="dyski|pomiar|wyzej"]');
  wynik("pomiar: „Wyżej” prowadzi do katalogu nadrzędnego", /^wyżej: \/$/i.test(await tekst(wyzej)), await tekst(wyzej));
  await wyzej.click();
  await strona.waitForFunction(() => document.querySelector('[data-element-sciezki="/kosz"]'), null, { timeout: 15000 });
  wynik("pomiar: po „Wyżej” znów widać pomiar korzenia", /Katalog \/ zajmuje/.test(await tekst(strona.locator("#widok"))));

  await zMenu(wierszKatalogu(strona, "/kosz"), "dsk-remove");
  const okno = strona.locator("#okno-akcji");
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  let l = await licznik();
  wynik("usuwanie: okno z wysokim ryzykiem, bez pola do wpisywania nazwy katalogu", l.ostatniePrzygotowanie.akcja === "usun-katalog" && l.ostatniePrzygotowanie.cel.sciezka === "/kosz"
    && /Ryzyko wysokie/.test(await tekst(okno)) && (await okno.locator("input, textarea").count()) === 0 && !/wpisz/i.test(await tekst(okno)) && /Zmierzony rozmiar katalogu: 2,5\s*GiB/.test(await tekst(okno)), (await tekst(okno)).slice(0, 400));
  wynik("usuwanie: samo otwarcie okna nie wykonuje akcji", (await licznik()).wykonaj === 0);
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("usuwanie: komunikat po polsku o przeniesieniu do kosza", /Katalog \/kosz trafił do kosza\./.test(await tekst(okno)));
  await okno.locator("#okno-zamknij-koncowe").click();
  l = await licznik();
  wynik("usuwanie: usługa dostała ścieżkę i token, bez wpisanej nazwy", l.usunKatalog && l.usunKatalog.length === 1 && l.usunKatalog[0].cel.sciezka === "/kosz" && !l.usunKatalog[0].pola.includes("potwierdzenie"), JSON.stringify(l.usunKatalog));
  await strona.waitForFunction(() => !document.querySelector('[data-element-sciezki="/kosz"]') && document.querySelector('[data-element-sciezki="/projekty"]'), null, { timeout: 15000 });
  wynik("usuwanie: pomiar odświeża się sam i nie pokazuje usuniętego katalogu", (await wierszePomiaru(strona).count()) === 2);
  await zrzut(strona, "pomiar-1366", tabelaPomiaru(strona));

  await wierszePomiaru(strona).first().locator('[data-akcja="table-select"]').check();
  await wierszePomiaru(strona).nth(1).locator('[data-akcja="table-select"]').check();
  await tabelaPomiaru(strona).locator('button[data-akcja="bulk-usun-katalog"]').click();
  const potwierdzenie = strona.locator("#okno-potwierdzenia");
  await potwierdzenie.waitFor({ state: "visible", timeout: 5000 });
  wynik("usuwanie zbiorcze: jedno okno z listą katalogów i wysokim ryzykiem", /Przenieść do kosza: 2 katalogi\?/.test(await tekst(potwierdzenie)) && /Ryzyko/i.test(await tekst(potwierdzenie)), (await tekst(potwierdzenie)).slice(0, 200));
  await potwierdzenie.locator('[data-akcja="confirm-cancel"]').click();

  await przejdz(strona, "#/serwer/danaco-server/dyski");
  await zmierz(strona, "/");
  await zMenu(wierszePomiaru(strona).filter({ has: strona.locator('[data-element-sciezki="/projekty"]') }), "dsk-remove");
  await strona.locator("#okno-akcji #okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("usuwanie: na drugim serwerze akcja idzie na danaco-server", (await licznik()).ostatniePrzygotowanie.serwer === "danaco-server");
  await strona.keyboard.press("Escape");
  wynik("pomiar: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Dyski: macierze RAID i zdrowie dysków ---------- */

const blokZdrowia = (strona) => strona.locator('[data-section="dyski-zdrowie"]');
const wierszeTekst = (strona, klucz) => strona.locator(`[data-table="${klucz}"] tbody tr[data-row]`).evaluateAll((l) => l.map((r) => r.textContent.replace(/\s+/g, " ")));

async function scenariuszMacierzy(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, DYSKI);
  await rozwinSekcje(strona, "dyski-zdrowie");
  const blok = blokZdrowia(strona);
  const wiersze = await wierszeTekst(strona, KLUCZ_MACIERZY);
  wynik("macierze: cztery macierze serwera, wszystkie sprawne", wiersze.length === 4 && wiersze.every((w) => /Sprawna/.test(w)), JSON.stringify(wiersze));
  wynik("macierze: RAID 0 jest opisany jako macierz bez nadmiarowości", wiersze.filter((w) => /RAID 0 · bez nadmiarowości/.test(w)).length === 3 && /RAID 1(?! · bez)/.test(wiersze.find((w) => /^ ?md1/.test(w))));
  wynik("macierze: informacja, że uszkodzenie dysku niszczy dane macierzy RAID 0", /Macierze md2, md5, md3 to RAID 0 bez nadmiarowości: uszkodzenie któregokolwiek dysku niszczy ich dane/.test(await tekst(blok)), (await tekst(blok)).slice(0, 300));
  const punkty = await blok.locator("[data-element-sciezki]").evaluateAll((l) => l.map((e) => e.getAttribute("data-element-sciezki")));
  wynik("macierze: punkty montowania z menu otwierającym eksplorator", punkty.length === 0 || JSON.stringify(punkty.sort()) === JSON.stringify(["/", "/boot/efi", "/danaco-nexus"]), JSON.stringify(punkty));
  const dyski = await wierszeTekst(strona, KLUCZ_DYSKOW);
  wynik("dyski: dwa dyski NVMe ze stanem, zużyciem, temperaturą i czasem pracy", dyski.length === 2 && dyski.every((d) => /Sprawny/.test(d) && /SAMSUNG MZQL2960HCJR-00A07/.test(d) && /0%/.test(d) && /°C/.test(d)) && /53 dni/.test(dyski[0]), JSON.stringify(dyski));
  wynik("dyski: tekst o odczycie i tylko do odczytu", /Tylko odczyt: strona niczego tu nie zmienia\./.test(await tekst(blok)) && /Stan dysków odczytano/.test(await tekst(blok)));
  wynik("dyski: podsumowanie macierzy bez plakietki alarmu", /wszystkie sprawne/i.test(await strona.locator('[data-section="dyski-podsumowanie"] [data-fact="macierze"]').textContent()), await strona.locator('[data-section="dyski-podsumowanie"] [data-fact="macierze"]').textContent());
  wynik("dyski: sprawny sprzęt nie zapala znacznika krytycznego obszaru", (await strona.locator('.areas-link[href$="/dyski"] .header-znacznik-liczby-krytyczne').count()) === 0);
  await zrzut(strona, "macierze-1366", blok);

  await stub("/_stan", wczytajStan("stan-zdegradowany.json"));
  await strona.waitForFunction(() => /Zdegradowana/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  const zdegradowana = (await wierszeTekst(strona, KLUCZ_MACIERZY)).find((w) => /md1/.test(w)) || "";
  wynik("macierze: zdegradowana macierz z liczbą dysków i postępem odbudowy", /Zdegradowana/.test(zdegradowana) && /działa 1 z 2 dysków/.test(zdegradowana) && /odbudowa 8,4%/.test(zdegradowana), zdegradowana);
  wynik("macierze: uszkodzony dysk członka jest opisany", /nvme1n1p1 \(uszkodzony\)/.test(zdegradowana), zdegradowana);
  const znacznik = blok.locator(`[data-table="${KLUCZ_MACIERZY}"] .disks-zdrowie-znacznik`, { hasText: "(uszkodzony)" });
  wynik("macierze: znacznik „(uszkodzony)” nie łamie się w środku", (await znacznik.count()) === 1 && (await znacznik.evaluate((el) => getComputedStyle(el).whiteSpace)) === "nowrap");
  const krytyczny = (await wierszeTekst(strona, KLUCZ_DYSKOW)).find((w) => /\/dev\/nvme1/.test(w)) || "";
  wynik("dyski: dysk w stanie krytycznym z powodem", /Krytyczny/.test(krytyczny) && /ostrzeżenie krytyczne/.test(krytyczny) && /Nieusuwalne błędy|nieusuwalne błędy danych: 4/.test(krytyczny), krytyczny);
  wynik("dyski: obszar Dyski ma znacznik krytyczny w panelu", (await strona.locator('.areas-link[href$="/dyski"] .header-znacznik-liczby-krytyczne').count()) === 1);
  await zrzut(strona, "macierze-zdegradowana-1366", blok);
  await przejdz(strona, ALARMY);
  await strona.locator("#widok [data-table]").first().waitFor({ timeout: 10000 });
  const alarmy = await tekst(strona.locator("#widok"));
  wynik("alarmy: zdegradowana macierz i dysk krytyczny są alarmami krytycznymi", /Macierz RAID md1 \(raid1\) jest zdegradowana: działa 1 z 2 dysków/.test(alarmy) && /Dysk \/dev\/nvme1 \(SAMSUNG MZQL2960HCJR-00A07\)/.test(alarmy), alarmy.slice(0, 500));
  await przejdz(strona, DYSKI);
  await blokZdrowia(strona).waitFor({ timeout: 8000 });
  wynik("macierze: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Dyski, które przestały odpowiadać ---------- */

async function scenariuszDyskowBezOdczytu(przegladarka) {
  for (const szerokosc of [1366, 400]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, DYSKI, { szerokosc });
    await rozwinSekcje(strona, "dyski-zdrowie");
    await stub("/_stan", wczytajStan("stan-dyski-bez-odczytu.json"));
    const blok = blokZdrowia(strona);
    await strona.waitForFunction(() => /Ocena z poprzedniego odczytu/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
    const wiersze = await wierszeTekst(strona, KLUCZ_DYSKOW);
    const sprawny = wiersze.find((w) => /\/dev\/nvme0/.test(w)) || "";
    const zachowany = wiersze.find((w) => /\/dev\/nvme1/.test(w)) || "";
    const nieodczytany = wiersze.find((w) => /\/dev\/nvme2/.test(w)) || "";
    wynik(`dyski bez odczytu ${szerokosc} px: odczytany dysk jest sprawny i nie ma dopisku o poprzednim odczycie`, /Sprawny/.test(sprawny) && !/poprzedniego odczytu/.test(sprawny), sprawny);
    wynik(`dyski bez odczytu ${szerokosc} px: ocena krytyczna zachowana z czasem odczytu`, /Krytyczny/.test(zachowany) && /Ocena z poprzedniego odczytu \([^)]*\d{1,2}:\d{2}\)/.test(zachowany) && /ostrzeżenie krytyczne/.test(zachowany), zachowany);
    wynik(`dyski bez odczytu ${szerokosc} px: dysk bez żadnej oceny to „Nie odczytano” bez dopisku`, /Nie odczytano/.test(nieodczytany) && !/poprzedniego odczytu/.test(nieodczytany), nieodczytany);
    wynik(`dyski bez odczytu ${szerokosc} px: zachowana ocena krytyczna jest na wierzchu tabeli (problemy najpierw)`, /nvme1/.test((await wierszeTekst(strona, KLUCZ_DYSKOW))[0]), (await wierszeTekst(strona, KLUCZ_DYSKOW))[0]);
    wynik(`dyski bez odczytu ${szerokosc} px: bez przewijania w poziomie`, await bezNadmiaru(strona));
    await zrzut(strona, `dyski-bez-odczytu-${szerokosc}`, blok.locator(`[data-table="${KLUCZ_DYSKOW}"]`));
    wynik(`dyski bez odczytu ${szerokosc} px: brak błędów skryptu`, bledy.length === 0, bledy.join(" | "));
    await kontekst.close();
  }
}

/* ---------- Telefon 400 px ---------- */

async function scenariuszTelefonu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, PROCESY, { szerokosc: 400 });
  await przyciskSzukaj(strona).click();
  await wierszeListy(strona).first().waitFor({ timeout: 8000 });
  wynik("telefon: lista procesów bez przewijania w poziomie", await bezNadmiaru(strona));
  const wysokosci = await wierszeListy(strona).first().locator('[data-akcja="more"]').evaluateAll((l) => l.map((b) => Math.round(b.getBoundingClientRect().height)));
  wynik("telefon: przycisk menu „⋯” w wierszu ma co najmniej 24 px (cel dotyku WCAG 2.2)", wysokosci.length > 0 && wysokosci.every((x) => x >= 24), JSON.stringify(wysokosci));
  const wysokoscPrzycisku = await przyciskSzukaj(strona).evaluate((b) => Math.round(b.getBoundingClientRect().height));
  wynik("telefon: przycisk wyszukiwania ma co najmniej 44 px", wysokoscPrzycisku >= 44, String(wysokoscPrzycisku));
  await zrzut(strona, "lista-400", blokListy(strona));
  await przejdz(strona, DYSKI);
  await zmierz(strona, "/");
  wynik("telefon: pomiar katalogów bez przewijania w poziomie", await bezNadmiaru(strona));
  const przyciski = await wierszePomiaru(strona).first().locator('.data-table-actions .action-menu-toggle').evaluateAll((l) => l.map((b) => Math.round(b.getBoundingClientRect().height)));
  wynik("telefon: działania przy wierszu pomiaru mają co najmniej 24 px", przyciski.length >= 1 && przyciski.some((x) => x >= 24), JSON.stringify(przyciski));
  await zrzut(strona, "pomiar-400", tabelaPomiaru(strona));
  await rozwinSekcje(strona, "dyski-zdrowie");
  wynik("telefon: macierze i dyski bez przewijania w poziomie", await blokZdrowia(strona).isVisible() && await bezNadmiaru(strona));
  await zrzut(strona, "macierze-400", blokZdrowia(strona));
  wynik("telefon: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Dostępność (axe-core) ---------- */

async function scenariuszDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  if (axe === null) {
    console.log("POMIN  dostępność procesów i dysków: brak biblioteki axe-core (ustaw AXE_CORE na ścieżkę axe.min.js)");
    return;
  }
  for (const szerokosc of [1366, 400]) {
    const { kontekst, strona } = await otworz(przegladarka, PROCESY, { szerokosc });
    await przyciskSzukaj(strona).click();
    await wierszeListy(strona).first().waitFor({ timeout: 8000 });
    let naruszenia = await naruszeniaAxe(strona, axe);
    wynik(`dostępność ${szerokosc} px: lista procesów`, naruszenia.length === 0, naruszenia.join("; "));
    await przejdz(strona, DYSKI);
    await rozwinSekcje(strona, "dyski-zdrowie");
    await zmierz(strona, "/");
    naruszenia = await naruszeniaAxe(strona, axe);
    wynik(`dostępność ${szerokosc} px: macierze, dyski i pomiar katalogów`, naruszenia.length === 0, naruszenia.join("; "));
    await stub("/_stan", wczytajStan("stan-zdegradowany.json"));
    await strona.waitForFunction(() => /Zdegradowana/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
    naruszenia = await naruszeniaAxe(strona, axe);
    wynik(`dostępność ${szerokosc} px: zdegradowana macierz i dysk krytyczny`, naruszenia.length === 0, naruszenia.join("; "));
    await stub("/_stan", wczytajStan("stan.json"));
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
    const wszystkie = { scenariuszListyProcesow, scenariuszZakonczeniaZListy, scenariuszStanowListy, scenariuszPomiaruWGlab, scenariuszMacierzy, scenariuszDyskowBezOdczytu, scenariuszTelefonu, scenariuszDostepnosci };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", SCENARIUSZ_POCZATKOWY);
      await stub("/_stan", wczytajStan("stan.json"));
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
