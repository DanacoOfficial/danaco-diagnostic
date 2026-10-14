// Test od początku do końca na prawdziwych serwerach: logowanie hasłem i kodem z e-maila, eksplorator plików na
// danaco-nexus i danaco-server (w katalogu próbnym /tmp/danaco-e2e-<czas>), kosz (usunięcie katalogu próbnego,
// przeglądanie, przywrócenie, usunięcie z kosza na stałe), dodawanie serwera bez dostępu SSH, wylogowanie. Usługa próbna: testy/e2e/usluga_probna.py; uruchomienie całości: testy/e2e/uruchom.sh.
// Użycie: node scenariusz.cjs <katalog-roboczy-usługi> <port> <katalog-na-zrzuty>
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const [, , katalog, port, zrzuty] = process.argv;
const ADRES = `http://127.0.0.1:${port}`;
const PROBA = "/tmp/danaco-e2e-" + Date.now();
// Nazwa katalogu próbnego dla sprzątania w uruchom.sh (gdy test przerwie się przed usunięciem go ze strony).
fs.writeFileSync(path.join(katalog, "katalog-probny"), PROBA);
// Katalog próbny kosza leży tam, gdzie nakładka rm serwera naprawdę przenosi do kosza (/tmp jest od kosza wyłączony).
const KATALOGI_KOSZA = { "danaco-nexus": "/danaco-nexus/danaco-cache", "danaco-server": "/danaco-server/danaco-user" };
// Kosz zapisuje ścieżkę źródłową tak, jak podała ją nakładka rm; na danaco-server /danaco-user to ten sam katalog co /danaco-server/danaco-user.
const NAZWY_KATALOGU_KOSZA = { "danaco-nexus": ["/danaco-nexus/danaco-cache"], "danaco-server": ["/danaco-server/danaco-user", "/danaco-user"] };
const NAZWA_KOSZA = "danaco-e2e-kosz-" + Date.now();
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
function ostatniKod() {
  const pliki = fs.readdirSync(path.join(katalog, "poczta")).filter((n) => n.endsWith(".txt")).sort();
  const tresc = fs.readFileSync(path.join(katalog, "poczta", pliki[pliki.length - 1]), "utf8");
  const kod = /Kod: (\d{6})/.exec(tresc);
  return kod ? kod[1] : null;
}
const czekajNaTekst = (strona, wzor, gdzie = "#widok", czas = 30000) =>
  strona.waitForFunction(([w, g]) => new RegExp(w).test(document.querySelector(g)?.textContent || ""), [wzor.source, gdzie], { timeout: czas });

// Edytor kodu (CodeMirror w otwartym cieniu DOM) albo, gdy jego pakiet się nie wczyta, prosty edytor tekstu (`textarea`):
// scenariusz działa z oboma.
const POLE_EDYTORA = ".cm-content, #edytor-pliku";
const czekajNaEdytor = (strona) => strona.locator(POLE_EDYTORA).first().waitFor({ timeout: 30000 });
const awaryjny = (strona) => strona.locator("#edytor-pliku").count().then((n) => n > 0);
async function wpisz(strona, tekst) {
  if (await awaryjny(strona)) {
    await strona.locator("#edytor-pliku").fill(tekst);
    return;
  }
  await strona.locator(".cm-content").click();
  await strona.keyboard.press("Control+a");
  await strona.keyboard.insertText(tekst);
}
async function trescEdytora(strona) {
  if (await awaryjny(strona)) return strona.locator("#edytor-pliku").inputValue();
  return strona.locator(".cm-line").evaluateAll((wiersze) => wiersze.map((w) => w.textContent).join("\n"));
}
async function tylkoDoOdczytu(strona) {
  if (await awaryjny(strona)) return (await strona.locator("#edytor-pliku").getAttribute("readonly")) !== null;
  return (await strona.locator(".cm-content").getAttribute("contenteditable")) === "false";
}
async function zapiszKlawiszem(strona) {
  await strona.keyboard.press("Control+s");
}

