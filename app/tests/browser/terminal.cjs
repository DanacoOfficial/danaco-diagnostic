// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze terminala w prawdziwej przeglądarce na serwerze próbnym API: otwarcie z serwera, samouczek, wpisywanie, wynik, kolory, rozmiar,
// kopiowanie i wklejanie, zerwanie połączenia, powrót do widoku, odświeżenie strony, wylogowanie, 400 i 1366 px oraz dostępność.
// Uruchomienie: node terminal.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const ZRZUTY = process.env.DANACO_ZRZUTY || katalog;
const SERWER = "danaco-nexus";
const STAN = '[data-terminal="state"]';
const OKNO = "#okno-potwierdzenia";
const AKCJE = ".header-strony-akcje";
const ADRES_TERMINALA = `#/serwer/${SERWER}/terminal`;
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const ustaw = (scenariusz) => stub("/_scenariusz", Object.assign({ przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", terminal_otwarcie: null, terminal_wyjscie: null, terminal_wejscie: null, terminal_pakiet: null }, scenariusz || {}));
const czekajAz = async (warunek, limit = 15000) => {
  const koniec = Date.now() + limit;
  while (Date.now() < koniec) { if (await warunek()) return true; await pauza(50); }
  return false;
};
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));

function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}

const SKRYPT_SESJI = () => {
  try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ }
  const korzenTerminala = () => { const g = document.querySelector("#terminal-gospodarz .terminal-gospodarz"); return g && g.shadowRoot ? g.shadowRoot : null; };
  window.__ekranTerminala = () => {
    const korzen = korzenTerminala();
    return korzen ? Array.from(korzen.querySelectorAll(".xterm-rows > div")).map((d) => d.textContent.replace(/\u00a0/g, " ").trimEnd()).join("\n") : "";
  };
};

async function otworz(przegladarka, opcje = {}) {
  const kontekst = await przegladarka.newContext({
    viewport: { width: opcje.szerokosc || 1366, height: opcje.wysokosc || 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light", reducedMotion: "no-preference",
    permissions: ["clipboard-read", "clipboard-write"],
  });
  await kontekst.addInitScript(SKRYPT_SESJI);
  const strona = await kontekst.newPage();
  const bledy = [];
  const naruszeniaCsp = [];
  strona.on("console", (m) => {
    if (process.env.DANACO_KONSOLA === "1") console.log("KONSOLA " + m.type() + ": " + m.text().slice(0, 300));
    if (/Content Security Policy/i.test(m.text())) naruszeniaCsp.push(m.text().slice(0, 200));
    else if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text());
  });
  strona.on("pageerror", (blad) => { if (process.env.DANACO_KONSOLA === "1") console.log("WYJATEK " + blad.message); bledy.push("wyjątek: " + blad.message); });
  await strona.goto(plik("zywa.html", opcje.trasa || "#/"));
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  return { kontekst, strona, bledy, naruszeniaCsp };
}
const ekran = (strona) => strona.evaluate(() => window.__ekranTerminala());
const czekajNaEkran = async (strona, wzorzec, limit) => {
  try {
    await strona.waitForFunction(([w, flagi]) => new RegExp(w, flagi).test(window.__ekranTerminala()), [wzorzec.source, wzorzec.flags], { timeout: limit || 10000 });
  } catch (blad) {
    throw new Error(`na ekranie terminala nie ma ${wzorzec}; ekran: ${JSON.stringify((await ekran(strona)).slice(-400))}`);
  }
};
const ETYKIETY_STANOW = { dziala: /Połączono/, wznawianie: /Wznawiam/, zamkniety: /Zamknięty/, blad: /Nie otwarto/, laczenie: /Łączę/ };
const czekajNaStan = async (strona, stan, limit) => {
  try {
    await strona.waitForFunction(([x, w]) => { const el = document.querySelector('[data-terminal="state"] .badge'); return !!el && new RegExp(w).test(el.textContent); }, [stan, ETYKIETY_STANOW[stan].source], { timeout: limit || 10000 });
  } catch (blad) {
    throw new Error(`terminal nie przeszedł w stan „${stan}”; plakietka: ${JSON.stringify(await strona.locator(STAN).innerText().catch(() => null))}`);
  }
};
const identyfikatory = async () => (await licznik()).terminal.wyjscie.map((w) => w.id);
const tekstPlakietki = (strona) => strona.locator(STAN + " .badge").innerText();
// Chromium nie zachowuje pewnie sessionStorage stron file:// przy przeładowaniu, więc pamięć karty przechodzi przez window.name (jak w scenarios.cjs).
const PREFIKS_PAMIECI_KARTY = "danaco-test-pamiec-karty:";
const stronyZOdtwarzaniemPamieci = new WeakSet();
async function przeladujZPamieciaKarty(strona) {
  if (!stronyZOdtwarzaniemPamieci.has(strona)) {
    stronyZOdtwarzaniemPamieci.add(strona);
    await strona.addInitScript((prefiks) => {
      if (!window.name.startsWith(prefiks)) return;
      const wpisy = JSON.parse(window.name.slice(prefiks.length));
      window.name = "";
      sessionStorage.clear();
      for (const [klucz, wartosc] of wpisy) sessionStorage.setItem(klucz, wartosc);
    }, PREFIKS_PAMIECI_KARTY);
  }
  await strona.evaluate((prefiks) => { window.name = prefiks + JSON.stringify(Object.entries(sessionStorage)); }, PREFIKS_PAMIECI_KARTY);
  await strona.reload();
}
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);

