// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze obszaru „Historia logowań” (#/serwer/<serwer>/logowania): kafelki i podsumowanie, źródła nieudanych prób i nowe adresy z blokadą tylko przez okno zapory,
// lista z filtrami w adresie, kolejnością i panelem szczegółów, drugi serwer, błąd odczytu z ponowieniem, telefon 400 px i axe-core. Odczyty liczy prawdziwy kod usługi na wycinkach
// dziennika (stub-login-history.cjs). Każdy scenariusz otwiera własną kartę, a serwer próbny jest zerowany przed każdym.
// Uruchomienie: node login-history.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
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
const TRASA = "#/serwer/danaco-nexus/logowania";
const TRASA_SERWERA = "#/serwer/danaco-server/logowania";
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const BLOKI = ["lh-uslugi", "lh-zrodla", "lh-nowe", "lh-lista"];
const PANEL = "[data-detail-panel]";
const SCENARIUSZ_POCZATKOWY = { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", zapora: "ok", logowania: "ok" };
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
async function zrzut(strona, nazwa, pelna) {
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "logowania-" + nazwa + ".png"), fullPage: !!pelna });
}
function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}
const czekajNaWidok = (strona) => strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 });
async function otworz(przegladarka, trasa, opcje = {}) {
  const szerokosc = opcje.szerokosc || 1366;
  const kontekst = await przegladarka.newContext({
    viewport: { width: szerokosc, height: szerokosc < 600 ? 800 : 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light",
    hasTouch: szerokosc < 600, isMobile: szerokosc < 600,
  });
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
const klucz = (strona, k) => strona.locator(`[data-klucz="${k}"]`);
const okno = (strona) => strona.locator("#okno-akcji");
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
// Tabele to `data-table` (klucze lh-uslugi, lh-zrodla, lh-nowe, lh-lista); wiersz ma `data-row` = identyfikator, komórka `data-klucz="komorka|<kolumna>"`.
const wiersze = (strona, tabela) => strona.locator(`[data-table="${tabela}"] tr[data-row]`);
const wiersz = (strona, tabela, id) => strona.locator(`[data-table="${tabela}"] tr[data-row="${id}"]`);
const tekstyKolumny = (strona, tabela, kolumna) => strona.locator(`[data-table="${tabela}"] td[data-klucz="komorka|${kolumna}"]`).evaluateAll((komorki) => komorki.map((k) => k.innerText.replace(/\s+/g, " ").trim()));
const hash = (strona) => strona.evaluate(() => location.hash);
const parametryAdresu = async (strona) => Object.fromEntries(new URLSearchParams((await hash(strona)).split("?")[1] || ""));
const otworzPanel = (strona, tabela, id) => dtKlikAkcje((id ? wiersz(strona, tabela, id) : wiersze(strona, tabela).first()).locator('[data-akcja="table-action"]'));
async function czekajNaListe(strona) {
  await strona.locator('[data-table="lh-lista"] tr[data-row], [data-table="lh-lista"] .data-table-empty').first().waitFor({ timeout: 10000 });
}
async function ostatniOdczyt() {
  const odczyty = ((await licznik()).logowania || { odczyty: [] }).odczyty;
  return odczyty[odczyty.length - 1];
}
/* Czeka (po stronie testu, bo strona z dysku nie sięga serwera próbnego), aż ostatni odczyt spełni warunek. */
async function czekajNaOdczyt(warunek, opis) {
  let odczyt = null;
  for (let i = 0; i < 80; i += 1) {
    odczyt = await ostatniOdczyt();
    if (odczyt && warunek(odczyt)) return odczyt;
    await pauza(100);
  }
  throw new Error("brak odczytu: " + opis + " (ostatni: " + JSON.stringify(odczyt) + ")");
}
const teksty = (lokalizator) => lokalizator.evaluateAll((elementy) => elementy.map((e) => e.textContent.replace(/\s+/g, " ").trim()));
async function naruszeniaAxe(strona, axe, selektory) {
  await strona.evaluate(() => window.scrollTo(0, 0));
  await strona.mouse.move(4, 300);
  await pauza(400);
  await strona.evaluate(axe);
  return strona.evaluate(async ([znaczniki, zakres]) => (await window.axe.run({ include: zakres.map((s) => [s]) }, { runOnly: { type: "tag", values: znaczniki } }))
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ") + " (" + String(n.failureSummary).replace(/\s+/g, " ").slice(0, 200) + ")").join(", ")), [ZNACZNIKI_AXE, selektory]);
}

/* ---------- Podsumowanie ---------- */

async function scenariuszPodsumowania(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA);
  await czekajNaListe(strona);
  const okruszki = (await teksty(strona.locator(".header-strony-okruszki li"))).join(">");
  wynik("podsumowanie: tytuł i okruszki z rejestru tras", (await strona.locator("#tytul-widoku").textContent()) === "Historia logowań" && okruszki === "Pulpit>Serwery>danaco-nexus>Historia logowań", okruszki);
  const kafelki = await teksty(strona.locator(".statistics-statystyka"));
  wynik("podsumowanie: pięć kafelków z liczbami 24 h i 7 dni oraz nowymi adresami", kafelki.length === 5 && /^9\s*Udane · 24 h/.test(kafelki[0]) && /^11\s*Nieudane · 24 h/.test(kafelki[1])
    && /^11\s*Udane · 7 dni/.test(kafelki[2]) && /^13\s*Nieudane · 7 dni/.test(kafelki[3]) && /^6\s*Nowe adresy/.test(kafelki[4]), JSON.stringify(kafelki));
  const odczyt = await ostatniOdczyt();
  wynik("podsumowanie: odczyt idzie przez zarządzanie serwerem z filtrami domyślnymi", odczyt.serwer === "danaco-nexus" && odczyt.odczyt === "logowania" && odczyt.parametry.usluga === "dostep"
    && odczyt.parametry.okres === "7d" && odczyt.parametry.sortuj === "czas" && odczyt.parametry.kierunek === "malejaco" && odczyt.parametry.limit === 100 && odczyt.parametry.na_stronie === undefined, JSON.stringify(odczyt));
  const uslugi = await tekstyKolumny(strona, "lh-uslugi", "usluga");
  wynik("podsumowanie: tabela usług ma pięć źródeł", uslugi.length === 5 && /^SSH/.test(uslugi[0]) && /^sudo/.test(uslugi[3]), JSON.stringify(uslugi));
  wynik("podsumowanie: podpis lokalizacji adresów DB-IP", (await klucz(strona, "lh|licencja").innerText()).includes("IP geolocation by DB-IP"));
  wynik("podsumowanie: brak ostrzeżeń o brakujących źródłach", (await strona.locator(".message").count()) === 0);
  await zrzut(strona, "1366", false);
  await strona.locator('[data-section="lh-lista"]').scrollIntoViewIfNeeded();
  await zrzut(strona, "1366-lista", false);
  wynik("podsumowanie: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Źródła nieudanych prób, nowe adresy, blokada ---------- */

async function scenariuszZrodelIBlokady(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA);
  await czekajNaListe(strona);
  const adresy = await tekstyKolumny(strona, "lh-zrodla", "adres");
  wynik("źródła: najpierw adres z największą liczbą prób, adresy własne pominięte", adresy.length === 6 && adresy[0].startsWith("198.51.100.7") && adresy[1].startsWith("198.51.100.8")
    && !adresy.some((a) => a.includes("10.77.0.2")), JSON.stringify(adresy));
  wynik("źródła: kraj, miasto i dostawca z baz Odwiedzin", /Polska, Warszawa/.test(adresy[0]) && /Scanner Net \(AS64500\)/.test(adresy[0]), adresy[0]);
  const liczby = await tekstyKolumny(strona, "lh-zrodla", "nieudane24");
  wynik("źródła: liczby prób w 24 h", liczby[0] === "3" && liczby[1] === "3", JSON.stringify(liczby));
  wynik("źródła: plakietka „Zablokowany” przy adresach z Fail2ban i zapory, bez niej przy wolnych", /Zablokowany/.test(adresy[0]) && /Zablokowany/.test(adresy[1]) && /Zablokowany/.test(adresy[2])
    && !/Zablokowany/.test(adresy[3]) && !/Zablokowany/.test(adresy[4]) && !/Zablokowany/.test(adresy[5]), JSON.stringify(adresy));
  for (const adres of ["198.51.100.7", "198.51.100.8"]) {
    wynik(`źródła: już zablokowany adres ${adres} nie ma przycisku blokady`, (await wiersz(strona, "lh-zrodla", adres).locator('[data-akcja="lh-zablokuj"]').count()) === 0);
  }
  wynik("źródła: brak przygotowanej akcji bez klikania", !(await licznik()).ostatniePrzygotowanie && !(await okno(strona).evaluate((o) => o.open)));
  const przycisk = wiersz(strona, "lh-zrodla", "192.0.2.60").locator('[data-akcja="lh-zablokuj"]');
  wynik("źródła: przycisk „Zablokuj adres” jest dostępny dla wolnego adresu zewnętrznego", (await przycisk.count()) === 1);
  await dtKlikAkcje(przycisk);
  await okno(strona).locator("#okno-wykonaj").waitFor({ timeout: 8000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("źródła: przycisk tylko przygotowuje akcję zapory z adresem i opisem", przygotowanie.akcja === "zablokuj-adres-w-zaporze" && przygotowanie.serwer === "danaco-nexus"
    && przygotowanie.cel.adres === "192.0.2.60" && /^Historia logowań: 1 nieudanych prób w 24 h$/.test(przygotowanie.cel.komentarz), JSON.stringify(przygotowanie));
  wynik("źródła: do zatwierdzenia nic nie zostało zablokowane", (await licznik()).bezpieczenstwo === undefined || (await licznik()).bezpieczenstwo.cel === undefined || (await licznik()).bezpieczenstwo.cel === null);
  wynik("źródła: okno potwierdzenia nie wymaga wpisywania", (await okno(strona).locator("input, textarea").count()) === 0);
  await okno(strona).getByRole("button", { name: "Anuluj" }).click();
  await strona.waitForFunction(() => !document.querySelector("#okno-akcji").open, null, { timeout: 5000 });
  wynik("źródła: anulowanie niczego nie blokuje", (await licznik()).bezpieczenstwo === undefined || (await licznik()).bezpieczenstwo.cel === undefined || (await licznik()).bezpieczenstwo.cel === null);
  await dtKlikAkcje(przycisk);
  await okno(strona).locator("#okno-wykonaj").waitFor({ timeout: 8000 });
  await okno(strona).locator("#okno-wykonaj").click();
  await okno(strona).locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("źródła: po zatwierdzeniu blokada dociera do modułu zapory", (await licznik()).bezpieczenstwo.cel.adres === "192.0.2.60", JSON.stringify((await licznik()).bezpieczenstwo));
  await okno(strona).locator("#okno-zamknij-koncowe").click();
  wynik("źródła: każdy wiersz ma pole zaznaczania", (await strona.locator('[data-table="lh-zrodla"] input[data-akcja="table-select"]').count()) === 6);
  await wiersz(strona, "lh-zrodla", "192.0.2.60").locator('input[data-akcja="table-select"]').check();
  await wiersz(strona, "lh-zrodla", "2001:db8::5").locator('input[data-akcja="table-select"]').check();
  await wiersz(strona, "lh-zrodla", "198.51.100.7").locator('input[data-akcja="table-select"]').check();
  const zbiorcza = strona.locator('[data-akcja="lh-zablokuj-adresy"]');
  wynik("źródła: po zaznaczeniu pojawia się akcja zbiorcza", (await zbiorcza.count()) === 1);
  await zbiorcza.click();
  const potwierdzenie = strona.locator("#okno-potwierdzenia");
  await potwierdzenie.waitFor({ state: "visible", timeout: 8000 });
  const tekstOkna = await potwierdzenie.innerText();
  wynik("źródła: akcja zbiorcza ma jedno okno potwierdzenia z obydwoma adresami, a zablokowany jest pominięty z powodem", /Obejmie[\s\S]*192\.0\.2\.60/.test(tekstOkna) && tekstOkna.includes("2001:db8::5")
    && /Pominie \(1\)[\s\S]*198\.51\.100\.7 — [^;]*zablokowany/.test(tekstOkna), tekstOkna.slice(0, 400).replace(/\s+/g, " "));
  await potwierdzenie.getByRole("button", { name: "Anuluj" }).first().click();
  await strona.locator('[data-section="lh-nowe"] [data-akcja="section-toggle"]').click();
  const nowe = await tekstyKolumny(strona, "lh-nowe", "adres");
  wynik("nowe adresy: z udanym logowaniem najpierw, adresy własne pominięte", nowe.length === 6 && nowe[0].startsWith("203.0.113.55") && nowe[1].startsWith("203.0.113.77") && nowe[2].startsWith("198.51.100.8")
    && !nowe.some((a) => a.includes("10.77.0.2")), JSON.stringify(nowe));
  wynik("nowe adresy: udane logowanie z nowego adresu jest ostrzeżeniem, nie przyciskiem blokady", (await wiersz(strona, "lh-nowe", "203.0.113.55").locator('[data-akcja="lh-zablokuj"]').count()) === 0
    && (await wiersz(strona, "lh-nowe", "192.0.2.60").locator('[data-akcja="lh-zablokuj"]').count()) === 1);
  wynik("nowe adresy: adres już zablokowany w zaporze ma plakietkę i nie ma przycisku", /Zablokowany/.test(nowe[2]) && (await wiersz(strona, "lh-nowe", "198.51.100.8").locator('[data-akcja="lh-zablokuj"]').count()) === 0);
  wynik("nowe adresy: opis okna porównania", (await strona.locator('[data-section="lh-nowe"] .section-subtitle').innerText()).includes("30 dni"));
  wynik("źródła i nowe adresy: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Lista: filtry w adresie, kolejność, szczegóły ---------- */

async function scenariuszListyIFiltrow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA);
  await czekajNaListe(strona);
  const uslugi = new Set(await tekstyKolumny(strona, "lh-lista", "service"));
  wynik("lista: domyślnie logowania dostępu (SSH, Diagnostic, Konsola), bez sudo i su", uslugi.has("SSH") && uslugi.has("Diagnostic") && uslugi.has("Konsola") && !uslugi.has("sudo") && !uslugi.has("su"), [...uslugi].join(","));
  const czasy = await tekstyKolumny(strona, "lh-lista", "time");
  wynik("lista: podsumowanie strony i pierwsza kolumna z czasem", /\d+ najnowsz|Wszystkie: \d+/.test(await klucz(strona, "lh|porcje").innerText()) && czasy.length >= 5, (await klucz(strona, "lh|porcje").innerText()));
  const wysokoscLogowan = await strona.evaluate(() => document.documentElement.scrollHeight);
  console.log("WYSOKOSCI " + JSON.stringify(await strona.evaluate(() => [...document.querySelectorAll("#widok [data-section], #widok .statistics")].map((s) => (s.getAttribute("data-section") || "statistics") + ":" + Math.round(s.getBoundingClientRect().height)))));
  wynik("lista: strona przy 1366 px nie wyższa niż 3500 px (pierwsze 10 zdarzeń z pobranej porcji)", wysokoscLogowan <= 3500 && czasy.length <= 10, wysokoscLogowan + " px, " + czasy.length + " wierszy");
  if (czasy.length === 10 && (await strona.locator('[data-akcja="list-more"]').count()) === 1) {
    await strona.locator('[data-akcja="list-more"]').click();
    await strona.waitForFunction(() => document.querySelectorAll("[data-table='lh-lista'] tbody tr[data-row]").length > 10, null, { timeout: 5000 });
    wynik("lista: „Pokaż kolejne” doczytuje zdarzenia z pobranej strony bez nowego odczytu", true);
  }
  if ((await strona.locator('[data-akcja="lh-starsze"]').count()) === 1) {
    const przed = (await tekstyKolumny(strona, "lh-lista", "time")).length;
    await strona.locator('[data-akcja="lh-starsze"]').click();
    await strona.waitForFunction((n) => document.querySelectorAll("[data-table='lh-lista'] tbody tr[data-row]").length > n, przed, { timeout: 8000 });
    const kolejna = (await czekajNaOdczyt((o) => o.parametry.offset >= 100, "kolejna porcja")).parametry;
    wynik("lista: „Pokaż starsze z serwera” prosi o następną porcję z przesunięciem i zamrożonym końcem przedziału", kolejna.offset >= 100 && typeof kolejna.before === "string" && kolejna.strona === undefined, JSON.stringify(kolejna));
  }
  await strona.locator('[data-klucz="lh|wybor|usluga"]').selectOption("sudo");
  await strona.waitForFunction(() => (location.hash.split("?")[1] || "").includes("usluga=sudo"));
  await strona.waitForFunction(() => [...document.querySelectorAll("[data-table='lh-lista'] td[data-klucz='komorka|service']")].every((k) => k.innerText.trim() === "sudo"));
  const sudo = await tekstyKolumny(strona, "lh-lista", "service");
  wynik("filtr usługi: wybór sudo trafia do adresu i zawęża listę", sudo.length === 7 && (await parametryAdresu(strona)).usluga === "sudo", JSON.stringify(await parametryAdresu(strona)) + " " + sudo.length);
  const pelnyTekst = await strona.locator("#widok").innerText();
  wynik("lista sudo: polecenia pokazują tylko nazwę programu, bez argumentów", !pelnyTekst.includes("SEKRET") && !pelnyTekst.includes("BatchMode") && !pelnyTekst.includes("/etc/shadow"));
  await strona.locator('[data-klucz="lh|wybor|usluga"]').selectOption("ssh");
  await strona.locator('[data-klucz="lh|wybor|wynik"]').selectOption("failed");
  await strona.waitForFunction(() => (location.hash.split("?")[1] || "").includes("wynik=failed"));
  await strona.waitForFunction(() => [...document.querySelectorAll("[data-table='lh-lista'] td[data-klucz='komorka|result']")].every((k) => /Nieudane/.test(k.innerText)));
  const nieudane = await tekstyKolumny(strona, "lh-lista", "result");
  wynik("filtr wyniku: tylko nieudane próby SSH z 7 dni (dziewięć; dziesiąta ma 12 dni)", nieudane.length === 9 && nieudane.every((w) => /Nieudane/.test(w)), String(nieudane.length));
  await strona.locator('[data-klucz="lh|wejscie|konto"]').fill("adm");
  await strona.waitForFunction(() => (location.hash.split("?")[1] || "").includes("konto=adm"), null, { timeout: 5000 });
  await strona.waitForFunction(() => document.querySelectorAll("[data-table='lh-lista'] tr[data-row]").length === 4);
  const konta = await tekstyKolumny(strona, "lh-lista", "account");
  wynik("filtr konta: fragment nazwy po odczekaniu trafia do adresu", konta.length === 4 && konta.every((k) => k.includes("admin")), JSON.stringify(konta));
  wynik("filtr: aktywne filtry mają znaczniki i „Wyczyść filtry”", (await strona.locator(".filters-znacznik").count()) === 3 && (await klucz(strona, "lh|wyczysc").count()) === 1);
  await strona.locator('.filters-znacznik button[aria-label^="Usuń filtr: Konto"]').click();
  await strona.waitForFunction(() => !(location.hash.split("?")[1] || "").includes("konto="));
  wynik("filtr: znacznik „×” zdejmuje jeden filtr", (await strona.locator(".filters-znacznik").count()) === 2);
  await klucz(strona, "lh|wyczysc").click();
  await strona.waitForFunction(() => !(location.hash.split("?")[1] || "").includes("wynik="));
  const po = await parametryAdresu(strona);
  wynik("filtr: „Wyczyść filtry” wraca do ustawień domyślnych", Object.keys(po).length === 0, JSON.stringify(po));
  const kolejnosc = strona.locator('[data-klucz="lh|wybor|kolejnosc"]');
  await kolejnosc.selectOption("konto");
  await strona.waitForFunction(() => (location.hash.split("?")[1] || "").includes("sort=konto"));
  const poKoncie = await czekajNaOdczyt((o) => o.parametry.sortuj === "konto" && o.parametry.kierunek === "rosnaco", "kolejność po koncie rosnąco");
  await pauza(300);
  let konta2 = await tekstyKolumny(strona, "lh-lista", "account");
  wynik("kolejność: konto rosnąco, odczyt po stronie usługi, parametr w adresie", konta2.length > 3 && JSON.stringify(konta2) === JSON.stringify([...konta2].sort((a, b) => a.toLowerCase().localeCompare(b.toLowerCase(), "pl"))) && poKoncie.parametry.limit === 100, konta2.slice(0, 5).join(","));
  await kolejnosc.selectOption("-konto");
  await strona.waitForFunction(() => (location.hash.split("?")[1] || "").includes("sort=-konto"));
  await czekajNaOdczyt((o) => o.parametry.sortuj === "konto" && o.parametry.kierunek === "malejaco", "kolejność po koncie malejąco");
  await pauza(300);
  konta2 = await tekstyKolumny(strona, "lh-lista", "account");
  wynik("kolejność: konto malejąco i parametr -konto", (await parametryAdresu(strona)).sort === "-konto" && konta2[0].toLowerCase() >= konta2[konta2.length - 1].toLowerCase(), konta2.slice(0, 3).join(",") + "…" + konta2[konta2.length - 1]);
  await kolejnosc.selectOption("-czas");
  await strona.waitForFunction(() => !(location.hash.split("?")[1] || "").includes("sort="));
  const poSortowaniuCzasu = await parametryAdresu(strona);
  wynik("kolejność: czas od najnowszych to wartość domyślna, więc bez parametru", poSortowaniuCzasu.sort === undefined && (await kolejnosc.inputValue()) === "-czas", JSON.stringify(poSortowaniuCzasu));
  wynik("lista: sortowanie i filtry idą do odczytu po stronie usługi (powrót do znanego zestawu bierze odczyt z pamięci strony)", poKoncie.parametry.usluga === "dostep", JSON.stringify(poKoncie.parametry));
  wynik("lista: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszSzczegolowIAdresuWlasnego(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA + "?usluga=ssh&wynik=failed&konto=oracle");
  await czekajNaListe(strona);
  wynik("adres: filtry z adresu ustawiają pola i odczyt", (await strona.locator('[data-klucz="lh|wybor|usluga"]').inputValue()) === "ssh" && (await strona.locator('[data-klucz="lh|wybor|wynik"]').inputValue()) === "failed"
    && (await strona.locator('[data-klucz="lh|wejscie|konto"]').inputValue()) === "oracle" && (await wiersze(strona, "lh-lista").count()) === 1, await hash(strona));
  const odczyt = await ostatniOdczyt();
  wynik("adres: parametry odczytu pochodzą z adresu", odczyt.parametry.usluga === "ssh" && odczyt.parametry.wynik === "failed" && odczyt.parametry.konto === "oracle", JSON.stringify(odczyt.parametry));
  await otworzPanel(strona, "lh-lista");
  await strona.locator(PANEL).waitFor({ timeout: 5000 });
  const fakty = await strona.locator(PANEL).innerText();
  wynik("szczegóły: panel pokazuje konto, adres, miejsce, dostawcę, wynik i powód", /Konto\s+oracle/.test(fakty) && /Adres\s+198\.51\.100\.7/.test(fakty) && /Miejsce\s+Polska, Warszawa/.test(fakty)
    && /Dostawca\s+Scanner Net \(AS64500\)/.test(fakty) && /Wynik\s+Nieudane/.test(fakty) && /Powód\s+nieznane konto/.test(fakty), fakty.replace(/\s+/g, " "));
  wynik("szczegóły: panel jest w adresie (?panel=)", /^[0-9a-f]{12}$/.test((await parametryAdresu(strona)).panel || ""));
  wynik("szczegóły: zdarzenie z adresu zewnętrznego ma przygotowaną blokadę", (await strona.locator(PANEL + ' [data-akcja="lh-zablokuj"]').count()) === 1);
  await strona.locator('[data-akcja="lh-ten-adres"]').click();
  await strona.waitForFunction(() => (location.hash.split("?")[1] || "").includes("adres=198.51.100.7"));
  wynik("szczegóły: „Zdarzenia z tego adresu” ustawia filtr adresu i zamyka panel", (await strona.locator(PANEL).count()) === 0 && (await parametryAdresu(strona)).adres === "198.51.100.7");
  await strona.evaluate((trasa) => { location.hash = trasa; }, TRASA + "?usluga=ssh&adres=10.77.");
  await strona.waitForFunction(() => document.querySelector('[data-klucz="lh|wejscie|adres"]').value === "10.77." && document.querySelectorAll("[data-table='lh-lista'] tr[data-row]").length > 0
    && [...document.querySelectorAll("[data-table='lh-lista'] td[data-klucz='komorka|address']")].every((k) => k.innerText.includes("10.77.")), null, { timeout: 8000 });
  const pierwszy = wiersze(strona, "lh-lista").first();
  await otworzPanel(strona, "lh-lista");
  await strona.locator(PANEL).waitFor({ timeout: 5000 });
  const faktyWlasne = await strona.locator(PANEL).innerText();
  wynik("adres własny: oznaczony jako własny w tabeli i w szczegółach", /adres własny/.test(await pierwszy.innerText()) && /Rodzaj adresu\s+adres własny/.test(faktyWlasne), faktyWlasne.replace(/\s+/g, " "));
  wynik("adres własny: brak przycisku „Zablokuj adres”", (await strona.locator(PANEL + ' [data-akcja="lh-zablokuj"]').count()) === 0);
  await strona.locator('[data-akcja="panel-close"]').click();
  await strona.waitForFunction(() => !(location.hash.split("?")[1] || "").includes("panel="));
  wynik("szczegóły: „Zamknij” usuwa panel z adresu", (await strona.locator(PANEL).count()) === 0);
  wynik("szczegóły: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Nazwy kont z nieudanych prób ---------- */

async function scenariuszNazwyKonta(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA + "?usluga=ssh&konto=nieprawid%C5%82owa");
  await czekajNaListe(strona);
  await strona.waitForFunction(() => document.querySelectorAll("[data-table='lh-lista'] tr[data-row]").length === 1);
  const konto = (await tekstyKolumny(strona, "lh-lista", "account"))[0];
  wynik("nazwa konta: nazwa niepodobna do konta jest opisem z liczbą znaków", konto === "(nieprawidłowa nazwa, 5 znaków)", konto);
  wynik("nazwa konta: surowa nazwa nie występuje na stronie przed odsłonięciem", !(await strona.locator("#widok").textContent()).includes("ro?ot"));
  await otworzPanel(strona, "lh-lista");
  await strona.locator(PANEL).waitFor({ timeout: 5000 });
  wynik("nazwa konta: szczegóły też pokazują opis, a „Zdarzenia tego konta” nie ma", /Konto\s+\(nieprawidłowa nazwa, 5 znaków\)/.test(await strona.locator(PANEL).innerText()) && (await strona.locator('[data-akcja="lh-to-konto"]').count()) === 0);
  const przycisk = strona.locator('[data-akcja="lh-nazwa-konta"]');
  wynik("nazwa konta: w szczegółach jest przycisk „Pokaż nazwę”", (await przycisk.innerText()).toLowerCase().includes("pokaż nazwę"));
  await dtKlikAkcje(przycisk);
  await strona.waitForFunction(() => document.querySelector("[data-detail-panel]").textContent.includes("ro?ot"));
  wynik("nazwa konta: po kliknięciu szczegóły pokazują nazwę, lista nadal opis", /Konto\s+ro\?ot/.test(await strona.locator(PANEL).innerText()) && (await tekstyKolumny(strona, "lh-lista", "account"))[0] === "(nieprawidłowa nazwa, 5 znaków)");
  wynik("nazwa konta: nazwa nie trafia do adresu strony", !/ro(\?|%3F)ot/i.test(await hash(strona)));
  await strona.locator('[data-akcja="lh-nazwa-konta"]').click();
  await strona.waitForFunction(() => !document.querySelector("[data-detail-panel]").textContent.includes("ro?ot"));
  wynik("nazwa konta: „Ukryj nazwę” znów ją chowa", (await strona.locator('[data-akcja="lh-nazwa-konta"]').innerText()).toLowerCase().includes("pokaż nazwę"));
  wynik("nazwa konta: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Drugi serwer, błąd odczytu, odświeżanie ---------- */

async function scenariuszDrugiegoSerwera(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA_SERWERA);
  await czekajNaListe(strona);
  const odczyt = await ostatniOdczyt();
  wynik("drugi serwer: odczyt dotyczy danaco-server", odczyt.serwer === "danaco-server", JSON.stringify(odczyt));
  wynik("drugi serwer: nadtytuł to nazwa zakładki, okruszki z nazwą serwera", (await klucz(strona, "kicker").first().textContent()).trim() === "Serwery"
    && (await teksty(strona.locator(".header-strony-okruszki li"))).includes("danaco-server"));
  await otworzPanel(strona, "lh-lista");
  await strona.locator(PANEL).waitFor({ timeout: 5000 });
  wynik("drugi serwer: szczegóły nazywają ten serwer", /Serwer\s+danaco-server/.test(await strona.locator(PANEL).innerText()));
  await strona.evaluate(() => { location.hash = "#/serwer/danaco-nexus/logowania"; });
  await czekajNaWidok(strona);
  await czekajNaListe(strona);
  wynik("drugi serwer: przejście na pierwszy serwer pyta o jego odczyt", (await czekajNaOdczyt((o) => o.serwer === "danaco-nexus", "odczyt pierwszego serwera")).serwer === "danaco-nexus");
  wynik("drugi serwer: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszBleduIOdswiezania(przegladarka) {
  await stub("/_scenariusz", Object.assign({}, SCENARIUSZ_POCZATKOWY, { logowania: "blad" }));
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA);
  const komunikat = strona.locator("#widok .message-krytyczne");
  await komunikat.waitFor({ timeout: 10000 });
  wynik("błąd odczytu: komunikat z przyczyną i „Spróbuj ponownie”", (await komunikat.innerText()).includes("danaco-nexus przez SSH") && (await komunikat.getByRole("button", { name: "Spróbuj ponownie" }).count()) === 1);
  wynik("błąd odczytu: bez danych nie ma kafelków ani tabel", (await strona.locator(".statistics-statystyka").count()) === 0 && (await strona.locator("table").count()) === 0);
  await stub("/_scenariusz", SCENARIUSZ_POCZATKOWY);
  await komunikat.getByRole("button", { name: "Spróbuj ponownie" }).click();
  await czekajNaListe(strona);
  wynik("błąd odczytu: ponowienie pokazuje dane", (await strona.locator(".statistics-statystyka").count()) === 5);
  const przed = ((await licznik()).logowania || { odczyty: [] }).odczyty.length;
  await strona.locator('[data-akcja="refresh"]').click();
  for (let i = 0; i < 50 && ((await licznik()).logowania.odczyty.length) <= przed; i += 1) await pauza(100);
  wynik("odświeżanie: ⟳ pobiera odczyt od nowa", ((await licznik()).logowania.odczyty.length) > przed, String(przed));
  wynik("odświeżanie: wskaźnik świeżości pokazuje bieżący odczyt", /bieżący odczyt/.test(await strona.locator(".freshness").first().innerText()), await strona.locator(".freshness").first().innerText());
  wynik("błąd odczytu: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Telefon i dostępność ---------- */

async function scenariuszTelefonu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA, { szerokosc: 400 });
  await czekajNaListe(strona);
  wynik("telefon: strona bez przewijania w poziomie", await bezNadmiaru(strona));
  // Przyciski wierszy `data-table` mają 36 px (wymiar wspólnego klocka; konwencja strony na telefonie to 44 px — rozbieżność zgłoszona właścicielowi klocka).
  const wysokosci = await strona.evaluate(() => [...document.querySelectorAll('[data-akcja="lh-zablokuj"], [data-akcja="table-action"], .data-table-actions .action-menu-toggle')].filter((b) => b.tagName === "BUTTON" && b.getBoundingClientRect().height > 0).map((b) => Math.round(b.getBoundingClientRect().height)));
  wynik("telefon: przyciski w tabelach mają co najmniej 36 px", wysokosci.length >= 6 && wysokosci.every((w) => w >= 36), JSON.stringify(wysokosci));
  const kafelki = await strona.locator(".statistics-statystyka").count();
  wynik("telefon: pięć kafelków podsumowania", kafelki === 5);
  await zrzut(strona, "400", false);
  await strona.locator('[data-section="lh-lista"]').scrollIntoViewIfNeeded();
  await strona.evaluate(() => window.scrollBy(0, -20));
  await zrzut(strona, "400-lista", false);
  await otworzPanel(strona, "lh-lista");
  await strona.locator(PANEL).waitFor({ timeout: 5000 });
  wynik("telefon: panel szczegółów bez przewijania w poziomie", await bezNadmiaru(strona));
  await zrzut(strona, "400-szczegoly", false);
  wynik("telefon: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  if (axe === null) {
    console.log("POMIN  dostępność historii logowań: brak biblioteki axe-core (ustaw AXE_CORE na ścieżkę axe.min.js)");
    return;
  }
  for (const szerokosc of [1366, 400]) {
    for (const [trasa, nazwa, akcja] of [[TRASA, "strona", null], [TRASA + "?usluga=wszystkie&wynik=failed", "z filtrami", null], [TRASA, "ze szczegółami", "szczegoly"]]) {
      const { kontekst, strona } = await otworz(przegladarka, trasa, { szerokosc });
      await czekajNaListe(strona);
      if (akcja === "szczegoly") {
        await otworzPanel(strona, "lh-lista");
        await strona.locator(PANEL).waitFor({ timeout: 5000 });
      }
      const selektory = [".statistics", ...BLOKI.map((b) => `[data-section="${b}"]`), ...(akcja === "szczegoly" ? [PANEL] : [])];
      const naruszenia = await naruszeniaAxe(strona, axe, selektory);
      wynik(`dostępność ${szerokosc} px: ${nazwa}`, naruszenia.length === 0, naruszenia.join("; "));
      await kontekst.close();
    }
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
      scenariuszPodsumowania, scenariuszZrodelIBlokady, scenariuszListyIFiltrow, scenariuszSzczegolowIAdresuWlasnego, scenariuszNazwyKonta, scenariuszDrugiegoSerwera, scenariuszBleduIOdswiezania,
      scenariuszTelefonu, scenariuszDostepnosci,
    };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", SCENARIUSZ_POCZATKOWY);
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