async function eksplorator(strona, serwer) {
  await strona.evaluate(([s, p]) => { location.hash = "#/serwer/" + s + "/pliki/" + encodeURIComponent(p); }, [serwer, "/tmp"]);
  await strona.locator(".tabela-plikow, .komunikat-pusty").first().waitFor({ timeout: 30000 });
  await strona.locator("button", { hasText: "Nowy katalog" }).click();
  await strona.locator(".eksplorator-nowy-wpis input").fill(path.basename(PROBA));
  await strona.locator(".eksplorator-nowy-wpis input").press("Enter");
  await czekajNaTekst(strona, new RegExp(path.basename(PROBA)), ".tabela-plikow");
  wynik(serwer + ": nowy katalog w /tmp", true);
  await strona.locator(".tabela-plikow a", { hasText: path.basename(PROBA) }).click();
  await czekajNaTekst(strona, /Katalog jest pusty/);
  await strona.locator("button", { hasText: "Nowy plik" }).click();
  await strona.locator(".eksplorator-nowy-wpis input").fill("notatka.txt");
  await strona.locator(".eksplorator-nowy-wpis input").press("Enter");
  await czekajNaEdytor(strona);
  await wpisz(strona, "pierwsza linia\nzażółć gęślą jaźń\n");
  await zapiszKlawiszem(strona);
  await czekajNaTekst(strona, /Zapisano/);
  wynik(serwer + ": nowy plik zapisany z polskimi znakami", true);
  await strona.reload();
  await czekajNaEdytor(strona);
  wynik(serwer + ": treść po ponownym odczycie się zgadza", (await trescEdytora(strona)) === "pierwsza linia\nzażółć gęślą jaźń\n");
  await wpisz(strona, "druga wersja\n");
  await strona.locator("button", { hasText: "Zapisz" }).click();
  await czekajNaTekst(strona, /Zapisano/);
  await strona.locator("a", { hasText: "Zamknij" }).click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 30000 });
  const wiersz = strona.locator(".tabela-plikow tr", { hasText: "notatka.txt" });
  await wiersz.locator("button", { hasText: "Zmień nazwę" }).click();
  await strona.locator(".tabela-plikow input.pole-plikow").fill("notatka-2.txt");
  await strona.locator(".tabela-plikow input.pole-plikow").press("Enter");
  await czekajNaTekst(strona, /notatka-2\.txt/, ".tabela-plikow");
  wynik(serwer + ": zmiana nazwy", true);
  await strona.locator('input[type="file"][data-klucz^="wyslij-pole"]').setInputFiles({ name: "wyslany.bin", mimeType: "application/octet-stream", buffer: Buffer.alloc(3 * 1024 * 1024, 7) });
  await czekajNaTekst(strona, /Wysłano wyslany\.bin/, "#widok", 120000);
  const wiersz3 = await strona.locator(".tabela-plikow tr", { hasText: "wyslany.bin" }).innerText();
  wynik(serwer + ": wysłanie pliku 3 MiB", /\b3([,.]0+)?\s*MiB/.test(wiersz3), wiersz3.replace(/\s+/g, " "));
  const pobranie = strona.waitForEvent("download", { timeout: 60000 });
  await strona.locator(".tabela-plikow tr", { hasText: "wyslany.bin" }).locator("button", { hasText: "Pobierz" }).click();
  const plik = await (await pobranie).path();
  const dane = fs.readFileSync(plik);
  wynik(serwer + ": pobranie zwraca te same bajty", dane.length === 3 * 1024 * 1024 && dane.every((b) => b === 7), "rozmiar " + dane.length);
  const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+M8AAAMBAQDJ/pLvAAAAAElFTkSuQmCC", "base64");
  await strona.locator('input[type="file"][data-klucz^="wyslij-pole"]').setInputFiles({ name: "obrazek.png", mimeType: "image/png", buffer: png });
  await czekajNaTekst(strona, /Wysłano obrazek\.png/, "#widok", 60000);
  await strona.locator(".tabela-plikow a", { hasText: "obrazek.png" }).click();
  const obraz = await strona.locator("img.eksplorator-podglad-obrazu").waitFor({ timeout: 30000 }).then(() => strona.locator("img.eksplorator-podglad-obrazu").evaluate((i) => i.naturalWidth), () => 0);
  wynik(serwer + ": podgląd obrazu", obraz === 1);
  await strona.locator("a", { hasText: "Wróć do katalogu" }).click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 30000 });
  await strona.locator('.eksplorator-idz-do input[aria-label="Szukaj w tym katalogu"]').fill("NOTATKA");
  await strona.locator('.eksplorator-idz-do input[aria-label="Szukaj w tym katalogu"]').press("Enter");
  const znalezione = await czekajNaTekst(strona, /notatka-2\.txt/, "#widok", 60000).then(() => true, () => false);
  wynik(serwer + ": szukanie pliku", znalezione);
  await strona.locator("button", { hasText: "Wyczyść wyniki" }).click();
  for (const nazwa of ["obrazek.png", "notatka-2.txt"]) await strona.locator(".tabela-plikow tr", { hasText: nazwa }).locator("input[type=checkbox]").check();
  await strona.locator("button", { hasText: "Usuń zaznaczone" }).click();
  await strona.locator("button", { hasText: "Usuń zaznaczone (2)" }).click();
  // Katalog próbny leży w /tmp, które na obu serwerach nie ma kosza: zbiorcze usunięcie jest dozwolone po ostrzeżeniu (trwałe), a pliki znikają.
  const znikly = await strona.waitForFunction(() => !/obrazek\.png/.test(document.querySelector(".tabela-plikow")?.innerText || "x"), null, { timeout: 60000 }).then(() => true, () => false);
  wynik(serwer + ": usuwanie zaznaczonych poza koszem usuwa trwale po ostrzeżeniu", znikly);
  await strona.locator(".eksplorator-sciezka a", { hasText: "tmp" }).click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 30000 });
  const katalogProby = strona.locator(".tabela-plikow tr", { hasText: path.basename(PROBA) });
  await katalogProby.locator("button", { hasText: "Usuń" }).click();
  await katalogProby.locator("button.przycisk-niebezpieczny").click();
  // Poza koszem pierwszy przycisk już jest „Usuń trwale” (z ostrzeżeniem w wierszu); gdy strona dopiero zapytała, drugi klik potwierdza.
  const trwale = strona.locator("button", { hasText: "Usuń trwale" });
  if (await trwale.count()) await trwale.first().click();
  await czekajNaTekst(strona, /Usunięto na stałe/);
  const zniknal = await strona.waitForFunction((n) => !(document.querySelector(".tabela-plikow")?.textContent || "").includes(n), path.basename(PROBA), { timeout: 30000 }).then(() => true, () => false);
  wynik(serwer + ": usunięcie katalogu próbnego", zniknal);
  await strona.evaluate(([s]) => { location.hash = "#/serwer/" + s + "/pliki/" + encodeURIComponent("/etc"); }, [serwer]);
  await strona.locator(".tabela-plikow a", { hasText: "hostname" }).click();
  await czekajNaEdytor(strona);
  wynik(serwer + ": odczyt /etc/hostname", (await trescEdytora(strona)).trim().length > 0);
}

