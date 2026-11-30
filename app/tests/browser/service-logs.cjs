// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze usług niewczytanych do pamięci systemd, dziennika usługi w jej karcie, przejść usługa ↔ zadanie i filtra jednostki
// w adresie zakładki Dzienniki, w prawdziwej przeglądarce na serwerze próbnym API. Każdy scenariusz otwiera własną kartę, a serwer próbny
// jest zerowany przed każdym. Uruchomienie: node service-logs.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w
// scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const LISTA = "#/serwer/danaco-nexus/uslugi";
const SSH = "#/serwer/danaco-nexus/uslugi/ssh.service";
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const ZAKRES_PACZKI = "#widok [data-table=\"uslugi-danaco-nexus\"], #widok [data-section=\"dziennik-uslugi\"], #widok [data-section=\"niewczytana\"], #widok .logs-formularz, #widok [data-table='dzienniki']";
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
async function zrzut(strona, nazwa) {
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "uslugi-dzienniki-" + nazwa + ".png"), fullPage: false });
}
async function czekajNaLicznik(warunek, ms = 8000) {
  for (const koniec = Date.now() + ms; Date.now() < koniec && !warunek(await licznik());) await pauza(100);
  return licznik();
}
const odczytDziennika = (l, serwer, jednostka) => {
  const o = l.ostatniOdczytZarzadzania;
  return !!o && o.odczyt === "dziennik" && o.serwer === serwer && (o.parametry || {}).jednostka === jednostka;
};

