// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze paska na wierzchu (Document Picture-in-Picture) i rozmowy głosowej w tle: otwieranie przyciskiem okna, menu „+” i skrótem Ctrl+Alt+P,
// stan, czytane zdanie i przyciski w oknie, skróty w oknie, powrót do karty, zamknięcie bez końca rozmowy, utrata mikrofonu, Media Session,
// pomiar poziomu w wątku dźwięku (AudioWorklet) zamiast zegara strony oraz przeglądarka bez Document PiP z powiadomieniem systemowym tylko przy istniejącej zgodzie.
// Chromium w Playwright ma prawdziwe documentPictureInPicture (także bez okna), więc okno jest otwierane naprawdę; strona idzie z serwera próbnego (pochodzenie http).
const p = require("./assistant-helpers.cjs");

const { wynik, licznik, ustaw, pauza, otworz, czekajNaFaze, czekajNaKoniecFazy, czekajNaZapytania, faza } = p;
const PRZYCISK_OKNA = "#asystent-karta [data-pasek-wierzch-przycisk]";

// Zapis wywołań, których test nie zobaczy inaczej: obsługa działań Media Session, metadane, stan mikrofonu, węzły AudioWorklet, zegary strony,
// window.focus, prośby o zgodę na powiadomienia i same powiadomienia.
const SKRYPT_PODSLUCHU = () => {
  const zapis = { obsluga: {}, metadane: [], mikrofon: [], wezly: [], komunikatyWezlow: 0, zegary: [], fokus: 0, prosbyOZgode: 0, powiadomienia: [], zamkniete: 0 };
  window.__podsluch = zapis;
  if (navigator.mediaSession) {
    const ustawObsluge = navigator.mediaSession.setActionHandler.bind(navigator.mediaSession);
    navigator.mediaSession.setActionHandler = (dzialanie, obsluga) => { zapis.obsluga[dzialanie] = obsluga; return ustawObsluge(dzialanie, obsluga); };
    navigator.mediaSession.setMicrophoneActive = (aktywny) => { zapis.mikrofon.push(aktywny); };
    const opis = Object.getOwnPropertyDescriptor(MediaSession.prototype, "metadata");
    Object.defineProperty(navigator.mediaSession, "metadata", { configurable: true, get() { return opis.get.call(this); }, set(m) { zapis.metadane.push(m ? m.title : null); opis.set.call(this, m); } });
  }
  if (window.AudioWorkletNode) {
    const Wezel = window.AudioWorkletNode;
    window.AudioWorkletNode = class extends Wezel {
      constructor(kontekst, nazwa, opcje) {
        super(kontekst, nazwa, opcje);
        zapis.wezly.push(nazwa);
        this.port.addEventListener("message", () => { zapis.komunikatyWezlow += 1; });
      }
    };
  }
  const ustawZegar = window.setInterval;
  window.setInterval = function (funkcja, ms, ...reszta) { zapis.zegary.push(ms); return ustawZegar.call(this, funkcja, ms, ...reszta); };
  const fokus = window.focus;
  window.focus = function () { zapis.fokus += 1; return fokus.call(this); };
  if (window.Notification) {
    const Powiadomienie = window.Notification;
    const Zapisywane = function (tytul, opcje) {
      const wpis = { tytul, tresc: opcje && opcje.body, znacznik: opcje && opcje.tag, ciche: !!(opcje && opcje.silent) };
      zapis.powiadomienia.push(wpis);
      return { close: () => { zapis.zamkniete += 1; }, set onclick(f) { wpis.klik = !!f; } };
    };
    // Chromium bez okna zgłasza zgodę jako „denied” mimo nadania uprawnienia, więc stan zgody ustawia test (window.__zgodaPowiadomien).
    Object.defineProperty(Zapisywane, "permission", { get: () => window.__zgodaPowiadomien || Powiadomienie.permission });
    Zapisywane.requestPermission = (...a) => { zapis.prosbyOZgode += 1; return Powiadomienie.requestPermission(...a); };
    window.Notification = Zapisywane;
  }
};
// Karta w tle bez prawdziwego przełączania okien: widoczność strony jest podmieniana i zgłaszana zdarzeniem.
const ustawWidocznosc = (strona, widoczna) => strona.evaluate((v) => {
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => (v ? "visible" : "hidden") });
  Object.defineProperty(document, "hidden", { configurable: true, get: () => !v });
  document.dispatchEvent(new Event("visibilitychange"));
}, widoczna);
// Stan okna na wierzchu odczytany z jego dokumentu (null, gdy okna nie ma).
const oknoNaWierzchu = (strona) => strona.evaluate(() => {
  const w = window.documentPictureInPicture && window.documentPictureInPicture.window;
  if (!w) return null;
  const d = w.document;
  const przycisk = (etykieta) => Array.from(d.querySelectorAll(".top-bar-przycisk")).find((b) => etykieta.test(b.getAttribute("aria-label")));
  const opis = (b) => b && { etykieta: b.getAttribute("aria-label"), wcisniety: b.getAttribute("aria-pressed"), wylaczony: b.getAttribute("aria-disabled"), podpowiedz: b.title };
  const styl = w.getComputedStyle(d.body);
  return {
    klasa: d.body.className, jezyk: d.documentElement.lang, tlo: styl.backgroundColor, kolor: styl.color, kroj: styl.fontFamily, arkusze: d.styleSheets.length,
    stan: d.querySelector(".top-bar-stan").textContent, zdanie: d.querySelector(".top-bar-zdanie").textContent, faza: d.querySelector(".top-bar-wskaznik").getAttribute("data-faza"),
    symbole: !!d.querySelector("svg.symbole #i-fala"), grupa: d.querySelector(".top-bar").getAttribute("aria-label"),
    rozmowa: opis(przycisk(/rozmowę/)), wycisz: opis(przycisk(/mikrofon/)), przerwij: opis(przycisk(/Przerwij/)), wroc: opis(przycisk(/Wróć/)),
    bezNazwy: Array.from(d.querySelectorAll("button")).filter((b) => !b.getAttribute("aria-label")).length,
    rozmiarPrzycisku: (() => { const r = d.querySelector(".top-bar-przycisk").getBoundingClientRect(); return [r.width, r.height]; })(),
  };
});
const kliknijWOknie = (strona, etykieta) => strona.evaluate((e) => {
  const d = window.documentPictureInPicture.window.document;
  Array.from(d.querySelectorAll(".top-bar-przycisk")).find((b) => new RegExp(e).test(b.getAttribute("aria-label"))).click();
}, etykieta);
const klawiszWOknie = (strona, opcje) => strona.evaluate((o) => {
  const w = window.documentPictureInPicture.window;
  w.document.body.dispatchEvent(new w.KeyboardEvent("keydown", Object.assign({ bubbles: true, cancelable: true }, o)));
}, opcje);
const czekajNaOkno = (strona, otwarte) => strona.waitForFunction((o) => !!(window.documentPictureInPicture && window.documentPictureInPicture.window) === o, otwarte, { timeout: 5000 });
// Zrzut okna na wierzchu (tylko z DANACO_ZRZUTY): Playwright nie zrzuca okna PiP, więc jego dokument trafia do osobnej karty o rozmiarze paska.
async function zrzutOkna(kontekst, strona, nazwa, szerokosc) {
  if (!process.env.DANACO_ZRZUTY) return;
  const html = await strona.evaluate(() => window.documentPictureInPicture.window.document.documentElement.outerHTML);
  const podglad = await kontekst.newPage();
  await podglad.setViewportSize({ width: szerokosc || 460, height: 64 });
  await podglad.setContent(html);
  await p.zrzut(podglad, nazwa);
  await podglad.close();
}
const podsluch = (strona) => strona.evaluate(() => JSON.parse(JSON.stringify(window.__podsluch, (k, v) => (typeof v === "function" ? "funkcja" : v))));