/* Terminal stoi w menu „Więcej ▾” szkieletu strony serwera: otwiera menu i wybiera pozycję. */
async function kliknijTerminal(strona) {
  await strona.locator(AKCJE + ' [data-akcja="more"]').click();
  await strona.locator(`a[href="${ADRES_TERMINALA}"]`).click();
}

/* Akcje terminala stoją w szkielecie strony: główna („Kopiuj” albo „Nowy terminal”) i „Więcej ▾” (wklejanie, zamknięcie). */
async function zMenuStrony(strona, akcja) {
  await strona.locator(AKCJE + ' [data-akcja="more"]').click();
  await strona.locator(AKCJE + ' [data-akcja="' + akcja + '"]').click();
}
const kopiuj = (strona) => strona.locator(AKCJE + ' [data-akcja="terminal-copy"]').click();
const wklej = (strona) => zMenuStrony(strona, "terminal-paste");
// Zamknięcie terminala wymaga okna potwierdzenia (klocek confirm).
async function zamknijTerminal(strona) {
  await zMenuStrony(strona, "terminal-close");
  await strona.locator(OKNO + "[open]").waitFor({ timeout: 5000 });
  await strona.locator(OKNO + ' [data-akcja="confirm"]').click();
}

async function wejdzDoTerminala(przegladarka, opcje = {}) {
  const otwarta = await otworz(przegladarka, Object.assign({ trasa: `#/serwer/${SERWER}` }, opcje));
  await kliknijTerminal(otwarta.strona);
  await czekajNaStan(otwarta.strona, "dziala");
  return otwarta;
}
function wpisanoWSzczegolach(l) {
  return l.terminal.wejscie.map((w) => w.tekst).join("");
}

/* ---------- Otwarcie z serwera, samouczek, wpisywanie, wynik, kolory ---------- */

