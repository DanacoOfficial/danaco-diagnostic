// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze samoczynnej aktualizacji strony w prawdziwej przeglądarce na serwerze próbnym API: zmiana wersji programu w usłudze
// przeładowuje bezczynną stronę na tę samą trasę, a w trakcie edycji, okna, terminala, trwającej odpowiedzi asystenta i rozmowy głosowej tylko pokazuje komunikat;
// powrót na pierwszy plan uruchamia sprawdzenie, brak pętli przeładowań, service worker i subskrypcja powiadomień po aktualizacji,
// propozycja powiadomień w zainstalowanej aplikacji.
// Uruchomienie: node update.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; katalog zawiera stan.json oraz strony zywa-a.html
// (wersja wydanie-a) i zywa-b.html (wydanie-b). Kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const SERWER = "danaco-nexus";
const KLUCZ_USTAWIEN_ASYSTENTA = "danaco-diagnostic-asystent";
const KLUCZ_PROPOZYCJI = "danaco-diagnostic-propozycja-powiadomien";
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
const ustaw = (dodatki) => stub("/_scenariusz", Object.assign({
  przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", asystent: "ok", asystent_odpowiedz: "zwykla", asystent_tekst: null, asystent_mowa: null,
  terminal_otwarcie: null, terminal_wyjscie: null, terminal_wejscie: null, terminal_pakiet: null, edytor: null, wersja: "wydanie-a", plik_strony: "zywa-a.html",
}, dodatki || {}));
// Nowe wydanie w usłudze: odpowiedź /api/zdrowie z nową wersją i strona z tą wersją wpisaną w skrypt.
const wydaj = (wersja, plik) => stub("/_ustaw", { wersja, plik_strony: plik });
const pobraniaStrony = async () => ((await licznik()).pobrania || {})["/"] || 0;
const pobraniaSkryptu = async () => ((await licznik()).pobrania || {})["/service-worker.js"] || 0;
const zdrowie = async () => (await licznik()).zdrowie || 0;
const naZywo = (strona) => strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test((document.querySelector("#stan-polaczenia") || {}).textContent || ""), null, { timeout: 15000 });
// Po starcie strona sama pyta usługę o wersję (połączenie i pętla odświeżania; liczy to `LICZNIK_ZDROWIA`). Zmiana wersji w usłudze
// przed odpowiedzią na to pytanie przeładowałaby stronę bez sygnału scenariusza.
const poSprawdzeniuWersji = (strona) => strona.waitForFunction(() => window.__zdrowie.rozpoczete >= 2 && window.__zdrowie.w_toku === 0, null, { timeout: 15000 });
const wersjaStrony = (strona) => strona.evaluate(() => (Array.from(document.scripts).map((s) => s.textContent).join("\n").match(/const WERSJA_STRONY = "([^"]*)"/) || [])[1]);
const komunikatWidoczny = (strona) => strona.evaluate(() => !document.querySelector("#nowa-wersja").hidden);
const hash = (strona) => strona.evaluate(() => location.hash);
const pozostalaStara = (strona) => strona.evaluate(() => window.__stara === true);

const LICZNIK_ZDROWIA = () => {
  const zwykly = window.fetch;
  const licznik = { rozpoczete: 0, w_toku: 0 };
  Object.defineProperty(window, "__zdrowie", { value: licznik });
  window.fetch = function (zasob, ...reszta) {
    if (!/\/api\/zdrowie$/.test(String((zasob && zasob.url) || zasob))) return zwykly.call(this, zasob, ...reszta);
    licznik.rozpoczete += 1;
    licznik.w_toku += 1;
    return zwykly.call(this, zasob, ...reszta).finally(() => { licznik.w_toku -= 1; });
  };
};
const SESJA = () => {
  try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ }
};
// Subskrypcja push podmieniona na mock, który przeżywa przeładowanie jak prawdziwa (stan w localStorage); uprawnienie do powiadomień jest „do zapytania”.
const MOCK_PUSH = () => {
  const odczytaj = () => {
    if (!localStorage.getItem("mock-push")) return null;
    return {
      endpoint: "https://fcm.googleapis.com/fcm/send/probne-urzadzenie",
      options: { applicationServerKey: new Uint8Array(JSON.parse(localStorage.getItem("mock-push"))).buffer },
      toJSON() { return { endpoint: this.endpoint, expirationTime: null, keys: { p256dh: "BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8", auth: "BTBZMqHH6r4Tts7J_aSIgg" } }; },
      async unsubscribe() { localStorage.removeItem("mock-push"); return true; },
    };
  };
  const podmien = (nazwa, funkcja) => Object.defineProperty(PushManager.prototype, nazwa, { value: funkcja, configurable: true });
  podmien("getSubscription", async () => odczytaj());
  podmien("subscribe", async (opcje) => {
    localStorage.setItem("mock-push", JSON.stringify(Array.from(opcje.applicationServerKey)));
    return odczytaj();
  });
  Object.defineProperty(Notification, "requestPermission", { value: async () => "granted", configurable: true });
};

