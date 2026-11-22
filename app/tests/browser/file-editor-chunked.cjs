// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Edytor plików w trybie porcjowym w prawdziwej przeglądarce na serwerze próbnym API (pliki w pamięci: tekst 50 MB, chroniony tekst 6 MB, plik binarny 3 MB):
// otwarcie pliku 50 MB bez wczytywania całości, przewijanie (Początek, Poprzedni, Następny, Koniec), przejście do wiersza i do przesunięcia, szukanie z zaznaczeniem trafienia,
// zmiana w oknie zachowana jako łata po przejściu dalej, zapis z oknem potwierdzenia (różnice, suma, hasło dla pliku chronionego), wysyłanie dużej treści porcjami do 8 MiB,
// konflikt przy zmianie pliku przez inną kartę, ponowne otwarcie (zmiana widoczna), plik binarny tylko do odczytu, 400 i 1366 px, axe-core. Selektory po atrybutach data-*.
// Uruchomienie: node file-editor-chunked.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const SERWER = "danaco-nexus";
const HASLO = "haslo-testowe-1234";
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const OKNO = "#okno-potwierdzenia";
const DUZY = "/srv/duze/duzy.log";
const CHRONIONY = "/etc/duzy-chroniony.log";
const BINARNY = "/srv/duze/duzy.bin";
const LINIA = "zażółć gęślą jaźń";
const BAJTY_LINII = Buffer.byteLength("wiersz 00000001 " + LINIA + "\n", "utf8");
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const duzyLicznik = async () => (await licznik()).edytorDuzy || { open: 0, read: 0, search: 0, line: 0, begin: 0, chunk: 0, prepare: 0, save: 0, cancel: 0, porcje: [], zapisy: [] };
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
async function zrzut(strona, nazwa) {
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "file-editor-chunked-" + nazwa + ".png"), fullPage: false });
}
function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}

