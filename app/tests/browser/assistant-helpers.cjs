// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Wspólne pomoce scenariuszy asystenta: serwer próbny API, otwieranie strony z mockami mikrofonu i odtwarzania, pomiary i wynik sprawdzeń.
// Argumenty procesu jak w assistant.cjs: <katalog-z-plikami> <port> [<fd-gniazda>]; DANACO_ZRZUTY wskazuje katalog na zrzuty ekranu.
const fs = require("fs");
const path = require("path");

const [, , katalog, port] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED/;
const KLUCZ_USTAWIEN = "danaco-diagnostic-asystent";
const KLUCZ_GLOSU = "danaco-diagnostic-asystent-glos";
const ZRZUTY = process.env.DANACO_ZRZUTY || null;
const TAGI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];

const stan = { nieudane: 0 };
function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) stan.nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const ustaw = (scenariusz) => stub("/_scenariusz", Object.assign({ przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, asystent: "ok", asystent_odpowiedz: "zwykla", asystent_mowa: null, asystent_tekst: null, asystent_dlugosc_mowy_ms: null, asystent_plik: null, asystent_glosy: null, asystent_rozmowy: null, sesja: "ok" }, scenariusz || {}));
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
const zrzut = async (strona, nazwa) => { if (ZRZUTY) await strona.screenshot({ path: path.join(ZRZUTY, nazwa + ".png") }); };

function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}
// Dymek podpowiedzi (#dymek) leży poza obszarami strony od początku istnienia aplikacji i jest wspólny dla wszystkich przycisków, więc nie jest częścią asystenta.
async function naruszeniaAxe(strona, axe) {
  await strona.evaluate(axe);
  return strona.evaluate(async (tagi) => (await window.axe.run({ exclude: [["#dymek"]] }, { runOnly: { type: "tag", values: tagi } })).violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")), TAGI_AXE);
}

// Mikrofon, odtwarzanie i synteza przeglądarki w teście: strumień z generatora tonu (z jego głośnością steruje test), prawdziwy MediaRecorder i analizator strony;
// odtwarzanie zdań zapisuje czasy rozpoczęcia i przerwania. speechSynthesis zapisuje, czy ktoś go użył (strona nie powinna: zapasem jest Piper w usłudze).
const SKRYPT_URZADZEN = () => {
  try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ }
  const wypowiedzi = [];
  window.__mowaPrzegladarki = wypowiedzi;
  Object.defineProperty(window, "speechSynthesis", { configurable: true, value: { speak: (w) => { wypowiedzi.push(w.text); setTimeout(() => w.onend && w.onend(), 30); }, cancel: () => {} } });
  window.SpeechSynthesisUtterance = function (tekst) { this.text = tekst; };
  const odtwarzanie = { start: [], pauzy: 0 };
  window.__odtwarzanie = odtwarzanie;
  const play = HTMLMediaElement.prototype.play;
  const pause = HTMLMediaElement.prototype.pause;
  HTMLMediaElement.prototype.play = function () { odtwarzanie.start.push(performance.now()); return play.call(this); };
  HTMLMediaElement.prototype.pause = function () { odtwarzanie.pauzy += 1; return pause.call(this); };
  const mikrofon = { prosby: 0, odmowa: null, ton: null, otwarte: 0 };
  window.__mikrofon = mikrofon;
  const Kontekst = window.AudioContext || window.webkitAudioContext;
  // opcje.mikrofonPrzegladarki: zostaje prawdziwy getUserMedia (Chromium z --use-fake-device-for-media-stream daje wtedy własne urządzenie próbne).
  if (!window.__mikrofonPrzegladarki) navigator.mediaDevices.getUserMedia = async () => {
    mikrofon.prosby += 1;
    if (mikrofon.odmowa) throw new DOMException("zablokowane", mikrofon.odmowa);
    // Strona zatrzymuje ścieżki strumienia przy kończeniu rozmowy, więc każde otwarcie mikrofonu dostaje świeży strumień.
    const ac = new Kontekst();
    await ac.resume();
    const oscylator = ac.createOscillator();
    const wzmocnienie = ac.createGain();
    const cel = ac.createMediaStreamDestination();
    wzmocnienie.gain.value = 0;
    oscylator.frequency.value = 330;
    oscylator.connect(wzmocnienie).connect(cel);
    oscylator.start();
    mikrofon.ton = { wzmocnienie, strumien: cel.stream };
    mikrofon.otwarte += 1;
    cel.stream.getTracks().forEach((sciezka) => sciezka.addEventListener("ended", () => { mikrofon.otwarte -= 1; }));
    const zatrzymaj = MediaStreamTrack.prototype.stop;
    cel.stream.getTracks().forEach((sciezka) => { sciezka.stop = function () { mikrofon.otwarte -= 1; return zatrzymaj.call(this); }; });
    return mikrofon.ton.strumien;
  };
  mikrofon.mow = (ms) => { mikrofon.ton.wzmocnienie.gain.value = 0.6; setTimeout(() => { mikrofon.ton.wzmocnienie.gain.value = 0; }, ms); };
  mikrofon.glosno = (tak) => { if (mikrofon.ton) mikrofon.ton.wzmocnienie.gain.value = tak ? 0.6 : 0; };
};

