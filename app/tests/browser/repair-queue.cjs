// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze kolejki przygotowanych napraw w prawdziwej przeglądarce na serwerze próbnym API: lista i filtry, zatwierdzenie pojedyncze i zbiorcze (jedno okno),
// „Cofnij”, odmowa bez sesji, przycisk w karcie alarmu, licznik na Pulpicie, historia napraw (kolumna „Weryfikacja”), przełączniki przygotowawców, 1366 i 400 px.
// Każdy scenariusz otwiera własną kartę, a serwer próbny jest zerowany przed każdym.
// Uruchomienie: node repair-queue.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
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
const SERWER = "danaco-nexus";
const DRUGI_SERWER = "danaco-server";
const CENTRUM = `#/serwer/${SERWER}/centrum-napraw`;
const ALARMY = `#/serwer/${SERWER}/alarmy`;
const ID_USLUGI_ALARMU = "usluga:danaco-zapis-kontrola.service:ostrzezenie";
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const TABELA = '[data-table="kolejka-do-zatwierdzenia"]';
const PRZEBIEGI = '[data-table="kolejka-przebiegi"]';
const PANEL = '[data-detail-panel="kolejka-napraw"]';
const chip = (strona, wymiarWartosc) => strona.locator(`[data-filter="${wymiarWartosc}"]`);
const wyczysc = (strona) => strona.locator('[data-akcja="list-clear"]').first();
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
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "repair-queue-" + nazwa + ".png"), fullPage: false });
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

/* ---------- Dane próbne: sekcja `repair_queue` w kształcie usługi (repair_queue.sekcja_stanu) ---------- */
const iso = (minutTemu) => new Date(Date.now() - minutTemu * 60000).toISOString().replace(/\.\d+Z$/, "Z");
const id = (n) => "rep-20261021060" + String(n).padStart(3, "0") + "-" + String(n).repeat(8).slice(0, 8);
const POZYCJA_USLUGI = id(1);
const POZYCJA_KONTENERA = id(2);
const POZYCJA_RESTARTU = id(3);
const POZYCJA_ZADANIA = id(4);
const POZYCJA_NIEUDANA = id(5);
const POZYCJA_ODRZUCONA = id(6);
const POZYCJA_W_TOKU = id(7);
const POZYCJA_DRUGIEGO = id(8);

function pozycja(identyfikator, serwer, opcje) {
  const plan = {
    command: opcje.polecenie, preconditions: opcje.warunki || [], verify: opcje.kontrole || [{ name: "ActiveState", expected: "active", settle_s: 5, deadline_s: 30 }],
    undo: opcje.cofniecie === undefined ? { action: "zatrzymaj-usluge", target: { jednostka: "danaco-zapis-kontrola.service" }, description: "Zatrzymanie usługi, którą uruchomiono tą naprawą." } : opcje.cofniecie,
    undo_reason: opcje.powodBrakuCofniecia || null, risk: opcje.ryzyko || "niskie", risk_reason: opcje.powodRyzyka || "Usługa była zatrzymana, a naprawa tylko ją uruchamia.",
  };
  return {
    id: identyfikator, server: serwer, preparer: opcje.przygotowawca || "service_start", alarm_id: opcje.alarm || null, action: opcje.akcja, target: opcje.cel, name: opcje.nazwa, problem: opcje.problem,
    kind: opcje.rodzaj || "usluga", area: opcje.obszar || "uslugi", cause: "x", plan, state: opcje.stan || "ready", attempt: 1, prepared_at: iso(opcje.minut || 5), expires_at: iso(-1400),
    updated_at: iso(opcje.zmiana || opcje.minut || 5), approval: opcje.zatwierdzenie || null, run: opcje.przebieg || null, undo_run: null, withdrawn_reason: opcje.powod || null,
  };
}

