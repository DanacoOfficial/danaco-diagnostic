// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Audyt dostępności axe-core (WCAG 2.0–2.2 A/AA i dobre praktyki) wszystkich widoków panelu na serwerze próbnym API: obszary obu serwerów, strony szczegółów,
// widoki z pakietów na żądanie (Wydania, Zlecenia, Koszty, Konta modelu, Danaco Config, Odwiedziny), Poczta, Pliki, Pomoc i Profil; jasny i ciemny motyw,
// szerokość komputera i telefonu. Każde naruszenie to błąd z trasą, regułą i elementem. Uruchomienie: node route-accessibility.cjs <katalog> <port> [<fd-gniazda>].
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const KOD_BRAK_PRZEGLADARKI = 3;
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
// Lista tras pochodzi z rejestru tras strony (`template/common/route-registry.js`): każda trasa i każda karta ma adres próbny; dochodzą strona drugiego serwera,
// jego obszary z pakietu „obszary”, rozdział Pomocy i adres, którego nie ma. Rejestr wczytuje się dynamicznie (moduł ES), więc lista powstaje przed pierwszym audytem.
const SZABLON_REJESTRU = path.join(__dirname, "..", "..", "template", "common", "route-registry.js");
let TRASY = [];
async function wczytajTrasy() {
  const rejestr = await import(require("url").pathToFileURL(SZABLON_REJESTRU).href);
  const adresy = rejestr.exampleAddresses({ server: "danaco-nexus" }).map((a) => a.address);
  const drugiSerwer = ["", ...["polaczenia", "automatyzacje", "uwierzytelnienia"].map((o) => "/" + o)].map((o) => "#/serwer/danaco-server" + o);
  TRASY = [...new Set([...adresy, ...drugiSerwer, "#/pomoc/slowniczek", "#/nie/ma/takiej"])];
  return rejestr;
}
const TRASY_TELEFONU = ["#/", "#/serwer/danaco-nexus", "#/serwer/danaco-nexus/polaczenia", "#/serwer/danaco-nexus/automatyzacje", "#/serwer/danaco-nexus/uwierzytelnienia",
  "#/serwer/danaco-nexus/sesje", "#/serwer/danaco-nexus/centrum-napraw", "#/wydania", "#/danaco-config"];
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));

function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}

async function audyt(przegladarka, axe, trasy, szerokosc, schemat) {
  const kontekst = await przegladarka.newContext({ viewport: { width: szerokosc, height: szerokosc < 600 ? 800 : 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: schemat });
  await kontekst.addInitScript(() => { try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ } });
  const strona = await kontekst.newPage();
  await strona.goto("file://" + path.join(katalog, "zywa.html") + "#/");
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  const zle = [];
  for (const trasa of trasy) {
    await strona.evaluate((t) => { location.hash = t; }, trasa);
    await strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 }).catch(() => {});
    // Widoki z pakietów i odczytów na żądanie dorysowują się po odpowiedzi: krótka chwila, aż znikną komunikaty ładowania.
    await strona.waitForFunction(() => !document.querySelector("#widok .loading"), null, { timeout: 6000 }).catch(() => {});
    await strona.mouse.move(2, 2);
    await pauza(250);
    await strona.evaluate(axe);
    const naruszenia = await strona.evaluate(async (znaczniki) => (await window.axe.run(document, { runOnly: { type: "tag", values: znaczniki } }))
      .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")), ZNACZNIKI_AXE);
    if (naruszenia.length) zle.push(trasa + ": " + naruszenia.join("; "));
  }
  wynik(`axe ${szerokosc} px ${schemat}: ${trasy.length} tras bez naruszeń`, zle.length === 0, zle.join(" | "));
  await kontekst.close();
}

async function czekajNaSerwerProbny() {
  for (let i = 0; i < 100; i += 1) {
    try { await licznik(); return; } catch (_) { await pauza(100); }
  }
  throw new Error("serwer próbny nie odpowiada");
}

(async () => {
  await wczytajTrasy();
  let przegladarka;
  try {
    przegladarka = await chromium.launch();
  } catch (blad) {
    console.log("POMIN  brak przeglądarki Chromium dla Playwright: " + String(blad.message).split("\n")[0]);
    process.exitCode = KOD_BRAK_PRZEGLADARKI;
    return;
  }
  const axe = zrodloAxe();
  if (!axe) { console.log("POMIN  brak biblioteki axe-core"); await przegladarka.close(); return; }
  const nasluch = gniazdo === undefined ? port : "fd:3";
  const wejscia = gniazdo === undefined ? "inherit" : ["inherit", "inherit", "inherit", Number(gniazdo)];
  const serwerProbny = spawn("node", [path.join(__dirname, "stub-api.cjs"), nasluch, path.join(katalog, "stan.json")], { stdio: wejscia });
  try {
    await czekajNaSerwerProbny();
    const wszystkie = {
      komputerJasny: (p) => audyt(p, axe, TRASY, 1366, "light"), komputerCiemny: (p) => audyt(p, axe, TRASY, 1366, "dark"),
      telefonJasny: (p) => audyt(p, axe, TRASY_TELEFONU, 390, "light"), telefonCiemny: (p) => audyt(p, axe, TRASY_TELEFONU, 390, "dark"),
    };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if (!przejmij(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok" });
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