// Pod obciążeniem Chromium czasem przeładowuje stronę file:// z localStorage pustym albo bez ostatnich zmian (jak sessionStorage
// w scenarios.cjs; strona nic nie zapisuje przy opuszczaniu), więc zapamiętane wybory asystenta znikały albo wracały w przypadkowych
// scenariuszach. Przed przeładowaniem strony z dysku jej localStorage przechodzi przez window.name i nowy dokument zaczyna z tą samą pamięcią.
const PREFIKS_PAMIECI = "danaco-test-pamiec-strony:";
const ODTWORZ_PAMIEC = (prefiks) => {
  if (!window.name.startsWith(prefiks)) return;
  const wpisy = JSON.parse(window.name.slice(prefiks.length));
  window.name = "";
  try {
    localStorage.clear();
    for (const [klucz, wartosc] of wpisy) localStorage.setItem(klucz, wartosc);
  } catch (_) { /* brak pamięci strony */ }
};

// opcje.widok ("okno", "panel" albo "pasek"), opcje.zwiniety i opcje.glos ustawiają zapamiętane wybory asystenta przed pierwszym wczytaniem strony;
// późniejsze odświeżenia zachowują zmiany. Bez opcji asystent startuje jako rozwinięty pasek. opcje.skrypt to dodatkowy skrypt przed wczytaniem strony.
async function otworz(przegladarka, opcje = {}) {
  const kontekst = await przegladarka.newContext({
    viewport: { width: opcje.szerokosc || 1366, height: opcje.wysokosc || 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light", reducedMotion: opcje.ruch || "no-preference",
  });
  await kontekst.addInitScript(ODTWORZ_PAMIEC, PREFIKS_PAMIECI);
  if (opcje.mikrofonPrzegladarki) await kontekst.addInitScript(() => { window.__mikrofonPrzegladarki = true; });
  if (!opcje.bezSesji) await kontekst.addInitScript(SKRYPT_URZADZEN);
  if (opcje.skrypt) await kontekst.addInitScript(opcje.skrypt);
  if (opcje.widok || opcje.zwiniety !== undefined || opcje.glos) {
    await kontekst.addInitScript(([klucz, widok, zwiniety, kluczGlosu, glos]) => {
      try {
        if (!localStorage.getItem(klucz) && (widok || zwiniety !== null)) localStorage.setItem(klucz, JSON.stringify({ widok: widok || "pasek", ostatni: widok === "okno" ? "okno" : "panel", zwiniety: zwiniety === true }));
        if (glos && !localStorage.getItem(kluczGlosu)) localStorage.setItem(kluczGlosu, glos);
      } catch (_) { /* brak pamięci strony */ }
    }, [KLUCZ_USTAWIEN, opcje.widok || null, opcje.zwiniety === undefined ? null : opcje.zwiniety, KLUCZ_GLOSU, opcje.glos || null]);
  }
  const strona = await kontekst.newPage();
  const przeladujZwykle = strona.reload.bind(strona);
  strona.reload = async (...argumenty) => {
    await strona.evaluate((prefiks) => { if (location.protocol === "file:") window.name = prefiks + JSON.stringify(Object.entries(localStorage)); }, PREFIKS_PAMIECI);
    return przeladujZwykle(...argumenty);
  };
  const bledy = [];
  const naruszeniaCsp = [];
  strona.on("console", (m) => {
    if (/Content Security Policy/i.test(m.text())) naruszeniaCsp.push(m.text().slice(0, 160));
    else if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text());
  });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  // opcje.przezHttp: strona z serwera próbnego (pochodzenie http) — moduł AudioWorklet z adresu blob: i powiadomienia wymagają pochodzenia, którego plik z dysku nie ma.
  await strona.goto(opcje.przezHttp ? STUB + "/" + (opcje.trasa || "#/") : plik("zywa.html", opcje.trasa || "#/"));
  // Po wczytaniu przeglądarka zgłasza kursor w (0, 0), nad nagłówkiem; kursor wraca na margines, żeby panel nawigacji nie zasłaniał treści.
  await strona.mouse.move(4, 300);
  if (opcje.bezSesji) await strona.locator("#logowanie").waitFor({ state: "visible", timeout: 15000 });
  else await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  return { kontekst, strona, bledy, naruszeniaCsp };
}
const czekajNaOdpowiedz = (strona, selektor) => strona.waitForFunction((s) => {
  const el = document.querySelector(s);
  const trwa = Array.from(document.querySelectorAll("[data-asystent-zatrzymaj]")).some((p) => !p.hidden);
  return el && /Proponuję ją uruchomić ponownie/.test(el.textContent) && !el.querySelector(".loading-kolko") && !trwa;
}, selektor, { timeout: 15000 });
const faza = (strona) => strona.evaluate(() => document.querySelector("#asystent-okno").getAttribute("data-faza"));
const czekajNaFaze = (strona, f, limit) => strona.waitForFunction((x) => document.querySelector("#asystent-okno").getAttribute("data-faza") === x, f, { timeout: limit || 10000 });
const czekajNaKoniecFazy = (strona, limit) => strona.waitForFunction(() => !document.querySelector("#asystent-okno").getAttribute("data-faza"), null, { timeout: limit || 5000 });
// Kończy rozmowę głosową przyciskiem okna; w czasie czytania pierwsze naciśnięcie tylko przerywa czytanie, więc naciska do skutku.
const zakonczRozmowe = async (strona) => {
  for (let i = 0; i < 4 && (await faza(strona)) !== null; i += 1) { await strona.locator("#asystent-glos-okna").click(); await pauza(250); }
  await czekajNaKoniecFazy(strona);
};
const czekajNaZapytania = async (n, limit) => {
  for (let i = 0; i < (limit || 8000) / 100; i += 1) { if (((await licznik()).asystent || { zapytania: [] }).zapytania.length >= n) return true; await pauza(100); }
  return false;
};

