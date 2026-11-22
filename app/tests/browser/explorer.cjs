// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze Eksploratora plików na wspólnych klockach widoków (pakiet „files”): pasek akcji w szkielecie, lista na data-table z filtrami, Właściwości w panelu szczegółów,
// czynności w oknach potwierdzeń i działania zbiorcze — w prawdziwej przeglądarce na serwerze próbnym API. Selektory po atrybutach data-*.
// Uruchomienie: node explorer.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const KORZEN = "#/serwer/danaco-nexus/pliki";
const ETC = KORZEN + "/%2Fetc";
const DANE = KORZEN + "/%2Fsrv%2Fdane";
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
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "pliki-" + nazwa + ".png"), fullPage: false });
}
async function doczekaj(warunek, ms = 8000) {
  const koniec = Date.now() + ms;
  let spelniony = await warunek();
  while (!spelniony && Date.now() < koniec) {
    await pauza(100);
    spelniony = await warunek();
  }
  return spelniony;
}
function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"), path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}
const czekajNaWidok = (strona) => strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 });

async function otworz(przegladarka, trasa, opcje = {}) {
  const szerokosc = opcje.szerokosc || 1366;
  const kontekst = await przegladarka.newContext({ viewport: { width: szerokosc, height: szerokosc < 600 ? 800 : 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light", acceptDownloads: true,
    permissions: ["clipboard-read", "clipboard-write"] });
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
const hash = (strona) => strona.evaluate(() => decodeURIComponent(location.hash));
// Tabela plików: wiersze po atrybucie data-row (nazwa wpisu), akcje po data-akcja.
const wiersze = (strona) => strona.locator("[data-row]");
const wiersz = (strona, nazwa) => strona.locator('[data-row="' + nazwa + '"]');
const nazwyWierszy = (strona) => wiersze(strona).evaluateAll((w) => w.map((x) => x.getAttribute("data-row")));
const czekajNaTabele = (strona) => strona.locator("[data-row]").first().waitFor({ timeout: 8000 });
const czekajNaNazwy = (strona, oczekiwane) => doczekaj(async () => JSON.stringify(await nazwyWierszy(strona)) === JSON.stringify(oczekiwane));
const zaznacz = (strona, nazwy) => nazwy.reduce((poprzedni, nazwa) => poprzedni.then(() => wiersz(strona, nazwa).locator('input[data-akcja="table-select"]').check()), Promise.resolve());
// Menu „⋯” wiersza i menu „Więcej ▾” szkieletu strony.
async function wMenuWiersza(strona, nazwa, akcja) {
  await wiersz(strona, nazwa).locator('[data-akcja="more"]').click();
  return wiersz(strona, nazwa).locator('[data-akcja="' + akcja + '"]');
}
async function wMenuStrony(strona, akcja) {
  await strona.locator('.naglowek-strony-akcje [data-akcja="more"]').click();
  return strona.locator('[data-akcja="' + akcja + '"]');
}
// Okno potwierdzenia (klocek confirm).
const okno = (strona) => strona.locator("#okno-potwierdzenia");
const czekajNaOkno = (strona) => strona.locator("#okno-potwierdzenia[open]").waitFor({ timeout: 8000 });
const trescOkna = async (strona) => (await okno(strona).innerText()).replace(/\s+/g, " ");
async function potwierdz(strona) {
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await strona.locator("#okno-potwierdzenia:not([open])").waitFor({ state: "attached", timeout: 8000 });
}
// Po potwierdzeniu strona może od razu otworzyć kolejne okno (np. zastąpienie pliku), więc czeka na jego tytuł, a nie na zamknięcie.
async function potwierdzIczekajNaOknoZ(strona, wzor) {
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction((w) => new RegExp(w).test((document.querySelector("#okno-potwierdzenia") || {}).textContent || ""), wzor.source, { timeout: 8000 });
}
async function anuluj(strona) {
  await okno(strona).locator('[data-akcja="confirm-cancel"]').click();
  await strona.locator("#okno-potwierdzenia:not([open])").waitFor({ state: "attached", timeout: 8000 });
}
const komunikatPlikow = (strona) => strona.locator('[data-files="message"]').first().innerText().catch(() => "");
const czekajNaKomunikat = (strona, wzor) => strona.waitForFunction((w) => { const el = document.querySelector('[data-files="message"]'); return !!el && new RegExp(w).test(el.textContent); }, wzor.source, { timeout: 8000 });
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
const panel = (strona) => strona.locator('[data-detail-panel="pliki"]');
async function naruszeniaAxe(strona, axe, zakres) {
  await strona.mouse.move(4, 300);
  await pauza(400);
  await strona.evaluate(axe);
  return strona.evaluate(async ([znaczniki, selektor]) => (await window.axe.run({ include: [selektor] }, { runOnly: { type: "tag", values: znaczniki } }))
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")), [ZNACZNIKI_AXE, zakres]);
}

/* ---------- Lista: szkielet, kolumny, sortowanie, filtry, wejście do katalogu ---------- */

async function scenariuszListy(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, KORZEN);
  await czekajNaTabele(strona);
  wynik("pliki: katalog główny, katalogi w kolejności nazw", JSON.stringify(await nazwyWierszy(strona)) === JSON.stringify(["danaco-nexus", "etc", "srv"]), JSON.stringify(await nazwyWierszy(strona)));
  wynik("pliki: lista na data-table z zaznaczaniem i kolumną Działania", (await strona.locator("[data-table]").count()) === 1 && (await strona.locator('input[data-akcja="table-select-all"]').count()) === 1
    && (await strona.locator('th.data-table-cell-actions').count()) === 1);
  wynik("pliki: akcja główna szkieletu to „Wyślij pliki”", /Wyślij pliki/i.test(await strona.locator('[data-akcja="files-upload"]').innerText()));
  await strona.locator('.naglowek-strony-akcje [data-akcja="more"]').click();
  const pozycje = await strona.locator(".header-strony-akcje [role=menuitem]").evaluateAll((p) => p.map((x) => x.getAttribute("data-akcja")));
  wynik("pliki: „Więcej ▾” ma nowy katalog i plik, szukanie, przejście i kosz (w korzeniu bez „W górę”)", JSON.stringify(pozycje) === JSON.stringify(["new-directory", "new-file", "search-deep", "go-to", "trash-area"]), JSON.stringify(pozycje));
  await strona.keyboard.press("Escape");
  await strona.locator('[data-row="etc"] a[data-files="name"]').click();
  await czekajNaNazwy(strona, ["caddy", "hosts", "logo.png", "obraz.bin"]);
  wynik("pliki: wejście do katalogu zmienia adres i ścieżkę", (await hash(strona)).endsWith("/pliki//etc") && /etc/.test(await strona.locator('[data-files="path"]').innerText()), await hash(strona));
  await zrzut(strona, "lista-1366");

  // Sortowanie po nagłówku: stan w adresie (?sort=), katalogi zostają na początku przy nazwie rosnąco.
  await strona.locator('[data-akcja="table-sort"][data-kolumna="rozmiar"]').click();
  wynik("pliki: sortowanie po rozmiarze zapisane w adresie", (await hash(strona)).endsWith("?sort=rozmiar") && (await strona.locator('th[aria-sort="ascending"]').count()) === 1, await hash(strona));
  await strona.locator('[data-akcja="table-sort"][data-kolumna="rozmiar"]').click();
  wynik("pliki: drugie kliknięcie nagłówka odwraca kolejność", (await hash(strona)).endsWith("?sort=-rozmiar") && (await strona.locator('th[aria-sort="descending"]').count()) === 1);
  await strona.locator('[data-akcja="table-sort"][data-kolumna="rozmiar"]').click();
  await czekajNaNazwy(strona, ["caddy", "hosts", "logo.png", "obraz.bin"]);

  // Filtry: szukaj, typ, rozmiar i data; „N z M”, „Wyczyść”, stan w adresie.
  await strona.locator('[data-akcja="list-search"]').fill("ho");
  wynik("pliki: szukanie po nazwie z licznikiem „N z M” i stanem w adresie", (await czekajNaNazwy(strona, ["hosts"])) && (await strona.locator('[data-licznik="1/4"]').count()) === 1 && (await hash(strona)).includes("?q=ho"), await hash(strona));
  await strona.locator('[data-akcja="list-clear"]').first().click();
  await czekajNaNazwy(strona, ["caddy", "hosts", "logo.png", "obraz.bin"]);
  await strona.locator('[data-filter="typ.katalog"]').click();
  wynik("pliki: filtr typu „Katalogi”", (await czekajNaNazwy(strona, ["caddy"])) && (await hash(strona)).includes("f=typ.katalog"), await hash(strona));
  await strona.locator('[data-filter="typ.katalog"]').click();
  await strona.locator('[data-filter="typ.plik"]').click();
  wynik("pliki: filtr typu „Pliki” i rozmiaru łączą się „i”", (await czekajNaNazwy(strona, ["hosts", "logo.png", "obraz.bin"])) && (await strona.locator('[data-filter="rozmiar.maly"]').count()) === 1);
  await strona.locator('[data-filter="rozmiar.maly"]').click();
  await strona.locator('[data-filter="data.30-dni"]').click();
  wynik("pliki: filtr daty „30 dni” zostawia wpisy zmienione w tym przedziale", (await czekajNaNazwy(strona, ["hosts", "logo.png", "obraz.bin"])) && (await strona.locator('[data-akcja="list-clear"]').count()) >= 1);
  await strona.locator('[data-akcja="list-clear"]').first().click();
  await czekajNaNazwy(strona, ["caddy", "hosts", "logo.png", "obraz.bin"]);

  // Działania wiersza: „Właściwości” jako akcja główna i menu „⋯” z czynnościami (bez nich w koszu).
  const glowna = wiersz(strona, "hosts").locator('[data-akcja="table-action"]');
  wynik("pliki: akcja główna wiersza to „Właściwości” (pierwsza pozycja menu „⋯” poniżej 1600 px)", /Właściwości/i.test(await glowna.innerText()) && (await glowna.getAttribute("aria-label")) === "Właściwości: hosts"
    && (await wiersz(strona, "hosts").locator("[role=menuitem]").first().getAttribute("data-akcja")) === "table-action");
  await wiersz(strona, "hosts").locator('[data-akcja="more"]').click();
  const menu = await wiersz(strona, "hosts").locator("[role=menuitem]").evaluateAll((p) => p.map((x) => x.getAttribute("data-akcja")));
  wynik("pliki: menu wiersza pliku (edycja, pobranie, uprawnienia, nazwa, kopiowanie, przenoszenie, ZIP, kosz)", JSON.stringify(menu) === JSON.stringify(["table-action", "edit", "download", "permissions", "rename", "copy", "move", "zip", "trash"]), JSON.stringify(menu));
  await strona.keyboard.press("Escape");
  await wiersz(strona, "caddy").locator('[data-akcja="more"]').click();
  const menuKatalogu = await wiersz(strona, "caddy").locator("[role=menuitem]").evaluateAll((p) => p.map((x) => x.getAttribute("data-akcja")));
  wynik("pliki: menu wiersza katalogu bez pobrania i edycji", JSON.stringify(menuKatalogu) === JSON.stringify(["table-action", "permissions", "rename", "copy", "move", "zip", "trash"]), JSON.stringify(menuKatalogu));
  await strona.keyboard.press("Escape");

  // „W górę” z menu strony i okruszki ścieżki.
  await strona.locator('[data-row="caddy"] a[data-files="name"]').click();
  await czekajNaNazwy(strona, ["Caddyfile"]);
  await (await wMenuStrony(strona, "up")).click();
  await czekajNaNazwy(strona, ["caddy", "hosts", "logo.png", "obraz.bin"]);
  wynik("pliki: „W górę” wraca do katalogu nadrzędnego", (await hash(strona)).endsWith("/pliki//etc"), await hash(strona));
  wynik("pliki: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Telefon 400 px: akcje wiersza widoczne, menu i panel w granicach ekranu ---------- */

async function scenariuszTelefonu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ETC, { szerokosc: 400 });
  await czekajNaTabele(strona);
  wynik("pliki 400 px: bez poziomego przewijania", await bezNadmiaru(strona));
  const w = wiersz(strona, "hosts");
  const pudlo = async (el) => el.evaluate((e) => { const r = e.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height, ekran: window.innerWidth }; });
  const wiecej = await pudlo(w.locator('[data-akcja="more"]'));
  const pole = await pudlo(w.locator('input[data-akcja="table-select"]'));
  wynik("pliki 400 px: menu działań wiersza („⋯”, z akcją „Właściwości” na pierwszym miejscu) widoczne w granicach ekranu, min. 24 px", wiecej.x >= 0 && wiecej.x + wiecej.w <= wiecej.ekran && wiecej.w >= 24 && wiecej.h >= 24, JSON.stringify({ wiecej }));
  wynik("pliki 400 px: pole zaznaczenia ma co najmniej 24 px", pole.w >= 24 && pole.h >= 24, JSON.stringify(pole));
  const etykiety = await w.evaluate((wiersz) => [...wiersz.querySelectorAll("td[data-etykieta]")].map((td) => getComputedStyle(td, "::before").content));
  wynik("pliki 400 px: wiersz jako karta z etykietami daty i rozmiaru", etykiety.includes('"Zmieniono"') && etykiety.includes('"Rozmiar"'), JSON.stringify(etykiety));
  await strona.locator('[data-akcja="files-upload"]').waitFor({ state: "visible", timeout: 5000 });
  wynik("pliki 400 px: pasek akcji szkieletu (Wyślij pliki, Więcej) widoczny", (await strona.locator('.naglowek-strony-akcje [data-akcja="more"]').isVisible()));
  await zrzut(strona, "lista-400");
  await w.locator('[data-akcja="more"]').click();
  const lista = await pudlo(w.locator(".action-menu-list"));
  wynik("pliki 400 px: menu wiersza mieści się na ekranie", lista.x >= 0 && lista.x + lista.w <= lista.ekran + 1 && lista.w > 100, JSON.stringify(lista));
  await zrzut(strona, "menu-400");
  await strona.keyboard.press("Escape");
  await dtKlikAkcje(w.locator('[data-akcja="table-action"]'));
  await panel(strona).waitFor({ timeout: 8000 });
  const kontener = await pudlo(panel(strona));
  wynik("pliki 400 px: panel Właściwości zajmuje ekran jako okno", (await panel(strona).getAttribute("role")) === "dialog" && kontener.w >= kontener.ekran - 1, JSON.stringify(kontener));
  await strona.locator('[data-akcja="panel-close"]').waitFor({ state: "visible" });
  await zrzut(strona, "panel-400");
  await strona.locator('[data-akcja="panel-close"]').click();
  await panel(strona).waitFor({ state: "detached", timeout: 5000 });
  wynik("pliki 400 px: po zamknięciu panelu fokus wraca na „Właściwości”", await strona.evaluate(() => document.activeElement && document.activeElement.getAttribute("data-panel-opener") === "hosts"));
  await zaznacz(strona, ["hosts", "logo.png"]);
  await strona.locator('[data-zaznaczone="2"]').waitFor({ timeout: 5000 });
  const zbiorcze = await strona.locator("[data-zaznaczone]").evaluate((e) => { const r = e.getBoundingClientRect(); return { x: r.x, w: r.width, ekran: window.innerWidth }; });
  wynik("pliki 400 px: pasek działań zbiorczych mieści się na ekranie", zbiorcze.x >= 0 && zbiorcze.x + zbiorcze.w <= zbiorcze.ekran + 1 && (await bezNadmiaru(strona)), JSON.stringify(zbiorcze));
  await zrzut(strona, "zbiorcze-400");
  const axe = zrodloAxe();
  if (axe !== null) {
    const naruszenia = await naruszeniaAxe(strona, axe, "#widok");
    wynik("pliki 400 px: dostępność (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
  }
  wynik("pliki 400 px: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Czynności: nowy katalog, zmiana nazwy, kosz, trwałe usunięcie, wysyłanie, pobieranie — każda przez okno potwierdzenia ---------- */

async function scenariuszCzynnosci(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ETC);
  await czekajNaTabele(strona);
  await strona.locator('[data-row="hosts"] a[data-files="name"]').click();
  await strona.locator(".cm-content").waitFor({ timeout: 8000 });
  wynik("pliki: nazwa pliku otwiera edytor", (await hash(strona)).includes("/edycja/"), await hash(strona));
  await przejdz(strona, ETC);
  await czekajNaTabele(strona);

  // Nowy katalog: pole nazwy w pasku, potem okno potwierdzenia.
  await (await wMenuStrony(strona, "new-directory")).click();
  await strona.locator('[data-files="new-entry"] input').fill("nowy-katalog");
  await strona.locator('[data-akcja="files-new-create"]').click();
  await czekajNaOkno(strona);
  const oknoKatalogu = await trescOkna(strona);
  wynik("pliki: nowy katalog przez okno potwierdzenia z celem i ryzykiem", /Utworzyć katalog\?/i.test(oknoKatalogu) && /\/etc\/nowy-katalog/.test(oknoKatalogu) && /Ryzyko/i.test(oknoKatalogu) && /Czy da się cofnąć/i.test(oknoKatalogu), oknoKatalogu.slice(0, 300));
  await anuluj(strona);
  wynik("pliki: „Anuluj” niczego nie tworzy", JSON.stringify(await nazwyWierszy(strona)) === JSON.stringify(["caddy", "hosts", "logo.png", "obraz.bin"]));
  await strona.locator('[data-files="new-entry"] input').press("Enter");
  await czekajNaOkno(strona);
  await potwierdz(strona);
  wynik("pliki: nowy katalog na liście po potwierdzeniu", await czekajNaNazwy(strona, ["caddy", "nowy-katalog", "hosts", "logo.png", "obraz.bin"]) && /Utworzono katalog nowy-katalog/.test(await komunikatPlikow(strona)));

  // Zmiana nazwy w wierszu: okno z podglądem „było → będzie”.
  await (await wMenuWiersza(strona, "hosts", "rename")).click();
  await strona.locator('input[data-klucz="nowa-nazwa|hosts"]').fill("hosts.stary");
  await strona.locator('input[data-klucz="nowa-nazwa|hosts"]').press("Enter");
  await czekajNaOkno(strona);
  const oknoNazwy = await trescOkna(strona);
  wynik("pliki: zmiana nazwy pokazuje „było → będzie”", /Zmienić nazwę\?/.test(oknoNazwy) && /hosts/.test(oknoNazwy) && /hosts\.stary/.test(oknoNazwy) && (await okno(strona).locator('[data-confirm="preview"]').count()) === 1, oknoNazwy.slice(0, 300));
  await potwierdz(strona);
  wynik("pliki: zmiana nazwy po potwierdzeniu", await czekajNaNazwy(strona, ["caddy", "nowy-katalog", "hosts.stary", "logo.png", "obraz.bin"]) && /Zmieniono nazwę/.test(await komunikatPlikow(strona)));

  // Do kosza: okno z odpowiedzią „Czy da się cofnąć”.
  await (await wMenuWiersza(strona, "hosts.stary", "trash")).click();
  await czekajNaOkno(strona);
  const oknoKosza = await trescOkna(strona);
  wynik("pliki: do kosza przez okno potwierdzenia (odwracalne)", /Przenieść do kosza: hosts\.stary\?/i.test(oknoKosza) && /Czy da się cofnąć Tak/i.test(oknoKosza) && (await okno(strona).locator('[data-akcja="confirm"]').innerText()).trim().toLowerCase() === "do kosza", oknoKosza.slice(0, 300));
  await potwierdz(strona);
  wynik("pliki: usunięcie do kosza po potwierdzeniu", (await licznik()).usunietyPlik === "/etc/hosts.stary" && /Przeniesiono do kosza: hosts\.stary/.test(await komunikatPlikow(strona)));

  // Wpis poza koszem: usługa odmawia kosza, więc strona prosi osobno o trwałe usunięcie.
  await strona.locator('[data-row="caddy"] a[data-files="name"]').click();
  await czekajNaNazwy(strona, ["Caddyfile"]);
  await (await wMenuWiersza(strona, "Caddyfile", "trash")).click();
  await czekajNaOkno(strona);
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => /Usunąć trwale/.test((document.querySelector("#okno-potwierdzenia") || {}).textContent || ""), null, { timeout: 8000 });
  const oknoTrwale = await trescOkna(strona);
  wynik("pliki: poza koszem strona pyta osobno o trwałe usunięcie", /nie trafi do kosza/.test(oknoTrwale) && /Czy da się cofnąć Nie/i.test(oknoTrwale) && (await okno(strona).locator('[data-akcja="confirm"]').innerText()).trim().toLowerCase() === "usuń trwale", oknoTrwale.slice(0, 300));
  await anuluj(strona);
  wynik("pliki: odmowa trwałego usunięcia zostawia plik", JSON.stringify(await nazwyWierszy(strona)) === JSON.stringify(["Caddyfile"]));
  await (await wMenuWiersza(strona, "Caddyfile", "trash")).click();
  await czekajNaOkno(strona);
  await okno(strona).locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => /Usunąć trwale/.test((document.querySelector("#okno-potwierdzenia") || {}).textContent || ""), null, { timeout: 8000 });
  await potwierdz(strona);
  wynik("pliki: trwałe usunięcie po drugim potwierdzeniu", (await licznik()).usunietyPlik === "/etc/caddy/Caddyfile" && /na stałe/.test(await komunikatPlikow(strona)), await komunikatPlikow(strona));
  await przejdz(strona, ETC);
  await czekajNaTabele(strona);

  // Wysyłanie: okno z listą plików, zastąpienie istniejącego dopiero po osobnej zgodzie.
  await strona.locator('input[data-files="upload-input"]').setInputFiles({ name: "notatka.txt", mimeType: "text/plain", buffer: Buffer.from("treść notatki") });
  await czekajNaOkno(strona);
  const oknoWysylania = await trescOkna(strona);
  wynik("pliki: wysyłanie przez okno z katalogiem, listą i rozmiarem", /Wysłać plik notatka\.txt\?/.test(oknoWysylania) && /\/etc/.test(oknoWysylania) && /Rozmiar razem/.test(oknoWysylania), oknoWysylania.slice(0, 300));
  await anuluj(strona);
  wynik("pliki: „Anuluj” nic nie wysyła", (await licznik()).wyslany === undefined);
  await strona.locator('input[data-files="upload-input"]').setInputFiles({ name: "notatka.txt", mimeType: "text/plain", buffer: Buffer.from("treść notatki") });
  await czekajNaOkno(strona);
  await potwierdz(strona);
  await czekajNaKomunikat(strona, /Wysłano notatka\.txt/);
  wynik("pliki: wysłanie pliku do bieżącego katalogu", (await licznik()).wyslany.sciezka === "/etc/notatka.txt");
  await strona.locator('input[data-files="upload-input"]').setInputFiles({ name: "notatka.txt", mimeType: "text/plain", buffer: Buffer.from("druga") });
  await czekajNaOkno(strona);
  await potwierdzIczekajNaOknoZ(strona, /Zastąpić plik notatka\.txt\?/i);
  wynik("pliki: istniejący plik zastępowany dopiero po osobnym potwierdzeniu", /Czy da się cofnąć Częściowo/i.test(await trescOkna(strona)));
  await potwierdz(strona);
  await czekajNaKomunikat(strona, /Wysłano notatka\.txt/);
  wynik("pliki: zastąpienie wysyła z nadpisaniem", (await licznik()).wyslany.nadpisz === "1");

  // Pobranie: bez okna (nic nie zmienia), jednorazowy link.
  const pobranie = strona.waitForEvent("download", { timeout: 8000 });
  await (await wMenuWiersza(strona, "obraz.bin", "download")).click();
  await pobranie;
  wynik("pliki: pobranie przez jednorazowy link", (await licznik()).pobierany === "/etc/obraz.bin");
  wynik("pliki: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Właściwości w panelu szczegółów (?panel=): fakty, rozmiar katalogu, suma SHA-256, historia, czynności, błąd odczytu ---------- */

const fakt = (strona, id) => panel(strona).locator('[data-fact="' + id + '"]');
const sha256 = (tekst) => require("crypto").createHash("sha256").update(tekst).digest("hex");

async function scenariuszWlasciwosci(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, DANE);
  await czekajNaTabele(strona);
  wynik("pliki: katalog z dowiązaniem i plikiem (katalogi na początku)", JSON.stringify(await nazwyWierszy(strona)) === JSON.stringify(["projekt", "skrot", "notatki.txt"]), JSON.stringify(await nazwyWierszy(strona)));
  await dtKlikAkcje(wiersz(strona, "notatki.txt").locator('[data-akcja="table-action"]'));
  await panel(strona).waitFor({ timeout: 8000 });
  wynik("właściwości: panel obok listy, element w adresie (?panel=)", (await hash(strona)).endsWith("?panel=notatki.txt") && /notatki\.txt/.test(await panel(strona).locator(".detail-panel-title").innerText()), await hash(strona));
  await fakt(strona, "wlasciciel").waitFor({ timeout: 8000 });
  await strona.waitForFunction(() => /admin \(1001\)/.test((document.querySelector('[data-detail-panel="pliki"] [data-fact="wlasciciel"]') || {}).textContent || ""), null, { timeout: 8000 });
  wynik("właściwości: odczyt właściwości dopełnia fakty (właściciel, grupa, prawa, typ zawartości)", /danaco-projekty \(1001\)/.test(await fakt(strona, "grupa").innerText()) && /0644/.test(await fakt(strona, "prawa").innerText()) && /text\/plain/.test(await fakt(strona, "mime").innerText()));
  wynik("właściwości: ścieżka z przyciskiem kopiowania", /\/srv\/dane\/notatki\.txt/.test(await fakt(strona, "sciezka").innerText()) && (await fakt(strona, "sciezka").locator('[data-klucz="kopiuj"]').count()) === 1);
  wynik("właściwości: odczyt właściwości wywołany raz dla wpisu", (await licznik()).wlasciwosci.filter((s) => s === "/srv/data/notatki.txt").length === 1);
  await zrzut(strona, "panel-1366");

  // Suma SHA-256 na żądanie, z kopiowaniem.
  await panel(strona).locator('[data-akcja="files-props-sum"]').click();
  await panel(strona).locator("[data-files-props=sum]").waitFor({ timeout: 8000 });
  wynik("właściwości: suma SHA-256 po kliknięciu, z kopiowaniem", (await panel(strona).locator("[data-files-props=sum]").innerText()) === sha256("n\n") && (await fakt(strona, "sha").locator('[data-klucz="kopiuj"]').count()) === 1);
  // Historia na żądanie: pusta, potem po zmianie nazwy z panelu.
  await panel(strona).locator('[data-akcja="files-props-history"]').click();
  await strona.waitForFunction(() => /Brak zapisanych zmian/.test((document.querySelector('[data-detail-panel="pliki"]') || {}).textContent || ""), null, { timeout: 8000 });
  wynik("właściwości: historia ścieżki na żądanie (pusta)", true);

  // Esc zamyka panel, fokus wraca na „Właściwości” wiersza.
  await strona.keyboard.press("Escape");
  await panel(strona).waitFor({ state: "detached", timeout: 5000 });
  wynik("właściwości: Esc zamyka panel, adres bez ?panel=, fokus wraca na przycisk", !(await hash(strona)).includes("panel=") && await strona.evaluate(() => document.activeElement && document.activeElement.getAttribute("data-panel-opener") === "notatki.txt"), await hash(strona));

  // Katalog: rozmiar liczony na żądanie.
  await dtKlikAkcje(wiersz(strona, "projekt").locator('[data-akcja="table-action"]'));
  await panel(strona).locator('[data-akcja="files-props-size"]').click();
  await strona.waitForFunction(() => /na dysku/.test((document.querySelector('[data-detail-panel="pliki"]') || {}).textContent || ""), null, { timeout: 8000 });
  wynik("właściwości: rozmiar katalogu liczony po kliknięciu, z „Policz ponownie”", (await licznik()).rozmiarKatalogu === 1 && (await panel(strona).locator('[data-akcja="files-props-size"]').count()) === 1 && /Zawartość/.test(await fakt(strona, "zawartosc").innerText()) && /bezpośrednio/.test(await fakt(strona, "zawartosc").innerText()));
  await stub("/_scenariusz", { rozmiar: "czesciowy" });
  await panel(strona).locator('[data-akcja="files-props-size"]').click();
  await strona.waitForFunction(() => /Wynik częściowy/.test((document.querySelector('[data-detail-panel="pliki"]') || {}).textContent || ""), null, { timeout: 8000 });
  wynik("właściwości: wynik częściowy rozmiaru z powodem przerwania", /limit czasu/.test(await fakt(strona, "rozmiar").innerText()));
  await stub("/_scenariusz", { rozmiar: "blad" });
  await panel(strona).locator('[data-akcja="files-props-size"]').click();
  await strona.waitForFunction(() => /nie odpowiedział/.test((document.querySelector('[data-detail-panel="pliki"]') || {}).textContent || ""), null, { timeout: 8000 });
  wynik("właściwości: błąd liczenia z ponowieniem", (await panel(strona).locator('[data-akcja="files-props-size"]').count()) === 1);
  await strona.keyboard.press("Escape");

  // Dowiązanie i wpis krytyczny.
  await dtKlikAkcje(wiersz(strona, "skrot").locator('[data-akcja="table-action"]'));
  await strona.waitForFunction(() => !!document.querySelector('[data-detail-panel="pliki"] [data-fact="cel"]'), null, { timeout: 8000 });
  wynik("właściwości: dowiązanie pokazuje cel", /\/etc/.test(await fakt(strona, "cel").innerText()) && /Dowiązanie/.test(await fakt(strona, "typ").innerText()));
  await przejdz(strona, ETC + "?panel=caddy");
  await panel(strona).waitFor({ timeout: 8000 });
  await fakt(strona, "krytyczny").waitFor({ timeout: 8000 });
  wynik("właściwości: wpis krytyczny z ostrzeżeniem o skutku", /Wpis krytyczny/.test(await fakt(strona, "krytyczny").innerText()) && /uszkodzić system/.test(await fakt(strona, "krytyczny").innerText()));
  await zrzut(strona, "panel-krytyczny-1366");

  // Czynności panelu: zmiana nazwy przenosi edycję do wiersza, usunięcie przez okno.
  await przejdz(strona, ETC + "?panel=hosts");
  await panel(strona).locator('[data-akcja="panel-rename"]').click();
  await panel(strona).waitFor({ state: "detached", timeout: 5000 });
  wynik("właściwości: „Zmień nazwę” z panelu otwiera edycję w wierszu", (await strona.locator('input[data-klucz="nowa-nazwa|hosts"]').count()) === 1);
  await strona.locator('[data-akcja="files-rename-cancel"]').click();
  await przejdz(strona, ETC + "?panel=hosts");
  await panel(strona).locator('[data-akcja="panel-trash"]').click();
  await czekajNaOkno(strona);
  wynik("właściwości: „Usuń…” z panelu otwiera okno potwierdzenia", /Przenieść do kosza: hosts\?/i.test(await trescOkna(strona)));
  await anuluj(strona);
  wynik("właściwości: anulowanie zostawia panel i plik", (await panel(strona).count()) === 1 && (await licznik()).usunietyPlik === undefined);
  await panel(strona).locator('[data-akcja="panel-trash"]').click();
  await czekajNaOkno(strona);
  await potwierdz(strona);
  await panel(strona).waitFor({ state: "detached", timeout: 5000 });
  wynik("właściwości: po usunięciu panel się zamyka", (await licznik()).usunietyPlik === "/etc/hosts" && !(await hash(strona)).includes("panel="));

  // Panel wpisu, którego nie ma, i błąd odczytu właściwości.
  await przejdz(strona, ETC + "?panel=nie-ma.txt");
  await panel(strona).waitFor({ timeout: 8000 });
  wynik("właściwości: wpis, którego nie ma, daje komunikat i „Zamknij”", /Tej pozycji już nie ma/.test(await panel(strona).innerText()) && (await panel(strona).locator('[data-akcja="panel-close-gone"]').count()) === 1);
  await stub("/_scenariusz", { wlasciwosci: "blad" });
  await przejdz(strona, ETC + "?panel=logo.png");
  await panel(strona).waitFor({ timeout: 8000 });
  await panel(strona).locator('[data-akcja="retry"]').waitFor({ timeout: 8000 });
  wynik("właściwości: błąd odczytu z „Spróbuj ponownie”, fakty z listy zostają", /Nie udało się pobrać właściwości/.test(await panel(strona).innerText()) && (await fakt(strona, "sciezka").count()) === 1);
  await stub("/_scenariusz", { wlasciwosci: null });
  await panel(strona).locator('[data-akcja="retry"]').click();
  await strona.waitForFunction(() => /image\/png/.test((document.querySelector('[data-detail-panel="pliki"]') || {}).textContent || ""), null, { timeout: 8000 });
  wynik("właściwości: ponowienie odczytu dopełnia fakty", true);
  const axe = zrodloAxe();
  if (axe !== null) {
    const naruszenia = await naruszeniaAxe(strona, axe, '[data-detail-panel="pliki"]');
    wynik("właściwości: dostępność panelu (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
  }
  wynik("właściwości: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Działania zbiorcze: jedno okno potwierdzenia na wiele wpisów ---------- */

const poleOperacji = (strona, nazwa) => strona.locator('[data-files="operation-form"] [data-klucz="zarz|wejscie|zbiorcza-' + nazwa + '"]');
const operacje = async () => (await licznik()).operacjeNaWpisie || [];

async function scenariuszZbiorczych(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ETC);
  await czekajNaTabele(strona);
  await zaznacz(strona, ["hosts", "logo.png"]);
  await strona.locator('[data-zaznaczone="2"]').waitFor({ timeout: 5000 });
  const przyciski = await strona.locator("[data-zaznaczone] [data-akcja]").evaluateAll((p) => p.map((x) => x.getAttribute("data-akcja")));
  wynik("zbiorcze: pasek z liczbą zaznaczonych i działaniami (pobierz, kosz, kopiuj, przenieś, ZIP, uprawnienia)", /Zaznaczone: 2/.test(await strona.locator("[data-zaznaczone] [role=status]").innerText())
    && JSON.stringify(przyciski.filter((a) => a.startsWith("files-"))) === JSON.stringify(["files-bulk-download", "files-bulk-trash", "files-bulk-copy", "files-bulk-move", "files-bulk-zip", "files-bulk-permissions"]), JSON.stringify(przyciski));
  await zrzut(strona, "zbiorcze-1366");

  // Kopiowanie: formularz katalogu docelowego i polityki konfliktu, potem jedno okno z podglądem.
  await strona.locator('[data-akcja="files-bulk-copy"]').click();
  await poleOperacji(strona, "katalog").fill("/srv/data");
  await strona.locator('[data-akcja="files-operation-next"]').click();
  await czekajNaOkno(strona);
  const oknoKopii = await trescOkna(strona);
  wynik("zbiorcze: kopiowanie w jednym oknie z celem i podglądem „było → będzie”", /Skopiować 2 wpisy\?/i.test(oknoKopii) && /\/srv\/dane\/hosts/.test(oknoKopii) && /\/srv\/dane\/logo\.png/.test(oknoKopii) && (await okno(strona).locator('[data-confirm="preview"]').count()) === 1, oknoKopii.slice(0, 400));
  await anuluj(strona);
  wynik("zbiorcze: „Anuluj” niczego nie kopiuje", (await operacje()).length === 0 && (await strona.locator('[data-files="operation-form"]').count()) === 1);
  await strona.locator('[data-akcja="files-operation-next"]').click();
  await czekajNaOkno(strona);
  await potwierdz(strona);
  await czekajNaKomunikat(strona, /Skopiowano do \/srv\/dane: 2 z 2/);
  const kopie = await operacje();
  wynik("zbiorcze: kopiowanie wpis po wpisie przez te same żądania", kopie.length === 2 && kopie.every((o) => o.rodzaj === "kopiuj" && o.katalog === "/srv/data" && o.konflikt === "zapytaj"), JSON.stringify(kopie));
  wynik("zbiorcze: po operacji zaznaczenie i formularz znikają", (await strona.locator("[data-zaznaczone]").count()) === 0 && (await strona.locator('[data-files="operation-form"]').count()) === 0);

  // Konflikt nazwy: domyślnie pomija, „Zapisz pod nową nazwą” zapisuje obok.
  await zaznacz(strona, ["hosts"]);
  await strona.locator('[data-akcja="files-bulk-copy"]').click();
  await poleOperacji(strona, "katalog").fill("/srv/data");
  await strona.locator('[data-akcja="files-operation-next"]').click();
  await czekajNaOkno(strona);
  await potwierdz(strona);
  await czekajNaKomunikat(strona, /Pominięto, bo nazwa jest zajęta: hosts/);
  wynik("zbiorcze: zajęta nazwa jest pomijana i zgłoszona", true);
  await zaznacz(strona, ["hosts"]);
  await strona.locator('[data-akcja="files-bulk-copy"]').click();
  await poleOperacji(strona, "katalog").fill("/srv/data");
  await strona.locator('[data-files="operation-form"] select').selectOption("nowa-nazwa");
  await strona.locator('[data-akcja="files-operation-next"]').click();
  await czekajNaOkno(strona);
  await potwierdz(strona);
  await czekajNaKomunikat(strona, /Skopiowano do \/srv\/dane: 1 z 1/);
  wynik("zbiorcze: „Zapisz pod nową nazwą” przy zajętej nazwie", (await operacje()).pop().konflikt === "nowa-nazwa");

  // Przenoszenie z wyższym ryzykiem w oknie; wpis znika z katalogu.
  await zaznacz(strona, ["obraz.bin"]);
  await strona.locator('[data-akcja="files-bulk-move"]').click();
  await poleOperacji(strona, "katalog").fill("/srv/data");
  await strona.locator('[data-akcja="files-operation-next"]').click();
  await czekajNaOkno(strona);
  wynik("zbiorcze: przenoszenie w oknie z ryzykiem „średnie”", /Przenieść 1 wpis\?/i.test(await trescOkna(strona)) && /Ryzyko średnie/i.test(await trescOkna(strona)));
  await potwierdz(strona);
  await czekajNaKomunikat(strona, /Przeniesiono do \/srv\/dane: 1 z 1/);
  wynik("zbiorcze: przeniesiony wpis znika z listy", await czekajNaNazwy(strona, ["caddy", "hosts", "logo.png"]));
  await zaznacz(strona, ["hosts"]);
  await strona.locator('[data-akcja="files-bulk-move"]').click();
  await poleOperacji(strona, "katalog").fill("/etc");
  wynik("zbiorcze: przeniesienie do tego samego katalogu jest zablokowane z powodem", (await strona.locator('[data-akcja="files-operation-next"]').getAttribute("aria-disabled")) === "true" && /już są w tym katalogu/.test(await strona.locator('[data-files="operation-form"]').innerText()));
  await strona.locator('[data-akcja="files-operation-cancel"]').click();
  wynik("zbiorcze: „Anuluj” zamyka formularz", (await strona.locator('[data-files="operation-form"]').count()) === 0);

  // ZIP: jedno archiwum z zaznaczonych.
  await przejdz(strona, ETC);
  await czekajNaNazwy(strona, ["caddy", "hosts", "logo.png"]);
  await strona.locator('input[data-akcja="table-select-all"]').check();
  await strona.locator('[data-akcja="files-bulk-zip"]').click();
  wynik("zbiorcze: domyślna nazwa archiwum od katalogu", (await poleOperacji(strona, "nazwa").inputValue()) === "etc.zip");
  await strona.locator('[data-akcja="files-operation-next"]').click();
  await czekajNaOkno(strona);
  wynik("zbiorcze: ZIP w oknie z nazwą archiwum", /Spakować do ZIP\?/i.test(await trescOkna(strona)) && /\/etc\/etc\.zip/.test(await trescOkna(strona)));
  await potwierdz(strona);
  await czekajNaKomunikat(strona, /Spakowano 3 wpisy do \/etc\/etc\.zip/);
  wynik("zbiorcze: jedno żądanie ZIP ze wszystkimi nazwami", (await operacje()).pop().nazwy.length === 3);

  // Kosz: jedno okno, jedna wiadomość.
  await przejdz(strona, ETC);
  await czekajNaTabele(strona);
  await zaznacz(strona, ["logo.png", "etc.zip"]);
  await strona.locator('[data-akcja="files-bulk-trash"]').click();
  await czekajNaOkno(strona);
  wynik("zbiorcze: do kosza jednym oknem dla dwóch wpisów", /Przenieść do kosza: 2 wpisy\?/i.test(await trescOkna(strona)) && /Czy da się cofnąć Tak/i.test(await trescOkna(strona)), (await trescOkna(strona)).slice(0, 300));
  await potwierdz(strona);
  await czekajNaKomunikat(strona, /Przeniesiono do kosza: 2/);
  wynik("zbiorcze: usunięte wpisy znikają z listy", await czekajNaNazwy(strona, ["caddy", "hosts"]));
  // „Zaznacz wszystkie” i pobranie wielu plików.
  await strona.locator('input[data-akcja="table-select-all"]').check();
  wynik("zbiorcze: zaznacz wszystkie", (await strona.locator('input[data-akcja="table-select"]:checked').count()) === (await strona.locator('input[data-akcja="table-select"]').count()));
  await strona.locator('[data-akcja="table-clear-selection"]').click();
  wynik("zbiorcze: „Odznacz” czyści zaznaczenie", (await strona.locator("[data-zaznaczone]").count()) === 0);
  const axe = zrodloAxe();
  if (axe !== null) {
    await zaznacz(strona, ["hosts"]);
    await strona.locator('[data-akcja="files-bulk-copy"]').click();
    const naruszenia = await naruszeniaAxe(strona, axe, "#widok");
    wynik("zbiorcze: dostępność listy z paskiem i formularzem (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
  }
  wynik("zbiorcze: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Szukanie w podkatalogach, przejście do ścieżki, kosz i kopia tylko do odczytu ---------- */

async function scenariuszSzukaniaIOdczytu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ETC);
  await czekajNaTabele(strona);
  await (await wMenuStrony(strona, "search-deep")).click();
  const sekcja = strona.locator('[data-section="pliki-szukanie"]');
  await sekcja.waitFor({ timeout: 5000 });
  await sekcja.locator("input").fill("caddy");
  await sekcja.locator("input").press("Enter");
  await strona.locator('[data-files="search-results"] a').first().waitFor({ timeout: 8000 });
  wynik("szukanie: wyniki w podkatalogach z pełnymi ścieżkami w tabeli", (await licznik()).szukanie.wzor === "caddy" && /\/etc\/caddy\/Caddyfile/.test(await strona.locator('[data-files="search-results"]').innerText()));
  await strona.locator('[data-files="search-results"] a', { hasText: "Caddyfile" }).click();
  await strona.locator(".cm-content").waitFor({ timeout: 8000 });
  wynik("szukanie: wynik otwiera plik w edytorze", (await hash(strona)).includes("/edycja//etc/caddy/Caddyfile"), await hash(strona));
  await przejdz(strona, ETC);
  await czekajNaTabele(strona);
  wynik("szukanie: po powrocie z edytora do tego samego katalogu sekcja i wyniki zostają", (await strona.locator('[data-section="pliki-szukanie"]').count()) === 1 && (await strona.locator('[data-files="search-results"] a').count()) === 1);
  await przejdz(strona, DANE);
  await czekajNaTabele(strona);
  wynik("szukanie: po zmianie katalogu sekcja szukania jest zamknięta", (await strona.locator('[data-section="pliki-szukanie"]').count()) === 0);
  await przejdz(strona, ETC);
  await czekajNaTabele(strona);
  await (await wMenuStrony(strona, "search-deep")).click();
  await strona.locator('[data-section="pliki-szukanie"] input').fill("zzz-nie-ma");
  await strona.locator('[data-akcja="files-search-run"]').click();
  await strona.waitForFunction(() => /Nic nie znaleziono/.test((document.querySelector('[data-files="search-results"]') || {}).textContent || ""), null, { timeout: 8000 });
  await strona.locator('[data-akcja="files-search-close"]').click();
  wynik("szukanie: brak wyników i zamknięcie sekcji", (await strona.locator('[data-section="pliki-szukanie"]').count()) === 0);

  // Przejście do ścieżki: bezwzględna działa, względna daje podpowiedź.
  await (await wMenuStrony(strona, "go-to")).click();
  await strona.locator('[data-files="go-to"] input').fill("etc");
  await strona.locator('[data-akcja="files-go"]').click();
  wynik("przejście: ścieżka względna daje podpowiedź zamiast przejścia", /Podaj ścieżkę bezwzględną/.test(await komunikatPlikow(strona)) && (await hash(strona)).endsWith("/pliki//etc"));
  await strona.locator('[data-files="go-to"] input').fill("/srv/data/");
  await strona.locator('[data-files="go-to"] input').press("Enter");
  await czekajNaNazwy(strona, ["projekt", "skrot", "notatki.txt"]);
  wynik("przejście: ścieżka bezwzględna otwiera katalog", (await hash(strona)).endsWith("/pliki//srv/data"), await hash(strona));

  // Wskazany plik w adresie (?plik=) jest zaznaczony i przewinięty; nieistniejący daje komunikat.
  await przejdz(strona, DANE + "?plik=notatki.txt");
  await strona.locator('[data-row="notatki.txt"][data-zaznaczony="true"]').waitFor({ timeout: 8000 });
  wynik("adres: ?plik= zaznacza wpis w eksploratorze", (await strona.locator('input[data-akcja="table-select"]:checked').count()) === 1);
  await przejdz(strona, ETC + "?plik=nie-ma.txt");
  await czekajNaNazwy(strona, ["caddy", "hosts", "logo.png", "obraz.bin"]);
  wynik("adres: ?plik= nieistniejącego wpisu daje komunikat", /W tym katalogu nie ma nie-ma\.txt/.test(await komunikatPlikow(strona)), await komunikatPlikow(strona));

  // Wpis z kosza: tylko do odczytu (bez wysyłania, nowych wpisów, zmiany nazwy, usuwania).
  const trasaKosza = KORZEN + "/" + encodeURIComponent("/danaco-nexus/danaco-trash/danaco-nexus/danaco-projects/x/2026-10-07T07-30-00-12-23_stary-projekt");
  await przejdz(strona, trasaKosza);
  await czekajNaNazwy(strona, ["a.txt"]);
  const pasek = await strona.locator(".header-strony-akcje").innerText();
  const menuKosza = await (async () => { await wiersz(strona, "a.txt").locator('[data-akcja="more"]').click(); return wiersz(strona, "a.txt").locator("[role=menuitem]").evaluateAll((p) => p.map((x) => x.getAttribute("data-akcja"))); })();
  wynik("kosz: podgląd katalogu z kosza jest tylko do odczytu", /tylko do odczytu/.test(await strona.locator("#widok").innerText()) && !/Wyślij pliki|Nowy katalog|Nowy plik/i.test(pasek) && JSON.stringify(menuKosza) === JSON.stringify(["table-action", "edit", "download"]), JSON.stringify(menuKosza));
  await strona.keyboard.press("Escape");
  wynik("kosz: wiersz z kosza ma „Podgląd” zamiast „Edytuj”", /Podgląd/i.test(await (async () => { await wiersz(strona, "a.txt").locator('[data-akcja="more"]').click(); return wiersz(strona, "a.txt").locator('[data-akcja="edit"]').innerText(); })()));
  await strona.keyboard.press("Escape");
  wynik("szukanie i odczyt: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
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
    const wszystkie = { scenariuszListy, scenariuszTelefonu, scenariuszCzynnosci, scenariuszWlasciwosci, scenariuszZbiorczych, scenariuszSzukaniaIOdczytu };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", opoznienieOperacji: 0, wlasciwosci: null, rozmiar: null, suma: null, historia: null, kosz: null, kopie: null });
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
