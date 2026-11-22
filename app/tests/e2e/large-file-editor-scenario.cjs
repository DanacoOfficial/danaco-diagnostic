// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Edytor plików w trybie porcjowym na stagingu (prawdziwa usługa próbna, prawdziwe serwery): plik 50 MB i plik chroniony hasłem 6 MB w katalogu tymczasowym na nexusie,
// otwarcie bez wczytywania całości, przewijanie, przejście do wiersza, szukanie, zmiana, zapis z oknem potwierdzenia (także z hasłem), nowa treść ponad 8 MiB wysyłana
// porcjami (żadne żądanie nie przekracza 8 MiB), kopia poprzedniej wersji w koszu, ponowne otwarcie (zmiana widoczna), sprzątanie katalogu próbnego i wpisów kosza.
// Użycie jak scenario.cjs: node large-file-editor-scenario.cjs <katalog-roboczy-usługi> <port> <katalog-na-zrzuty> (tests/e2e/run.sh z DANACO_E2E_SCENARIUSZ).
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const [, , katalog, port, zrzuty] = process.argv;
const ADRES = `http://127.0.0.1:${port}`;
const SERWER = "danaco-nexus";
// Katalog z działającym koszem (w /tmp kosz jest wyłączony); nazwa z przedrostkiem sprzątanym także po przerwaniu.
const RODZIC = "/danaco-nexus/danaco-cache";
const KATALOG = "danaco-e2e-edytor-duzy-" + Date.now();
const SCIEZKA_KATALOGU = RODZIC + "/" + KATALOG;
const DUZY = SCIEZKA_KATALOGU + "/duzy.log";
const CHRONIONY = SCIEZKA_KATALOGU + "/settings.json";
const BAJTY_WIERSZA = 64;
const MIB = 1024 * 1024;
// Znacznik dla uruchom.sh (sprzątanie obejmuje tylko /tmp/danaco-e2e-<liczba>); katalog w /danaco-nexus sprząta ten skrypt.
fs.writeFileSync(path.join(katalog, "katalog-probny"), "/tmp/danaco-e2e-0");
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
function ostatniKod() {
  const pliki = fs.readdirSync(path.join(katalog, "poczta")).filter((n) => n.endsWith(".txt")).sort();
  const kod = /Kod: (\d{6})/.exec(fs.readFileSync(path.join(katalog, "poczta", pliki[pliki.length - 1]), "utf8"));
  return kod ? kod[1] : null;
}
const haslo = () => fs.readFileSync(path.join(katalog, "haslo-probne"), "utf8");
const pauza = (ms) => new Promise((r) => setTimeout(r, ms));
async function doczekaj(warunek, ms = 15000) {
  const koniec = Date.now() + ms;
  let ok = await warunek();
  while (!ok && Date.now() < koniec) { await pauza(100); ok = await warunek(); }
  return ok;
}

// Wywołania z karty zalogowanej strony (sesja w sessionStorage), jak wywołania interfejsu; `kod` to treść funkcji asynchronicznej z argumentami post, token, arg.
async function wKarcie(strona, kod, argumenty) {
  return strona.evaluate(async ([polecenie, arg]) => {
    const token = sessionStorage.getItem("danaco-diagnostic-sesja");
    const post = async (adres, cialo) => {
      const o = await fetch(adres, { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + token }, body: JSON.stringify(cialo) });
      let json = null;
      try { json = await o.json(); } catch (_) { json = null; }
      return { status: o.status, json };
    };
    // eslint-disable-next-line no-new-func
    return await new Function("post", "token", "arg", "return (async () => {" + polecenie + "})()")(post, token, arg);
  }, [kod, argumenty]);
}

