// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Zrzuty ekranu widoków i stanów programu na serwerze próbnym API w stałych warunkach: wzorzec wyglądu do porównania piksel po pikselu.
// Uruchomienie (przez `python3 -m tests.screenshots zrob`): node screenshots.cjs <katalog-roboczy> <port> <numer>/<liczba> [<fd-gniazda>].
// Katalog roboczy zawiera zywa.html, offline.html, stan.json, widoki.json; wyniki trafiają do DANACO_ZRZUTY_WYJSCIE.
// Zmienne: DANACO_CZAS_STALY (chwila widziana przez stronę i serwer próbny), DANACO_ZRZUTY_FILTR (fragmenty identyfikatorów widoków po przecinku),
// DANACO_ZRZUTY_WARIANTY (nazwy wariantów po przecinku). Kod wyjścia: 0 zrobione, 1 błąd widoku, 3 brak przeglądarki.
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { STANY, AKCJE, DOMYSLNY_SCENARIUSZ } = require("./screenshots-states.cjs");

const [, , katalog, port, podzial, gniazdo] = process.argv;
const [numerPodzialu, liczbaPodzialow] = podzial.split("/").map(Number);
const STUB = `http://127.0.0.1:${port}`;
const WYJSCIE = process.env.DANACO_ZRZUTY_WYJSCIE;
const CZAS_STALY = process.env.DANACO_CZAS_STALY;
const KOD_BRAK_PRZEGLADARKI = 3;
const PROBY_USTALENIA = 4;
const MAKSYMALNA_WYSOKOSC = 16000;
const LIMIT_POWIEKSZEN_OKNA = 6;
const LIMIT_USPOKOJENIA_MS = 8000;
const WARIANTY = {
  "jasny-komputer": { viewport: { width: 1440, height: 900 }, colorScheme: "light" },
  "ciemny-komputer": { viewport: { width: 1440, height: 900 }, colorScheme: "dark" },
  telefon: { viewport: { width: 390, height: 844 }, colorScheme: "light", isMobile: true, hasTouch: true },
};
// Jeden wątek rastrowania i brak rastrowania częściowego: przy kilku wątkach brzeg półprzezroczystych zaokrągleń pod nagłówkiem z rozmyciem tła
// wychodził o 1 na kanale inaczej w kolejnych przebiegach (ok. 1/3 zrzutów).
const ARGUMENTY_PRZEGLADARKI = ["--num-raster-threads=1", "--disable-partial-raster", "--force-color-profile=srgb", "--font-render-hinting=none", "--disable-lcd-text", "--disable-gpu", "--hide-scrollbars"];
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });

// Losowość strony zastąpiona ciągiem o stałym ziarnie, a sesja ustawiona jak w scenariuszach testów.
function skryptPoczatkowy(opcje) {
  return `(() => {
    let ziarno = 123456789;
    Math.random = () => { ziarno = (ziarno + 0x6D2B79F5) | 0; let t = Math.imul(ziarno ^ (ziarno >>> 15), 1 | ziarno); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
    ${opcje.bezSesji ? "" : 'try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ }'}
  })();`;
}

// Strona jest ustalona, gdy żadne żądanie nie trwa, a przez `cisza` ms nie zmieniło się ani drzewo dokumentu, ani wymiary układu
// (przejścia CSS i pomiary skryptu przesuwają układ bez zmian w drzewie).
async function czekajNaUspokojenie(strona, wTrakcie, cisza = 500) {
  const koniec = Date.now() + LIMIT_USPOKOJENIA_MS;
  while (Date.now() < koniec) {
    await strona.evaluate((ms) => new Promise((gotowe) => {
      let mutacje = 0;
      const obserwator = new MutationObserver((lista) => { mutacje += lista.length; });
      obserwator.observe(document.documentElement, { subtree: true, childList: true, attributes: true, characterData: true });
      const podpis = () => {
        const cialo = document.body.getBoundingClientRect();
        return [mutacje, document.documentElement.scrollWidth, document.documentElement.scrollHeight, cialo.width, cialo.height, getComputedStyle(document.body).paddingRight].join("|");
      };
      let ostatni = podpis();
      let od = performance.now();
      const zegar = setInterval(() => {
        const teraz = podpis();
        if (teraz !== ostatni) { ostatni = teraz; od = performance.now(); } else if (performance.now() - od >= ms) { clearInterval(zegar); obserwator.disconnect(); gotowe(); }
      }, 50);
    }), cisza);
    if (wTrakcie.size === 0) break;
    await pauza(100);
  }
  await strona.evaluate(() => document.fonts.ready.then(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))));
}

