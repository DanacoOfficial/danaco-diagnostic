// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze przejść i sprawdzeń na żądanie (paczka „witryny-linki”): Witryny Caddy (strona, monitoring, odwiedziny w wierszu tabeli, sprawdzenie
// ustawień Caddy, odmowa przeładowania), „Sprawdź teraz” w szczegółach celu strony, przejścia z karty wizyty, telefon 400 px i axe-core.
// Każdy scenariusz otwiera własną kartę, a serwer próbny jest zerowany przed każdym.
// Uruchomienie: node site-links.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const WITRYNY = "#/serwer/danaco-nexus/witryny";
const CEL_NEXUSA = "#/strony/" + encodeURIComponent("https:danaco-nexus.pl");
const CEL_SERWERA = "#/strony/" + encodeURIComponent("https:e-kancelaria.app");
const CEL_POCZTY = "#/strony/" + encodeURIComponent("poczta:mail.danaco-nexus.pl:993");
const WIZYTA = "#/odwiedziny/wizyty/" + encodeURIComponent("danaco-nexus:1");
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const ZAKRES = "#widok";
const SCENARIUSZ_POCZATKOWY = {
  przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", odwiedziny: "ok",
  witrynyMonitoring: true, caddySprawdzenie: "ok", stronaTeraz: "ok",
};
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
async function zrzut(strona, nazwa) {
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "witryny-linki-" + nazwa + ".png"), fullPage: false });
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
  // Telefon: ekran dotykowy (pointer: coarse), przy którym małe przyciski strony mają 44 px.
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
const tabelaCaddy = (strona) => strona.locator('[data-table="witryny-caddy"]');
const wierszWitryny = (strona, adres) => tabelaCaddy(strona).locator("tbody tr[data-row]", { hasText: adres }).first();
const otworzMenu = (wiersz) => wiersz.locator('[data-akcja="more"]').click();
async function czekajNaWitryny(strona) {
  await tabelaCaddy(strona).locator("tbody tr[data-row]").first().waitFor({ timeout: 8000 });
}
// Przewinięcie na górę: element tuż pod przyklejonym nagłówkiem axe uznałby za zasłonięty (target-size), choć to tylko chwilowe położenie strony.
async function naruszeniaAxe(strona, axe) {
  await strona.evaluate(() => window.scrollTo(0, 0));
  await strona.mouse.move(4, 300);
  await pauza(400);
  await strona.evaluate(axe);
  return strona.evaluate(async ([znaczniki, selektor]) => (await window.axe.run({ include: [selektor] }, { runOnly: { type: "tag", values: znaczniki } }))
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ") + " (" + String(n.failureSummary).replace(/\s+/g, " ").slice(0, 200) + ")").join(", ")), [ZNACZNIKI_AXE, ZAKRES]);
}

/* ---------- Witryny Caddy: przejścia przy witrynie ---------- */

async function scenariuszPrzejscWitryn(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, WITRYNY);
  await czekajNaWitryny(strona);
  const wierszNexusa = wierszWitryny(strona, "danaco-nexus.pl");
  const otworzStrone = wierszNexusa.locator('[data-akcja="table-action"]');
  wynik("witryny: przy witrynie z adresem jest „Otwórz stronę” w nowej karcie bez przekazywania powiązania", (await otworzStrone.getAttribute("href")) === "https://danaco-nexus.pl/" && (await otworzStrone.getAttribute("target")) === "_blank" && (await otworzStrone.getAttribute("rel")) === "noopener noreferrer");
  wynik("witryny: etykieta przycisku mówi, dokąd prowadzi", (await otworzStrone.getAttribute("aria-label")) === "Otwórz stronę: danaco-nexus.pl, www.danaco-nexus.pl", String(await otworzStrone.getAttribute("aria-label")));
  await otworzMenu(wierszNexusa);
  const menu = await wierszNexusa.locator('[role="menuitem"]').evaluateAll((l) => l.map((a) => [a.textContent, a.getAttribute("href"), a.getAttribute("data-akcja")]));
  wynik("witryny: w menu wiersza są monitoring i odwiedziny domeny", JSON.stringify(menu) === JSON.stringify([["Otwórz stronę", "https://danaco-nexus.pl/", "table-action"], ["Monitoring", "#/strony/https%3Adanaco-nexus.pl", "monitoring"], ["Odwiedziny domeny", "#/odwiedziny?witryna=danaco-nexus.pl", "odwiedziny"]]), JSON.stringify(menu));
  await strona.keyboard.press("Escape");
  const wierszAplikacji = wierszWitryny(strona, "app.example.pl");
  await otworzMenu(wierszAplikacji);
  const aplikacja = await wierszAplikacji.locator('[role="menuitem"]').evaluateAll((l) => l.map((a) => a.getAttribute("data-akcja")));
  wynik("witryny: bez celu w monitoringu nie ma przejścia „Monitoring”", JSON.stringify(aplikacja) === JSON.stringify(["table-action", "odwiedziny"]) && (await wierszAplikacji.locator('[data-akcja="table-action"]').getAttribute("href")) === "https://app.example.pl/", JSON.stringify(aplikacja));
  await strona.keyboard.press("Escape");
  const wierszIp = wierszWitryny(strona, "127.0.0.1:8079");
  wynik("witryny: adres bez nazwy domeny (IP i port) nie ma przejść", (await wierszIp.locator('[data-akcja="table-action"]').count()) === 0 && (await wierszIp.locator('[data-akcja="more"]').count()) === 0);
  await zrzut(strona, "witryny-1366");
  await otworzMenu(wierszNexusa);
  await wierszNexusa.locator('[data-akcja="monitoring"]').click();
  await czekajNaWidok(strona);
  await strona.waitForFunction(() => /danaco-nexus\.pl/.test(document.querySelector("#tytul-widoku").textContent), null, { timeout: 8000 }).catch(() => null);
  const tytul = await strona.locator("#tytul-widoku").textContent();
  wynik("witryny: „Monitoring” otwiera szczegóły celu strony", (await hash(strona)) === CEL_NEXUSA && tytul.includes("danaco-nexus.pl"), (await hash(strona)) + " " + tytul);
  await strona.goBack();
  await czekajNaWidok(strona);
  await czekajNaWitryny(strona);
  await otworzMenu(wierszWitryny(strona, "danaco-nexus.pl"));
  await wierszWitryny(strona, "danaco-nexus.pl").locator('[data-akcja="odwiedziny"]').click();
  await czekajNaWidok(strona);
  await czekajNaLicznik((l) => l.odwiedziny.some((x) => x.startsWith("przeglad?") && x.includes("witryna=danaco-nexus.pl")));
  wynik("witryny: „Odwiedziny domeny” otwiera przegląd zawężony do domeny", (await licznik()).odwiedziny.some((x) => x.startsWith("przeglad?") && x.includes("witryna=danaco-nexus.pl")), JSON.stringify((await licznik()).odwiedziny));
  wynik("witryny: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Witryny Caddy: sprawdzenie ustawień bez przeładowania i odmowa przeładowania ---------- */

async function scenariuszSprawdzeniaCaddy(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, WITRYNY);
  await czekajNaWitryny(strona);
  const przycisk = strona.locator("button", { hasText: "Sprawdź ustawienia" });
  wynik("caddy: przycisk sprawdzenia ma opis i etykietę z serwerem", (await przycisk.getAttribute("aria-label")) === "Sprawdź ustawienia Caddy na serwerze danaco-nexus" && !!(await przycisk.getAttribute("data-opis")));
  await przycisk.click();
  await strona.locator('[data-sprawdzenie="ok"]').waitFor({ timeout: 8000 });
  const odczyt = (await licznik()).ostatniOdczytZarzadzania;
  wynik("caddy: sprawdzenie idzie odczytem caddy-sprawdzenie na ten serwer", odczyt.odczyt === "caddy-sprawdzenie" && odczyt.serwer === "danaco-nexus" && JSON.stringify(odczyt.parametry) === "{}", JSON.stringify(odczyt));
  wynik("caddy: poprawne ustawienia z plikiem i czasem sprawdzenia", /Ustawienia Caddy przeszły sprawdzenie \(\/etc\/caddy\/Caddyfile\)\. Sprawdzono /.test(await strona.locator('[data-sprawdzenie="ok"]').innerText()));
  wynik("caddy: samo sprawdzenie niczego nie przeładowuje", (await licznik()).przygotuj === 0);

  await stub("/_ustaw", { caddySprawdzenie: "blad" });
  await przycisk.click();
  const blad = strona.locator("[data-sprawdzenie-caddy] .message-krytyczne");
  await blad.waitFor({ timeout: 8000 });
  const tekst = await blad.innerText();
  wynik("caddy: błąd z wierszem, opisem po polsku i skutkiem dla przeładowania", /przeładowanie zostanie wstrzymane/.test(tekst) && /Wiersz 2: nieznana dyrektywa „reverse_proxyy”/.test(tekst), tekst);
  const podglad = await blad.locator('[data-element-sciezki="/etc/caddy/witryny/aplikacja.caddy"] [data-dzialanie-sciezki="podglad"]').first().getAttribute("href");
  wynik("caddy: plik z błędem z podglądem i eksploratorem", podglad === "#/serwer/danaco-nexus/edycja/" + encodeURIComponent("/etc/caddy/witryny/aplikacja.caddy"), podglad);
  wynik("caddy: oryginalny komunikat Caddy w bloku do przewinięcia", (await blad.locator('pre[aria-label="Komunikat Caddy"]').innerText()).includes("unrecognized directive: reverse_proxyy"));
  await zrzut(strona, "caddy-blad-1366");

  await stub("/_ustaw", { caddySprawdzenie: "odmowa" });
  await przycisk.click();
  await strona.locator("[data-sprawdzenie-caddy] .message:not(.message-krytyczne)").waitFor({ timeout: 8000 });
  wynik("caddy: odmowa usługi pokazana jako komunikat", /Nie udało się sprawdzić ustawień Caddy: Na tym serwerze nie ma usługi Caddy\./.test(await strona.locator("[data-sprawdzenie-caddy]").innerText()));

  await stub("/_ustaw", { przygotuj: "cel-niedozwolony" });
  await strona.locator("button", { hasText: "Przeładuj Caddy" }).click();
  await strona.locator("#okno-akcji").waitFor({ state: "visible", timeout: 8000 });
  await strona.waitForFunction(() => /Komunikat usługi dla kodu cel-niedozwolony/.test(document.querySelector("#okno-akcji").textContent), null, { timeout: 8000 });
  const l = await licznik();
  wynik("caddy: przeładowanie przy błędnych ustawieniach kończy się odmową w oknie, bez wykonania", l.ostatniePrzygotowanie.akcja === "przeladuj-caddy" && l.wykonaj === 0);
  await strona.keyboard.press("Escape");
  wynik("caddy: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Szczegóły celu strony: „Sprawdź teraz” i przejścia ---------- */

async function scenariuszSprawdzTeraz(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, CEL_SERWERA);
  const przycisk = strona.locator('#widok [data-akcja="check-now"]').first();
  await przycisk.click();
  const wynikSprawdzenia = strona.locator('[data-fact="check-now"]');
  await strona.waitForFunction(() => /sprawdzono/.test((document.querySelector('[data-fact="check-now"]') || { textContent: "" }).textContent), null, { timeout: 8000 });
  const odczyt = (await licznik()).ostatniOdczytZarzadzania;
  wynik("teraz: cel drugiego serwera sprawdza ten serwer (z zewnątrz)", odczyt.odczyt === "strona-sprawdzenie" && odczyt.serwer === "danaco-nexus" && odczyt.parametry.id === "https:e-kancelaria.app", JSON.stringify(odczyt));
  const tekst = (await wynikSprawdzenia.innerText()).replace(/\s+/g, " ");
  wynik("teraz: wynik ze stanem, przyczyną i drogą sprawdzenia", /Sprawdzenie teraz/.test(tekst) && /Nie działa/.test(tekst) && /Serwer odmówił połączenia/.test(tekst) && /Z zewnątrz, z serwera danaco-nexus/.test(tekst), tekst);
  wynik("teraz: informacja, że wynik nie zmienia historii ani alarmów", /Wynik nie zmienia historii dostępności ani alarmów\./.test(tekst), tekst);
  await strona.locator('[data-akcja="more"]').first().click();
  const przejscia = await strona.locator('[role="menuitem"]').evaluateAll((l) => l.map((a) => [a.textContent, a.getAttribute("href")]));
  wynik("teraz: przejścia do Witryn Caddy serwera celu i odwiedzin domeny",
    przejscia.some(([t, a]) => t === "Witryny Caddy" && a === "#/serwer/danaco-server/witryny") && przejscia.some(([t, a]) => t === "Odwiedziny domeny" && a === "#/odwiedziny?witryna=e-kancelaria.app"), JSON.stringify(przejscia));
  await strona.keyboard.press("Escape");
  await zrzut(strona, "teraz-1366");

  await przejdz(strona, CEL_NEXUSA);
  await strona.locator('#widok [data-akcja="check-now"]').first().click();
  await czekajNaLicznik((l) => l.ostatniOdczytZarzadzania && l.ostatniOdczytZarzadzania.parametry.id === "https:danaco-nexus.pl");
  await strona.waitForFunction(() => /sprawdzono/.test((document.querySelector('[data-fact="check-now"]') || { textContent: "" }).textContent), null, { timeout: 8000 });
  const tekstNexusa = await strona.locator('[data-fact="check-now"]').innerText();
  wynik("teraz: cel tego serwera sprawdza drugi serwer", (await licznik()).ostatniOdczytZarzadzania.serwer === "danaco-server" && /Działa/.test(tekstNexusa) && /200/.test(tekstNexusa) && /64\s*ms/.test(tekstNexusa), tekstNexusa);

  await stub("/_ustaw", { stronaTeraz: "odmowa" });
  await strona.locator('#widok [data-akcja="check-now"]').first().click();
  await strona.waitForFunction(() => /Nie udało się sprawdzić/.test((document.querySelector('[data-fact="check-now"]') || { textContent: "" }).textContent), null, { timeout: 8000 });
  wynik("teraz: odmowa z poprzednim wynikiem obok", /Nie udało się sprawdzić: Serwer danaco-server nie sprawdza tej strony.*Poprzedni wynik/.test((await strona.locator('[data-fact="check-now"]').innerText()).replace(/\s+/g, " ")));

  await przejdz(strona, CEL_POCZTY);
  wynik("teraz: usługa poczty ma „Sprawdź teraz”, ale bez przejść do witryn i odwiedzin", (await strona.locator('#widok [data-akcja="check-now"]').count()) === 1 && (await strona.locator('[data-akcja="more"]').count()) === 0, String(await strona.locator("#widok").innerText()).slice(0, 200));
  wynik("teraz: brak wyniku innego celu w nowym widoku", (await strona.locator('[data-fact="check-now"]').count()) === 0);
  wynik("teraz: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Karta wizyty: wizyty z adresu, odwiedziny witryny, odwiedzone strony ---------- */

async function scenariuszKartyWizyty(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, WIZYTA);
  const kroki = strona.locator('[data-table="odw-sciezka-wizyty"]');
  await kroki.locator("tbody tr[data-row]").first().waitFor({ timeout: 8000 });
  await strona.locator('[data-akcja="more"]').first().click();
  const menu = await strona.locator('[role="menuitem"]').evaluateAll((l) => l.map((a) => [a.textContent, a.getAttribute("href"), a.getAttribute("data-akcja")]));
  const ip = menu.find((x) => x[2] === "visit-ip");
  const witryna = menu.find((x) => x[2] === "visit-witryna");
  wynik("wizyta: przejście do wszystkich wizyt z adresu (90 dni, wszyscy, witryny i usługi)",
    !!ip && ip[0] === "Wizyty z adresu" && /^#\/odwiedziny\/wizyty\?/.test(ip[1]) && ["okres=90", "grupa=wszystkie", "kto=wszyscy", "ip=91.201.1.1"].every((x) => ip[1].includes(x)), JSON.stringify(menu));
  wynik("wizyta: odwiedziny witryny oraz witryna w nowej karcie są w menu", !!witryna && witryna[1] === "#/odwiedziny?witryna=danaco-nexus.pl" && menu.some((x) => x[2] === "visit-strona"), JSON.stringify(menu));
  const otwarcie = kontekst.waitForEvent("page", { timeout: 6000 });
  await strona.locator('[data-akcja="visit-strona"]').click();
  const nowa = await otwarcie;
  wynik("wizyta: „Otwórz witrynę” otwiera adres witryny w nowej karcie", /^https:\/\/danaco-nexus\.pl\//.test(nowa.url()) || nowa.url() === "about:blank", nowa.url());
  await nowa.close();
  const odnosniki = await kroki.locator("a[data-adres-kroku]").evaluateAll((l) => l.map((a) => [a.textContent, a.getAttribute("href"), a.getAttribute("target")]));
  wynik("wizyta: każda odwiedzona strona otwiera się w nowej karcie", JSON.stringify(odnosniki) === JSON.stringify([["/", "https://danaco-nexus.pl/", "_blank"], ["/nie-ma", "https://danaco-nexus.pl/nie-ma", "_blank"], ["/cennik", "https://danaco-nexus.pl/cennik", "_blank"]]), JSON.stringify(odnosniki));
  wynik("wizyta: krok z błędem ma plakietkę z kodem", /404/.test(await kroki.locator("tbody tr[data-row]").nth(1).innerText()) && (await kroki.locator(".badge").count()) === 1);
  await zrzut(strona, "wizyta-1366");
  await strona.locator('[data-akcja="more"]').first().click();
  await strona.locator('[data-akcja="visit-ip"]').click();
  await czekajNaWidok(strona);
  await czekajNaLicznik((l) => l.odwiedziny.some((x) => x.startsWith("wizyty?") && x.includes("ip=91.201.1.1")));
  wynik("wizyta: lista wizyt pobrana z filtrem adresu", (await licznik()).odwiedziny.some((x) => x.startsWith("wizyty?") && x.includes("ip=91.201.1.1") && x.includes("kto=wszyscy")), JSON.stringify((await licznik()).odwiedziny.slice(-3)));
  wynik("wizyta: pole adresu IP w filtrach wypełnione", /91\.201\.1\.1/.test(await strona.locator("#widok").evaluate((w) => Array.from(w.querySelectorAll("input")).map((i) => i.value).join(" "))));
  await przejdz(strona, "#/odwiedziny/wizyty/" + encodeURIComponent("danaco-nexus:7"));
  await strona.locator('[data-table="odw-sciezka-wizyty"] tbody tr[data-row]').nth(3).waitFor({ timeout: 8000 });
  const zamaskowany = strona.locator('[data-table="odw-sciezka-wizyty"] tbody tr[data-row]').nth(3).locator("[data-adres-kroku]");
  wynik("wizyta: zamaskowana ścieżka zostaje tekstem, bez odnośnika", (await zamaskowany.evaluate((e) => e.tagName)) === "SPAN" && (await zamaskowany.textContent()) === "/s/:id"
    && (await strona.locator('[data-table="odw-sciezka-wizyty"] a[data-adres-kroku]').count()) === 4);
  const zakodowany = await strona.locator('[data-table="odw-sciezka-wizyty"] tbody tr[data-row]').nth(4).locator("a[data-adres-kroku]").getAttribute("href");
  wynik("wizyta: ścieżka z polskimi literami i „#” wraca do adresu zakodowana", zakodowany === "https://danaco-nexus.pl/oferta/zni%C5%BCki%232", zakodowany);
  wynik("wizyta: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Telefon 400 px ---------- */

async function scenariuszTelefonu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, WITRYNY, { szerokosc: 400 });
  await czekajNaWitryny(strona);
  await strona.locator("button", { hasText: "Sprawdź ustawienia" }).click();
  await strona.locator('[data-sprawdzenie="ok"]').waitFor({ timeout: 8000 });
  const wysokosci = await strona.locator('#widok [data-przyciski-caddy] button, #widok [data-akcja="table-action"], #widok tr[data-row] [data-akcja="more"]').evaluateAll((l) => l.filter((a) => a.offsetParent).map((a) => Math.round(a.getBoundingClientRect().height)));
  wynik("telefon: przyciski sprawdzenia i działań w wierszach mają co najmniej 44 px wysokości", wysokosci.length > 0 && wysokosci.every((x) => x >= 44), JSON.stringify(wysokosci));
  wynik("telefon: Witryny bez przewijania w poziomie", await bezNadmiaru(strona));
  await zrzut(strona, "witryny-400");
  for (const trasa of [CEL_SERWERA, WIZYTA]) {
    await przejdz(strona, trasa);
    if (trasa === CEL_SERWERA) {
      await strona.locator('#widok [data-akcja="check-now"]').first().click();
      await strona.waitForFunction(() => /sprawdzono/.test((document.querySelector('[data-fact="check-now"]') || { textContent: "" }).textContent), null, { timeout: 8000 });
    } else await strona.locator('[data-table="odw-sciezka-wizyty"] tbody tr[data-row]').first().waitFor({ timeout: 8000 });
    wynik("telefon: " + (trasa === WIZYTA ? "karta wizyty" : "szczegóły celu") + " bez przewijania w poziomie", await bezNadmiaru(strona));
    await zrzut(strona, (trasa === WIZYTA ? "wizyta" : "teraz") + "-400");
  }
  wynik("telefon: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Dostępność (axe-core) elementów tej paczki ---------- */

async function scenariuszDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  if (axe === null) {
    console.log("POMIN  dostępność przejść witryn: brak biblioteki axe-core (ustaw AXE_CORE na ścieżkę axe.min.js)");
    return;
  }
  for (const szerokosc of [1366, 400]) {
    const { kontekst, strona } = await otworz(przegladarka, WITRYNY, { szerokosc });
    await czekajNaWitryny(strona);
    await stub("/_ustaw", { caddySprawdzenie: "blad" });
    await strona.locator("button", { hasText: "Sprawdź ustawienia" }).click();
    await strona.locator("[data-sprawdzenie-caddy] .message").waitFor({ timeout: 8000 });
    let naruszenia = await naruszeniaAxe(strona, axe);
    wynik(`dostępność ${szerokosc} px: Witryny z przejściami i błędem ustawień`, naruszenia.length === 0, naruszenia.join("; "));
    await przejdz(strona, CEL_SERWERA);
    await strona.locator('#widok [data-akcja="check-now"]').first().click();
    await strona.waitForFunction(() => /sprawdzono/.test((document.querySelector('[data-fact="check-now"]') || { textContent: "" }).textContent), null, { timeout: 8000 });
    naruszenia = await naruszeniaAxe(strona, axe);
    wynik(`dostępność ${szerokosc} px: szczegóły celu ze sprawdzeniem na żądanie`, naruszenia.length === 0, naruszenia.join("; "));
    await przejdz(strona, WIZYTA);
    await strona.locator('[data-table="odw-sciezka-wizyty"] tbody tr[data-row]').first().waitFor({ timeout: 8000 });
    naruszenia = await naruszeniaAxe(strona, axe);
    wynik(`dostępność ${szerokosc} px: karta wizyty z przejściami`, naruszenia.length === 0, naruszenia.join("; "));
    await stub("/_ustaw", { caddySprawdzenie: "ok" });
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
    const wszystkie = { scenariuszPrzejscWitryn, scenariuszSprawdzeniaCaddy, scenariuszSprawdzTeraz, scenariuszKartyWizyty, scenariuszTelefonu, scenariuszDostepnosci };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", SCENARIUSZ_POCZATKOWY);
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