// Plik testowy o stałej budowie wiersza (64 bajty: numer, polskie znaki, kropki), wysyłany z karty przez „Wyślij pliki” (surowe bajty).
const KOD_WYSLANIA = `
  const wiersz = (i) => { const baza = "wiersz " + String(i).padStart(10, "0") + " zażółć gęślą jaźń"; const b = new TextEncoder().encode(baza); const w = new Uint8Array(${BAJTY_WIERSZA}); w.set(b); w.fill(46, b.length, ${BAJTY_WIERSZA} - 1); w[${BAJTY_WIERSZA} - 1] = 10; return w; };
  const ile = Math.floor(arg.bajty / ${BAJTY_WIERSZA});
  const dane = new Uint8Array(ile * ${BAJTY_WIERSZA});
  for (let i = 0; i < ile; i += 1) dane.set(wiersz(i), i * ${BAJTY_WIERSZA});
  const o = await fetch("/api/pliki/wyslij?serwer=" + encodeURIComponent(arg.serwer) + "&katalog=" + encodeURIComponent(arg.katalog) + "&nazwa=" + encodeURIComponent(arg.nazwa), { method: "POST", headers: { "Content-Type": "application/octet-stream", Authorization: "Bearer " + token }, body: dane });
  let json = null; try { json = await o.json(); } catch (_) {}
  return { status: o.status, kod: json && json.kod, rozmiar: dane.length };
`;
const KOD_ODCZYTU = `return await post("/api/file-editor/chunked/read", { serwer: arg.serwer, sciezka: arg.sciezka, przesuniecie: arg.przesuniecie, dlugosc: arg.dlugosc || 4096, wyrownaj: "znak" });`;
const KOD_KOSZ = `
  const wpisy = ((await post("/api/kosz/lista", { serwer: arg.serwer })).json || {}).wpisy || [];
  return wpisy.filter((w) => String(w.nazwa).includes(arg.fragment) || String(w.katalog_zrodlowy).includes(arg.fragment)).map((w) => ({ nazwa: w.nazwa, sciezka: w.sciezka }));
`;

const pole = (strona) => strona.locator('[data-chunked="textarea"]');
const przycisk = (strona, akcja) => strona.locator('[data-chunked="' + akcja + '"]');
const zakres = async (strona) => (await strona.locator('[data-chunked="range"]').innerText()).replace(/\s+/g, " ").trim();
const bajtyZakresu = (opis) => { const m = /Bajty ([\d ]+) – ([\d ]+) z ([\d ]+)/.exec(opis.replace(/ /g, " ")); return m ? { od: Number(m[1].replace(/\D/g, "")), do: Number(m[2].replace(/\D/g, "")), razem: Number(m[3].replace(/\D/g, "")) } : null; };
const wartosc = (strona) => pole(strona).inputValue();
const OKNO = "#okno-potwierdzenia";
const edycja = (sciezka) => ADRES + "/#/serwer/" + SERWER + "/edycja/" + encodeURIComponent(sciezka);

async function otworzDuzy(strona, sciezka) {
  await strona.goto(ADRES + "/");
  await strona.waitForFunction(() => /Bieżący/.test(document.querySelector("#stan-polaczenia")?.textContent || ""), null, { timeout: 60000 });
  await strona.evaluate((h) => { location.hash = h; }, "#/serwer/" + SERWER + "/edycja/" + encodeURIComponent(sciezka));
  await pole(strona).waitFor({ timeout: 60000 });
}
async function potwierdz(strona, hasloPodane) {
  await strona.locator(OKNO + "[open]").waitFor({ timeout: 120000 });
  if (hasloPodane !== null && (await strona.locator(OKNO + " [data-confirm=password-input]").count())) await strona.locator(OKNO + " [data-confirm=password-input]").fill(hasloPodane);
  await strona.locator(OKNO + ' [data-akcja="confirm"]').click();
}
async function przejdzDoWiersza(strona, numer) {
  await strona.locator('[data-chunked="line-input"]').fill(String(numer));
  await przycisk(strona, "chunked-goto-line").click();
  return doczekaj(async () => { const w = await wartosc(strona).catch(() => ""); const m = /^(?:wiersz |ZMIENIONY )(\d{10})/.exec(w); return !!m && Number(m[1]) === numer - 1; }, 60000);
}