// Okno przeglądarki dostaje wysokość całej treści jeszcze przed zrzutem: zrzut „całej strony” zmieniałby rozmiar okna w trakcie robienia,
// a strona (panele przypięte, układ zależny od wysokości) reagowałaby z opóźnieniem, więc kolejne zrzuty różniłyby się układem.
// Okno tylko rośnie, a liczba powiększeń na zrzut jest ograniczona: układ z wysokością zależną od okna (min-height: 100vh i podobne) rósłby bez końca.
async function dopasujOknoDoTresci(strona, wTrakcie, szerokosc, wysokoscBazowa, budzet) {
  const cel = async () => Math.min(Math.max(await strona.evaluate(() => Math.max(document.documentElement.scrollHeight, document.body.scrollHeight)), wysokoscBazowa), MAKSYMALNA_WYSOKOSC);
  while (budzet.pozostalo > 0) {
    const wymagana = await cel();
    if (wymagana <= strona.viewportSize().height) return;
    budzet.pozostalo -= 1;
    await strona.setViewportSize({ width: szerokosc, height: wymagana });
    await czekajNaUspokojenie(strona, wTrakcie);
  }
}

// Zrzut powtarzany, aż dwa kolejne są bajt w bajt takie same; drgający widok trafia do raportu jako nieustalony.
async function zrzutUstalony(strona, wTrakcie, szerokosc, wysokoscBazowa) {
  const budzet = { pozostalo: LIMIT_POWIEKSZEN_OKNA };
  let poprzedni = null;
  for (let proba = 1; proba <= PROBY_USTALENIA; proba += 1) {
    await dopasujOknoDoTresci(strona, wTrakcie, szerokosc, wysokoscBazowa, budzet);
    const obraz = await strona.screenshot({ fullPage: false, animations: "disabled", caret: "hide", scale: "css" });
    if (poprzedni && poprzedni.equals(obraz)) return { obraz, proby: proba, ustalony: true };
    poprzedni = obraz;
    await czekajNaUspokojenie(strona, wTrakcie, 300);
  }
  return { obraz: poprzedni, proby: PROBY_USTALENIA, ustalony: false };
}

async function zrobZrzut(przegladarka, widok, nazwaWariantu) {
  const wariant = WARIANTY[nazwaWariantu];
  await stub("/_scenariusz", Object.assign({}, DOMYSLNY_SCENARIUSZ, widok.scenariusz || {}));
  await stub("/_stan", JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8")));
  // Bez `serviceWorkers: "block"`: Playwright wstrzykuje wtedy do każdej ramki skrypt czytający navigator.serviceWorker, który w ramce
  // treści wiadomości (sandbox bez allow-same-origin) zgłasza wyjątek. Strona z file:// i tak nie rejestruje service workera.
  const kontekst = await przegladarka.newContext({
    ...wariant, locale: "pl-PL", timezoneId: "Europe/Warsaw", reducedMotion: "reduce", deviceScaleFactor: 1,
  });
  try {
    await kontekst.clock.setFixedTime(new Date(CZAS_STALY));
    await kontekst.addInitScript(skryptPoczatkowy(widok));
    const strona = await kontekst.newPage();
    const bledy = [];
    const wTrakcie = new Set();
    strona.on("request", (zadanie) => { if (zadanie.url().startsWith(STUB)) wTrakcie.add(zadanie); });
    for (const zdarzenie of ["requestfinished", "requestfailed"]) strona.on(zdarzenie, (zadanie) => wTrakcie.delete(zadanie));
    strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
    const plikStrony = (widok.plik || "zywa.html");
    await strona.goto("file://" + path.join(katalog, plikStrony) + (widok.trasa || "#/"));
    await strona.mouse.move(4, 300);
    await strona.waitForFunction(() => /Bieżący|Dane nieaktualne|Brak połączenia|Łączenie/.test((document.querySelector("#stan-polaczenia") || {}).textContent || ""), null, { timeout: 15000 });
    if (!widok.bezCzekaniaNaWidok) {
      await strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 }).catch(() => {});
    }
    const przygotuj = widok.przygotuj || AKCJE[widok.akcja];
    if (widok.akcja && !przygotuj) throw new Error("nieznana akcja widoku: " + widok.akcja);
    if (przygotuj) await przygotuj(strona);
    await strona.mouse.move(4, 300);
    await czekajNaUspokojenie(strona, wTrakcie);
    return { ...(await zrzutUstalony(strona, wTrakcie, wariant.viewport.width, wariant.viewport.height)), bledy };
  } finally {
    await kontekst.close();
  }
}

