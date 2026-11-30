// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze obszarów serwera na wspólnych klockach (etap C3b): Alarmy, Konta, Zapora, Uwierzytelnienia, Dostęp, Dzienniki, Kosz, Kopie i Naprawy w prawdziwej przeglądarce
// Scenariusze obszarów serwera przeniesionych na wspólne klocki widoków: Alarmy, Konta, Zapora, Uwierzytelnienia, Dostęp, Dzienniki, Kosz, Kopie i Naprawy w prawdziwej przeglądarce
// na serwerze próbnym API. Selektory po atrybutach `data-*` klocków (`data-table`, `data-row`, `data-filter-list`, `data-filter`, `data-detail-panel`, `data-akcja`).
// Uruchomienie: node areas-blocks.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const SERWER = "danaco-nexus";
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const SCENARIUSZ_POCZATKOWY = {
  przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", alarmyHistoria: "ok", odwiedziny: "ok", zapora: "ok", fail2ban: "ok", docker: "ok", dostep: "roznice",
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
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "areas-blocks-" + nazwa + ".png"), fullPage: true });
}
function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}
async function naruszeniaAxe(strona, axe) {
  await strona.evaluate(() => window.scrollTo(0, 0));
  await strona.mouse.move(4, 300);
  await pauza(400);
  await strona.evaluate(axe);
  return strona.evaluate(async (znaczniki) => (await window.axe.run({ include: ["#widok"] }, { runOnly: { type: "tag", values: znaczniki } }))
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ") + " (" + String(n.failureSummary).replace(/\s+/g, " ").slice(0, 160) + ")").join(", ")), ZNACZNIKI_AXE);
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
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
const widok = (strona) => strona.locator("#widok");
const tabela = (strona, klucz) => strona.locator(`#widok [data-table="${klucz}"]`);
const wiersze = (strona, klucz) => tabela(strona, klucz).locator("tbody tr[data-row]");

const TRASY = [
  ["alarmy", `#/serwer/${SERWER}/alerts`, ["", "?karta=historia", "?serwer=wszystkie", "?rodzaj=brak"]],
  ["konta", `#/serwer/${SERWER}/accounts`, ["", "?karta=grupy", "?karta=haslo", "?karta=nowe"]],
  ["zapora", `#/serwer/${SERWER}/firewall`, ["", "?karta=blokady", "?karta=docker", "?karta=nowa"]],
  ["uwierzytelnienia", `#/serwer/${SERWER}/credentials`, ["", "?karta=modelu"]],
  ["dostep", `#/serwer/${SERWER}/access`, ["", "?karta=klucze", "?karta=ssh", "?karta=tunel", "?karta=nowy"]],
  ["dzienniki", `#/serwer/${SERWER}/logs`, [""]],
  ["kosz", `#/serwer/${SERWER}/trash`, [""]],
  ["kopie", `#/serwer/${SERWER}/backups`, [""]],
  ["naprawy", `#/serwer/${SERWER}/naprawy`, ["", "?serwer=wszystkie"]],
];

/* Przegląd: każdy obszar i karta otwiera się bez błędów skryptu, ma tabelę albo formularz, mieści się w ekranie i przechodzi axe-core. */
async function scenariuszPrzegladu(przegladarka) {
  const axe = zrodloAxe();
  for (const szerokosc of [1366, 400]) {
    for (const [nazwa, trasa, karty] of TRASY) {
      const { kontekst, strona, bledy } = await otworz(przegladarka, trasa, { szerokosc });
      for (const karta of karty) {
        await przejdz(strona, trasa + karta);
        await pauza(1500);
        const tablic = await strona.locator("#widok [data-table]").count();
        const formularzy = await strona.locator("#widok form, #widok .management-form, #widok .fact-list").count();
        const tekst = (await widok(strona).innerText()).replace(/\s+/g, " ");
        const etykieta = `${nazwa}${karta} ${szerokosc} px`;
        wynik(`${etykieta}: widok ma tabelę albo formularz i nie jest pusty`, tablic + formularzy > 0 && tekst.length > 80, `tabel ${tablic}, formularzy ${formularzy}, ${tekst.slice(0, 120)}`);
        wynik(`${etykieta}: bez przewijania w poziomie`, await bezNadmiaru(strona));
        await zrzut(strona, `${nazwa}${karta.replace(/[^a-z]+/g, "-")}-${szerokosc}`);
        if (axe) {
          const naruszenia = await naruszeniaAxe(strona, axe);
          wynik(`${etykieta}: dostępność (axe-core)`, naruszenia.length === 0, naruszenia.join("; "));
        }
      }
      wynik(`${nazwa} ${szerokosc} px: brak błędów skryptu`, bledy.length === 0, bledy.join(" | "));
      await kontekst.close();
    }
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
    const wszystkie = { scenariuszPrzegladu };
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