async function scenariuszPaskaNaWierzchu(przegladarka) {
  await ustaw({ asystent_tekst: "Jak się ma serwer?", asystent_dlugosc_mowy_ms: 1500 });
  const { kontekst, strona, bledy, naruszeniaCsp } = await otworz(przegladarka, { widok: "okno", przezHttp: true, skrypt: SKRYPT_PODSLUCHU });
  const przycisk = strona.locator(PRZYCISK_OKNA);
  await przycisk.waitFor({ state: "visible" });
  wynik("pasek na wierzchu: przycisk w oknie asystenta ma nazwę, skrót i opis, a w Chromium jest aktywny",
    (await przycisk.getAttribute("aria-label")) === "Pasek na wierzchu" && (await przycisk.getAttribute("aria-keyshortcuts")) === "Control+Alt+P"
    && /Ctrl\+Alt\+P/.test(await przycisk.getAttribute("data-opis")) && (await przycisk.getAttribute("aria-disabled")) === "false" && (await przycisk.getAttribute("aria-pressed")) === "false");
  await przycisk.click();
  await czekajNaOkno(strona, true);
  let okno = await oknoNaWierzchu(strona);
  wynik("pasek na wierzchu: kliknięcie otwiera okno z kopią arkusza strony, symbolami ikon i ciemnym tłem motywu",
    okno.klasa === "top-bar-dokument" && okno.jezyk === "pl" && okno.arkusze === 1 && okno.symbole && okno.tlo === "rgb(19, 29, 51)" && okno.kolor === "rgb(255, 255, 255)" && /Manrope/.test(okno.kroj), JSON.stringify(okno));
  wynik("pasek na wierzchu: bez rozmowy okno mówi „Rozmowa wyłączona”, wyciszenie i przerwanie są nieaktywne, przycisk na stronie jest wciśnięty",
    okno.stan === "Rozmowa wyłączona" && okno.rozmowa.etykieta === "Zacznij rozmowę głosową" && okno.wycisz.wylaczony === "true" && okno.przerwij.wylaczony === "true"
    && (await przycisk.getAttribute("aria-pressed")) === "true" && (await przycisk.getAttribute("aria-label")) === "Zamknij pasek na wierzchu", JSON.stringify(okno));
  wynik("pasek na wierzchu: każdy przycisk okna ma nazwę i podpowiedź, cel ma 40 px, grupa ma nazwę",
    okno.bezNazwy === 0 && [okno.rozmowa, okno.wycisz, okno.przerwij, okno.wroc].every((b) => b && b.podpowiedz.length > 20) && okno.rozmiarPrzycisku[0] === 40 && okno.grupa === "Rozmowa głosowa z asystentem", JSON.stringify(okno));
  await kliknijWOknie(strona, "Zacznij rozmowę");
  await czekajNaFaze(strona, "slucha", 8000);
  okno = await oknoNaWierzchu(strona);
  await zrzutOkna(kontekst, strona, "pasek-wierzch-460-slucham");
  wynik("pasek na wierzchu: przycisk w oknie zaczyna rozmowę; okno pokazuje „Słucham…” i wciśnięty przycisk rozmowy",
    okno.stan === "Słucham…" && okno.faza === "slucha" && okno.rozmowa.wcisniety === "true" && okno.rozmowa.etykieta === "Zakończ rozmowę głosową" && okno.wycisz.wylaczony === "false", JSON.stringify(okno));
  await pauza(400);
  let zapis = await podsluch(strona);
  wynik("praca w tle: poziom mikrofonu mierzy węzeł AudioWorklet (komunikaty co ramkę), a zegar 40 ms strony nie powstaje",
    zapis.wezly.includes("danaco-pomiar-glosu") && zapis.komunikatyWezlow >= 5 && !zapis.zegary.includes(40), JSON.stringify({ wezly: zapis.wezly, komunikaty: zapis.komunikatyWezlow, zegary: zapis.zegary }));
  wynik("Media Session: rozmowa ustawia tytuł, stan mikrofonu i obsługę mikrofonu, rozłączenia, przerwania i samoczynnego paska",
    zapis.metadane.at(-1) === "Asystent Danaco — rozmowa głosowa" && zapis.mikrofon.at(-1) === true
    && ["togglemicrophone", "hangup", "pause", "enterpictureinpicture"].every((d) => zapis.obsluga[d] === "funkcja"), JSON.stringify(zapis.obsluga));
  await strona.evaluate(() => window.__mikrofon.mow(1100));
  await czekajNaZapytania(1, 8000);
  wynik("praca w tle: mowa wykryta przez węzeł AudioWorklet trafia do rozpoznania jako pytanie głosowe", (await licznik()).asystent.zapytania[0].glos === true);
  await czekajNaFaze(strona, "mowi", 8000);
  okno = await oknoNaWierzchu(strona);
  const mowa = (await licznik()).asystent.mowa;
  await zrzutOkna(kontekst, strona, "pasek-wierzch-460-mowie");
  await zrzutOkna(kontekst, strona, "pasek-wierzch-300-mowie", 300);
  wynik("pasek na wierzchu: w czasie czytania okno pokazuje „Mówię” i czytane zdanie, a przerwanie jest aktywne",
    /^Mówię/.test(okno.stan) && mowa.some((z) => z.replace(/\s+/g, " ").trim() === okno.zdanie) && okno.przerwij.wylaczony === "false", JSON.stringify({ okno, mowa }));
  const przewijanie = await strona.evaluate(() => {
    const w = window.documentPictureInPicture.window;
    const zdanie = w.document.querySelector(".top-bar-zdanie");
    w.document.body.style.width = "320px";
    w.dispatchEvent(new w.Event("resize"));
    const wynik = { przewijane: zdanie.hasAttribute("data-przewijane"), przesuniecie: zdanie.style.getPropertyValue("--pasek-wierzch-przesuniecie"), animacja: w.getComputedStyle(zdanie.firstChild).animationName };
    w.document.body.style.width = "";
    w.dispatchEvent(new w.Event("resize"));
    wynik.poPowrocie = zdanie.hasAttribute("data-przewijane");
    return wynik;
  });
  wynik("pasek na wierzchu: zdanie dłuższe niż wąskie okno przewija się o nadmiar tekstu, a po poszerzeniu okna stoi",
    przewijanie.przewijane && /^-\d+px$/.test(przewijanie.przesuniecie) && przewijanie.animacja === "top-bar-przewijanie" && !przewijanie.poPowrocie, JSON.stringify(przewijanie));
  const pauzyPrzed = await strona.evaluate(() => window.__odtwarzanie.pauzy);
  await kliknijWOknie(strona, "Przerwij");
  await czekajNaFaze(strona, "slucha", 3000);
  wynik("pasek na wierzchu: „Przerwij czytanie” zatrzymuje odtwarzanie, a rozmowa wraca do słuchania", (await strona.evaluate(() => window.__odtwarzanie.pauzy)) > pauzyPrzed);
  await kliknijWOknie(strona, "Wycisz");
  await czekajNaFaze(strona, "wyciszony", 3000);
  okno = await oknoNaWierzchu(strona);
  zapis = await podsluch(strona);
  wynik("pasek na wierzchu: wyciszenie z okna pokazuje „Wyciszony”, wciska przycisk i przekazuje stan mikrofonu do Media Session",
    okno.stan === "Wyciszony" && okno.wycisz.wcisniety === "true" && okno.wycisz.etykieta === "Włącz mikrofon" && zapis.mikrofon.at(-1) === false, JSON.stringify(okno));
  await klawiszWOknie(strona, { code: "Space", key: " ", ctrlKey: true, altKey: true });
  await czekajNaFaze(strona, "slucha", 3000);
  wynik("pasek na wierzchu: Ctrl+Alt+Spacja w oknie włącza mikrofon z powrotem", (await oknoNaWierzchu(strona)).wycisz.wcisniety === "false");
  await strona.evaluate(() => window.__podsluch.obsluga.togglemicrophone());
  await czekajNaFaze(strona, "wyciszony", 3000);
  await strona.evaluate(() => window.__podsluch.obsluga.togglemicrophone());
  await czekajNaFaze(strona, "slucha", 3000);
  wynik("Media Session: działanie „togglemicrophone” wycisza i włącza mikrofon", true);
  await kliknijWOknie(strona, "Wróć");
  wynik("pasek na wierzchu: „Wróć do programu” przenosi fokus na kartę programu, a okno zostaje", (await podsluch(strona)).fokus >= 1 && (await oknoNaWierzchu(strona)) !== null);
  await strona.evaluate(() => window.documentPictureInPicture.window.close());
  await czekajNaOkno(strona, false);
  await pauza(200);
  wynik("pasek na wierzchu: zamknięcie okna nie kończy rozmowy; stan wraca na pasek strony, a przycisk przestaje być wciśnięty",
    (await faza(strona)) === "slucha" && (await strona.evaluate(() => window.__mikrofon.otwarte)) === 1 && (await przycisk.getAttribute("aria-pressed")) === "false");
  await strona.locator("#asystent-glos-okna").focus();
  await strona.keyboard.press("Control+Alt+KeyP");
  await czekajNaOkno(strona, true);
  wynik("pasek na wierzchu: Ctrl+Alt+P otwiera okno w trakcie rozmowy od razu ze stanem „Słucham…”", (await oknoNaWierzchu(strona)).stan === "Słucham…");
  await klawiszWOknie(strona, { code: "Space", key: " ", ctrlKey: true, shiftKey: true });
  await czekajNaKoniecFazy(strona);
  okno = await oknoNaWierzchu(strona);
  zapis = await podsluch(strona);
  wynik("pasek na wierzchu: Ctrl+Shift+Spacja w oknie kończy rozmowę; okno zostaje z „Rozmowa wyłączona”, mikrofon zwolniony",
    okno && okno.stan === "Rozmowa wyłączona" && (await strona.evaluate(() => window.__mikrofon.otwarte)) === 0, JSON.stringify(okno));
  wynik("Media Session: po zakończeniu rozmowy obsługa działań i tytuł są zdjęte",
    zapis.metadane.at(-1) === null && ["togglemicrophone", "hangup", "enterpictureinpicture"].every((d) => zapis.obsluga[d] === null), JSON.stringify(zapis.obsluga));
  await strona.keyboard.press("Control+Alt+KeyP");
  await czekajNaOkno(strona, false);
  wynik("pasek na wierzchu: drugi Ctrl+Alt+P zamyka okno", true);
  await strona.locator("#asystent-glos-okna").click();
  await czekajNaFaze(strona, "slucha", 8000);
  await strona.evaluate(() => window.__podsluch.obsluga.hangup());
  await czekajNaKoniecFazy(strona);
  wynik("Media Session: działanie „hangup” kończy rozmowę i zwalnia mikrofon", (await strona.evaluate(() => window.__mikrofon.otwarte)) === 0);
  wynik("pasek na wierzchu: brak błędów skryptu i naruszeń polityki treści (moduł z adresu blob:, kopia arkusza)", bledy.length === 0 && naruszeniaCsp.length === 0, JSON.stringify(bledy.concat(naruszeniaCsp).slice(0, 3)));
  await kontekst.close();
}