function sekcjaNexusa(opcje = {}) {
  const gotowe = [
    pozycja(POZYCJA_USLUGI, SERWER, {
      akcja: "uruchom-usluge", cel: { jednostka: "danaco-zapis-kontrola.service" }, nazwa: "Uruchom usługę", problem: "Usługa danaco-zapis-kontrola.service zatrzymała się z błędem.",
      polecenie: "systemctl start danaco-zapis-kontrola.service", warunki: ["Usługa nie działa"], alarm: ID_USLUGI_ALARMU, minut: 9,
    }),
    pozycja(POZYCJA_KONTENERA, SERWER, {
      akcja: "restartuj-kontener", cel: { kontener: "nexus-api-1" }, nazwa: "Restart kontenera", problem: "Kontener nexus-api-1 zgłasza zły stan zdrowia.", rodzaj: "kontener", obszar: "kontenery",
      polecenie: "docker restart nexus-api-1", przygotowawca: "container_unhealthy_restart", ryzyko: "srednie", powodRyzyka: "Kontener na chwilę przestanie odpowiadać.",
      cofniecie: null, powodBrakuCofniecia: "Restartu kontenera nie trzeba cofać.", minut: 6,
    }),
    pozycja(POZYCJA_RESTARTU, SERWER, {
      akcja: "restart-serwera", cel: {}, nazwa: "Uruchom serwer ponownie", problem: "Po aktualizacji jądra serwer wymaga ponownego uruchomienia.", rodzaj: "serwer", obszar: "aktualizacje",
      polecenie: "systemctl reboot", przygotowawca: "reboot_after_update", ryzyko: "wysokie", powodRyzyka: "Restart przerywa pracę wszystkiego, co działa na serwerze.",
      cofniecie: null, powodBrakuCofniecia: "Restartu serwera nie da się cofnąć.", kontrole: [{ name: "Serwer odpowiada", expected: "tak", settle_s: 60, deadline_s: 600 }], minut: 3,
    }),
  ];
  const wToku = opcje.bezWToku ? [] : [pozycja(POZYCJA_W_TOKU, SERWER, {
    akcja: "restart-uslugi", cel: { jednostka: "danaco-poczta.service" }, nazwa: "Restart usługi", problem: "Usługa danaco-poczta.service nie odpowiada.", stan: "running", polecenie: "systemctl restart danaco-poczta.service", minut: 30, zmiana: 1,
    przebieg: { started_at: iso(2), action_finished_at: iso(1), finished_at: null, message: "Usługa uruchomiona.", effect: "ok", checks: [], baseline: {}, verify_until: iso(-10) },
  })];
  const ostatnie = [
    pozycja(POZYCJA_ZADANIA, SERWER, {
      akcja: "wlacz-zadanie", cel: { jednostka: "danaco-aio-kopia.timer" }, nazwa: "Włącz zadanie", problem: "Zadanie danaco-aio-kopia.timer jest wyłączone.", rodzaj: "zadanie", obszar: "zadania", stan: "verified",
      polecenie: "systemctl enable --now danaco-aio-kopia.timer", przygotowawca: "timer_enable", minut: 120, zmiana: 90, cofniecie: { action: "wylacz-zadanie", target: { jednostka: "danaco-aio-kopia.timer" }, description: "Wyłączenie zadania z powrotem." },
      zatwierdzenie: { by: "klucz „laptop”", at: iso(100), mode: "single", source: "przeglądarka" },
      przebieg: { started_at: iso(100), action_finished_at: iso(99), finished_at: iso(95), message: "Zadanie włączone.", effect: "ok", checks: [{ nazwa: "Timer", oczekiwane: "włączony", zaobserwowane: "włączony", ok: true }], baseline: {}, verify_until: iso(80) },
    }),
    pozycja(POZYCJA_NIEUDANA, SERWER, {
      akcja: "zakoncz-pozostalosci", cel: { wszystkie: true }, nazwa: "Zakończ pozostałości", problem: "Po zakończonych sesjach zostało 11 procesów.", rodzaj: "proces", obszar: "procesy", stan: "failed",
      polecenie: "kill pozostałości sesji", przygotowawca: "orphans_end", minut: 200, zmiana: 180, cofniecie: null, powodBrakuCofniecia: "Zakończonych procesów nie da się wznowić.",
      przebieg: { started_at: iso(190), action_finished_at: iso(189), finished_at: iso(185), message: "Zakończono 3 procesy.", failure: "Nadal działają 2 procesy.", checks: [{ nazwa: "Pozostałości", oczekiwane: "0", zaobserwowane: "2", ok: false }], baseline: {} },
    }),
    pozycja(POZYCJA_ODRZUCONA, SERWER, {
      akcja: "uruchom-kontener", cel: { kontener: "stary-1" }, nazwa: "Uruchom kontener", problem: "Kontener stary-1 jest zatrzymany.", rodzaj: "kontener", obszar: "kontenery", stan: "withdrawn", powod: "odrzucona",
      polecenie: "docker start stary-1", przygotowawca: "container_start", minut: 300, zmiana: 290,
    }),
  ];
  return {
    dostepne: true, enabled: true, ready: gotowe, running: wToku, recent: ostatnie,
    counts: { ready: gotowe.length, approved: 0, running: wToku.length, verified: 1, failed: 1, reverted: 0, withdrawn: 1 },
    preparers: [{ id: "service_start", enabled: true, default_enabled: true, overridden: false }, { id: "task_retry", enabled: false, default_enabled: true, overridden: true },
      { id: "reboot_after_update", enabled: true, default_enabled: true, overridden: false }],
    check_interval_s: 60, expire_after_s: 86400, generated: iso(0),
  };
}

function sekcjaDrugiegoSerwera() {
  const sekcja = sekcjaNexusa({ bezWToku: true });
  const p = pozycja(POZYCJA_DRUGIEGO, DRUGI_SERWER, {
    akcja: "restartuj-kontener", cel: { kontener: "server-web-1" }, nazwa: "Restart kontenera", problem: "Kontener server-web-1 ciągle się restartuje.", rodzaj: "kontener", obszar: "kontenery",
    polecenie: "docker restart server-web-1", przygotowawca: "container_unhealthy_restart", ryzyko: "srednie", cofniecie: null, powodBrakuCofniecia: "Restartu kontenera nie trzeba cofać.", minut: 4,
  });
  return Object.assign(sekcja, { ready: [p], running: [], recent: [], counts: { ready: 1, approved: 0, running: 0, verified: 0, failed: 0, reverted: 0, withdrawn: 0 } });
}

async function ustawKolejke(zmiana) {
  const stan = await fetch(STUB + "/api/stan").then((r) => r.json());
  stan.serwery[SERWER].repair_queue = sekcjaNexusa();
  if (stan.serwery[DRUGI_SERWER]) stan.serwery[DRUGI_SERWER].repair_queue = sekcjaDrugiegoSerwera();
  for (const a of stan.serwery[SERWER].alarmy || []) if (a.id === ID_USLUGI_ALARMU) a.naprawa = { id: POZYCJA_USLUGI, state: "ready", name: "Uruchom usługę" };
  if (zmiana) zmiana(stan);
  await stub("/_stan", stan);
}

async function zmienStan(zmiana) {
  const stan = await fetch(STUB + "/api/stan").then((r) => r.json());
  zmiana(stan);
  await stub("/_stan", stan);
}

/* ---------- Karta przeglądarki ---------- */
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
const wiersze = (strona, tabela = TABELA) => strona.locator(`${tabela} tbody tr[data-row]`);
const wiersz = (strona, fragment, tabela = TABELA) => strona.locator(`${tabela} tbody tr[data-row]`, { hasText: fragment });
const akcja = (strona, fragment, idAkcji, tabela = TABELA) => wiersz(strona, fragment, tabela).locator(`[data-akcja="${idAkcji}"]`);
/* Pozycja z menu „⋯” wiersza: otwiera menu i klika pozycję o danym `data-akcja`. */
async function zMenuWiersza(strona, fragment, idAkcji, tabela = TABELA) {
  const w = wiersz(strona, fragment, tabela);
  await w.locator(".action-menu-toggle").click();
  await w.locator(`[data-akcja="${idAkcji}"]`).click();
}
async function otworzOknoPotwierdzenia(strona) {
  const okno = strona.locator("#okno-potwierdzenia");
  await okno.waitFor({ state: "visible", timeout: 8000 });
  return okno;
}
const tekstStrony = (strona) => strona.locator("#widok").innerText();
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
async function czekajNaTabele(strona) {
  await strona.locator(TABELA).waitFor({ timeout: 10000 });
}
async function potwierdzOkno(strona, tytulSukcesu) {
  const okno = strona.locator("#okno-akcji");
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  const tytul = (await okno.locator("h2").innerText()).trim();
  await strona.keyboard.press("Escape");
  await okno.waitFor({ state: "hidden", timeout: 5000 });
  return tytul === tytulSukcesu;
}
async function czekajNaLicznik(warunek, ms = 8000) {
  for (const koniec = Date.now() + ms; Date.now() < koniec && !warunek(await licznik());) await pauza(100);
  return licznik();
}

