// Scenariusze przycisków „Przygotuj naprawę” w karcie alarmu (naprawy etapu 2: Veeam, zombie, zapis na dysk, sprzątanie dysku i kosza, pamięć, wdrożenie konfiguracji)
// w prawdziwej przeglądarce na serwerze próbnym API (`stub-api.cjs` + `stub-repairs.cjs`). Pakiet na żądanie `repairs` składa ten sam program, co usługa.
// Uruchomienie: node repair-actions.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./kolejka.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const SERWER = "danaco-nexus";
const ALARMY = `#/serwer/${SERWER}/alarmy`;
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const PRZEBIEG = "rar-20261021120000-abc123";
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
  if (process.env.DANACO_ZRZUTY) fs.mkdirSync(process.env.DANACO_ZRZUTY, { recursive: true });
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "repair-actions-" + nazwa + ".png"), fullPage: false });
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
const czekajNaWidok = (strona) => strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 });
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
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
/* Alarm w tabeli `data-table`: rozwija wiersz z danym tekstem i zwraca jego rozwinięcie (przyciski napraw są w rozwinięciu; jedno rozwinięcie naraz). */
async function karta(strona, fragment, czas = 15000) {
  const wiersz = strona.locator("#widok tr[data-row]", { hasText: fragment });
  await wiersz.waitFor({ timeout: czas });
  if ((await wiersz.getAttribute("data-rozwiniety")) !== "true") await wiersz.locator('[data-akcja="table-toggle"]').click();
  const szczegoly = strona.locator("#widok tr[data-detail]");
  await szczegoly.locator(".fact-list").waitFor({ timeout: czas });
  return szczegoly;
}
const przyciski = (lokalizator) => lokalizator.locator("button").evaluateAll((p) => p.map((x) => x.textContent.trim()));

async function zmienStan(zmiana) {
  const stan = await fetch(STUB + "/api/stan").then((r) => r.json());
  zmiana(stan);
  await stub("/_stan", stan);
}
const dodajAlarmy = (alarmy) => zmienStan((stan) => { stan.serwery[SERWER].alarmy.push(...alarmy); });
const alarm = (id, poziom, obszar, tekst, cel) => ({ id, poziom, obszar, tekst, od: iso(Date.now() - 600000), cel: cel === undefined ? null : cel, rada: "Rada próbna." });

/* Naprawy bez hasła idą przez okno klocka `confirm` (`#okno-potwierdzenia`); po wykonaniu kolejne kroki (cofnięcie, uruchomienie kopii) otwierają się jedno po drugim w takim samym oknie.
   Czynność z hasłem Danaco Official adapter przekazuje dawnemu oknu naprawy (`#okno-akcji`), dopóki adapter nie zbiera hasła w `confirm`. */
async function otworzOkno(strona, przycisk) {
  const okno = strona.locator("#okno-potwierdzenia");
  await przycisk.click();
  await okno.waitFor({ state: "visible", timeout: 10000 });
  return okno;
}
/* Wykonuje naprawę w oknie `confirm` i czeka na zapis wykonania w usłudze; zwraca liczbę przygotowań sprzed wykonania (dla `kolejneOkno`). */
async function wykonajWOknie(strona, okno) {
  const przed = await licznik();
  await okno.locator('[data-akcja="confirm"]').click();
  for (const koniec = Date.now() + 10000; Date.now() < koniec && (await licznik()).wykonaj === przed.wykonaj;) await pauza(100);
  return przed.przygotuj;
}
/* Okno kolejnego kroku po naprawie: otwiera się po nowym przygotowaniu (licznik większy niż `przedPrzygotowaniami`). */
async function kolejneOkno(strona, przedPrzygotowaniami) {
  const okno = strona.locator("#okno-potwierdzenia");
  for (const koniec = Date.now() + 10000; Date.now() < koniec && (await licznik()).przygotuj <= przedPrzygotowaniami;) await pauza(100);
  await okno.waitFor({ state: "visible", timeout: 10000 });
  return okno;
}
async function zamknijOkno(strona) {
  await strona.keyboard.press("Escape");
  await strona.locator("#okno-potwierdzenia").waitFor({ state: "hidden", timeout: 5000 });
}
/* Dawne okno naprawy (czynność z hasłem). */
async function otworzOknoZHaslem(strona, przycisk) {
  const okno = strona.locator("#okno-akcji");
  await przycisk.click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  return okno;
}
async function wykonajWOknieZHaslem(strona, okno, haslo) {
  if (haslo) await okno.locator("#okno-haslo").fill(haslo);
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
}
async function zamknijOknoZHaslem(strona) {
  await strona.keyboard.press("Escape");
  await strona.locator("#okno-akcji").waitFor({ state: "hidden", timeout: 5000 });
}
const ostatniePrzygotowanie = async () => (await licznik()).ostatniePrzygotowanie;