async function scenariuszPracy(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy, naruszeniaCsp } = await otworz(przegladarka, { trasa: `#/serwer/${SERWER}` });
  // Terminal stoi w menu „Więcej ▾” szkieletu strony serwera.
  await strona.locator(AKCJE + ' [data-akcja="more"]').click();
  const przycisk = strona.locator(`a[href="${ADRES_TERMINALA}"]`);
  wynik("strona serwera: pozycja Terminal w menu Więcej jest widoczna z opisem", await przycisk.isVisible() && /terminal/i.test(await przycisk.innerText()) && (await przycisk.getAttribute("data-opis")).length > 20,
    JSON.stringify([await przycisk.count(), await przycisk.isVisible(), await przycisk.innerText(), await przycisk.getAttribute("data-opis")]));
  await przycisk.click();
  await czekajNaStan(strona, "dziala");
  wynik("otwarcie: adres trasy terminala", await strona.evaluate(() => location.hash) === ADRES_TERMINALA);
  wynik("otwarcie: plakietka „Połączono”", /Połączono/.test(await tekstPlakietki(strona)));
  wynik("otwarcie: trasa terminala bez wskaźnika świeżości i ⟳ (stan pokazuje plakietka)", (await strona.locator('[data-akcja="refresh"]').count()) === 0 && !/odczyt (sprzed|ręczny)|bieżący odczyt/.test(await strona.locator("#widok").innerText()));
  let l = await licznik();
  wynik("otwarcie: żądanie z serwerem i rozmiarem okna", l.terminal.otworz.length === 1 && l.terminal.otworz[0].serwer === SERWER && l.terminal.otworz[0].kolumny >= 20 && l.terminal.otworz[0].wiersze >= 5
    && l.terminal.otworz[0].autoryzacja === "Bearer sesja-testowa", JSON.stringify(l.terminal.otworz));
  wynik("pakiet: pobrany raz z usługi", l.pakietTerminala === 1);
  await czekajNaEkran(strona, /Powłoka próbna na danaco-nexus \(Zażółć gęślą jaźń\)\s+\$/);
  wynik("wyjście: polskie znaki z powłoki widoczne na ekranie", /Zażółć gęślą jaźń/.test(await ekran(strona)));
  wynik("wyjście: terminal jest w cieniu DOM z elementem xterm", await strona.evaluate(() => {
    const gospodarz = document.querySelector("#terminal-gospodarz .terminal-gospodarz");
    return !!gospodarz && !!gospodarz.shadowRoot && !!gospodarz.shadowRoot.querySelector(".xterm .xterm-screen");
  }));
  wynik("fokus: po otwarciu pisze się od razu w terminalu", await strona.evaluate(() => { const g = document.querySelector("#terminal-gospodarz .terminal-gospodarz"); return !!g.shadowRoot.activeElement && g.shadowRoot.activeElement.classList.contains("xterm-helper-textarea"); }));

  await strona.keyboard.type("echo Zażółć gęślą jaźń 123");
  await strona.keyboard.press("Enter");
  await czekajNaEkran(strona, /\n?Zażółć gęślą jaźń 123\s*\n\$/);
  l = await licznik();
  wynik("wpisywanie: znaki i Enter dochodzą do powłoki w kolejności", wpisanoWSzczegolach(l) === "echo Zażółć gęślą jaźń 123\r", JSON.stringify(wpisanoWSzczegolach(l)));
  wynik("wpisywanie: położenia wejścia rosną bez dziur", l.terminal.wejscie.every((w, i, tab) => i === 0 ? w.o === 0 : w.o === tab[i - 1].o + Buffer.byteLength(tab[i - 1].tekst)));

  await strona.keyboard.type("stty size");
  await strona.keyboard.press("Enter");
  await czekajNaEkran(strona, /\n\d+ \d+\s*\n\$/);
  const odczyt = /\n(\d+) (\d+)\s*\n\$/.exec(await ekran(strona));
  l = await licznik();
  wynik("rozmiar: powłoka widzi te same wiersze i kolumny, które strona podała przy otwarciu", +odczyt[1] === l.terminal.otworz[0].wiersze && +odczyt[2] === l.terminal.otworz[0].kolumny && +odczyt[2] > 60, JSON.stringify([odczyt[0], l.terminal.otworz[0]]));

  await strona.keyboard.type("kolory");
  await strona.keyboard.press("Enter");
  await czekajNaEkran(strona, /czerwony rgb/);
  const kolory = await strona.evaluate(() => {
    const korzen = document.querySelector("#terminal-gospodarz .terminal-gospodarz").shadowRoot;
    const wiersze = Array.from(korzen.querySelectorAll(".xterm-rows > div"));
    const komorka = (tekst) => { for (const w of wiersze) for (const s of w.querySelectorAll("span")) if (s.textContent.trim() === tekst) return s; return null; };
    const czerwony = komorka("czerwony");
    const rgb = komorka("rgb");
    const tlo = komorka("tlo");
    return {
      czerwony: czerwony && getComputedStyle(czerwony).color, rgb: rgb && getComputedStyle(rgb).color, tlo: tlo && getComputedStyle(tlo).backgroundColor,
      arkusze: korzen.adoptedStyleSheets.length, elementyStyle: korzen.querySelectorAll("style").length + document.querySelectorAll(".terminal-gospodarz style").length,
    };
  });
  wynik("kolory: paleta ANSI pochodzi z arkusza konstruowanego", kolory.czerwony === "rgb(179, 54, 45)", JSON.stringify(kolory));
  wynik("kolory: kolor 24-bitowy trafia do komórki mimo polityki treści", kolory.rgb === "rgb(20, 60, 160)", JSON.stringify(kolory));
  wynik("kolory: kolor tła z palety 256", /^rgb\(/.test(kolory.tlo || "") && kolory.tlo !== "rgba(0, 0, 0, 0)", JSON.stringify(kolory));
  wynik("polityka treści: terminal nie tworzy elementów style", kolory.elementyStyle === 0 && kolory.arkusze >= 2, JSON.stringify(kolory));

  await strona.keyboard.press("Control+C");
  await czekajNaEkran(strona, /\^C\s*\n\$/);
  l = await licznik();
  wynik("Ctrl+C: do powłoki idzie znak przerwania", wpisanoWSzczegolach(l).endsWith("\x03"));

  await strona.keyboard.type("duzo");
  await strona.keyboard.press("Enter");
  await czekajNaEkran(strona, /wiersz 300/);
  for (let i = 0; i < 14; i += 1) await strona.keyboard.press("Shift+PageUp");
  await czekajNaEkran(strona, /^wiersz 1$/m);
  wynik("przewijanie: Shift+PageUp przewija historię terminala do pierwszego wiersza wyniku", true);

  wynik("szkielet: akcja główna „Kopiuj” jest aktywna po połączeniu", await strona.locator(AKCJE + ' [data-akcja="terminal-copy"]').isEnabled());
  await strona.locator(AKCJE + ' [data-akcja="more"]').click();
  const pozycje = await strona.locator(AKCJE + " [role=menuitem]").evaluateAll((p) => p.map((x) => x.getAttribute("data-akcja")));
  wynik("szkielet: „Więcej ▾” ma Wklej i Zamknij terminal", pozycje.includes("terminal-paste") && pozycje.includes("terminal-close"), pozycje.join(","));
  await strona.keyboard.press("Escape");

  wynik("konsola: bez naruszeń polityki treści", naruszeniaCsp.length === 0, naruszeniaCsp.join(" | "));
  wynik("konsola: bez błędów strony", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Panel stron nagłówka: pozycja „Terminal” w temacie Serwery ---------- */

async function scenariuszPaneluStron(przegladarka) {
  await ustaw();
  const { kontekst, strona } = await otworz(przegladarka, { trasa: `#/serwer/${SERWER}` });
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "visible", timeout: 5000 });
  const wpis = strona.locator(`#panel-nawigacji a.navigation-panel-link[href="${ADRES_TERMINALA}"]`);
  await wpis.waitFor({ timeout: 5000 });
  wynik("panel stron: „Terminal” stoi w zakładce Serwery, w grupie Łączność, z opisem", /Terminal/.test(await wpis.innerText())
    && (await strona.locator('#panel-nawigacji .navigation-panel-temat[data-temat="serwery"] .navigation-panel-grupa[aria-labelledby="panel-serwery-g-connectivity"]').locator(`a[href="${ADRES_TERMINALA}"]`).count()) === 1
    && (await wpis.locator(".navigation-panel-link-opis").innerText()).length > 10);
  await wpis.click();
  await czekajNaStan(strona, "dziala");
  wynik("panel stron: kliknięcie otwiera terminal serwera", (await strona.evaluate(() => location.hash)) === ADRES_TERMINALA);
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "visible", timeout: 5000 });
  wynik("panel stron: na stronie terminala pozycja jest bieżąca, a bieżący temat to Serwery", (await wpis.getAttribute("aria-current")) === "page" && /^serwery/i.test((await strona.locator('#nawigacja-glowna a[aria-current="page"]').innerText()).trim()));
  await kontekst.close();
}

