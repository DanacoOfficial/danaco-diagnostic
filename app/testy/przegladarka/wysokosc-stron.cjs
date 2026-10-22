// Wysokość stron: każda trasa z rejestru tras (`szablon/wspolne/route-registry.js`) w stanie domyślnym (domyślna karta, bez filtrów i panelu) przy 1366 px nie ma być wyższa niż
// LIMIT_PX (długa strona chowa akcje i utrudnia przegląd); Odwiedziny (przegląd) mają limit ostrzejszy. Dane pochodzą z serwera próbnego API (`stub-api.cjs`), z tymi samymi
// zestawami co w pozostałych testach przeglądarkowych. Uruchomienie: node wysokosc-stron.cjs <katalog> <port> [<fd-gniazda>]; wiersze `WYSOKOSC <adres> <px>` podają wszystkie pomiary.
//
// Listy w tym pliku (jawne, z uzasadnieniem):
// - LIMITY_TRAS: trasy z limitem ostrzejszym niż LIMIT_PX;
// - WYJATKI: trasy, które z przyczyny treści mogą być wyższe (stały limit i powód);
// - ZGLOSZONE: przekroczenia zgłoszone właścicielowi komponentu (część etapu D); nie psują przebiegu, a gdy trasa mieści się już w limicie, test żąda usunięcia wpisu.
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./kolejka.cjs");
const { wstrzyknijBezData } = require("./selektory-bez-data.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const KOD_BRAK_PRZEGLADARKI = 3;
const SZEROKOSC = 1366;
const LIMIT_PX = 3500;
const LIMITY_TRAS = {
  "#/odwiedziny": { limit: 2500, powod: "przegląd odwiedzin ma liczby, wykres i zestawienia w kilku sekcjach; Odwiedziny miały 6980 px, cel to dwa ekrany z zapasem" },
};
const WYJATKI = {};
// Pomiar na integration/wave-2 (40b3b9bf), 1366 px, dane próbne serwera API; wpis znika, gdy część poprawi trasę (test sam o to prosi).
const ZGLOSZONE = {
  "#/pomoc": { czesc: "D-3", zmierzono: 8725, powod: "wszystkie rozdziały na jednej stronie; rozdziały jako karty albo wyjątek z uzasadnieniem" },
  "#/serwer/danaco-nexus/dzienniki": { czesc: "D-4", zmierzono: 8118, powod: "lista wpisów dziennika bez ograniczenia na start; porcja „Pokaż kolejne” albo przewijana lista" },
  "#/odwiedziny": { czesc: "D-3", zmierzono: 6980, powod: "przegląd ma liczby, wykres, zestawienia witryn, źródeł i stron jedno pod drugim; cel 2500 px" },
  "#/serwer/danaco-nexus/logowania": { czesc: "D-4", zmierzono: 5832, powod: "Historia logowań: wszystkie sekcje i długa lista zdarzeń bez porcji" },
};
const SZABLON_REJESTRU = path.join(__dirname, "..", "..", "szablon", "wspolne", "route-registry.js");
let TRASY = [];
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));

/* Adresy próbne wszystkich tras w stanie domyślnym: trasa bez kart albo jej domyślna karta (karty w zapytaniu `?karta=` mają jeden adres). */
async function wczytajTrasy() {
  const rejestr = await import(require("url").pathToFileURL(SZABLON_REJESTRU).href);
  const adresy = rejestr.exampleAddresses({ server: "danaco-nexus" })
    .filter((a) => a.tab === null || a.tab === rejestr.routes[a.route].defaultTab)
    .map((a) => a.address);
  TRASY = [...new Set(adresy)];
}

async function pomiar(przegladarka, trasy) {
  const kontekst = await przegladarka.newContext({ viewport: { width: SZEROKOSC, height: 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light" });
  await wstrzyknijBezData(kontekst);
  await kontekst.addInitScript(() => { try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ } });
  const strona = await kontekst.newPage();
  const bledy = [];
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  await strona.goto("file://" + path.join(katalog, "zywa.html") + "#/");
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  for (const trasa of trasy) {
    await strona.evaluate((t) => { location.hash = t; }, trasa);
    await strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 }).catch(() => {});
    // Widoki z pakietów i odczytów na żądanie dorysowują się po odpowiedzi: czekanie, aż znikną wskaźniki ładowania.
    await strona.waitForFunction(() => !document.querySelector("#widok " + BEZ_DATA.ladowanie) && !document.querySelector('#widok [data-stan-zasobu="loading"]'), null, { timeout: 8000 }).catch(() => {});
    await strona.mouse.move(2, 2);
    await pauza(500);
    const wysokosc = await strona.evaluate(() => Math.ceil(Math.max(document.documentElement.scrollHeight, document.body.scrollHeight)));
    console.log(`WYSOKOSC ${trasa} ${wysokosc}`);
    const ograniczenie = LIMITY_TRAS[trasa] || WYJATKI[trasa] || null;
    const limit = ograniczenie ? ograniczenie.limit : LIMIT_PX;
    if (wysokosc <= limit) {
      if (ZGLOSZONE[trasa]) wynik(`wysokość ${trasa}: ${wysokosc} px mieści się w limicie ${limit} px, a trasa jest na liście ZGLOSZONE (część ${ZGLOSZONE[trasa].czesc})`, false, "usuń wpis z ZGLOSZONE w wysokosc-stron.cjs");
      else wynik(`wysokość ${trasa}: ${wysokosc} px (limit ${limit} px)`, true);
    } else if (ZGLOSZONE[trasa]) {
      console.log(`ZGLOSZONE wysokość ${trasa}: ${wysokosc} px ponad limit ${limit} px — zgłoszono do części ${ZGLOSZONE[trasa].czesc} (${ZGLOSZONE[trasa].powod})`);
    } else {
      wynik(`wysokość ${trasa}: ${wysokosc} px ponad limit ${limit} px`, false, ograniczenie ? ograniczenie.powod : "strona wyższa niż 3500 px; skróć widok (zwiń sekcje, porcje „Pokaż kolejne”) albo dopisz trasę do WYJATKI z uzasadnieniem");
    }
  }
  wynik(`wysokość: brak błędów skryptu (${trasy.length} tras)`, bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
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
  const nasluch = gniazdo === undefined ? port : "fd:3";
  const wejscia = gniazdo === undefined ? "inherit" : ["inherit", "inherit", "inherit", Number(gniazdo)];
  const serwerProbny = spawn("node", [path.join(__dirname, "stub-api.cjs"), nasluch, path.join(katalog, "stan.json")], { stdio: wejscia });
  try {
    await czekajNaSerwerProbny();
    // Trasy dzielą się na trzy części, żeby przebieg można było rozłożyć na procesy (kolejka scenariuszy `DANACO_KOLEJKA`).
    const czesci = [0, 1, 2].map((numer) => TRASY.filter((_, i) => i % 3 === numer));
    const wszystkie = Object.fromEntries(czesci.map((trasy, numer) => ["czesc" + (numer + 1), (p) => pomiar(p, trasy)]));
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if (!przejmij(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, zadania: "ok", kosz: null, edytor: null, odwiedziny: "ok", google: "ok", poczta: null, porzadek: "ok", zarzadzanie: "ok", zapora: "ok", sesja: "ok", asystent: "ok" });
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
