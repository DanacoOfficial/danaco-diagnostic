// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze opróżniania kosza, starszych sesji i dziennika kopii oraz wstrzymania pakietów i historii instalacji w prawdziwej przeglądarce
// na serwerze próbnym API. Odczyty kopii i historii apt pochodzą z pliku kopie-aktualizacje.json zapisanego przez test z prawdziwego kodu.
// Każdy scenariusz otwiera własną kartę, a serwer próbny jest zerowany przed każdym.
// Uruchomienie: node trash-backups-updates.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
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
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const SERWER = "#/serwer/danaco-nexus/";
const dane = JSON.parse(fs.readFileSync(path.join(katalog, "kopie-aktualizacje.json"), "utf8"));
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
const stanBazowy = () => JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8"));
async function zrzut(strona, nazwa) {
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "kosz-kopie-aktualizacje-" + nazwa + ".png"), fullPage: true });
}

function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}
async function naruszeniaAxe(strona, opis) {
  const axe = zrodloAxe();
  if (!axe) return { pominieto: true, naruszenia: [] };
  await strona.mouse.move(4, 300);
  await pauza(400);
  await strona.evaluate(axe);
  const naruszenia = await strona.evaluate(async (znaczniki) => (await window.axe.run({ include: ["#widok"] }, { runOnly: { type: "tag", values: znaczniki } }))
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")), ZNACZNIKI_AXE);
  wynik(opis + ": bez naruszeń dostępności axe-core", naruszenia.length === 0, naruszenia.join("; "));
  return { pominieto: false, naruszenia };
}
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);

