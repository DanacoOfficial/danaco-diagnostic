// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze elementu ścieżki, parametrów adresu widoku, terminala w zadanym katalogu i operacji na wielu zaznaczonych w eksploratorze,
// w prawdziwej przeglądarce na serwerze próbnym API. Każdy scenariusz otwiera własną kartę, a serwer próbny jest zerowany przed każdym.
// Uruchomienie: node paths.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const USLUGA = "#/serwer/danaco-nexus/uslugi/danaco-zapis-kontrola.service";
const PLIK_USLUGI = "/etc/systemd/system/danaco-zapis-kontrola.service";
const PROCES = "#/serwer/danaco-nexus/procesy/7002-8002";
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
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
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "sciezki-" + nazwa + ".png"), fullPage: false });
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

async function otworz(przegladarka, trasa, opcje = {}) {
  const szerokosc = opcje.szerokosc || 1366;
  const kontekst = await przegladarka.newContext({
    viewport: { width: szerokosc, height: szerokosc < 600 ? 800 : 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light",
    permissions: ["clipboard-read", "clipboard-write"],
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
// Chromium nie zachowuje pewnie sessionStorage stron file:// przy przeładowaniu, więc pamięć karty (w niej terminal do wznowienia)
// przechodzi przez window.name, jak w terminal.cjs i scenarios.cjs.
const PREFIKS_PAMIECI_KARTY = "danaco-test-pamiec-karty:";
async function przeladujZPamieciaKarty(strona) {
  await strona.addInitScript((prefiks) => {
    if (!window.name.startsWith(prefiks)) return;
    const wpisy = JSON.parse(window.name.slice(prefiks.length));
    window.name = "";
    sessionStorage.clear();
    for (const [klucz, wartosc] of wpisy) sessionStorage.setItem(klucz, wartosc);
  }, PREFIKS_PAMIECI_KARTY);
  await strona.evaluate((prefiks) => { window.name = prefiks + JSON.stringify(Object.entries(sessionStorage)); }, PREFIKS_PAMIECI_KARTY);
  await strona.reload();
}
const czekajNaWidok = (strona) => strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 });
async function przejdz(strona, trasa) {
  await strona.evaluate((t) => { location.hash = t; }, trasa);
  await czekajNaWidok(strona);
}
const hash = (strona) => strona.evaluate(() => location.hash);
const element = (strona, sciezka) => strona.locator(`[data-element-sciezki="${sciezka}"]`);
// Witryny i Dyski na klockach: elementy ścieżek leżą w rozwinięciu wiersza tabeli (`?row=`, jedno naraz), więc najpierw rozwijany jest wiersz, który je ma.
async function rozwinWiersz(strona, tabela, fragment) {
  const wiersz = strona.locator(`#widok [data-table^="${tabela}"] tr[data-row]`, fragment ? { hasText: fragment } : {}).first();
  await wiersz.waitFor({ timeout: 8000 });
  if ((await wiersz.getAttribute("data-rozwiniety")) !== "true") await wiersz.locator('[data-akcja="table-toggle"]').click();
  await strona.locator("#widok tr[data-detail] .fact-list").first().waitFor({ timeout: 8000 });
  await strona.waitForFunction(() => { const e = document.querySelector("#widok tr[data-detail] [data-element-sciezki]"); if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; }, null, { timeout: 8000 }).catch(async () => {
    console.log("DIAG rozwinWiersz: element ścieżki niewidoczny — " + await strona.evaluate(() => { const e = document.querySelector("#widok [data-element-sciezki]"); if (!e) return "brak elementu; detail=" + document.querySelectorAll("#widok tr[data-detail]").length; const ch = []; for (let n = e; n && n !== document.body; n = n.parentElement) { const s = getComputedStyle(n); const r = n.getBoundingClientRect(); ch.push(n.tagName + "." + (n.className || "") + "[" + s.display + "," + s.visibility + "," + Math.round(r.width) + "x" + Math.round(r.height) + (n.hidden ? ",hidden" : "") + "]"); } return ch.join(" < "); }));
  });
}
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
// Audyt obejmuje elementy tej paczki (element ścieżki, formularz operacji na zaznaczonych, pasek zaznaczonych); resztę widoków sprawdza scenarios.cjs.
async function naruszeniaAxe(strona, axe, zakres) {
  await strona.mouse.move(4, 300);
  await pauza(400);
  await strona.evaluate(axe);
  return strona.evaluate(async ([znaczniki, selektor]) => (await window.axe.run({ include: [selektor] }, { runOnly: { type: "tag", values: znaczniki } }))
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")), [ZNACZNIKI_AXE, zakres]);
}
const ZAKRES_ELEMENTOW = "#widok .path-element, #widok [data-zaznaczone], #widok [data-files=\"operation-form\"]";
const ETYKIETY_STANOW = { dziala: /Połączono/, blad: /Nie otwarto/ };
async function czekajNaTerminal(strona, stan) {
  await strona.waitForFunction((w) => { const el = document.querySelector('[data-terminal="state"] .badge'); return !!el && new RegExp(w).test(el.textContent); }, ETYKIETY_STANOW[stan].source, { timeout: 10000 });
}
const ekranTerminala = (strona) => strona.evaluate(() => {
  const g = document.querySelector("#terminal-gospodarz .terminal-gospodarz");
  return g && g.shadowRoot ? Array.from(g.shadowRoot.querySelectorAll(".xterm-rows > div")).map((d) => d.textContent.replace(/\u00a0/g, " ").trimEnd()).join("\n") : "";
});
// Lista plików to klocek data-table: wiersz po nazwie wpisu, zaznaczenie polem wiersza, akcje terminala w szkielecie strony (c4).
const wierszPliku = (strona, nazwa) => strona.locator(`[data-row="${nazwa}"]`);
const czekajNaListe = (strona) => strona.locator("[data-row]").first().waitFor({ timeout: 8000 });
const zaznaczone = (strona) => strona.locator('[data-zaznaczony="true"]');
async function zaznacz(strona, nazwy) {
  for (const nazwa of nazwy) await wierszPliku(strona, nazwa).locator('input[data-akcja="table-select"]').check();
}
const STAN_TERMINALA = '[data-terminal="state"]';
const AKCJE_STRONY = ".header-strony-akcje";
async function zMenuStrony(strona, akcja) {
  const pozycja = strona.locator(AKCJE_STRONY + ' [data-akcja="' + akcja + '"]');
  if (!(await pozycja.isVisible())) await strona.locator(AKCJE_STRONY + ' [data-akcja="more"]').click();
  await pozycja.click();
}
// Tekst strony terminala z paska stanu i powodu błędu (stan sesji to Resource, komunikat usługi stoi w jego bloku).
const tekstStanuTerminala = (strona) => strona.locator("[data-terminal=bar]").innerText();
const komunikatPlikow = (strona) => strona.locator("#widok .window-sukces, #widok .field-blad").first().innerText().catch(() => "");

/* ---------- Parametry adresu: rozbiór, budowa i powrót historią ---------- */

async function scenariuszParametrowAdresu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/serwer/danaco-nexus/pliki/%2Fsrv%2Fdane?plik=notatki.txt");
  await zaznaczone(strona).first().waitFor({ timeout: 8000 });
  wynik("adres: ?plik= zaznacza wpis w eksploratorze", (await zaznaczone(strona).count()) === 1 && (await zaznaczone(strona).first().getAttribute("data-row")) === "notatki.txt");
  for (const [opis, zapytanie] of [["„..”", "plik=.."], ["ukośnik w nazwie", "plik=..%2Fetc%2Fhosts"], ["znak sterujący", "plik=notatki.txt%0A"], ["nieznana nazwa parametru", "plk=notatki.txt"]]) {
    await przejdz(strona, "#/serwer/danaco-nexus/pliki/%2Fetc");
    await czekajNaListe(strona);
    await przejdz(strona, "#/serwer/danaco-nexus/pliki/%2Fsrv%2Fdane?" + zapytanie);
    await czekajNaListe(strona);
    await pauza(200);
    wynik("adres: niepoprawny parametr (" + opis + ") jest pomijany bez zaznaczenia i bez komunikatu", (await zaznaczone(strona).count()) === 0 && !/W tym katalogu nie ma/.test(await strona.locator("#widok").innerText()));
  }
  await przejdz(strona, "#/serwer/danaco-nexus/pliki/%2Fsrv%2Fdane?plik=notatki.txt");
  await zaznaczone(strona).first().waitFor({ timeout: 8000 });
  await przejdz(strona, USLUGA);
  await strona.goBack();
  await czekajNaWidok(strona);
  await czekajNaListe(strona);
  wynik("adres: „wstecz” odtwarza widok z parametrem", (await hash(strona)).endsWith("?plik=notatki.txt") && (await zaznaczone(strona).count()) === 1, await hash(strona));

  const specjalny = "/srv/a?b#c&d=e f+g";
  for (const [zapytanie, oczekiwany] of [["katalog=" + encodeURIComponent(specjalny) + "&obcy=1", specjalny], ["katalog=wzgledny", null], ["katalog=%2Fa%0Ab", null]]) {
    await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok" });
    const terminal = await otworz(przegladarka, "#/serwer/danaco-nexus/terminal?" + zapytanie);
    await czekajNaTerminal(terminal.strona, "dziala");
    const otwarcia = (await licznik()).terminal.otworz;
    wynik("adres: terminal z „?" + zapytanie.slice(0, 30) + "” otwiera się " + (oczekiwany ? "w tym katalogu" : "w katalogu domowym"), otwarcia.length === 1 && otwarcia[0].katalog === oczekiwany, JSON.stringify(otwarcia.map((o) => o.katalog)));
    bledy.push(...terminal.bledy);
    await terminal.kontekst.close();
  }
  wynik("adres: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Element ścieżki w szczegółach usługi: pełna ścieżka, działania, schowek, eksplorator ---------- */

async function scenariuszElementuWUsludze(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, USLUGA);
  const plikJednostki = element(strona, PLIK_USLUGI);
  const katalogRoboczy = element(strona, "/srv/dane");
  wynik("usługa: plik jednostki i katalog roboczy pokazane w całości", (await plikJednostki.locator("[data-sciezka=text]").innerText()) === PLIK_USLUGI && (await katalogRoboczy.locator("[data-sciezka=text]").innerText()) === "/srv/dane");
  const dzialaniaPliku = await plikJednostki.locator("[data-sciezka=actions] [data-dzialanie-sciezki]").evaluateAll((l) => l.map((e) => [e.dataset.dzialanieSciezki, e.getAttribute("href")]));
  wynik("usługa: plik ma eksplorator z zaznaczeniem pliku, podgląd i kopiowanie (bez terminala)",
    JSON.stringify(dzialaniaPliku) === JSON.stringify([["eksplorator", "#/serwer/danaco-nexus/pliki/%2Fetc%2Fsystemd%2Fsystem?plik=danaco-zapis-kontrola.service"], ["podglad", "#/serwer/danaco-nexus/edycja/" + encodeURIComponent(PLIK_USLUGI)], ["kopiuj", null]]),
    JSON.stringify(dzialaniaPliku));
  const dzialaniaKatalogu = await katalogRoboczy.locator("[data-sciezka=actions] [data-dzialanie-sciezki]").evaluateAll((l) => l.map((e) => [e.dataset.dzialanieSciezki, e.getAttribute("href")]));
  wynik("usługa: katalog ma eksplorator, terminal w tym katalogu i kopiowanie",
    JSON.stringify(dzialaniaKatalogu) === JSON.stringify([["eksplorator", "#/serwer/danaco-nexus/pliki/%2Fsrv%2Fdane"], ["terminal", "#/serwer/danaco-nexus/terminal?katalog=%2Fsrv%2Fdane"], ["kopiuj", null]]),
    JSON.stringify(dzialaniaKatalogu));
  await katalogRoboczy.scrollIntoViewIfNeeded();
  await zrzut(strona, "usluga-1366");
  wynik("usługa: na komputerze działania w rzędzie, menu ukryte", await katalogRoboczy.locator("[data-sciezka=actions]").isVisible() && !(await katalogRoboczy.locator("[data-sciezka=menu]").isVisible()));
  wynik("usługa: przyciski mają etykiety z rodzajem i ścieżką", (await katalogRoboczy.locator('[data-dzialanie-sciezki="kopiuj"]').first().getAttribute("aria-label")) === "Kopiuj ścieżkę: katalog roboczy usługi /srv/dane");
  await katalogRoboczy.locator('[data-sciezka=actions] [data-dzialanie-sciezki="kopiuj"]').click();
  await strona.waitForFunction(() => /Skopiowano ścieżkę/.test(document.querySelector("#powiadomienia").textContent), null, { timeout: 5000 });
  wynik("usługa: „Kopiuj ścieżkę” kładzie pełną ścieżkę w schowku", (await strona.evaluate(() => navigator.clipboard.readText())) === "/srv/dane");
  await katalogRoboczy.locator('[data-sciezka=actions] [data-dzialanie-sciezki="eksplorator"]').click();
  await czekajNaListe(strona);
  wynik("usługa: „Otwórz w eksploratorze” otwiera ten katalog", (await hash(strona)) === "#/serwer/danaco-nexus/pliki/%2Fsrv%2Fdane" && /notatki\.txt/.test(await strona.locator("[data-table]").innerText()));

  await przejdz(strona, PROCES);
  const katalogProcesu = strona.locator("#widok [data-element-sciezki]").first();
  const sciezkaProcesu = await katalogProcesu.getAttribute("data-element-sciezki");
  wynik("proces: katalog roboczy jako element ścieżki z eksploratorem i terminalem", /^\/danaco-nexus\/danaco-projects\//.test(sciezkaProcesu || "") && (await katalogProcesu.locator('[data-dzialanie-sciezki="terminal"]').count()) === 2, sciezkaProcesu);
  wynik("usługa i proces: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Wariant zwarty w tabeli Witryn: rozwinięcie, klawiatura, eksplorator z zaznaczonym plikiem, podgląd ---------- */

async function scenariuszWitrynIDyskow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/serwer/danaco-nexus/witryny");
  await rozwinWiersz(strona, "witryny-caddy", "Caddyfile");
  const el = element(strona, "/etc/caddy/Caddyfile");
  await el.waitFor({ timeout: 8000 });
  const przelacznik = el.locator("summary");
  wynik("witryny: zwarty element pokazuje skrót z pełną ścieżką w podpowiedzi", (await przelacznik.getAttribute("title")) === "/etc/caddy/Caddyfile" && /Pokaż całą ścieżkę i działania: plik konfiguracji Caddy/.test(await przelacznik.getAttribute("aria-label")));
  wynik("witryny: działania ukryte przed rozwinięciem", !(await el.locator("[data-sciezka=list]").isVisible()));
  await przelacznik.focus();
  await strona.keyboard.press("Enter");
  await zrzut(strona, "witryny-rozwiniete-1366");
  wynik("witryny: Enter rozwija pełną ścieżkę i działania", await el.locator("[data-sciezka=full]").isVisible() && (await el.locator("[data-sciezka=list] [data-dzialanie-sciezki]").count()) === 3);
  await el.locator('[data-sciezka=list] [data-dzialanie-sciezki="podglad"]').focus();
  await strona.keyboard.press("Escape");
  wynik("witryny: Escape zwija menu i oddaje fokus przełącznikowi", !(await el.locator("[data-sciezka=list]").isVisible()) && await przelacznik.evaluate((s) => s === document.activeElement));
  await rozwinWiersz(strona, "witryny-caddy", "stara.caddy");
  wynik("witryny: katalog plików witryny z działaniami katalogu", (await element(strona, "/srv/dane/projekt").locator('[data-dzialanie-sciezki="terminal"]').count()) === 1);
  await rozwinWiersz(strona, "witryny-caddy", "Caddyfile");
  await przelacznik.click();
  await el.locator('[data-dzialanie-sciezki="eksplorator"]').click();
  await wierszPliku(strona, "Caddyfile").waitFor({ timeout: 8000 });
  await strona.waitForFunction(() => document.activeElement && document.activeElement.closest && !!document.activeElement.closest('[data-row="Caddyfile"]'), null, { timeout: 5000 }).catch(() => null);
  const wiersz = wierszPliku(strona, "Caddyfile");
  wynik("eksplorator z ?plik=: plik zaznaczony, w polu widzenia i z fokusem", (await hash(strona)) === "#/serwer/danaco-nexus/pliki/%2Fetc%2Fcaddy?plik=Caddyfile" && (await wiersz.getAttribute("data-zaznaczony")) === "true"
    && await wiersz.locator("input[type=checkbox]").isChecked() && await wiersz.locator("input[type=checkbox]").evaluate((p) => p === document.activeElement) && (await strona.locator("[data-zaznaczone]").first().getAttribute("data-zaznaczone")) === "1",
    await hash(strona));
  await przejdz(strona, "#/serwer/danaco-nexus/pliki/%2Fetc%2Fcaddy?plik=nie-ma.txt");
  await strona.waitForFunction(() => /W tym katalogu nie ma nie-ma\.txt/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("eksplorator z ?plik=: brakujący plik daje komunikat zamiast zaznaczenia", (await zaznaczone(strona).count()) === 0);
  await przejdz(strona, "#/serwer/danaco-nexus/witryny");
  await rozwinWiersz(strona, "witryny-caddy", "Caddyfile");
  await element(strona, "/etc/caddy/Caddyfile").locator("summary").click();
  await element(strona, "/etc/caddy/Caddyfile").locator('[data-dzialanie-sciezki="podglad"]').click();
  await strona.locator(".cm-line").first().waitFor({ timeout: 8000 });
  const tresc = await strona.locator(".cm-line").evaluateAll((w) => w.map((x) => x.textContent).join("\n"));
  wynik("witryny: „Podgląd” otwiera plik konfiguracji w istniejącym podglądzie", /\/edycja\/\/etc\/caddy\/Caddyfile(\?karta=[a-z0-9-]+)?$/.test(decodeURIComponent(await hash(strona))) && /import witryny/.test(tresc), tresc);

  await przejdz(strona, "#/serwer/danaco-nexus/dyski");
  await strona.waitForFunction(() => document.querySelectorAll("#widok [data-element-sciezki]").length > 0, null, { timeout: 8000 });
  const punkty = await strona.locator("#widok [data-sciezka=compact]").evaluateAll((l) => l.map((e) => e.dataset.elementSciezki));
  await strona.locator("#widok [data-sciezka=compact] summary").first().click();
  await zrzut(strona, "dyski-1366");
  wynik("dyski: punkty montowania, montowania i bez systemów wirtualnych", punkty.includes("/") && punkty.includes("/mnt/udzial-komputera-z-bardzo-dluga-nazwa") && !punkty.includes("/proc"), JSON.stringify(punkty));
  wynik("witryny i dyski: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Telefon: działania w menu zamiast rzędu, bez przewijania w poziomie ---------- */

async function scenariuszTelefonu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, USLUGA, { szerokosc: 400 });
  const el = element(strona, "/srv/dane");
  wynik("telefon: rząd działań ukryty, menu widoczne", !(await el.locator("[data-sciezka=actions]").isVisible()) && await el.locator("[data-sciezka=menu]").isVisible());
  await el.locator("summary").click();
  await el.scrollIntoViewIfNeeded();
  await zrzut(strona, "usluga-menu-400");
  wynik("telefon: menu pokazuje trzy działania jedno pod drugim", (await el.locator("[data-sciezka=list] [data-dzialanie-sciezki]").count()) === 3 && await el.locator('[data-sciezka=list] [data-dzialanie-sciezki="terminal"]').isVisible());
  const wysokosci = await el.locator("[data-sciezka=list] [data-dzialanie-sciezki]").evaluateAll((l) => l.map((e) => e.getBoundingClientRect().height));
  wynik("telefon: działania w menu mają co najmniej 44 px wysokości", wysokosci.every((x) => x >= 44), JSON.stringify(wysokosci));
  wynik("telefon: szczegóły usługi bez przewijania w poziomie", await bezNadmiaru(strona));
  for (const trasa of ["#/serwer/danaco-nexus/witryny", "#/serwer/danaco-nexus/dyski", "#/serwer/danaco-nexus/dostep?karta=ssh", PROCES]) {
    await przejdz(strona, trasa);
    if (/\/witryny$/.test(trasa)) await rozwinWiersz(strona, "witryny-caddy", "Caddyfile");
    await strona.waitForFunction(() => document.querySelectorAll("#widok [data-element-sciezki]").length > 0, null, { timeout: 8000 });
    const zwarty = strona.locator("#widok [data-sciezka=compact] summary").first();
    if (await zwarty.count()) await zwarty.click();
    wynik("telefon: " + trasa.split("/").slice(-1)[0] + " bez przewijania w poziomie po rozwinięciu ścieżki", await bezNadmiaru(strona));
  }
  await przejdz(strona, "#/serwer/danaco-nexus/pliki/%2Fsrv%2Fdane");
  await zaznacz(strona, ["notatki.txt"]);
  await strona.locator('[data-akcja="files-bulk-move"]').click();
  await zrzut(strona, "zaznaczone-400");
  wynik("telefon: formularz operacji na zaznaczonych bez przewijania w poziomie", await strona.locator("#zarz-zbiorcza-katalog").isVisible() && await bezNadmiaru(strona));
  wynik("telefon: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Terminal w zadanym katalogu ---------- */

async function scenariuszTerminalaWKatalogu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, USLUGA);
  await element(strona, "/srv/dane").locator('[data-sciezka=actions] [data-dzialanie-sciezki="terminal"]').click();
  await czekajNaTerminal(strona, "dziala");
  let l = await licznik();
  wynik("terminal: żądanie otwarcia niesie katalog z odnośnika", l.terminal.otworz.length === 1 && l.terminal.otworz[0].katalog === "/srv/dane", JSON.stringify(l.terminal.otworz));
  for (let i = 0; i < 50 && !/Katalog: \/srv\/dane/.test(await ekranTerminala(strona)); i += 1) await pauza(100);
  wynik("terminal: powłoka startuje w tym katalogu, a pasek go pokazuje", /Katalog: \/srv\/dane/.test(await ekranTerminala(strona)) && /Katalog startowy: \/srv\/dane/.test(await strona.locator(STAN_TERMINALA).innerText()));

  await przejdz(strona, "#/serwer/danaco-nexus/terminal?katalog=%2Fsrv%2Fdane%2Fprojekt");
  await strona.waitForFunction(() => /Terminal tego serwera już działa/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  await zrzut(strona, "terminal-inny-katalog-1366");
  l = await licznik();
  wynik("terminal: inny katalog przy działającym terminalu nie otwiera drugiej powłoki i niczego nie wpisuje", l.terminal.otworz.length === 1 && l.terminal.wejscie.length === 0, JSON.stringify([l.terminal.otworz.length, l.terminal.wejscie.length]));
  await strona.locator("button", { hasText: "Wstaw polecenie cd" }).click();
  await czekajNaLicznik((x) => x.terminal.wejscie.length > 0);
  l = await licznik();
  const wpisane = l.terminal.wejscie.map((w) => w.tekst).join("");
  wynik("terminal: „Wstaw polecenie cd” wstawia cd bez Entera i zdejmuje parametr z adresu", wpisane === "cd -- /srv/dane/projekt" && (await hash(strona)) === "#/serwer/danaco-nexus/terminal"
    && !(await strona.locator("#widok", { hasText: "Terminal tego serwera już działa" }).count()), JSON.stringify([wpisane, await hash(strona)]));

  await przejdz(strona, "#/serwer/danaco-nexus/terminal?katalog=%2Fetc");
  await strona.locator("button", { hasText: "Zamknij obecny i otwórz w tym katalogu" }).click();
  await czekajNaLicznik((x) => x.terminal.otworz.length === 2);
  await czekajNaTerminal(strona, "dziala");
  l = await licznik();
  wynik("terminal: „Zamknij obecny i otwórz” zamyka powłokę i otwiera nową w katalogu", l.terminal.zamknij.length === 1 && l.terminal.otworz[1].katalog === "/etc" && /Katalog startowy: \/etc/.test(await strona.locator(STAN_TERMINALA).innerText()),
    JSON.stringify([l.terminal.zamknij.length, l.terminal.otworz.map((o) => o.katalog)]));

  await przejdz(strona, "#/serwer/danaco-nexus/terminal?katalog=%2Fetc%2Fssh");
  await strona.locator("#widok button", { hasText: "Zostań w obecnym" }).click();
  wynik("terminal: „Zostań w obecnym” zostawia powłokę i czyści adres", (await hash(strona)) === "#/serwer/danaco-nexus/terminal" && (await licznik()).terminal.otworz.length === 2);
  wynik("terminal w katalogu: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszOdmowyKataloguTerminala(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/serwer/danaco-nexus/terminal?katalog=%2Fdanaco-nexus%2Fdanaco-trash");
  await czekajNaTerminal(strona, "blad");
  wynik("terminal: odmowa katalogu (kosz) pokazuje powód usługi", /kosz jest tylko do odczytu/.test(await tekstStanuTerminala(strona)), await tekstStanuTerminala(strona));
  await zMenuStrony(strona, "terminal-home");
  await czekajNaTerminal(strona, "dziala");
  const l = await licznik();
  wynik("terminal: „Otwórz w katalogu domowym” otwiera powłokę bez katalogu i czyści adres", l.terminal.otworz.length === 2 && l.terminal.otworz[1].katalog === null && (await hash(strona)) === "#/serwer/danaco-nexus/terminal",
    JSON.stringify(l.terminal.otworz.map((o) => o.katalog)));
  wynik("terminal z odmową: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

// Odnośnik przez dowiązanie: usługa zwraca ścieżkę rzeczywistą. Otwarty terminal nie może uznać własnego odnośnika za „inny katalog”,
// ani zaraz po otwarciu, ani po odświeżeniu strony (terminal wraca z pamięci karty, a adres nie może otworzyć drugiej powłoki).
async function scenariuszKataloguPrzezDowiazanie(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/serwer/danaco-nexus/terminal?katalog=%2Fsrv%2Fdowiazanie");
  await czekajNaTerminal(strona, "dziala");
  await pauza(300);
  wynik("terminal przez dowiązanie: pasek pokazuje ścieżkę rzeczywistą, adres jest zużyty i nie ma pytania o inny katalog",
    /Katalog startowy: \/srv\/dane/.test(await strona.locator(STAN_TERMINALA).innerText()) && (await hash(strona)) === "#/serwer/danaco-nexus/terminal"
    && !(await strona.locator("#widok", { hasText: "Terminal tego serwera już działa" }).count()), await hash(strona));
  await przeladujZPamieciaKarty(strona);
  await czekajNaTerminal(strona, "dziala");
  await pauza(300);
  const l = await licznik();
  wynik("terminal przez dowiązanie: po odświeżeniu strony ta sama powłoka, bez pytania o inny katalog",
    l.terminal.otworz.length === 1 && !(await strona.locator("#widok", { hasText: "Terminal tego serwera już działa" }).count()), JSON.stringify(l.terminal.otworz.map((o) => o.katalog)));
  wynik("terminal przez dowiązanie: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Eksplorator: kopiuj, przenieś i spakuj zaznaczone ---------- */

/* ---------- Dostępność (axe-core) ---------- */

async function scenariuszDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  if (axe === null) {
    console.log("POMIN  dostępność elementu ścieżki: brak biblioteki axe-core (ustaw AXE_CORE na ścieżkę axe.min.js)");
    return;
  }
  for (const szerokosc of [1366, 400]) {
    const { kontekst, strona } = await otworz(przegladarka, USLUGA, { szerokosc });
    if (szerokosc === 400) await element(strona, "/srv/dane").locator("summary").click();
    let naruszenia = await naruszeniaAxe(strona, axe, ZAKRES_ELEMENTOW);
    wynik(`dostępność ${szerokosc} px: szczegóły usługi z elementem ścieżki`, naruszenia.length === 0, naruszenia.join("; "));
    await przejdz(strona, "#/serwer/danaco-nexus/witryny");
    await rozwinWiersz(strona, "witryny-caddy", "Caddyfile");
    await element(strona, "/etc/caddy/Caddyfile").locator("summary").click();
    naruszenia = await naruszeniaAxe(strona, axe, ZAKRES_ELEMENTOW);
    wynik(`dostępność ${szerokosc} px: tabela witryn z rozwiniętą ścieżką`, naruszenia.length === 0, naruszenia.join("; "));
    await przejdz(strona, "#/serwer/danaco-nexus/pliki/%2Fsrv%2Fdane");
    await czekajNaListe(strona);
    await zaznacz(strona, ["notatki.txt"]);
    await strona.locator('[data-akcja="files-bulk-zip"]').click();
    naruszenia = await naruszeniaAxe(strona, axe, ZAKRES_ELEMENTOW);
    wynik(`dostępność ${szerokosc} px: formularz operacji na zaznaczonych`, naruszenia.length === 0, naruszenia.join("; "));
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
    const wszystkie = { scenariuszParametrowAdresu, scenariuszElementuWUsludze, scenariuszWitrynIDyskow, scenariuszTelefonu, scenariuszTerminalaWKatalogu, scenariuszOdmowyKataloguTerminala, scenariuszKataloguPrzezDowiazanie, scenariuszDostepnosci };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", opoznienieOperacji: 0, terminal_otwarcie: null, terminal_wyjscie: null, terminal_wejscie: null, terminal_pakiet: null });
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
