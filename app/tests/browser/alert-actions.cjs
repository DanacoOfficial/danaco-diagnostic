// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze wyciszania alarmów, szybkich działań na karcie alarmu, historii minionych alarmów i informacji na Pulpicie, w prawdziwej
// przeglądarce na serwerze próbnym API. Każdy scenariusz otwiera własną kartę, a serwer próbny jest zerowany przed każdym.
// Uruchomienie: node alert-actions.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const { opcjaFiltra } = require("./filter-helpers.cjs");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");
const { przejmij } = require("./queue.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const SERWER = "danaco-nexus";
const ALARMY = `#/serwer/${SERWER}/alarmy`;
const ID_DYSKU = "dysk:psi-io_full10:krytyczny";
const ID_ZADANIA = "zadanie:danaco-aio-kopia.timer:blad:krytyczny";
const ID_USLUGI = "usluga:danaco-zapis-kontrola.service:ostrzezenie";
const ID_ZOMBIE = "proces:zombie-544240:informacja";
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
const iso = (ms) => new Date(ms).toISOString().replace(/\.\d+Z$/, "Z");
async function zrzut(strona, nazwa) {
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "alarmy-dzialania-" + nazwa + ".png"), fullPage: false });
}
async function czekajNaLicznik(warunek, ms = 8000) {
  for (const koniec = Date.now() + ms; Date.now() < koniec && !warunek(await licznik());) await pauza(100);
  return licznik();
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
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")), ZNACZNIKI_AXE);
}

