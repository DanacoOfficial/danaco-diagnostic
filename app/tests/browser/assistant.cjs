// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze asystenta AI w prawdziwej przeglądarce na serwerze próbnym API: panel boczny, jeden pływający pasek (pole pytania, menu „+”, załączniki, dyktowanie,
// rozmowa głosowa), okno głosowe z kontekstem, przeciąganie, klawiatura, 400 / 1366 / 1920 px i dostępność. Scenariusze rozmowy głosowej leżą w assistant-voice.cjs.
// Uruchomienie: node assistant.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
// DANACO_ZRZUTY wskazuje katalog na zrzuty ekranu, DANACO_SCENARIUSZE listę scenariuszy do uruchomienia (po przecinku).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const p = require("./assistant-helpers.cjs");
const glos = require("./assistant-voice.cjs");
const pasekWierzch = require("./assistant-top-bar.cjs");
const ustawienia = require("./assistant-settings.cjs");

const { wynik, licznik, ustaw, pauza, zrzut, zrodloAxe, naruszeniaAxe, otworz, czekajNaOdpowiedz, czekajNaFaze, czekajNaKoniecFazy, ramka, srodek, wierszeKontekstu, liczbaZ, przecinaSie, widocznaForma } = p;
const { KLUCZ_USTAWIEN, POLE_PASKA, PASEK, PIGULKA, GLOS_PASKA, GLOS_PIGULKI, GLOS_OKNA, STOP_OKNA, DYKTUJ_PASKA, PLUS_PASKA } = p;
const KOD_BRAK_PRZEGLADARKI = 3;
const [, , katalog, port, gniazdo] = process.argv;

const stanUkladu = (strona) => strona.evaluate(() => ({
  panel: !document.querySelector("#asystent-panel").hidden, karta: !document.querySelector("#asystent-karta").hidden,
  pasek: !document.querySelector("#asystent-pasek").hidden, pigulka: !document.querySelector("#asystent-pasek-zwiniety").hidden,
  nacisk: document.querySelector("#przycisk-asystent").getAttribute("aria-pressed"), dopelnienie: Math.round(parseFloat(getComputedStyle(document.body).paddingRight)),
}));
const zapisane = (strona) => strona.evaluate((k) => JSON.parse(localStorage.getItem(k)), KLUCZ_USTAWIEN);

/* ---------- Jedna pływająca forma: pasek z polem pytania, menu „+”, dyktowaniem i rozmową głosową; zwijany do pigułki ---------- */

