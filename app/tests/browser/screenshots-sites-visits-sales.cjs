// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Zrzuty widoków etapu C6 (Strony i usługi, Witryny Caddy, Odwiedziny, Platformy, Usługi firmy, Sprzedaż, Analityka) przy 1366 i 400 px na serwerze próbnym API.
// Zrzuty widoków stron, witryn, odwiedzin i sprzedaży (Strony i usługi, Witryny Caddy, Odwiedziny, Platformy, Usługi firmy, Sprzedaż, Analityka) przy 1366 i 400 px na serwerze próbnym API.
// Uruchamia je skrypt z katalogu app (po jego `przygotuj_katalog_scenariuszy`, jak test_page_shell_browser). Zmienne: DANACO_ZRZUTY (katalog wyjścia), DANACO_WIDOKI (nazwy po przecinku),
// DANACO_SZEROKOSCI (np. 1366,400), DANACO_AXE=1 (axe-core po każdym widoku), DANACO_ADRESY (nazwa=adres;…).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { pomoce } = require("./config-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, ustaw, pauza, otworz, zrzut, dostepnosc } = P;
const S = "danaco-nexus";
const id = encodeURIComponent;

const WIDOKI = {
  "strony": "#/strony",
  "strony-wiersz": "#/strony?row=" + id("https:danaco-lex.pl"),
  "strony-panel": "#/strony?panel=" + id("https:e-kancelaria.app"),
  "strony-filtr": "#/strony?f=stan.krytyczne,stan.uwaga",
  "strona-cel": "#/strony/" + id("https:e-kancelaria.app"),
  "strona-cel-poczta": "#/strony/" + id("poczta:mail.danaco-nexus.pl:587"),
  "odwiedziny": "#/odwiedziny",
  "odwiedziny-host": "#/odwiedziny?row=danaco-nexus.pl",
  "odwiedziny-grupy": "#/odwiedziny?sekcje=zrodla,odwiedzajacy,bledy,roboty",
  "odwiedziny-filtr": "#/odwiedziny?f=kategoria.testowe",
  "wizyty": "#/odwiedziny/wizyty",
  "wizyty-panel": "#/odwiedziny/wizyty?panel=" + id("danaco-nexus:1"),
  "wizyty-wiersz": "#/odwiedziny/wizyty?row=" + id("danaco-nexus:1"),
  "wizyta": "#/odwiedziny/wizyty/" + id("danaco-nexus:1"),
  "google": "#/odwiedziny/google",
  "platformy": "#/platformy",
  "platformy-wiersz": "#/platformy?row=lex",
  "platformy-panel": "#/platformy?panel=lex",
  "platforma": "#/platformy/lex",
  "platforma-dostepnosc": "#/platformy/lex?karta=dostepnosc",
  "platforma-skladniki": "#/platformy/lex?karta=skladniki",
  "uslugi-firmy": "#/uslugi-firmy",
  "uslugi-firmy-wiersz": "#/uslugi-firmy?row=" + id("worker-e-kancelaria"),
  "sprzedaz": "#/sprzedaz",
  "sprzedaz-transakcje": "#/sprzedaz/transakcje",
  "sprzedaz-wiersz": "#/sprzedaz/transakcje?okres=wszystko&row=" + id("ch_dzis_nexus"),
  "sprzedaz-filtr": "#/sprzedaz/transakcje?status=nieudana",
  "sprzedaz-subskrypcje": "#/sprzedaz/subskrypcje",
  "sprzedaz-zrodla": "#/sprzedaz/zrodla",
  "analityka": "#/analityka",
  "witryny-caddy": `#/serwer/${S}/witryny`,
  "witryny-caddy-wiersz": `#/serwer/${S}/witryny?row=app.example.pl_www.example.pl`,
};
for (const [nazwa, adres] of (process.env.DANACO_ADRESY || "").split(";").filter(Boolean).map((x) => x.split("="))) WIDOKI[nazwa] = adres;

async function przejdz(strona, adres) {
  await strona.evaluate((a) => { location.hash = a; }, adres);
  await strona.waitForFunction((a) => location.hash === a && !document.querySelector("#widok").className.includes("wejscie-"), adres, { timeout: 8000 });
  await pauza(250);
}

async function zrzuty(przegladarka) {
  const wybrane = process.env.DANACO_WIDOKI ? process.env.DANACO_WIDOKI.split(",") : Object.keys(WIDOKI);
  const szerokosci = (process.env.DANACO_SZEROKOSCI || "1366,400").split(",").map(Number);
  await ustaw({ sales: "ok" });
  for (const szerokosc of szerokosci) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, "#/", { szerokosc, wysokosc: szerokosc > 500 ? 900 : 800 });
    for (const nazwa of wybrane) {
      if (!WIDOKI[nazwa]) continue;
      await przejdz(strona, WIDOKI[nazwa]);
      await strona.waitForFunction(() => !document.querySelector("#widok [data-stan-zasobu='loading']"), null, { timeout: 15000 }).catch(() => null);
      await pauza(600);
      await strona.mouse.move(1, 1);
      await zrzut(strona, `${nazwa}--${szerokosc}`);
      // Tabele mieszczą się w oknie: bez przewijania poziomego strony i bez tabel szerszych od swojego pojemnika.
      const nadmiar = await strona.evaluate(() => {
        const okno = document.documentElement.clientWidth;
        const tabele = Array.from(document.querySelectorAll("#widok table")).filter((t) => t.offsetParent !== null)
          .filter((t) => t.getBoundingClientRect().right > okno + 1 || t.scrollWidth > (t.parentElement || t).clientWidth + 1).map((t) => (t.getAttribute("aria-label") || "tabela"));
        return { strona: document.documentElement.scrollWidth - okno, tabele };
      });
      wynik(`zrzuty ${szerokosc}: ${nazwa} bez przewijania poziomego i wystających tabel`, nadmiar.strona <= 0 && nadmiar.tabele.length === 0, JSON.stringify(nadmiar));
      if (process.env.DANACO_AXE === "1") await dostepnosc(strona, `${nazwa} ${szerokosc}`);
    }
    wynik(`zrzuty ${szerokosc}: brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy.slice(0, 4)));
    await kontekst.close();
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
  try {
    await P.czekajNaSerwerProbny();
    await P.stub("/_stan", JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8")));
    await zrzuty(przegladarka);
  } finally {
    serwerProbny.kill();
    await przegladarka.close();
  }
  process.exitCode = P.nieudane() === 0 ? 0 : 1;
})();