async function wKatalogu(strona, serwer, sciezka) {
  await strona.evaluate(([s, p]) => { location.hash = "#/serwer/" + s + "/pliki/" + encodeURIComponent(p); }, [serwer, sciezka]);
  await strona.locator(".eksplorator-pasek").waitFor({ timeout: 30000 });
  await strona.locator(".tabela-plikow, .komunikat-pusty").first().waitFor({ timeout: 30000 });
}
async function nowyKatalog(strona, nazwa) {
  await strona.locator("button", { hasText: "Nowy katalog" }).click();
  await strona.locator(".eksplorator-nowy-wpis input").fill(nazwa);
  await strona.locator(".eksplorator-nowy-wpis input").press("Enter");
  await czekajNaTekst(strona, new RegExp(nazwa.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")), ".tabela-plikow");
}
async function doKosza(strona, nazwa) {
  const wiersze = strona.locator(".tabela-plikow tr", { hasText: nazwa });
  const przed = await wiersze.count();
  const wiersz = wiersze.first();
  await wiersz.locator("button", { hasText: "Usuń" }).click();
  await wiersz.locator("button.przycisk-niebezpieczny").click();
  await czekajNaTekst(strona, /Przeniesiono do kosza/);
  // Komunikat z poprzedniego usunięcia mógł jeszcze wisieć: kolejna czynność rusza dopiero po odświeżeniu listy.
  await strona.waitForFunction(([n, ile]) => [...document.querySelectorAll(".tabela-plikow tr")].filter((r) => r.textContent.includes(n)).length < ile, [nazwa, przed], { timeout: 30000 });
}
async function koszPrzegladarka(strona, serwer) {
  await strona.evaluate(([s]) => { location.hash = "#/serwer/" + s + "/kosz"; }, [serwer]);
  await strona.locator(".kosz-tabela, #widok p", { hasText: /Wpisów|Kosz jest pusty/ }).first().waitFor({ timeout: 60000 });
}
// Sprzątanie bez udziału interfejsu: dokończone także po przerwanym teście. Usuwa tylko katalogi i wpisy kosza z nazwą próbną.
async function posprzatajKosz(strona, serwer, nazwa) {
  const rodzic = KATALOGI_KOSZA[serwer];
  return strona.evaluate(async ([s, r, n]) => {
    const token = sessionStorage.getItem("danaco-diagnostic-sesja");
    const wyslij = async (sciezka, cialo) => (await fetch(sciezka, { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + token }, body: JSON.stringify(cialo) })).json();
    const pozostale = [];
    // Najpierw katalogi (nakładka rm przenosi je do kosza), potem wpisy kosza z nazwą próbną.
    const lista = await wyslij("/api/pliki/lista", { serwer: s, sciezka: r });
    for (const w of lista.wpisy || []) {
      if (!w.nazwa.startsWith(n)) continue;
      pozostale.push(w.nazwa);
      await wyslij("/api/pliki/usun", { serwer: s, sciezka: r + "/" + w.nazwa, trwale: true });
    }
    const wpisy = (await wyslij("/api/kosz/lista", { serwer: s })).wpisy || [];
    const doUsuniecia = wpisy.filter((w) => w.katalog_zrodlowy === r && w.nazwa.startsWith(n)).map((w) => w.sciezka);
    if (doUsuniecia.length) await wyslij("/api/kosz/usun", { serwer: s, wpisy: doUsuniecia });
    return { zKosza: doUsuniecia.length, katalogi: pozostale };
  }, [serwer, rodzic, nazwa]);
}
async function kosz(strona, serwer) {
  const rodzic = KATALOGI_KOSZA[serwer];
  const nazwa = NAZWA_KOSZA + "-" + serwer;
  try {
    await wKatalogu(strona, serwer, rodzic);
    await nowyKatalog(strona, nazwa);
    await strona.locator(".tabela-plikow a", { hasText: nazwa }).click();
    await czekajNaTekst(strona, /Katalog jest pusty/);
    await strona.locator("button", { hasText: "Nowy plik" }).click();
    await strona.locator(".eksplorator-nowy-wpis input").fill("do-kosza.txt");
    await strona.locator(".eksplorator-nowy-wpis input").press("Enter");
    await czekajNaEdytor(strona);
    await wpisz(strona, "zawartość próbna kosza\n");
    await zapiszKlawiszem(strona);
    await czekajNaTekst(strona, /Zapisano/);
    await wKatalogu(strona, serwer, rodzic);
    await doKosza(strona, nazwa);
    await nowyKatalog(strona, nazwa);
    wynik(serwer + ": katalog próbny usunięty do kosza i założony ponownie (konflikt nazw)", true);

    await koszPrzegladarka(strona, serwer);
    await strona.locator('input[aria-label="Szukaj po nazwie lub ścieżce"]').fill(nazwa);
    const wiersz = strona.locator(".kosz-tabela tbody tr", { hasText: nazwa });
    await wiersz.first().waitFor({ timeout: 30000 });
    await strona.waitForFunction((n) => !/liczę…/.test([...document.querySelectorAll(".kosz-tabela tbody tr")].find((r) => r.textContent.includes(n))?.textContent || "liczę…"), nazwa, { timeout: 60000 });
    const opis = (await wiersz.first().innerText()).replace(/\s+/g, " ");
    wynik(serwer + ": kosz pokazuje wpis ze ścieżką źródłową, rozmiarem i terminem zniknięcia", (await wiersz.count()) === 1 && NAZWY_KATALOGU_KOSZA[serwer].some((k) => opis.includes(k)) && /\d\s?(B|KiB)/.test(opis) && /za \d+/.test(opis), opis);

    await wiersz.first().locator("a.tabela-plikow-nazwa").click();
    await strona.locator(".tabela-plikow a", { hasText: "do-kosza.txt" }).waitFor({ timeout: 30000 });
    const banner = /tylko do odczytu/.test(await strona.locator("#widok").innerText()) && (await strona.locator("button", { hasText: "Nowy plik" }).count()) === 0;
    await strona.locator(".tabela-plikow a", { hasText: "do-kosza.txt" }).click();
    await czekajNaEdytor(strona);
    wynik(serwer + ": podgląd zawartości wpisu jest tylko do odczytu", banner && (await tylkoDoOdczytu(strona)) && (await trescEdytora(strona)) === "zawartość próbna kosza\n");
    await strona.locator("#widok a", { hasText: "Wróć do kosza" }).click();
    await strona.locator('input[aria-label="Szukaj po nazwie lub ścieżce"]').fill(nazwa);
    await strona.locator(".kosz-tabela tbody tr", { hasText: nazwa }).first().locator("button", { hasText: "Przywróć" }).click();
    await strona.locator("#okno-kosza[open]").waitFor({ timeout: 60000 });
    await strona.locator("#okno-kosza button", { hasText: "Przywróć pod nową nazwą" }).click();
    await czekajNaTekst(strona, /Przywrócono „danaco-e2e-kosz-/, "#widok", 120000);
    await wKatalogu(strona, serwer, rodzic);
    const ponownie = strona.locator(".tabela-plikow a", { hasText: nazwa + " (przywrócone" });
    await ponownie.first().click();
    await strona.locator(".tabela-plikow a", { hasText: "do-kosza.txt" }).click();
    await czekajNaEdytor(strona);
    wynik(serwer + ": przywrócenie pod nową nazwą, zawartość na miejscu", (await trescEdytora(strona)) === "zawartość próbna kosza\n");

    await wKatalogu(strona, serwer, rodzic);
    await doKosza(strona, nazwa + " (przywrócone");
    await koszPrzegladarka(strona, serwer);
    await strona.locator('input[aria-label="Szukaj po nazwie lub ścieżce"]').fill(nazwa);
    await strona.locator(".kosz-tabela tbody tr", { hasText: "(przywrócone" }).first().locator("button", { hasText: "Przywróć" }).click();
    await czekajNaTekst(strona, /Przywrócono „danaco-e2e-kosz-.*\(przywrócone/, "#widok", 120000);
    await strona.waitForFunction(() => ![...document.querySelectorAll(".kosz-tabela tbody tr")].some((r) => r.textContent.includes("(przywrócone")), null, { timeout: 60000 });
    wynik(serwer + ": przywrócenie bez konfliktu jednym kliknięciem", (await strona.locator("#okno-kosza[open]").count()) === 0);

    await wKatalogu(strona, serwer, rodzic);
    await doKosza(strona, nazwa + " (przywrócone");
    await doKosza(strona, nazwa);
    await koszPrzegladarka(strona, serwer);
    await strona.locator('input[aria-label="Szukaj po nazwie lub ścieżce"]').fill(nazwa);
    await strona.locator(".kosz-tabela tbody tr", { hasText: nazwa }).first().waitFor({ timeout: 30000 });
    await strona.locator('thead input[type="checkbox"]').check();
    await strona.locator("button", { hasText: "Usuń z kosza na stałe" }).click();
    await strona.locator("button", { hasText: /Usuń na stałe \(\d+\)/ }).click();
    await czekajNaTekst(strona, /Usunięto z kosza na stałe: \d+/, "#widok", 120000);
    const znikly = await strona.waitForFunction((n) => ![...document.querySelectorAll(".kosz-tabela tbody tr")].some((r) => r.textContent.includes(n)), nazwa, { timeout: 60000 }).then(() => true, () => false);
    wynik(serwer + ": usunięcie wpisów z kosza na stałe po potwierdzeniu", znikly);
  } finally {
    const reszta = await posprzatajKosz(strona, serwer, nazwa).catch((b) => ({ blad: String(b.message) }));
    if (reszta.blad || (reszta.katalogi && reszta.katalogi.length)) wynik(serwer + ": katalog próbny kosza dosprzątany po teście", false, JSON.stringify(reszta));
  }
}

(async () => {
  const przegladarka = await chromium.launch();
  const kontekst = await przegladarka.newContext({ viewport: { width: 1440, height: 900 }, locale: "pl-PL", acceptDownloads: true });
  const strona = await kontekst.newPage();
  const bledy = [];
  strona.on("pageerror", (b) => bledy.push(b.message));
  strona.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) bledy.push(m.text()); });
  try {
    await strona.goto(ADRES + "/");
    await strona.locator("#logowanie-haslo").waitFor({ timeout: 30000 });
    await strona.locator("#logowanie-haslo").fill(fs.readFileSync(path.join(katalog, "haslo-probne"), "utf8"));
    await strona.locator("#logowanie-haslo").press("Enter");
    await strona.locator("#logowanie-wyslij-kod").click();
    await strona.locator("#logowanie-kod").waitFor({ timeout: 30000 });
    await strona.locator("#logowanie-kod").fill(ostatniKod());
    await strona.locator("#logowanie-kod").press("Enter");
    await strona.waitForFunction(() => /Na żywo/.test(document.querySelector("#stan-polaczenia")?.textContent || ""), null, { timeout: 60000 });
    wynik("logowanie: hasło i kod z e-maila", !(await strona.locator("#logowanie").isVisible()));
    await strona.screenshot({ path: path.join(zrzuty, "e2e-pulpit.png"), fullPage: true });
    for (const serwer of ["danaco-nexus", "danaco-server"]) await eksplorator(strona, serwer);
    for (const serwer of ["danaco-nexus", "danaco-server"]) await kosz(strona, serwer);
    for (const serwer of ["danaco-nexus", "danaco-server"]) {
      await strona.evaluate((s) => { location.hash = "#/serwer/" + s + "/kopie"; }, serwer);
      const tekstKopii = await strona.waitForFunction(() => /Ostatnia udana kopia/.test(document.querySelector("#widok")?.textContent || "") && document.querySelector("#widok").textContent, null, { timeout: 120000 })
        .then((u) => u.jsonValue(), () => "");
      wynik(serwer + ": obszar kopii zapasowych z ostatnią próbą", /Ostatnia próba/.test(tekstKopii) && /Ostatnie kopie/.test(tekstKopii), tekstKopii.replace(/\s+/g, " ").slice(0, 200));
      await strona.screenshot({ path: path.join(zrzuty, "e2e-kopie-" + serwer + ".png"), fullPage: true });
    }
    await strona.evaluate(() => { location.hash = "#/odwiedziny?grupa=wszystkie&okres=7"; });
    await czekajNaTekst(strona, /Google \(wyszukiwarka\)/, "#widok", 90000);
    const liczbyOdwiedzin = Object.fromEntries(await strona.locator(".statystyki-statystyka").evaluateAll((kafle) => kafle.map((k) => [
      (k.querySelector(".k-etykieta")?.textContent || "").trim(), (k.querySelector(".k-liczba")?.textContent || "").trim()])));
    wynik("odwiedziny: trzy wizyty ludzi z dziennika próbnego, jedna z Google, żadnej niepewnej",
      liczbyOdwiedzin["Odwiedziny"] === "3" && liczbyOdwiedzin["Unikalni goście"] === "3" && liczbyOdwiedzin["Niepewni"] === "0", JSON.stringify(liczbyOdwiedzin));
    await strona.screenshot({ path: path.join(zrzuty, "e2e-odwiedziny.png"), fullPage: true });
    await strona.evaluate(() => { location.hash = "#/odwiedziny/wizyty?grupa=wszystkie&okres=7"; });
    await strona.locator("#tabela-wizyty tbody tr").first().waitFor({ timeout: 60000 });
    wynik("odwiedziny: lista wizyt z adresami IP", (await strona.locator("#tabela-wizyty tbody tr").count()) === 3 && /203\.0\.113\./.test(await strona.locator("#tabela-wizyty").innerText()));
    await strona.evaluate(() => { location.hash = "#/dodaj-serwer"; });
    await strona.locator("#serwer-nowy-nazwa").fill("e2e-proba");
    await strona.locator("#serwer-nowy-adres").fill("192.0.2.10");
    await strona.locator("#serwer-nowy-adres").press("Enter");
    // Wynik próby to komunikat błędu SSH; klucz do dopisania pokazuje usługa tylko wtedy, gdy konto SSH serwera ma jakikolwiek klucz
    // (konto bez kluczy w ~/.ssh nie ma czego pokazać — to stan środowiska, nie błąd wersji).
    await strona.locator("[role=alert].pole-blad").first().waitFor({ timeout: 90000 });
    wynik("dodawanie: serwer bez dostępu SSH kończy się komunikatem o logowaniu SSH", /SSH/.test(await strona.locator("[role=alert].pole-blad").first().innerText()));
    if (await strona.locator(".serwery-dodawanie-klucz-publiczny pre").count()) {
      wynik("dodawanie: pokazany klucz do dopisania jest kluczem publicznym", /^ssh-/.test(await strona.locator(".serwery-dodawanie-klucz-publiczny pre").innerText()));
    } else {
      console.log("UWAGA konto SSH serwera nie ma klucza w ~/.ssh — klucza do dopisania nie ma czego pokazać (sprawdza to test przeglądarkowy z kluczem próbnym)");
    }
    await strona.screenshot({ path: path.join(zrzuty, "e2e-dodawanie.png"), fullPage: true });
    await strona.locator("#przycisk-wyloguj").click();
    await strona.locator("#logowanie-haslo").waitFor({ timeout: 30000 });
    wynik("wylogowanie", await strona.locator("#logowanie").isVisible());
  } catch (blad) {
    wynik("scenariusz przerwany", false, String(blad.message).split("\n")[0]);
    await strona.screenshot({ path: path.join(zrzuty, "e2e-blad.png"), fullPage: true }).catch(() => {});
  }
  wynik("brak błędów skryptu strony", bledy.length === 0, JSON.stringify(bledy).slice(0, 500));
  await przegladarka.close();
  process.exitCode = nieudane ? 1 : 0;
})();
