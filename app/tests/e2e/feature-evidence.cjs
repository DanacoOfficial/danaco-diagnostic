// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Dowód działania trzech funkcji panelu (Centrum zleceń agentów, Wydania, Koszty i limity) kontem próbnym (rola „dowody”, decyzja 28):
// Dowód działania trzech funkcji panelu (Centrum zleceń agentów, Wydania, Koszty i limity) kontem próbnym (rola „dowody”):
// zrzuty Playwright w trzech układach (komputer jasny, komputer ciemny, telefon), audyt axe-core (WCAG 2.2 A/AA), odczyty API tych funkcji
// (kod, klucze, liczby — bez treści z sekretami) i okno skutków akcji bez wykonania. Wynik zbiorczy: <zrzuty>/dowody-<etykieta>.json.
// Użycie: node feature-evidence.cjs <katalog-roboczy-usługi z plikiem konto-probne> <port> <katalog-na-zrzuty>
// Zmienne: DANACO_DOWODY_ETYKIETA (serwer w nazwach plików), DANACO_DOWODY_ADRES (adres usługi próbnej, gdy dostępna przez tunel).
// Z run.sh: DANACO_E2E_SCENARIUSZ=<ten plik> tests/e2e/run.sh <katalog-na-zrzuty>.
// Podpis: Danaco Agent.
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
// Selektory elementów bez atrybutu data-* (zgłoszone właścicielom komponentów); w stronie ten sam obiekt jest dostępny jako BEZ_DATA.
const { BEZ_DATA, wstrzyknijBezData } = require("../browser/selectors-without-data-attributes.cjs");

const [, , katalog, port, zrzuty] = process.argv;
const ADRES = process.env.DANACO_DOWODY_ADRES || `http://127.0.0.1:${port}`;
const ETYKIETA = process.env.DANACO_DOWODY_ETYKIETA || "nexus";
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const WIDOKI = [
  { adres: "#/zlecenia", h1: "Centrum zleceń", nazwa: "zlecenia" },
  { adres: "#/wydania", h1: "Wydania", nazwa: "wydania" },
  { adres: "#/koszty", h1: "Koszty i limity", nazwa: "koszty-konta" },
  { adres: "#/koszty/zuzycie", h1: "Koszty i limity", nazwa: "koszty-zuzycie" },
  { adres: "#/koszty/limity", h1: "Koszty i limity", nazwa: "koszty-limity" },
];
const UKLADY = [
  { nazwa: "komputer-jasny", viewport: { width: 1440, height: 900 }, colorScheme: "light" },
  { nazwa: "komputer-ciemny", viewport: { width: 1440, height: 900 }, colorScheme: "dark" },
  { nazwa: "telefon", viewport: { width: 390, height: 844 }, colorScheme: "light" },
];
const ODCZYTY = [
  ["zlecenia-lista", "/api/orders/list"],
  ["zlecenia-decyzje", "/api/orders/decisions"],
  ["wydania-stan", "/api/releases/state"],
  ["koszty-konta", "/api/costs/accounts"],
  ["koszty-zuzycie", "/api/costs/usage?group=session"],
  ["koszty-limity", "/api/costs/limits"],
];
const raport = { serwer: ETYKIETA, adres_testu: "usługa próbna (kod wersji zainstalowanej)", sprawdzenia: [], axe: [], odczyty: [], okna_skutkow: [], zrzuty: [] };
let nieudane = 0;
function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + ETYKIETA + ": " + nazwa + (szczegoly ? " — " + szczegoly : ""));
  raport.sprawdzenia.push({ nazwa, ok, szczegoly: szczegoly || "" });
  if (!ok) nieudane += 1;
}
function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}
const ksztalt = (v) => (Array.isArray(v) ? `lista(${v.length})` : v && typeof v === "object" ? "obiekt{" + Object.keys(v).slice(0, 12).join(",") + "}" : typeof v);