async function otworz(przegladarka, trasa, szerokosc = 1366) {
  const kontekst = await przegladarka.newContext({
    viewport: { width: szerokosc, height: szerokosc < 600 ? 800 : 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light",
    ...(szerokosc < 600 ? { hasTouch: true, isMobile: true } : {}),
  });
  await kontekst.addInitScript(() => { try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ } });
  const strona = await kontekst.newPage();
  const bledy = [];
  strona.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text()); });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  await strona.goto(plik("zywa.html", trasa));
  await strona.mouse.move(4, 300);
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 });
  return { kontekst, strona, bledy };
}
async function przygotuj(scenariusz, stan) {
  await stub("/_scenariusz", Object.assign({ przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", dziennik: null, kosz: null, kopie_odczyt: null, historia_apt: null }, scenariusz || {}));
  await stub("/_stan", stan || stanBazowy());
}
async function czekajNaTekst(strona, wzor, ms = 8000) {
  await strona.waitForFunction((w) => new RegExp(w).test(document.querySelector("#widok").innerText.replace(/\s+/g, " ")), wzor.source, { timeout: ms });
}
const tekstWidoku = async (strona) => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");

/* ---------- Kosz: opróżnianie jednym działaniem ---------- */

const trasaKosza = SERWER + "kosz";
async function otworzKosz(przegladarka, szerokosc) {
  const otwarte = await otworz(przegladarka, trasaKosza, szerokosc);
  await otwarte.strona.locator('[data-table="kosz"]').waitFor({ timeout: 8000 });
  return otwarte;
}
// Kosz na klockach: „Opróżnij kosz” w nagłówku sekcji, jedno okno `confirm` (`#okno-potwierdzenia`), tabela `data-table="kosz"`.
const przyciskStartuOproznienia = (strona) => strona.locator('[data-akcja="trash-empty"]');
const oknoPotwierdzenia = (strona) => strona.locator("#okno-potwierdzenia");
const przyciskOproznienia = (strona) => oknoPotwierdzenia(strona).locator('[data-akcja="confirm"]');
const wierszeKosza = (strona) => strona.locator('[data-table="kosz"] tr[data-row]');
const oknoOtwarte = (strona) => oknoPotwierdzenia(strona).evaluate((el) => el.open);
async function anulujOproznienie(strona) {
  await oknoPotwierdzenia(strona).locator('[data-akcja="confirm-cancel"]').click();
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 5000 });
}

// Odsłania wszystkie pobrane wpisy kosza wspólnym „Pokaż kolejne” filtra listy (tabela pokazuje po 30).
async function koszRozwinListe(strona) {
  const dalej = strona.locator('[data-filter-list="kosz"] [data-akcja="list-more"]');
  for (let i = 0; i < 20 && (await dalej.count()) > 0; i += 1) {
    await dalej.first().click();
    await strona.waitForTimeout(50);
  }
}

async function scenariuszOproznieniaKosza(przegladarka) {
  await przygotuj();
  const { kontekst, strona, bledy } = await otworzKosz(przegladarka);
  const wiersze = wierszeKosza(strona);
  wynik("kosz: przycisk opróżnienia jest, a okno potwierdzenia jeszcze nie", (await przyciskStartuOproznienia(strona).count()) === 1 && !(await oknoOtwarte(strona)));
  await strona.locator('input[data-akcja="list-search"]').fill("raport");
  wynik("kosz: filtr zawęża listę do jednego wpisu", (await wiersze.count()) === 1);
  await przyciskStartuOproznienia(strona).click();
  await przyciskOproznienia(strona).waitFor({ timeout: 8000 });
  const okno = oknoPotwierdzenia(strona);
  const tekst = (await okno.innerText()).replace(/\s+/g, " ");
  wynik("kosz: okno mówi o całym koszu, także ukrytym przez filtr, i o braku cofnięcia", /4 wpisy/.test(tekst) && /ukryte przez filtry/.test(tekst) && /Tego nie da się cofnąć/.test(tekst) && /Ryzyko/.test(tekst), tekst);
  wynik("kosz: okno nie ma pola do wpisywania, a przycisk potwierdzenia jest od razu aktywny", (await okno.locator("input, textarea").count()) === 0 && (await przyciskOproznienia(strona).getAttribute("aria-disabled")) === null && !/wpisz/i.test(tekst));
  wynik("kosz: samo otwarcie okna niczego nie wysyła", (await licznik()).oproznienia === undefined);
  await zrzut(strona, "kosz-panel");
  const naruszenia = await naruszeniaAxe(strona, "kosz: okno opróżnienia");
  await przyciskOproznienia(strona).click();
  await czekajNaTekst(strona, /Usunięto z kosza na stałe: 4\./);
  await czekajNaTekst(strona, /Kosz jest pusty\./);
  const wyslane = (await licznik()).oproznienia;
  wynik("kosz: jedno żądanie tylko z serwerem, bez wpisanego słowa, wynik dla całego kosza", wyslane.length === 1 && wyslane[0].serwer === "danaco-nexus" && Object.keys(wyslane[0]).join() === "serwer", JSON.stringify(wyslane));
  wynik("kosz: po opróżnieniu okna już nie ma, a lista jest pusta", !(await oknoOtwarte(strona)) && (await przyciskStartuOproznienia(strona).count()) === 0 && (await wiersze.count()) === 0);
  wynik("kosz: brak błędów skryptu", bledy.length === 0 && naruszenia.naruszenia.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* Odświeżenie listy kosza po zmianie scenariusza serwera próbnego: nowa karta (kosz pobiera listę przy wejściu na obszar). */
async function przeladujKosz(kontekst, przegladarka) {
  await kontekst.close();
  return otworzKosz(przegladarka);
}

/* Kosz porcjami (usługa z `limit`/`offset`/`before`, 250 wpisów): pierwsza porcja 100, „Pokaż więcej” dociąga kolejne z tym samym `before`, na końcu listy przycisku nie ma. */
async function scenariuszPorcjiKosza(przegladarka) {
  await przygotuj({ kosz: "porcje" });
  const { kontekst, strona, bledy } = await otworzKosz(przegladarka);
  const wiersze = wierszeKosza(strona);
  const przycisk = strona.locator('[data-akcja="trash-more"]');
  const opis = () => strona.locator('[data-kosz="count-note"]').innerText().then((t) => t.replace(/\s+/g, " "));
  await wiersze.first().waitFor({ timeout: 8000 });
  // Z pobranej porcji tabela pokazuje 30 wpisów, a wspólne „Pokaż kolejne” (`list-more`) odsłania resztę porcji.
  wynik("kosz porcje: pierwsza porcja to 100 wpisów („100 najnowszych z 250”), z których tabela pokazuje 30", (await wiersze.count()) === 30 && /100 najnowszych z 250/.test(await opis()), String(await wiersze.count()));
  await koszRozwinListe(strona);
  wynik("kosz porcje: „Pokaż kolejne” odsłania całą pobraną porcję (100 wierszy)", (await wiersze.count()) === 100, String(await wiersze.count()));
  await przycisk.click();
  await strona.waitForFunction(() => /200 najnowszych z 250/.test(document.querySelector('[data-kosz="count-note"]')?.textContent || ""), null, { timeout: 8000 });
  await koszRozwinListe(strona);
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="kosz"] tr[data-row]').length === 200, null, { timeout: 8000 });
  wynik("kosz porcje: druga porcja dopisuje wpisy bez powtórzeń („200 najnowszych z 250”)", /200 najnowszych z 250/.test(await opis()) && (await przycisk.count()) === 1);
  await przycisk.click();
  await strona.waitForFunction(() => document.querySelectorAll('[data-akcja="trash-more"]').length === 0, null, { timeout: 8000 });
  await koszRozwinListe(strona);
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="kosz"] tr[data-row]').length === 250, null, { timeout: 8000 });
  wynik("kosz porcje: trzecia porcja kończy listę (250 wierszy), przycisku „Pokaż więcej” już nie ma", (await przycisk.count()) === 0 && (await wiersze.count()) === 250);
  const zadania = (await licznik()).porcjeKosza || [];
  const ostatnie = zadania.slice(-3);
  wynik("kosz porcje: żądania mają limit 100 i offset 0, 100, 200, a kolejne odsyłają to samo `before`", ostatnie.length === 3 && ostatnie.every((z) => z.limit === 100) && ostatnie.map((z) => z.offset || 0).join() === "0,100,200" && !ostatnie[0].before && !!ostatnie[1].before && ostatnie[1].before === ostatnie[2].before, JSON.stringify(ostatnie));
  wynik("kosz porcje: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* Układ tabeli Kosza przy szerokościach pośrednich (wartości techniczne `technical: true` obcinane, kolumna „Skąd” znika na węższym kontenerze): tabela mieści się w kontenerze, strona nie przewija się w poziomie. */
async function scenariuszUkladuKosza(przegladarka) {
  await przygotuj({ kosz: "porcje" });
  for (const szerokosc of [720, 820, 1000, 1240, 1366, 1600]) {
    const { kontekst, strona, bledy } = await otworzKosz(przegladarka, szerokosc);
    await wierszeKosza(strona).first().waitFor({ timeout: 8000 });
    const miary = await strona.evaluate(() => {
      const tabela = document.querySelector('[data-table="kosz"] table');
      const kontener = document.querySelector('[data-table="kosz"]');
      return { tabela: Math.ceil(tabela.getBoundingClientRect().right), kontener: Math.floor(kontener.getBoundingClientRect().right), strona: document.documentElement.scrollWidth, okno: window.innerWidth };
    });
    wynik("kosz układ " + szerokosc + " px: tabela w kontenerze, bez przewijania w poziomie", miary.tabela <= miary.kontener + 1 && miary.strona <= miary.okno + 1, JSON.stringify(miary));
    wynik("kosz układ " + szerokosc + " px: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
}

async function scenariuszAnulowaniaIOdmowyOproznienia(przegladarka) {
  await przygotuj();
  let { kontekst, strona, bledy } = await otworzKosz(przegladarka);
  let wiersze = wierszeKosza(strona);
  await przyciskStartuOproznienia(strona).click();
  await przyciskOproznienia(strona).waitFor({ timeout: 8000 });
  await anulujOproznienie(strona);
  wynik("kosz: anulowanie zamyka okno bez żądania i zostawia wpisy", !(await oknoOtwarte(strona)) && (await licznik()).oproznienia === undefined && (await wiersze.count()) === 4);
  await przyciskStartuOproznienia(strona).click();
  await przyciskOproznienia(strona).waitFor({ timeout: 8000 });
  wynik("kosz: ponowne otwarcie okna pokazuje ostrzeżenie, a nie wysyła niczego", /Tego nie da się cofnąć/.test(await oknoPotwierdzenia(strona).innerText()) && (await licznik()).oproznienia === undefined);
  await anulujOproznienie(strona);

  await stub("/_scenariusz", { kosz: "oproznij-odmowa" });
  ({ kontekst, strona, bledy } = await przeladujKosz(kontekst, przegladarka));
  wiersze = wierszeKosza(strona);
  await przyciskStartuOproznienia(strona).click();
  await przyciskOproznienia(strona).click();
  await oknoPotwierdzenia(strona).locator('[data-confirm="error"]').waitFor({ timeout: 8000 });
  wynik("kosz: odmowa serwera zostaje w oknie z jego komunikatem, a kosz zostaje", /Serwer odmówił opróżnienia kosza — nic nie zostało usunięte/.test(await oknoPotwierdzenia(strona).innerText()) && (await wiersze.count()) === 4 && (await oknoOtwarte(strona)));
  await anulujOproznienie(strona);
  wynik("kosz: po odmowie na stronie jest komunikat o błędzie, bez „Usunięto”", /Serwer odmówił opróżnienia kosza/.test(await tekstWidoku(strona)) && !/Usunięto z kosza na stałe/.test(await tekstWidoku(strona)));

  await stub("/_scenariusz", { kosz: "oproznij-czesciowo" });
  ({ kontekst, strona, bledy } = await przeladujKosz(kontekst, przegladarka));
  wiersze = wierszeKosza(strona);
  await przyciskStartuOproznienia(strona).click();
  await przyciskOproznienia(strona).click();
  await czekajNaTekst(strona, /Usunięto z kosza na stałe: 3\./);
  const czesciowy = await tekstWidoku(strona);
  wynik("kosz: częściowy wynik mówi, ile usunięto i co się nie udało", /Nie udało się usunąć Caddyfile z kosza\./.test(czesciowy) && (await strona.locator(".field-blad").count()) === 1, czesciowy.slice(0, 400));
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="kosz"] tr[data-row]').length === 1, null, { timeout: 8000 });
  wynik("kosz: nieusunięty wpis zostaje na liście", (await wiersze.count()) === 1);

  await stub("/_scenariusz", { kosz: "oproznij-obcieto" });
  ({ kontekst, strona, bledy } = await przeladujKosz(kontekst, przegladarka));
  wiersze = wierszeKosza(strona);
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="kosz"] tr[data-row]').length === 4, null, { timeout: 8000 });
  await przyciskStartuOproznienia(strona).click();
  await przyciskOproznienia(strona).click();
  await czekajNaTekst(strona, /W koszu zostały jeszcze wpisy\. Opróżnij kosz jeszcze raz\./);
  await strona.waitForFunction(() => document.querySelectorAll('[data-table="kosz"] tr[data-row]').length === 1, null, { timeout: 8000 });
  wynik("kosz: przy przekroczonym limicie strona prosi o ponowne opróżnienie, a w koszu zostaje reszta", (await wiersze.count()) === 1);
  wynik("kosz: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOproznieniaKoszaWTelefonie(przegladarka) {
  await przygotuj();
  const { kontekst, strona, bledy } = await otworzKosz(przegladarka, 400);
  await przyciskStartuOproznienia(strona).click();
  await przyciskOproznienia(strona).waitFor({ timeout: 8000 });
  const pole = await oknoPotwierdzenia(strona).boundingBox();
  const przycisk = await przyciskOproznienia(strona).boundingBox();
  wynik("kosz w telefonie: okno mieści się w szerokości ekranu bez przewijania w poziomie", pole.x >= 0 && pole.x + pole.width <= 401 && (await bezNadmiaru(strona)));
  wynik("kosz w telefonie: przycisk potwierdzenia ma wysokość do dotyku", przycisk.height >= 32, String(przycisk.height));
  await zrzut(strona, "kosz-telefon");
  await naruszeniaAxe(strona, "kosz w telefonie: okno opróżnienia");
  wynik("kosz w telefonie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Kopie: starsze sesje i dziennik sesji, tylko odczyt ---------- */

const trasaKopii = SERWER + "kopie";
function stanZKopiami() {
  const stan = stanBazowy();
  const kopie = stan.serwery["danaco-nexus"].kopie;
  kopie.sesje = dane.sesje.slice(0, 10).map((s, i) => (i === 0 ? Object.assign({}, s, { blad: "Snapshot overflow" }) : s));
  return stan;
}
// Kopie na klockach: sesje w `data-table="kopie"`, dziennik wybranej sesji w panelu `?panel=` (`data-detail-panel="kopie"`).
const blokSesji = (strona) => strona.locator('[data-section="sesje-kopii"]');
const wierszeSesji = (strona) => strona.locator('[data-table="kopie"] tr[data-row]');
const blokDziennika = (strona) => strona.locator('[data-detail-panel="kopie"]');
const przyciskStarszych = (strona) => strona.locator('[data-akcja="backups-older"]');
const otworzDziennik = async (strona, wiersz) => { await dtKlikAkcje(wiersz.locator('[data-akcja="table-action"]')); };

async function scenariuszStarszychKopii(przegladarka) {
  await przygotuj({}, stanZKopiami());
  const { kontekst, strona, bledy } = await otworz(przegladarka, trasaKopii);
  await wierszeSesji(strona).first().waitFor({ timeout: 8000 });
  wynik("kopie: pierwsze dziesięć sesji ze stanu, z działaniem „Szczegóły” z dziennikiem", (await wierszeSesji(strona).count()) === 10 && (await strona.locator('[data-table="kopie"] [data-akcja="table-action"]').count()) === 10);
  wynik("kopie: przy obrazie maszyny (Veeam) nie ma przycisku uruchamiającego kopię, a strona mówi, że uruchamia go harmonogram agenta", (await blokSesji(strona).getByRole("button", { name: /Uruchom kopię|Uruchom teraz|Wykonaj kopię/ }).count()) === 0
    && /Obraz maszyny uruchamia harmonogram agenta Veeam/.test(await tekstWidoku(strona)));

  await stub("/_ustaw", { kopie_odczyt: "blad" });
  await przyciskStarszych(strona).click();
  await czekajNaTekst(strona, /Brak połączenia SSH z serwerem danaco-nexus\./);
  wynik("kopie: błąd pobrania starszych kopii ma komunikat i ponowienie, a lista zostaje", (await wierszeSesji(strona).count()) === 10 && (await blokSesji(strona).getByRole("button", { name: "Spróbuj ponownie" }).count()) >= 1);
  await stub("/_ustaw", { kopie_odczyt: null });
  await blokSesji(strona).getByRole("button", { name: "Spróbuj ponownie" }).first().click();
  await czekajNaTekst(strona, /Pokazano 35 z 60 kopii\./);
  wynik("kopie: ponowienie dopisuje następną stronę", (await wierszeSesji(strona).count()) === 35);
  await przyciskStarszych(strona).click();
  await czekajNaTekst(strona, /Pokazano 60 z 60 kopii\./);
  const odczyty = (await licznik()).odczytyUtrzymania.filter((x) => x.odczyt === "kopie-sesje" && !(x.parametry.przesuniecie === 10 && x.parametry.ilosc === 25 && false));
  wynik("kopie: kolejne strony po 25 od końca już pokazanych", odczyty.at(-2).parametry.przesuniecie === 10 && odczyty.at(-1).parametry.przesuniecie === 35 && odczyty.at(-1).parametry.ilosc === 25, JSON.stringify(odczyty.map((x) => x.parametry)));
  wynik("kopie: wszystkie 60 sesji bez powtórzeń i bez przycisku „Pokaż starsze kopie”", (await wierszeSesji(strona).count()) === 60 && (await przyciskStarszych(strona).count()) === 0);
  const daty = await wierszeSesji(strona).locator("td.data-table-main").allInnerTexts();
  wynik("kopie: sesje są nadal od najnowszej", new Set(daty).size === 60, daty.slice(0, 3).join(" | "));

  const nieudana = wierszeSesji(strona).first();
  await otworzDziennik(strona, nieudana);
  await blokDziennika(strona).locator("pre").waitFor({ timeout: 8000 });
  let dziennik = await blokDziennika(strona).locator("pre").innerText();
  wynik("kopie: dziennik nieudanej kopii zaczyna od błędów i ostrzeżeń", /\[błąd\] Snapshot overflow/.test(dziennik) && /\[ostrzeżenie\] Slow disk response/.test(dziennik) && !/\[informacja\]/.test(dziennik), dziennik.slice(0, 300));
  wynik("kopie: pole „Tylko błędy i ostrzeżenia” jest zaznaczone dla nieudanej kopii", await blokDziennika(strona).getByLabel("Tylko błędy i ostrzeżenia").isChecked());
  const idNieudanej = dane.numery.nieudana;
  const odczytDziennika = (await licznik()).odczytyUtrzymania.filter((x) => x.odczyt === "kopie-sesja-dziennik").at(-1);
  wynik("kopie: żądanie dziennika niesie identyfikator sesji i filtr", odczytDziennika.parametry.id.replace(/[{}]/g, "") === idNieudanej && odczytDziennika.parametry.tylko_problemy === true, JSON.stringify(odczytDziennika.parametry));
  await blokDziennika(strona).getByLabel("Tylko błędy i ostrzeżenia").uncheck();
  await czekajNaTekst(strona, /Pokazano ostatnie 300 z 424 wierszy\./);
  dziennik = await blokDziennika(strona).locator("pre").innerText();
  wynik("kopie: po odznaczeniu filtra jest cały dziennik, obcięty do ostatnich wierszy", /\[informacja\]/.test(dziennik) && /\[błąd\] Snapshot overflow/.test(dziennik) && dziennik.split("\n").length === dane.dzienniki[idNieudanej].wszystko.wiersze.length);
  wynik("kopie: panel jest w adresie (?panel=) i ma przycisk „Zamknij”", (await strona.evaluate(() => location.hash)).includes("panel=") && (await blokDziennika(strona).locator('[data-akcja="panel-close"]').count()) === 1);
  await zrzut(strona, "kopie-dziennik");
  const naruszenia = await naruszeniaAxe(strona, "kopie: dziennik sesji");
  await blokDziennika(strona).locator('[data-akcja="panel-close"]').click();
  wynik("kopie: zamknięcie ukrywa panel dziennika", (await blokDziennika(strona).count()) === 0);

  await otworzDziennik(strona, wierszeSesji(strona).nth(1));
  await blokDziennika(strona).locator("pre").waitFor({ timeout: 8000 });
  dziennik = await blokDziennika(strona).locator("pre").innerText();
  wynik("kopie: udana kopia pokazuje cały dziennik od razu", /\[informacja\] Backup finished/.test(dziennik) && !(await blokDziennika(strona).getByLabel("Tylko błędy i ostrzeżenia").isChecked()));
  await otworzDziennik(strona, wierszeSesji(strona).nth(3));
  await czekajNaTekst(strona, /Skipped locked file/);
  wynik("kopie: kopia z ostrzeżeniem otwiera dziennik z ostrzeżeniami", /\[ostrzeżenie\] Skipped locked file/.test(await blokDziennika(strona).locator("pre").innerText()));

  await stub("/_ustaw", { kopie_odczyt: "blad" });
  await otworzDziennik(strona, wierszeSesji(strona).nth(2));
  await blokDziennika(strona).locator('[data-akcja="retry"]').waitFor({ timeout: 8000 });
  wynik("kopie: błąd dziennika pokazuje komunikat usługi", /Brak połączenia SSH z serwerem danaco-nexus\./.test(await blokDziennika(strona).innerText()));
  await stub("/_ustaw", { kopie_odczyt: null });
  await blokDziennika(strona).locator('[data-akcja="retry"]').click();
  await blokDziennika(strona).locator("pre").waitFor({ timeout: 8000 });
  wynik("kopie: błąd dziennika ma ponowienie, które go wczytuje", /\[informacja\] Backup/.test(await blokDziennika(strona).locator("pre").innerText()));
  wynik("kopie: żadne żądanie nie uruchamia ani nie zmienia kopii (tylko odczyty)", (await licznik()).odczytyUtrzymania.every((x) => ["kopie-sesje", "kopie-sesja-dziennik"].includes(x.odczyt)) && (await licznik()).przygotuj === 0);
  wynik("kopie: brak błędów skryptu", bledy.length === 0 && naruszenia.naruszenia.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKopiiWTelefonie(przegladarka) {
  await przygotuj({}, stanZKopiami());
  const { kontekst, strona, bledy } = await otworz(przegladarka, trasaKopii, 400);
  await wierszeSesji(strona).first().waitFor({ timeout: 8000 });
  await przyciskStarszych(strona).click();
  await czekajNaTekst(strona, /Pokazano 35 z 60 kopii\./);
  await otworzDziennik(strona, wierszeSesji(strona).first());
  await blokDziennika(strona).locator("pre").waitFor({ timeout: 8000 });
  wynik("kopie w telefonie: tabela, przycisk i dziennik bez przewijania strony w poziomie", await bezNadmiaru(strona));
  const dziennik = await blokDziennika(strona).locator("pre").boundingBox();
  wynik("kopie w telefonie: dziennik mieści się w szerokości ekranu", dziennik.x >= 0 && dziennik.x + dziennik.width <= 401, JSON.stringify(dziennik));
  await zrzut(strona, "kopie-telefon");
  await naruszeniaAxe(strona, "kopie w telefonie: lista i dziennik");
  wynik("kopie w telefonie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Aktualizacje: wstrzymanie pakietów i historia instalacji ---------- */

const trasaAktualizacji = SERWER + "aktualizacje";
function stanZWstrzymaniem(zmiana) {
  const stan = stanBazowy();
  const a = stan.serwery["danaco-nexus"].aktualizacje;
  a.wstrzymane_recznie = ["nginx", "zfs-dkms"];
  a.wstrzymane_odczytane = true;
  a.liczby.wstrzymane = 2;
  a.pakiety.push({ nazwa: "zfs-dkms", obecna: null, nowa: null, archiwum: null, bezpieczenstwa: false, nowy: false, wstrzymany: true, powod_wstrzymania: "reczne", reczne: true });
  if (zmiana) zmiana(a);
  return stan;
}
const wierszPakietu = (strona, nazwa) => strona.locator(`[data-table="aktualizacje-danaco-nexus"] tbody tr[data-row="${nazwa}"]`);
const blokWstrzymanych = (strona) => strona.locator('[data-section="wstrzymane-pakiety"]');
const blokHistorii = (strona) => strona.locator('[data-section="historia-apt"]');
const przyciskWstrzymaniaPakietu = async (strona, nazwa) => { const w = wierszPakietu(strona, nazwa); await w.locator('[data-akcja="more"]').click(); return w.locator('[role="menuitem"][data-akcja="upd-hold"]'); };
const oknoAkcji = (strona) => strona.locator("#okno-akcji");
async function potwierdzWOknie(strona) {
  const okno = oknoAkcji(strona);
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const opis = (await okno.innerText()).replace(/\s+/g, " ");
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  await okno.locator("#okno-zamknij-koncowe").click();
  return opis;
}

async function scenariuszWstrzymaniaPakietow(przegladarka) {
  await przygotuj({}, stanZWstrzymaniem());
  const { kontekst, strona, bledy } = await otworz(przegladarka, trasaAktualizacji);
  await strona.locator('[data-table="aktualizacje-danaco-nexus"]').waitFor({ timeout: 8000 });
  const tabela = (await strona.locator('[data-table="aktualizacje-danaco-nexus"]').innerText()).replace(/\s+/g, " ");
  wynik("wstrzymanie: pakiet wstrzymany ręcznie ma osobną plakietkę, a nie „Wstrzymana” od Ubuntu", /zfs-dkms.*Wstrzymana ręcznie/.test(tabela) && /openssh-server.*Wstrzymana(?! ręcznie)/.test(tabela), tabela.slice(-300));
  const etykietaMenu = async (nazwa) => (await wierszPakietu(strona, nazwa).locator('[role="menuitem"][data-akcja="upd-hold"]').allTextContents()).map((t) => t.trim());
  wynik("wstrzymanie: pozycja „Wstrzymaj” w menu zwykłych pakietów, „Zdejmij wstrzymanie” przy ręcznie wstrzymanym, brak przy nowych",
    JSON.stringify(await etykietaMenu("librsvg2-2")) === JSON.stringify(["Wstrzymaj"]) && JSON.stringify(await etykietaMenu("zfs-dkms")) === JSON.stringify(["Zdejmij wstrzymanie"])
    && (await wierszPakietu(strona, "linux-headers-7.0.0-38").locator('[data-akcja="more"]').count()) === 0);
  const blok = blokWstrzymanych(strona);
  const listaWstrzymanych = (await blok.locator("li").allTextContents()).map((x) => x.replace(/\s+/g, " "));
  wynik("wstrzymanie: blok pakietów wstrzymanych ręcznie wymienia je wszystkie z przyciskiem zdjęcia", listaWstrzymanych.length === 2 && listaWstrzymanych.every((x) => /Zdejmij wstrzymanie/.test(x)) && /nginx/.test(listaWstrzymanych[0]), listaWstrzymanych.join(" | "));

  await (await przyciskWstrzymaniaPakietu(strona, "librsvg2-2")).click();
  const opisOkna = await potwierdzWOknie(strona);
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("wstrzymanie: okno potwierdzenia, a do usługi trafia akcja i nazwa pakietu", przygotowanie.akcja === "wstrzymaj-pakiet" && przygotowanie.cel.pakiet === "librsvg2-2" && przygotowanie.serwer === "danaco-nexus" && (await licznik()).wykonaj === 1 && /Ryzyko/i.test(opisOkna), JSON.stringify(przygotowanie));

  await blok.locator("li", { hasText: "nginx" }).getByRole("button", { name: /^Zdejmij wstrzymanie pakietu nginx/ }).click();
  await potwierdzWOknie(strona);
  const zdjecie = (await licznik()).ostatniePrzygotowanie;
  wynik("wstrzymanie: zdjęcie wstrzymania wysyła właściwą akcję i pakiet", zdjecie.akcja === "zdejmij-wstrzymanie-pakietu" && zdjecie.cel.pakiet === "nginx" && (await licznik()).wykonaj === 2, JSON.stringify(zdjecie));

  const przyciskNowego = blok.locator("button", { hasText: /^Wstrzymaj pakiet$/ });
  const pole = blok.getByLabel("Wstrzymaj kolejny pakiet");
  wynik("wstrzymanie: formularz nowego pakietu jest zablokowany z powodem, gdy pole jest puste", (await przyciskNowego.getAttribute("aria-disabled")) === "true");
  await pole.fill("Zły Pakiet;");
  await przyciskNowego.click({ force: true });
  await pauza(200);
  wynik("wstrzymanie: niepoprawna nazwa nie otwiera okna", !(await oknoAkcji(strona).evaluate((d) => d.open)) && (await licznik()).przygotuj === 2);
  await pole.fill("nginx");
  await przyciskNowego.click({ force: true });
  await pauza(200);
  wynik("wstrzymanie: pakiet już wstrzymany nie otwiera okna", !(await oknoAkcji(strona).evaluate((d) => d.open)) && (await licznik()).przygotuj === 2);
  await pole.fill("postgresql-18");
  await przyciskNowego.click();
  await potwierdzWOknie(strona);
  wynik("wstrzymanie: dowolny zainstalowany pakiet można wstrzymać z formularza", (await licznik()).ostatniePrzygotowanie.cel.pakiet === "postgresql-18" && (await licznik()).przygotuj === 3);
  await zrzut(strona, "aktualizacje-wstrzymanie");
  const naruszenia = await naruszeniaAxe(strona, "wstrzymanie: aktualizacje");
  wynik("wstrzymanie: brak błędów skryptu", bledy.length === 0 && naruszenia.naruszenia.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszBlokadyWstrzymania(przegladarka) {
  const zadanie = { stan: "trwa", rodzaj: "wszystkie", start: new Date(Date.now() - 90000).toISOString().replace(/\.\d+Z$/, "Z"), koniec: null, przyczyna: null, wiersze: ["Pobieranie: libsoup-3.0-0"] };
  await przygotuj({}, stanZWstrzymaniem((a) => { a.zadanie = zadanie; }));
  const { kontekst, strona, bledy } = await otworz(przegladarka, trasaAktualizacji);
  await strona.locator('[data-table="aktualizacje-danaco-nexus"]').waitFor({ timeout: 8000 });
  const przyciski = [await przyciskWstrzymaniaPakietu(strona, "librsvg2-2"), blokWstrzymanych(strona).getByRole("button", { name: /^Zdejmij wstrzymanie pakietu nginx/ })];
  for (const przycisk of przyciski) await przycisk.click({ force: true });
  await pauza(300);
  wynik("wstrzymanie: w trakcie instalacji przyciski są zablokowane z powodem i nie otwierają okna", (await przyciski[0].getAttribute("aria-disabled")) === "true" && (await licznik()).przygotuj === 0
    && /Trwa instalacja aktualizacji/.test(await strona.locator("#powiadomienia").innerText()));
  await stub("/_stan", stanZWstrzymaniem((a) => { a.apt = { zajety: true, proces: "apt" }; }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => document.querySelector('[data-section="wstrzymane-pakiety"]') !== null, null, { timeout: 8000 });
  await pauza(300);
  await przyciski[1].click({ force: true });
  await pauza(300);
  wynik("wstrzymanie: zajęty apt blokuje zdejmowanie wstrzymania", /Trwa inna instalacja, spróbuj za kilka minut\./.test(await strona.locator("#powiadomienia").innerText()) && (await licznik()).przygotuj === 0);
  await stub("/_scenariusz", { przygotuj: "cel-niedozwolony" });
  await stub("/_stan", stanZWstrzymaniem());
  await strona.click("#przycisk-odswiez");
  await pauza(500);
  await (await przyciskWstrzymaniaPakietu(strona, "librsvg2-2")).click();
  await oknoAkcji(strona).locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("wstrzymanie: odmowa usługi jest pokazana w oknie z jej komunikatem", /Komunikat usługi dla kodu cel-niedozwolony/.test(await oknoAkcji(strona).innerText()));
  await oknoAkcji(strona).locator("#okno-zamknij-koncowe").click();
  wynik("wstrzymanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszHistoriiInstalacji(przegladarka) {
  await przygotuj({}, stanZWstrzymaniem());
  const { kontekst, strona, bledy } = await otworz(przegladarka, trasaAktualizacji);
  await strona.locator('[data-table="aktualizacje-danaco-nexus"]').waitFor({ timeout: 8000 });
  const blok = blokHistorii(strona);
  const wiersze = blok.locator("tbody tr[data-row]");
  wynik("historia: na początku tylko przycisk, bez pobierania", (await blok.getByRole("button", { name: "Pokaż historię instalacji" }).count()) === 1 && ((await licznik()).odczytyUtrzymania || []).length === 0);
  await blok.getByRole("button", { name: "Pokaż historię instalacji" }).click();
  await czekajNaTekst(strona, /Pokazano 25 z 70 wpisów\./);
  const pierwszy = (await wiersze.first().innerText()).replace(/\s+/g, " ");
  wynik("historia: pierwsza strona ma 25 wpisów od najnowszego z kto, co i wynikiem", (await wiersze.count()) === 25 && /Automatyczna aktualizacja/.test(pierwszy) && /Zaktualizowano 2 pakiety: libcares0, openssl/.test(pierwszy) && /Wykonano/.test(pierwszy), pierwszy);
  const tekstTabeli = (await blok.locator("table").innerText()).replace(/\s+/g, " ");
  wynik("historia: konto bez numeru, polecenie i zmiany po polsku", /admin/.test(tekstTabeli) && !/\(1001\)/.test(tekstTabeli) && /Zainstalowano 1 pakiet: jq/.test(tekstTabeli) && /Usunięto 1 pakiet: mkvtoolnix/.test(tekstTabeli) && /Usunięto razem z ustawieniami 1 pakiet: sl/.test(tekstTabeli), tekstTabeli.slice(0, 500));
  wynik("historia: żaden identyfikator rodzaju działania nie trafia na stronę", !/ponowna-instalacja|usuniecie-z-ustawieniami|obnizenie-wersji|undefined|NaN|\[object/.test(await tekstWidoku(strona)));
  await blok.getByRole("button", { name: "Pokaż starsze wpisy" }).click();
  await czekajNaTekst(strona, /Pokazano 50 z 70 wpisów\./);
  await blok.getByRole("button", { name: "Pokaż starsze wpisy" }).click();
  await czekajNaTekst(strona, /Pokazano 70 z 70 wpisów\./);
  const strony = (await licznik()).odczytyUtrzymania.filter((x) => x.odczyt === "aktualizacje-historia").map((x) => x.parametry.przesuniecie);
  wynik("historia: trzy strony po 25 wpisów, potem brak przycisku „Pokaż starsze wpisy”", JSON.stringify(strony) === "[0,25,50]" && (await wiersze.count()) === 70 && (await blok.getByRole("button", { name: "Pokaż starsze wpisy" }).count()) === 0, JSON.stringify(strony));
  wynik("historia: wpis z błędem dpkg ma plakietkę błędu", (await blok.locator("tbody tr[data-row]", { hasText: "Błąd" }).count()) >= 1);

  await blok.getByLabel("Szukaj pakietu").fill("MKV");
  await blok.getByRole("button", { name: "Szukaj", exact: true }).click();
  await czekajNaTekst(strona, /Pokazano \d+ z \d+ wpisów z tym pakietem\./);
  const poFiltrze = await wiersze.allInnerTexts();
  wynik("historia: szukanie pakietu zawęża listę i mówi, że to wpisy z tym pakietem", poFiltrze.length > 0 && poFiltrze.every((t) => /mkvtoolnix/.test(t)), String(poFiltrze.length));
  await blok.getByLabel("Szukaj pakietu").fill("nie-ma-takiego");
  await blok.getByRole("button", { name: "Szukaj", exact: true }).click();
  await czekajNaTekst(strona, /Żaden wpis historii nie dotyczy pakietu o tej nazwie\./);
  await blok.getByRole("button", { name: "Wyczyść szukanie" }).click();
  await czekajNaTekst(strona, /Pokazano 25 z 70 wpisów\./);
  wynik("historia: wyczyszczenie szukania wraca do pełnej historii od początku", (await wiersze.count()) === 25);
  await zrzut(strona, "aktualizacje-historia");
  const naruszenia = await naruszeniaAxe(strona, "historia: aktualizacje");
  wynik("historia: brak błędów skryptu", bledy.length === 0 && naruszenia.naruszenia.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszStanowHistorii(przegladarka) {
  await przygotuj({ historia_apt: "blad" }, stanZWstrzymaniem());
  let otwarte = await otworz(przegladarka, trasaAktualizacji);
  let blok = blokHistorii(otwarte.strona);
  await otwarte.strona.locator('[data-table="aktualizacje-danaco-nexus"]').waitFor({ timeout: 8000 });
  await blok.getByRole("button", { name: "Pokaż historię instalacji" }).click();
  await czekajNaTekst(otwarte.strona, /Brak połączenia SSH z serwerem danaco-nexus\./);
  wynik("historia: błąd odczytu ma komunikat i ponowienie", (await blok.getByRole("button", { name: "Spróbuj ponownie" }).count()) === 1);
  await stub("/_ustaw", { historia_apt: "pusta" });
  await blok.getByRole("button", { name: "Spróbuj ponownie" }).click();
  await czekajNaTekst(otwarte.strona, /Dziennik apt nie ma jeszcze żadnych wpisów\./);
  wynik("historia: pusty dziennik pokazuje stan pusty", (await blok.locator("tbody tr[data-row]").count()) === 0);
  wynik("historia: brak błędów skryptu", otwarte.bledy.length === 0, JSON.stringify(otwarte.bledy));
  await otwarte.kontekst.close();

  await przygotuj({}, stanZWstrzymaniem((a) => { a.wstrzymane_recznie = []; }));
  otwarte = await otworz(przegladarka, trasaAktualizacji);
  await otwarte.strona.locator('[data-table="aktualizacje-danaco-nexus"]').waitFor({ timeout: 8000 });
  await otwarte.strona.locator('[data-section="wstrzymane-pakiety"] [data-akcja="section-toggle"]').first().click();
  await pauza(200);
  wynik("wstrzymanie: brak pakietów wstrzymanych ręcznie to stan pusty z formularzem", /Żaden pakiet nie jest wstrzymany ręcznie\./.test(await tekstWidoku(otwarte.strona)) && (await blokWstrzymanych(otwarte.strona).getByLabel("Wstrzymaj kolejny pakiet").count()) === 1);
  await otwarte.kontekst.close();

  await przygotuj({}, stanZWstrzymaniem((a) => { a.wstrzymane_odczytane = false; a.wstrzymane_recznie = []; }));
  otwarte = await otworz(przegladarka, trasaAktualizacji);
  await otwarte.strona.locator('[data-table="aktualizacje-danaco-nexus"]').waitFor({ timeout: 8000 });
  const tekst = await tekstWidoku(otwarte.strona);
  wynik("wstrzymanie: nieodczytana lista ostrzega i nie mówi, że nic nie jest wstrzymane", /Nie udało się odczytać listy pakietów wstrzymanych ręcznie/.test(tekst) && !/Żaden pakiet nie jest wstrzymany ręcznie/.test(tekst));
  await otwarte.kontekst.close();

  await przygotuj({}, stanZWstrzymaniem((a) => { delete a.wstrzymane_recznie; delete a.wstrzymane_odczytane; }));
  otwarte = await otworz(przegladarka, trasaAktualizacji);
  await otwarte.strona.locator('[data-table="aktualizacje-danaco-nexus"]').waitFor({ timeout: 8000 });
  wynik("wstrzymanie: stan starszej wersji bez listy nie pokazuje bloku i nie psuje strony", (await blokWstrzymanych(otwarte.strona).count()) === 0 && otwarte.bledy.length === 0, JSON.stringify(otwarte.bledy));
  await otwarte.kontekst.close();
}

async function scenariuszAktualizacjiWTelefonie(przegladarka) {
  await przygotuj({}, stanZWstrzymaniem());
  const { kontekst, strona, bledy } = await otworz(przegladarka, trasaAktualizacji, 400);
  await strona.locator('[data-table="aktualizacje-danaco-nexus"]').waitFor({ timeout: 8000 });
  const blok = blokHistorii(strona);
  await blok.getByRole("button", { name: "Pokaż historię instalacji" }).click();
  await czekajNaTekst(strona, /Pokazano 25 z 70 wpisów\./);
  wynik("aktualizacje w telefonie: pakiety, wstrzymane ręcznie i historia bez przewijania strony w poziomie", await bezNadmiaru(strona));
  const wstrzymane = await blokWstrzymanych(strona).getByRole("button", { name: /^Zdejmij wstrzymanie pakietu nginx/ }).boundingBox();
  wynik("aktualizacje w telefonie: przycisk zdjęcia wstrzymania ma wysokość do dotyku", wstrzymane.height >= 32, String(wstrzymane.height));
  await zrzut(strona, "aktualizacje-telefon");
  await naruszeniaAxe(strona, "aktualizacje w telefonie: wstrzymanie i historia");
  wynik("aktualizacje w telefonie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function czekajNaSerwerProbny() {
  for (let i = 0; i < 100; i++) {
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
      scenariuszOproznieniaKosza, scenariuszPorcjiKosza, scenariuszUkladuKosza, scenariuszAnulowaniaIOdmowyOproznienia, scenariuszOproznieniaKoszaWTelefonie, scenariuszStarszychKopii, scenariuszKopiiWTelefonie,
      scenariuszWstrzymaniaPakietow, scenariuszBlokadyWstrzymania, scenariuszHistoriiInstalacji, scenariuszStanowHistorii, scenariuszAktualizacjiWTelefonie,
    };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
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