function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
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
const nazwyWTabeli = (strona, idTabeli) => strona.locator(`#${idTabeli} tbody td.table-komorka-glowna a`).allInnerTexts().then((l) => l.map((t) => t.trim()));
const wierszTabeli = (strona, idTabeli, nazwa) => strona.locator(`#${idTabeli} tr`, { has: strona.locator(`a:text-is("${nazwa}")`) });
const przyciskiWiersza = (strona, idTabeli, nazwa) => wierszTabeli(strona, idTabeli, nazwa).locator("button").allTextContents().then((l) => l.map((t) => t.trim()));
const sekcjaDziennika = (strona) => strona.locator('#widok [data-section=\"dziennik-uslugi\"]');
const wierszeDziennika = (strona) => sekcjaDziennika(strona).locator(".task-log .task-log-wiersz");
async function naruszeniaAxe(strona, axe) {
  await strona.mouse.move(4, 300);
  await pauza(400);
  await strona.evaluate(axe);
  return strona.evaluate(async ([znaczniki, selektor]) => (await window.axe.run({ include: [selektor] }, { runOnly: { type: "tag", values: znaczniki } }))
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")), [ZNACZNIKI_AXE, ZAKRES_PACZKI]);
}

/* ---------- Lista: usługi niewczytane w tej samej liście (grupa „Niewczytane”) z „Start” i „Włącz przy starcie”, na obu serwerach ---------- */
// Lista na wspólnych klockach: tabela `data-table="uslugi-<serwer>"`, wiersze `tr[data-row=<jednostka>]`, działanie główne `table-action`, reszta w menu „⋯”.
const KLUCZ_USLUG = "uslugi-danaco-nexus";
const tabelaUslug = (strona, klucz) => strona.locator(`[data-table="${klucz || KLUCZ_USLUG}"]`);
const idUslug = (strona, klucz) => tabelaUslug(strona, klucz).locator("tbody tr[data-row]").evaluateAll((el) => el.map((x) => x.getAttribute("data-row")));
const wierszUslugi = (strona, id, klucz) => tabelaUslug(strona, klucz).locator(`tbody tr[data-row="${id}"]`);
const glownaUslugi = (wiersz) => wiersz.locator('[data-akcja="table-action"]').allTextContents().then((l) => l.map((t) => t.trim()));
const menuUslugi = (wiersz) => wiersz.locator('[role="menuitem"]').evaluateAll((el) => el.map((x) => x.getAttribute("data-akcja")).filter((a) => a && a !== "svc-journal" && a !== "table-action"));
const zMenuUslugi = async (wiersz, akcja) => {
  await wiersz.locator('[data-akcja="more"]').click();
  await wiersz.locator(`[role="menuitem"][data-akcja="${akcja}"]`).click();
};
const NIEWCZYTANE = ["danaco-nexus-valkey-przedsionek.service", "mariadb.service", "netavark-firewalld-reload.service"];

async function scenariuszUslugNiewczytanych(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, LISTA);
  await tabelaUslug(strona).waitFor({ timeout: 8000 });
  const lista = strona.locator(`[data-filter-list="${KLUCZ_USLUG}"]`);
  const wszystkie = await idUslug(strona);
  wynik("lista: niewczytane są w tej samej tabeli co pozostałe usługi (chip grupy „Niewczytane” z liczbą 3)", (await lista.locator('[data-filter="grupa.niewczytane"]').innerText()).includes("(3)") && wszystkie.length > 0 && wszystkie.length <= 20, wszystkie.length + " " + (await lista.locator('[data-filter="grupa.niewczytane"]').innerText()));
  await lista.locator('[data-filter="grupa.niewczytane"]').click();
  await pauza(250);
  const niewczytane = await idUslug(strona);
  wynik("lista: filtr „Grupa: Niewczytane” zostawia trzy usługi i zapisuje filtr w adresie", JSON.stringify([...niewczytane].sort()) === JSON.stringify([...NIEWCZYTANE].sort()) && /f=grupa\.niewczytane/.test(await hash(strona)), niewczytane.join(", ") + " " + await hash(strona));
  const maria = wierszUslugi(strona, "mariadb.service");
  wynik("lista: wyłączona ma „Start” i „Włącz przy starcie”", JSON.stringify([await glownaUslugi(maria), await menuUslugi(maria)]) === JSON.stringify([["Start"], ["svc-wlacz-usluge-przy-starcie"]]), JSON.stringify([await glownaUslugi(maria), await menuUslugi(maria)]));
  const netavark = wierszUslugi(strona, "netavark-firewalld-reload.service");
  wynik("lista: włączona ma „Start” i „Wyłącz przy starcie”", JSON.stringify([await glownaUslugi(netavark), await menuUslugi(netavark)]) === JSON.stringify([["Start"], ["svc-wylacz-usluge-przy-starcie"]]), JSON.stringify([await glownaUslugi(netavark), await menuUslugi(netavark)]));
  await maria.locator('[data-akcja="table-toggle"]').click();
  await strona.locator(`[data-table="${KLUCZ_USLUG}"] [data-detail] [data-fact="start"]`).first().waitFor({ timeout: 6000 });
  wynik("lista: szczegóły niewczytanej mają wiersz „Uruchamia się przy starcie” i plik jednostki", (await strona.locator(`[data-table="${KLUCZ_USLUG}"] [data-detail] [data-fact="plik"]`).count()) === 1);
  await maria.locator('[data-akcja="table-toggle"]').click();
  await zrzut(strona, "lista-1366");

  await lista.locator('[data-akcja="list-clear"]').first().click();
  await pauza(250);
  await lista.locator('[data-akcja="list-search"]').fill("maria");
  await pauza(300);
  wynik("lista: szukanie obejmuje niewczytane", JSON.stringify(await idUslug(strona)) === JSON.stringify(["mariadb.service"]) && /q=maria/.test(await hash(strona)), await hash(strona));
  await lista.locator('[data-akcja="list-clear"]').first().click();
  await pauza(250);
  await lista.locator('[data-filter="stan.Dziala"]').click();
  await pauza(250);
  wynik("lista: filtr stanu „Działa” ukrywa niewczytane, a „Wyczyść” je przywraca", !(await idUslug(strona)).some((n) => NIEWCZYTANE.includes(n)) && /f=stan\.Dziala/.test(await hash(strona)));
  await lista.locator('[data-akcja="list-clear"]').first().click();
  await pauza(250);
  wynik("lista: po „Wyczyść” wracają wszystkie usługi", (await idUslug(strona)).length === wszystkie.length && (await idUslug(strona)).join() === wszystkie.join());

  const okno = strona.locator("#okno-akcji");
  await lista.locator('[data-akcja="list-search"]').fill("maria");
  await pauza(300);
  await zMenuUslugi(wierszUslugi(strona, "mariadb.service"), "svc-wlacz-usluge-przy-starcie");
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("akcja: „Włącz przy starcie” idzie przez okno potwierdzenia z nazwą usługi", przygotowanie && przygotowanie.akcja === "wlacz-usluge-przy-starcie" && przygotowanie.cel.jednostka === "mariadb.service" && przygotowanie.serwer === "danaco-nexus"
    && (await okno.locator("h2").innerText()).trim() === "Włączyć uruchamianie przy starcie serwera?", JSON.stringify(przygotowanie));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("akcja: wykonanie kończy się wynikiem w oknie", (await okno.locator("h2").innerText()).trim() === "Naprawa wykonana");
  await strona.keyboard.press("Escape");

  await przejdz(strona, "#/serwer/danaco-server/uslugi");
  await tabelaUslug(strona, "uslugi-danaco-server").waitFor({ timeout: 8000 });
  await strona.locator('[data-filter-list="uslugi-danaco-server"] [data-akcja="list-search"]').fill("maria");
  await pauza(300);
  await dtKlikAkcje(wierszUslugi(strona, "mariadb.service", "uslugi-danaco-server").locator('[data-akcja="table-action"]'));
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const zdalne = (await licznik()).ostatniePrzygotowanie;
  wynik("danaco-server: niewczytane i „Start” przez mechanizm zdalny (serwer w akcji)", zdalne && zdalne.akcja === "uruchom-usluge" && zdalne.serwer === "danaco-server" && zdalne.cel.jednostka === "mariadb.service", JSON.stringify(zdalne));
  await strona.keyboard.press("Escape");

  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/mariadb.service");
  const panel = strona.locator(".action-panel");
  await panel.waitFor({ timeout: 15000 });
  const przyciski = (await panel.locator("button").allTextContents()).map((t) => t.trim());
  wynik("karta niewczytanej: wyjaśnienie i panel z „Uruchom” i „Włącz przy starcie”", /Usługa poza pamięcią systemu/.test(await strona.locator("#widok").innerText())
    && JSON.stringify(przyciski) === JSON.stringify(["Uruchom", "Włącz przy starcie"]), przyciski.join("|"));
  wynik("lista i karta: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Karta usługi: dziennik z odczytu „dziennik” (filtr jednostki), przedział, odświeżenie, stany pusty i błędu, drugi serwer ---------- */

async function scenariuszDziennikaUslugi(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, SSH);
  await wierszeDziennika(strona).first().waitFor({ timeout: 8000 });
  let l = await licznik();
  wynik("dziennik: karta pobiera wpisy jednej jednostki (7 dni, wszystkie poziomy)", odczytDziennika(l, "danaco-nexus", "ssh.service") && l.ostatniOdczytZarzadzania.parametry.przedzial === "7d" && l.ostatniOdczytZarzadzania.parametry.poziom === 7,
    JSON.stringify(l.ostatniOdczytZarzadzania));
  const wiersze = await wierszeDziennika(strona).allInnerTexts();
  wynik("dziennik: wpisy tylko tej usługi, błędy oznaczone tekstem, nie tylko kolorem", wiersze.length === 77 && wiersze.every((w) => /wpis próbny|uwierzytelnienie/.test(w)) && wiersze.some((w) => /\[błąd\] /.test(w)) && wiersze.some((w) => /\[uwaga\] /.test(w)),
    wiersze.length + " " + wiersze.slice(0, 2).join(" / "));
  wynik("dziennik: opis liczby i kolejności, bez polecenia do przepisania", /77 wpisów \(ostatnie 7 dni\), od najnowszego/.test(await sekcjaDziennika(strona).innerText()) && !/journalctl/.test(await strona.locator("#widok").innerText()));
  const link = sekcjaDziennika(strona).locator("a", { hasText: "Pełny dziennik" });
  wynik("dziennik: link do zakładki Dzienniki z filtrem jednostki", (await link.getAttribute("href")) === "#/serwer/danaco-nexus/dzienniki?jednostka=ssh.service");
  const powiazane = await strona.locator("nav.details-powiazane a").evaluateAll((a) => a.map((x) => x.getAttribute("href")));
  wynik("dziennik: „Powiązane” prowadzi do Dzienników z filtrem", powiazane.includes("#/serwer/danaco-nexus/dzienniki?jednostka=ssh.service"), powiazane.join(", "));
  await sekcjaDziennika(strona).scrollIntoViewIfNeeded();
  await zrzut(strona, "dziennik-1366");

  const odczyty = (await licznik()).odczytyZarzadzania;
  await pauza(2500);
  wynik("dziennik: odświeżanie stanu nie pobiera dziennika ponownie", (await licznik()).odczytyZarzadzania === odczyty);
  await sekcjaDziennika(strona).locator("select").first().selectOption("1h");
  await sekcjaDziennika(strona).locator("button", { hasText: "Odśwież dziennik" }).click();
  l = await czekajNaLicznik((x) => x.ostatniOdczytZarzadzania && x.ostatniOdczytZarzadzania.parametry.przedzial === "1h");
  wynik("dziennik: zmiana przedziału i „Odśwież dziennik” pobiera ponownie", odczytDziennika(l, "danaco-nexus", "ssh.service") && l.ostatniOdczytZarzadzania.parametry.przedzial === "1h");

  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/danaco-kosz-czysc.service");
  await sekcjaDziennika(strona).locator(".message-pusty").waitFor({ timeout: 8000 });
  wynik("dziennik: stan pusty po polsku", /nie zapisała żadnego wpisu w dzienniku \(ostatnie 7 dni\)/.test(await sekcjaDziennika(strona).innerText()));

  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "blad" });
  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/danaco-nexus-api.service");
  await sekcjaDziennika(strona).locator(".message").waitFor({ timeout: 8000 });
  wynik("dziennik: błąd pobierania z komunikatem i „Spróbuj ponownie”", /Brak połączenia SSH/.test(await sekcjaDziennika(strona).innerText()) && (await sekcjaDziennika(strona).locator("button", { hasText: "Spróbuj ponownie" }).count()) === 1);
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok" });
  await sekcjaDziennika(strona).locator("button", { hasText: "Spróbuj ponownie" }).click();
  await strona.waitForFunction(() => /nie zapisała żadnego wpisu/.test(document.querySelector('[data-section=\"dziennik-uslugi\"]').textContent), null, { timeout: 8000 });
  wynik("dziennik: ponowienie po błędzie usuwa komunikat", (await sekcjaDziennika(strona).locator(".message").count()) === 0);

  await przejdz(strona, "#/serwer/danaco-server/uslugi/ssh.service");
  l = await czekajNaLicznik((x) => odczytDziennika(x, "danaco-server", "ssh.service"));
  wynik("danaco-server: dziennik usługi przez mechanizm zdalny (serwer w odczycie)", odczytDziennika(l, "danaco-server", "ssh.service"), JSON.stringify(l.ostatniOdczytZarzadzania));
  await przejdz(strona, SSH);
  l = await czekajNaLicznik((x) => odczytDziennika(x, "danaco-nexus", "ssh.service"));
  wynik("dziennik: powrót na kartę pobiera świeże wpisy", odczytDziennika(l, "danaco-nexus", "ssh.service"));
  wynik("dziennik: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Dzienniki: ?jednostka= z adresu, zapis jednostki w adresie po wysłaniu, źródło wpisu jako link do usługi ---------- */

async function scenariuszFiltraDziennikow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/serwer/danaco-nexus/dzienniki?jednostka=danaco-diagnostic.service");
  const pole = strona.locator("#zarz-jednostka-dziennika");
  let l = await czekajNaLicznik((x) => odczytDziennika(x, "danaco-nexus", "danaco-diagnostic.service"));
  await strona.locator("[data-table='dzienniki'] tr[data-row]").first().waitFor({ timeout: 8000 });
  wynik("Dzienniki: pierwsze wejście z ?jednostka= ustawia pole i pobiera wpisy tej jednostki", (await pole.inputValue()) === "danaco-diagnostic.service" && odczytDziennika(l, "danaco-nexus", "danaco-diagnostic.service"));

  await przejdz(strona, "#/serwer/danaco-nexus/dzienniki?jednostka=ssh.service");
  l = await czekajNaLicznik((x) => odczytDziennika(x, "danaco-nexus", "ssh.service"));
  await strona.waitForFunction(() => Array.from(document.querySelectorAll("[data-table='dzienniki'] tr[data-row]")).every((w) => /ssh\.service/.test(w.textContent)), null, { timeout: 8000 });
  wynik("Dzienniki: kolejne wejście z innym ?jednostka= pobiera ponownie", (await pole.inputValue()) === "ssh.service" && odczytDziennika(l, "danaco-nexus", "ssh.service"));
  const linkiZrodla = await strona.locator("[data-table='dzienniki'] tr[data-row] a[href*='/uslugi/']").evaluateAll((a) => a.map((x) => x.getAttribute("href")));
  wynik("Dzienniki: źródło wpisu prowadzi do strony usługi", linkiZrodla.length > 0 && linkiZrodla.every((h) => h === "#/serwer/danaco-nexus/uslugi/ssh.service"), linkiZrodla.slice(0, 2).join(", "));
  await zrzut(strona, "dzienniki-1366");

  await pole.fill("danaco-diagnostic.service");
  await pauza(2500);
  wynik("Dzienniki: odświeżenie stanu nie nadpisuje wpisanej jednostki", (await pole.inputValue()) === "danaco-diagnostic.service");
  await strona.locator("button", { hasText: "Pokaż dziennik" }).click();
  l = await czekajNaLicznik((x) => odczytDziennika(x, "danaco-nexus", "danaco-diagnostic.service"));
  wynik("Dzienniki: wysłany formularz zapisuje jednostkę w adresie", (await hash(strona)) === "#/serwer/danaco-nexus/dzienniki?jednostka=danaco-diagnostic.service", await hash(strona));
  await pole.fill("");
  await strona.locator("button", { hasText: "Pokaż dziennik" }).click();
  l = await czekajNaLicznik((x) => x.ostatniOdczytZarzadzania && !(x.ostatniOdczytZarzadzania.parametry || {}).jednostka);
  wynik("Dzienniki: puste pole usuwa parametr z adresu (cały system)", (await hash(strona)) === "#/serwer/danaco-nexus/dzienniki" && !(l.ostatniOdczytZarzadzania.parametry || {}).jednostka, await hash(strona));

  const przed = (await licznik()).odczytyZarzadzania;
  await przejdz(strona, "#/serwer/danaco-nexus/dzienniki?jednostka=zle");
  await pauza(600);
  wynik("Dzienniki: niepoprawna jednostka w adresie jest pomijana", (await pole.inputValue()) === "" && (await licznik()).odczytyZarzadzania === przed);
  wynik("Dzienniki: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Przejścia: wyzwalacz usługi → zadanie, zadanie → usługa i jej dziennik ---------- */

async function scenariuszPrzejscUslugaZadanie(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/serwer/danaco-nexus/uslugi/danaco-kosz-czysc.service");
  const wyzwalacz = strona.locator("#widok dd a", { hasText: "danaco-kosz-czysc.timer" });
  wynik("usługa: wyzwalacz-timer jest linkiem do zadania", (await wyzwalacz.getAttribute("href")) === "#/serwer/danaco-nexus/zadania/danaco-kosz-czysc.timer");
  const powiazaneUslugi = await strona.locator("nav.details-powiazane a").allInnerTexts();
  wynik("usługa: „Powiązane” ma zadanie", powiazaneUslugi.some((t) => /Zadanie danaco-kosz-czysc/.test(t)), powiazaneUslugi.join(" | "));
  await wyzwalacz.click();
  await strona.waitForFunction(() => location.hash.includes("/zadania/") && document.querySelector("#tytul-widoku").textContent.trim() === "danaco-kosz-czysc", null, { timeout: 8000 });
  await czekajNaWidok(strona);
  wynik("usługa → zadanie: przejście na stronę zadania", (await hash(strona)) === "#/serwer/danaco-nexus/zadania/danaco-kosz-czysc.timer" && (await strona.locator("#tytul-widoku").innerText()).trim() === "danaco-kosz-czysc", (await hash(strona)) + " " + (await strona.locator("#tytul-widoku").innerText()));
  const uslugaZadania = strona.locator("#widok dd a", { hasText: "danaco-kosz-czysc.service" });
  wynik("zadanie: usługa uruchamiana przez timer jest linkiem", (await uslugaZadania.getAttribute("href")) === "#/serwer/danaco-nexus/uslugi/danaco-kosz-czysc.service");
  const powiazaneZadania = await strona.locator("nav.details-powiazane a").evaluateAll((a) => a.map((x) => [x.textContent.trim(), x.getAttribute("href")]));
  wynik("zadanie: „Powiązane” ma usługę i jej dziennik w Dziennikach", powiazaneZadania.some(([t, h]) => /Usługa danaco-kosz-czysc\.service/.test(t) && h === "#/serwer/danaco-nexus/uslugi/danaco-kosz-czysc.service")
    && powiazaneZadania.some(([t, h]) => /Dziennik zadania/.test(t) && h === "#/serwer/danaco-nexus/dzienniki?jednostka=danaco-kosz-czysc.service"), JSON.stringify(powiazaneZadania));
  await uslugaZadania.click();
  await strona.waitForFunction(() => location.hash.includes("/uslugi/") && document.querySelector("#tytul-widoku").textContent.trim() === "danaco-kosz-czysc.service", null, { timeout: 8000 });
  await czekajNaWidok(strona);
  wynik("zadanie → usługa: powrót na stronę usługi", (await hash(strona)) === "#/serwer/danaco-nexus/uslugi/danaco-kosz-czysc.service");

  await przejdz(strona, "#/serwer/danaco-nexus/zadania/danaco-aio-kopia.timer");
  wynik("zadanie bez usługi na liście: nazwa usługi jako tekst, dziennik nadal dostępny", (await strona.locator("#widok dd a", { hasText: "danaco-aio-kopia.service" }).count()) === 0
    && /danaco-aio-kopia\.service/.test(await strona.locator("#widok").innerText())
    && (await strona.locator('nav.details-powiazane a[href="#/serwer/danaco-nexus/dzienniki?jednostka=danaco-aio-kopia.service"]').count()) === 1);
  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/danaco-zapis-kontrola.service");
  wynik("usługa z timerem spoza listy zadań: wyzwalacz jako tekst", (await strona.locator("#widok dd a", { hasText: "danaco-zapis-kontrola.timer" }).count()) === 0 && /danaco-zapis-kontrola\.timer/.test(await strona.locator("#widok").innerText()));
  wynik("przejścia: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Telefon 400 px i dostępność (axe-core) elementów paczki ---------- */

async function scenariuszTelefonuIDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  for (const szerokosc of [400, 1366]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, LISTA, { szerokosc });
    await strona.locator('[data-table="uslugi-danaco-nexus"] tbody tr[data-row]').first().waitFor({ timeout: 8000 });
    await strona.locator('[data-table="uslugi-danaco-nexus"]').scrollIntoViewIfNeeded();
    if (szerokosc === 400) await zrzut(strona, "lista-400");
    wynik(`${szerokosc} px: lista z niewczytanymi bez przewijania w poziomie`, await bezNadmiaru(strona));
    const male = await strona.locator('[data-table="uslugi-danaco-nexus"] button').evaluateAll((p) => p.filter((x) => x.getBoundingClientRect().height < 24 && x.offsetParent !== null).length);
    wynik(`${szerokosc} px: przyciski niewczytanych mają co najmniej 24 px`, male === 0, String(male));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`dostępność ${szerokosc} px: grupa usług niewczytanych`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await przejdz(strona, SSH);
    await wierszeDziennika(strona).first().waitFor({ timeout: 8000 });
    await sekcjaDziennika(strona).scrollIntoViewIfNeeded();
    if (szerokosc === 400) await zrzut(strona, "dziennik-400");
    wynik(`${szerokosc} px: karta z dziennikiem bez przewijania w poziomie`, await bezNadmiaru(strona));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`dostępność ${szerokosc} px: dziennik usługi`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await przejdz(strona, "#/serwer/danaco-nexus/uslugi/mariadb.service");
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`dostępność ${szerokosc} px: karta usługi niewczytanej`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await przejdz(strona, "#/serwer/danaco-nexus/dzienniki?jednostka=ssh.service");
    await strona.locator("[data-table='dzienniki'] tr[data-row]").first().waitFor({ timeout: 8000 });
    wynik(`${szerokosc} px: Dzienniki z filtrem bez przewijania w poziomie`, await bezNadmiaru(strona));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`dostępność ${szerokosc} px: Dzienniki z filtrem z adresu`, naruszenia.length === 0, naruszenia.join("; "));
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
    const wszystkie = { scenariuszUslugNiewczytanych, scenariuszDziennikaUslugi, scenariuszFiltraDziennikow, scenariuszPrzejscUslugaZadanie, scenariuszTelefonuIDostepnosci };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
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