function wybierzWidoki() {
  const podstawowe = JSON.parse(fs.readFileSync(path.join(katalog, "widoki.json"), "utf8"));
  const wszystkie = [...podstawowe, ...STANY].sort((a, b) => a.id.localeCompare(b.id));
  const filtr = process.env.DANACO_ZRZUTY_FILTR ? process.env.DANACO_ZRZUTY_FILTR.split(",") : null;
  const wybrane = filtr ? wszystkie.filter((w) => filtr.some((f) => w.id.includes(f))) : wszystkie;
  return wybrane.filter((_, i) => i % liczbaPodzialow === numerPodzialu - 1);
}

async function czekajNaSerwerProbny() {
  for (const koniec = Date.now() + 15000; Date.now() < koniec;) {
    try { await fetch(STUB + "/_licznik"); return; } catch (_) { await pauza(100); }
  }
  throw new Error("serwer próbny nie odpowiada");
}

(async () => {
  let przegladarka;
  try {
    przegladarka = await chromium.launch({ args: ARGUMENTY_PRZEGLADARKI });
  } catch (blad) {
    console.log("POMIN  brak przeglądarki Chromium dla Playwright: " + String(blad.message).split("\n")[0]);
    process.exitCode = KOD_BRAK_PRZEGLADARKI;
    return;
  }
  const nasluch = gniazdo === undefined ? port : "fd:3";
  const wejscia = gniazdo === undefined ? "inherit" : ["inherit", "inherit", "inherit", Number(gniazdo)];
  const serwerProbny = spawn("node", ["--require", path.join(__dirname, "screenshot-time.cjs"), path.join(__dirname, "stub-api.cjs"), nasluch, path.join(katalog, "stan.json")],
    { stdio: wejscia, env: { ...process.env, DANACO_CZAS_STALY: CZAS_STALY, TZ: "Europe/Warsaw" } });
  const wyniki = [];
  let bledneWidoki = 0;
  try {
    await czekajNaSerwerProbny();
    const warianty = process.env.DANACO_ZRZUTY_WARIANTY ? process.env.DANACO_ZRZUTY_WARIANTY.split(",") : Object.keys(WARIANTY);
    for (const widok of wybierzWidoki()) {
      for (const nazwaWariantu of warianty) {
        const poczatek = performance.now();
        const plik = `${widok.id}--${nazwaWariantu}.png`;
        try {
          const { obraz, proby, ustalony, bledy } = await zrobZrzut(przegladarka, widok, nazwaWariantu);
          fs.writeFileSync(path.join(WYJSCIE, plik), obraz);
          wyniki.push({ plik, ms: Math.round(performance.now() - poczatek), proby, ustalony, bledy });
          console.log(`${ustalony ? "OK    " : "DRGA  "}${plik} (${proby} zrzuty, ${Math.round(performance.now() - poczatek)} ms)`);
        } catch (blad) {
          bledneWidoki += 1;
          wyniki.push({ plik, blad: String(blad.message).split("\n")[0] });
          console.log(`BŁĄD  ${plik} — ${String(blad.message).split("\n")[0]}`);
        }
      }
    }
  } finally {
    serwerProbny.kill();
    await przegladarka.close();
    fs.writeFileSync(path.join(WYJSCIE, `wynik-${numerPodzialu}.json`), JSON.stringify(wyniki, null, 1));
  }
  process.exitCode = bledneWidoki === 0 ? 0 : 1;
})();