async function scenariuszPaskaNaWierzchuZMenuIUtratyMikrofonu(przegladarka) {
  await ustaw({});
  const { kontekst, strona, bledy } = await otworz(przegladarka, { przezHttp: true, skrypt: SKRYPT_PODSLUCHU });
  await strona.locator("#asystent-pasek [data-asystent-plus]").click();
  const pozycja = strona.locator("#asystent-pasek [data-pasek-wierzch-menu]");
  wynik("menu „+”: pozycja „Pasek na wierzchu” jest aktywna i ma skrót", await pozycja.isEnabled() && (await pozycja.innerText()).trim() === "Pasek na wierzchu" && (await pozycja.getAttribute("aria-keyshortcuts")) === "Control+Alt+P");
  await pozycja.click();
  await czekajNaOkno(strona, true);
  wynik("menu „+”: wybranie pozycji otwiera okno na wierzchu i zamyka menu", await strona.locator("#asystent-pasek [data-asystent-menu]").isHidden());
  await kliknijWOknie(strona, "Zacznij rozmowę");
  await czekajNaFaze(strona, "slucha", 8000);
  await strona.evaluate(() => window.__mikrofon.ton.strumien.getAudioTracks()[0].dispatchEvent(new Event("ended")));
  await czekajNaKoniecFazy(strona);
  const okno = await oknoNaWierzchu(strona);
  const powiadomienia = await strona.locator("#powiadomienia").innerText();
  wynik("utrata mikrofonu: rozmowa kończy się z wyjaśnieniem na stronie i w oknie na wierzchu, mikrofon zwolniony",
    /Mikrofon przestał działać/.test(powiadomienia) && /Mikrofon przestał działać/.test(okno.zdanie) && okno.stan === "Rozmowa wyłączona" && (await strona.evaluate(() => window.__mikrofon.ton.strumien.getTracks().every((s) => s.readyState === "ended"))), JSON.stringify({ powiadomienia, okno }));
  await kliknijWOknie(strona, "Zacznij rozmowę");
  await czekajNaFaze(strona, "slucha", 8000);
  wynik("utrata mikrofonu: nowa rozmowa czyści komunikat w oknie", !/Mikrofon przestał/.test((await oknoNaWierzchu(strona)).zdanie));
  await kliknijWOknie(strona, "Zakończ rozmowę");
  await czekajNaKoniecFazy(strona);
  wynik("pasek na wierzchu: okno zostaje po zakończeniu rozmowy przyciskiem w oknie", (await oknoNaWierzchu(strona)) !== null);
  await strona.reload();
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  wynik("odświeżenie strony: okno na wierzchu znika razem z nią, a przycisk wraca do stanu zamkniętego", (await oknoNaWierzchu(strona)) === null);
  wynik("menu i utrata mikrofonu: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

// Przeglądarka bez Document PiP (Firefox, telefon): przycisk nieaktywny z wyjaśnieniem, rozmowa trwa w tle, powiadomienie tylko przy zgodzie i bez pytania o nią.
const SKRYPT_BEZ_PIP = () => { delete window.documentPictureInPicture; };
const skryptBezPip = (zgoda) => ({ content: `(${SKRYPT_BEZ_PIP})();(${SKRYPT_PODSLUCHU})();window.__zgodaPowiadomien = ${JSON.stringify(zgoda)};` });

async function scenariuszBezPaskaNaWierzchu(przegladarka) {
  for (const [opis, zgoda] of [["zgoda na powiadomienia", "granted"], ["bez zgody", "default"]]) {
    await ustaw({ asystent_tekst: "Pytanie w tle", asystent_dlugosc_mowy_ms: 1200 });
    const { kontekst, strona, bledy } = await otworz(przegladarka, { widok: "okno", przezHttp: true, skrypt: skryptBezPip(zgoda) });
    const przycisk = strona.locator(PRZYCISK_OKNA);
    if (zgoda === "granted") {
      wynik("bez Document PiP: przycisk okna jest nieaktywny i wyjaśnia, w jakich przeglądarkach działa i co dzieje się w tle",
        (await przycisk.getAttribute("aria-disabled")) === "true" && /Edge i Chrome na komputerze/.test(await przycisk.getAttribute("data-opis")) && /w tle/.test(await przycisk.getAttribute("data-opis")));
      // Playwright nie klika elementów z aria-disabled, a człowiek może: zdarzenie idzie wprost.
      await przycisk.dispatchEvent("click");
      await pauza(200);
      wynik("bez Document PiP: kliknięcie pokazuje wyjaśnienie zamiast błędu", /Edge i Chrome na komputerze/.test(await strona.locator("#powiadomienia").innerText()));
    }
    await strona.locator("#asystent-glos-okna").click();
    await czekajNaFaze(strona, "slucha", 8000);
    let zapis = await podsluch(strona);
    wynik(`bez Document PiP (${opis}): rozmowa nie rejestruje samoczynnego paska w Media Session`, zapis.obsluga.enterpictureinpicture === null && zapis.obsluga.hangup === "funkcja", JSON.stringify(zapis.obsluga));
    await ustawWidocznosc(strona, false);
    await strona.evaluate(() => window.__mikrofon.mow(1100));
    await czekajNaZapytania(1, 8000);
    await czekajNaFaze(strona, "mowi", 8000);
    await czekajNaFaze(strona, "slucha", 10000);
    zapis = await podsluch(strona);
    wynik(`bez Document PiP (${opis}): karta w tle słyszy pytanie przez AudioWorklet i czyta odpowiedź`, zapis.wezly.includes("danaco-pomiar-glosu") && (await licznik()).asystent.mowa.length >= 1);
    if (zgoda === "granted") {
      const tytuly = zapis.powiadomienia.map((x) => x.tytul);
      wynik("bez Document PiP (zgoda): stan rozmowy w tle idzie w cichym powiadomieniu z jednym znacznikiem, bez „Przetwarzam…”",
        tytuly.includes("Asystent: Mówię — możesz przerwać") && tytuly.includes("Asystent: Słucham…") && !tytuly.some((t) => /Przetwarzam/.test(t))
        && zapis.powiadomienia.every((x) => x.znacznik === "danaco-asystent-rozmowa" && x.ciche && x.klik), JSON.stringify(zapis.powiadomienia));
      wynik("bez Document PiP (zgoda): powiadomienie przy czytaniu podaje czytane zdanie", zapis.powiadomienia.some((x) => /^Asystent: Mówię/.test(x.tytul) && x.tresc && !/Kliknij/.test(x.tresc)), JSON.stringify(zapis.powiadomienia));
      await ustawWidocznosc(strona, true);
      wynik("bez Document PiP (zgoda): powrót na stronę zamyka powiadomienie", (await podsluch(strona)).zamkniete >= 1);
    } else {
      wynik("bez Document PiP (bez zgody): brak powiadomień", zapis.powiadomienia.length === 0);
      await ustawWidocznosc(strona, true);
    }
    wynik(`bez Document PiP (${opis}): strona nigdy nie pyta o zgodę na powiadomienia`, (await podsluch(strona)).prosbyOZgode === 0);
    await strona.locator("#asystent-glos-okna").click();
    await czekajNaKoniecFazy(strona, 8000).catch(() => undefined);
    if ((await faza(strona)) !== null) { await strona.locator("#asystent-glos-okna").click(); await czekajNaKoniecFazy(strona); }
    wynik(`bez Document PiP (${opis}): brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
    await kontekst.close();
  }
  await ustaw({});
  const { kontekst, strona } = await otworz(przegladarka, { przezHttp: true, skrypt: SKRYPT_BEZ_PIP });
  await strona.locator("#asystent-pasek [data-asystent-plus]").click();
  const pozycja = strona.locator("#asystent-pasek [data-pasek-wierzch-menu]");
  wynik("bez Document PiP: pozycja menu „+” jest wyłączona i ma wyjaśnienie", await pozycja.isDisabled() && /Edge i Chrome/.test(await pozycja.getAttribute("data-opis")));
  await strona.keyboard.press("Escape");
  await strona.keyboard.press("Control+Alt+KeyP");
  await pauza(200);
  wynik("bez Document PiP: Ctrl+Alt+P pokazuje wyjaśnienie", /Edge i Chrome na komputerze/.test(await strona.locator("#powiadomienia").innerText()));
  await kontekst.close();
}

module.exports = { scenariusze: { scenariuszPaskaNaWierzchu, scenariuszPaskaNaWierzchuZMenuIUtratyMikrofonu, scenariuszBezPaskaNaWierzchu } };