async function otworz(przegladarka, trasa, opcje = {}) {
  const szerokosc = opcje.szerokosc || 1366;
  const kontekst = await przegladarka.newContext({ viewport: { width: szerokosc, height: szerokosc < 600 ? 800 : 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light" });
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
const czekajNaWidok = (strona) => strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 });
async function przejdz(strona, trasa) {
  await strona.evaluate((t) => { location.hash = t; }, trasa);
  await czekajNaWidok(strona);
}
const hash = (strona) => strona.evaluate(() => location.hash);
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
// Alarmy w tabelach `data-table` (grupy po obszarze): wiersz alarmu, jego rozwinięcie (jedno naraz, `?row=`) i menu „⋯” z czasami wyciszenia.
const wiersz = (strona, fragment) => strona.locator("#widok [data-table] tr[data-row]", { hasText: fragment });
const przyciski = (lokalizator) => lokalizator.locator("button").evaluateAll((p) => p.map((x) => x.textContent.trim()));
const przyciskCzasu = (lokalizator, tekst) => lokalizator.locator("button", { hasText: new RegExp("^" + tekst.replace(/\./g, "\\.") + "$") });
// Sekcje klocka `section` (Pulpit, strony szczegółów) mają klucz w `data-section`.
const sekcjaKlucz = (strona, klucz) => strona.locator(`#widok [data-section="${klucz}"]`);
const wierszePulpitu = (strona, grupa) => sekcjaKlucz(strona, "uwaga-grupa-" + grupa).locator("tr.data-table-row");
async function rozwin(strona, fragment) {
  const w = wiersz(strona, fragment);
  await w.waitFor({ timeout: 8000 });
  if ((await w.getAttribute("data-rozwiniety")) !== "true") await w.locator('[data-akcja="table-toggle"]').click();
  const szczegoly = strona.locator("#widok tr[data-detail]");
  await szczegoly.locator(".fact-list").waitFor({ timeout: 8000 });
  return szczegoly;
}
async function wybierzZMenu(strona, wierszAlarmu, etykieta) {
  await wierszAlarmu.locator('[data-akcja="more"]').click();
  await strona.locator('.action-menu-open [role="menuitem"]', { hasText: etykieta }).click();
}

/* Stan próbny zmieniany „po stronie serwera”: wyciszenie dokłada do alarmu pole `wyciszony`, jak robi to alerts.py. */
async function zmienStan(zmiana) {
  const stan = await fetch(STUB + "/api/stan").then((r) => r.json());
  zmiana(stan);
  await stub("/_stan", stan);
}
const alarmyNexusa = (stan) => stan.serwery[SERWER].alarmy;
const wycisz = (id, doMs) => zmienStan((stan) => { for (const a of alarmyNexusa(stan)) if (a.id === id) a.wyciszony = { od: iso(Date.now()), do: iso(doMs) }; });
const zdejmij = (id) => zmienStan((stan) => { for (const a of alarmyNexusa(stan)) if (a.id === id) delete a.wyciszony; });
async function potwierdzOkno(strona, tytulSukcesu) {
  const okno = strona.locator("#okno-akcji");
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  const tytul = (await okno.locator("h2").innerText()).trim();
  await strona.keyboard.press("Escape");
  await okno.waitFor({ state: "hidden", timeout: 5000 });
  return tytul === tytulSukcesu;
}

/* ---------- Karta alarmu: szybkie działania i wyciszenie z oknem potwierdzenia ---------- */

async function scenariuszSzybkichDzialan(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ALARMY);
  await wiersz(strona, "danaco-zapis-kontrola.service").waitFor({ timeout: 8000 });
  let usluga = await rozwin(strona, "danaco-zapis-kontrola.service");
  wynik("rozwinięty alarm usługi, która nie działa, ma „Uruchom usługę”", (await przyciski(usluga)).includes("Uruchom usługę"), (await przyciski(usluga)).join("|"));
  let zadanie = await rozwin(strona, "Kopia zapasowa nie została wykonana");
  wynik("rozwinięty alarm zadania ma „Uruchom teraz”", (await przyciski(zadanie)).includes("Uruchom teraz"), (await przyciski(zadanie)).join("|"));
  const dysk = await rozwin(strona, "Programy stoją, bo dysk");
  wynik("rozwinięty alarm dysku nie ma działań naprawczych, tylko wyciszenie", !(await przyciski(dysk)).some((t) => /Uruchom/.test(t)) && (await dysk.locator("summary").count()) === 1);
  wynik("w rozwinięciu jest „Co zrobić” z radą alarmu", /Co zrobić/.test(await dysk.innerText()));
  const ostrzezenie = await rozwin(strona, "zapełniony w 91%");
  wynik("ostrzeżenie nie ma wyciszenia, bo nie wysyła wiadomości", (await ostrzezenie.locator("summary").count()) === 0);
  zadanie = await rozwin(strona, "Kopia zapasowa nie została wykonana");
  wynik("alarm krytyczny zadania ma wyciszenie obok „Uruchom teraz”", (await zadanie.locator("summary").count()) === 1);

  const okno = strona.locator("#okno-akcji");
  usluga = await rozwin(strona, "danaco-zapis-kontrola.service");
  await usluga.locator("button", { hasText: "Uruchom usługę" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  let przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("„Uruchom usługę” idzie przez okno potwierdzenia z nazwą usługi", przygotowanie.akcja === "uruchom-usluge" && przygotowanie.cel.jednostka === "danaco-zapis-kontrola.service"
    && przygotowanie.serwer === SERWER && (await okno.locator("h2").innerText()).trim() === "Uruchomić usługę?", JSON.stringify(przygotowanie));
  wynik("„Uruchom usługę”: wykonanie kończy się wynikiem w oknie", await potwierdzOkno(strona, "Naprawa wykonana"));

  zadanie = await rozwin(strona, "Kopia zapasowa nie została wykonana");
  await zadanie.locator("button", { hasText: "Uruchom teraz" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("„Uruchom teraz” idzie przez okno potwierdzenia z nazwą zadania", przygotowanie.akcja === "uruchom-zadanie-teraz" && przygotowanie.cel.jednostka === "danaco-aio-kopia.timer"
    && (await okno.locator("h2").innerText()).trim() === "Uruchomić zadanie teraz?", JSON.stringify(przygotowanie));
  wynik("„Uruchom teraz”: wykonanie kończy się wynikiem w oknie", await potwierdzOkno(strona, "Naprawa wykonana"));

  await zmienStan((stan) => {
    const sekcjaUslug = stan.serwery[SERWER].uslugi;
    for (const u of Array.isArray(sekcjaUslug) ? sekcjaUslug : sekcjaUslug.lista) if (u.jednostka === "danaco-zapis-kontrola.service") { u.stan = "dziala"; u.pod_stan = "running"; }
  });
  await strona.waitForFunction(() => ![...document.querySelectorAll("#widok tr[data-detail]")].find((tr) => /Uruchom usługę/.test(tr.textContent)), null, { timeout: 10000 });
  wynik("usługa już działa: „Uruchom usługę” znika z rozwinięcia alarmu", true);
  wynik("szybkie działania: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszWyciszaniaAlarmu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ALARMY);
  const dysk = await rozwin(strona, "Programy stoją, bo dysk");
  const przelacznik = dysk.locator("summary");
  wynik("karta alarmu ma przełącznik „Wycisz”, a czasy są schowane", (await przelacznik.textContent()).trim() === "Wycisz" && (await przyciskCzasu(dysk, "4 godz.").isVisible()) === false);
  const styl = await przelacznik.evaluate((el) => { const c = getComputedStyle(el); return [c.display, c.borderTopWidth, c.listStyleType]; });
  wynik("przełącznik „Wycisz” ma wygląd przycisku także na szerokim ekranie (obramowanie, bez trójkąta listy)", JSON.stringify(styl) === JSON.stringify(["inline-flex", "1px", "none"]), JSON.stringify(styl));
  await przelacznik.focus();
  await strona.keyboard.press("Enter");
  await przyciskCzasu(dysk, "4 godz.").waitFor({ state: "visible", timeout: 3000 });
  wynik("klawisz Enter rozwija wybór czasu wyciszenia", JSON.stringify(await przyciski(dysk.locator(".alert-actions-czasy"))) === JSON.stringify(["1 godz.", "4 godz.", "24 godz.", "Do rana"]));
  await pauza(5500);
  wynik("odświeżenie stanu nie zwija rozwiniętego wyboru", await przyciskCzasu(dysk, "4 godz.").isVisible());
  await zrzut(strona, "menu-1366");

  const okno = strona.locator("#okno-akcji");
  await przyciskCzasu(dysk, "4 godz.").click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("wyciszenie idzie przez okno potwierdzenia z identyfikatorem alarmu i czasem", przygotowanie.akcja === "wycisz-alarm" && przygotowanie.serwer === SERWER
    && przygotowanie.cel.alarm === ID_DYSKU && przygotowanie.cel.na === "4h" && (await okno.locator("h2").innerText()).trim() === "Wyciszyć alarm?", JSON.stringify(przygotowanie));
  await zrzut(strona, "okno-wyciszenia");
  wynik("wyciszenie: wykonanie kończy się wynikiem w oknie", await potwierdzOkno(strona, "Alarm wyciszony"));

  await wycisz(ID_DYSKU, Date.now() + 4 * 3600 * 1000);
  const wierszDysku = wiersz(strona, "Programy stoją, bo dysk");
  await wierszDysku.locator(".badge", { hasText: "Wyciszony do" }).waitFor({ timeout: 10000 });
  wynik("wyciszony alarm jest widoczny z czasem końca", /Wyciszony do/.test(await wierszDysku.innerText()));
  wynik("wyciszony alarm ma przycisk „Zdejmij wyciszenie” zamiast wyboru czasu", (await przyciski(dysk)).includes("Zdejmij wyciszenie") && (await dysk.locator("summary").count()) === 0);
  wynik("filtr „Wyciszone” pokazuje licznik i tylko wyciszone alarmy", await (async () => {
    await strona.locator('[data-filter="wyciszone.tak"]').click();
    await pauza(200);
    return (await strona.locator("#widok tr[data-row]").count()) === 1 && /Programy stoją/.test(await strona.locator("#widok tr[data-row]").innerText()) && /Wyciszone \(1\)/.test(await strona.locator('[data-filter="wyciszone.tak"]').innerText());
  })());
  wynik("statystyka „Wyciszone” pokazuje 1", /1/.test(await strona.locator(".statistics-statystyka", { hasText: "Wyciszone" }).innerText()), await strona.locator(".statistics-statystyka", { hasText: "Wyciszone" }).innerText());
  await zrzut(strona, "wyciszony-1366");

  await (await rozwin(strona, "Programy stoją, bo dysk")).locator("button", { hasText: "Zdejmij wyciszenie" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const zdjecie = (await licznik()).ostatniePrzygotowanie;
  wynik("zdjęcie wyciszenia idzie przez okno z identyfikatorem alarmu", zdjecie.akcja === "zdejmij-wyciszenie-alarmu" && zdjecie.cel.alarm === ID_DYSKU && Object.keys(zdjecie.cel).length === 1
    && (await okno.locator("h2").innerText()).trim() === "Zdjąć wyciszenie alarmu?", JSON.stringify(zdjecie));
  wynik("zdjęcie wyciszenia: wykonanie kończy się wynikiem w oknie", await potwierdzOkno(strona, "Wyciszenie zdjęte"));
  await zdejmij(ID_DYSKU);
  await strona.waitForFunction(() => !document.querySelector("#widok tr[data-row] .badge-neutralna"), null, { timeout: 12000 });
  await strona.locator('[data-akcja="list-clear"]').first().click();
  await wiersz(strona, "Programy stoją, bo dysk").waitFor({ timeout: 5000 });
  wynik("po zdjęciu wyciszenia alarm wraca do zwykłego widoku", (await (await rozwin(strona, "Programy stoją, bo dysk")).locator("summary").count()) === 1);

  await wycisz(ID_DYSKU, Date.now() - 60000);
  await pauza(6500);
  wynik("wyciszenie, którego czas minął, nie jest pokazywane", (await wiersz(strona, "Programy stoją, bo dysk").locator(".badge", { hasText: "Wyciszony do" }).count()) === 0 && (await (await rozwin(strona, "Programy stoją, bo dysk")).locator("summary").count()) === 1);

  // Wyciszenie z menu „⋯” wiersza: ta sama akcja przez okno potwierdzenia.
  await wybierzZMenu(strona, wiersz(strona, "Programy stoją, bo dysk"), "Wycisz: 1 godz.");
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const zMenu = (await licznik()).ostatniePrzygotowanie;
  wynik("wyciszenie z menu wiersza idzie tą samą akcją z identyfikatorem alarmu i czasem", zMenu.akcja === "wycisz-alarm" && zMenu.cel.alarm === ID_DYSKU && zMenu.cel.na === "1h", JSON.stringify(zMenu));
  await strona.keyboard.press("Escape");
  wynik("wyciszanie: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszBlokadyNaprawIBledu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ALARMY);
  const dysk = await rozwin(strona, "Programy stoją, bo dysk");
  await stub("/_scenariusz", { przygotuj: "cel-zmienil-sie", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok" });
  await dysk.locator("summary").click();
  await przyciskCzasu(dysk, "1 godz.").click();
  const okno = strona.locator("#okno-akcji");
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("odmowa serwera przy wyciszaniu pokazuje tytuł i komunikat usługi", /Nie wyciszono alarmu/i.test(await okno.innerText()) && /Komunikat usługi dla kodu cel-zmienil-sie/.test(await okno.innerText()), (await okno.innerText()).replace(/\s+/g, " ").slice(0, 160));
  await strona.keyboard.press("Escape");
  wynik("po odmowie alarm nie jest wyciszony", (await wiersz(strona, "Programy stoją, bo dysk").locator(".badge", { hasText: "Wyciszony do" }).count()) === 0);
  wynik("blokada napraw: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Zaznaczanie: działania zbiorcze w jednym oknie, grupowanie i filtry ---------- */

async function scenariuszDzialanZbiorczych(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ALARMY + "?rodzaj=brak");
  await wiersz(strona, "Programy stoją, bo dysk").waitFor({ timeout: 8000 });
  wynik("bez grup: jedna tabela alarmów", (await strona.locator('#widok [data-table^="alarmy"]').count()) === 1);
  await wiersz(strona, "Programy stoją, bo dysk").locator('[data-akcja="table-select"]').check();
  await wiersz(strona, "Kopia zapasowa nie została wykonana").locator('[data-akcja="table-select"]').check();
  const pasek = strona.locator("#widok .data-table-bulk");
  wynik("pasek zbiorczy liczy zaznaczone alarmy", (await pasek.getAttribute("data-zaznaczone")) === "2", await pasek.innerText());
  wynik("pasek ma „Wycisz zaznaczone” i „Przygotuj naprawy”", /wycisz zaznaczone/i.test(await pasek.innerText()) && /przygotuj naprawy/i.test(await pasek.innerText()));
  await pasek.locator('[data-akcja="more"]').click();
  await strona.locator('.action-menu-open [data-akcja="bulk-mute-4h"]').click();
  const potwierdzenie = strona.locator("#okno-potwierdzenia");
  await potwierdzenie.locator('[data-akcja="confirm"]').waitFor({ timeout: 5000 });
  const tresc = (await potwierdzenie.innerText()).replace(/\s+/g, " ");
  wynik("jedno okno potwierdzenia wymienia oba alarmy, ryzyko i cofnięcie", /Wyciszyć zaznaczone alarmy\?/.test(tresc) && /Programy stoją/.test(tresc) && /Kopia zapasowa/.test(tresc) && /Ryzyko/.test(tresc) && /Czy da się cofnąć/i.test(tresc), tresc.slice(0, 260));
  wynik("samo otwarcie okna niczego nie wykonuje", (await licznik()).wykonaj === 0);
  await potwierdzenie.locator('[data-akcja="confirm"]').click();
  await czekajNaLicznik((l) => l.wykonaj >= 2);
  const l = await licznik();
  wynik("potwierdzenie wykonuje wyciszenie obu alarmów istniejącą akcją", l.wykonaj === 2 && l.ostatniePrzygotowanie.akcja === "wycisz-alarm", JSON.stringify(l.ostatniePrzygotowanie));
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 8000 });
  await strona.locator('[data-akcja="table-select-all"]').first().check();
  wynik("„Przygotuj naprawy” jest wyłączone bez przygotowanych napraw i podaje powód", (await pasek.locator('[data-akcja="alarm-bulk-repairs"]').getAttribute("aria-disabled")) === "true" && /nie ma przygotowanej naprawy/.test((await pasek.locator('[data-akcja="alarm-bulk-repairs"]').getAttribute("data-opis")) || ""));
  await pasek.locator('[data-akcja="alarm-bulk-repairs"]').click({ force: true });
  await pauza(300);
  wynik("„Przygotuj naprawy” bez przygotowanych napraw nie otwiera okna", !(await potwierdzenie.evaluate((el) => el.open)));
  await strona.locator('[data-wybor="rodzaj"] [data-wartosc="serwer"]').click();
  await pauza(300);
  wynik("grupowanie po serwerze: jeden nagłówek kolumn, jedna grupa z licznikiem i najgorszym stanem", (await strona.locator('#widok [data-table="alarmy"] thead').count()) === 1 && (await strona.locator('#widok [data-table="alarmy"] tr[data-group]').count()) === 1 && (await strona.locator('#widok tr[data-group] [data-akcja="table-group-count"]').innerText()) === "6" && /danaco-nexus/.test(await strona.locator('#widok tr[data-group]').innerText()));
  wynik("brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Szczegóły alarmu: sekcja działań, stan wyciszenia ---------- */

async function scenariuszSzczegolowAlarmu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ALARMY);
  const adres = await wiersz(strona, "Kopia zapasowa nie została wykonana").locator('a[data-akcja="table-action"]').getAttribute("href");
  await przejdz(strona, adres);
  const sekcjaDzialan = sekcjaKlucz(strona, "alarm-dzialania");
  await sekcjaDzialan.waitFor({ timeout: 8000 });
  wynik("szczegóły alarmu zadania: „Uruchom teraz” i cztery czasy wyciszenia", JSON.stringify(await przyciski(sekcjaDzialan)) === JSON.stringify(["Uruchom teraz", "1 godz.", "4 godz.", "24 godz.", "Do rana"]), (await przyciski(sekcjaDzialan)).join("|"));
  const okno = strona.locator("#okno-akcji");
  await przyciskCzasu(sekcjaDzialan, "Do rana").click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("wyciszenie „do jutra rana” ze szczegółów idzie przez okno", przygotowanie.akcja === "wycisz-alarm" && przygotowanie.cel.alarm === ID_ZADANIA && przygotowanie.cel.na === "rano", JSON.stringify(przygotowanie));
  await strona.keyboard.press("Escape");

  await wycisz(ID_ZADANIA, Date.now() + 3 * 3600 * 1000);
  await strona.waitForFunction(() => /Alarm jest wyciszony do/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("wyciszony alarm: komunikat z czasem końca i „Zdejmij wyciszenie”", (await przyciski(sekcjaDzialan)).includes("Zdejmij wyciszenie") && (await przyciski(sekcjaDzialan)).includes("Uruchom teraz")
    && !(await przyciski(sekcjaDzialan)).includes("4 godz."));
  wynik("wyciszony alarm: wiersz „Wyciszony do” w skrócie", /Wyciszony do/.test(await sekcjaKlucz(strona, "fakty").innerText()));
  await zrzut(strona, "szczegoly-1366");
  await przejdz(strona, "#/serwer/danaco-nexus/alarmy/" + encodeURIComponent("brak:takiego:krytyczny"));
  wynik("alarm, którego nie ma: komunikat bez działań", /już nie występuje/.test(await strona.locator("#widok").innerText()) && (await sekcjaKlucz(strona, "alarm-dzialania").count()) === 0);
  wynik("szczegóły: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Historia minionych alarmów: oba serwery, filtry, stany ---------- */

const HISTORIA = ALARMY + "?karta=historia";
const wiersze = (strona) => strona.locator('#widok [data-table="alarmy-historia"] tr[data-row]');
const tekstWiersza = (lokalizator) => lokalizator.evaluate((x) => x.textContent.replace(/\s+/g, " "));
const kolumny = (strona) => strona.locator('#widok [data-table="alarmy-historia"] thead th').evaluateAll((l) => l.map((x) => x.textContent.trim()).filter(Boolean));
async function czekajNaHistorie(strona) {
  await strona.locator('#widok [data-table="alarmy-historia"], #widok [data-stan-zasobu="empty"], #widok [data-stan-zasobu="error"]').first().waitFor({ timeout: 10000 });
}

async function scenariuszHistoriiAlarmow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, HISTORIA);
  await czekajNaHistorie(strona);
  const l = await czekajNaLicznik((x) => (x.historiaAlarmow || []).length >= 2);
  wynik("historia: odczyt idzie do obu serwerów", [...(l.historiaAlarmow || [])].sort().join(",") === "danaco-nexus,danaco-server", (l.historiaAlarmow || []).join(","));
  wynik("historia: domyślnie minione alarmy bieżącego serwera, od najnowszego", await wiersze(strona).count() === 3
    && /Dysk/.test(await tekstWiersza(wiersze(strona).nth(0))) && /Usługa/.test(await tekstWiersza(wiersze(strona).nth(1))) && /Zadanie/.test(await tekstWiersza(wiersze(strona).nth(2))));
  wynik("historia: kolumny od kiedy do kiedy i czas trwania", JSON.stringify((await kolumny(strona)).slice(0, 3)) === JSON.stringify(["Początek", "Koniec", "Czas"]) && /1 godz\. 40 min/.test(await tekstWiersza(wiersze(strona).nth(0))), await tekstWiersza(wiersze(strona).nth(0)));
  wynik("historia: bez kolumny serwera przy jednym serwerze", !(await kolumny(strona)).includes("Serwer"));
  await zrzut(strona, "historia-1366");

  await strona.locator('[data-wybor="serwer"] [data-wartosc="wszystkie"]').click();
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="alarmy-historia"] tr[data-row]').length === 4, null, { timeout: 5000 });
  wynik("historia: „Wszystkie” łączy wpisy i pokazuje kolumnę serwera", (await kolumny(strona)).includes("Serwer") && /danaco-server/.test(await strona.locator("#widok").innerText()));
  await strona.locator('[data-filter="obszar.kopie"]').click();
  await pauza(200);
  wynik("historia: filtr rodzaju zawęża do wybranego rodzaju", await wiersze(strona).count() === 1 && /Kopie zapasowe/.test(await tekstWiersza(wiersze(strona).first())));
  await strona.locator('[data-filter="serwer.danaco-nexus"]').click();
  await pauza(200);
  wynik("historia: filtr bez pasujących wpisów pokazuje komunikat z „Wyczyść”", /Nic nie pasuje do filtrów/.test(await strona.locator("#widok").innerText())
    && (await strona.locator('#widok [data-akcja="list-clear"]').count()) >= 1);
  await strona.locator('#widok [data-akcja="list-clear"]').first().click();
  await pauza(200);
  wynik("historia: „Wyczyść” przywraca wszystkie wpisy zakresu", await wiersze(strona).count() === 4 && /4 z 4/.test(await strona.locator('[data-licznik]').first().innerText()));

  await przejdz(strona, `#/serwer/danaco-server/alarmy?karta=historia`);
  await czekajNaHistorie(strona);
  wynik("historia: na stronie drugiego serwera domyślnie jego wpisy", await wiersze(strona).count() === 1 && /Kopie zapasowe/.test(await tekstWiersza(wiersze(strona).first())));
  wynik("historia: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszStanowHistorii(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", alarmyHistoria: "pusta" });
  const pusta = await otworz(przegladarka, HISTORIA);
  await czekajNaHistorie(pusta.strona);
  wynik("historia: pusta lista z komunikatem", /Brak minionych alarmów/.test(await pusta.strona.locator("#widok").innerText()) && await wiersze(pusta.strona).count() === 0);
  wynik("historia: pusta, brak błędów skryptu", pusta.bledy.length === 0, pusta.bledy.join(" | "));
  await pusta.kontekst.close();

  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "blad", alarmyHistoria: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, HISTORIA);
  const blok = strona.locator('#widok [data-stan-zasobu="error"]');
  await blok.waitFor({ timeout: 10000 });
  wynik("historia: błąd pobierania z komunikatem i „Spróbuj ponownie”", /Nie udało się pobrać historię alarmów|Nie udało się pobrać historii alarmów/.test(await blok.innerText()) && (await blok.locator('[data-akcja="retry"]').count()) === 1, (await blok.innerText()).slice(0, 120));
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", alarmyHistoria: "ok" });
  await blok.locator('[data-akcja="retry"]').click();
  await czekajNaHistorie(strona);
  await strona.locator('#widok [data-table="alarmy-historia"]').waitFor({ timeout: 10000 });
  wynik("historia: ponowienie po błędzie pokazuje listę", (await strona.locator('#widok [data-stan-zasobu="error"]').count()) === 0 && await wiersze(strona).count() === 3);
  wynik("historia: błąd, brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Pulpit: informacje osobno od problemów, wyciszone w jednej linii ---------- */

async function scenariuszPulpitu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/");
  await wierszePulpitu(strona, "krytyczne").first().waitFor({ timeout: 8000 });
  wynik("Pulpit: alarmy w grupach — krytyczne (3), ostrzeżenia (2), informacje (1)", (await wierszePulpitu(strona, "krytyczne").count()) === 3 && (await wierszePulpitu(strona, "ostrzezenia").count()) === 2
    && (await wierszePulpitu(strona, "informacje").count()) === 1);
  const informacje = sekcjaKlucz(strona, "uwaga-grupa-informacje");
  wynik("Pulpit: informacje są w osobnej, domyślnie zwiniętej grupie", /setup\.sh/.test(await informacje.locator("tr.data-table-row").textContent()) && (await informacje.locator(".section-body").isHidden())
    && (await sekcjaKlucz(strona, "uwaga-grupa-krytyczne").locator("tr.data-table-row", { hasText: "setup.sh" }).count()) === 0);
  wynik("Pulpit: licznik grupy i filtry (Poziom, Szukaj) są nad grupami", /Krytyczne \(3\)/.test(await sekcjaKlucz(strona, "uwaga-grupa-krytyczne").innerText()) && (await sekcjaKlucz(strona, "uwaga-pulpit").locator("[data-filter-list] .filter-list-search-input").count()) === 1);
  await zrzut(strona, "pulpit-1366");

  // Panel szczegółów alarmu z „Otwórz jako stronę” i czynnościami (pakiet „szczegoly” ładuje się przy alarmach).
  const wierszDysku = wierszePulpitu(strona, "krytyczne").filter({ hasText: "Programy stoją" });
  await dtKlikAkcje(wierszDysku.locator('[data-akcja="table-action"]'));
  const panel = strona.locator("[data-detail-panel]");
  await panel.waitFor({ timeout: 8000 });
  await panel.locator('[data-sekcja="akcje"] button', { hasText: "Wycisz 4 godz." }).waitFor({ timeout: 10000 });
  wynik("Pulpit: „Szczegóły” otwiera panel alarmu z „Otwórz jako stronę” do adresu alarmu i czynnościami", /Programy stoją/.test(await panel.innerText()) && /panel=/.test(await hash(strona))
    && /#\/serwer\/danaco-nexus\/alarmy\//.test(await panel.locator('[data-akcja="panel-page"]').getAttribute("href")));
  await zrzut(strona, "dashboard-panel-1366");
  await strona.keyboard.press("Escape");
  await panel.waitFor({ state: "detached", timeout: 3000 });
  wynik("Pulpit: Esc zamyka panel i usuwa ?panel= z adresu", !/panel=/.test(await hash(strona)));

  // Zaznaczenie grupy → jedno okno wyciszenia dla trzech alarmów krytycznych.
  const tabelaKrytycznych = strona.locator('[data-table="uwaga-krytyczne"]');
  await tabelaKrytycznych.locator('[data-akcja="table-select-all"]').check();
  wynik("Pulpit: zaznaczenie grupy pokazuje pasek działań zbiorczych z wyciszeniem", (await tabelaKrytycznych.locator('[data-akcja="uwaga-wycisz-4h"]').count()) === 1 && /Zaznaczone: 3/.test(await tabelaKrytycznych.locator(".data-table-bulk").innerText()));
  await tabelaKrytycznych.locator('[data-akcja="uwaga-wycisz-4h"]').click();
  const oknoZbiorcze = strona.locator("#okno-potwierdzenia");
  await oknoZbiorcze.waitFor({ state: "visible", timeout: 8000 });
  wynik("Pulpit: wyciszenie zbiorcze to jedno okno potwierdzenia dla trzech alarmów", /Wyciszyć 3 alarmy\?/.test(await oknoZbiorcze.locator("h2").innerText()) && (await oknoZbiorcze.locator('[data-akcja="confirm"]').count()) === 1);
  const przedWykonaniami = ((await licznik()).wykonania || []).length;
  await oknoZbiorcze.locator('[data-akcja="confirm"]').click();
  await oknoZbiorcze.waitFor({ state: "hidden", timeout: 10000 });
  const wykonania = ((await licznik()).wykonania || []).slice(przedWykonaniami);
  wynik("Pulpit: po zatwierdzeniu wykonują się trzy wyciszenia zwykłą drogą akcji", wykonania.length === 3 && wykonania.every((w) => w.akcja === "wycisz-alarm" && w.cel.na === "4h"), JSON.stringify(wykonania));

  await wycisz(ID_DYSKU, Date.now() + 3600 * 1000);
  await wierszDysku.locator(".badge", { hasText: "Wyciszony do" }).waitFor({ timeout: 10000 });
  wynik("Pulpit: wyciszony alarm krytyczny zostaje na liście z oznaczeniem „Wyciszony do”", (await wierszePulpitu(strona, "krytyczne").count()) === 3);
  await wierszDysku.scrollIntoViewIfNeeded();
  await zrzut(strona, "dashboard-wyciszony-1366");

  await zmienStan((stan) => {
    for (let i = 1; i <= 4; i += 1) alarmyNexusa(stan).push({ id: `powiadomienie:usluga-${i}.service:informacja`, poziom: "informacja", obszar: "powiadomienie", tekst: `W ostatniej dobie usługa usluga-${i}.service na chwilę przestała działać.`,
      od: iso(Date.now() - i * 60000), cel: `usluga-${i}.service`, rada: "Jeśli to się powtarza, sprawdź jej dziennik." });
  });
  await strona.waitForFunction(() => document.querySelectorAll('[data-section="uwaga-grupa-informacje"] tr.data-table-row').length === 3, null, { timeout: 10000 });
  await sekcjaKlucz(strona, "uwaga-grupa-informacje").locator('[data-akcja="section-toggle"]').click();
  const wiecej = sekcjaKlucz(strona, "uwaga-grupa-informacje").locator('[data-akcja="uwaga-more"]');
  wynik("Pulpit: informacji pokazuje najwyżej trzy, a „Pokaż jeszcze 2” rozwija resztę (stan w adresie)", /Pokaż jeszcze 2/i.test(await wiecej.innerText()));
  await wiecej.click();
  await strona.waitForFunction(() => document.querySelectorAll('[data-section="uwaga-grupa-informacje"] tr.data-table-row').length === 5, null, { timeout: 5000 });
  wynik("Pulpit: rozwinięta grupa jest w adresie (?more=informacje)", /more=informacje/.test(await hash(strona)));
  wynik("Pulpit: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszPulpituBezPowaznychProblemow(przegladarka) {
  await zmienStan((stan) => { stan.serwery[SERWER].alarmy = alarmyNexusa(stan).filter((a) => a.poziom === "informacja"); });
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/");
  await sekcjaKlucz(strona, "uwaga-pulpit").waitFor({ timeout: 8000 });
  wynik("Pulpit bez poważnych problemów: komunikat „wszystko w porządku” i informacje poniżej", /wszystko w porządku/.test(await sekcjaKlucz(strona, "uwaga-pulpit").innerText())
    && await wierszePulpitu(strona, "informacje").count() === 1 && (await wierszePulpitu(strona, "krytyczne").count()) === 0);
  await zmienStan((stan) => { stan.serwery[SERWER].alarmy = []; });
  await strona.waitForFunction(() => !document.querySelector('[data-section="uwaga-grupa-informacje"]'), null, { timeout: 10000 });
  wynik("Pulpit bez alarmów: nie ma pustych grup ani tabel", (await sekcjaKlucz(strona, "uwaga-pulpit").locator("[data-table]").count()) === 0);
  wynik("Pulpit bez problemów: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Dziennik napraw: czytelne nazwy i cel nowych akcji ---------- */

async function scenariuszNazwDziennika(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", alarmyHistoria: "ok", dziennikAlarmy: true });
  const { kontekst, strona, bledy } = await otworz(przegladarka, `#/serwer/${SERWER}/naprawy`);
  await strona.locator('[data-table="naprawy"] tr[data-row]').first().waitFor({ timeout: 10000 });
  const tekst = (await strona.locator('[data-table="naprawy"]').innerText()).replace(/\s+/g, " ");
  wynik("dziennik napraw: nazwy akcji wyciszenia po polsku", /Wyciszenie alarmu/.test(tekst) && /Zdjęcie wyciszenia alarmu/.test(tekst), tekst.slice(0, 200));
  wynik("dziennik napraw: cel pokazuje rodzaj, element i czas, bez identyfikatora technicznego", /Zadanie zaplanowane danaco-aio-kopia, na do najbliższej godziny 8:00 rano/.test(tekst) && /Dysk \/danaco-nexus, na 4 godziny/.test(tekst) && !/zadanie:danaco-aio-kopia/.test(tekst), tekst.slice(0, 300));
  wynik("dziennik napraw: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Telefon 400 px i dostępność (axe-core) ---------- */

async function scenariuszTelefonuIDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  for (const szerokosc of [400, 1366]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, ALARMY, { szerokosc });
    await wycisz(ID_ZADANIA, Date.now() + 3600 * 1000);
    await strona.locator(".badge", { hasText: "Wyciszony do" }).first().waitFor({ timeout: 10000 });
    await (await rozwin(strona, "Programy stoją, bo dysk")).locator("summary").click();
    await strona.evaluate(() => document.activeElement.blur());
    if (szerokosc === 400) await zrzut(strona, "alarmy-400");
    wynik(`${szerokosc} px: alarmy z menu wyciszenia bez przewijania w poziomie`, await bezNadmiaru(strona));
    const male = await strona.locator("#widok .alert-actions-wiersz button, #widok .alert-actions-przelacznik").evaluateAll((p) => p.filter((x) => x.getBoundingClientRect().height < 24).length);
    wynik(`${szerokosc} px: przyciski działań mają co najmniej 24 px`, male === 0, String(male));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`dostępność ${szerokosc} px: lista alarmów z działaniami i historia`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await przejdz(strona, "#/");
    await wierszePulpitu(strona, "informacje").first().waitFor({ state: "attached", timeout: 8000 });
    if (szerokosc === 400) await zrzut(strona, "pulpit-400");
    wynik(`${szerokosc} px: Pulpit z informacjami bez przewijania w poziomie`, await bezNadmiaru(strona));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`dostępność ${szerokosc} px: Pulpit z informacjami i wyciszonymi`, naruszenia.length === 0, naruszenia.join("; "));
    }
    const adres = await (async () => { await przejdz(strona, ALARMY); return wiersz(strona, "Kopia zapasowa nie została wykonana").locator('a[data-akcja="table-action"]').getAttribute("href"); })();
    await przejdz(strona, adres);
    await sekcjaKlucz(strona, "alarm-dzialania").waitFor({ timeout: 8000 });
    wynik(`${szerokosc} px: szczegóły alarmu bez przewijania w poziomie`, await bezNadmiaru(strona));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`dostępność ${szerokosc} px: szczegóły alarmu`, naruszenia.length === 0, naruszenia.join("; "));
    }
    if (!axe) console.log("POMIN  brak axe-core: dostępność nie sprawdzona");
    wynik(`${szerokosc} px: brak błędów skryptu`, bledy.length === 0, bledy.join(" | "));
    await kontekst.close();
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
    const wszystkie = {
      scenariuszSzybkichDzialan, scenariuszWyciszaniaAlarmu, scenariuszBlokadyNaprawIBledu, scenariuszDzialanZbiorczych, scenariuszSzczegolowAlarmu, scenariuszHistoriiAlarmow,
      scenariuszStanowHistorii, scenariuszPulpitu, scenariuszPulpituBezPowaznychProblemow, scenariuszNazwDziennika, scenariuszTelefonuIDostepnosci,
    };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", alarmyHistoria: "ok" });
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
