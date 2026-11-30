// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Wspólne pomoce przeglądarkowych scenariuszy Danaco Config i repozytorium konfiguracji: wynik sprawdzeń, serwer próbny, otwarcie strony z sesją, axe-core.
const fs = require("fs");
const path = require("path");

function pomoce(katalog, port) {
  const STUB = `http://127.0.0.1:${port}`;
  const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
  const ZRZUTY = process.env.DANACO_ZRZUTY || null;
  let nieudane = 0;

  const wynik = (nazwa, ok, szczegoly) => {
    console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
    if (!ok) nieudane += 1;
  };
  const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
  const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
  const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
  const ustaw = (scenariusz) => stub("/_scenariusz", Object.assign({ przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", config_raport: null, config_katalog: null, config_poza_lista: null, config_podglad: null, config_przygotuj: null, config_wykonaj: null, konfiguracja: null, konfiguracja_testy: null, konfiguracja_wdroz: null, konfiguracja_cofnij: null }, scenariusz || {}));
  const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
  const tekst = async (lokator) => (await lokator.innerText()).replace(/\s+/g, " ");

  function zrodloAxe() {
    const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
      path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
    for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
    return null;
  }

  const SKRYPT_SESJI = () => {
    try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ }
  };

  async function otworz(przegladarka, trasa, opcje = {}) {
    const kontekst = await przegladarka.newContext({
      viewport: { width: opcje.szerokosc || 1366, height: opcje.wysokosc || 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light",
      permissions: ["clipboard-read", "clipboard-write"], reducedMotion: "reduce",
    });
    await kontekst.addInitScript(SKRYPT_SESJI);
    const strona = await kontekst.newPage();
    const bledy = [];
    strona.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text()); });
    strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
    if (opcje.przedWejsciem) await opcje.przedWejsciem(kontekst);
    await strona.goto(plik("zywa.html", trasa));
    await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
    return { kontekst, strona, bledy };
  }

  const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);

  async function zrzut(strona, nazwa) {
    if (!ZRZUTY) return;
    fs.mkdirSync(ZRZUTY, { recursive: true });
    await strona.screenshot({ path: path.join(ZRZUTY, nazwa + ".png"), fullPage: true });
  }

  async function dostepnosc(strona, nazwa) {
    const axe = zrodloAxe();
    if (!axe) { console.log("POMIN  " + nazwa + ": brak biblioteki axe-core (ustaw AXE_CORE)"); return; }
    await strona.waitForFunction(() => !/wejscie-/.test(document.querySelector("#widok").className));
    // Na obciążonym serwerze strona dosuwa widok jeszcze po pierwszym przewinięciu (np. do właśnie narysowanej sekcji): przy przewiniętej stronie nagłówek programu
    // zasłania okruszki i menu akcji, a axe-core zgłasza rozmiar celów. Przewijamy do skutku (najwyżej 5 s), dopiero potem mierzymy.
    await strona.waitForFunction(() => { if (window.scrollY === 0) return true; window.scrollTo(0, 0); return false; }, null, { timeout: 5000, polling: 100 }).catch(() => null);
    await strona.mouse.move(1, 1);
    await strona.waitForFunction(() => document.querySelector("#dymek").hidden, null, { timeout: 5000 }).catch(() => null);
    await pauza(400);
    await strona.waitForFunction(() => { if (window.scrollY === 0) return true; window.scrollTo(0, 0); return false; }, null, { timeout: 5000, polling: 100 }).catch(() => null);
    await strona.evaluate(axe);
    const naruszenia = await strona.evaluate(async () => (await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")));
    wynik(nazwa + ": dostępność (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
  }

  async function czekajNaSerwerProbny() {
    for (let i = 0; i < 100; i += 1) {
      try { await fetch(STUB + "/api/zdrowie"); return; } catch (_) { await pauza(100); }
    }
    throw new Error("serwer próbny nie odpowiada");
  }

  return { STUB, wynik, stub, licznik, plik, ustaw, pauza, tekst, otworz, bezNadmiaru, zrzut, dostepnosc, czekajNaSerwerProbny, nieudane: () => nieudane };
}

module.exports = { pomoce };