/* ---------- Samouczek: wstawianie bez Entera, grupy, polecenia dla serwera ---------- */

async function scenariuszSamouczka(przegladarka) {
  await ustaw();
  const { kontekst, strona, naruszeniaCsp, bledy } = await wejdzDoTerminala(przegladarka);
  const grupy = await strona.locator("[data-samouczek=list] h3.section-title").allInnerTexts();
  wynik("samouczek: grupy poleceń i skróty klawiszowe", ["Poruszanie się", "Pliki", "Procesy", "Usługi systemd", "Dzienniki (journalctl)", "Dyski", "Sieć", "Skróty klawiszowe"].every((g) => grupy.includes(g)), grupy.join(", "));
  wynik("samouczek: pierwsza grupa jest rozwinięta, reszta zwinięta", await strona.evaluate(() => { const g = Array.from(document.querySelectorAll("[data-samouczek=list] > [data-section]")); return g.filter((x) => x.getAttribute("data-zwinieta") === "false").length >= 1 && g.some((x) => x.getAttribute("data-zwinieta") === "true"); }));
  const przelacznik = strona.locator("[data-samouczek=list] [data-section] .section-toggle", { hasText: "Poruszanie się" });
  const otwarta = await strona.evaluate(() => Array.from(document.querySelectorAll("[data-samouczek=list] > [data-section]")).find((x) => /Poruszanie/.test(x.textContent)).getAttribute("data-zwinieta") === "false");
  if (!otwarta) await przelacznik.click();
  await strona.locator("[data-samouczek=command]", { hasText: "Zawartość katalogu" }).click();
  await czekajNaEkran(strona, /\$ ls -lah/);
  let l = await licznik();
  wynik("samouczek: kliknięcie wstawia polecenie do terminala", /ls -lah/.test(wpisanoWSzczegolach(l)), JSON.stringify(wpisanoWSzczegolach(l)));
  wynik("samouczek: polecenie nie jest uruchamiane (brak Entera)", !/[\r\n]/.test(wpisanoWSzczegolach(l)));
  wynik("samouczek: fokus wraca do terminala", await strona.evaluate(() => { const g = document.querySelector("#terminal-gospodarz .terminal-gospodarz"); return !!g.shadowRoot.activeElement; }));
  await strona.keyboard.press("Enter");
  await czekajNaEkran(strona, /-bash: ls: polecenie nie istnieje/);
  wynik("samouczek: Enter uruchamia wstawione polecenie", true);

  const polecenia = await strona.evaluate(() => Array.from(document.querySelectorAll("[data-samouczek=command] code")).map((c) => c.textContent));
  wynik("samouczek: polecenia ogólne (systemctl, journalctl, df, docker, kosz)", ["systemctl --failed", "journalctl --disk-usage", "df -h", "ss -tulpn"].every((p) => polecenia.some((x) => x.includes(p))), `${polecenia.length} pozycji`);
  wynik("samouczek: polecenia właściwe dla serwera z jego stanu (usługi z błędem, kontenery, kosz)", polecenia.some((p) => /^systemctl status \S+ --no-pager$/.test(p)) && polecenia.some((p) => /^docker logs --tail 100 \S+$/.test(p)) && polecenia.some((p) => /^ls -lat \/\S+ \| head -20$/.test(p)) && polecenia.some((p) => /^sudo -u ".*systemctl show -p User.*validate --config/.test(p)), polecenia.slice(0, 12).join(" | "));
  wynik("samouczek: bez poleceń programów, których nie ma na serwerach (wg)", !polecenia.some((p) => /\bwg\b/.test(p)) && polecenia.some((p) => /^ip -br address show dev /.test(p)), polecenia.filter((p) => /\bwg\b|show dev/.test(p)).join(" | "));
  wynik("samouczek: polecenia zmieniające stan mają znacznik", (await strona.locator("[data-samouczek=tag]").count()) > 5);
  wynik("samouczek: etykiety bez długich opisów", (await strona.locator("[data-samouczek=label]").allInnerTexts()).every((e) => e.length < 90));

  await zamknijTerminal(strona);
  await czekajNaStan(strona, "zamkniety");
  wynik("samouczek: po zamknięciu terminala przyciski są nieaktywne", await strona.evaluate(() => Array.from(document.querySelectorAll("[data-samouczek=command]")).every((b) => b.disabled)));
  wynik("konsola: bez naruszeń polityki treści i błędów", naruszeniaCsp.length === 0 && bledy.length === 0, naruszeniaCsp.concat(bledy).join(" | "));
  await kontekst.close();
}

/* ---------- Kopiowanie, wklejanie, klawisze pomocnicze ---------- */

async function scenariuszSchowka(przegladarka) {
  await ustaw();
  const { kontekst, strona } = await wejdzDoTerminala(przegladarka);
  await strona.keyboard.type("echo schowek-probny");
  await strona.keyboard.press("Enter");
  await czekajNaEkran(strona, /\nschowek-probny\s*\n\$/);
  await kopiuj(strona);
  await strona.locator(".notification-blad").first().waitFor({ timeout: 4000 });
  wynik("kopiowanie: bez zaznaczenia strona mówi, co zrobić", /Zaznacz tekst/.test(await strona.locator(".notification-blad").first().innerText()));
  const ramka = await strona.locator("#terminal-gospodarz").boundingBox();
  await strona.mouse.click(ramka.x + 80, ramka.y + 12, { clickCount: 3 });
  await kopiuj(strona);
  await strona.waitForFunction(() => /Skopiowano/.test(document.querySelector("#powiadomienia").textContent));
  wynik("kopiowanie: zaznaczony tekst trafia do schowka", /Zażółć gęślą jaźń/.test(await strona.evaluate(() => navigator.clipboard.readText())));
  await strona.evaluate(() => navigator.clipboard.writeText("echo wklejone-z-schowka"));
  await wklej(strona);
  await czekajNaEkran(strona, /\$ echo wklejone-z-schowka/);
  let l = await licznik();
  wynik("wklejanie: przycisk wkleja tekst ze schowka bez Entera", /echo wklejone-z-schowka/.test(wpisanoWSzczegolach(l)) && !/echo wklejone-z-schowka[\r\n]/.test(wpisanoWSzczegolach(l)));
  await strona.keyboard.press("Control+Shift+KeyV");
  await czekajNaEkran(strona, /wklejone-z-schowka echo wklejone-z-schowka|echo wklejone-z-schowka.*echo wklejone-z-schowka/);
  wynik("wklejanie: skrót Ctrl+Shift+V wkleja ze schowka", true);
  await strona.locator("[data-terminal=keys] button", { hasText: "Ctrl+C" }).click();
  await czekajNaEkran(strona, /\^C\s*\n\$/);
  l = await licznik();
  wynik("klawisze pomocnicze: Ctrl+C z przycisku dochodzi do powłoki", wpisanoWSzczegolach(l).endsWith("\x03"));
  await strona.locator("[data-terminal=keys] button", { hasText: "↑" }).click();
  // Wejście idzie do usługi osobnym żądaniem po kliknięciu, a strzałka nie zostawia śladu na ekranie powłoki próbnej.
  await czekajAz(async () => wpisanoWSzczegolach(await licznik()).endsWith("\x1b[A"), 8000);
  l = await licznik();
  wynik("klawisze pomocnicze: strzałka w górę wysyła sekwencję", wpisanoWSzczegolach(l).endsWith("\x1b[A"));
  await kontekst.close();
}

/* ---------- Ctrl+C przy zapchanym wejściu ---------- */

async function scenariuszCtrlCPrzyZapchaniu(przegladarka) {
  await ustaw({ terminal_wejscie: "zapchane" });
  const { kontekst, strona } = await wejdzDoTerminala(przegladarka);
  await strona.evaluate(() => navigator.clipboard.writeText("w".repeat(20000)));
  await wklej(strona);
  await pauza(1500);
  wynik("zapchane wejście: wklejenie czeka w kolejce, usługa niczego nie przyjęła", wpisanoWSzczegolach(await licznik()) === "");
  await strona.keyboard.press("Control+C");
  await czekajAz(async () => wpisanoWSzczegolach(await licznik()).includes("\x03"), 8000);
  const l = await licznik();
  wynik("zapchane wejście: Ctrl+C dociera do usługi mimo nieprzyjętego wklejenia", wpisanoWSzczegolach(l) === "\x03", JSON.stringify(wpisanoWSzczegolach(l).length));
  const odrzucone = (await licznik()).terminal.odrzucone;
  await pauza(3500);
  const po = await licznik();
  wynik("zapchane wejście: niewysłana reszta wklejenia została porzucona (usługa nie dostaje już ponowień)", po.terminal.odrzucone === odrzucone && wpisanoWSzczegolach(po) === "\x03", JSON.stringify([odrzucone, po.terminal.odrzucone]));
  await kontekst.close();
}

/* ---------- Rozmiar okna, 400 i 1366 px ---------- */

async function scenariuszRozmiaru(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy, naruszeniaCsp } = await wejdzDoTerminala(przegladarka);
  await czekajNaEkran(strona, /\$/);
  const przed = (await licznik()).terminal.otworz[0];
  wynik("1366 px: bez przewijania poziomego", await bezNadmiaru(strona));
  const wyglad = await strona.evaluate(() => {
    const uklad = document.querySelector("[data-terminal=page]");
    const kolumny = getComputedStyle(uklad).gridTemplateColumns.split(" ").length;
    return { kolumny, gospodarz: document.querySelector("#terminal-gospodarz").getBoundingClientRect().height };
  });
  wynik("1366 px: terminal i samouczek stoją obok siebie", wyglad.kolumny === 2 && wyglad.gospodarz >= 320, JSON.stringify(wyglad));
  await strona.screenshot({ path: path.join(ZRZUTY, "terminal-1366.png") });
  await strona.setViewportSize({ width: 800, height: 600 });
  for (let i = 0; i < 50 && (await licznik()).terminal.rozmiar.length === 0; i += 1) await pauza(100);
  await pauza(300);
  const l = await licznik();
  const po = l.terminal.rozmiar[l.terminal.rozmiar.length - 1];
  wynik("zmiana rozmiaru okna: usługa dostaje nowe kolumny i wiersze", !!po && po.kolumny < przed.kolumny && po.wiersze > 5, JSON.stringify({ przed, po }));
  await strona.keyboard.type("stty size");
  await strona.keyboard.press("Enter");
  await czekajNaEkran(strona, new RegExp(po.wiersze + " " + po.kolumny + "\\s*\\n\\$"));
  wynik("zmiana rozmiaru okna: powłoka widzi nowy rozmiar", true);
  await strona.setViewportSize({ width: 400, height: 800 });
  await pauza(500);
  wynik("400 px: bez przewijania poziomego", await bezNadmiaru(strona));
  const telefon = await strona.evaluate(() => {
    const g = document.querySelector("#terminal-gospodarz").getBoundingClientRect();
    const przyciski = Array.from(document.querySelectorAll("[data-terminal=bar] button, [data-terminal=keys] button, [data-samouczek=list] .section-toggle")).map((b) => b.getBoundingClientRect());
    return { szerokosc: g.width, lewa: g.left, kolumny: getComputedStyle(document.querySelector("[data-terminal=page]")).gridTemplateColumns.split(" ").length, wysokosc: Math.min(...przyciski.map((b) => b.height)), wystaje: przyciski.some((b) => b.right > window.innerWidth + 1) };
  });
  wynik("400 px: terminal na całą szerokość z marginesem, samouczek pod spodem", telefon.kolumny === 1 && telefon.lewa >= 8 && telefon.szerokosc > 300 && telefon.szerokosc <= 400 && !telefon.wystaje, JSON.stringify(telefon));
  wynik("400 px: przyciski i nagłówki grup mają co najmniej 36 px wysokości", telefon.wysokosc >= 36, String(telefon.wysokosc));
  const kolumn400 = (await licznik()).terminal.rozmiar.pop();
  wynik("400 px: terminal dopasował liczbę kolumn do wąskiego okna", !!kolumn400 && kolumn400.kolumny >= 20 && kolumn400.kolumny < po.kolumny, JSON.stringify(kolumn400));
  await strona.screenshot({ path: path.join(ZRZUTY, "terminal-400.png"), fullPage: true });
  wynik("konsola: bez naruszeń polityki treści i błędów", naruszeniaCsp.length === 0 && bledy.length === 0, naruszeniaCsp.concat(bledy).join(" | "));
  await kontekst.close();
}

/* ---------- Błędy: limit, wyłączony serwer, brak pakietu, zamknięcie i nowy terminal ---------- */

async function scenariuszBledowIZamkniecia(przegladarka) {
  await ustaw({ terminal_otwarcie: "limit" });
  let otwarta = await otworz(przegladarka, { trasa: ADRES_TERMINALA });
  await otwarta.strona.locator(STAN).waitFor({ timeout: 10000 });
  await czekajNaStan(otwarta.strona, "blad");
  wynik("limit terminali: plakietka i komunikat usługi", /Nie otwarto/.test(await tekstPlakietki(otwarta.strona)) && /działają już 3 terminale/.test(await otwarta.strona.locator('[data-stan-zasobu="error"]').innerText()));
  await ustaw({ terminal_otwarcie: null });
  await otwarta.strona.locator('[data-stan-zasobu="error"] [data-akcja="retry"]').click();
  await czekajNaStan(otwarta.strona, "dziala");
  wynik("limit terminali: „Otwórz nowy terminal” otwiera terminal, gdy miejsce się zwolniło", /Połączono/.test(await tekstPlakietki(otwarta.strona)));
  await otwarta.kontekst.close();

  await ustaw({ terminal_pakiet: "brak" });
  otwarta = await otworz(przegladarka, { trasa: ADRES_TERMINALA });
  await otwarta.strona.locator("text=Terminal się nie wczytał").first().waitFor({ timeout: 10000 });
  wynik("brak pakietu: komunikat i przycisk ponowienia", await otwarta.strona.locator('[data-stan-zasobu="error"] [data-akcja="retry"]').isVisible());
  await ustaw({ terminal_pakiet: null });
  await otwarta.strona.locator('[data-stan-zasobu="error"] [data-akcja="retry"]').click();
  await czekajNaStan(otwarta.strona, "dziala");
  wynik("brak pakietu: po ponowieniu terminal działa", true);
  await otwarta.kontekst.close();

  await ustaw();
  otwarta = await wejdzDoTerminala(przegladarka);
  const { strona } = otwarta;
  await strona.keyboard.type("exit");
  await strona.keyboard.press("Enter");
  await czekajNaStan(strona, "zamkniety");
  // Plakietka zmienia się od razu, a komunikat trafia do kolejki zapisu terminala i jest przetwarzany w kolejnej klatce.
  await czekajNaEkran(strona, /Powłoka zakończyła pracę/).catch(() => undefined);
  wynik("koniec powłoki: plakietka „Zamknięty” i komunikat na ekranie terminala", /Zamknięty/.test(await tekstPlakietki(strona)) && /Powłoka zakończyła pracę/.test(await ekran(strona)));
  const wejscieZamknietego = (await licznik()).terminal.wejscie.length;
  await strona.keyboard.type("x");
  await pauza(300);
  wynik("koniec powłoki: terminal nie wysyła już znaków", (await licznik()).terminal.wejscie.length === wejscieZamknietego);
  await strona.locator('[data-akcja="next-step"]').click();
  await czekajNaStan(strona, "dziala");
  const l = await licznik();
  wynik("koniec powłoki: nowy terminal to nowe żądanie otwarcia, z pustym ekranem", l.terminal.otworz.length === 2 && !/exit/.test(await ekran(strona)));
  await zamknijTerminal(strona);
  await czekajNaStan(strona, "zamkniety");
  await czekajNaEkran(strona, /Terminal został zamknięty/);
  wynik("zamknięcie przyciskiem: usługa dostaje żądanie, ekran pokazuje komunikat", (await licznik()).terminal.zamknij.length === 1 && /Terminal został zamknięty/.test(await ekran(strona)));
  await otwarta.kontekst.close();
}

/* ---------- Zerwane połączenie, powrót do widoku, odświeżenie strony ---------- */

async function scenariuszWznowienia(przegladarka) {
  await ustaw({ terminal_wyjscie: "zerwij-raz" });
  const otwarta = await wejdzDoTerminala(przegladarka);
  const { strona, kontekst } = otwarta;
  await strona.keyboard.type("echo przed-zerwaniem");
  await strona.keyboard.press("Enter");
  await czekajNaEkran(strona, /\nprzed-zerwaniem\s*\n\$/);
  await czekajAz(async () => { const k = (await licznik()).terminal; return k.zerwania === 1 && k.wyjscie.length >= 2; }, 20000);
  await czekajNaStan(strona, "dziala", 15000);
  let l = await licznik();
  wynik("zerwanie: strumień połączył się ponownie", l.terminal.wyjscie.length === 2 && l.terminal.zerwania === 1, JSON.stringify(l.terminal));
  wynik("zerwanie: wznowienie prosi o bajty, których strona jeszcze nie ma", l.terminal.wyjscie[0].od === 0 && l.terminal.wyjscie[1].od > 0, JSON.stringify(l.terminal.wyjscie));
  await strona.keyboard.type("echo po-zerwaniu");
  await strona.keyboard.press("Enter");
  await czekajNaEkran(strona, /\npo-zerwaniu\s*\n\$/);
  const tekst = await ekran(strona);
  wynik("zerwanie: wynik nie jest powielony ani pominięty", (tekst.match(/przed-zerwaniem/g) || []).length === 2 && (tekst.match(/po-zerwaniu/g) || []).length === 2, tekst);
  wynik("zerwanie: nowe otwarcie nie było potrzebne", l.terminal.otworz.length === 1);

  await strona.locator('a[href="#/serwer/danaco-nexus"]').first().click().catch(async () => { await strona.evaluate(() => { location.hash = "#/serwer/danaco-nexus"; }); });
  await strona.waitForFunction(() => location.hash === "#/serwer/danaco-nexus");
  await strona.locator(AKCJE + ' [data-akcja="more"]').click();
  wynik("powrót do serwera: pozycja menu pokazuje otwarty terminal", /terminal \(otwarty\)/i.test(await strona.locator('a[href="' + ADRES_TERMINALA + '"]').innerText()));
  const wczesniej = (await identyfikatory()).pop();
  await strona.locator(`a[href="${ADRES_TERMINALA}"]`).click();
  await czekajNaEkran(strona, /po-zerwaniu\s*\n\$/);
  const potem = (await identyfikatory()).pop();
  l = await licznik();
  wynik("powrót do terminala: ten sam terminal, ten sam ekran, bez nowego otwarcia", potem === wczesniej && l.terminal.otworz.length === 1 && /Połączono/.test(await tekstPlakietki(strona)));
  await strona.keyboard.type("echo po-powrocie");
  await strona.keyboard.press("Enter");
  await czekajNaEkran(strona, /\npo-powrocie\s*\n\$/);
  wynik("powrót do terminala: pisanie działa od razu", true);

  const idPrzedOdswiezeniem = potem;
  await przeladujZPamieciaKarty(strona);
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await czekajNaStan(strona, "dziala");
  await czekajNaEkran(strona, /po-powrocie/);
  l = await licznik();
  const identyfikatoryPoOdswiezeniu = await identyfikatory();
  wynik("odświeżenie strony: ten sam terminal wraca z zapamiętanego identyfikatora", identyfikatoryPoOdswiezeniu.pop() === idPrzedOdswiezeniem && l.terminal.otworz.length === 1, JSON.stringify(identyfikatoryPoOdswiezeniu));
  wynik("odświeżenie strony: ekran odtworzony z bufora usługi", /przed-zerwaniem/.test(await ekran(strona)) || /po-powrocie/.test(await ekran(strona)));
  await strona.keyboard.type("echo po-odswiezeniu");
  await strona.keyboard.press("Enter");
  await czekajNaEkran(strona, /\npo-odswiezeniu\s*\n\$/);
  l = await licznik();
  wynik("odświeżenie strony: odpowiedzi terminala na zapytania z powtarzanych bajtów nie trafiają do powłoki", !wpisanoWSzczegolach(l).includes("\x1b[?") && !/\x1b/.test(wpisanoWSzczegolach(l)), JSON.stringify(wpisanoWSzczegolach(l)));
  await strona.keyboard.type("zapytanie");
  await strona.keyboard.press("Enter");
  await czekajAz(async () => wpisanoWSzczegolach(await licznik()).includes("\x1b[?"), 5000);
  wynik("żywe zapytanie terminala jest nadal obsługiwane (odpowiedź idzie do powłoki)", wpisanoWSzczegolach(await licznik()).includes("\x1b[?"));
  wynik("odświeżenie strony: wejście zaczyna od położenia znanego usłudze", l.terminal.wejscie.every((w, i, tab) => i === 0 ? w.o === 0 : w.o <= tab[i - 1].o + Buffer.byteLength(tab[i - 1].tekst)) && l.terminal.wejscie[l.terminal.wejscie.length - 1].o > 0);
  await kontekst.close();
}

/* ---------- Wejście przed rozpoczęciem strumienia ---------- */

async function scenariuszPrzedStartem(przegladarka) {
  await ustaw({ terminal_wyjscie: "opozniony" });
  const { kontekst, strona } = await otworz(przegladarka, { trasa: `#/serwer/${SERWER}` });
  await kliknijTerminal(strona);
  await strona.locator("#terminal-gospodarz .terminal-gospodarz").waitFor({ timeout: 10000 });
  await strona.waitForFunction(() => { const g = document.querySelector("#terminal-gospodarz .terminal-gospodarz"); return !!g && !!g.shadowRoot && !!g.shadowRoot.querySelector(".xterm-helper-textarea"); });
  await strona.keyboard.type("echo przed-startem");
  await strona.keyboard.press("Enter");
  await czekajNaEkran(strona, /\nprzed-startem\s*\n\$/, 15000);
  const l = await licznik();
  wynik("wejście przed startem strumienia: wysłane dopiero po zdarzeniu start i bez strat", l.terminal.wejscie.length >= 1 && l.terminal.wejscie[0].n > l.terminal.starty[0] && l.terminal.wejscie[0].o === 0 && wpisanoWSzczegolach(l) === "echo przed-startem\r", JSON.stringify(l.terminal));
  await kontekst.close();
}

/* ---------- Wylogowanie i wygaśnięcie sesji ---------- */

async function scenariuszSesji(przegladarka) {
  await ustaw();
  let otwarta = await wejdzDoTerminala(przegladarka);
  await otwarta.strona.locator("#przycisk-wyloguj").click();
  await otwarta.strona.locator("#logowanie").waitFor({ state: "visible", timeout: 8000 });
  const po = await otwarta.strona.evaluate(() => ({ pamiec: sessionStorage.getItem("danaco-diagnostic-terminale"), hosty: document.querySelectorAll(".terminal-gospodarz").length }));
  wynik("wylogowanie: pamięć karty wyczyszczona, brak elementów terminala", po.pamiec === null && po.hosty === 0, JSON.stringify(po));
  await otwarta.kontekst.close();

  await ustaw();
  otwarta = await wejdzDoTerminala(przegladarka);
  await ustaw({ sesja: "wygasla" });
  await otwarta.strona.keyboard.type("echo po-wygasnieciu");
  await otwarta.strona.waitForSelector("#logowanie", { state: "visible", timeout: 10000 });
  wynik("wygaśnięcie sesji w trakcie pisania: strona wraca do logowania", /Sesja wygasła/.test(await otwarta.strona.locator("#logowanie").innerText()));
  await otwarta.kontekst.close();
}

/* ---------- Dostępność ---------- */

async function scenariuszDostepnosci(przegladarka) {
  await ustaw();
  const axe = zrodloAxe();
  if (axe === null) {
    console.log("POMIN  dostępność terminala: brak biblioteki axe-core (ustaw AXE_CORE na ścieżkę axe.min.js)");
    return;
  }
  for (const szerokosc of [1366, 400]) {
    const { kontekst, strona } = await wejdzDoTerminala(przegladarka, { szerokosc, wysokosc: szerokosc === 400 ? 800 : 900 });
    await czekajNaEkran(strona, /\$/);
    await strona.waitForFunction(() => !/wejscie-/.test(document.querySelector("#widok").className));
    await pauza(600);
    await strona.evaluate(axe);
    const naruszenia = await strona.evaluate(async () => (await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")));
    wynik(`terminal ${szerokosc} px: dostępność (axe-core)`, naruszenia.length === 0, naruszenia.join("; "));
    await kontekst.close();
  }
}

async function czekajNaSerwerProbny() {
  for (let i = 0; i < 100; i += 1) {
    try { await fetch(STUB + "/api/zdrowie"); return; } catch (_) { await pauza(100); }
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
    const wszystkie = { scenariuszPaneluStron, scenariuszPracy, scenariuszSamouczka, scenariuszSchowka, scenariuszCtrlCPrzyZapchaniu, scenariuszRozmiaru, scenariuszBledowIZamkniecia, scenariuszWznowienia, scenariuszPrzedStartem, scenariuszSesji, scenariuszDostepnosci };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if (wybrane && !wybrane.includes(nazwa)) continue;
      const stanBazowy = JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8"));
      await stub("/_stan", stanBazowy);
      const poczatek = performance.now();
      try {
        await scenariusz(przegladarka);
      } catch (blad) {
        wynik(nazwa + ": scenariusz przerwany wyjątkiem", false, String(blad.message).split("\n")[0]);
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