/* ---------- Lista, filtry, sortowanie, szczegóły ---------- */
async function scenariuszListyIFiltrow(przegladarka) {
  await ustawKolejke();
  const { kontekst, strona, bledy } = await otworz(przegladarka, CENTRUM);
  await czekajNaTabele(strona);
  const tekst = await tekstStrony(strona);
  wynik("lista: cztery gotowe naprawy z obu serwerów, bez zatwierdzonych i zakończonych", await wiersze(strona).count() === 4, String(await wiersze(strona).count()));
  wynik("lista: nagłówki kolumn Problem, Naprawa, Weryfikacja, Cofnięcie, Ryzyko, Przygotowano", await strona.locator(`${TABELA} thead th`).evaluateAll((l) => {
    const t = l.map((x) => x.textContent.trim()).filter(Boolean);
    return ["Problem", "Naprawa", "Weryfikacja", "Cofnięcie", "Ryzyko", "Przygotowano"].every((n) => t.includes(n));
  }));
  wynik("lista: naprawa pokazuje dokładne polecenie", /systemctl start danaco-zapis-kontrola\.service/.test(await wiersz(strona, "Uruchom usługę").innerText()));
  const statystyka = await strona.locator(".statistics-statystyka", { hasText: "Do zatwierdzenia" }).first().innerText();
  wynik("lista: statystyka „Do zatwierdzenia” ma 4", /4/.test(statystyka), statystyka.replace(/\s+/g, " "));
  wynik("lista: sekcja „W toku i ostatnie” ma pozycje w toku, zweryfikowaną, nieudaną i wycofaną", await wiersze(strona, PRZEBIEGI).count() === 4, String(await wiersze(strona, PRZEBIEGI).count()));
  wynik("lista: nie ma dawnej listy propozycji", !/Naprawy do wykonania/.test(tekst));

  const czekajNaWiersze = (n) => strona.waitForFunction(([t, ile]) => document.querySelectorAll(`${t} tbody tr[data-row]`).length === ile, [TABELA, n], { timeout: 5000 });
  await chip(strona, "ryzyko.wysokie").click();
  await czekajNaWiersze(1);
  wynik("filtr ryzyka „wysokie” zostawia jedną naprawę, a stan jest w adresie", await wiersze(strona).count() === 1 && /Uruchom serwer ponownie/.test(await wiersze(strona).first().innerText()) && /f=ryzyko\.wysokie/.test(await strona.evaluate(() => location.hash)));
  await wyczysc(strona).click();
  await chip(strona, "serwer." + DRUGI_SERWER).click();
  await czekajNaWiersze(1);
  wynik("filtr serwera pokazuje naprawę tylko tego serwera", await wiersze(strona).count() === 1 && /server-web-1/.test(await wiersze(strona).first().innerText()));
  await wyczysc(strona).click();
  await chip(strona, "rodzaj.kontener").click();
  await czekajNaWiersze(2);
  wynik("filtr rodzaju „Kontener” pokazuje dwie naprawy kontenerów", await wiersze(strona).count() === 2, String(await wiersze(strona).count()));
  await wyczysc(strona).click();
  await chip(strona, "stan.failed").click();
  await strona.locator(PRZEBIEGI).waitFor({ timeout: 5000 });
  await pauza(200);
  wynik("filtr stanu „Nieudana”: lista do zatwierdzenia pusta, przebiegi mają jeden wiersz", (await strona.locator(TABELA).count()) === 0 && await wiersze(strona, PRZEBIEGI).count() === 1
    && /Żadna gotowa naprawa nie pasuje do filtra/.test(await tekstStrony(strona)));
  await wyczysc(strona).click();
  await czekajNaWiersze(4);
  await strona.locator(`${TABELA} [data-akcja="table-sort"][data-kolumna="ryzyko"]`).click();
  await strona.waitForFunction(() => /sort=ryzyko/.test(location.hash), null, { timeout: 5000 });
  wynik("sortowanie kolumny „Ryzyko” stawia naprawę o najwyższym ryzyku na początku, a kolumna jest w adresie", /Uruchom serwer ponownie/.test(await wiersze(strona).first().innerText()), await wiersze(strona).first().innerText());
  await strona.evaluate(() => { location.hash = location.hash.replace(/[?&]sort=[^&]*/, ""); });
  await czekajNaWiersze(4);
  await strona.locator('[data-filter-list="kolejka-napraw"] input[type=search]').fill("nexus-api-1");
  await czekajNaWiersze(1);
  wynik("szukanie po tekście znajduje naprawę kontenera", await wiersze(strona).count() === 1 && /Restart kontenera/.test(await wiersze(strona).first().innerText()) && /q=nexus-api-1/.test(await strona.evaluate(() => location.hash)));
  await wyczysc(strona).click();
  await czekajNaWiersze(4);

  await zMenuWiersza(strona, "Uruchom usługę", "kolejka-szczegoly");
  const panel = strona.locator(PANEL);
  await panel.waitFor({ timeout: 5000 });
  const szczegoly = await panel.innerText();
  wynik("szczegóły: polecenie, warunki, kontrola skutku, cofnięcie i ryzyko", ["Polecenie", "Warunki", "Kontrola skutku", "Cofnięcie", "Ryzyko"].every((e) => szczegoly.includes(e)) && /ActiveState: active/.test(szczegoly), szczegoly.replace(/\s+/g, " ").slice(0, 200));
  wynik("szczegóły: pozycja jest w adresie (`?panel=`), a panel ma działania „Zatwierdź” i „Odrzuć”", new RegExp("panel=" + POZYCJA_USLUGI).test(await strona.evaluate(() => location.hash))
    && await panel.locator('[data-akcja="kolejka-panel-zatwierdz"]').count() === 1 && await panel.locator('[data-akcja="kolejka-panel-odrzuc"]').count() === 1);
  await pauza(5500);
  wynik("odświeżenie stanu nie zamyka panelu szczegółów", await panel.isVisible());
  await zrzut(strona, "panel-1366");
  await panel.locator('[data-akcja="panel-close"]').click();
  wynik("„Zamknij” chowa panel szczegółów i czyści adres", (await strona.locator(PANEL).count()) === 0 && !/panel=/.test(await strona.evaluate(() => location.hash)));
  await zrzut(strona, "lista-1366");
  wynik("lista: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Kolejka wyłączona: zostaje dawna lista propozycji ---------- */
async function scenariuszKolejkiWylaczonej(przegladarka) {
  await ustawKolejke((stan) => { stan.serwery[SERWER].repair_queue = { dostepne: true, enabled: false, ready: [], running: [], recent: [], counts: {}, preparers: [], generated: iso(0) }; delete stan.serwery[DRUGI_SERWER].repair_queue; });
  const { kontekst, strona, bledy } = await otworz(przegladarka, CENTRUM);
  await strona.locator("#widok h2", { hasText: "Naprawy do wykonania" }).waitFor({ timeout: 8000 });
  wynik("kolejka wyłączona: widok pokazuje dawną listę propozycji", (await strona.locator(TABELA).count()) === 0 && /Naprawy do wykonania/.test(await tekstStrony(strona)));
  await przejdzPulpit(strona);
  wynik("kolejka wyłączona: Pulpit nie ma licznika „Do zatwierdzenia”", !/Do zatwierdzenia/.test(await strona.locator("aside.header-strony-skrot").innerText()));
  wynik("kolejka wyłączona: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}
async function przejdzPulpit(strona) {
  await strona.evaluate(() => { location.hash = "#/"; });
  await czekajNaWidok(strona);
  await strona.locator("aside.header-strony-skrot").waitFor({ timeout: 8000 });
}

/* ---------- Zatwierdzenie pojedyncze ---------- */
async function scenariuszZatwierdzeniaPojedynczego(przegladarka) {
  await ustawKolejke();
  const { kontekst, strona, bledy } = await otworz(przegladarka, CENTRUM);
  await czekajNaTabele(strona);
  const okno = strona.locator("#okno-akcji");
  await dtKlikAkcje(akcja(strona, "Uruchom usługę", "kolejka-zatwierdz"));
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("zatwierdzenie: okno przygotowuje dokładnie tę naprawę z identyfikatorem pozycji", przygotowanie.akcja === "uruchom-usluge" && przygotowanie.serwer === SERWER
    && przygotowanie.cel.jednostka === "danaco-zapis-kontrola.service" && przygotowanie.queue_id === POZYCJA_USLUGI, JSON.stringify(przygotowanie));
  wynik("zatwierdzenie: okno ma tytuł i przycisk „Zatwierdź”", (await okno.locator("h2").innerText()).trim() === "Zatwierdzić naprawę?" && (await okno.locator("#okno-wykonaj").textContent()).trim() === "Zatwierdź");
  const tekstOkna = await okno.innerText();
  wynik("zatwierdzenie: okno pokazuje polecenie, kontrolę skutku, cofnięcie i ryzyko tej naprawy",
    /systemctl start danaco-zapis-kontrola\.service/.test(tekstOkna) && /Kontrola skutku/.test(tekstOkna) && /ActiveState: active/.test(tekstOkna) && /Zatrzymanie usługi/.test(tekstOkna) && /Ryzyko niskie/i.test(tekstOkna),
    tekstOkna.replace(/\s+/g, " ").slice(0, 300));
  await zrzut(strona, "okno-zatwierdzenia");
  wynik("zatwierdzenie: wykonanie kończy się wynikiem w oknie", await potwierdzOkno(strona, "Naprawa zatwierdzona"));
  const wykonania = (await licznik()).wykonania || [];
  wynik("zatwierdzenie: wykonanie niesie token tej pozycji (tryb pojedynczy)", wykonania.length === 1 && wykonania[0].kolejka === POZYCJA_USLUGI && wykonania[0].tryb === null, JSON.stringify(wykonania));

  await zmienStan((stan) => {
    const s = stan.serwery[SERWER].repair_queue;
    const p = s.ready.find((x) => x.id === POZYCJA_USLUGI);
    s.ready = s.ready.filter((x) => x !== p);
    p.state = "running";
    p.run = { started_at: iso(1), action_finished_at: iso(0), finished_at: null, message: "Usługa uruchomiona.", effect: "ok", checks: [], baseline: {}, verify_until: iso(-10) };
    s.running.push(p);
  });
  await strona.waitForFunction((fragment) => ![...document.querySelectorAll('[data-table="kolejka-do-zatwierdzenia"] tbody tr[data-row]')].some((r) => r.textContent.includes(fragment)), "danaco-zapis-kontrola.service", { timeout: 12000 });
  wynik("po zatwierdzeniu naprawa znika z „Do zatwierdzenia” i jest w toku", /W toku/.test(await wiersz(strona, "danaco-zapis-kontrola.service", PRZEBIEGI).innerText()));
  wynik("zatwierdzenie: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Zatwierdzenie zbiorcze w jednym oknie ---------- */
async function scenariuszZatwierdzeniaZbiorczego(przegladarka) {
  await ustawKolejke();
  const { kontekst, strona, bledy } = await otworz(przegladarka, CENTRUM);
  await czekajNaTabele(strona);
  const wszystkieWiersze = await wiersze(strona).count();
  await wiersz(strona, "Uruchom usługę").locator('input[data-akcja="table-select"]').check();
  await wiersz(strona, "nexus-api-1").locator('input[data-akcja="table-select"]').check();
  await wiersz(strona, "Uruchom serwer ponownie").locator('input[data-akcja="table-select"]').check();
  const pasek = strona.locator(`${TABELA} .data-table-bulk`);
  wynik("zbiorczo: pasek tabeli pokazuje trzy zaznaczone pozycje", wszystkieWiersze === 4 && (await pasek.getAttribute("data-zaznaczone")) === "3", await pasek.innerText());
  await pasek.locator('[data-akcja="kolejka-zatwierdz-zaznaczone"]').click();
  const okno = await otworzOknoPotwierdzenia(strona);
  const tekst = await okno.innerText();
  wynik("zbiorczo: jedno okno z poleceniem, kontrolą, cofnięciem i ryzykiem każdej zatwierdzanej naprawy",
    /Zatwierdzić zaznaczone naprawy\?/.test(tekst) && /systemctl start danaco-zapis-kontrola\.service/.test(tekst) && /docker restart nexus-api-1/.test(tekst) && (tekst.match(/Kontrola: /g) || []).length === 2 && (tekst.match(/Cofnięcie: /g) || []).length === 2
    && /Ryzyko niskie/i.test(tekst) && /Ryzyko średnie/i.test(tekst), tekst.replace(/\s+/g, " ").slice(0, 400));
  wynik("zbiorczo: naprawa o wysokim ryzyku jest pominięta z powodem i nie wchodzi do okna", /Pominie \(1\)/.test(tekst) && /Wysokie ryzyko: zatwierdź osobno/.test(tekst) && !/systemctl reboot/.test(tekst) && /2 napraw/.test(tekst), tekst.replace(/\s+/g, " ").slice(0, 400));
  await zrzut(strona, "okno-zbiorcze");
  await okno.locator('[data-akcja="confirm"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 15000 });
  const l = await licznik();
  const wykonania = l.wykonania || [];
  wynik("zbiorczo: dwa wykonania w trybie zbiorczym z identyfikatorami pozycji",
    wykonania.length === 2 && wykonania.every((w) => w.tryb === "bulk") && [POZYCJA_USLUGI, POZYCJA_KONTENERA].every((k) => wykonania.some((w) => w.kolejka === k)), JSON.stringify(wykonania));
  wynik("zbiorczo: żadna naprawa nie ruszyła bez zatwierdzenia (dokładnie dwa przygotowania)", l.przygotuj === 2, String(l.przygotuj));
  await strona.keyboard.press("Escape");

  await stub("/_ustaw", { przygotuj: "cel-zmienil-sie" });
  await strona.locator(TABELA).waitFor({ timeout: 8000 });
  await dtKlikAkcje(akcja(strona, "Uruchom serwer ponownie", "kolejka-zatwierdz"));
  const poOdmowie = strona.locator("#okno-akcji");
  await poOdmowie.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("odmowa usługi przy zatwierdzaniu pokazuje tytuł błędu i komunikat usługi", /Naprawa się nie udała/.test(await poOdmowie.innerText()) && /Komunikat usługi dla kodu cel-zmienil-sie/.test(await poOdmowie.innerText()), (await poOdmowie.innerText()).replace(/\s+/g, " ").slice(0, 160));
  wynik("po odmowie nie było wykonania", ((await licznik()).wykonania || []).length === 2);
  await strona.keyboard.press("Escape");
  wynik("zbiorczo: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- „Cofnij”, „Odrzuć” ---------- */
async function scenariuszCofnijIOdrzuc(przegladarka) {
  await ustawKolejke();
  const { kontekst, strona, bledy } = await otworz(przegladarka, CENTRUM);
  await czekajNaTabele(strona);
  const zweryfikowana = wiersz(strona, "Włącz zadanie", PRZEBIEGI);
  const nieudana = wiersz(strona, "Zakończ pozostałości", PRZEBIEGI);
  const wycofana = wiersz(strona, "Uruchom kontener", PRZEBIEGI);
  wynik("przebiegi: stany Zweryfikowana, Nieudana i Wycofana z kolumną „Weryfikacja”",
    /Zweryfikowana/.test(await zweryfikowana.innerText()) && /Potwierdzona/.test(await zweryfikowana.innerText()) && /Nieudana/.test(await nieudana.innerText()) && /Nadal działają 2 procesy/.test(await nieudana.innerText())
    && /Wycofana/.test(await wycofana.innerText()) && /Odrzucona/.test(await wycofana.innerText()));
  const cofnij = (w) => w.locator('[data-akcja="kolejka-cofnij"]');
  wynik("„Cofnij” jest przy naprawie zweryfikowanej z cofnięciem; nieudana i wycofana bez cofnięcia mają zamiast niego „Szczegóły”", (await cofnij(zweryfikowana).count()) === 1
    && (await cofnij(nieudana).count()) === 0 && (await cofnij(wycofana).count()) === 0 && (await nieudana.locator('[data-akcja="kolejka-szczegoly"]').count()) === 1);
  await dtKlikAkcje(nieudana.locator('[data-akcja="kolejka-szczegoly"]'));
  await strona.locator(PANEL).waitFor({ timeout: 5000 });
  const panelNieudanej = await strona.locator(PANEL).innerText();
  wynik("szczegóły nieudanej naprawy: powód porażki, wynik kontroli i powód braku cofnięcia", /Nadal działają 2 procesy/.test(panelNieudanej) && /Niespełniona: Pozostałości/.test(panelNieudanej) && /Zakończonych procesów nie da się wznowić/.test(panelNieudanej)
    && (await strona.locator(`${PANEL} [data-akcja="kolejka-panel-cofnij"]`).count()) === 0, panelNieudanej.replace(/\s+/g, " ").slice(0, 300));
  await strona.locator('[data-akcja="panel-close"]').click();
  const okno = strona.locator("#okno-akcji");
  await dtKlikAkcje(cofnij(zweryfikowana));
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("„Cofnij” przygotowuje akcję cofnięcia pozycji", przygotowanie.akcja === "repair-undo" && przygotowanie.serwer === SERWER && przygotowanie.cel.kolejka === POZYCJA_ZADANIA && przygotowanie.queue_id === undefined, JSON.stringify(przygotowanie));
  wynik("„Cofnij”: okno ma tytuł z nazwą naprawy i przycisk „Cofnij”", /Cofnąć naprawę „Włącz zadanie”\?/.test(await okno.locator("h2").innerText()) && (await okno.locator("#okno-wykonaj").textContent()).trim() === "Cofnij");
  await zrzut(strona, "okno-cofniecia");
  wynik("„Cofnij”: wykonanie kończy się wynikiem w oknie", await potwierdzOkno(strona, "Naprawa cofnięta"));

  await zMenuWiersza(strona, "nexus-api-1", "kolejka-odrzuc");
  const l = await czekajNaLicznik((x) => x.ostatnieWykonanie && (x.wykonania || []).some((w) => w.akcja === "repair-dismiss"));
  const odrzucenie = (l.wykonania || []).find((w) => w.akcja === "repair-dismiss");
  wynik("„Odrzuć” wysyła akcję odrzucenia z identyfikatorem pozycji i nie wykonuje naprawy", !!odrzucenie && odrzucenie.cel.kolejka === POZYCJA_KONTENERA && !(l.wykonania || []).some((w) => w.akcja === "restartuj-kontener"), JSON.stringify(l.wykonania));
  wynik("cofnięcie i odrzucenie: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Odmowa bez sesji ---------- */
async function scenariuszOdmowyBezSesji(przegladarka) {
  await ustawKolejke();
  const { kontekst, strona, bledy } = await otworz(przegladarka, CENTRUM);
  await czekajNaTabele(strona);
  await stub("/_ustaw", { przygotuj: "sesja-wygasla" });
  await dtKlikAkcje(akcja(strona, "Uruchom usługę", "kolejka-zatwierdz"));
  await strona.locator("#logowanie").waitFor({ state: "visible", timeout: 10000 });
  wynik("zatwierdzenie po wygaśnięciu sesji: strona wraca do logowania z wyjaśnieniem", /Sesja wygasła/.test(await strona.locator("#logowanie").innerText()));
  const l = await licznik();
  wynik("zatwierdzenie bez sesji: usługa nie dostała wykonania", (l.wykonania || []).length === 0 && l.wykonaj === 0, JSON.stringify(l.wykonania));
  await kontekst.close();

  await stub("/_ustaw", { przygotuj: "ok" });
  const druga = await otworz(przegladarka, CENTRUM);
  await czekajNaTabele(druga.strona);
  await wiersz(druga.strona, "Uruchom usługę").locator('input[data-akcja="table-select"]').check();
  await wiersz(druga.strona, "nexus-api-1").locator('input[data-akcja="table-select"]').check();
  await stub("/_ustaw", { przygotuj: "sesja-wygasla" });
  await druga.strona.locator('[data-akcja="kolejka-zatwierdz-zaznaczone"]').click();
  const okno = await otworzOknoPotwierdzenia(druga.strona);
  await okno.locator('[data-akcja="confirm"]').click();
  await okno.locator('[data-confirm="error"]').waitFor({ timeout: 15000 });
  wynik("zbiorczo bez sesji: obie naprawy nieudane, okno zostaje z błędem, bez wykonania", /nieudane 2 z 2/.test(await okno.innerText()) && ((await licznik()).wykonania || []).length === 0, (await okno.innerText()).replace(/\s+/g, " ").slice(0, 300));
  wynik("odmowa bez sesji: brak błędów skryptu", [...bledy, ...druga.bledy].length === 0, [...bledy, ...druga.bledy].join(" | "));
  await druga.kontekst.close();
}

/* ---------- Karta alarmu i Pulpit ---------- */
async function scenariuszKartyAlarmuIPulpitu(przegladarka) {
  await ustawKolejke();
  const { kontekst, strona, bledy } = await otworz(przegladarka, ALARMY);
  // Alarm w tabeli obszaru: przycisk „Zatwierdź naprawę” jest w wierszu (kolumna „Działania”), gdy alarm ma pozycję kolejki.
  const karta = strona.locator("#widok tr[data-row]", { hasText: "danaco-zapis-kontrola.service" });
  await karta.waitFor({ timeout: 8000 });
  const przyciski = await karta.locator("button, a").evaluateAll((p) => p.map((x) => x.textContent.trim()));
  const glowne = await karta.locator('[data-akcja="table-action"]').evaluateAll((p) => p.map((x) => x.textContent.trim()));
  wynik("wiersz alarmu: „Zatwierdź naprawę” zamiast „Szczegóły” jako działanie główne (Szczegóły są w menu „⋯”)", glowne.length === 1 && glowne[0] === "Zatwierdź naprawę" && przyciski.includes("Szczegóły") && (await karta.locator(`[data-naprawa="${POZYCJA_USLUGI}"]`).count()) === 1, przyciski.join("|"));
  const okno = strona.locator("#okno-akcji");
  await dtKlikAkcje(karta.locator(`[data-naprawa="${POZYCJA_USLUGI}"]`));
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("karta alarmu: przycisk otwiera okno zatwierdzenia tej pozycji kolejki", przygotowanie.akcja === "uruchom-usluge" && przygotowanie.queue_id === POZYCJA_USLUGI && przygotowanie.serwer === SERWER, JSON.stringify(przygotowanie));
  wynik("karta alarmu: wykonanie kończy się wynikiem w oknie", await potwierdzOkno(strona, "Naprawa zatwierdzona"));
  await zrzut(strona, "karta-alarmu-1366");

  await zmienStan((stan) => {
    const s = stan.serwery[SERWER].repair_queue;
    const p = s.ready.find((x) => x.id === POZYCJA_USLUGI);
    s.ready = s.ready.filter((x) => x !== p);
    p.state = "running";
    s.running.push(p);
    for (const a of stan.serwery[SERWER].alarmy) if (a.id === ID_USLUGI_ALARMU) a.naprawa = { id: p.id, state: "running", name: p.name };
  });
  await karta.locator(".badge", { hasText: "Naprawa w toku" }).waitFor({ timeout: 12000 });
  wynik("wiersz alarmu: przy naprawie w toku jest plakietka zamiast przycisku", (await karta.locator("[data-naprawa]").count()) === 0 && (await karta.getAttribute("data-row-state")) === "busy");

  await przejdzPulpit(strona);
  const skrot = await strona.locator("aside.header-strony-skrot").innerText();
  wynik("Pulpit: licznik „Do zatwierdzenia” sumuje oba serwery (2 na nexusie, 1 na drugim)", /Do zatwierdzenia\s*3/.test(skrot.replace(/\s+/g, " ")) || /Do zatwierdzenia[\s\S]{0,5}3/.test(skrot), skrot.replace(/\s+/g, " "));
  wynik("karta alarmu i Pulpit: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Historia napraw: kolumna „Weryfikacja” i filtr „Pochodzi z kolejki” ---------- */
async function scenariuszHistoriiNapraw(przegladarka) {
  await ustawKolejke();
  await stub("/_ustaw", { dziennikKolejka: true });
  const { kontekst, strona, bledy } = await otworz(przegladarka, `#/serwer/${SERWER}/naprawy`);
  const tabelaH = '[data-table="naprawy"]';
  await strona.locator(tabelaH).waitFor({ timeout: 10000 });
  const naglowki = await strona.locator(tabelaH + " thead th").evaluateAll((l) => l.map((x) => x.textContent.trim()).filter(Boolean));
  wynik("historia: jest kolumna „Weryfikacja”", naglowki.includes("Weryfikacja"), naglowki.join("|"));
  const wierszKolejki = strona.locator(tabelaH + " tr[data-row]", { hasText: "Potwierdzona" });
  wynik("historia: naprawa z kolejki ma wynik weryfikacji „Potwierdzona”", await wierszKolejki.count() === 1);
  // Filtr „Z kolejki” działa w przeglądarce (chip `kolejka.tak`), bez nowego zapytania do usługi.
  await strona.locator('[data-filter="kolejka.tak"]').click();
  await pauza(300);
  wynik("historia: filtr „Z kolejki” zostawia jeden wiersz i zapisuje się w adresie", await strona.locator(tabelaH + " tr[data-row]").count() === 1 && (await strona.evaluate(() => location.hash)).includes("kolejka.tak"));
  await strona.locator('[data-filter="kolejka.tak"]').click();
  await strona.locator('[data-filter="kolejka.nie"]').click();
  await pauza(300);
  wynik("historia: filtr „Pozostałe” nie pokazuje naprawy z kolejki", (await strona.locator(tabelaH + " tr[data-row]", { hasText: "Potwierdzona" }).count()) === 0);
  await strona.locator(tabelaH).scrollIntoViewIfNeeded();
  await zrzut(strona, "historia-1366");
  wynik("historia: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Przełączniki przygotowawców ---------- */
async function scenariuszPrzelacznikow(przegladarka) {
  await ustawKolejke();
  const { kontekst, strona, bledy } = await otworz(przegladarka, CENTRUM);
  await czekajNaTabele(strona);
  wynik("przełączniki: sekcja „Przygotowywanie napraw” jest domyślnie zwinięta", (await strona.locator('[data-akcja="section-toggle"]', { hasText: "Przygotowywanie napraw" }).getAttribute("aria-expanded")) === "false");
  await strona.locator('[data-akcja="section-toggle"]', { hasText: "Przygotowywanie napraw" }).click();
  const tabela = '[data-table="kolejka-przygotowawcy"]';
  await strona.locator(tabela).waitFor({ timeout: 5000 });
  wynik("przełączniki: lista pokazuje przygotowawców z ich stanem", await wiersze(strona, tabela).count() === 3 && /Wyłączony/.test(await wiersz(strona, "Ponowne uruchomienie zadania z błędem", tabela).innerText())
    && /Zmienione ręcznie/.test(await wiersz(strona, "Ponowne uruchomienie zadania z błędem", tabela).innerText()));
  const okno = strona.locator("#okno-akcji");
  await dtKlikAkcje(akcja(strona, "Uruchomienie usługi, która padła", "kolejka-przelacz", tabela));
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("przełączniki: wyłączenie idzie przez okno z akcją przełącznika", przygotowanie.akcja === "repair-preparer-toggle" && przygotowanie.cel.przygotowawca === "service_start" && przygotowanie.cel.wlaczony === false
    && /Wyłączyć przygotowywanie\?/.test(await okno.locator("h2").innerText()), JSON.stringify(przygotowanie));
  wynik("przełączniki: wykonanie kończy się wynikiem w oknie", await potwierdzOkno(strona, "Przełącznik zmieniony"));
  await zrzut(strona, "przelaczniki-1366");
  wynik("przełączniki: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- „Wymaga decyzji” i alarm nieudanej naprawy ---------- */
const POWOD_TUNELU = "Konto usługi diagnostyki nie ma uprawnienia polkit org.freedesktop.network1.reload, więc „networkctl reload” kończy się odmową. Uprawnienie musi nadać administrator serwera.";
const POWOD_PAMIECI = "Nie ma procesu, który można bezpiecznie zaproponować do zakończenia albo restartu; zostaje decyzja właściciela.";
const ID_ALARMU_PORAZKI = `naprawa:${POZYCJA_NIEUDANA}:krytyczny`;
function dodajDecyzje(stan) {
  const s = stan.serwery[SERWER].repair_queue;
  s.decisions = [
    { id: "dec-aaaaaaaaaaaa", preparer: "tunnel_restart", server: SERWER, name: "Napraw tunel", problem: "Połączenie sieciowe danaco-vrack jest wyłączone.", reason: POWOD_TUNELU, kind: "siec", area: "polaczenia", alarm_id: "siec:danaco-vrack:ostrzezenie", since: iso(12) },
    { id: "dec-bbbbbbbbbbbb", preparer: "memory_consumer_action", server: SERWER, name: "Zwolnij pamięć", problem: "Zostało mało wolnej pamięci RAM: 4%.", reason: POWOD_PAMIECI, kind: "pamiec", area: "pamiec", alarm_id: "pamiec:dostepna:krytyczny", since: iso(8) },
  ];
  stan.serwery[SERWER].alarmy.push({
    id: ID_ALARMU_PORAZKI, poziom: "krytyczny", obszar: "naprawa", cel: POZYCJA_NIEUDANA, od: iso(5),
    tekst: "Naprawa „Zakończ pozostałości” na serwerze danaco-nexus nie powiodła się: Nadal działają 2 procesy. Problem: Po zakończonych sesjach zostało 11 procesów.",
    rada: "Sprawdź przebieg i kontrole skutku w Centrum napraw (pozycja w sekcji „W toku i ostatnie”). System nie ponowi jej sam: kolejna propozycja pojawi się po godzinie albo po zmianie przyczyny i znów będzie czekać na Twoje zatwierdzenie.",
  });
}
async function scenariuszWymagaDecyzji(przegladarka) {
  await ustawKolejke(dodajDecyzje);
  const { kontekst, strona, bledy } = await otworz(przegladarka, CENTRUM);
  await czekajNaTabele(strona);
  const lista = strona.locator("ul.centrum-napraw-lista li");
  const decyzje = lista.filter({ hasText: "Połączenie sieciowe danaco-vrack jest wyłączone." });
  const tekst = await tekstStrony(strona);
  wynik("decyzje: blok „Wymaga decyzji” ma obie decyzje z kolejki z powodem", /Wymaga decyzji/.test(tekst) && await decyzje.count() === 1 && /networkctl reload/.test(await decyzje.innerText())
    && /zostaje decyzja właściciela/.test(await lista.filter({ hasText: "Zostało mało wolnej pamięci RAM" }).innerText()), (await lista.allInnerTexts()).join(" | ").slice(0, 300));
  const bez = await strona.locator(".statistics-statystyka", { hasText: "Bez automatu" }).first().innerText();
  wynik("decyzje: statystyka „Bez automatu” liczy te wiersze", Number((bez.match(/\d+/) || ["-1"])[0]) === await lista.count(), bez.replace(/\s+/g, " "));
  wynik("decyzje: przejście prowadzi do obszaru Połączenia", (await decyzje.locator("a").first().getAttribute("href")).endsWith(`#/serwer/${SERWER}/connections`));
  wynik("decyzje: nie mają przycisku zatwierdzenia ani pola w tabeli do zatwierdzenia", (await decyzje.locator("button").count()) === 0 && !/Połączenie sieciowe danaco-vrack/.test(await wiersze(strona).allInnerTexts().then((x) => x.join(" "))));
  wynik("decyzje: nic nie zostało przygotowane ani wykonane", (await licznik()).przygotuj === 0 && ((await licznik()).wykonania || []).length === 0);
  await strona.locator("#widok h2", { hasText: "Wymaga decyzji" }).scrollIntoViewIfNeeded();
  await zrzut(strona, "wymaga-decyzji-1366");
  wynik("decyzje: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();

  const alarm = await otworz(przegladarka, ALARMY);
  const karta = alarm.strona.locator("#widok tr[data-row]", { hasText: "Naprawa „Zakończ pozostałości”" });
  await karta.waitFor({ timeout: 8000 });
  await karta.locator('[data-akcja="table-toggle"]').click();
  const szczegolyAlarmu = alarm.strona.locator("#widok tr.data-table-detail");
  await szczegolyAlarmu.locator("a", { hasText: "Otwórz" }).waitFor({ timeout: 8000 });
  const odnosnik = szczegolyAlarmu.locator("a", { hasText: "Otwórz" }).first();
  const tekstAlarmu = (await karta.innerText()) + " " + (await szczegolyAlarmu.innerText());
  wynik("alarm nieudanej naprawy: wiersz krytyczny prowadzi do Centrum napraw", /Krytyczny/.test(await karta.innerText()) && /Centrum napraw/.test(await szczegolyAlarmu.innerText()) && (await odnosnik.getAttribute("href")).endsWith(`#/serwer/${SERWER}/centrum-napraw`), tekstAlarmu.replace(/\s+/g, " ").slice(0, 300));
  wynik("alarm nieudanej naprawy: rada nie obiecuje automatycznej próby", /nie ponowi jej sam/.test(tekstAlarmu) && (await karta.locator('[data-akcja="table-action"], [data-naprawa]').filter({ hasText: /Zatwierdź|Napraw|Uruchom/ }).count()) === 0);
  await karta.scrollIntoViewIfNeeded();
  await zrzut(alarm.strona, "alarm-nieudanej-naprawy-1366");
  wynik("alarm nieudanej naprawy: brak błędów skryptu", alarm.bledy.length === 0, alarm.bledy.join(" | "));
  await alarm.kontekst.close();

  const axe = zrodloAxe();
  for (const szerokosc of [1366, 400]) {
    await ustawKolejke(dodajDecyzje);
    const telefon = await otworz(przegladarka, CENTRUM, { szerokosc });
    await czekajNaTabele(telefon.strona);
    wynik(`decyzje ${szerokosc} px: brak poziomego przewijania`, await bezNadmiaru(telefon.strona));
    wynik(`decyzje ${szerokosc} px: powód jest widoczny`, await telefon.strona.locator("ul.centrum-napraw-lista li", { hasText: "networkctl reload" }).first().isVisible());
    if (szerokosc === 400) {
      await telefon.strona.locator("#widok h2", { hasText: "Wymaga decyzji" }).scrollIntoViewIfNeeded();
      await zrzut(telefon.strona, "wymaga-decyzji-400");
    }
    if (axe) {
      const naruszenia = await naruszeniaAxe(telefon.strona, axe);
      wynik(`dostępność ${szerokosc} px: Centrum napraw z decyzjami`, naruszenia.length === 0, naruszenia.join("; "));
    }
    wynik(`decyzje ${szerokosc} px: brak błędów skryptu`, telefon.bledy.length === 0, telefon.bledy.join(" | "));
    await telefon.kontekst.close();
  }
}

/* ---------- Telefon i dostępność ---------- */
async function scenariuszTelefonuIDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  for (const szerokosc of [1366, 400]) {
    await ustawKolejke();
    const { kontekst, strona, bledy } = await otworz(przegladarka, CENTRUM, { szerokosc });
    await czekajNaTabele(strona);
    wynik(`${szerokosc} px: „Zatwierdź” jest widoczne w wierszu`, (await akcja(strona, "Uruchom usługę", "kolejka-zatwierdz").count()) === 1);
    await zMenuWiersza(strona, "Uruchom usługę", "kolejka-szczegoly");
    await strona.locator(PANEL).waitFor({ timeout: 5000 });
    await zrzut(strona, `centrum-${szerokosc}`);
    wynik(`${szerokosc} px: brak poziomego przewijania`, await bezNadmiaru(strona));
    wynik(`${szerokosc} px: panel szczegółów ma polecenie i działania`, /systemctl start danaco-zapis-kontrola\.service/.test(await strona.locator(PANEL).innerText()) && await strona.locator(`${PANEL} [data-akcja="kolejka-panel-odrzuc"]`).isVisible());
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe);
      wynik(`dostępność ${szerokosc} px: Centrum napraw z kolejką`, naruszenia.length === 0, naruszenia.join("; "));
    }
    if (szerokosc === 1366) {
      await dtKlikAkcje(akcja(strona, "Uruchom usługę", "kolejka-zatwierdz"));
      await strona.locator("#okno-akcji #okno-wykonaj").waitFor({ timeout: 10000 });
      if (axe) {
        const naruszenia = await naruszeniaAxe(strona, axe).catch((e) => ["błąd axe: " + e.message]);
        wynik("dostępność: okno zatwierdzenia", naruszenia.length === 0, naruszenia.join("; "));
      }
      await strona.keyboard.press("Escape");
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
      scenariuszListyIFiltrow, scenariuszKolejkiWylaczonej, scenariuszZatwierdzeniaPojedynczego, scenariuszZatwierdzeniaZbiorczego, scenariuszCofnijIOdrzuc,
      scenariuszOdmowyBezSesji, scenariuszKartyAlarmuIPulpitu, scenariuszHistoriiNapraw, scenariuszPrzelacznikow, scenariuszWymagaDecyzji, scenariuszTelefonuIDostepnosci,
    };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", alarmyHistoria: "ok", dziennikKolejka: false });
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