(async () => {
  const plik = path.join(katalog, "konto-probne");
  if (!fs.existsSync(plik)) { wynik("konto próbne: klucz usługi próbnej", false, "brak pliku konto-probne"); process.exit(1); }
  const klucz = fs.readFileSync(plik, "utf8").trim();
  const axe = zrodloAxe();
  wynik("biblioteka axe-core dostępna", !!axe);
  const przegladarka = await chromium.launch();
  try {
    for (const uklad of UKLADY) {
      const kontekst = await przegladarka.newContext({ viewport: uklad.viewport, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: uklad.colorScheme });
      await wstrzyknijBezData(kontekst);
      await kontekst.addInitScript((k) => { sessionStorage.setItem("danaco-diagnostic-sesja", k); }, klucz);
      const strona = await kontekst.newPage();
      const bledy = [];
      strona.on("pageerror", (b) => bledy.push(b.message));
      await strona.goto(ADRES + "/");
      await strona.waitForFunction(() => /Bieżący/.test(document.querySelector("#stan-polaczenia")?.textContent || ""), null, { timeout: 90000 });
      for (const w of WIDOKI) {
        await strona.evaluate((a) => { location.hash = a; }, w.adres);
        await strona.waitForFunction((t) => (document.querySelector("#widok h1")?.textContent || "").trim() === t, w.h1, { timeout: 90000 });
        await strona.waitForFunction(() => !document.querySelector("#widok " + BEZ_DATA.loading), null, { timeout: 90000 });
        await strona.mouse.move(2, 2);
        await strona.waitForTimeout(400);
        const krytyczne = await strona.locator("#widok " + BEZ_DATA.komunikatKrytyczne).allInnerTexts();
        const tekst = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
        wynik(`${w.nazwa} / ${uklad.nazwa}: widok bez komunikatu krytycznego`, krytyczne.length === 0, (krytyczne.join(" | ") || tekst).slice(0, 140));
        const nazwaPliku = `${ETYKIETA}-${w.nazwa}-${uklad.nazwa}.png`;
        await strona.screenshot({ path: path.join(zrzuty, nazwaPliku), fullPage: true });
        raport.zrzuty.push(nazwaPliku);
        if (axe) {
          await strona.evaluate(axe);
          const naruszenia = await strona.evaluate(async (znaczniki) => (await window.axe.run(document, { runOnly: { type: "tag", values: znaczniki } }))
            .violations.map((v) => v.id + " [" + v.impact + "] " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")), ZNACZNIKI_AXE);
          raport.axe.push({ widok: w.nazwa, uklad: uklad.nazwa, naruszenia });
          wynik(`${w.nazwa} / ${uklad.nazwa}: axe-core WCAG 2.2 A/AA bez naruszeń`, naruszenia.length === 0, naruszenia.join(" ; "));
        }
        const przepelnienie = await strona.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        if (uklad.nazwa === "telefon") wynik(`${w.nazwa} / telefon: brak przepełnienia poziomego`, przepelnienie <= 1, "różnica " + przepelnienie + " px");
      }
      wynik(`błędy skryptów strony (${uklad.nazwa})`, bledy.length === 0, bledy.slice(0, 2).join(" | "));
      if (uklad.nazwa === "komputer-jasny") {
        // Odczyty API trzech funkcji kontem próbnym: kod, kształt (bez treści) i liczby.
        for (const [nazwa, sciezka] of ODCZYTY) {
          const o = await strona.evaluate(async ([s, k]) => {
            const r = await fetch(s, { headers: { Authorization: "Bearer " + k } });
            let cialo = null; try { cialo = await r.json(); } catch (_) { /* brak JSON */ }
            return { kod: r.status, cialo };
          }, [sciezka, klucz]);
          const k = ksztalt(o.cialo);
          raport.odczyty.push({ nazwa, sciezka, kod: o.kod, ksztalt: k });
          wynik(`odczyt API ${sciezka}: 200`, o.kod === 200, `kod ${o.kod}, ${k}`);
        }
        // Okno skutków akcji (bez wykonania): przyciski sterujące widokiem otwierają okno potwierdzenia, a rola „dowody” nie wykonuje akcji.
        await strona.evaluate(() => { location.hash = "#/zlecenia"; });
        await strona.waitForFunction(() => !document.querySelector("#widok " + BEZ_DATA.loading), null, { timeout: 60000 });
        const przyciski = await strona.locator("#widok button").allInnerTexts();
        raport.okna_skutkow.push({ widok: "zlecenia", przyciski: przyciski.map((t) => t.trim()).filter(Boolean).slice(0, 20) });
        const stop = strona.locator("#widok button", { hasText: "Zatrzymaj wszystko" }).first();
        const nieaktywny = (await stop.count()) ? await stop.getAttribute("aria-disabled") : null;
        if (nieaktywny === "true") {
          // Rola „dowody” albo serwer bez prawa zapisu: wyłącznik awaryjny jest widoczny i opisany, ale nieaktywny (okno skutków otwiera się tylko na serwerze naprawczym z rolą wykonującą).
          wynik("Centrum zleceń: „Zatrzymaj wszystko” widoczny i nieaktywny przy braku prawa do akcji", true, (await stop.getAttribute("data-opis")) || "");
        } else if (await stop.count()) {
          await stop.click();
          const okno = await strona.locator("dialog[open], [role=dialog]").first().waitFor({ timeout: 15000 }).then(() => true, () => false);
          const tekstOkna = okno ? (await strona.locator("dialog[open], [role=dialog]").first().innerText()).replace(/\s+/g, " ").slice(0, 300) : "";
          wynik("Centrum zleceń: „Zatrzymaj wszystko” otwiera okno skutków", okno, tekstOkna);
          await strona.screenshot({ path: path.join(zrzuty, `${ETYKIETA}-zlecenia-okno-skutkow.png`) });
          raport.zrzuty.push(`${ETYKIETA}-zlecenia-okno-skutkow.png`);
          await strona.keyboard.press("Escape");
        } else {
          wynik("Centrum zleceń: przycisk „Zatrzymaj wszystko” widoczny", false, "brak przycisku; przyciski: " + przyciski.join(" | ").slice(0, 200));
        }
        await strona.evaluate(() => { location.hash = "#/wydania"; });
        await strona.waitForFunction(() => !document.querySelector("#widok " + BEZ_DATA.loading), null, { timeout: 60000 });
        raport.okna_skutkow.push({ widok: "wydania", przyciski: (await strona.locator("#widok button").allInnerTexts()).map((t) => t.trim()).filter(Boolean).slice(0, 20) });
      }
      await kontekst.close();
    }
  } finally {
    await przegladarka.close();
  }
  fs.writeFileSync(path.join(zrzuty, `dowody-${ETYKIETA}.json`), JSON.stringify(raport, null, 1));
  console.log(nieudane === 0 ? `WSZYSTKO OK (${raport.sprawdzenia.length} sprawdzeń)` : `BŁĘDY: ${nieudane} z ${raport.sprawdzenia.length}`);
  process.exit(nieudane === 0 ? 0 : 1);
})().catch((b) => { console.log("BŁĄD scenariusz: " + (b && b.message)); process.exit(1); });