/* ---------- Zombie i zapis na dysk: przyciski na kartach z próbnego stanu, kroki po naprawie ---------- */
async function scenariuszZombieIZapisu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ALARMY);
  const stan = await fetch(STUB + "/api/stan").then((r) => r.json());
  const rodzic = stan.serwery[SERWER].procesy.zombie[0].rodzic;
  await stub("/_ustaw", { naprawy_skutek: "brak" });
  const zombie = await karta(strona, "setup.sh (PID 544240)");
  await zombie.locator("button", { hasText: /^Przygotuj naprawę$/ }).waitFor({ timeout: 15000 });
  wynik("rozwinięty alarm zombie ma „Przygotuj naprawę” po załadowaniu pakietu na żądanie", true);
  const okno = await otworzOkno(strona, zombie.locator("button", { hasText: /^Przygotuj naprawę$/ }));
  const p = await ostatniePrzygotowanie();
  wynik("zombie: przygotowanie niesie numer zombie, numer i czas startu rodzica", p.akcja === "zombie-reap" && p.serwer === SERWER && p.cel.pid === 544240 && p.cel.rodzic_pid === rodzic.pid && p.cel.rodzic_start === rodzic.start, JSON.stringify(p));
  wynik("zombie: okno pokazuje tytuł i dokładne polecenie z usługi", /Poprosić program nadrzędny/.test(await okno.locator("h2").innerText()) && /zombie-reap/.test(await okno.innerText()));
  const przedZombie = await wykonajWOknie(strona, okno);
  await kolejneOkno(strona, przedZombie);
  const dalej = await ostatniePrzygotowanie();
  wynik("brak skutku: po naprawie otwiera się okno zakończenia programu nadrzędnego (zakoncz-proces z rodzicem zombie)", dalej.akcja === "zakoncz-proces" && dalej.cel.pid === rodzic.pid && dalej.cel.start === rodzic.start, JSON.stringify(dalej));
  await zamknijOkno(strona);

  const dysk = await karta(strona, "Programy stoją, bo dysk");
  await dysk.locator("button", { hasText: "Przygotuj naprawę: ogranicz zapis" }).waitFor({ timeout: 15000 });
  wynik("alarm przeciążenia dysku: odczyt wyboru procesu i przycisk „ogranicz zapis”", ((await licznik()).naprawyOdczyty || []).includes(`io-throttle-select@${SERWER}`));
  await stub("/_ustaw", { naprawy_skutek: "ok" });
  const oknoZapisu = await otworzOkno(strona, dysk.locator("button", { hasText: "Przygotuj naprawę: ogranicz zapis" }));
  const zapis = await ostatniePrzygotowanie();
  wynik("zapis: cel z propozycji odczytu (proces, start, limit, urządzenie)", zapis.akcja === "io-throttle" && zapis.cel.pid === 300 && zapis.cel.limit_mib === 50 && zapis.cel.urzadzenie === "/dev/md5", JSON.stringify(zapis));
  const przedZapisem = await wykonajWOknie(strona, oknoZapisu);
  await kolejneOkno(strona, przedZapisem);
  const cofniecie = await ostatniePrzygotowanie();
  wynik("po zapisie okno proponuje cofnięcie z identyfikatorem przebiegu", cofniecie.akcja === "io-throttle-restore" && cofniecie.cel.przebieg === PRZEBIEG && Object.keys(cofniecie.cel).length === 1, JSON.stringify(cofniecie));
  await zamknijOkno(strona);
  wynik("zombie i zapis: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Dysk, kosz, pamięć podręczna, kopia, pamięć, konfiguracja: osobne karty z dołożonymi alarmami ---------- */
async function scenariuszDyskuKopiiIKonfiguracji(przegladarka) {
  await dodajAlarmy([
    alarm("dysk:/danaco-nexus:krytyczny", "krytyczny", "dysk", "Dysk /danaco-nexus jest zapełniony w 96% (zostało 20 GiB). Gdy miejsce się skończy, programy nie zapiszą danych.", "/danaco-nexus"),
    alarm("kontrola:zajetosc-dysku:pamiec-node-kompilacja:ostrzezenie", "ostrzezenie", "kontrola", "Zajętość dysku: ponad limit 12 GB: /danaco-nexus/danaco-cache/build/node 12,1 GB", "zajetosc-dysku"),
    alarm("kopie:brak:krytyczny", "krytyczny", "kopie", "Serwer nie ma udanej kopii zapasowej. Ostatnia próba (2026-10-13 o 22:02) nie udała się: nie ma katalogu pamięci różnicowej kopii (/danaco-nexus/danaco-cache/system/backup-snapshots)."),
    alarm("pamiec:dostepna:krytyczny", "krytyczny", "pamiec", "Zostało mało wolnej pamięci RAM: 4% (1,0 GiB). Gdy się skończy, system zacznie zamykać programy."),
    alarm("kontrola:danaco-config:wdrozenie-danaco-nexus-danaco-server-config:krytyczny", "krytyczny", "kontrola", "Zgodność konfiguracji serwerów: deploy/danaco-config-deploy --check: kod 1, Serwer nexus: zgodne 516, różnice 3", "danaco-config"),
  ]);
  const { kontekst, strona, bledy } = await otworz(przegladarka, ALARMY);
  const dysk = await karta(strona, "Dysk /danaco-nexus jest zapełniony");
  await dysk.locator("button", { hasText: "Przygotuj sprzątanie" }).waitFor({ timeout: 15000 });
  await dysk.scrollIntoViewIfNeeded();
  await zrzut(strona, "karta-dysku-1366");
  wynik("alarm krytyczny dysku przy koszu 41 GiB: sprzątanie i opróżnienie kosza", JSON.stringify(await przyciski(dysk)).includes("Przygotuj opróżnienie kosza"), (await przyciski(dysk)).join("|"));
  let okno = await otworzOkno(strona, dysk.locator("button", { hasText: "Przygotuj sprzątanie" }));
  let p = await ostatniePrzygotowanie();
  wynik("sprzątanie: obszar „wszystkie” i punkt dysku z alarmu", p.akcja === "disk-cleanup-run" && p.cel.obszar === "wszystkie" && p.cel.punkt === "/danaco-nexus", JSON.stringify(p));
  const przedSprzataniem = await wykonajWOknie(strona, okno);
  await kolejneOkno(strona, przedSprzataniem);
  wynik("po sprzątaniu otwiera się okno cofnięcia z kosza", (await ostatniePrzygotowanie()).akcja === "disk-cleanup-restore");
  await zamknijOkno(strona);
  okno = await otworzOkno(strona, dysk.locator("button", { hasText: "Przygotuj opróżnienie kosza" }));
  p = await ostatniePrzygotowanie();
  wynik("opróżnienie kosza: akcja trash-empty bez parametrów, ryzyko wysokie w oknie", p.akcja === "trash-empty" && Object.keys(p.cel).length === 0 && /wysokie/i.test(await okno.locator('[data-confirm="risk"]').innerText()), JSON.stringify(p));
  await zamknijOkno(strona);

  const pamiecPodreczna = await karta(strona, "ponad limit 12 GB");
  await otworzOkno(strona, pamiecPodreczna.locator("button", { hasText: "Przygotuj sprzątanie" }));
  p = await ostatniePrzygotowanie();
  wynik("pamięć podręczna: obszar z klucza kontroli", p.akcja === "disk-cleanup-run" && p.cel.obszar === "node-kompilacja" && p.cel.punkt === undefined, JSON.stringify(p));
  await zamknijOkno(strona);

  const kopia = await karta(strona, "nie ma katalogu pamięci różnicowej kopii");
  await kopia.locator("button", { hasText: "Przygotuj naprawę: katalog migawek" }).waitFor({ timeout: 8000 });
  okno = await otworzOkno(strona, kopia.locator("button", { hasText: "Przygotuj naprawę: katalog migawek" }));
  p = await ostatniePrzygotowanie();
  wynik("kopia: katalog migawek z komunikatu alarmu", p.akcja === "veeam-difference-storage-create" && p.cel.katalog === "/danaco-nexus/danaco-cache/system/backup-snapshots", JSON.stringify(p));
  const przedKopia = await wykonajWOknie(strona, okno);
  await kolejneOkno(strona, przedKopia);
  p = await ostatniePrzygotowanie();
  wynik("uruchomienie kopii niesie nazwę zadania ze stanu", p.akcja === "veeam-job-start" && p.cel.zadanie === "vspc-danaco-nexus-14d_retention", JSON.stringify(p));
  await zamknijOkno(strona);

  const pamiec = await karta(strona, "Zostało mało wolnej pamięci RAM");
  await pamiec.locator("button", { hasText: "Przygotuj naprawę: restart usługi" }).waitFor({ timeout: 15000 });
  await otworzOkno(strona, pamiec.locator("button", { hasText: "Przygotuj naprawę: restart usługi" }));
  p = await ostatniePrzygotowanie();
  wynik("pamięć: propozycja z odczytu wyboru (restart usługi)", p.akcja === "restart-uslugi" && p.cel.jednostka === "danaco-analysis.service", JSON.stringify(p));
  await zamknijOkno(strona);

  const konfiguracja = await karta(strona, "Zgodność konfiguracji serwerów");
  await konfiguracja.locator("button", { hasText: "Przygotuj naprawę: services/code-cli" }).waitFor({ timeout: 15000 });
  wynik("konfiguracja: przycisk na każdy obszar z odczytu", JSON.stringify(await przyciski(konfiguracja)).includes("Przygotuj naprawę: layout/server"), (await przyciski(konfiguracja)).join("|"));
  const oknoHasla = await otworzOknoZHaslem(strona, konfiguracja.locator("button", { hasText: "Przygotuj naprawę: layout/server" }));
  p = await ostatniePrzygotowanie();
  wynik("konfiguracja: obszar i serwer z klucza alarmu", p.akcja === "config-deploy-area" && p.cel.obszar === "layout/server" && p.serwer === SERWER, JSON.stringify(p));
  wynik("konfiguracja: czynność z hasłem Danaco Official idzie dawnym oknem z polem hasła", await oknoHasla.locator("#okno-haslo").isVisible());
  await wykonajWOknieZHaslem(strona, oknoHasla, "haslo-probne");
  const wykonania = (await licznik()).naprawyWykonania;
  wynik("konfiguracja: wykonanie niesie hasło, a okno proponuje cofnięcie", wykonania[wykonania.length - 1].akcja === "config-deploy-area" && wykonania[wykonania.length - 1].haslo === true
    && (await przyciski(oknoHasla.locator(".okno-naprawy-nastepne"))).includes("Przygotuj cofnięcie"));
  await zamknijOknoZHaslem(strona);
  wynik("dysk, kopia i konfiguracja: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Kopia bez błędu katalogu: uruchomienie zadania; alarmy bez naprawy z tego pakietu ---------- */
async function scenariuszKopiiBezKataloguIAlarmowObcych(przegladarka) {
  await dodajAlarmy([alarm("kopie:nieudana:ostrzezenie", "ostrzezenie", "kopie", "Ostatnia próba (2026-10-20 o 22:00) nie udała się: Gateway is not available."),
    alarm("pamiec:oom:informacja", "informacja", "pamiec", "Od uruchomienia serwera system musiał zamknąć 67 procesów z powodu braku pamięci RAM.")]);
  const { kontekst, strona, bledy } = await otworz(przegladarka, ALARMY);
  const kopia = await karta(strona, "Gateway is not available");
  await kopia.locator("button", { hasText: "Przygotuj naprawę: uruchom kopię" }).waitFor({ timeout: 15000 });
  await otworzOkno(strona, kopia.locator("button", { hasText: "Przygotuj naprawę: uruchom kopię" }));
  const p = await ostatniePrzygotowanie();
  wynik("kopia bez błędu katalogu: uruchomienie zadania", p.akcja === "veeam-job-start" && p.cel.zadanie === "vspc-danaco-nexus-14d_retention", JSON.stringify(p));
  await zamknijOkno(strona);
  wynik("alarm informacyjny o OOM i alarm usługi nie dostają „Przygotuj naprawę”", !(await przyciski(await karta(strona, "zamknąć 67 procesów"))).some((t) => /Przygotuj/.test(t))
    && !(await przyciski(await karta(strona, "danaco-zapis-kontrola.service"))).some((t) => /Przygotuj/.test(t)));
  wynik("kopia bez katalogu: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Telefon i dostępność ---------- */
async function scenariuszTelefonuIDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  if (!axe) console.log("POMIN  brak axe-core: dostępność nie sprawdzona");
  await dodajAlarmy([alarm("dysk:/danaco-nexus:krytyczny", "krytyczny", "dysk", "Dysk /danaco-nexus jest zapełniony w 96% (zostało 20 GiB).", "/danaco-nexus")]);
  for (const szerokosc of [1366, 400]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, ALARMY, { szerokosc });
    await (await karta(strona, "Programy stoją, bo dysk")).locator("button", { hasText: "Przygotuj naprawę: ogranicz zapis" }).waitFor({ timeout: 15000 });
    const zombie = await karta(strona, "setup.sh (PID 544240)");
    await zombie.locator("button", { hasText: /^Przygotuj naprawę$/ }).waitFor({ timeout: 15000 });
    wynik(`${szerokosc} px: rozwinięcia alarmów z przyciskami napraw bez przewijania w poziomie`, await bezNadmiaru(strona));
    const rozmiary = await zombie.locator("button", { hasText: /^Przygotuj naprawę$/ }).evaluate((b) => { const r = b.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; });
    wynik(`${szerokosc} px: przycisk ma wymiary do dotknięcia (wysokość ≥ 24 px)`, rozmiary[1] >= 24, JSON.stringify(rozmiary));
    await zombie.scrollIntoViewIfNeeded();
    await zrzut(strona, `alarmy-${szerokosc}`);
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`dostępność ${szerokosc} px: lista alarmów z przyciskami napraw`, naruszenia.length === 0, naruszenia.join("; "));
    }
    const okno = await otworzOkno(strona, zombie.locator("button", { hasText: /^Przygotuj naprawę$/ }));
    wynik(`${szerokosc} px: okno naprawy mieści się w ekranie`, await okno.evaluate((el) => el.getBoundingClientRect().width <= window.innerWidth + 1));
    await zrzut(strona, `okno-${szerokosc}`);
    await zamknijOkno(strona);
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
    const wszystkie = { scenariuszZombieIZapisu, scenariuszDyskuKopiiIKonfiguracji, scenariuszKopiiBezKataloguIAlarmowObcych, scenariuszTelefonuIDostepnosci };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", naprawy_skutek: "ok" });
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