async function scenariuszJednejFormy(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await strona.locator(PASEK).waitFor({ state: "visible", timeout: 8000 });
  const stare = await strona.evaluate(() => ({
    znaczek: !!document.querySelector("#asystent-przycisk-znaczka, .assistant-znaczek-przycisk, .assistant-faza, .znak-babelek, .znak-iskra"),
    symbol: !!document.querySelector("#i-asystent, #i-asystent-znak, #i-znaczek"),
    przycisk: document.querySelector("#przycisk-asystent use").getAttribute("href"),
    widoczne: Array.from(document.querySelectorAll("#asystent-okno > *")).filter((e) => !e.hidden && e.getClientRects().length).map((e) => e.id),
  }));
  wynik("forma: gwiazdka w dymku jest usunięta (ani element, ani symbol), a przycisk w nagłówku ma ikonę paska", !stare.znaczek && !stare.symbol && stare.przycisk === "#i-pasek-asystenta", JSON.stringify(stare));
  wynik("forma: na ekranie jest jedna pływająca forma, domyślnie rozwinięty pasek", JSON.stringify(stare.widoczne) === JSON.stringify(["asystent-pasek"]), JSON.stringify(stare.widoczne));
  const elementy = await strona.evaluate(() => Array.from(document.querySelectorAll("#asystent-pasek button, #asystent-pasek textarea")).filter((e) => !e.hidden && e.getClientRects().length).map((e) => e.getAttribute("aria-label") || e.getAttribute("placeholder")));
  wynik("forma: pasek ma uchwyt, menu „+”, pole, dyktowanie i rozmowę głosową, każde z nazwą", ["Przesuń pasek", "Dodatkowe funkcje", "Pytanie do asystenta", "Dyktuj pytanie", "Rozmowa głosowa"].every((n) => elementy.includes(n)), JSON.stringify(elementy));
  const ciemny = await strona.evaluate(() => { const s = getComputedStyle(document.querySelector("#asystent-pasek")); return { tlo: s.backgroundColor, promien: parseFloat(s.borderTopLeftRadius), pozycja: getComputedStyle(document.querySelector("#asystent-okno")).position }; });
  wynik("forma: pasek jest ciemną zaokrągloną pigułką, a okno stoi swobodnie (fixed)", ciemny.tlo === "rgb(19, 29, 51)" && ciemny.promien >= 20 && ciemny.pozycja === "fixed", JSON.stringify(ciemny));
  await zrzut(strona, "asystent-1366-pasek");
  const rozwiniety = await ramka(strona, PASEK);
  const okno = await strona.evaluate(() => ({ szer: innerWidth, wys: innerHeight }));
  wynik("forma: pasek stoi w prawym dolnym rogu z marginesem", Math.abs(rozwiniety.x + rozwiniety.width - (okno.szer - 16)) <= 1 && Math.abs(rozwiniety.y + rozwiniety.height - (okno.wys - 16)) <= 1, JSON.stringify(rozwiniety));
  // Zwijanie do małej pigułki: menu „+” → „Zwiń pasek”.
  await strona.locator(PLUS_PASKA).click();
  await strona.locator("#asystent-pasek [data-asystent-menu]").waitFor({ state: "visible" });
  await strona.locator("#asystent-pasek [data-asystent-menu] button", { hasText: "Zwiń pasek" }).click();
  await strona.locator(PIGULKA).waitFor({ state: "visible" });
  const pigulka = await widocznaForma(strona);
  const przyciski = await strona.evaluate(() => Array.from(document.querySelectorAll("#asystent-pasek-zwiniety button:not([hidden])")).map((b) => ({ nazwa: b.getAttribute("aria-label"), ikona: b.querySelector("use").getAttribute("href"), szer: b.getBoundingClientRect().width, wys: b.getBoundingClientRect().height })));
  wynik("forma: zwinięta pigułka poza rozmową ma dokładnie dwa przyciski, pole (ołówek) i rozmowę głosową (fala)", przyciski.length === 2 && przyciski[0].ikona === "#i-nowa" && przyciski[1].ikona === "#i-fala" && przyciski[0].nazwa === "Napisz do asystenta", JSON.stringify(przyciski));
  wynik("forma: pigułka jest mała, nadal jedna na ekranie i w tym samym rogu", pigulka.id === "asystent-pasek-zwiniety" && pigulka.width < 120 && pigulka.height < 70 && Math.abs(pigulka.right - (okno.szer - 16)) <= 1 && Math.abs(pigulka.bottom - (okno.wys - 16)) <= 1 && !(await strona.locator(PASEK).isVisible()), JSON.stringify(pigulka));
  wynik("forma: zwinięcie jest zapamiętane, a pigułka ma wciśnięty przycisk nagłówka", (await zapisane(strona)).zwiniety === true && (await stanUkladu(strona)).pigulka);
  await zrzut(strona, "asystent-1366-pigulka");
  await strona.reload();
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await strona.locator(PIGULKA).waitFor({ state: "visible", timeout: 8000 });
  wynik("forma: po odświeżeniu strony pigułka zostaje zwinięta", (await stanUkladu(strona)).pigulka);
  await strona.locator("#asystent-pasek-rozwin").click();
  await strona.locator(PASEK).waitFor({ state: "visible" });
  wynik("forma: przycisk pola w pigułce rozwija pasek i oddaje mu fokus", await strona.evaluate(() => document.activeElement && document.activeElement.id === "asystent-pole-pasek") && !(await strona.locator(PIGULKA).isVisible()));
  wynik("forma: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Pasek: wysyłanie, wielowierszowe pole, menu „+”, zaznaczenie z ekranu, nowa rozmowa, otwarcie panelu ---------- */

async function scenariuszPaska(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy, naruszeniaCsp } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await strona.locator(PASEK).waitFor({ state: "visible", timeout: 8000 });
  const pole = strona.locator(POLE_PASKA);
  const wyslij = strona.locator("#asystent-wyslij-pasek");
  wynik("pasek: przycisk wysyłania jest ukryty, gdy w polu nic nie ma", await wyslij.isHidden());
  await pole.fill("pierwszy wiersz");
  await strona.keyboard.press("Shift+Enter");
  await strona.keyboard.type("drugi wiersz");
  wynik("pasek: Shift+Enter dodaje wiersz, pole rośnie, a przycisk wysyłania się pokazuje", (await pole.inputValue()) === "pierwszy wiersz\ndrugi wiersz" && (await pole.evaluate((e) => e.getBoundingClientRect().height)) > 44 && await wyslij.isVisible());
  await pole.fill("");
  wynik("pasek: puste pole znów chowa przycisk wysyłania", await wyslij.isHidden());
  await strona.evaluate(() => {
    const el = document.createElement("p");
    el.id = "zaznaczenie-probne";
    el.textContent = "Usługa Caddy zgłasza błąd 502 przy połączeniu z aplikacją.";
    document.body.appendChild(el);
    const zakres = document.createRange();
    zakres.selectNodeContents(el);
    getSelection().removeAllRanges();
    getSelection().addRange(zakres);
  });
  await pauza(400);
  await strona.locator(PLUS_PASKA).click();
  const menu = strona.locator("#asystent-pasek [data-asystent-menu]");
  await menu.waitFor({ state: "visible" });
  const pozycje = await menu.locator("button").allInnerTexts();
  wynik("pasek: menu „+” ma tylko istniejące funkcje: plik, zaznaczenie, nowa rozmowa, panel, zwinięcie, pasek na wierzchu, ustawienia", JSON.stringify(pozycje.map((t) => t.trim())) === JSON.stringify(["Dołącz plik", "Dołącz zaznaczenie z ekranu", "Nowa rozmowa", "Otwórz panel", "Zwiń pasek", "Pasek na wierzchu", "Ustawienia asystenta"]), JSON.stringify(pozycje));
  wynik("pasek: menu jest rolą menu z pozycjami menuitem, a fokus trafia na pierwszą pozycję", (await menu.getAttribute("role")) === "menu" && (await menu.locator("button").first().getAttribute("role")) === "menuitem" && await strona.evaluate(() => document.activeElement.textContent.trim() === "Dołącz plik") && (await strona.locator(PLUS_PASKA).getAttribute("aria-expanded")) === "true");
  await strona.keyboard.press("ArrowDown");
  await strona.keyboard.press("ArrowDown");
  wynik("pasek: strzałki przechodzą po pozycjach menu", await strona.evaluate(() => document.activeElement.textContent.trim() === "Nowa rozmowa"));
  await strona.keyboard.press("Escape");
  wynik("pasek: Escape zamyka menu i oddaje fokus przyciskowi „+”", await menu.isHidden() && await strona.evaluate(() => document.activeElement.hasAttribute("data-asystent-plus")) && (await strona.locator(PLUS_PASKA).getAttribute("aria-expanded")) === "false");
  await strona.locator(PLUS_PASKA).click();
  await menu.locator("button", { hasText: "Dołącz zaznaczenie z ekranu" }).click();
  const wPolu = await pole.inputValue();
  wynik("pasek: „Dołącz zaznaczenie z ekranu” wstawia zaznaczony tekst jako cytat i zamyka menu", /^> Usługa Caddy zgłasza błąd 502/.test(wPolu) && await menu.isHidden(), wPolu);
  await strona.locator(PLUS_PASKA).click();
  await menu.waitFor({ state: "visible" });
  await strona.mouse.click(300, 300);
  wynik("pasek: kliknięcie poza menu je zamyka", await menu.isHidden());
  await pole.fill("Dlaczego Caddy się restartuje?");
  await strona.keyboard.press("Enter");
  await strona.locator("#asystent-panel").waitFor({ state: "visible", timeout: 8000 });
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  const l = (await licznik()).asystent;
  const z = l.zapytania[0] || {};
  wynik("pasek: Enter wysyła pytanie z kontekstem ekranu, a odpowiedź płynie do panelu bocznym, który otwiera się sam", z.pytanie === "Dlaczego Caddy się restartuje?" && z.glos === false && z.ekran.trasa === "#/serwer/danaco-nexus/uslugi" && (await stanUkladu(strona)).panel && !(await stanUkladu(strona)).pasek, JSON.stringify({ pytanie: z.pytanie, glos: z.glos }));
  wynik("pasek: po wysłaniu fokus jest w polu panelu, a pole paska jest puste", await strona.evaluate(() => document.activeElement && document.activeElement.id === "asystent-pole") && (await pole.inputValue()) === "");
  await strona.locator("#asystent-rozmowa button", { hasText: "Uruchom ponownie usługę" }).waitFor();
  await strona.locator("button[aria-label='Zamknij panel']").click();
  const s = await stanUkladu(strona);
  wynik("pasek: zamknięcie panelu wraca do paska, a nie do osobnego znaczka", s.pasek && !s.panel && await strona.evaluate(() => document.activeElement && document.activeElement.id === "asystent-pole-pasek"), JSON.stringify(s));
  await strona.locator(PLUS_PASKA).click();
  await menu.locator("button", { hasText: "Nowa rozmowa" }).click();
  await strona.locator(PLUS_PASKA).click();
  await menu.locator("button", { hasText: "Otwórz panel" }).click();
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  wynik("pasek: „Nowa rozmowa” czyści historię, a „Otwórz panel” otwiera panel", /Zapytaj o stan serwerów/.test(await strona.locator("#asystent-rozmowa").innerText()));
  await strona.locator("#asystent-pole").fill("Drugie pytanie po nowej rozmowie");
  await strona.keyboard.press("Enter");
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  const l2 = (await licznik()).asystent;
  wynik("pasek: nowa rozmowa nie niesie identyfikatora poprzedniej", l2.zapytania.length === 2 && !l2.zapytania[1].rozmowa, JSON.stringify(l2.zapytania.map((q) => q.rozmowa)));
  await zrzut(strona, "asystent-1366-pasek-panel");
  wynik("pasek: brak błędów skryptu i naruszeń polityki treści", bledy.length === 0 && naruszeniaCsp.length === 0, JSON.stringify(bledy.concat(naruszeniaCsp)));
  await kontekst.close();
}

/* ---------- Załączniki: wybór pliku, walidacja, wysyłka do rozmowy, usuwanie, odesłanie w pytaniu ---------- */

async function scenariuszZalacznikow(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.locator(PASEK).waitFor({ state: "visible", timeout: 8000 });
  const wejscie = strona.locator("#asystent-plik-wejscie");
  const akcept = await wejscie.getAttribute("accept");
  wynik("załączniki: wybór pliku ogranicza typy do obrazów i plików tekstowych", /\.png/.test(akcept) && /\.log/.test(akcept) && /\.json/.test(akcept) && !/\.exe/.test(akcept), akcept);
  const wybor = strona.waitForEvent("filechooser");
  await strona.locator(PLUS_PASKA).click();
  await strona.locator("#asystent-pasek [data-asystent-menu] button", { hasText: "Dołącz plik" }).click();
  const okno = await wybor;
  wynik("załączniki: „Dołącz plik” otwiera systemowy wybór pliku (wielu naraz)", okno.isMultiple());
  await okno.setFiles([{ name: "dziennik błędów.log", mimeType: "text/plain", buffer: Buffer.from("Blad: brak miejsca\n") }, { name: "zrzut.png", mimeType: "image/png", buffer: Buffer.from("\x89PNG\r\n\x1a\n0000", "binary") }]);
  await strona.waitForFunction(() => document.querySelectorAll("#asystent-pasek [data-zalacznik][data-stan=gotowy]").length === 2, null, { timeout: 5000 });
  const nazwy = await strona.locator("#asystent-pasek [data-zalacznik-nazwa]").allInnerTexts();
  wynik("załączniki: pliki widać jako znaczniki z nazwami, a przycisk wysyłania pojawia się mimo pustego pola", nazwy.length === 2 && /dziennik błędów\.log/.test(nazwy[0]) && /zrzut\.png/.test(nazwy[1]) && await strona.locator("#asystent-wyslij-pasek").isVisible(), JSON.stringify(nazwy));
  let l = (await licznik()).asystent;
  wynik("załączniki: pliki idą do usługi osobnym żądaniem z nazwą w adresie i bez zmiany treści", l.pliki.length === 2 && l.pliki[0].nazwa === "dziennik błędów.log" && l.pliki[0].rozmiar === Buffer.byteLength("Blad: brak miejsca\n") && l.pliki[1].typ === "image/png", JSON.stringify(l.pliki));
  wynik("załączniki: drugi plik niesie identyfikator rozmowy założonej przy pierwszym", l.pliki[0].rozmowa === null && l.pliki[1].rozmowa === "0123456789abcdef", JSON.stringify(l.pliki.map((f) => f.rozmowa)));
  await strona.locator("#asystent-pasek [data-zalacznik] button").nth(1).click();
  wynik("załączniki: przycisk „Usuń załącznik” zdejmuje plik z pytania", (await strona.locator("#asystent-pasek [data-zalacznik]").count()) === 1 && await strona.evaluate(() => document.querySelector("#asystent-pasek [data-zalacznik] button").getAttribute("aria-label") === "Usuń załącznik dziennik błędów.log"));
  const odrzucone = [["program.exe", "application/octet-stream", "MZ"], ["pusty.txt", "text/plain", ""], ["duzy.log", "text/plain", "x".repeat(1000001)]];
  await wejscie.setInputFiles(odrzucone.map(([name, mimeType, tresc]) => ({ name, mimeType, buffer: Buffer.from(tresc) })));
  await strona.waitForFunction(() => document.querySelectorAll("#powiadomienia .notification").length >= 3, null, { timeout: 5000 });
  const komunikaty = await strona.locator("#powiadomienia .notification").allInnerTexts();
  wynik("załączniki: typ niedozwolony, pusty i za duży plik są odrzucane na stronie z czytelnym powodem", /obrazy \(PNG/.test(komunikaty.join(" ")) && /jest pusty/.test(komunikaty.join(" ")) && /za duży/.test(komunikaty.join(" ")) && (await licznik()).asystent.pliki.length === 2, JSON.stringify(komunikaty));
  wynik("załączniki: odrzucone pliki nie zostają w pytaniu", (await strona.locator("#asystent-pasek [data-zalacznik]").count()) === 1);
  await ustaw({ asystent_plik: "za-duzy" });
  const plikow = async () => ((await licznik()).asystent || { pliki: [] }).pliki.length;
  const przed413 = await plikow();
  await wejscie.setInputFiles({ name: "inny.log", mimeType: "text/plain", buffer: Buffer.from("x") });
  for (let i = 0; i < 50 && (await plikow()) === przed413; i += 1) await pauza(100);
  await pauza(400);
  wynik("załączniki: odmowa usługi (413) usuwa znacznik i pokazuje komunikat po polsku", (await strona.locator("#asystent-pasek [data-zalacznik]").count()) === 1, await strona.locator("#powiadomienia").innerText());
  await ustaw();
  await strona.locator(POLE_PASKA).fill("Co jest w pliku?");
  await strona.keyboard.press("Enter");
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  l = (await licznik()).asystent;
  wynik("załączniki: pytanie wymienia przesłane pliki po nazwach z usługi", JSON.stringify(l.zapytania[0].zalaczniki) === JSON.stringify(["01-dziennik_b_d_w.log"]) && l.zapytania[0].rozmowa === "0123456789abcdef", JSON.stringify({ zalaczniki: l.zapytania[0].zalaczniki, rozmowa: l.zapytania[0].rozmowa }));
  wynik("załączniki: wiadomość w rozmowie pokazuje, które pliki dołączono, a znaczniki znikają", /Załączniki: dziennik błędów\.log/.test(await strona.locator("#asystent-rozmowa").innerText()) && (await strona.locator("[data-zalacznik]").count()) === 0);
  // Panel boczny też ma „+”, ale tylko z załącznikiem i zaznaczeniem.
  await strona.locator("#asystent-formularz [data-asystent-plus]").click();
  const pozycjePanelu = await strona.locator("#asystent-formularz [data-asystent-menu] button").allInnerTexts();
  wynik("załączniki: panel ma w menu „+” tylko dołączanie pliku i zaznaczenia", JSON.stringify(pozycjePanelu.map((t) => t.trim())) === JSON.stringify(["Dołącz plik", "Dołącz zaznaczenie z ekranu"]), JSON.stringify(pozycjePanelu));
  await strona.keyboard.press("Escape");
  await strona.locator("#asystent-formularz [data-asystent-menu]").waitFor({ state: "hidden" });
  const panelWejscie = strona.locator("#asystent-plik-wejscie");
  await panelWejscie.setInputFiles({ name: "stan.json", mimeType: "application/json", buffer: Buffer.from("{}") });
  await strona.waitForFunction(() => document.querySelectorAll("#asystent-formularz [data-zalacznik][data-stan=gotowy]").length === 1, null, { timeout: 5000 });
  wynik("załączniki: w panelu plik też trafia do rozmowy z jej identyfikatorem", (await licznik()).asystent.pliki.at(-1).rozmowa === "0123456789abcdef");
  wynik("załączniki: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Dyktowanie: mowa na tekst w polu, bez rozmowy głosowej i bez wysyłania ---------- */

async function scenariuszDyktowania(przegladarka) {
  await ustaw({ asystent_tekst: "Sprawdź dyski na serwerze danaco-server" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.locator(PASEK).waitFor({ state: "visible", timeout: 8000 });
  const dyktuj = strona.locator(DYKTUJ_PASKA);
  const pole = strona.locator(POLE_PASKA);
  wynik("dyktowanie: przycisk w polu ma nazwę i opis, że tekst można poprawić przed wysłaniem", (await dyktuj.getAttribute("aria-label")) === "Dyktuj pytanie" && /możesz go poprawić/.test(await dyktuj.getAttribute("data-opis")) && (await dyktuj.getAttribute("aria-pressed")) === "false");
  await pole.fill("Na początek:");
  await dyktuj.click();
  await strona.waitForFunction(() => document.querySelector("#asystent-pasek [data-asystent-dyktuj]").getAttribute("aria-pressed") === "true");
  wynik("dyktowanie: w trakcie nagrywania przycisk jest wciśnięty i opisuje zakończenie, a rozmowa głosowa jest wyłączona", (await dyktuj.getAttribute("aria-label")) === "Zakończ dyktowanie" && (await strona.locator(GLOS_PASKA).getAttribute("aria-disabled")) === "true");
  await zrzut(strona, "asystent-1366-pasek-dyktowanie");
  await strona.evaluate(() => window.__mikrofon.mow(1500));
  await pauza(1700);
  await dyktuj.click();
  await strona.waitForFunction(() => document.querySelector("#asystent-pole-pasek").value.length > 15, null, { timeout: 8000 });
  const l = (await licznik()).asystent;
  wynik("dyktowanie: rozpoznany tekst jest dopisany do tego, co było w polu, i niczego nie wysyła", (await pole.inputValue()) === "Na początek: Sprawdź dyski na serwerze danaco-server" && l.zapytania.length === 0 && l.rozpoznane.length === 1, await pole.inputValue());
  wynik("dyktowanie: po rozpoznaniu pole ma fokus, a przycisk wraca do spoczynku i mikrofon jest zwolniony", await strona.evaluate(() => document.activeElement.id === "asystent-pole-pasek" && document.querySelector("#asystent-pasek [data-asystent-dyktuj]").getAttribute("aria-pressed") === "false" && window.__mikrofon.otwarte === 0));
  await pole.fill(`${await pole.inputValue()} i jeszcze logi`);
  await strona.keyboard.press("Enter");
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  wynik("dyktowanie: tekst po poprawce wysyła się jak zwykłe pytanie (nie głosowe)", (await licznik()).asystent.zapytania[0].pytanie === "Na początek: Sprawdź dyski na serwerze danaco-server i jeszcze logi" && (await licznik()).asystent.zapytania[0].glos === false);
  await strona.locator("button[aria-label='Zamknij panel']").click();
  await strona.evaluate(() => { window.__mikrofon.odmowa = "NotAllowedError"; });
  await dyktuj.click();
  await strona.waitForFunction(() => /Brak zgody na mikrofon/.test(document.querySelector("#powiadomienia").textContent), null, { timeout: 5000 });
  wynik("dyktowanie: brak zgody na mikrofon daje komunikat po polsku, a przycisk wraca do spoczynku", (await dyktuj.getAttribute("aria-pressed")) === "false");
  await strona.evaluate(() => { window.__mikrofon.odmowa = null; });
  await dyktuj.click();
  await pauza(300);
  await dyktuj.click();
  await pauza(500);
  wynik("dyktowanie: stuknięcie bez wypowiedzi nie wysyła nagrania do rozpoznania", (await licznik()).asystent.rozpoznane.length === 1);
  wynik("dyktowanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Panel boczny: rozmowa tekstowa, Markdown, kontekst ekranu, propozycja naprawy ---------- */

async function scenariuszPanelu(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy, naruszeniaCsp } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await strona.locator(PASEK).waitFor({ timeout: 8000 });
  wynik("panel: po zalogowaniu widać tylko pasek, bez panelu i okna głosowego", (await stanUkladu(strona)).pasek && !(await stanUkladu(strona)).panel && !(await stanUkladu(strona)).karta);
  wynik("panel: przycisk w nagłówku jest widoczny i ma opis", await strona.locator("#przycisk-asystent").isVisible() && (await strona.locator("#przycisk-asystent").getAttribute("data-opis")).length > 20);
  await strona.locator("#przycisk-asystent").click();
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  await strona.evaluate(() => new Promise((gotowe) => {
    const el = document.createElement("p");
    el.id = "sekret-probny";
    el.textContent = "Bearer abcdefghijklmnop123456 oraz password=tajnehaslo123";
    document.body.appendChild(el);
    const zakres = document.createRange();
    zakres.selectNodeContents(el);
    document.addEventListener("selectionchange", () => setTimeout(gotowe, 0), { once: true });
    getSelection().removeAllRanges();
    getSelection().addRange(zakres);
  }));
  await strona.locator("#asystent-pole").fill("Dlaczego Caddy się restartuje?");
  await strona.keyboard.press("Enter");
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  const l = (await licznik()).asystent;
  const z = l.zapytania[0] || {};
  wynik("panel: pytanie trafia do usługi z kontekstem ekranu", z.pytanie === "Dlaczego Caddy się restartuje?" && z.ekran && z.ekran.trasa === "#/serwer/danaco-nexus/uslugi" && /Usługi/.test(z.ekran.tytul) && z.ekran.tekst.length > 200, JSON.stringify({ trasa: z.ekran && z.ekran.trasa, tytul: z.ekran && z.ekran.tytul }));
  wynik("panel: pytanie niesie sesję zalogowanego", z.autoryzacja === "Bearer sesja-testowa");
  wynik("panel: zaznaczony tekst jest w kontekście, a hasła i tokeny zasłonięte", !!z.ekran.zaznaczenie && !/tajnehaslo123|abcdefghijklmnop123456/.test(z.ekran.zaznaczenie) && /•••/.test(z.ekran.zaznaczenie), z.ekran.zaznaczenie);
  const odpowiedz = strona.locator("#asystent-rozmowa");
  wynik("panel: Markdown z modelu jest bezpiecznie wyrenderowany (pogrubienie, kod, lista)", (await odpowiedz.locator("strong").innerText()) === "Caddy" && (await odpowiedz.locator("code").first().innerText()) === "4" && (await odpowiedz.locator(".assistant-tresc li").count()) === 2);
  wynik("panel: znaczniki HTML z modelu pozostają tekstem", (await odpowiedz.locator("b").count()) === 0 && /<b>to nie jest znacznik<\/b>/.test(await odpowiedz.innerText()));
  wynik("panel: częściowy blok akcji nie miga w trakcie strumienia", !/```|akcja/.test(await odpowiedz.innerText()));
  wynik("panel: kroki asystenta są dostępne po odpowiedzi", /Co sprawdziłem \(1\)/.test(await odpowiedz.innerText()));
  const przycisk = odpowiedz.locator("button", { hasText: "Uruchom ponownie usługę — danaco-nexus" });
  wynik("panel: propozycja naprawy jest przyciskiem z powodem", (await przycisk.count()) === 1 && /kilka niedawnych/.test(await odpowiedz.innerText()));
  await przycisk.click();
  await strona.locator("#okno-akcji[open]").waitFor({ timeout: 8000 });
  await strona.locator("#okno-wykonaj").waitFor({ timeout: 8000 });
  const okno = (await strona.locator("#okno-akcji").innerText()).replace(/\s+/g, " ");
  const po = await licznik();
  wynik("panel: przycisk otwiera zwykłe okno potwierdzenia naprawy", /Propozycja asystenta · danaco-nexus/i.test(okno) && /danaco-caddy/.test(okno) && po.przygotuj === 1 && po.wykonaj === 0, JSON.stringify({ przygotuj: po.przygotuj, wykonaj: po.wykonaj }));
  wynik("panel: okno pokazuje powód podany przez asystenta", /Powód podany przez asystenta/.test(okno));
  await strona.keyboard.press("Escape");
  wynik("panel: bez potwierdzenia nic nie zostaje wykonane", (await licznik()).wykonaj === 0);
  await zrzut(strona, "asystent-1366-panel");
  wynik("panel: brak błędów skryptu i naruszeń polityki treści", bledy.length === 0 && naruszeniaCsp.length === 0, JSON.stringify(bledy.concat(naruszeniaCsp)));
  await kontekst.close();
}

/* ---------- Panel: strumień, zatrzymanie, nowa rozmowa, szerokość ---------- */

async function scenariuszPaneluStrumien(przegladarka) {
  await ustaw({ asystent_odpowiedz: "dluga" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.locator("#przycisk-asystent").click();
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  wynik("panel: przycisk w nagłówku otwiera panel i chowa pasek", await strona.locator("#asystent-okno").isHidden() && await strona.evaluate(() => document.body.classList.contains("assistant-panel-otwarty") && document.querySelector("#przycisk-asystent").getAttribute("aria-pressed") === "true"));
  wynik("panel: panel ma szerokość 400 px i dosuwa treść strony", await strona.evaluate(() => Math.round(document.querySelector("#asystent-panel").getBoundingClientRect().width) === 400 && Math.round(parseFloat(getComputedStyle(document.body).paddingRight)) === 400));
  wynik("panel: widoczny jest wskaźnik konta i limitu", /Konto 1/.test(await strona.locator("#asystent-konto").innerText()));
  await strona.locator("#asystent-pole").fill("Opisz stan");
  await strona.keyboard.press("Enter");
  await strona.locator("[data-asystent-zatrzymaj]:visible").waitFor({ timeout: 5000 });
  await strona.waitForFunction(() => /Sprawdzam dalej 3/.test(document.querySelector("#asystent-rozmowa").textContent), null, { timeout: 5000 });
  wynik("panel: odpowiedź napływa strumieniem, a przycisk „Wyślij” ustępuje „Zatrzymaj”", await strona.locator("[data-asystent-wyslij]:visible").count() === 0);
  await strona.locator("[data-asystent-zatrzymaj]:visible").click();
  await strona.locator("[data-asystent-wyslij]:visible").waitFor({ timeout: 5000 });
  // Powiadomienie usługi i zamknięcie strumienia docierają do mocka chwilę po tym, jak strona odcięła odpowiedź.
  let po = await licznik();
  for (let i = 0; i < 30 && !(po.asystent.zatrzymano === 1 && po.asystent.przerwano >= 1); i += 1) { await pauza(100); po = await licznik(); }
  wynik("panel: „Zatrzymaj” przerywa odpowiedź i powiadamia usługę", po.asystent.zatrzymano === 1 && po.asystent.przerwano >= 1);
  wynik("panel: tekst napisany przed zatrzymaniem zostaje", /Sprawdzam dalej/.test(await strona.locator("#asystent-rozmowa").innerText()));
  await strona.locator("button[aria-label='Nowa rozmowa']").click();
  wynik("panel: „Nowa rozmowa” czyści historię", /Zapytaj o stan serwerów/.test(await strona.locator("#asystent-rozmowa").innerText()));
  await ustaw({ asystent_odpowiedz: "zajety" });
  await strona.locator("#asystent-pole").fill("Drugie pytanie");
  await strona.keyboard.press("Enter");
  await strona.waitForFunction(() => /jeszcze na poprzednie pytanie/.test(document.querySelector("#asystent-rozmowa").textContent), null, { timeout: 5000 });
  wynik("panel: odmowa „asystent zajęty” jest czytelna", /naciśnij „Zatrzymaj”/.test(await strona.locator("#asystent-rozmowa").innerText()));
  await ustaw({ asystent_odpowiedz: "blad" });
  await strona.locator("#asystent-pole").fill("Trzecie pytanie");
  await strona.keyboard.press("Enter");
  await strona.locator("#asystent-rozmowa [data-asystent-blad]", { hasText: /nie dokończył odpowiedzi/ }).waitFor({ timeout: 5000 });
  wynik("panel: błąd asystenta jest pokazany jako alert po polsku", (await strona.locator("#asystent-rozmowa [data-asystent-blad]", { hasText: /nie dokończył odpowiedzi/ }).getAttribute("role")) === "alert");
  await strona.locator("#asystent-uchwyt").focus();
  await strona.keyboard.press("ArrowLeft");
  const szerokosc = await strona.evaluate(() => Math.round(document.querySelector("#asystent-panel").getBoundingClientRect().width));
  wynik("panel: szerokość zmienia się klawiaturą i jest zapamiętana", szerokosc === 424 && (await zapisane(strona)).szerokosc === 424, String(szerokosc));
  const uchwyt = await strona.locator("#asystent-uchwyt").boundingBox();
  await strona.mouse.move(uchwyt.x + 6, uchwyt.y + 200);
  await strona.mouse.down();
  await strona.mouse.move(uchwyt.x - 94, uchwyt.y + 200, { steps: 6 });
  await strona.mouse.up();
  wynik("panel: szerokość zmienia się też przeciągnięciem", await strona.evaluate(() => Math.round(document.querySelector("#asystent-panel").getBoundingClientRect().width)) === 524);
  await strona.locator("#asystent-pole").focus();
  await strona.keyboard.press("Escape");
  wynik("panel: Escape zwija panel do paska i oddaje mu fokus", await strona.locator(PASEK).isVisible() && await strona.evaluate(() => document.activeElement && document.activeElement.id === "asystent-pole-pasek"));
  wynik("panel: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Ostatnia rozmowa wraca po przeładowaniu, wylogowaniu i ponownym zalogowaniu; „Nowa rozmowa” ją zastępuje ---------- */

const KLUCZ_ROZMOWY = "danaco-diagnostic-asystent-rozmowa";
const zapamietanaRozmowa = (strona) => strona.evaluate((k) => localStorage.getItem(k), KLUCZ_ROZMOWY);
async function przeladuj(strona) {
  await strona.reload();
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
}
const pytaniaWPanelu = (strona) => strona.locator("#asystent-rozmowa [data-wiadomosc=uzytkownik]").allInnerTexts();

async function scenariuszPamieciRozmowy(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  await strona.locator(POLE_PASKA).fill("Pierwsze pytanie o Caddy");
  await strona.keyboard.press("Enter");
  await strona.locator("#asystent-panel").waitFor({ state: "visible", timeout: 8000 });
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  const pamiec = await strona.evaluate(() => Object.keys(localStorage).map((k) => localStorage.getItem(k)).join("\n"));
  wynik("pamięć rozmowy: przeglądarka trzyma tylko identyfikator rozmowy, bez treści pytań i odpowiedzi",
    (await zapamietanaRozmowa(strona)) === "0123456789abcdef" && !/Pierwsze pytanie|Proponuję/.test(pamiec), pamiec.slice(0, 200));
  await przeladuj(strona);
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  let pytania = await pytaniaWPanelu(strona);
  const l = (await licznik()).asystent;
  wynik("pamięć rozmowy: po przeładowaniu panel pokazuje dotychczasowe pytanie, odpowiedź i przycisk naprawy",
    pytania.length === 1 && /Pierwsze pytanie o Caddy/.test(pytania[0]) && await strona.locator("#asystent-rozmowa button", { hasText: "Uruchom ponownie usługę" }).isVisible(), JSON.stringify(pytania));
  wynik("pamięć rozmowy: historia jest czytana z usługi z sesją właściciela", l.odczytyRozmow.length === 1 && l.odczytyRozmow[0].rozmowa === "0123456789abcdef" && l.odczytyRozmow[0].autoryzacja === "Bearer sesja-testowa", JSON.stringify(l.odczytyRozmow));
  await strona.locator("#asystent-pole").fill("Drugie pytanie po przeładowaniu");
  await strona.keyboard.press("Enter");
  await strona.waitForFunction(() => document.querySelectorAll("#asystent-rozmowa [data-wiadomosc=uzytkownik]").length === 2 && !document.querySelector("#asystent-rozmowa  [data-loading]"), null, { timeout: 8000 });
  const zapytania = (await licznik()).asystent.zapytania;
  wynik("pamięć rozmowy: kolejne pytanie po przeładowaniu kontynuuje tę samą rozmowę", zapytania.length === 2 && zapytania[1].rozmowa === "0123456789abcdef", JSON.stringify(zapytania.map((q) => q.rozmowa)));
  await strona.locator("#przycisk-wyloguj").click();
  await strona.locator("#logowanie").waitFor({ state: "visible" });
  wynik("pamięć rozmowy: wylogowanie czyści rozmowę na ekranie, ale zostawia jej identyfikator", (await zapamietanaRozmowa(strona)) === "0123456789abcdef" && (await strona.locator("#asystent-rozmowa").innerText()).indexOf("Pierwsze pytanie") === -1);
  // Skrypt próbny wpisuje sesję przy każdym wczytaniu strony, więc przeładowanie to ponowne zalogowanie tego samego właściciela.
  await przeladuj(strona);
  await strona.locator("#asystent-panel").waitFor({ state: "visible", timeout: 8000 });
  await strona.waitForFunction(() => document.querySelectorAll("#asystent-rozmowa [data-wiadomosc=uzytkownik]").length === 2, null, { timeout: 8000 });
  pytania = await pytaniaWPanelu(strona);
  wynik("pamięć rozmowy: po ponownym zalogowaniu wraca ta sama rozmowa", /Pierwsze pytanie/.test(pytania[0]) && /Drugie pytanie/.test(pytania[1]), JSON.stringify(pytania));
  await strona.locator("button[aria-label='Nowa rozmowa']").click();
  wynik("pamięć rozmowy: „Nowa rozmowa” czyści panel i zapomina identyfikator w przeglądarce", /Zapytaj o stan serwerów/.test(await strona.locator("#asystent-rozmowa").innerText()) && (await zapamietanaRozmowa(strona)) === null);
  const odczytyPrzed = (await licznik()).asystent.odczytyRozmow.length;
  await przeladuj(strona);
  await strona.locator("#asystent-panel").waitFor({ state: "visible", timeout: 8000 });
  await pauza(600);
  wynik("pamięć rozmowy: po „Nowej rozmowie” i przeładowaniu stara rozmowa nie wraca", /Zapytaj o stan serwerów/.test(await strona.locator("#asystent-rozmowa").innerText()) && (await licznik()).asystent.odczytyRozmow.length === odczytyPrzed);
  await strona.evaluate((k) => localStorage.setItem(k, "ffffffffffffffff"), KLUCZ_ROZMOWY);
  await przeladuj(strona);
  await strona.waitForFunction((k) => localStorage.getItem(k) === null, KLUCZ_ROZMOWY, { timeout: 8000 });
  wynik("pamięć rozmowy: nieznany identyfikator po cichu daje pustą, nową rozmowę", /Zapytaj o stan serwerów/.test(await strona.locator("#asystent-rozmowa").innerText()));
  await strona.locator("#asystent-pole").fill("Pytanie w nowej rozmowie");
  await strona.keyboard.press("Enter");
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  const ostatnie = (await licznik()).asystent.zapytania.at(-1);
  wynik("pamięć rozmowy: pierwsze pytanie nowej rozmowy nie niesie starego identyfikatora", !ostatnie.rozmowa, JSON.stringify(ostatnie.rozmowa));
  wynik("pamięć rozmowy: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Tryby i jeden przełącznik: pasek, panel boczny, okno głosowe ---------- */

async function scenariuszTrybow(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi" });
  const naglowek = () => strona.evaluate(() => ({ szer: Math.round(document.getElementById("gora").getBoundingClientRect().width), okno: document.documentElement.clientWidth }));
  // Asystent pokazuje się dopiero po odpowiedzi /api/asystent/stan, która przychodzi po połączeniu strony z usługą.
  await strona.locator("#przycisk-asystent").waitFor({ state: "visible", timeout: 8000 });
  let s = await stanUkladu(strona);
  wynik("tryby: domyślnie widać sam pasek", s.pasek && !s.panel && !s.karta && s.nacisk === "true" === false || (s.pasek && !s.panel && !s.karta), JSON.stringify(s));
  await strona.locator("#przycisk-asystent").click();
  s = await stanUkladu(strona);
  wynik("tryby: przycisk w nagłówku otwiera ostatnio używany tryb (domyślnie panel boczny)", s.panel && !s.karta && !s.pasek && s.nacisk === "true" && s.dopelnienie === 400, JSON.stringify(s));
  wynik("tryby: panel ma przycisk rozmowy głosowej z opisem", (await strona.locator("[data-asystent-tryb-glosowy]").getAttribute("aria-label")) === "Rozmowa głosowa" && (await strona.locator("[data-asystent-tryb-glosowy]").getAttribute("data-opis")).length > 30);
  const wPanelu = await naglowek();
  await strona.locator("#asystent-pole").fill("Dlaczego Caddy się restartuje?");
  await strona.keyboard.press("Enter");
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  await strona.locator("#asystent-pole").fill("Drugie pytanie");
  await strona.keyboard.press("Enter");
  await strona.waitForFunction(() => document.querySelectorAll("#asystent-rozmowa [data-wiadomosc=uzytkownik]").length === 2 && !document.querySelector("#asystent-rozmowa  [data-loading]") && Array.from(document.querySelectorAll("[data-asystent-zatrzymaj]")).every((x) => x.hidden), null, { timeout: 8000 });
  await strona.locator("[data-asystent-tryb-glosowy]").click();
  await czekajNaFaze(strona, "slucha", 8000);
  s = await stanUkladu(strona);
  const wOknie = await naglowek();
  wynik("tryby: „Rozmowa głosowa” w panelu zamienia go na okno głosowe i od razu słucha, a treść odzyskuje całą szerokość", !s.panel && s.karta && !s.pasek && s.dopelnienie === 0 && wOknie.szer === wOknie.okno && wPanelu.szer === wPanelu.okno - 400, JSON.stringify({ s, wPanelu, wOknie }));
  const dialog = await strona.evaluate(() => {
    const k = document.querySelector("#asystent-karta");
    return { rola: k.getAttribute("role"), modalny: k.getAttribute("aria-modal"), nazwa: document.getElementById(k.getAttribute("aria-labelledby")).textContent };
  });
  wynik("tryby: okno ma rolę niemodalnego dialogu z nazwą", dialog.rola === "dialog" && dialog.modalny === "false" && dialog.nazwa === "Asystent głosowy", JSON.stringify(dialog));
  const transkrypcja = await strona.locator("#asystent-transkrypcja").innerText();
  // Okno głosowe pokazuje tę samą rozmowę co panel czatu (623b7fd6b, 15.10.2026): oba pytania od najstarszego i odpowiedź.
  const pierwsze = transkrypcja.indexOf("Dlaczego Caddy");
  wynik("tryby: okno pokazuje całą rozmowę z panelu: oba pytania od najstarszego i odpowiedź",
    pierwsze >= 0 && transkrypcja.indexOf("Drugie pytanie") > pierwsze && /Proponuję ją uruchomić ponownie/.test(transkrypcja), transkrypcja.slice(0, 160));
  await zrzut(strona, "asystent-1366-okno");
  await p.zakonczRozmowe(strona);
  await strona.locator("#asystent-karta button[aria-label='Panel boczny']").click();
  s = await stanUkladu(strona);
  const historia = await strona.locator("#asystent-rozmowa [data-wiadomosc=uzytkownik]").allInnerTexts();
  wynik("tryby: powrót do panelu bocznego zachowuje pełną historię", s.panel && !s.karta && historia.length === 2 && /Dlaczego Caddy/.test(historia[0]) && /Drugie pytanie/.test(historia[1]), JSON.stringify({ s, historia }));
  await strona.locator("#przycisk-asystent").click();
  s = await stanUkladu(strona);
  wynik("tryby: przycisk w nagłówku zwija otwarty asystent do paska", s.pasek && !s.panel && !s.karta, JSON.stringify(s));
  await strona.locator("#przycisk-asystent").click();
  s = await stanUkladu(strona);
  wynik("tryby: ponowne naciśnięcie otwiera ostatnio używany tryb, czyli panel", s.panel && !s.karta, JSON.stringify(s));
  await strona.locator("button[aria-label='Zamknij panel']").click();
  await strona.locator(GLOS_PASKA).click();
  await czekajNaFaze(strona, "slucha", 8000);
  s = await stanUkladu(strona);
  wynik("tryby: przycisk rozmowy głosowej na pasku otwiera okno głosowe i od razu słucha", s.karta && !s.pasek && !s.panel, JSON.stringify(s));
  await strona.reload();
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await strona.locator("#asystent-karta").waitFor({ state: "visible", timeout: 8000 });
  wynik("tryby: po odświeżeniu strony wraca okno głosowe (bez włączonego mikrofonu)", (await stanUkladu(strona)).karta && (await faza(strona)) === null);
  await strona.locator(GLOS_OKNA).focus();
  await strona.keyboard.press("Escape");
  s = await stanUkladu(strona);
  wynik("tryby: Escape zwija okno do paska i oddaje mu fokus", s.pasek && !s.karta && await strona.evaluate(() => document.activeElement && document.activeElement.id === "asystent-pole-pasek"), JSON.stringify(s));
  wynik("tryby: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}
const faza = p.faza;

/* ---------- Okno kontekstu pokazuje dokładnie to, co idzie do usługi ---------- */

async function scenariuszKontekstu(przegladarka) {
  await ustaw({ asystent_tekst: "Co z usługami?" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi", widok: "okno" });
  await strona.locator("#asystent-karta").waitFor({ state: "visible", timeout: 8000 });
  let k = await wierszeKontekstu(strona);
  wynik("kontekst: pokazuje bieżący widok, adres i serwer", /Usługi/.test(k["Widok"]) && k["Adres"] === "#/serwer/danaco-nexus/uslugi" && k["Serwer"] === "danaco-nexus", JSON.stringify(k));
  wynik("kontekst: bez zaznaczenia i okna pokazuje „brak”", k["Zaznaczenie"] === "brak" && k["Otwarte okno"] === "brak" && liczbaZ(k["Tekst widoku"]) > 200);
  await strona.evaluate(() => {
    const el = document.createElement("p");
    el.id = "sekret-probny";
    el.textContent = "Bearer abcdefghijklmnop123456 oraz password=tajnehaslo123 i jeszcze trochę tekstu";
    document.body.appendChild(el);
    const zakres = document.createRange();
    zakres.selectNodeContents(el);
    getSelection().removeAllRanges();
    getSelection().addRange(zakres);
  });
  await strona.waitForFunction(() => /•••/.test(document.querySelector("#asystent-kontekst-lista").textContent), null, { timeout: 3000 });
  k = await wierszeKontekstu(strona);
  wynik("kontekst: zaznaczenie pojawia się po jego zmianie, z zasłoniętymi hasłami i tokenami", !/tajnehaslo123|abcdefghijklmnop123456/.test(k["Zaznaczenie"]) && /•••/.test(k["Zaznaczenie"]), k["Zaznaczenie"]);
  await strona.evaluate(() => { getSelection().removeAllRanges(); location.hash = "#/serwer/danaco-nexus/dyski"; });
  await strona.waitForFunction(() => /\/dyski/.test(document.querySelector("#asystent-kontekst-lista").textContent), null, { timeout: 4000 });
  k = await wierszeKontekstu(strona);
  wynik("kontekst: zmiana widoku odświeża podgląd i kasuje zaznaczenie", /Dyski/.test(k["Widok"]) && k["Adres"] === "#/serwer/danaco-nexus/dyski" && k["Zaznaczenie"] === "brak", JSON.stringify(k));
  await strona.evaluate(() => { location.hash = "#/"; });
  await strona.waitForFunction(() => /wszystkie/.test(document.querySelector("#asystent-kontekst-lista").textContent), null, { timeout: 4000 });
  wynik("kontekst: widok bez serwera pokazuje „wszystkie”", (await wierszeKontekstu(strona))["Serwer"] === "wszystkie");
  await strona.evaluate(() => {
    location.hash = "#/serwer/danaco-nexus/uslugi";
    const el = document.getElementById("sekret-probny");
    const zakres = document.createRange();
    zakres.selectNodeContents(el);
    getSelection().removeAllRanges();
    getSelection().addRange(zakres);
  });
  await strona.waitForFunction(() => /\/uslugi/.test(document.querySelector("#asystent-kontekst-lista").textContent) && /•••/.test(document.querySelector("#asystent-kontekst-lista").textContent), null, { timeout: 4000 });
  await pauza(700);
  const przed = await wierszeKontekstu(strona);
  await strona.locator(GLOS_OKNA).click();
  await czekajNaFaze(strona, "slucha");
  await strona.evaluate(() => window.__mikrofon.mow(1200));
  await p.czekajNaZapytania(1, 8000);
  const wyslane = (await licznik()).asystent.zapytania[0].ekran;
  wynik("kontekst: adres, tytuł i serwer w oknie są dokładnie tymi, które poszły do usługi", przed["Adres"] === wyslane.trasa && przed["Widok"] === wyslane.tytul && przed["Serwer"] === /^#?\/serwer\/([a-z][a-z0-9-]+)/.exec(wyslane.trasa)[1], JSON.stringify({ przed, trasa: wyslane.trasa, tytul: wyslane.tytul }));
  wynik("kontekst: liczba znaków tekstu widoku i zaznaczenie zgadzają się z wysłanym obiektem", liczbaZ(przed["Tekst widoku"]) === wyslane.tekst.length && przed["Zaznaczenie"].includes(wyslane.zaznaczenie.replace(/\s+/g, " ").slice(0, 30)) && liczbaZ(przed["Zaznaczenie"].split("·")[1]) === wyslane.zaznaczenie.length,
    JSON.stringify({ przed, tekst: wyslane.tekst.length, zaznaczenie: wyslane.zaznaczenie }));
  wynik("kontekst: bez otwartego okna usługa nie dostaje pola okna", przed["Otwarte okno"] === "brak" && wyslane.okno === undefined);
  await strona.waitForFunction(() => /Proponuję ją uruchomić ponownie/.test(document.querySelector("#asystent-transkrypcja").textContent) && !document.querySelector("#asystent-transkrypcja  [data-loading]"), null, { timeout: 10000 });
  await p.zakonczRozmowe(strona);
  const przyciskNaprawy = strona.locator("#asystent-transkrypcja button", { hasText: "Uruchom ponownie usługę — danaco-nexus" });
  wynik("kontekst: propozycja naprawy z okna głosowego jest przyciskiem", (await przyciskNaprawy.count()) === 1);
  await przyciskNaprawy.click();
  await strona.locator("#okno-akcji[open]").waitFor({ timeout: 8000 });
  await strona.locator("#okno-wykonaj").waitFor({ timeout: 8000 });
  const oknoAkcji = (await strona.locator("#okno-akcji").innerText()).replace(/\s+/g, " ");
  const po = await licznik();
  wynik("kontekst: ta sama propozycja otwiera zwykłe okno potwierdzenia, które niczego nie wykonuje", /Propozycja asystenta · danaco-nexus/i.test(oknoAkcji) && /danaco-caddy/.test(oknoAkcji) && po.przygotuj === 1 && po.wykonaj === 0, JSON.stringify({ przygotuj: po.przygotuj, wykonaj: po.wykonaj }));
  await strona.waitForFunction(() => !/^brak$/.test(Array.from(document.querySelectorAll("#asystent-kontekst-lista > div")).find((d) => d.querySelector("dt").textContent === "Otwarte okno").querySelector("dd").textContent), null, { timeout: 3000 });
  wynik("kontekst: otwarte okno potwierdzenia pojawia się w podglądzie", /propozycja asystenta/i.test((await wierszeKontekstu(strona))["Otwarte okno"]), JSON.stringify(await wierszeKontekstu(strona)));
  await strona.keyboard.press("Escape");
  await strona.waitForFunction(() => Array.from(document.querySelectorAll("#asystent-kontekst-lista > div")).find((d) => d.querySelector("dt").textContent === "Otwarte okno").querySelector("dd").textContent === "brak", null, { timeout: 3000 });
  wynik("kontekst: po zamknięciu okna podgląd wraca do „brak”", true);
  wynik("kontekst: okno nie wykonało żadnej naprawy", (await licznik()).wykonaj === 0);
  wynik("kontekst: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Fokus klawiatury nie jest zaznaczeniem: podgląd i wysłany kontekst zgadzają się także z fokusem na elemencie ---------- */

async function scenariuszFokusu(przegladarka) {
  await ustaw({ asystent_tekst: "Co z usługami?" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, { trasa: "#/serwer/danaco-nexus/uslugi", widok: "okno" });
  await strona.locator("#asystent-karta").waitFor({ state: "visible", timeout: 8000 });
  const pole = (nazwa) => strona.evaluate((n) => Array.from(document.querySelectorAll("#asystent-kontekst-lista > div")).find((d) => d.querySelector("dt").textContent === n).querySelector("dd").textContent, nazwa);
  await strona.locator("#nawigacja-glowna a").first().focus();
  await pauza(700);
  wynik("fokus: fokus na łączu nagłówka nie jest zaznaczeniem w podglądzie", (await pole("Zaznaczenie")) === "brak");
  await strona.locator("#widok tr button").first().focus();
  await pauza(700);
  wynik("fokus: fokus na przycisku w wierszu tabeli nie jest zaznaczeniem w podglądzie", (await pole("Zaznaczenie")) === "brak");
  await strona.locator(GLOS_OKNA).click();
  await czekajNaFaze(strona, "slucha");
  await strona.evaluate(() => window.__mikrofon.mow(1200));
  await p.czekajNaZapytania(1, 8000);
  const wyslane = (await licznik()).asystent.zapytania[0].ekran;
  wynik("fokus: wysłany kontekst też nie ma zaznaczenia, więc zgadza się z podglądem", wyslane.zaznaczenie === undefined && (await pole("Zaznaczenie")) === "brak", JSON.stringify(wyslane.zaznaczenie));
  await strona.locator(STOP_OKNA).click();
  await strona.locator(GLOS_OKNA).click();
  wynik("fokus: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Terminal i okno Właściwości: pasek, pigułka i okno głosowe ich nie zasłaniają ---------- */

async function scenariuszTerminalaIWlasciwosci(przegladarka) {
  await ustaw();
  for (const szerokosc of [1366, 1920]) {
    for (const [opis, opcje] of [["okno", { widok: "okno" }], ["pasek", {}], ["pigułka", { zwiniety: true }]]) {
      const { kontekst, strona, bledy } = await otworz(przegladarka, Object.assign({ szerokosc, wysokosc: 900, trasa: "#/serwer/danaco-nexus/terminal" }, opcje));
      await strona.locator("#terminal-gospodarz").waitFor({ timeout: 10000 });
      await pauza(500);
      const m = await strona.evaluate(() => {
        const r = (el) => { const b = el.getBoundingClientRect(); return { left: b.left, right: b.right, top: b.top, bottom: b.bottom }; };
        const rusza = [document.querySelector("#asystent-karta"), document.querySelector("#asystent-pasek"), document.querySelector("#asystent-pasek-zwiniety")].find((e) => !e.hidden);
        const samouczek = document.querySelector(".tutorial");
        return { okno: r(rusza), terminal: r(document.querySelector("#terminal-gospodarz")), samouczek: samouczek ? r(samouczek) : null, poczatekSamouczka: samouczek ? r(samouczek.querySelector("#samouczek-naglowek") || samouczek.firstElementChild) : null };
      });
      wynik(`terminal (${szerokosc} px, ${opis}): okno asystenta nie zasłania pola terminala`, !przecinaSie(m.okno, m.terminal), JSON.stringify(m));
      // Samouczek to wysoka kolumna przewijana razem ze stroną, więc pływający asystent może zakryć jego dolny kawałek (można go przesunąć albo zwinąć); początek kolumny musi zostać odsłonięty.
      wynik(`terminal (${szerokosc} px, ${opis}): okno asystenta zostawia odsłonięty początek samouczka`, !m.poczatekSamouczka || !przecinaSie(m.okno, m.poczatekSamouczka), JSON.stringify(m));
      if (szerokosc === 1366) await zrzut(strona, `asystent-1366-terminal-${opis === "pigułka" ? "pigulka" : opis}`);
      wynik(`terminal (${szerokosc} px, ${opis}): brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
      await kontekst.close();
    }
  }
  const { kontekst, strona } = await otworz(przegladarka, { widok: "okno", trasa: "#/serwer/danaco-nexus/pliki" });
  await strona.evaluate(() => document.querySelector("#okno-wlasciwosci").showModal());
  const nad = await strona.evaluate(() => {
    const k = document.querySelector("#asystent-karta").getBoundingClientRect();
    const dialog = document.querySelector("#okno-wlasciwosci").getBoundingClientRect();
    const punkt = document.elementFromPoint(k.left + 20, k.top + 20);
    return { punktWOknie: !!punkt && !punkt.closest("#asystent-okno"), dialogPrzecina: Math.min(k.right, dialog.right) - Math.max(k.left, dialog.left) > 1 && Math.min(k.bottom, dialog.bottom) - Math.max(k.top, dialog.top) > 1 };
  });
  wynik("właściwości: okno modalne (warstwa najwyższa) jest nad oknem głosowym, a okno głosowe nie przechwytuje kliknięć", nad.punktWOknie || !nad.dialogPrzecina, JSON.stringify(nad));
  await strona.evaluate(() => document.querySelector("#okno-wlasciwosci").close());
  await kontekst.close();
}

/* ---------- Pasek i pigułka: przeciąganie, klawiatura, zapamiętanie miejsca, brak kliknięcia po przeciągnięciu ---------- */

async function scenariuszPrzeciaganiaPaska(przegladarka) {
  await ustaw();
  for (const [opis, opcje, selektor, przycisk] of [["pasek", {}, PASEK, "#asystent-pasek [data-asystent-przesun]"], ["pigułka", { zwiniety: true }, PIGULKA, "#asystent-pasek-rozwin"]]) {
    const { kontekst, strona } = await otworz(przegladarka, opcje);
    await strona.locator(selektor).waitFor({ state: "visible", timeout: 8000 });
    const przed = await ramka(strona, selektor);
    const uchwyt = await srodek(strona, przycisk);
    await strona.mouse.move(uchwyt.x, uchwyt.y);
    await strona.mouse.down();
    await strona.mouse.move(uchwyt.x - 200, uchwyt.y - 150, { steps: 8 });
    await strona.mouse.up();
    const po = await ramka(strona, selektor);
    wynik(`${opis}: przesuwa się za myszą (uchwyt albo przycisk)`, Math.abs(po.x - (przed.x - 200)) < 3 && Math.abs(po.y - (przed.y - 150)) < 3, JSON.stringify({ przed, po }));
    wynik(`${opis}: przeciągnięcie za przycisk nie wywołuje jego kliknięcia`, opis === "pasek" ? true : await strona.locator(PASEK).isHidden(), "");
    const zapamietane = await zapisane(strona);
    wynik(`${opis}: miejsce jest zapisane w pamięci przeglądarki`, zapamietane && Math.abs(zapamietane.x - po.x) < 2 && zapamietane.rog === null, JSON.stringify(zapamietane));
    await strona.reload();
    await strona.mouse.move(4, 300);
    await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
    await strona.locator(selektor).waitFor({ state: "visible", timeout: 8000 });
    const poOdswiezeniu = await ramka(strona, selektor);
    wynik(`${opis}: po odświeżeniu stoi w zapamiętanym miejscu`, Math.abs(poOdswiezeniu.x - po.x) < 3 && Math.abs(poOdswiezeniu.y - po.y) < 3, JSON.stringify({ po, poOdswiezeniu }));
    await strona.locator(opis === "pasek" ? "#asystent-pasek [data-asystent-przesun]" : "#asystent-pasek-rozwin").focus();
    await strona.keyboard.press("Shift+ArrowLeft");
    await strona.keyboard.press("Shift+ArrowDown");
    const klawiatura = await ramka(strona, selektor);
    wynik(`${opis}: przesuwa się też klawiaturą (Shift i strzałki, krok 12 px)`, Math.abs(klawiatura.x - (poOdswiezeniu.x - 12)) < 2 && Math.abs(klawiatura.y - (poOdswiezeniu.y + 12)) < 2, JSON.stringify({ poOdswiezeniu, klawiatura }));
    await strona.setViewportSize({ width: 500, height: 600 });
    await pauza(200);
    const r = await ramka(strona, selektor);
    wynik(`${opis}: po zmniejszeniu okna zostaje na ekranie`, r.x >= 0 && r.x + r.width <= 500 && r.y + r.height <= 600, JSON.stringify(r));
    await kontekst.close();
  }
  // Pole tekstowe paska nie przechwytuje przeciągania ani Shift ze strzałkami (zaznaczanie tekstu).
  const { kontekst, strona } = await otworz(przegladarka);
  await strona.locator(PASEK).waitFor({ state: "visible", timeout: 8000 });
  const pole = strona.locator(POLE_PASKA);
  await pole.fill("zaznacz mnie");
  await pole.focus();
  const przed = await ramka(strona, PASEK);
  await strona.keyboard.press("Shift+ArrowLeft");
  const po = await ramka(strona, PASEK);
  wynik("pasek: Shift ze strzałkami w polu tekstowym zaznacza tekst, a nie przesuwa paska", Math.abs(po.x - przed.x) < 1 && await pole.evaluate((e) => e.selectionEnd - e.selectionStart === 1));
  const s = await srodek(strona, POLE_PASKA);
  await strona.mouse.move(s.x, s.y);
  await strona.mouse.down();
  await strona.mouse.move(s.x - 120, s.y - 80, { steps: 6 });
  await strona.mouse.up();
  wynik("pasek: przeciąganie od pola tekstowego nie przesuwa paska", Math.abs((await ramka(strona, PASEK)).x - przed.x) < 1);
  await kontekst.close();
}

/* ---------- Okno głosowe: przeciąganie, klawiatura, róg, brak nakładania na nagłówek i panel stron ---------- */

async function scenariuszPolozeniaOkna(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { widok: "okno" });
  await strona.locator("#asystent-karta").waitFor({ state: "visible", timeout: 8000 });
  const karta = () => ramka(strona, "#asystent-karta");
  const dolGlowy = () => strona.evaluate(() => Math.ceil(document.getElementById("gora").getBoundingClientRect().bottom));
  const okno = await strona.evaluate(() => ({ szer: innerWidth, wys: innerHeight }));
  let r = await karta();
  wynik("okno: domyślnie stoi w prawym dolnym rogu z marginesem", Math.abs(r.x + r.width - (okno.szer - 16)) <= 1 && Math.abs(r.y + r.height - (okno.wys - 16)) <= 1, JSON.stringify(r));
  wynik("okno: leży pod nagłówkiem w kolejności warstw", await strona.evaluate(() => Number(getComputedStyle(document.getElementById("asystent-okno")).zIndex) < Number(getComputedStyle(document.getElementById("gora")).zIndex)));
  const pin = strona.locator("#asystent-karta [data-asystent-przypnij]");
  await pin.click();
  r = await karta();
  wynik("okno: „Przypnij w rogu” przenosi okno do lewego dolnego rogu", Math.abs(r.x - 16) <= 1 && Math.abs(r.y + r.height - (okno.wys - 16)) <= 1, JSON.stringify(r));
  await pin.click();
  r = await karta();
  const glowa = await dolGlowy();
  wynik("okno: kolejny róg to lewy górny, tuż pod nagłówkiem", Math.abs(r.x - 16) <= 1 && r.y >= glowa && r.y <= glowa + 12, JSON.stringify({ r, glowa }));
  wynik("okno: róg jest zapamiętany w pamięci przeglądarki", (await zapisane(strona)).rog === "lg");
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "visible" });
  wynik("okno: panel stron zasłania okno, a nie okno panel", await strona.evaluate(() => {
    const k = document.querySelector("#asystent-karta").getBoundingClientRect();
    const nad = document.elementFromPoint(k.left + k.width / 2, k.top + 24);
    return !!nad && !!nad.closest("#panel-nawigacji");
  }));
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "hidden" });
  await pin.click();
  r = await karta();
  wynik("okno: czwarty róg to prawy górny, także pod nagłówkiem", Math.abs(r.x + r.width - (okno.szer - 16)) <= 1 && r.y >= glowa && r.y <= glowa + 12, JSON.stringify(r));
  await pin.click();
  r = await karta();
  wynik("okno: po czterech rogach wraca do prawego dolnego", Math.abs(r.x + r.width - (okno.szer - 16)) <= 1 && Math.abs(r.y + r.height - (okno.wys - 16)) <= 1);
  const tytul = await srodek(strona, "#asystent-okno-tytul");
  await strona.mouse.move(tytul.x, tytul.y);
  await strona.mouse.down();
  await strona.mouse.move(tytul.x - 300, tytul.y - 200, { steps: 10 });
  await strona.mouse.up();
  const przesuniete = await karta();
  wynik("okno: przeciągnięcie za nagłówek przesuwa okno za myszą", Math.abs(przesuniete.x - (r.x - 300)) <= 2 && Math.abs(przesuniete.y - (r.y - 200)) <= 2, JSON.stringify({ r, przesuniete }));
  const zapis = await zapisane(strona);
  wynik("okno: swobodne miejsce jest zapisane, a róg wyzerowany", zapis.rog === null && Math.abs(zapis.x - przesuniete.x) <= 1 && Math.abs(zapis.y - przesuniete.y) <= 1, JSON.stringify(zapis));
  await strona.reload();
  await strona.mouse.move(4, 300);
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await strona.locator("#asystent-karta").waitFor({ state: "visible", timeout: 8000 });
  const poOdswiezeniu = await karta();
  wynik("okno: po odświeżeniu stoi w zapamiętanym miejscu", Math.abs(poOdswiezeniu.x - przesuniete.x) <= 2 && Math.abs(poOdswiezeniu.y - przesuniete.y) <= 2, JSON.stringify({ przesuniete, poOdswiezeniu }));
  const tytul2 = await srodek(strona, "#asystent-okno-tytul");
  await strona.mouse.move(tytul2.x, tytul2.y);
  await strona.mouse.down();
  await strona.mouse.move(tytul2.x, -300, { steps: 10 });
  await strona.mouse.up();
  r = await karta();
  wynik("okno: przeciągnięcie ponad nagłówek zatrzymuje się pod nim", r.y >= glowa, JSON.stringify({ r, glowa }));
  await strona.locator("#asystent-karta [data-asystent-przesun]").focus();
  const przedKlawiatura = await karta();
  await strona.keyboard.press("Shift+ArrowRight");
  await strona.keyboard.press("Shift+ArrowDown");
  const poKlawiaturze = await karta();
  wynik("okno: Shift ze strzałkami na przycisku „Przesuń okno” przesuwa okno o 12 px", Math.abs(poKlawiaturze.x - (przedKlawiatura.x + 12)) <= 1 && Math.abs(poKlawiaturze.y - (przedKlawiatura.y + 12)) <= 1, JSON.stringify({ przedKlawiatura, poKlawiaturze }));
  await strona.keyboard.press("Tab");
  wynik("okno: Tab z przycisku „Przesuń okno” przechodzi dalej (strzałki bez Shift nie są przechwytywane)", await strona.evaluate(() => document.activeElement && document.activeElement.getAttribute("data-asystent-przypnij") !== null));
  await strona.setViewportSize({ width: 700, height: 500 });
  await pauza(300);
  r = await karta();
  wynik("okno: po zmniejszeniu ekranu mieści się w nim i nie wchodzi pod nagłówek", r.x >= 0 && r.x + r.width <= 700 && r.y + r.height <= 500 + 1 && r.y >= glowa, JSON.stringify({ r, glowa }));
  wynik("okno: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Telefon 400 px: panel na cały ekran, pasek i okno głosowe u dołu na całą szerokość, pigułka pływająca ---------- */

async function scenariuszTelefonu(przegladarka) {
  await ustaw();
  const axe = zrodloAxe();
  const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc: 400, wysokosc: 800 });
  await strona.locator(PASEK).waitFor({ state: "visible", timeout: 8000 });
  const pasek = () => strona.evaluate(() => {
    const k = document.querySelector("#asystent-pasek").getBoundingClientRect();
    const g = document.getElementById("gora").getBoundingClientRect();
    return { lewo: Math.round(k.left), prawo: Math.round(k.right), dol: Math.round(k.bottom), wys: Math.round(k.height), gora: Math.round(k.top), dolGlowy: Math.round(g.bottom), przewiniecie: document.documentElement.scrollWidth - window.innerWidth, dopelnienie: Math.round(parseFloat(getComputedStyle(document.body).paddingBottom)) };
  });
  const p = await pasek();
  wynik("telefon: pasek stoi u dołu ekranu na całą szerokość, pod nagłówkiem, a strona ma pod sobą zapas", p.lewo === 0 && p.prawo === 400 && p.dol === 800 && p.gora > p.dolGlowy && p.przewiniecie <= 0 && p.dopelnienie >= 80, JSON.stringify(p));
  wynik("telefon: uchwyt przeciągania jest schowany", await strona.locator("#asystent-pasek [data-asystent-przesun]").isHidden());
  const przyciskiPaska = await strona.evaluate(() => Array.from(document.querySelectorAll("#asystent-pasek button")).filter((e) => e.offsetParent !== null).map((e) => { const r = e.getBoundingClientRect(); return { etykieta: e.getAttribute("aria-label"), szer: Math.round(r.width), wys: Math.round(r.height), prawo: Math.round(r.right) }; }));
  wynik("telefon: przyciski paska mieszczą się w ekranie i mają co najmniej 36 px", przyciskiPaska.every((e) => e.prawo <= 400 && e.szer >= 36 && e.wys >= 36), JSON.stringify(przyciskiPaska));
  await zrzut(strona, "asystent-400-pasek");
  if (axe !== null) {
    const naruszenia = await naruszeniaAxe(strona, axe);
    wynik("telefon: pasek bez naruszeń dostępności (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
  }
  await strona.locator(POLE_PASKA).fill("Pytanie z telefonu");
  await strona.keyboard.press("Enter");
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  const miary = await strona.evaluate(() => {
    const pn = document.querySelector("#asystent-panel").getBoundingClientRect();
    return { szer: Math.round(pn.width), wys: Math.round(pn.height), lewo: Math.round(pn.left), przewiniecie: document.documentElement.scrollWidth - window.innerWidth };
  });
  wynik("telefon: panel zajmuje cały ekran, a strona nie przewija się w poziomie", miary.szer === 400 && miary.wys === 800 && miary.lewo === 0 && miary.przewiniecie <= 0, JSON.stringify(miary));
  const przyciski = await strona.evaluate(() => Array.from(document.querySelectorAll("#asystent-panel button, #asystent-panel textarea")).filter((e) => e.offsetParent !== null).map((e) => { const r = e.getBoundingClientRect(); return { szer: r.width, wys: r.height, prawo: r.right }; }));
  wynik("telefon: elementy panelu mieszczą się w ekranie i mają rozmiar do dotknięcia", przyciski.every((x) => x.prawo <= 400 && x.wys >= 36), JSON.stringify(przyciski.filter((x) => x.prawo > 400 || x.wys < 36)));
  await zrzut(strona, "asystent-400-panel");
  if (axe !== null) {
    const naruszenia = await naruszeniaAxe(strona, axe);
    wynik("telefon: panel bez naruszeń dostępności (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
  } else {
    console.log("POMIN  dostępność panelu: brak biblioteki axe-core (ustaw AXE_CORE na ścieżkę axe.min.js)");
  }
  await strona.locator("[data-asystent-tryb-glosowy]").click();
  await czekajNaFaze(strona, "slucha", 8000);
  const karta = () => strona.evaluate(() => {
    const k = document.querySelector("#asystent-karta").getBoundingClientRect();
    const g = document.getElementById("gora").getBoundingClientRect();
    return { lewo: Math.round(k.left), prawo: Math.round(k.right), dol: Math.round(k.bottom), wys: Math.round(k.height), gora: Math.round(k.top), dolGlowy: Math.round(g.bottom), przewiniecie: document.documentElement.scrollWidth - window.innerWidth, dopelnienie: Math.round(parseFloat(getComputedStyle(document.body).paddingBottom)) };
  });
  let k = await karta();
  wynik("telefon: okno głosowe jest paskiem na całą szerokość przy dolnej krawędzi, pod nagłówkiem", k.lewo === 0 && k.prawo === 400 && k.dol === 800 && k.gora > k.dolGlowy && k.przewiniecie <= 0, JSON.stringify(k));
  wynik("telefon: zwinięte okno jest niskie, a strona ma pod sobą zapas, żeby go nie zasłaniało", k.wys < 200 && k.dopelnienie >= 100, JSON.stringify(k));
  wynik("telefon: przeciąganie i przypinanie są schowane, zostaje przełącznik szczegółów", await strona.locator("#asystent-karta [data-asystent-przesun]").isHidden() && await strona.locator("#asystent-karta [data-asystent-przypnij]").isHidden() && (await strona.locator("#asystent-przelacznik-szczegolow").getAttribute("aria-expanded")) === "false");
  wynik("telefon: transkrypcja i kontekst są domyślnie schowane", await strona.locator("#asystent-szczegoly").isHidden());
  await strona.locator("#asystent-przelacznik-szczegolow").click();
  await strona.locator("#asystent-szczegoly").waitFor({ state: "visible" });
  k = await karta();
  wynik("telefon: rozwinięcie pokazuje transkrypcję i kontekst bez wychodzenia poza ekran", await strona.locator("#asystent-kontekst-lista").isVisible() && k.gora > k.dolGlowy && k.przewiniecie <= 0 && k.dol === 800, JSON.stringify(k));
  const elementy = await strona.evaluate(() => Array.from(document.querySelectorAll("#asystent-karta button")).filter((e) => e.offsetParent !== null).map((e) => { const r = e.getBoundingClientRect(); return { etykieta: e.getAttribute("aria-label") || e.textContent.trim(), szer: Math.round(r.width), wys: Math.round(r.height), prawo: Math.round(r.right) }; }));
  wynik("telefon: przyciski okna mieszczą się w ekranie i mają co najmniej 36 px", elementy.every((e) => e.prawo <= 400 && e.szer >= 36 && e.wys >= 36), JSON.stringify(elementy.filter((e) => e.prawo > 400 || e.szer < 36 || e.wys < 36)));
  await zrzut(strona, "asystent-400-okno");
  if (axe !== null) {
    const naruszenia = await naruszeniaAxe(strona, axe);
    wynik("telefon: okno głosowe bez naruszeń dostępności (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
  }
  await strona.locator("#asystent-karta button[aria-label='Zwiń do paska']").click();
  await strona.locator(PASEK).waitFor({ state: "visible" });
  await strona.locator(PLUS_PASKA).click();
  await strona.locator("#asystent-pasek [data-asystent-menu] button", { hasText: "Zwiń pasek" }).click();
  const pigulka = await ramka(strona, PIGULKA);
  wynik("telefon: zwinięta pigułka to mała pływająca forma na ekranie", pigulka.x >= 0 && pigulka.x + pigulka.width <= 400 && pigulka.y + pigulka.height <= 800 && pigulka.width < 140, JSON.stringify(pigulka));
  await zrzut(strona, "asystent-400-pigulka");
  wynik("telefon: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Szerokości 1366 i 1920 px: pasek i okno nie zabierają miejsca treści ---------- */

async function scenariuszSzerokosci(przegladarka) {
  await ustaw();
  for (const szerokosc of [1366, 1920]) {
    for (const opcje of [{ widok: "okno" }, {}]) {
      const { kontekst, strona, bledy } = await otworz(przegladarka, Object.assign({ szerokosc, wysokosc: 900, trasa: "#/serwer/danaco-nexus/uslugi" }, opcje));
      await strona.waitForFunction(() => Array.from(document.querySelectorAll("#asystent-okno > *")).some((e) => !e.hidden && e.getClientRects().length), null, { timeout: 8000 });
      const miary = await strona.evaluate(() => {
        const el = [document.querySelector("#asystent-karta"), document.querySelector("#asystent-pasek")].find((e) => !e.hidden);
        const k = el.getBoundingClientRect();
        const g = document.getElementById("gora").getBoundingClientRect();
        return { id: el.id, szer: Math.round(k.width), y: Math.round(k.y), szerGory: Math.round(g.width), okno: document.documentElement.clientWidth, dolGory: Math.round(g.bottom), przewiniecie: document.documentElement.scrollWidth - innerWidth, dopelnienie: parseFloat(getComputedStyle(document.body).paddingRight) };
      });
      const oczekiwana = miary.id === "asystent-karta" ? 340 : 440;
      wynik(`${szerokosc} px (${miary.id}): ma stałą szerokość, nie zasłania nagłówka, a nagłówek i treść mają całą szerokość`, miary.szer === oczekiwana && miary.y >= miary.dolGory && miary.szerGory === miary.okno && miary.dopelnienie === 0 && miary.przewiniecie <= 0, JSON.stringify(miary));
      await zrzut(strona, `asystent-${szerokosc}-${miary.id === "asystent-karta" ? "okno-glosowe" : "pasek"}`);
      wynik(`${szerokosc} px (${miary.id}): brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
      await kontekst.close();
    }
  }
}

async function scenariuszBezMowyINiedostepnego(przegladarka) {
  await ustaw({ asystent: "bez-mowy" });
  let { kontekst, strona } = await otworz(przegladarka, { widok: "okno" });
  await strona.locator("#asystent-panel").waitFor({ state: "visible", timeout: 8000 });
  wynik("bez mowy: zapamiętany tryb głosowy zamienia się na panel boczny", await strona.locator("#asystent-karta").isHidden() && await strona.locator("#asystent-pole").isVisible());
  wynik("bez mowy: przycisk rozmowy głosowej i dyktowania są ukryte, tekst działa", await strona.locator("[data-asystent-tryb-glosowy]").isHidden() && await strona.locator("[data-asystent-glos]:visible, [data-asystent-dyktuj]:visible").count() === 0);
  await strona.locator("button[aria-label='Zamknij panel']").click();
  await strona.locator(PASEK).waitFor({ state: "visible" });
  // Przycisk rozmowy głosowej zostaje widoczny, ale wyłączony i z powodem w dymku (zamiast znikać bez słowa); dyktowanie jest ukryte.
  wynik("bez mowy: pasek zostaje z polem tekstowym, a przycisk rozmowy mówi, dlaczego jest niedostępny", await strona.locator(POLE_PASKA).isVisible() && await strona.locator(DYKTUJ_PASKA).isHidden()
    && (await strona.locator(GLOS_PASKA).getAttribute("aria-disabled")) === "true" && /niedostępna/.test(await strona.locator(GLOS_PASKA).getAttribute("data-opis") || ""));
  await kontekst.close();
  await ustaw({ asystent: "niedostepny" });
  ({ kontekst, strona } = await otworz(przegladarka));
  await pauza(600);
  wynik("niedostępny: pasek, pigułka, panel i przycisk w nagłówku są ukryte", await strona.locator("#asystent-okno").isHidden() && await strona.locator("#asystent-panel").isHidden() && await strona.locator("#przycisk-asystent").isHidden());
  await kontekst.close();
  await ustaw();
  ({ kontekst, strona } = await otworz(przegladarka, { bezSesji: true }));
  await pauza(400);
  wynik("bez logowania: asystenta nie widać na ekranie logowania", await strona.locator("#asystent-okno").isHidden() && await strona.locator("#asystent-panel").isHidden());
  await kontekst.close();
}

async function scenariuszSesji(przegladarka) {
  await ustaw();
  let { kontekst, strona } = await otworz(przegladarka);
  await strona.locator(POLE_PASKA).fill("Pytanie przed wylogowaniem");
  await strona.keyboard.press("Enter");
  await strona.locator("#asystent-panel").waitFor({ state: "visible" });
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  await strona.locator("[data-asystent-tryb-glosowy]").click();
  await czekajNaFaze(strona, "slucha", 8000);
  await strona.locator("#przycisk-wyloguj").click();
  await strona.locator("#logowanie").waitFor({ state: "visible" });
  wynik("wylogowanie: pasek, okno i panel znikają, rozmowa nie zostaje w pamięci strony, a mikrofon jest zwolniony", await strona.locator("#asystent-okno").isHidden() && await strona.locator("#asystent-panel").isHidden() && await strona.evaluate(() => document.querySelector("#asystent-rozmowa").textContent.indexOf("Pytanie przed wylogowaniem") === -1 && document.querySelector("#asystent-transkrypcja").textContent.indexOf("Pytanie przed wylogowaniem") === -1 && window.__mikrofon.otwarte === 0));
  await kontekst.close();
  await ustaw({ asystent_odpowiedz: "wygasla" });
  ({ kontekst, strona } = await otworz(przegladarka));
  await strona.locator(POLE_PASKA).fill("Pytanie po wygaśnięciu sesji");
  await strona.keyboard.press("Enter");
  await strona.locator("#logowanie").waitFor({ state: "visible", timeout: 8000 });
  wynik("sesja wygasła w trakcie pytania: strona wraca do logowania", /Sesja wygasła/.test(await strona.locator("#logowanie").innerText()));
  await kontekst.close();
}

async function scenariuszRuchuIKolorow(przegladarka) {
  await ustaw();
  const { kontekst, strona } = await otworz(przegladarka, { ruch: "reduce" });
  await strona.locator(GLOS_PASKA).click();
  await czekajNaFaze(strona, "slucha");
  const ruch = await strona.evaluate(() => ({ karta: getComputedStyle(document.querySelector("#asystent-glos-okna"), "::after").animationName, wskaznik: getComputedStyle(document.querySelector("#asystent-wskaznik"), "::after").animationName }));
  wynik("ruch ograniczony: pierścień stanu nie jest animowany, a stan zostaje opisany słowami", ruch.karta === "none" && ruch.wskaznik === "none" && /Słucham/.test(await strona.locator("#asystent-stan-tekst").innerText()), JSON.stringify(ruch));
  await strona.emulateMedia({ forcedColors: "active", reducedMotion: "reduce" });
  await strona.waitForFunction(() => matchMedia("(forced-colors: active)").matches);
  const pomiar = () => {
    const probka = document.createElement("span");
    probka.style.color = "Highlight";
    document.body.appendChild(probka);
    const kolorSystemowy = getComputedStyle(probka).color;
    probka.remove();
    const k = getComputedStyle(document.querySelector("#asystent-karta"));
    return { ramka: k.borderTopWidth, pierscien: getComputedStyle(document.querySelector("#asystent-wskaznik"), "::after").borderTopColor, kolorSystemowy };
  };
  // Zmiana trybu kolorów dociera do stylów po chwili, więc pomiar jest powtarzany do zgodności (najwyżej 3 s), a przy braku zgodności pokazuje ostatnią wartość.
  // Pętla w Node, nie waitForFunction ze źródłem tekstowym: polityka treści strony zabrania wykonywania tekstu jako kodu.
  let kolory = await strona.evaluate(pomiar);
  for (let i = 0; i < 30 && !(kolory.ramka === "1px" && kolory.pierscien === kolory.kolorSystemowy); i += 1) { await pauza(100); kolory = await strona.evaluate(pomiar); }
  wynik("kolory wymuszone: okno ma obramowanie, a pierścień stanu kolor systemowy", kolory.ramka === "1px" && kolory.pierscien === kolory.kolorSystemowy, JSON.stringify(kolory));
  await strona.locator(GLOS_OKNA).click();
  await kontekst.close();
}

async function scenariuszDostepnosci(przegladarka) {
  await ustaw();
  const axe = zrodloAxe();
  if (axe === null) {
    console.log("POMIN  dostępność asystenta: brak biblioteki axe-core (ustaw AXE_CORE na ścieżkę axe.min.js)");
    return;
  }
  const { kontekst, strona } = await otworz(przegladarka);
  await strona.locator(PASEK).waitFor({ timeout: 8000 });
  const sprawdz = async (opis) => {
    const naruszenia = await naruszeniaAxe(strona, axe);
    wynik(opis + ": dostępność (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
  };
  await sprawdz("asystent: pasek");
  await strona.locator(PLUS_PASKA).click();
  await sprawdz("asystent: pasek z otwartym menu „+”");
  await strona.keyboard.press("Escape");
  await strona.locator("#asystent-plik-wejscie").setInputFiles({ name: "dziennik.log", mimeType: "text/plain", buffer: Buffer.from("x") });
  await strona.waitForFunction(() => document.querySelectorAll("#asystent-pasek [data-zalacznik][data-stan=gotowy]").length === 1);
  await sprawdz("asystent: pasek ze znacznikiem załącznika");
  await strona.locator("#asystent-pasek [data-zalacznik] button").click();
  await strona.locator(DYKTUJ_PASKA).click();
  await sprawdz("asystent: pasek w czasie dyktowania");
  await strona.locator(DYKTUJ_PASKA).click();
  await pauza(600);
  await strona.locator(PLUS_PASKA).click();
  await strona.locator("#asystent-pasek [data-asystent-menu] button", { hasText: "Zwiń pasek" }).click();
  await sprawdz("asystent: zwinięta pigułka");
  await strona.locator("#asystent-pasek-rozwin").click();
  await strona.locator(POLE_PASKA).fill("Pytanie");
  await strona.keyboard.press("Enter");
  await czekajNaOdpowiedz(strona, "#asystent-rozmowa");
  await sprawdz("asystent: panel z rozmową i propozycją");
  await strona.locator("[data-asystent-tryb-glosowy]").click();
  await strona.locator("#asystent-karta").waitFor({ state: "visible" });
  await strona.waitForFunction(() => document.querySelectorAll("#asystent-kontekst-lista > div").length === 6);
  await czekajNaFaze(strona, "slucha", 8000);
  await sprawdz("asystent: okno głosowe z transkrypcją i kontekstem w czasie słuchania");
  await strona.locator(GLOS_OKNA).click();
  await strona.locator("#asystent-karta button[aria-label='Zwiń do paska']").click();
  await sprawdz("asystent: pasek po zwinięciu okna");
  await kontekst.close();
}

async function czekajNaSerwerProbny() {
  for (let i = 0; i < 100; i += 1) {
    try { await fetch(p.STUB + "/api/zdrowie"); return; } catch (_) { await pauza(100); }
  }
  throw new Error("serwer próbny nie odpowiada");
}

(async () => {
  let przegladarka;
  try {
    przegladarka = await chromium.launch({ args: ["--autoplay-policy=no-user-gesture-required"] });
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
    const wszystkie = Object.assign({
      scenariuszJednejFormy, scenariuszPaska, scenariuszZalacznikow, scenariuszDyktowania, scenariuszPanelu, scenariuszPaneluStrumien, scenariuszPamieciRozmowy, scenariuszTrybow, scenariuszKontekstu, scenariuszFokusu,
      scenariuszTerminalaIWlasciwosci, scenariuszPrzeciaganiaPaska, scenariuszPolozeniaOkna, scenariuszTelefonu, scenariuszSzerokosci,
    }, glos.scenariusze, pasekWierzch.scenariusze, ustawienia.scenariusze, { scenariuszBezMowyINiedostepnego, scenariuszSesji, scenariuszRuchuIKolorow, scenariuszDostepnosci });
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      const stanBazowy = JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8"));
      await p.stub("/_stan", stanBazowy);
      const poczatek = performance.now();
      try {
        await scenariusz(przegladarka);
      } catch (blad) {
        wynik(nazwa + ": scenariusz przerwany wyjątkiem", false, String(blad.message).split("\n")[0] + " @ " + (String(blad.stack).match(/asystent[\w-]*\.cjs:\d+/) || [""])[0]);
      }
      console.log(`CZAS  ${nazwa} ${((performance.now() - poczatek) / 1000).toFixed(1)} s`);
    }
  } finally {
    serwerProbny.kill();
    await przegladarka.close();
  }
  console.log(p.stan.nieudane === 0 ? "\nWszystkie sprawdzenia przeszły." : `\nNieudane sprawdzenia: ${p.stan.nieudane}.`);
  process.exitCode = p.stan.nieudane === 0 ? 0 : 1;
})();