async function otworz(przegladarka, opcje = {}) {
  const kontekst = await przegladarka.newContext({
    viewport: { width: opcje.szerokosc || 1366, height: opcje.wysokosc || 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light", reducedMotion: "no-preference",
    ...(opcje.mikrofon ? { permissions: ["microphone"] } : {}),
  });
  await kontekst.addInitScript(SESJA);
  await kontekst.addInitScript(LICZNIK_ZDROWIA);
  if (opcje.push) {
    await kontekst.addInitScript(MOCK_PUSH);
    await kontekst.addInitScript((uprawnienie) => Object.defineProperty(Notification, "permission", { get: () => uprawnienie, configurable: true }), opcje.uprawnienie || "default");
  }
  if (opcje.aplikacja) await kontekst.addInitScript(() => { Object.defineProperty(navigator, "standalone", { value: true }); });
  if (opcje.widokAsystenta) {
    await kontekst.addInitScript(([klucz, widok]) => {
      try { if (!localStorage.getItem(klucz)) localStorage.setItem(klucz, JSON.stringify({ widok, ostatni: widok })); } catch (_) { /* brak pamięci strony */ }
    }, [KLUCZ_USTAWIEN_ASYSTENTA, opcje.widokAsystenta]);
  }
  const strona = await kontekst.newPage();
  const bledy = [];
  strona.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text()); });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  await strona.goto(STUB + (opcje.trasa || "/#/"));
  await strona.mouse.move(4, 300);
  await naZywo(strona);
  await poSprawdzeniuWersji(strona);
  await strona.evaluate(() => { window.__stara = true; });
  return { kontekst, strona, bledy };
}
// Pierwsze sprawdzenie robi pętla odświeżania zaraz po starcie; zdarzenie z powrotu na pierwszy plan ma własny odstęp 2 s.
// Zdarzenie idzie w osobnym zadaniu strony: wywołane wprost w `evaluate` mogłoby przeładować stronę, zanim wynik `evaluate` wróci.
// Nową wersję może też wykryć sama strona: przeglądarka z opóźnieniem po nawigacji pobiera skrypt service workera (zawiera wersję),
// a jego przejęcie strony uruchamia sprawdzenie. Gdy strona właśnie się przez to przeładowuje, sygnał nie jest potrzebny; liczbę
// przeładowań sprawdza dalej scenariusz.
async function sygnalPowrotu(strona) {
  await pauza(2300);
  await strona.evaluate(() => { setTimeout(() => window.dispatchEvent(new Event("focus")), 0); }).catch((blad) => {
    if (!/Execution context was destroyed/.test(blad.message)) throw blad;
  });
}
async function czekajNa(warunek, limit) {
  const koniec = Date.now() + limit;
  while (Date.now() < koniec) {
    if (await warunek()) return true;
    await pauza(100);
  }
  return false;
}
const czekajNaPobranieStrony = async (oczekiwane, limit = 10000) => czekajNa(async () => (await pobraniaStrony()) >= oczekiwane, limit);
async function poPrzeladowaniu(strona) {
  await strona.waitForLoadState("load");
  await naZywo(strona);
  await poSprawdzeniuWersji(strona);
}

/* ---------- Bezczynna strona ---------- */