async function otworz(przegladarka, trasa, opcje = {}) {
  const szerokosc = opcje.szerokosc || 1366;
  const kontekst = opcje.kontekst || await przegladarka.newContext({
    viewport: { width: szerokosc, height: szerokosc < 600 ? 800 : 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light", acceptDownloads: true,
    ...(szerokosc < 600 ? { hasTouch: true, isMobile: true } : {}),
  });
  await kontekst.addInitScript(() => { try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ } });
  const strona = await kontekst.newPage();
  const bledy = [];
  strona.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text()); });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  await strona.goto(plik("zywa.html", trasa || "#/"));
  await strona.mouse.move(4, 300);
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 });
  return { kontekst, strona, bledy };
}
async function wczytajOdNowa(strona, trasa) {
  await strona.goto("about:blank");
  await strona.goto(plik("zywa.html", trasa));
  await strona.mouse.move(4, 300);
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
}
async function doczekaj(warunek, ms = 10000) {
  const koniec = Date.now() + ms;
  let spelniony = await warunek();
  while (!spelniony && Date.now() < koniec) {
    await pauza(100);
    spelniony = await warunek();
  }
  return spelniony;
}
const edycja = (sciezka) => "#/serwer/" + SERWER + "/edycja/" + encodeURIComponent(sciezka);
const przejdz = (strona, hash) => strona.evaluate((h) => { location.hash = h; }, hash);
const pole = (strona) => strona.locator('[data-chunked="textarea"]');
const przycisk = (strona, akcja) => strona.locator('[data-chunked="' + akcja + '"]');
const przyciskZapisu = (strona) => strona.locator('[data-akcja="save-file"]');
const zakres = async (strona) => (await strona.locator('[data-chunked="range"]').innerText()).replace(/\s+/g, " ").trim();
const wartosc = (strona) => pole(strona).inputValue();
const widokTekst = (strona) => strona.locator("#widok").innerText();
const numerPierwszegoWiersza = async (strona) => Number(/^wiersz (\d{8})/.exec(await wartosc(strona))[1]);
// Zakres okna z napisu „Bajty 0 – 524 288 z 52 428 800 (1%)”.
const bajtyZakresu = (opis) => { const m = /Bajty ([\d ]+) – ([\d ]+) z ([\d ]+)/.exec(opis.replace(/ /g, " ")); return m ? { od: Number(m[1].replace(/ /g, "")), do: Number(m[2].replace(/ /g, "")), razem: Number(m[3].replace(/ /g, "")) } : null; };
const czekajNaOkno = async (strona, ms = 10000) => { await pole(strona).waitFor({ timeout: ms }); await strona.locator('[data-chunked="progress"], [data-chunked="state"]').waitFor({ state: "detached", timeout: ms }).catch(() => {}); };
async function czekajNaZmianeZakresu(strona, przed, ms = 10000) {
  return doczekaj(async () => (await zakres(strona).catch(() => przed)) !== przed, ms);
}
const czekajNaOknoZapisu = (strona) => strona.locator(OKNO + "[open]").waitFor({ timeout: 30000 });
const trescOkna = async (strona) => (await strona.locator(OKNO).innerText()).replace(/\s+/g, " ");
async function potwierdz(strona, haslo) {
  await czekajNaOknoZapisu(strona);
  if (haslo !== null && (await strona.locator(OKNO + " [data-confirm=password-input]").count())) await strona.locator(OKNO + " [data-confirm=password-input]").fill(haslo || HASLO);
  await strona.locator(OKNO + ' [data-akcja="confirm"]').click();
  await strona.locator(OKNO + ":not([open])").waitFor({ state: "attached", timeout: 30000 });
}
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
async function naruszeniaAxe(strona, axe, zakresSelektora) {
  await strona.mouse.move(4, 300);
  await pauza(300);
  await strona.evaluate(axe);
  return strona.evaluate(async ([znaczniki, selektor]) => (await window.axe.run({ include: [selektor] }, { runOnly: { type: "tag", values: znaczniki } }))
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")), [ZNACZNIKI_AXE, zakresSelektora]);
}
async function otworzDuzy(przegladarka, sciezka, opcje) {
  const o = await otworz(przegladarka, edycja(sciezka), opcje);
  await pole(o.strona).waitFor({ timeout: 40000 });
  await o.strona.locator('[data-chunked="state"]').waitFor({ state: "detached", timeout: 10000 }).catch(() => {});
  return o;
}
async function przejdzDoWiersza(strona, numer) {
  await strona.locator('[data-chunked="line-input"]').fill(String(numer));
  await przycisk(strona, "chunked-goto-line").click();
  return doczekaj(async () => { const w = await wartosc(strona).catch(() => ""); const m = /^wiersz (\d{8})/.exec(w); return !!m && Number(m[1]) === numer; }, 15000);
}

/* ---------- Otwarcie pliku 50 MB, przewijanie, przejście do wiersza i przesunięcia ---------- */
async function scenariuszPrzegladania(przegladarka) {
  const { kontekst, strona, bledy } = await otworzDuzy(przegladarka, DUZY);
  const tekst = await widokTekst(strona);
  const r0 = bajtyZakresu(await zakres(strona));
  const pierwszy = await wartosc(strona);
  wynik("porcje: plik 50 MB otwiera się w trybie porcjowym z plakietką i rozmiarem", /Tryb porcjowy/.test(tekst) && r0 && r0.razem > 50 * 1000 * 1000 && r0.od === 0, tekst.slice(0, 200));
  wynik("porcje: przeglądarka trzyma tylko jedno okno (do 1 MiB), a nie cały plik", Buffer.byteLength(pierwszy, "utf8") <= 1024 * 1024 && Buffer.byteLength(pierwszy, "utf8") === r0.do - r0.od, String(pierwszy.length));
  wynik("porcje: okno zaczyna się od początku pliku i kończy na końcu wiersza", pierwszy.startsWith("wiersz 00000001 " + LINIA + "\n") && pierwszy.endsWith("\n"));
  const l1 = await duzyLicznik();
  wynik("porcje: otwarcie to jedno zapytanie o stan i jeden odczyt fragmentu (bez pełnego odczytu pliku)", l1.open === 1 && l1.read === 1, JSON.stringify({ open: l1.open, read: l1.read }));
  wynik("porcje: numery wierszy w marginesie zaczynają się od 1", /^1\n2\n3/.test(await strona.locator('[data-chunked="gutter"]').innerText()));
  wynik("porcje: „Początek” i „Poprzedni” są wyłączone na początku", (await przycisk(strona, "chunked-first").isDisabled()) && (await przycisk(strona, "chunked-prev").isDisabled()) && !(await przycisk(strona, "chunked-next").isDisabled()));
  await zrzut(strona, "otwarcie-1366");

  const opisPrzed = await zakres(strona);
  await przycisk(strona, "chunked-next").click();
  await czekajNaZmianeZakresu(strona, opisPrzed);
  const r1 = bajtyZakresu(await zakres(strona));
  const drugi = await wartosc(strona);
  const liczbaWierszyPierwszego = pierwszy.split("\n").length - 1;
  wynik("przewijanie: „Następny” zaczyna od końca poprzedniego okna (bajty przylegają)", r1.od === r0.do, JSON.stringify([r0, r1]));
  wynik("przewijanie: pierwsze okno kończy się numerem wiersza, od którego zaczyna się drugie", Number(/^wiersz (\d{8})/.exec(drugi)[1]) === liczbaWierszyPierwszego + 1, drugi.slice(0, 20));
  wynik("przewijanie: margines numeruje wiersze ciągle (od wiersza następnego okna)", (await strona.locator('[data-chunked="gutter"]').innerText()).startsWith(String(liczbaWierszyPierwszego + 1) + "\n"));
  wynik("przewijanie: opis zakresu podaje numer wiersza początku okna", new RegExp("od wiersza " + String(liczbaWierszyPierwszego + 1).replace(/\B(?=(\d{3})+(?!\d))/g, "\\s")).test((await zakres(strona)).replace(/ /g, " ")), await zakres(strona));
  const opisDrugi = await zakres(strona);
  await przycisk(strona, "chunked-prev").click();
  await czekajNaZmianeZakresu(strona, opisDrugi);
  wynik("przewijanie: „Poprzedni” wraca do pierwszego okna z tą samą treścią", (await wartosc(strona)) === pierwszy);
  const opisPierwszego = await zakres(strona);
  await przycisk(strona, "chunked-last").click();
  // W trakcie odczytu wszystkie przyciski są wyłączone, więc samo „Następny wyłączony” nie znaczy jeszcze, że okno się zmieniło.
  await czekajNaZmianeZakresu(strona, opisPierwszego);
  await doczekaj(async () => (await przycisk(strona, "chunked-next").isDisabled()), 10000);
  const rK = bajtyZakresu(await zakres(strona));
  const ostatni = await wartosc(strona);
  wynik("przewijanie: „Koniec” pokazuje ostatnie okno do końca pliku i wyłącza „Następny”", rK.do === rK.razem && ostatni.endsWith("\n") && /wiersz \d{8} /.test(ostatni.trim().split("\n").pop()), JSON.stringify(rK) + " " + JSON.stringify(await strona.locator("#widok [data-chunked=message]").allInnerTexts()));
  await przycisk(strona, "chunked-first").click();
  await doczekaj(async () => (await numerPierwszegoWiersza(strona).catch(() => 0)) === 1, 10000);
  wynik("przewijanie: „Początek” wraca na początek pliku", (await wartosc(strona)) === pierwszy);

  wynik("wiersz: przejście do wiersza 500000 pokazuje okno zaczynające się tym wierszem", await przejdzDoWiersza(strona, 500000));
  wynik("wiersz: przesunięcie okna odpowiada położeniu wiersza w pliku", bajtyZakresu(await zakres(strona)).od === 499999 * BAJTY_LINII, await zakres(strona));
  await strona.locator('[data-chunked="line-input"]').fill("99999999");
  await przycisk(strona, "chunked-goto-line").click();
  await strona.locator('[data-chunked="message"]').waitFor({ timeout: 10000 });
  wynik("wiersz: numer poza plikiem daje komunikat z liczbą wierszy", /Plik ma tylko [\d\s ]+ wierszy/.test(await strona.locator('[data-chunked="message"]').innerText()));
  await strona.locator('[data-chunked="offset-input"]').fill("10M");
  const przed10m = await zakres(strona);
  await przycisk(strona, "chunked-goto-offset").click();
  await czekajNaZmianeZakresu(strona, przed10m);
  const r10 = bajtyZakresu(await zakres(strona));
  wynik("przesunięcie: „10M” otwiera okno w pobliżu 10 MiB, zaczynając od początku wiersza", r10.od <= 10 * 1024 * 1024 && 10 * 1024 * 1024 - r10.od < BAJTY_LINII && r10.od % BAJTY_LINII === 0, JSON.stringify(r10));
  await strona.locator('[data-chunked="offset-input"]').fill("abc");
  await przycisk(strona, "chunked-goto-offset").click();
  await strona.locator('[data-chunked="message"]').waitFor({ timeout: 5000 });
  wynik("przesunięcie: zła wartość daje komunikat po polsku", /Przesunięcie to liczba bajtów/.test(await strona.locator('[data-chunked="message"]').innerText()));
  wynik("porcje: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Szukanie ---------- */
async function scenariuszSzukania(przegladarka) {
  const { kontekst, strona, bledy } = await otworzDuzy(przegladarka, DUZY);
  await strona.locator('[data-chunked="search-input"]').fill("wiersz 0012345");
  await przycisk(strona, "chunked-search-next").click();
  await doczekaj(async () => (await numerPierwszegoWiersza(strona).catch(() => 0)) > 100000, 15000);
  const zaznaczenie = () => pole(strona).evaluate((el) => ({ tekst: el.value.slice(el.selectionStart, el.selectionEnd), wiersz: el.value.slice(0, el.selectionStart).split("\n").length }));
  const z1 = await zaznaczenie();
  const wiersz1 = (await numerPierwszegoWiersza(strona)) + z1.wiersz - 1;
  wynik("szukanie: „Dalej” otwiera okno z trafieniem i zaznacza je w polu tekstowym", z1.tekst === "wiersz 0012345" && wiersz1 === 123450, JSON.stringify({ z1, wiersz1 }));
  await przycisk(strona, "chunked-search-next").click();
  await doczekaj(async () => { const z = await zaznaczenie(); return z.tekst === "wiersz 0012345" && ((await numerPierwszegoWiersza(strona)) + z.wiersz - 1) === 123451; }, 10000);
  const z2 = await zaznaczenie();
  wynik("szukanie: kolejne „Dalej” przechodzi do następnego trafienia", (await numerPierwszegoWiersza(strona)) + z2.wiersz - 1 === 123451, JSON.stringify(z2));
  await przycisk(strona, "chunked-search-prev").click();
  await doczekaj(async () => { const z = await zaznaczenie(); return z.tekst === "wiersz 0012345" && ((await numerPierwszegoWiersza(strona)) + z.wiersz - 1) === 123450; }, 10000);
  const z3 = await zaznaczenie();
  wynik("szukanie: „Wstecz” wraca do poprzedniego trafienia", (await numerPierwszegoWiersza(strona)) + z3.wiersz - 1 === 123450, JSON.stringify(z3));
  await strona.locator('[data-chunked="search-input"]').fill("WIERSZ 00500001");
  await przycisk(strona, "chunked-search-next").click();
  await doczekaj(async () => (await zaznaczenie().catch(() => ({ tekst: "" }))).tekst.toLowerCase() === "wiersz 00500001", 15000);
  wynik("szukanie: domyślnie bez rozróżniania wielkości liter", (await zaznaczenie()).tekst.toLowerCase() === "wiersz 00500001");
  await strona.locator('[data-chunked="search-case"]').check();
  await strona.locator('[data-chunked="search-input"]').fill("WIERSZ 00500009");
  await przycisk(strona, "chunked-search-next").click();
  await strona.locator('[data-chunked="message"]').waitFor({ timeout: 10000 });
  wynik("szukanie: z rozróżnianiem wielkości liter brak trafienia daje komunikat", /Nie znaleziono tekstu/.test(await strona.locator('[data-chunked="message"]').innerText()));
  await strona.locator('[data-chunked="search-input"]').fill("");
  await przycisk(strona, "chunked-search-next").click();
  wynik("szukanie: puste pole daje podpowiedź", /Wpisz tekst do znalezienia/.test(await strona.locator('[data-chunked="message"]').innerText()));
  wynik("szukanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Zmiana, zapis z oknem potwierdzenia, ponowne otwarcie ---------- */
async function scenariuszZapisu(przegladarka) {
  const { kontekst, strona, bledy } = await otworzDuzy(przegladarka, DUZY);
  wynik("zapis: przy odczytanym fragmencie jest akcja „Zapisz”, ale nie ma niezapisanych zmian", /zapisz/i.test(await przyciskZapisu(strona).innerText()) && (await strona.locator("[data-files-editor=unsaved]").count()) === 0);
  wynik("zapis: przejście do wiersza 123451", await przejdzDoWiersza(strona, 123451));
  const nowy = "ZMIENIONY WIERSZ żółć € 😀";
  await pole(strona).evaluate((el, tekst) => { el.focus(); el.setSelectionRange(0, el.value.indexOf("\n")); document.execCommand("insertText", false, tekst); }, nowy);
  await doczekaj(async () => (await strona.locator("[data-files-editor=unsaved]").count()) === 1, 4000);
  wynik("zapis: zmiana w oknie pokazuje „niezapisane zmiany”", (await strona.locator("[data-files-editor=unsaved]").count()) === 1);
  await przycisk(strona, "chunked-next").click();
  await doczekaj(async () => (await strona.locator("[data-files-editor=unsaved]").innerText().catch(() => "")).includes("1 fragm."), 10000);
  wynik("zapis: po przejściu dalej zmiana zostaje jako łata (1 fragment)", /1 fragm\./.test(await strona.locator("[data-files-editor=unsaved]").innerText()));
  const dalej = await zakres(strona);
  await przycisk(strona, "chunked-prev").click();
  await czekajNaZmianeZakresu(strona, dalej);
  wynik("zapis: powrót do zmienionego okna pokazuje zmianę, a nie wiersz z pliku", (await wartosc(strona)).startsWith(nowy + "\n"), (await wartosc(strona)).slice(0, 60));
  await przyciskZapisu(strona).click();
  await czekajNaOknoZapisu(strona);
  const okno = await trescOkna(strona);
  const l = await duzyLicznik();
  wynik("zapis: okno potwierdzenia ma tytuł, rozmiar, sumę, kopię w koszu i ryzyko niskie", /Zapisać zmiany w pliku duzy\.log\?/.test(okno) && /Suma po zapisie/.test(okno) && /trafi do kosza/.test(okno) && /Ryzyko niskie/i.test(okno), okno.slice(0, 400));
  wynik("zapis: okno pokazuje różnice zmienionego fragmentu (usunięty i dodany wiersz)", (await strona.locator(OKNO + ' [data-chunked="diff"] [data-roznice=added]').count()) >= 1 && (await strona.locator(OKNO + ' [data-chunked="diff"] [data-roznice=removed]').count()) >= 1 && /ZMIENIONY WIERSZ/.test(okno));
  wynik("zapis: przed potwierdzeniem zmiany są na serwerze usługi (sesja, porcje, podgląd), ale plik nie jest zapisany", l.begin === 1 && l.chunk >= 1 && l.prepare === 1 && l.save === 0, JSON.stringify({ begin: l.begin, chunk: l.chunk, prepare: l.prepare, save: l.save }));
  wynik("zapis: pliku niechronionego nie pytamy o hasło", (await strona.locator(OKNO + " [data-confirm=password-input]").count()) === 0);
  await zrzut(strona, "zapis-1366");
  await strona.locator(OKNO + ' [data-akcja="confirm-cancel"]').click();
  await strona.locator(OKNO + ":not([open])").waitFor({ state: "attached", timeout: 4000 });
  const po = await duzyLicznik();
  wynik("zapis: anulowanie okna zwalnia sesję zapisu i zostawia zmiany w edytorze", po.cancel === 1 && po.save === 0 && (await strona.locator("[data-files-editor=unsaved]").count()) === 1);
  await przyciskZapisu(strona).click();
  await potwierdz(strona);
  await strona.locator('[data-chunked="message"] .okno-sukces').waitFor({ timeout: 30000 });
  const sukces = await strona.locator('[data-chunked="message"]').innerText();
  wynik("zapis: po potwierdzeniu komunikat mówi o zgodnej sumie SHA-256 i kopii w koszu", /Zapisano\. Suma SHA-256 po zapisie zgodna/.test(sukces) && /poprzednia-/.test(sukces), sukces.replace(/\s+/g, " "));
  const l2 = await duzyLicznik();
  wynik("zapis: serwer dostał jeden zapis z jedną łatą", l2.save === 1 && l2.zapisy[0].lata === 1, JSON.stringify(l2.zapisy));
  wynik("zapis: po zapisie nie ma niezapisanych zmian, a okno pokazuje zapisaną treść", (await strona.locator("[data-files-editor=unsaved]").count()) === 0 && (await wartosc(strona)).startsWith(nowy + "\n"));
  await zrzut(strona, "po-zapisie-1366");

  // Ponowne otwarcie: nowa strona wczytuje plik od nowa, zmiana jest widoczna po przejściu do wiersza.
  await wczytajOdNowa(strona, edycja(DUZY));
  await pole(strona).waitFor({ timeout: 40000 });
  wynik("ponowne otwarcie: początek pliku jest bez zmian", (await wartosc(strona)).startsWith("wiersz 00000001 "));
  await strona.locator('[data-chunked="line-input"]').fill("123451");
  await przycisk(strona, "chunked-goto-line").click();
  await doczekaj(async () => (await wartosc(strona)).startsWith(nowy), 15000);
  wynik("ponowne otwarcie: zmieniony wiersz 123451 jest widoczny po zapisie", (await wartosc(strona)).startsWith(nowy + "\nwiersz 00123452 "), (await wartosc(strona)).slice(0, 80));
  wynik("zapis: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Duża nowa treść wysyłana porcjami do 8 MiB ---------- */
async function scenariuszPorcji(przegladarka) {
  const { kontekst, strona, bledy } = await otworzDuzy(przegladarka, DUZY);
  const tekst = "abcdefghij zażółć gęślą 😀\n".repeat(370000);
  const bajtyTekstu = Buffer.byteLength(tekst, "utf8");
  await pole(strona).evaluate((el, t) => { el.value = t; el.dispatchEvent(new Event("input", { bubbles: true })); }, tekst);
  await przyciskZapisu(strona).click();
  await czekajNaOknoZapisu(strona);
  const l = await duzyLicznik();
  const maks = Math.max(...l.porcje);
  wynik("porcje 8 MiB: nowa treść ponad 8 MiB idzie wieloma porcjami, żadna nie przekracza 8 MiB", bajtyTekstu > 8 * 1024 * 1024 && l.chunk >= 2 && maks <= 8 * 1024 * 1024 && l.porcje.reduce((a, b) => a + b, 0) === bajtyTekstu, JSON.stringify({ bajtyTekstu, porcje: l.porcje }));
  const okno = await trescOkna(strona);
  wynik("porcje 8 MiB: okno zapisu mówi, że zmiana jest za duża na podgląd różnic, a zapis obejmie całość", /za duża na podgląd różnic/.test(okno), okno.slice(0, 300));
  await potwierdz(strona);
  await strona.locator('[data-chunked="message"] .okno-sukces').waitFor({ timeout: 30000 });
  const l2 = await duzyLicznik();
  wynik("porcje 8 MiB: zapis się powiódł, a rozmiar pliku na serwerze to nowy rozmiar", l2.save === 1 && /Zapisano/.test(await strona.locator('[data-chunked="message"]').innerText()) && l2.zapisy[0].rozmiar > 40 * 1000 * 1000, JSON.stringify(l2.zapisy));
  wynik("porcje 8 MiB: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Plik chroniony hasłem ---------- */
async function scenariuszHasla(przegladarka) {
  const { kontekst, strona, bledy } = await otworzDuzy(przegladarka, CHRONIONY);
  wynik("hasło: plik chroniony ma plakietkę „Chroniony hasłem”", (await strona.locator("[data-files-editor=badge-protected]").count()) === 1);
  await pole(strona).evaluate((el) => { el.focus(); el.setSelectionRange(0, 0); document.execCommand("insertText", false, "# dopisek chroniony\n"); });
  await przyciskZapisu(strona).click();
  await czekajNaOknoZapisu(strona);
  wynik("hasło: okno zapisu pliku chronionego ma pole hasła i ryzyko wysokie", (await strona.locator(OKNO + " [data-confirm=password-input]").count()) === 1 && /Ryzyko wysokie/i.test(await trescOkna(strona)));
  await strona.locator(OKNO + " [data-confirm=password-input]").fill("zle-haslo");
  await strona.locator(OKNO + ' [data-akcja="confirm"]').click();
  await strona.locator(OKNO + " [data-confirm=error]").waitFor({ timeout: 8000 });
  wynik("hasło: złe hasło zostawia okno otwarte z błędem, a plik nie jest zapisany", (await strona.locator(OKNO + "[open]").count()) === 1 && (((await duzyLicznik()).zapisy || []).length === 0), await strona.locator(OKNO + " [data-confirm=error]").innerText());
  await strona.locator(OKNO + " [data-confirm=password-input]").fill(HASLO);
  await strona.locator(OKNO + ' [data-akcja="confirm"]').click();
  await strona.locator(OKNO + ":not([open])").waitFor({ state: "attached", timeout: 30000 });
  await strona.locator('[data-chunked="message"] .okno-sukces').waitFor({ timeout: 30000 });
  const l = await duzyLicznik();
  wynik("hasło: z poprawnym hasłem zapis przechodzi i serwer dostaje hasło w tym żądaniu", l.zapisy.length === 1 && l.zapisy[0].haslo_podane === true, JSON.stringify(l.zapisy));
  wynik("hasło: po zapisie okno pokazuje dopisaną treść", (await wartosc(strona)).startsWith("# dopisek chroniony\nwiersz 00000001"));
  wynik("hasło: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Konflikt: plik zmieniony przez inną kartę ---------- */
async function scenariuszKonfliktu(przegladarka) {
  const a = await otworzDuzy(przegladarka, DUZY);
  const b = await otworzDuzy(przegladarka, DUZY);
  await pole(a.strona).evaluate((el) => { el.focus(); el.setSelectionRange(0, 0); document.execCommand("insertText", false, "pierwszy "); });
  await pole(b.strona).evaluate((el) => { el.focus(); el.setSelectionRange(0, 0); document.execCommand("insertText", false, "drugi "); });
  await przyciskZapisu(a.strona).click();
  await potwierdz(a.strona);
  await a.strona.locator('[data-chunked="message"] .okno-sukces').waitFor({ timeout: 30000 });
  await przyciskZapisu(b.strona).click();
  await b.strona.locator('[data-chunked="message"] .pole-blad').waitFor({ timeout: 30000 });
  const komunikat = await b.strona.locator('[data-chunked="message"]').innerText();
  wynik("konflikt: zapis na pliku zmienionym przez inną kartę jest wstrzymany z czytelnym komunikatem", /zmienił się na serwerze/.test(komunikat) && (await duzyLicznik()).save === 1, komunikat.replace(/\s+/g, " "));
  wynik("konflikt: strona proponuje wczytanie nowej wersji i zostawia zmiany w edytorze", (await b.strona.locator('[data-chunked="chunked-reload"]').count()) === 1 && (await b.strona.locator("[data-files-editor=unsaved]").count()) === 1);
  await b.strona.locator('[data-chunked="chunked-reload"]').click();
  await b.strona.locator(OKNO + "[open]").waitFor({ timeout: 8000 });
  wynik("konflikt: „Wczytaj ponownie” z niezapisanymi zmianami pyta o odrzucenie", /Wczytać plik ponownie\?/.test(await trescOkna(b.strona)));
  await b.strona.locator(OKNO + ' [data-akcja="confirm"]').click();
  await doczekaj(async () => (await wartosc(b.strona).catch(() => "")).startsWith("pierwszy "), 15000);
  wynik("konflikt: po wczytaniu ponownie widać wersję zapisaną przez pierwszą kartę", (await wartosc(b.strona)).startsWith("pierwszy wiersz 00000001"), (await wartosc(b.strona)).slice(0, 40));
  wynik("konflikt: brak błędów skryptu", a.bledy.length === 0 && b.bledy.length === 0, JSON.stringify([...a.bledy, ...b.bledy]));
  await a.kontekst.close();
  await b.kontekst.close();
}

/* ---------- Plik binarny: tylko podgląd ---------- */
async function scenariuszBinarnego(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, edycja(BINARNY));
  await strona.locator('[data-chunked="hex"]').waitFor({ timeout: 40000 });
  const tekst = await widokTekst(strona);
  const hex = await strona.locator('[data-chunked="hex"]').innerText();
  wynik("binarny: plik z bajtami zerowymi pokazuje zapis szesnastkowy zamiast pola tekstowego", /^00000000  00 01 02 03/.test(hex) && (await strona.locator('[data-chunked="textarea"]').count()) === 0, hex.slice(0, 60));
  wynik("binarny: jasny opis po polsku i plakietka „Tylko do odczytu”", /nie jest tekstem/.test(tekst) && /tylko do odczytu/i.test(tekst) && (await strona.locator("[data-files-editor=badge-readonly]").count()) === 1);
  wynik("binarny: nie ma akcji „Zapisz”", (await przyciskZapisu(strona).count()) === 0);
  const przed = await zakres(strona);
  const przedZakres = bajtyZakresu(przed);
  await przycisk(strona, "chunked-next").click();
  await czekajNaZmianeZakresu(strona, przed);
  wynik("binarny: „Następny” przesuwa podgląd o kolejny fragment do 16 KiB, przylegający do poprzedniego", bajtyZakresu(await zakres(strona)).od === przedZakres.do && new RegExp("^" + przedZakres.do.toString(16).padStart(8, "0") + "  ").test(await strona.locator('[data-chunked="hex"]').innerText()), await zakres(strona));
  wynik("binarny: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Telefon i dostępność ---------- */
async function scenariuszTelefonuIDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  for (const szerokosc of [1366, 400]) {
    const { kontekst, strona, bledy } = await otworzDuzy(przegladarka, DUZY, { szerokosc });
    wynik(`porcje ${szerokosc} px: bez przewijania strony w poziomie`, await bezNadmiaru(strona));
    wynik(`porcje ${szerokosc} px: przyciski i pola paska mają co najmniej 24 px wysokości`, await strona.locator('[data-chunked="toolbar"] button, [data-chunked="toolbar"] input:not([type=checkbox])').evaluateAll((b) => b.filter((x) => x.offsetParent).every((x) => x.getBoundingClientRect().height >= 24)));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe, "#widok");
      wynik(`porcje ${szerokosc} px: dostępność widoku`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await zrzut(strona, "widok-" + szerokosc);
    await pole(strona).evaluate((el) => { el.focus(); el.setSelectionRange(0, 0); document.execCommand("insertText", false, "x"); });
    await strona.keyboard.press("Control+s");
    await czekajNaOknoZapisu(strona);
    wynik(`okno zapisu ${szerokosc} px: mieści się w szerokości i wysokości ekranu`, await strona.locator(OKNO).evaluate((o) => { const r = o.getBoundingClientRect(); return r.left >= -1 && r.right <= window.innerWidth + 1 && r.top >= -1 && r.bottom <= window.innerHeight + 1; }));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe, OKNO);
      wynik(`okno zapisu ${szerokosc} px: dostępność`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await zrzut(strona, "okno-zapisu-" + szerokosc);
    await strona.locator(OKNO + ' [data-akcja="confirm-cancel"]').click();
    wynik(`porcje ${szerokosc} px: brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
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
    const wszystkie = { scenariuszPrzegladania, scenariuszSzukania, scenariuszZapisu, scenariuszPorcji, scenariuszHasla, scenariuszKonfliktu, scenariuszBinarnego, scenariuszTelefonuIDostepnosci };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", dziennik: null, edytor: null, edytor_stan: null, edytor_suma: null, edytor_sprawdzanie_s: null });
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