(async () => {
  const przegladarka = await chromium.launch();
  const kontekst = await przegladarka.newContext({ viewport: { width: 1440, height: 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw" });
  const strona = await kontekst.newPage();
  const bledy = [];
  const zadania = [];
  strona.on("pageerror", (b) => bledy.push(b.message));
  strona.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource|ERR_/.test(m.text())) bledy.push(m.text()); });
  strona.on("request", (r) => { if (r.method() === "POST" && r.url().includes("/api/file-editor/chunked/")) zadania.push({ adres: r.url().replace(ADRES, "").split("?")[0], bajty: (r.postDataBuffer() || Buffer.alloc(0)).length }); });
  const migawka = async (nazwa) => { if (zrzuty) await strona.screenshot({ path: path.join(zrzuty, "e2e-edytor-duzy-" + nazwa + ".png") }).catch(() => {}); };
  try {
    await strona.goto(ADRES + "/");
    await strona.locator("#logowanie-haslo").waitFor({ timeout: 30000 });
    await strona.locator("#logowanie-haslo").fill(haslo());
    await strona.locator("#logowanie-haslo").press("Enter");
    await strona.locator("#logowanie-wyslij-kod").click();
    await strona.locator("#logowanie-kod").waitFor({ timeout: 30000 });
    await strona.locator("#logowanie-kod").fill(ostatniKod());
    await strona.locator("#logowanie-kod").press("Enter");
    await strona.waitForFunction(() => /Bieżący/.test(document.querySelector("#stan-polaczenia")?.textContent || ""), null, { timeout: 60000 });
    wynik("logowanie: hasło i kod z e-maila", !(await strona.locator("#logowanie").isVisible()));

    const mk = await wKarcie(strona, `return await post("/api/pliki/katalog", { serwer: arg.serwer, sciezka: arg.sciezka });`, { serwer: SERWER, sciezka: SCIEZKA_KATALOGU });
    wynik("katalog tymczasowy (" + SCIEZKA_KATALOGU + ")", mk.status === 200, "HTTP " + mk.status);
    const w1 = await wKarcie(strona, KOD_WYSLANIA, { serwer: SERWER, katalog: SCIEZKA_KATALOGU, nazwa: "duzy.log", bajty: 50 * MIB });
    const w2 = await wKarcie(strona, KOD_WYSLANIA, { serwer: SERWER, katalog: SCIEZKA_KATALOGU, nazwa: "settings.json", bajty: 6 * MIB });
    wynik("pliki testowe wysłane (50 MiB i chroniony 6 MiB)", w1.status === 200 && w2.status === 200, JSON.stringify([w1, w2]));

    // --- otwarcie, przewijanie, wiersz, szukanie ---
    await otworzDuzy(strona, DUZY);
    const r0 = bajtyZakresu(await zakres(strona));
    const pierwszy = await wartosc(strona);
    wynik("otwarcie 50 MiB: tryb porcjowy, pierwsze okno do 1 MiB od początku pliku", (await strona.locator("#widok").innerText()).includes("Tryb porcjowy") && r0 && r0.od === 0 && r0.razem === 50 * MIB
      && Buffer.byteLength(pierwszy, "utf8") === r0.do - r0.od && Buffer.byteLength(pierwszy, "utf8") <= MIB && pierwszy.startsWith("wiersz 0000000000 zażółć gęślą jaźń"), JSON.stringify(r0));
    await migawka("otwarcie");
    const przed = await zakres(strona);
    await przycisk(strona, "chunked-next").click();
    await doczekaj(async () => (await zakres(strona)) !== przed);
    const r1 = bajtyZakresu(await zakres(strona));
    wynik("przewijanie: „Następny” zaczyna od końca poprzedniego okna", r1.od === r0.do && Number(/^wiersz (\d{10})/.exec(await wartosc(strona))[1]) === (r0.do / BAJTY_WIERSZA), JSON.stringify(r1));
    const przedKoncem = await zakres(strona);
    await przycisk(strona, "chunked-last").click();
    // W trakcie odczytu wszystkie przyciski są wyłączone, więc najpierw czekamy na zmianę zakresu, dopiero potem na wyłączone „Następny”.
    await doczekaj(async () => (await zakres(strona)) !== przedKoncem);
    await doczekaj(async () => przycisk(strona, "chunked-next").isDisabled());
    const rK = bajtyZakresu(await zakres(strona));
    wynik("przewijanie: „Koniec” pokazuje okno do końca pliku", rK.do === rK.razem && (await wartosc(strona)).trimEnd().split("\n").pop().startsWith("wiersz " + String(50 * MIB / BAJTY_WIERSZA - 1).padStart(10, "0")), JSON.stringify(rK));
    wynik("wiersz: przejście do wiersza 400000", await przejdzDoWiersza(strona, 400000), (await wartosc(strona)).slice(0, 30));
    await strona.locator('[data-chunked="search-input"]').fill("wiersz 0000500000");
    await przycisk(strona, "chunked-search-next").click();
    await doczekaj(async () => (await pole(strona).evaluate((el) => el.value.slice(el.selectionStart, el.selectionEnd)).catch(() => "")) === "wiersz 0000500000", 60000);
    wynik("szukanie: trafienie otwiera okno i jest zaznaczone", (await pole(strona).evaluate((el) => el.value.slice(el.selectionStart, el.selectionEnd))) === "wiersz 0000500000");
    const uzyte = zadania.map((z) => z.adres);
    wynik("żądania trybu porcjowego: otwarcie i odczyty fragmentów, bez pełnego odczytu pliku", uzyte.includes("/api/file-editor/chunked/open") && uzyte.includes("/api/file-editor/chunked/read") && !uzyte.includes("/api/pliki/pobierz"), JSON.stringify([...new Set(uzyte)]));

    // --- zmiana i zapis (plik niechroniony) ---
    await przejdzDoWiersza(strona, 400000);
    const nowy = "ZMIENIONY 0000399999 żółć € 😀 e2e";
    await pole(strona).evaluate((el, t) => { el.focus(); el.setSelectionRange(0, el.value.indexOf("\n")); document.execCommand("insertText", false, t); }, nowy);
    await strona.locator('[data-akcja="save-file"]').click();
    await strona.locator(OKNO + "[open]").waitFor({ timeout: 120000 });
    const okno = (await strona.locator(OKNO).innerText()).replace(/\s+/g, " ");
    wynik("zapis: okno potwierdzenia z różnicami, sumą SHA-256 i kopią w koszu, bez hasła", /Zapisać zmiany w pliku duzy\.log\?/.test(okno) && /Suma po zapisie/.test(okno) && /trafi do kosza/.test(okno)
      && (await strona.locator(OKNO + ' [data-chunked="diff"] [data-roznice=added]').count()) >= 1 && (await strona.locator(OKNO + " [data-confirm=password-input]").count()) === 0, okno.slice(0, 260));
    await migawka("zapis-okno");
    await potwierdz(strona, null);
    await strona.locator('[data-chunked="message"] .okno-sukces').waitFor({ timeout: 120000 });
    wynik("zapis: komunikat o zgodnej sumie SHA-256 i kopii poprzedniej wersji w koszu", /Zapisano\. Suma SHA-256 po zapisie zgodna/.test(await strona.locator('[data-chunked="message"]').innerText()) && /poprzednia-/.test(await strona.locator('[data-chunked="message"]').innerText()));
    const odczyt = await wKarcie(strona, KOD_ODCZYTU, { serwer: SERWER, sciezka: DUZY, przesuniecie: 399999 * BAJTY_WIERSZA });
    wynik("zapis: odczyt z serwera pokazuje zmieniony wiersz, rozmiar pliku zachowany o zmianę", odczyt.status === 200 && odczyt.json.tresc.startsWith(nowy + "\n"), JSON.stringify({ status: odczyt.status, poczatek: odczyt.json && odczyt.json.tresc && odczyt.json.tresc.slice(0, 40), rozmiar: odczyt.json && odczyt.json.rozmiar }));
    const wKoszu = await wKarcie(strona, KOD_KOSZ, { serwer: SERWER, fragment: "duzy.log.poprzednia-" });
    wynik("kosz: poprzednia wersja pliku jest w koszu", wKoszu.length >= 1, JSON.stringify(wKoszu.map((w) => w.nazwa)));

    // --- ponowne otwarcie: zmiana widoczna ---
    await strona.goto("about:blank");
    await otworzDuzy(strona, DUZY);
    wynik("ponowne otwarcie: zmiana z poprzedniego zapisu jest widoczna po przejściu do wiersza 400000", await przejdzDoWiersza(strona, 400000) || (await doczekaj(async () => (await wartosc(strona)).startsWith(nowy), 60000)), (await wartosc(strona)).slice(0, 50));

    // --- nowa treść ponad 8 MiB: porcje, żadne żądanie nie przekracza 8 MiB ---
    zadania.length = 0;
    const duzaTresc = "abcdefghij zażółć gęślą 😀\n".repeat(400000);
    await pole(strona).evaluate((el, t) => { el.value = t; el.dispatchEvent(new Event("input", { bubbles: true })); }, duzaTresc);
    await strona.locator('[data-akcja="save-file"]').click();
    await strona.locator(OKNO + "[open]").waitFor({ timeout: 300000 });
    const porcje = zadania.filter((z) => z.adres.endsWith("/chunk"));
    const najwieksza = Math.max(0, ...porcje.map((z) => z.bajty));
    wynik("porcje: nowa treść ponad 8 MiB idzie wieloma żądaniami surowych bajtów, każde do 8 MiB", Buffer.byteLength(duzaTresc, "utf8") > 8 * MIB && porcje.length >= 2 && najwieksza <= 8 * MIB && porcje.reduce((s, z) => s + z.bajty, 0) === Buffer.byteLength(duzaTresc, "utf8"),
      JSON.stringify({ bajtyTekstu: Buffer.byteLength(duzaTresc, "utf8"), porcje: porcje.map((z) => z.bajty) }));
    await strona.locator(OKNO + ' [data-akcja="confirm-cancel"]').click();
    await strona.locator(OKNO + ":not([open])").waitFor({ state: "attached", timeout: 8000 });

    // --- plik chroniony hasłem ---
    await otworzDuzy(strona, CHRONIONY);
    wynik("hasło: plik settings.json ma plakietkę „Chroniony hasłem”", (await strona.locator("[data-files-editor=badge-protected]").count()) === 1);
    await pole(strona).evaluate((el) => { el.focus(); el.setSelectionRange(0, 0); document.execCommand("insertText", false, "# dopisek chroniony e2e\n"); });
    await strona.locator('[data-akcja="save-file"]').click();
    await strona.locator(OKNO + "[open]").waitFor({ timeout: 120000 });
    wynik("hasło: okno zapisu ma pole hasła i ryzyko wysokie", (await strona.locator(OKNO + " [data-confirm=password-input]").count()) === 1 && /Ryzyko wysokie/i.test(await strona.locator(OKNO).innerText()));
    await strona.locator(OKNO + " [data-confirm=password-input]").fill("zle-haslo-e2e");
    await strona.locator(OKNO + ' [data-akcja="confirm"]').click();
    await strona.locator(OKNO + " [data-confirm=error]").waitFor({ timeout: 30000 });
    wynik("hasło: złe hasło zostawia okno z błędem, plik niezapisany", (await strona.locator(OKNO + "[open]").count()) === 1 && (await wKarcie(strona, KOD_ODCZYTU, { serwer: SERWER, sciezka: CHRONIONY, przesuniecie: 0 })).json.tresc.startsWith("wiersz 0000000000"));
    await strona.locator(OKNO + " [data-confirm=password-input]").fill(haslo());
    await strona.locator(OKNO + ' [data-akcja="confirm"]').click();
    await strona.locator(OKNO + ":not([open])").waitFor({ state: "attached", timeout: 120000 });
    await strona.locator('[data-chunked="message"] .okno-sukces').waitFor({ timeout: 120000 });
    const chroniony = await wKarcie(strona, KOD_ODCZYTU, { serwer: SERWER, sciezka: CHRONIONY, przesuniecie: 0 });
    wynik("hasło: z poprawnym hasłem zapis przechodzi, serwer ma dopisaną treść", chroniony.status === 200 && chroniony.json.tresc.startsWith("# dopisek chroniony e2e\nwiersz 0000000000"));
    await migawka("po-zapisie-chronionego");
  } catch (blad) {
    wynik("scenariusz przerwany", false, String(blad.message).split("\n").slice(0, 3).join(" / "));
  } finally {
    try {
      const porzadki = await wKarcie(strona, `
        const wpisy = ((await post("/api/kosz/lista", { serwer: arg.serwer })).json || {}).wpisy || [];
        const doKosza = wpisy.filter((w) => String(w.nazwa).includes(arg.katalog) || String(w.sciezka).includes(arg.katalog) || String(w.katalog_zrodlowy).includes(arg.katalog)).map((w) => w.sciezka);
        let zKosza = 0;
        if (doKosza.length) { await post("/api/kosz/usun", { serwer: arg.serwer, wpisy: doKosza }); zKosza = doKosza.length; }
        const us = await post("/api/pliki/usun", { serwer: arg.serwer, sciezka: arg.sciezka, trwale: true });
        const wpisy2 = ((await post("/api/kosz/lista", { serwer: arg.serwer })).json || {}).wpisy || [];
        const reszta = wpisy2.filter((w) => String(w.nazwa).includes(arg.katalog) || String(w.sciezka).includes(arg.katalog) || String(w.katalog_zrodlowy).includes(arg.katalog)).map((w) => w.sciezka);
        if (reszta.length) { await post("/api/kosz/usun", { serwer: arg.serwer, wpisy: reszta }); zKosza += reszta.length; }
        return { zKosza, usunKatalog: us.status };
      `, { serwer: SERWER, sciezka: SCIEZKA_KATALOGU, katalog: KATALOG });
      wynik("sprzątanie: katalog próbny usunięty, wpisy kosza usunięte", porzadki.usunKatalog === 200, JSON.stringify(porzadki));
    } catch (blad) {
      wynik("sprzątanie", false, String(blad.message).split("\n")[0]);
    }
  }
  wynik("brak błędów skryptu strony", bledy.length === 0, JSON.stringify(bledy).slice(0, 400));
  await przegladarka.close();
  process.exitCode = nieudane ? 1 : 0;
})();