async function scenariuszBezczynnej(przegladarka) {
  await ustaw();
  const trasa = "#/serwer/" + SERWER + "/uslugi";
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "/" + trasa });
  const przed = await pobraniaStrony();
  wynik("bezczynna: strona zna swoją wersję", (await wersjaStrony(strona)) === "wydanie-a");
  await pauza(2500);
  wynik("bezczynna: ta sama wersja w usłudze nie przeładowuje strony", (await pozostalaStara(strona)) && (await pobraniaStrony()) === przed && !(await komunikatWidoczny(strona)));
  await wydaj("wydanie-b", "zywa-b.html");
  await sygnalPowrotu(strona);
  wynik("bezczynna: nowa wersja w usłudze przeładowuje stronę", await czekajNaPobranieStrony(przed + 1));
  await poPrzeladowaniu(strona);
  wynik("bezczynna: po przeładowaniu działa nowa wersja strony", (await wersjaStrony(strona)) === "wydanie-b" && !(await pozostalaStara(strona)));
  wynik("bezczynna: trasa (adres #/…) zostaje ta sama, a użytkownik zalogowany", (await hash(strona)) === trasa && /Bieżący|Dane nieaktualne/.test(await strona.locator("#stan-polaczenia").innerText()));
  wynik("bezczynna: komunikat o nowej wersji nie jest widoczny po przeładowaniu", !(await komunikatWidoczny(strona)));
  await pauza(4000);
  wynik("bezczynna: po przejściu na nową wersję nie ma kolejnych przeładowań", (await pobraniaStrony()) === przed + 1, String(await pobraniaStrony()) + " zamiast " + (przed + 1));
  wynik("bezczynna: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Brak pętli przeładowań ---------- */

async function scenariuszBezPetli(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  const przed = await pobraniaStrony();
  // Usługa podaje wersję c, ale serwuje stronę nadal ze starą wersją (np. proxy trzyma stary plik): jedna próba, potem tylko komunikat.
  await wydaj("wydanie-c", "zywa-a.html");
  await sygnalPowrotu(strona);
  wynik("pętla: pierwsze przeładowanie następuje", await czekajNaPobranieStrony(przed + 1));
  await poPrzeladowaniu(strona);
  await pauza(4500);
  wynik("pętla: strona nadal ze starą wersją nie przeładowuje się w kółko", (await pobraniaStrony()) === przed + 1, String(await pobraniaStrony()) + " zamiast " + (przed + 1));
  wynik("pętla: zostaje komunikat z przyciskiem „Odśwież teraz”", (await komunikatWidoczny(strona)) && /Jest nowa wersja programu/.test(await strona.locator("#nowa-wersja").innerText()) && await strona.getByRole("button", { name: "Odśwież teraz" }).isVisible());
  await strona.getByRole("button", { name: "Odśwież teraz" }).click();
  wynik("pętla: przycisk przeładowuje stronę mimo wcześniejszej próby", await czekajNaPobranieStrony(przed + 2));
  await poPrzeladowaniu(strona);
  await wydaj("wydanie-d", "zywa-b.html");
  await sygnalPowrotu(strona);
  wynik("pętla: kolejne wydanie ma własną próbę samoczynnego przeładowania", await czekajNaPobranieStrony(przed + 3));
  await poPrzeladowaniu(strona);
  wynik("pętla: strona wskazana przez usługę ma już nową wersję i komunikat znika", (await wersjaStrony(strona)) === "wydanie-b" && (await pobraniaStrony()) === przed + 3, String(await wersjaStrony(strona)));
  wynik("pętla: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Czynności, których nie wolno przerwać ---------- */

// Nowa wersja pojawia się w trakcie czynności: przez kilka sekund strona się nie przeładowuje i pokazuje komunikat.
async function zablokowana(strona, nazwa) {
  const przed = await pobraniaStrony();
  await wydaj("wydanie-b", "zywa-b.html");
  await sygnalPowrotu(strona);
  await pauza(3500);
  wynik(nazwa + ": strona się nie przeładowuje", (await pozostalaStara(strona)) && (await pobraniaStrony()) === przed, String(await pobraniaStrony()) + " zamiast " + przed);
  wynik(nazwa + ": jest komunikat „Jest nowa wersja programu” z przyciskiem", (await komunikatWidoczny(strona)) && /Jest nowa wersja programu/.test(await strona.locator("#nowa-wersja").innerText()) && await strona.locator("#nowa-wersja-odswiez").isVisible());
  return przed;
}
async function przeladowanoPo(strona, nazwa, przed) {
  wynik(nazwa + ": po zakończeniu czynności strona przeładowuje się sama", await czekajNaPobranieStrony(przed + 1, 8000));
  await poPrzeladowaniu(strona);
  wynik(nazwa + ": działa nowa wersja, a komunikat zniknął", (await wersjaStrony(strona)) === "wydanie-b" && !(await komunikatWidoczny(strona)));
}

async function scenariuszEdytora(przegladarka) {
  await ustaw();
  const trasa = "/#/serwer/" + SERWER + "/pliki/" + encodeURIComponent("/etc");
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa });
  await strona.locator("tr[data-row]").first().waitFor({ timeout: 8000 });
  await strona.locator('tr[data-row="hosts"] [data-akcja="more"]').click();
  await strona.locator('tr[data-row="hosts"] [role="menuitem"][data-akcja="edit"]').click();
  await strona.locator(".cm-content").waitFor({ timeout: 8000 });
  await strona.locator(".cm-content").click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("10.77.0.2 nexus");
  await strona.locator(".editor-niezapisane").waitFor({ timeout: 4000 });
  await strona.evaluate(() => { window.__stara = true; });
  const trasaEdycji = await hash(strona);
  const przed = await zablokowana(strona, "edytor");
  wynik("edytor: niezapisany tekst jest nietknięty", /10\.77\.0\.2 nexus/.test(await strona.locator(".cm-line").evaluateAll((w) => w.map((x) => x.textContent).join("\n"))));
  await strona.keyboard.press("Control+s");
  // Zapis jest czynnością z potwierdzeniem (okno confirm): różnice, hasło dla pliku w /etc i dopiero „Zapisz”.
  await strona.locator("#okno-potwierdzenia[open] [data-confirm=password-input]").fill("haslo-testowe-1234");
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  await przeladowanoPo(strona, "edytor", przed);
  wynik("edytor: trasa edycji zostaje ta sama", (await hash(strona)) === trasaEdycji);
  wynik("edytor: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOkna(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "/#/serwer/" + SERWER + "/uslugi/danaco-nexus-api.service" });
  await strona.locator(".action-panel button", { hasText: "Uruchom ponownie" }).click();
  await strona.locator("#okno-akcji[open]").waitFor({ timeout: 8000 });
  const przed = await zablokowana(strona, "okno");
  wynik("okno: okno potwierdzenia zostaje otwarte", await strona.locator("#okno-akcji[open]").count() === 1);
  await strona.keyboard.press("Escape");
  await przeladowanoPo(strona, "okno", przed);
  wynik("okno: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszTerminala(przegladarka) {
  await ustaw();
  const adres = `#/serwer/${SERWER}/terminal`;
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: `/#/serwer/${SERWER}` });
  await strona.locator('.naglowek-strony-akcje [data-akcja="more"]').click();
  await strona.locator(`a[href="${adres}"]`).click();
  await strona.waitForFunction(() => /Połączono/.test((document.querySelector('[data-terminal="state"] .badge') || {}).textContent || ""), null, { timeout: 10000 });
  await strona.evaluate(() => { window.__stara = true; });
  const przed = await zablokowana(strona, "terminal");
  wynik("terminal: powłoka nadal działa", /Połączono/.test(await strona.locator('[data-terminal="state"] .badge').innerText()));
  await strona.keyboard.type("exit");
  await strona.keyboard.press("Enter");
  await strona.waitForFunction(() => /Zamknięty/.test((document.querySelector('[data-terminal="state"] .badge') || {}).textContent || ""), null, { timeout: 10000 });
  await przeladowanoPo(strona, "terminal", przed);
  wynik("terminal: trasa zostaje ta sama", (await hash(strona)) === adres);
  wynik("terminal: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszRozmowyZAsystentem(przegladarka) {
  await ustaw({ asystent_odpowiedz: "dluga" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: `/#/serwer/${SERWER}/uslugi` });
  await strona.locator("#przycisk-asystent").click();
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  await strona.locator("#asystent-pole").fill("Opisz stan");
  await strona.keyboard.press("Enter");
  await strona.locator("[data-asystent-zatrzymaj]:visible").waitFor({ timeout: 5000 });
  const przed = await zablokowana(strona, "asystent (odpowiedź w toku)");
  await strona.locator("[data-asystent-zatrzymaj]:visible").click();
  await strona.locator("[data-asystent-wyslij]:visible").waitFor({ timeout: 5000 });
  // Rozmowa jest zapamiętana w usłudze (pamięć rozmów włączona), więc po zakończonej odpowiedzi nie wstrzymuje przeładowania: wraca po nim w panelu.
  // Dawniej otwarta rozmowa blokowała je na stałe i właściciel widział tylko mały komunikat (zgłoszenie 14.10: „nie działa aktualizacja po wydaniu”).
  await przeladowanoPo(strona, "asystent (rozmowa zapamiętana, odpowiedź zakończona)", przed);
  wynik("asystent: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszRozmowyGlosowej(przegladarka) {
  await ustaw({ asystent_tekst: "Jak się ma serwer?" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, { mikrofon: true, widokAsystenta: "okno" });
  const mikrofon = strona.locator("#asystent-glos-okna");
  await mikrofon.waitFor({ state: "visible" });
  await mikrofon.click();
  await strona.waitForFunction(() => !!document.querySelector("#asystent-okno").getAttribute("data-faza"), null, { timeout: 10000 });
  const przed = await zablokowana(strona, "asystent (rozmowa głosowa)");
  await mikrofon.click();
  await strona.waitForFunction(() => !document.querySelector("#asystent-okno").getAttribute("data-faza"), null, { timeout: 15000 });
  await przeladowanoPo(strona, "asystent głosowy", przed);
  wynik("asystent głosowy: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszPytaniaWPasku(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { widokAsystenta: "pasek" });
  const pole = strona.locator("#asystent-pole-pasek");
  await pole.waitFor({ state: "visible" });
  await pole.fill("Pytanie jeszcze niewysłane");
  await pole.evaluate((e) => e.blur());
  const przed = await zablokowana(strona, "pasek asystenta (niewysłane pytanie bez fokusu)");
  await pole.fill("");
  await pole.evaluate((e) => e.blur());
  await przeladowanoPo(strona, "pasek asystenta", przed);
  wynik("pasek asystenta: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Powrót na pierwszy plan i service worker ---------- */

async function sprawdzPowrot(przegladarka, opis, wyzwol, oczekujeZdrowia) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.evaluate(() => navigator.serviceWorker.ready);
  const przed = await pobraniaStrony();
  await pauza(2400);
  await wydaj("wydanie-b", "zywa-b.html");
  const zdrowiePrzed = await zdrowie();
  const skryptPrzed = await pobraniaSkryptu();
  // Jak w `sygnalPowrotu`: zdarzenie w osobnym zadaniu strony, bo przeładowanie, które wywoła, nie może przerwać `evaluate`.
  await strona.evaluate(`setTimeout(${wyzwol}, 0)`);
  if (oczekujeZdrowia) {
    wynik(opis + ": uruchamia sprawdzenie wersji i przeładowanie", await czekajNaPobranieStrony(przed + 1, 6000) && (await zdrowie()) > zdrowiePrzed);
    await czekajNa(async () => (await pobraniaSkryptu()) > skryptPrzed, 6000);
    wynik(opis + ": odświeża skrypt service workera", (await pobraniaSkryptu()) > skryptPrzed, String(await pobraniaSkryptu()) + " po " + skryptPrzed);
  } else {
    await pauza(1500);
    wynik(opis + ": nie uruchamia sprawdzenia", (await zdrowie()) === zdrowiePrzed && (await pobraniaStrony()) === przed);
  }
  wynik(opis + ": brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}
async function scenariuszPowrotuNaPierwszyPlan(przegladarka) {
  await sprawdzPowrot(przegladarka, "powrót: widoczność karty", () => {
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "hidden" });
    document.dispatchEvent(new Event("visibilitychange"));
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "visible" });
    document.dispatchEvent(new Event("visibilitychange"));
  }, true);
  await sprawdzPowrot(przegladarka, "powrót: ukrycie karty", () => {
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "hidden" });
    document.dispatchEvent(new Event("visibilitychange"));
  }, false);
  await sprawdzPowrot(przegladarka, "powrót: pageshow z pamięci podręcznej", () => window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true })), true);
  await sprawdzPowrot(przegladarka, "powrót: zwykły pageshow", () => window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: false })), false);
  await sprawdzPowrot(przegladarka, "powrót: focus okna", () => window.dispatchEvent(new Event("focus")), true);
}