const POLE_PASKA = "#asystent-pole-pasek";
const PASEK = "#asystent-pasek";
const PIGULKA = "#asystent-pasek-zwiniety";
const GLOS_PASKA = "#asystent-pasek [data-asystent-glos]";
const GLOS_PIGULKI = "#asystent-pasek-zwiniety [data-asystent-glos]";
const GLOS_OKNA = "#asystent-glos-okna";
const STOP_OKNA = "#asystent-karta [data-asystent-stop]";
const DYKTUJ_PASKA = "#asystent-pasek [data-asystent-dyktuj]";
const PLUS_PASKA = "#asystent-pasek [data-asystent-plus]";

async function ramka(strona, selektor) {
  return strona.locator(selektor).boundingBox();
}
async function srodek(strona, selektor) {
  const r = await ramka(strona, selektor);
  return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
}
const wierszeKontekstu = (strona) => strona.evaluate(() => Object.fromEntries(Array.from(document.querySelectorAll("#asystent-kontekst-lista > div")).map((d) => [d.querySelector("dt").textContent, d.querySelector("dd").textContent])));
const liczbaZ = (tekst) => Number(String(tekst).replace(/\D/g, ""));
const przecinaSie = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
// Widoczny pływający element asystenta (pasek, pigułka albo okno głosowe) jako prostokąt.
const widocznaForma = (strona) => strona.evaluate(() => {
  const el = [document.querySelector("#asystent-pasek"), document.querySelector("#asystent-pasek-zwiniety"), document.querySelector("#asystent-karta")].find((e) => e && !e.hidden && e.getClientRects().length);
  if (!el) return null;
  const b = el.getBoundingClientRect();
  return { id: el.id, left: b.left, right: b.right, top: b.top, bottom: b.bottom, width: b.width, height: b.height };
});
// Zapisuje rozpoznawanie jako zestaw zdarzeń czekających na `rozpoznaj` i uruchamia rozmowę głosową przyciskiem paska, pigułki albo okna.
async function powiedz(strona, ms) {
  await strona.evaluate((czas) => window.__mikrofon.mow(czas), ms || 1200);
}

module.exports = {
  katalog, port, STUB, KLUCZ_USTAWIEN, KLUCZ_GLOSU, stan, wynik, stub, licznik, plik, ustaw, pauza, zrzut, zrodloAxe, naruszeniaAxe, otworz, czekajNaOdpowiedz, faza, czekajNaFaze, czekajNaKoniecFazy,
  czekajNaZapytania, zakonczRozmowe, POLE_PASKA, PASEK, PIGULKA, GLOS_PASKA, GLOS_PIGULKI, GLOS_OKNA, STOP_OKNA, DYKTUJ_PASKA, PLUS_PASKA, ramka, srodek, wierszeKontekstu, liczbaZ, przecinaSie, widocznaForma, powiedz,
};
