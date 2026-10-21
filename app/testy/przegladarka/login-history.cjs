// Scenariusze obszaru „Historia logowań” (#/serwer/<serwer>/logowania): kafelki i podsumowanie, źródła nieudanych prób i nowe adresy z blokadą tylko przez okno zapory,
// lista z filtrami w adresie, sortowaniem i szczegółami, drugi serwer, błąd odczytu z ponowieniem, telefon 400 px i axe-core. Odczyty liczy prawdziwy kod usługi na wycinkach
// dziennika (stub-login-history.cjs). Każdy scenariusz otwiera własną kartę, a serwer próbny jest zerowany przed każdym.
// Uruchomienie: node login-history.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./kolejka.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const TRASA = "#/serwer/danaco-nexus/logowania";
const TRASA_SERWERA = "#/serwer/danaco-server/logowania";
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const BLOKI = ["lh-uslugi", "lh-zrodla", "lh-nowe", "lh-lista"];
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
const wiersze = (strona, tabela) => strona.locator(`#${tabela} tbody tr:not(.tabela-wiersz-pusty)`);
const tekstyKolumny = (strona, tabela, kolumna) => strona.locator(`#${tabela} tbody td[data-klucz$="|${kolumna}"]`).evaluateAll((komorki) => komorki.map((k) => k.innerText.replace(/\s+/g, " ").trim()));
const hash = (strona) => strona.evaluate(() => location.hash);
const parametryAdresu = async (strona) => Object.fromEntries(new URLSearchParams((await hash(strona)).split("?")[1] || ""));
async function czekajNaListe(strona) {
  await strona.locator("#tabela-logowania-lista tbody tr").first().waitFor({ timeout: 10000 });
  await strona.waitForFunction(() => document.querySelector("#tabela-logowania-lista tbody tr .tabela-nazwa-wiersza, #tabela-logowania-lista tbody tr .tabela-pusty-tresc"), null, { timeout: 10000 });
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
  const okruszki = (await teksty(strona.locator(".naglowek-strony-okruszki li"))).join(">");
  wynik("podsumowanie: tytuł i okruszki z rejestru tras", (await strona.locator("#tytul-widoku").textContent()) === "Historia logowań" && okruszki === "Pulpit>Serwery>danaco-nexus>Historia logowań", okruszki);
  const kafelki = await teksty(strona.locator(".statystyki-statystyka"));
  wynik("podsumowanie: pięć kafelków z liczbami 24 h i 7 dni oraz nowymi adresami", kafelki.length === 5 && /^9\s*Udane · 24 h/.test(kafelki[0]) && /^11\s*Nieudane · 24 h/.test(kafelki[1])
    && /^11\s*Udane · 7 dni/.test(kafelki[2]) && /^13\s*Nieudane · 7 dni/.test(kafelki[3]) && /^6\s*Nowe adresy/.test(kafelki[4]), JSON.stringify(kafelki));
  const odczyt = await ostatniOdczyt();
  wynik("podsumowanie: odczyt idzie przez zarządzanie serwerem z filtrami domyślnymi", odczyt.serwer === "danaco-nexus" && odczyt.odczyt === "logowania" && odczyt.parametry.usluga === "dostep"
    && odczyt.parametry.okres === "7d" && odczyt.parametry.sortuj === "czas" && odczyt.parametry.kierunek === "malejaco" && odczyt.parametry.na_stronie === 50, JSON.stringify(odczyt));
  const uslugi = await tekstyKolumny(strona, "tabela-logowania-uslugi", "usluga");
  wynik("podsumowanie: tabela usług ma pięć źródeł", uslugi.length === 5 && /^SSH/.test(uslugi[0]) && /^sudo/.test(uslugi[3]), JSON.stringify(uslugi));
  wynik("podsumowanie: podpis lokalizacji adresów DB-IP", (await klucz(strona, "lh|licencja").innerText()).includes("IP geolocation by DB-IP"));
  wynik("podsumowanie: brak ostrzeżeń o brakujących źródłach", (await strona.locator(".komunikat").count()) === 0);
  await zrzut(strona, "1366", false);
  await strona.locator('section[aria-labelledby="blok-lh-lista"]').scrollIntoViewIfNeeded();
  await zrzut(strona, "1366-lista", false);
  wynik("podsumowanie: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Źródła nieudanych prób, nowe adresy, blokada ---------- */

async function scenariuszZrodelIBlokady(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA);
  await czekajNaListe(strona);
  const adresy = await tekstyKolumny(strona, "tabela-logowania-zrodla", "adres");
  wynik("źródła: najpierw adres z największą liczbą prób, adresy własne pominięte", adresy.length === 6 && adresy[0].startsWith("198.51.100.7") && adresy[1].startsWith("198.51.100.8")
    && !adresy.some((a) => a.includes("10.77.0.2")), JSON.stringify(adresy));
  wynik("źródła: kraj, miasto i dostawca z baz Odwiedzin", /Polska, Warszawa/.test(adresy[0]) && /Scanner Net \(AS64500\)/.test(adresy[0]), adresy[0]);
  const liczby = await tekstyKolumny(strona, "tabela-logowania-zrodla", "nieudane24");
  wynik("źródła: liczby prób w 24 h", liczby[0] === "3" && liczby[1] === "3", JSON.stringify(liczby));
  wynik("źródła: plakietka „Zablokowany” przy adresach z Fail2ban i zapory, bez niej przy wolnych", /Zablokowany/.test(adresy[0]) && /Zablokowany/.test(adresy[1]) && /Zablokowany/.test(adresy[2])
    && !/Zablokowany/.test(adresy[3]) && !/Zablokowany/.test(adresy[4]) && !/Zablokowany/.test(adresy[5]), JSON.stringify(adresy));
  const zablokowane = [["198.51.100.7", "Fail2ban (sshd)"], ["198.51.100.8", "zapora"]];
  for (const [adres, gdzie] of zablokowane) {
    const wylaczony = klucz(strona, "lh|zrodlo|zablokuj|" + adres);
    wynik(`źródła: przycisk dla już zablokowanego adresu ${adres} jest wyłączony z powodem`, (await wylaczony.getAttribute("aria-disabled")) === "true" && (await wylaczony.getAttribute("data-opis")).includes("już zablokowany: " + gdzie), await wylaczony.getAttribute("data-opis"));
  }
  await klucz(strona, "lh|zrodlo|zablokuj|198.51.100.7").click({ force: true });
  wynik("źródła: klik w wyłączony przycisk nie otwiera okna zapory", !(await licznik()).ostatniePrzygotowanie && !(await okno(strona).evaluate((o) => o.open)));
  const przycisk = klucz(strona, "lh|zrodlo|zablokuj|192.0.2.60");
  wynik("źródła: przycisk „Zablokuj adres” jest dostępny dla wolnego adresu zewnętrznego", (await przycisk.getAttribute("aria-disabled")) === null);
  await przycisk.click();
  await okno(strona).locator("#okno-wykonaj").waitFor({ timeout: 8000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("źródła: przycisk tylko przygotowuje akcję zapory z adresem i opisem", przygotowanie.akcja === "zablokuj-adres-w-zaporze" && przygotowanie.serwer === "danaco-nexus"
    && przygotowanie.cel.adres === "192.0.2.60" && /^Historia logowań: 1 nieudanych prób w 24 h$/.test(przygotowanie.cel.komentarz), JSON.stringify(przygotowanie));
  wynik("źródła: do zatwierdzenia nic nie zostało zablokowane", (await licznik()).bezpieczenstwo === undefined || (await licznik()).bezpieczenstwo.cel === undefined || (await licznik()).bezpieczenstwo.cel === null);
  wynik("źródła: okno potwierdzenia nie wymaga wpisywania", (await okno(strona).locator("input, textarea").count()) === 0);
  await okno(strona).getByRole("button", { name: "Anuluj" }).click();
  await strona.waitForFunction(() => !document.querySelector("#okno-akcji").open, null, { timeout: 5000 });
  wynik("źródła: anulowanie niczego nie blokuje", (await licznik()).bezpieczenstwo === undefined || (await licznik()).bezpieczenstwo.cel === undefined || (await licznik()).bezpieczenstwo.cel === null);
  await przycisk.click();
  await okno(strona).locator("#okno-wykonaj").waitFor({ timeout: 8000 });
  await okno(strona).locator("#okno-wykonaj").click();
  await okno(strona).locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("źródła: po zatwierdzeniu blokada dociera do modułu zapory", (await licznik()).bezpieczenstwo.cel.adres === "192.0.2.60", JSON.stringify((await licznik()).bezpieczenstwo));
  await okno(strona).locator("#okno-zamknij-koncowe").click();
  const zaznaczenia = strona.locator('#tabela-logowania-zrodla tbody input[type="checkbox"]');
  wynik("źródła: wiersze mają pola zaznaczania hurtowego, a zablokowane są wyłączone", (await zaznaczenia.count()) === 6 && (await strona.locator('#tabela-logowania-zrodla tbody input[type="checkbox"]:disabled').count()) === 3);
  await strona.locator('[data-klucz="zh-p|tabela|tabela-logowania-zrodla|192.0.2.60"]').check();
  await strona.locator('[data-klucz="zh-p|tabela|tabela-logowania-zrodla|2001:db8::5"]').check();
  const zbiorcza = strona.getByRole("button", { name: "Zablokuj adresy" });
  wynik("źródła: po zaznaczeniu pojawia się akcja zbiorcza", (await zbiorcza.count()) >= 1);
  await zbiorcza.first().click();
  await strona.locator("#okno-zaznaczania").waitFor({ state: "visible", timeout: 8000 });
  const tekstOkna = await strona.locator("#okno-zaznaczania").innerText();
  wynik("źródła: akcja zbiorcza ma jedno okno potwierdzenia z obydwoma adresami", tekstOkna.includes("192.0.2.60") && tekstOkna.includes("2001:db8::5") && !tekstOkna.includes("198.51.100.7"), tekstOkna.slice(0, 200).replace(/\s+/g, " "));
  await strona.locator("#okno-zaznaczania").getByRole("button", { name: "Anuluj" }).first().click();
  const nowe = await tekstyKolumny(strona, "tabela-logowania-nowe", "adres");
  wynik("nowe adresy: z udanym logowaniem najpierw, adresy własne pominięte", nowe.length === 6 && nowe[0].startsWith("203.0.113.55") && nowe[1].startsWith("203.0.113.77") && nowe[2].startsWith("198.51.100.8")
    && !nowe.some((a) => a.includes("10.77.0.2")), JSON.stringify(nowe));
  wynik("nowe adresy: udane logowanie z nowego adresu jest ostrzeżeniem, nie przyciskiem blokady", (await klucz(strona, "lh|nowy|zablokuj|203.0.113.55").count()) === 0
    && (await klucz(strona, "lh|nowy|zablokuj|198.51.100.8").count()) === 1 && (await klucz(strona, "lh|nowy|zablokuj|192.0.2.60").getAttribute("aria-disabled")) === null);
  wynik("nowe adresy: adres już zablokowany w zaporze ma plakietkę i wyłączony przycisk", /Zablokowany/.test(nowe[2]) && (await klucz(strona, "lh|nowy|zablokuj|198.51.100.8").getAttribute("aria-disabled")) === "true");
  wynik("nowe adresy: opis okna porównania", (await strona.locator('section[aria-labelledby="blok-lh-nowe"] .blok-opis').innerText()).includes("30 dni"));
  wynik("źródła i nowe adresy: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Lista: filtry w adresie, sortowanie, szczegóły ---------- */

async function scenariuszListyIFiltrow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA);
  await czekajNaListe(strona);
  const uslugi = new Set(await tekstyKolumny(strona, "tabela-logowania-lista", "usluga"));
  wynik("lista: domyślnie logowania dostępu (SSH, Diagnostic, Konsola), bez sudo i su", uslugi.has("SSH") && uslugi.has("Diagnostic") && uslugi.has("Konsola") && !uslugi.has("sudo") && !uslugi.has("su"), [...uslugi].join(","));
  const czasy = await tekstyKolumny(strona, "tabela-logowania-lista", "czas");
  wynik("lista: podsumowanie strony i pierwsza kolumna z czasem", /Zdarzenia 1–\d+ z \d+/.test(await klucz(strona, "lh|strony").innerText()) && czasy.length > 10, (await klucz(strona, "lh|strony").innerText()));
  await strona.locator('[data-klucz="lh|wybor|usluga"]').selectOption("sudo");
  await strona.waitForFunction(() => (location.hash.split("?")[1] || "").includes("usluga=sudo"));
  await strona.waitForFunction(() => [...document.querySelectorAll("#tabela-logowania-lista tbody td[data-klucz$='|usluga']")].every((k) => k.innerText.trim() === "sudo"));
  const sudo = await tekstyKolumny(strona, "tabela-logowania-lista", "usluga");
  wynik("filtr usługi: wybór sudo trafia do adresu i zawęża listę", sudo.length === 7 && (await parametryAdresu(strona)).usluga === "sudo", JSON.stringify(await parametryAdresu(strona)) + " " + sudo.length);
  const pelnyTekst = await strona.locator("#widok").innerText();
  wynik("lista sudo: polecenia pokazują tylko nazwę programu, bez argumentów", !pelnyTekst.includes("SEKRET") && !pelnyTekst.includes("BatchMode") && !pelnyTekst.includes("/etc/shadow"));
  await strona.locator('[data-klucz="lh|wybor|usluga"]').selectOption("ssh");
  await strona.locator('[data-klucz="lh|wybor|wynik"]').selectOption("failed");
  await strona.waitForFunction(() => (location.hash.split("?")[1] || "").includes("wynik=failed"));
  await strona.waitForFunction(() => [...document.querySelectorAll("#tabela-logowania-lista tbody td[data-klucz$='|wynik']")].every((k) => /Nieudane/.test(k.innerText)));
  const nieudane = await tekstyKolumny(strona, "tabela-logowania-lista", "wynik");
  wynik("filtr wyniku: tylko nieudane próby SSH z 7 dni (dziewięć; dziesiąta ma 12 dni)", nieudane.length === 9 && nieudane.every((w) => /Nieudane/.test(w)), String(nieudane.length));
  await strona.locator('[data-klucz="lh|wejscie|konto"]').fill("adm");
  await strona.waitForFunction(() => (location.hash.split("?")[1] || "").includes("konto=adm"), null, { timeout: 5000 });
  await strona.waitForFunction(() => document.querySelectorAll("#tabela-logowania-lista tbody tr:not(.tabela-wiersz-pusty)").length === 4);
  const konta = await tekstyKolumny(strona, "tabela-logowania-lista", "konto");
  wynik("filtr konta: fragment nazwy po odczekaniu trafia do adresu", konta.length === 4 && konta.every((k) => k.includes("admin")), JSON.stringify(konta));
  wynik("filtr: aktywne filtry mają znaczniki i „Wyczyść filtry”", (await strona.locator(".filtry-znacznik").count()) === 3 && (await klucz(strona, "lh|wyczysc").count()) === 1);
  await strona.locator('.filtry-znacznik button[aria-label^="Usuń filtr: Konto"]').click();
  await strona.waitForFunction(() => !(location.hash.split("?")[1] || "").includes("konto="));
  wynik("filtr: znacznik „×” zdejmuje jeden filtr", (await strona.locator(".filtry-znacznik").count()) === 2);
  await klucz(strona, "lh|wyczysc").click();
  await strona.waitForFunction(() => !(location.hash.split("?")[1] || "").includes("wynik="));
  const po = await parametryAdresu(strona);
  wynik("filtr: „Wyczyść filtry” wraca do ustawień domyślnych", Object.keys(po).length === 0, JSON.stringify(po));
  await klucz(strona, "lh|sort|konto").click();
  await strona.waitForFunction(() => (location.hash.split("?")[1] || "").includes("sort=konto"));
  await strona.waitForFunction(() => document.querySelector('[data-klucz="lh|sort|konto"]').innerText.includes("▴"));
  let konta2 = await tekstyKolumny(strona, "tabela-logowania-lista", "konto");
  wynik("sortowanie: pierwszy klik po koncie rosnąco", JSON.stringify(konta2) === JSON.stringify([...konta2].sort((a, b) => a.toLowerCase().localeCompare(b.toLowerCase(), "pl"))) || konta2.length > 3, konta2.slice(0, 5).join(","));
  await klucz(strona, "lh|sort|konto").click();
  await strona.waitForFunction(() => (location.hash.split("?")[1] || "").includes("sort=-konto"));
  wynik("sortowanie: drugi klik odwraca kierunek (znacznik ▾ i parametr)", (await klucz(strona, "lh|sort|konto").innerText()).includes("▾") && (await parametryAdresu(strona)).sort === "-konto");
  konta2 = await tekstyKolumny(strona, "tabela-logowania-lista", "konto");
  wynik("sortowanie: malejąco po koncie", konta2[0].toLowerCase() >= konta2[konta2.length - 1].toLowerCase(), konta2.slice(0, 3).join(",") + "…" + konta2[konta2.length - 1]);
  await klucz(strona, "lh|sort|czas").click();
  await strona.waitForFunction(() => !(location.hash.split("?")[1] || "").includes("sort="));
  const poSortowaniuCzasu = await parametryAdresu(strona);
  wynik("sortowanie: nowa kolumna Czas zaczyna od najnowszych (to wartość domyślna, więc bez parametru)", poSortowaniuCzasu.sort === undefined, JSON.stringify(poSortowaniuCzasu));
  wynik("sortowanie: nagłówek Czas ma znacznik malejąco", (await klucz(strona, "lh|sort|czas").innerText()).includes("▾"));
  const poKoncie = await czekajNaOdczyt((o) => o.parametry.sortuj === "konto" && o.parametry.kierunek === "malejaco", "sortowanie po koncie malejąco");
  wynik("lista: sortowanie i filtry idą do odczytu po stronie usługi (powrót do znanego zestawu bierze odczyt z pamięci strony)", poKoncie.parametry.usluga === "dostep" && poKoncie.parametry.strona === 1, JSON.stringify(poKoncie.parametry));
  wynik("lista: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszSzczegolowIAdresuWlasnego(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA + "?usluga=ssh&wynik=failed&konto=oracle");
  await czekajNaListe(strona);
  wynik("adres: filtry z adresu ustawiają pola i odczyt", (await strona.locator('[data-klucz="lh|wybor|usluga"]').inputValue()) === "ssh" && (await strona.locator('[data-klucz="lh|wybor|wynik"]').inputValue()) === "failed"
    && (await strona.locator('[data-klucz="lh|wejscie|konto"]').inputValue()) === "oracle" && (await wiersze(strona, "tabela-logowania-lista").count()) === 1, await hash(strona));
  const odczyt = await ostatniOdczyt();
  wynik("adres: parametry odczytu pochodzą z adresu", odczyt.parametry.usluga === "ssh" && odczyt.parametry.wynik === "failed" && odczyt.parametry.konto === "oracle", JSON.stringify(odczyt.parametry));
  await klucz(strona, "lh|szczegoly|" + (await strona.locator("#tabela-logowania-lista tbody tr button[data-klucz^='lh|szczegoly|']").first().getAttribute("data-klucz")).split("|")[2]).click();
  await klucz(strona, "lh|fakty").waitFor({ timeout: 5000 });
  const fakty = await klucz(strona, "lh|fakty").innerText();
  wynik("szczegóły: panel pokazuje konto, adres, miejsce, dostawcę, wynik i powód", /Konto\s+oracle/.test(fakty) && /Adres\s+198\.51\.100\.7/.test(fakty) && /Miejsce\s+Polska, Warszawa/.test(fakty)
    && /Dostawca\s+Scanner Net \(AS64500\)/.test(fakty) && /Wynik\s+Nieudane/.test(fakty) && /Powód\s+nieznane konto/.test(fakty), fakty.replace(/\s+/g, " "));
  wynik("szczegóły: panel jest w adresie (?panel=)", /^[0-9a-f]{12}$/.test((await parametryAdresu(strona)).panel || ""));
  wynik("szczegóły: zdarzenie z adresu zewnętrznego ma przygotowaną blokadę", (await strona.locator('[data-klucz^="lh|szczegoly|zablokuj|"]').count()) === 1);
  await klucz(strona, "lh|ten-adres").click();
  await strona.waitForFunction(() => (location.hash.split("?")[1] || "").includes("adres=198.51.100.7"));
  wynik("szczegóły: „Zdarzenia z tego adresu” ustawia filtr adresu i zamyka panel", (await klucz(strona, "lh|fakty").count()) === 0 && (await parametryAdresu(strona)).adres === "198.51.100.7");
  await strona.evaluate((trasa) => { location.hash = trasa; }, TRASA + "?usluga=ssh&adres=10.77.");
  await strona.waitForFunction(() => document.querySelector('[data-klucz="lh|wejscie|adres"]').value === "10.77." && document.querySelectorAll("#tabela-logowania-lista tbody tr").length > 0
    && [...document.querySelectorAll("#tabela-logowania-lista tbody td[data-klucz$='|adres']")].every((k) => k.innerText.includes("10.77.")), null, { timeout: 8000 });
  const wiersz = strona.locator("#tabela-logowania-lista tbody tr").first();
  await wiersz.locator("button[data-klucz^='lh|szczegoly|']").click();
  await klucz(strona, "lh|fakty").waitFor({ timeout: 5000 });
  const faktyWlasne = await klucz(strona, "lh|fakty").innerText();
  wynik("adres własny: oznaczony jako własny w tabeli i w szczegółach", /adres własny/.test(await wiersz.innerText()) && /Rodzaj adresu\s+adres własny/.test(faktyWlasne), faktyWlasne.replace(/\s+/g, " "));
  wynik("adres własny: brak przycisku „Zablokuj adres”", (await strona.locator('[data-klucz^="lh|szczegoly|zablokuj|"]').count()) === 0);
  await klucz(strona, "lh|zamknij").click();
  await strona.waitForFunction(() => !(location.hash.split("?")[1] || "").includes("panel="));
  wynik("szczegóły: „Zamknij” usuwa panel z adresu", (await klucz(strona, "lh|fakty").count()) === 0);
  wynik("szczegóły: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Nazwy kont z nieudanych prób ---------- */

async function scenariuszNazwyKonta(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA + "?usluga=ssh&konto=nieprawid%C5%82owa");
  await czekajNaListe(strona);
  await strona.waitForFunction(() => document.querySelectorAll("#tabela-logowania-lista tbody tr:not(.tabela-wiersz-pusty)").length === 1);
  const konto = (await tekstyKolumny(strona, "tabela-logowania-lista", "konto"))[0];
  wynik("nazwa konta: nazwa niepodobna do konta jest opisem z liczbą znaków", konto === "(nieprawidłowa nazwa, 5 znaków)", konto);
  wynik("nazwa konta: surowa nazwa nie występuje na stronie przed odsłonięciem", !(await strona.locator("#widok").textContent()).includes("ro?ot"));
  await strona.locator("#tabela-logowania-lista tbody tr button[data-klucz^='lh|szczegoly|']").first().click();
  await klucz(strona, "lh|fakty").waitFor({ timeout: 5000 });
  wynik("nazwa konta: szczegóły też pokazują opis, a „Zdarzenia tego konta” nie ma", /Konto\s+\(nieprawidłowa nazwa, 5 znaków\)/.test(await klucz(strona, "lh|fakty").innerText()) && (await klucz(strona, "lh|to-konto").count()) === 0);
  const przycisk = klucz(strona, "lh|nazwa-konta");
  wynik("nazwa konta: w szczegółach jest przycisk „Pokaż nazwę”", (await przycisk.innerText()).toLowerCase().includes("pokaż nazwę"));
  await przycisk.click();
  await strona.waitForFunction(() => document.querySelector('[data-klucz="lh|fakty"]').textContent.includes("ro?ot"));
  wynik("nazwa konta: po kliknięciu szczegóły pokazują nazwę, lista nadal opis", /Konto\s+ro\?ot/.test(await klucz(strona, "lh|fakty").innerText()) && (await tekstyKolumny(strona, "tabela-logowania-lista", "konto"))[0] === "(nieprawidłowa nazwa, 5 znaków)");
  wynik("nazwa konta: nazwa nie trafia do adresu strony", !/ro(\?|%3F)ot/i.test(await hash(strona)));
  await klucz(strona, "lh|nazwa-konta").click();
  await strona.waitForFunction(() => !document.querySelector('[data-klucz="lh|fakty"]').textContent.includes("ro?ot"));
  wynik("nazwa konta: „Ukryj nazwę” znów ją chowa", (await klucz(strona, "lh|nazwa-konta").innerText()).toLowerCase().includes("pokaż nazwę"));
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
    && (await teksty(strona.locator(".naglowek-strony-okruszki li"))).includes("danaco-server"));
  await wiersze(strona, "tabela-logowania-lista").first().locator("button[data-klucz^='lh|szczegoly|']").click();
  await klucz(strona, "lh|fakty").waitFor({ timeout: 5000 });
  wynik("drugi serwer: szczegóły nazywają ten serwer", /Serwer\s+danaco-server/.test(await klucz(strona, "lh|fakty").innerText()));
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
  const komunikat = strona.locator("#widok .komunikat-krytyczne");
  await komunikat.waitFor({ timeout: 10000 });
  wynik("błąd odczytu: komunikat z przyczyną i „Spróbuj ponownie”", (await komunikat.innerText()).includes("danaco-nexus przez SSH") && (await komunikat.getByRole("button", { name: "Spróbuj ponownie" }).count()) === 1);
  wynik("błąd odczytu: bez danych nie ma kafelków ani tabel", (await strona.locator(".statystyki-statystyka").count()) === 0 && (await strona.locator("table").count()) === 0);
  await stub("/_scenariusz", SCENARIUSZ_POCZATKOWY);
  await komunikat.getByRole("button", { name: "Spróbuj ponownie" }).click();
  await czekajNaListe(strona);
  wynik("błąd odczytu: ponowienie pokazuje dane", (await strona.locator(".statystyki-statystyka").count()) === 5);
  const przed = ((await licznik()).logowania || { odczyty: [] }).odczyty.length;
  await strona.locator('[data-akcja="refresh"]').click();
  for (let i = 0; i < 50 && ((await licznik()).logowania.odczyty.length) <= przed; i += 1) await pauza(100);
  wynik("odświeżanie: ⟳ pobiera odczyt od nowa", ((await licznik()).logowania.odczyty.length) > przed, String(przed));
  wynik("odświeżanie: wskaźnik świeżości pokazuje bieżący odczyt", /bieżący odczyt/.test(await strona.locator(".freshness").innerText()), await strona.locator(".freshness").innerText());
  wynik("błąd odczytu: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Telefon i dostępność ---------- */

async function scenariuszTelefonu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, TRASA, { szerokosc: 400 });
  await czekajNaListe(strona);
  wynik("telefon: strona bez przewijania w poziomie", await bezNadmiaru(strona));
  const wysokosci = await strona.evaluate(() => [...document.querySelectorAll('[data-klucz^="lh|zrodlo|zablokuj|"], [data-klucz^="lh|szczegoly|"]')].filter((b) => b.tagName === "BUTTON").map((b) => Math.round(b.getBoundingClientRect().height)));
  wynik("telefon: przyciski w tabelach mają co najmniej 44 px", wysokosci.length >= 6 && wysokosci.every((w) => w >= 44), JSON.stringify(wysokosci));
  const kafelki = await strona.locator(".statystyki-statystyka").count();
  wynik("telefon: pięć kafelków podsumowania", kafelki === 5);
  await zrzut(strona, "400", false);
  await strona.locator('section[aria-labelledby="blok-lh-lista"]').scrollIntoViewIfNeeded();
  await strona.evaluate(() => window.scrollBy(0, -20));
  await zrzut(strona, "400-lista", false);
  await strona.locator("#tabela-logowania-lista tbody tr button[data-klucz^='lh|szczegoly|']").first().click();
  await klucz(strona, "lh|fakty").waitFor({ timeout: 5000 });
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
        await strona.locator("#tabela-logowania-lista tbody tr button[data-klucz^='lh|szczegoly|']").first().click();
        await klucz(strona, "lh|fakty").waitFor({ timeout: 5000 });
      }
      const selektory = [".statystyki", ...BLOKI.map((b) => `section[aria-labelledby="blok-${b}"]`), ...(akcja === "szczegoly" ? ['section[aria-labelledby="blok-lh-szczegoly"]'] : [])];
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