async function scenariuszSkryptuAplikacji(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  const rejestracja = await strona.evaluate(async () => { const r = await navigator.serviceWorker.ready; return { zakres: r.scope, bufor: r.updateViaCache }; });
  wynik("service worker: rejestracja bez pamięci podręcznej skryptu (updateViaCache none)", rejestracja.bufor === "none" && rejestracja.zakres === STUB + "/", JSON.stringify(rejestracja));
  const przed = await pobraniaStronyPoRejestracji(strona);
  await wydaj("wydanie-b", "zywa-b.html");
  await sygnalPowrotu(strona);
  wynik("service worker: wykrycie nowej wersji odświeża skrypt i przeładowuje stronę", await czekajNaPobranieStrony(przed + 1, 8000));
  await poPrzeladowaniu(strona);
  await strona.evaluate(() => navigator.serviceWorker.ready);
  await pauza(4000);
  const po = await strona.evaluate(async () => { const r = await navigator.serviceWorker.ready; return { aktywny: !!r.active, kontroler: !!navigator.serviceWorker.controller }; });
  wynik("service worker: po aktualizacji skrypt jest aktywny i przejmuje stronę", po.aktywny && po.kontroler, JSON.stringify(po));
  wynik("service worker: zmiana kontrolera nie powoduje pętli przeładowań", (await pobraniaStrony()) === przed + 1, String(await pobraniaStrony()) + " zamiast " + (przed + 1));
  wynik("service worker: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}
async function pobraniaStronyPoRejestracji(strona) {
  await strona.evaluate(() => navigator.serviceWorker.ready);
  return pobraniaStrony();
}

/* ---------- Powiadomienia: przetrwanie aktualizacji i propozycja po instalacji ---------- */

const listaUrzadzen = async () => (await (await fetch(STUB + "/api/profil/powiadomienia")).json()).urzadzenia;
const propozycjaWidoczna = (strona) => strona.evaluate(() => !document.querySelector("#propozycja-powiadomien").hidden);

async function scenariuszPowiadomienPoAktualizacji(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { push: true, aplikacja: true });
  await strona.locator("#propozycja-powiadomien").waitFor({ state: "visible", timeout: 10000 });
  wynik("propozycja: zainstalowana aplikacja pyta o powiadomienia", /Włączyć powiadomienia o alarmach na tym urządzeniu\?/.test(await strona.locator("#propozycja-powiadomien").innerText()) && await strona.getByRole("button", { name: "Włącz" }).isVisible() && await strona.getByRole("button", { name: "Nie teraz" }).isVisible());
  await strona.getByRole("button", { name: "Włącz" }).click();
  // „Włącz” otwiera okno potwierdzenia (ryzyko, „Czy da się cofnąć”); subskrypcja idzie do usługi dopiero po potwierdzeniu.
  await strona.locator("#okno-potwierdzenia").waitFor({ state: "visible", timeout: 5000 });
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
  await strona.waitForFunction(() => /Powiadomienia włączone na tym urządzeniu/.test(document.querySelector("#powiadomienia").textContent), null, { timeout: 8000 });
  const zapis = (await licznik()).subskrypcja;
  wynik("propozycja: „Włącz” wysyła subskrypcję do usługi i zamyka propozycję", !!zapis && zapis.subskrypcja.endpoint.startsWith("https://fcm.googleapis.com/") && !(await propozycjaWidoczna(strona)));
  wynik("propozycja: urządzenie jest na liście usługi", (await listaUrzadzen()).length === 1);
  await strona.evaluate(() => navigator.serviceWorker.ready);
  const przed = await pobraniaStrony();
  await wydaj("wydanie-b", "zywa-b.html");
  await sygnalPowrotu(strona);
  wynik("powiadomienia: aktualizacja przeładowuje stronę", await czekajNaPobranieStrony(przed + 1));
  await poPrzeladowaniu(strona);
  await pauza(2500);
  const po = await strona.evaluate(async () => { const r = await navigator.serviceWorker.ready; const s = await r.pushManager.getSubscription(); return { subskrypcja: !!s, zakres: r.scope }; });
  const l = await licznik();
  wynik("powiadomienia: subskrypcja przeglądarki przetrwała aktualizację", po.subskrypcja && po.zakres === STUB + "/", JSON.stringify(po));
  wynik("powiadomienia: aktualizacja nie usunęła urządzenia z usługi", (await listaUrzadzen()).length === 1 && !l.usunietePowiadomienia);
  wynik("powiadomienia: po aktualizacji strona nie pyta ponownie", !(await propozycjaWidoczna(strona)));
  wynik("powiadomienia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszPropozycji(przegladarka) {
  await ustaw();
  let otwarta = await otworz(przegladarka, { push: true });
  await pauza(2500);
  wynik("propozycja: zwykła karta przeglądarki nie pyta o powiadomienia", !(await propozycjaWidoczna(otwarta.strona)));
  await otwarta.kontekst.close();

  otwarta = await otworz(przegladarka, { push: true, aplikacja: true, uprawnienie: "denied" });
  await pauza(2500);
  wynik("propozycja: zablokowane powiadomienia nie wywołują pytania", !(await propozycjaWidoczna(otwarta.strona)));
  await otwarta.kontekst.close();

  otwarta = await otworz(przegladarka, { push: true, aplikacja: true });
  const { strona } = otwarta;
  await strona.locator("#propozycja-powiadomien").waitFor({ state: "visible", timeout: 10000 });
  await strona.getByRole("button", { name: "Nie teraz" }).click();
  wynik("propozycja: „Nie teraz” zamyka pytanie i nic nie wysyła", !(await propozycjaWidoczna(strona)) && !(await licznik()).subskrypcja);
  await strona.reload();
  await naZywo(strona);
  await pauza(2500);
  wynik("propozycja: po odmowie pytanie nie wraca przy następnym uruchomieniu", !(await propozycjaWidoczna(strona)) && (await strona.evaluate((k) => localStorage.getItem(k), KLUCZ_PROPOZYCJI)) === "nie");
  await strona.evaluate(() => window.dispatchEvent(new Event("appinstalled")));
  wynik("propozycja: ponowna instalacja aplikacji czyści odmowę", (await strona.evaluate((k) => localStorage.getItem(k), KLUCZ_PROPOZYCJI)) === null);
  await strona.reload();
  await naZywo(strona);
  await strona.locator("#propozycja-powiadomien").waitFor({ state: "visible", timeout: 10000 });
  wynik("propozycja: po ponownej instalacji pytanie pojawia się znowu", true);
  wynik("propozycja: brak błędów skryptu", otwarta.bledy.length === 0, JSON.stringify(otwarta.bledy));
  await otwarta.kontekst.close();
}

async function czekajNaSerwerProbny() {
  for (let proba = 0; proba < 50; proba += 1) {
    try {
      await licznik();
      return;
    } catch {
      await pauza(100);
    }
  }
  throw new Error("Serwer próbny API nie odpowiedział w ciągu 5 sekund.");
}

(async () => {
  let przegladarka;
  try {
    przegladarka = await chromium.launch({ args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] });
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
    const wszystkie = { scenariuszBezczynnej, scenariuszBezPetli, scenariuszEdytora, scenariuszOkna, scenariuszTerminala, scenariuszRozmowyZAsystentem, scenariuszRozmowyGlosowej, scenariuszPytaniaWPasku, scenariuszPowrotuNaPierwszyPlan, scenariuszSkryptuAplikacji, scenariuszPowiadomienPoAktualizacji, scenariuszPropozycji };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_stan", JSON.parse(require("fs").readFileSync(path.join(katalog, "stan.json"), "utf8")));
      const poczatek = performance.now();
      try {
        await scenariusz(przegladarka);
      } catch (blad) {
        wynik(nazwa + ": scenariusz przerwany wyjątkiem", false, String(blad.stack).split("\n").slice(0, 8).join(" / "));
      }
      console.log(`CZAS  ${nazwa} ${((performance.now() - poczatek) / 1000).toFixed(1)} s`);
    }
  } finally {
    await przegladarka.close();
    serwerProbny.kill();
  }
  process.exitCode = nieudane ? 1 : 0;
})();
