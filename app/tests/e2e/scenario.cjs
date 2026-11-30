// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Test od początku do końca na prawdziwych serwerach: logowanie hasłem i kodem z e-maila, eksplorator plików na
// danaco-nexus i danaco-server (w katalogu próbnym /tmp/danaco-e2e-<czas>), kosz (usunięcie katalogu próbnego,
// przeglądanie, przywrócenie, usunięcie z kosza na stałe), widoki Hooki, Centrum zleceń, Wydania i Koszty i limity (odczyt), dodawanie serwera
// bez dostępu SSH, wylogowanie i konto próbne (rola „dowody”: odczyt widoku, odmowa plików, akcji i terminala). Usługa próbna: tests/e2e/sample_service.py; uruchomienie całości: testy/e2e/uruchom.sh.
// Użycie: node scenario.cjs <katalog-roboczy-usługi> <port> <katalog-na-zrzuty>
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
// Selektory elementów bez atrybutu data-* (zgłoszone właścicielom komponentów); w stronie ten sam obiekt jest dostępny jako BEZ_DATA.
const { BEZ_DATA, wstrzyknijBezData } = require("../browser/selectors-without-data-attributes.cjs");

const [, , katalog, port, zrzuty] = process.argv;
const ADRES = `http://127.0.0.1:${port}`;
const PROBA = "/tmp/danaco-e2e-" + Date.now();
// Nazwa katalogu próbnego dla sprzątania w run.sh (gdy test przerwie się przed usunięciem go ze strony).
fs.writeFileSync(path.join(katalog, "katalog-probny"), PROBA);
// Katalog próbny kosza leży tam, gdzie nakładka rm serwera naprawdę przenosi do kosza (/tmp jest od kosza wyłączony).
const KATALOGI_KOSZA = { "danaco-nexus": "/danaco-nexus/danaco-cache", "danaco-server": "/danaco-server/danaco-users" };
// Kosz zapisuje ścieżkę źródłową tak, jak podała ją nakładka rm; na danaco-server /danaco-users to ten sam katalog co /danaco-server/danaco-users.
const NAZWY_KATALOGU_KOSZA = { "danaco-nexus": ["/danaco-nexus/danaco-cache"], "danaco-server": ["/danaco-server/danaco-users", "/danaco-users"] };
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
// Zapis pliku jest czynnością z potwierdzeniem: skrót Ctrl+S i przycisk „Zapisz” otwierają podgląd zmian, a plik trafia na serwer dopiero po „Zapisz plik”
// albo „Utwórz plik” (plik poza /etc bez hasła). Wersja bez okna potwierdzenia zapisuje od razu, więc brak okna nie jest błędem.
// Zapis nadpisujący istniejący plik w /tmp (serwer nie ma tam kosza) wymaga zaznaczenia „Zapisz bez kopii poprzedniej wersji”.
// Zapis pliku to okno confirm (#okno-potwierdzenia): zgoda na brak kopii w koszu to osobny, czerwony przycisk „Zapisz bez kopii” (ten sam data-akcja="confirm").
async function potwierdzZapis(strona) {
  const okno = strona.locator("#okno-potwierdzenia[open]");
  if (!(await okno.waitFor({ timeout: 10000 }).then(() => true, () => false))) return;
  await strona.locator('#okno-potwierdzenia [data-akcja="confirm"]').click();
}
async function zapiszKlawiszem(strona) {
  await strona.keyboard.press("Control+s");
  await potwierdzZapis(strona);
}

/* Eksplorator na wspólnych klockach (c4): lista to data-table (wiersz po nazwie wpisu, działania w menu „⋯”), akcje strony w szkielecie („Więcej ▾”),
   a każda czynność zmieniająca stan przechodzi przez okno potwierdzenia (#okno-potwierdzenia). */
const LISTA = "[data-table]";
const OKNO = "#okno-potwierdzenia";
const AKCJE_STRONY = BEZ_DATA.stronaAkcje;
const WIERSZ = (strona, nazwa) => strona.locator(`tr[data-row="${nazwa}"]`);
const NAZWA = (strona, nazwa) => WIERSZ(strona, nazwa).locator('a[data-files="name"]');
async function zMenuStrony(strona, akcja) {
  const pozycja = strona.locator(AKCJE_STRONY + ' [role="menuitem"][data-akcja="' + akcja + '"]');
  if (!(await pozycja.isVisible())) await strona.locator(AKCJE_STRONY + ' [data-akcja="more"]').click();
  await pozycja.click();
}
async function zMenuWiersza(strona, nazwa, akcja) {
  await WIERSZ(strona, nazwa).locator('[data-akcja="more"]').click();
  await WIERSZ(strona, nazwa).locator('[role="menuitem"][data-akcja="' + akcja + '"]').click();
}
const potwierdzOkno = async (strona, czas = 30000) => {
  await strona.locator(OKNO + "[open]").waitFor({ timeout: czas });
  await strona.locator(OKNO + ' [data-akcja="confirm"]').click();
};
const czekajNaListe = (strona) => strona.locator("tr[data-row], [data-stan-zasobu=\"empty\"]").first().waitFor({ timeout: 30000 });

async function eksplorator(strona, serwer) {
  await strona.evaluate(([s, p]) => { location.hash = "#/serwer/" + s + "/pliki/" + encodeURIComponent(p); }, [serwer, "/tmp"]);
  await czekajNaListe(strona);
  await nowyKatalog(strona, path.basename(PROBA));
  wynik(serwer + ": nowy katalog w /tmp", true);
  await NAZWA(strona, path.basename(PROBA)).click();
  await strona.locator("[data-stan-zasobu=\"empty\"]").waitFor({ timeout: 30000 });
  await zMenuStrony(strona, "new-file");
  await strona.locator("[data-files=\"new-entry\"] input").fill("notatka.txt");
  await strona.locator("[data-files=\"new-entry\"] input").press("Enter");
  await czekajNaEdytor(strona);
  await wpisz(strona, "pierwsza linia\nzażółć gęślą jaźń\n");
  await zapiszKlawiszem(strona);
  await czekajNaTekst(strona, /Zapisano/);
  wynik(serwer + ": nowy plik zapisany z polskimi znakami", true);
  await strona.reload();
  await czekajNaEdytor(strona);
  wynik(serwer + ": treść po ponownym odczycie się zgadza", (await trescEdytora(strona)) === "pierwsza linia\nzażółć gęślą jaźń\n");
  await wpisz(strona, "druga wersja\n");
  await strona.locator(BEZ_DATA.stronaAkcje + ' [data-akcja="save-file"]').click();
  await potwierdzZapis(strona);
  await czekajNaTekst(strona, /Zapisano/);
  await zMenuStrony(strona, "to-directory");
  await czekajNaListe(strona);
  await zMenuWiersza(strona, "notatka.txt", "rename");
  await strona.locator('input[data-klucz="nowa-nazwa|notatka.txt"]').fill("notatka-2.txt");
  await strona.locator('input[data-klucz="nowa-nazwa|notatka.txt"]').press("Enter");
  await potwierdzOkno(strona);
  await czekajNaTekst(strona, /notatka-2\.txt/, LISTA);
  wynik(serwer + ": zmiana nazwy", true);
  await strona.locator('input[data-files="upload-input"]').setInputFiles({ name: "wyslany.bin", mimeType: "application/octet-stream", buffer: Buffer.alloc(3 * 1024 * 1024, 7) });
  await potwierdzOkno(strona);
  await czekajNaTekst(strona, /Wysłano wyslany\.bin/, "#widok", 120000);
  const wiersz3 = await WIERSZ(strona, "wyslany.bin").innerText();
  wynik(serwer + ": wysłanie pliku 3 MiB", /\b3([,.]0+)?\s*MiB/.test(wiersz3), wiersz3.replace(/\s+/g, " "));
  const pobranie = strona.waitForEvent("download", { timeout: 60000 });
  await zMenuWiersza(strona, "wyslany.bin", "download");
  const plik = await (await pobranie).path();
  const dane = fs.readFileSync(plik);
  wynik(serwer + ": pobranie zwraca te same bajty", dane.length === 3 * 1024 * 1024 && dane.every((b) => b === 7), "rozmiar " + dane.length);
  const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+M8AAAMBAQDJ/pLvAAAAAElFTkSuQmCC", "base64");
  await strona.locator('input[data-files="upload-input"]').setInputFiles({ name: "obrazek.png", mimeType: "image/png", buffer: png });
  await potwierdzOkno(strona);
  await czekajNaTekst(strona, /Wysłano obrazek\.png/, "#widok", 60000);
  await NAZWA(strona, "obrazek.png").click();
  const obraz = await strona.locator("img" + BEZ_DATA.obrazPodglad).waitFor({ timeout: 30000 }).then(() => strona.locator("img" + BEZ_DATA.obrazPodglad).evaluate((i) => i.naturalWidth), () => 0);
  wynik(serwer + ": podgląd obrazu", obraz === 1);
  await strona.locator("a", { hasText: "Wróć do katalogu" }).click();
  await czekajNaListe(strona);
  await zMenuStrony(strona, "search-deep");
  await strona.locator('[data-section="pliki-szukanie"] input').fill("NOTATKA");
  await strona.locator('[data-section="pliki-szukanie"] input').press("Enter");
  const znalezione = await czekajNaTekst(strona, /notatka-2\.txt/, '[data-files="search-results"]', 60000).then(() => true, () => false);
  wynik(serwer + ": szukanie pliku", znalezione);
  await strona.locator('[data-akcja="files-search-close"]').click();
  for (const nazwa of ["obrazek.png", "notatka-2.txt"]) await WIERSZ(strona, nazwa).locator('input[data-akcja="table-select"]').check();
  await strona.locator('[data-akcja="files-bulk-trash"]').click();
  // Katalog próbny leży w /tmp, które na obu serwerach nie ma kosza: zbiorcze usunięcie jest dozwolone po ostrzeżeniu (trwałe), a pliki znikają.
  await potwierdzOkno(strona, 60000);
  await strona.waitForFunction(() => /Usunąć trwale/.test((document.querySelector("#okno-potwierdzenia") || {}).textContent || ""), null, { timeout: 60000 }).catch(() => null);
  if (await strona.locator(OKNO + "[open]").count()) await strona.locator(OKNO + ' [data-akcja="confirm"]').click();
  const znikly = await strona.waitForFunction(() => !/obrazek\.png/.test(document.querySelector("[data-table]")?.innerText || "x"), null, { timeout: 60000 }).then(() => true, () => false);
  wynik(serwer + ": usuwanie zaznaczonych poza koszem usuwa trwale po ostrzeżeniu", znikly);
  // Ostatni człon ścieżki nie jest odnośnikiem: po usunięciu zaznaczonych strona może już stać w /tmp.
  const wTmp = strona.locator("[data-files=\"path\"] a", { hasText: "tmp" });
  if (await wTmp.count()) await wTmp.first().click();
  await czekajNaListe(strona);
  // Poza koszem usługa odmawia kosza, więc po pierwszym potwierdzeniu strona prosi osobno o trwałe usunięcie.
  await zMenuWiersza(strona, path.basename(PROBA), "trash");
  await potwierdzOkno(strona);
  await strona.waitForFunction(() => /Usunąć trwale/.test((document.querySelector("#okno-potwierdzenia") || {}).textContent || ""), null, { timeout: 30000 }).catch(() => null);
  if (await strona.locator(OKNO + "[open]").count()) await strona.locator(OKNO + ' [data-akcja="confirm"]').click();
  await czekajNaTekst(strona, /Usunięto na stałe|Usunięto: \d+ \(w tym trwale/);
  const zniknal = await strona.waitForFunction((n) => !(document.querySelector("[data-table]")?.textContent || "").includes(n), path.basename(PROBA), { timeout: 30000 }).then(() => true, () => false);
  wynik(serwer + ": usunięcie katalogu próbnego", zniknal);
  await strona.evaluate(([s]) => { location.hash = "#/serwer/" + s + "/pliki/" + encodeURIComponent("/etc"); }, [serwer]);
  // Lista plików pokazuje porcję wpisów („Pokaż kolejne”), więc plik wskazujemy szukaniem po nazwie.
  await strona.locator('input[data-akcja="list-search"]').fill("hostname");
  await NAZWA(strona, "hostname").click();
  await czekajNaEdytor(strona);
  wynik(serwer + ": odczyt /etc/hostname", (await trescEdytora(strona)).trim().length > 0);
}

async function wKatalogu(strona, serwer, sciezka) {
  await strona.evaluate(([s, p]) => { location.hash = "#/serwer/" + s + "/pliki/" + encodeURIComponent(p); }, [serwer, sciezka]);
  await strona.locator(AKCJE_STRONY + ' [data-akcja="files-upload"]').waitFor({ timeout: 30000 });
  await czekajNaListe(strona);
}
async function nowyKatalog(strona, nazwa) {
  await zMenuStrony(strona, "new-directory");
  await strona.locator("[data-files=\"new-entry\"] input").fill(nazwa);
  await strona.locator("[data-files=\"new-entry\"] input").press("Enter");
  await potwierdzOkno(strona);
  await czekajNaTekst(strona, new RegExp(nazwa.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")), LISTA);
}
async function doKosza(strona, nazwa) {
  const wiersze = strona.locator("tr[data-row]", { hasText: nazwa });
  const przed = await wiersze.count();
  const nazwaWiersza = await wiersze.first().getAttribute("data-row");
  await zMenuWiersza(strona, nazwaWiersza, "trash");
  await potwierdzOkno(strona);
  await czekajNaTekst(strona, /Przeniesiono do kosza/);
  // Komunikat z poprzedniego usunięcia mógł jeszcze wisieć: kolejna czynność rusza dopiero po odświeżeniu listy.
  await strona.waitForFunction(([n, ile]) => [...document.querySelectorAll("tr[data-row]")].filter((r) => r.textContent.includes(n)).length < ile, [nazwa, przed], { timeout: 30000 });
}
async function koszPrzegladarka(strona, serwer) {
  await strona.evaluate(([s]) => { location.hash = "#/serwer/" + s + "/kosz"; }, [serwer]);
  await strona.locator('[data-table="kosz"], #widok [data-stan-zasobu="empty"]').first().waitFor({ timeout: 60000 });
}
// Kosz na klockach: tabela `data-table="kosz"`, szukanie `list-search`, działania wiersza `trash-restore`, zbiorcze `trash-bulk-delete`, jedno okno potwierdzenia.
const KOSZ_WIERSZE = (strona, fragment) => strona.locator('[data-table="kosz"] tr[data-row]', fragment ? { hasText: fragment } : {});
// Działanie wiersza: widoczne wprost (≥1600 px) albo w menu „⋯” (data-table chowa akcje poniżej tej szerokości).
async function koszAkcjaWiersza(wiersz, akcja) {
  const wprost = wiersz.locator('button[data-akcja="' + akcja + '"], a[data-akcja="' + akcja + '"]').first();
  if (await wprost.isVisible()) { await wprost.click(); return; }
  await wiersz.locator('[data-akcja="more"]').click();
  await wiersz.locator('[role="menuitem"][data-akcja="' + akcja + '"]').click();
}
const szukajWKoszu =(strona, tekst) => strona.locator('input[data-akcja="list-search"]').fill(tekst);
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
    const wpisy = (await wyslij("/api/kosz/lista", { serwer: s, szukaj: n })).wpisy || [];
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
    await NAZWA(strona, nazwa).click();
    await strona.locator("[data-stan-zasobu=\"empty\"]").waitFor({ timeout: 30000 });
    await zMenuStrony(strona, "new-file");
    await strona.locator("[data-files=\"new-entry\"] input").fill("do-kosza.txt");
    await strona.locator("[data-files=\"new-entry\"] input").press("Enter");
    await czekajNaEdytor(strona);
    await wpisz(strona, "zawartość próbna kosza\n");
    await zapiszKlawiszem(strona);
    await czekajNaTekst(strona, /Zapisano/);
    await wKatalogu(strona, serwer, rodzic);
    await doKosza(strona, nazwa);
    await nowyKatalog(strona, nazwa);
    wynik(serwer + ": katalog próbny usunięty do kosza i założony ponownie (konflikt nazw)", true);

    await koszPrzegladarka(strona, serwer);
    await szukajWKoszu(strona, nazwa);
    const wiersz = KOSZ_WIERSZE(strona, nazwa);
    await wiersz.first().waitFor({ timeout: 30000 });
    await strona.waitForFunction((n) => !/liczę…/.test([...document.querySelectorAll('[data-table="kosz"] tr[data-row]')].find((r) => r.textContent.includes(n))?.textContent || "liczę…"), nazwa, { timeout: 60000 });
    // Wiersz tabeli pokazuje nazwę, rozmiar i termin zniknięcia; kolumna „Skąd” (priorytet 4) znika w wąskim kontenerze, więc katalog źródłowy sprawdzamy w panelu szczegółów wpisu.
    const opis = (await wiersz.first().innerText()).replace(/\s+/g, " ");
    await wiersz.first().locator('[data-akcja="more"]').click();
    await wiersz.first().locator('[role="menuitem"][data-akcja="details"]').click();
    const panel = strona.locator('[data-detail-panel="kosz"][data-stan-panelu="open"]');
    await panel.waitFor({ timeout: 30000 });
    const opisPanelu = (await panel.innerText()).replace(/\s+/g, " ");
    wynik(serwer + ": kosz pokazuje wpis ze ścieżką źródłową, rozmiarem i terminem zniknięcia", (await wiersz.count()) === 1 && NAZWY_KATALOGU_KOSZA[serwer].some((k) => opisPanelu.includes(k)) && /\d\s?(B|KiB)/.test(opis) && /za \d+/.test(opis), opis + " | panel: " + opisPanelu);
    await panel.locator('[data-akcja="panel-close"]').click();

    await wiersz.first().locator('a[data-kosz="name"]').click();
    await NAZWA(strona, "do-kosza.txt").waitFor({ timeout: 30000 });
    const banner = /tylko do odczytu/.test(await strona.locator("#widok").innerText()) && (await strona.locator(AKCJE_STRONY + ' [role="menuitem"][data-akcja="new-file"]').count()) === 0;
    await NAZWA(strona, "do-kosza.txt").click();
    await czekajNaEdytor(strona);
    wynik(serwer + ": podgląd zawartości wpisu jest tylko do odczytu", banner && (await tylkoDoOdczytu(strona)) && (await trescEdytora(strona)) === "zawartość próbna kosza\n");
    await strona.locator("#widok a", { hasText: "Wróć do kosza" }).click();
    await szukajWKoszu(strona, nazwa);
    await koszAkcjaWiersza(KOSZ_WIERSZE(strona, nazwa).first(), "trash-restore");
    await potwierdzOkno(strona, 60000);
    await strona.locator("#okno-kosza[open]").waitFor({ timeout: 60000 });
    await strona.locator("#okno-kosza button", { hasText: "Przywróć pod nową nazwą" }).click();
    await czekajNaTekst(strona, /Przywrócono „danaco-e2e-kosz-/, "#widok", 120000);
    await wKatalogu(strona, serwer, rodzic);
    const ponownie = strona.locator('[data-table] a[data-files="name"]', { hasText: nazwa + " (przywrócone" });
    await ponownie.first().click();
    await NAZWA(strona, "do-kosza.txt").click();
    await czekajNaEdytor(strona);
    wynik(serwer + ": przywrócenie pod nową nazwą, zawartość na miejscu", (await trescEdytora(strona)) === "zawartość próbna kosza\n");

    await wKatalogu(strona, serwer, rodzic);
    await doKosza(strona, nazwa + " (przywrócone");
    await koszPrzegladarka(strona, serwer);
    await szukajWKoszu(strona, nazwa);
    await koszAkcjaWiersza(KOSZ_WIERSZE(strona, "(przywrócone").first(), "trash-restore");
    await potwierdzOkno(strona, 60000);
    await czekajNaTekst(strona, /Przywrócono „danaco-e2e-kosz-.*\(przywrócone/, "#widok", 120000);
    await strona.waitForFunction(() => ![...document.querySelectorAll('[data-table="kosz"] tr[data-row]')].some((r) => r.textContent.includes("(przywrócone")), null, { timeout: 60000 });
    wynik(serwer + ": przywrócenie bez konfliktu jednym kliknięciem", (await strona.locator("#okno-kosza[open]").count()) === 0);

    await wKatalogu(strona, serwer, rodzic);
    await doKosza(strona, nazwa + " (przywrócone");
    await doKosza(strona, nazwa);
    await koszPrzegladarka(strona, serwer);
    await szukajWKoszu(strona, nazwa);
    await KOSZ_WIERSZE(strona, nazwa).first().waitFor({ timeout: 30000 });
    const doZaznaczenia = await KOSZ_WIERSZE(strona, nazwa).count();
    for (let i = 0; i < doZaznaczenia; i += 1) await KOSZ_WIERSZE(strona, nazwa).nth(i).locator('input[data-akcja="table-select"]').check();
    await strona.locator('[data-akcja="trash-bulk-delete"]').click();
    await potwierdzOkno(strona, 60000);
    await czekajNaTekst(strona, /Usunięto z kosza na stałe: \d+/, "#widok", 120000);
    const znikly = await strona.waitForFunction((n) => ![...document.querySelectorAll('[data-table="kosz"] tr[data-row]')].some((r) => r.textContent.includes(n)), nazwa, { timeout: 60000 }).then(() => true, () => false);
    wynik(serwer + ": usunięcie wpisów z kosza na stałe po potwierdzeniu", znikly);
  } finally {
    const reszta = await posprzatajKosz(strona, serwer, nazwa).catch((b) => ({ blad: String(b.message) }));
    if (reszta.blad || (reszta.katalogi && reszta.katalogi.length)) wynik(serwer + ": katalog próbny kosza dosprzątany po teście", false, JSON.stringify(reszta));
  }
}

// Widoki edytora hooków, Centrum zleceń, wydań i kosztów tylko do odczytu: adres, tytuł h1, koniec ładowania bez komunikatu krytycznego i znacznik treści widoku.
const WIDOKI_FUNKCJI = [
  { adres: "#/danaco-config/hooki", h1: "Danaco Config", nazwa: "hooki", opis: "Hooki (Danaco Config): lista reguł do odczytu", znacznik: BEZ_DATA.configHooks },
  { adres: "#/zlecenia", h1: "Centrum zleceń", nazwa: "zlecenia", opis: "Centrum zleceń: stan agentów i zleceń" },
  { adres: "#/wydania", h1: "Wydania", nazwa: "wydania", opis: "Wydania: stan wydań (na serwerze bez projektu informacja)" },
  { adres: "#/koszty", h1: "Koszty i limity", nazwa: "koszty", opis: "Koszty i limity: konta modelu" },
  { adres: "#/koszty/limity", h1: "Koszty i limity", nazwa: "koszty-limity", opis: "Koszty i limity: karta limitów" },
];
async function widokFunkcji(strona, w, przedrostek = "") {
  await strona.evaluate((a) => { location.hash = a; }, w.adres);
  await strona.waitForFunction((t) => (document.querySelector("#widok h1")?.textContent || "").trim() === t, w.h1, { timeout: 60000 });
  // Treść widoków z pakietów na żądanie przychodzi po pobraniu pakietu i danych: koniec ładowania = brak elementu `.loading`.
  await strona.waitForFunction(() => !document.querySelector("#widok " + BEZ_DATA.loading), null, { timeout: 90000 });
  if (w.znacznik) await strona.locator("#widok " + w.znacznik).first().waitFor({ timeout: 60000 });
  const krytyczne = await strona.locator("#widok " + BEZ_DATA.komunikatKrytyczne).allInnerTexts();
  const tekst = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik(przedrostek + w.opis, krytyczne.length === 0, (krytyczne.join(" | ") || tekst).slice(0, 160));
  await strona.screenshot({ path: path.join(zrzuty, "e2e-" + (przedrostek ? "konto-probne-" : "") + w.nazwa + ".png"), fullPage: true });
}
// Konto próbne panelu: klucz sesji roli „dowody” z pliku 0600 usługi próbnej trafia tylko do sessionStorage strony, nigdy na wyjście.
async function kontoProbne(przegladarka) {
  const plik = path.join(katalog, "konto-probne");
  if (!fs.existsSync(plik)) { wynik("konto próbne: usługa próbna zapisała klucz", false, "brak pliku konto-probne"); return; }
  const klucz = fs.readFileSync(plik, "utf8").trim();
  const kontekst = await przegladarka.newContext({ viewport: { width: 1440, height: 900 }, locale: "pl-PL" });
  await wstrzyknijBezData(kontekst);
  try {
    await kontekst.addInitScript((k) => { sessionStorage.setItem("danaco-diagnostic-sesja", k); }, klucz);
    const strona = await kontekst.newPage();
    await strona.goto(ADRES + "/");
    await strona.waitForFunction(() => /Bieżący/.test(document.querySelector("#stan-polaczenia")?.textContent || ""), null, { timeout: 60000 });
    wynik("konto próbne: wejście bez hasła i kodu, pulpit na żywo", !(await strona.locator("#logowanie").isVisible()));
    await widokFunkcji(strona, WIDOKI_FUNKCJI[1], "konto próbne: ");
    const odmowy = await strona.evaluate(async (k) => {
      const wyslij = async (sciezka, cialo) => {
        const r = await fetch(sciezka, { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + k }, body: JSON.stringify(cialo) });
        return r.status + ":" + ((await r.json()).kod || "");
      };
      return [await wyslij("/api/pliki/lista", { serwer: "danaco-nexus", sciezka: "/etc" }), await wyslij("/api/akcje/wykonaj", { token: "x" }), await wyslij("/api/terminal/otworz", { serwer: "danaco-nexus", kolumny: 80, wiersze: 24 })];
    }, klucz);
    wynik("konto próbne: pliki, wykonanie akcji i terminal odmówione (403)", odmowy.every((o) => o === "403:brak-dostepu"), odmowy.join(", "));
  } finally {
    await kontekst.close();
  }
}

(async () => {
  const przegladarka = await chromium.launch();
  const kontekst = await przegladarka.newContext({ viewport: { width: 1440, height: 900 }, locale: "pl-PL", acceptDownloads: true });
  await wstrzyknijBezData(kontekst);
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
    await strona.waitForFunction(() => /Bieżący/.test(document.querySelector("#stan-polaczenia")?.textContent || ""), null, { timeout: 60000 });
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
    // Liczby u góry Odwiedzin to fakty (klocek fact-list): etykieta w `dt`, wartość w tekście faktu.
    await strona.locator(BEZ_DATA.metryki + " [data-fact]").first().waitFor({ timeout: 60000 });
    const liczbyOdwiedzin = Object.fromEntries(await strona.locator(BEZ_DATA.metryki + " [data-fact]").evaluateAll((fakty) => fakty.map((f) => [
      (f.querySelector("dt")?.textContent || "").trim(), (f.querySelector(BEZ_DATA.faktTekst)?.textContent || "").replace(/\s/g, "")])));
    wynik("odwiedziny: trzy wizyty ludzi z dziennika próbnego, jedna z Google, żadnej niepewnej",
      liczbyOdwiedzin["Odwiedziny"] === "3" && liczbyOdwiedzin["Unikalni goście"] === "3" && liczbyOdwiedzin["Niepewni"] === "0", JSON.stringify(liczbyOdwiedzin));
    await strona.screenshot({ path: path.join(zrzuty, "e2e-odwiedziny.png"), fullPage: true });
    for (const w of WIDOKI_FUNKCJI) await widokFunkcji(strona, w);
    await strona.evaluate(() => { location.hash = "#/odwiedziny/wizyty?grupa=wszystkie&okres=7"; });
    const wizyty = strona.locator('[data-table="odw-wizyty"] tbody tr[data-row]');
    await wizyty.first().waitFor({ timeout: 60000 });
    wynik("odwiedziny: lista wizyt z adresami IP", (await wizyty.count()) === 3 && /203\.0\.113\./.test(await strona.locator('[data-table="odw-wizyty"]').innerText()));
    // Dodawanie serwera na klockach form: pole `#form-server-add-<field>`, „Zastosuj” otwiera okno potwierdzenia.
    await strona.evaluate(() => { location.hash = "#/dodaj-serwer"; });
    // Dodawanie serwera na klockach: formularz `form` (pola `#form-server-add-<field>`), „Zastosuj” → okno potwierdzenia, wynik w sekcji postępu.
    await strona.locator("#form-server-add-nazwa").fill("e2e-proba");
    await strona.locator("#form-server-add-adres").fill("192.0.2.10");
    await strona.locator('[data-form-actions="server-add"] [data-akcja="apply"]').click();
    await potwierdzOkno(strona, 30000);
    // Wynik próby to postęp z błędem SSH; klucz do dopisania pokazuje usługa tylko wtedy, gdy konto SSH serwera ma jakikolwiek klucz
    // (konto bez kluczy w ~/.ssh nie ma czego pokazać — to stan środowiska, nie błąd wersji).
    await strona.locator('[data-widok="server-add"][data-wynik="blad"]').waitFor({ timeout: 90000 });
    wynik("dodawanie: serwer bez dostępu SSH kończy się komunikatem o logowaniu SSH", /SSH/.test(await strona.locator('[data-widok="server-add"]').innerText()));
    if (await strona.locator('[data-fact="key"] pre').count()) {
      wynik("dodawanie: pokazany klucz do dopisania jest kluczem publicznym", /^ssh-/.test(await strona.locator('[data-fact="key"] pre').innerText()));
    } else {
      console.log("UWAGA konto SSH serwera nie ma klucza w ~/.ssh — klucza do dopisania nie ma czego pokazać (sprawdza to test przeglądarkowy z kluczem próbnym)");
    }
    await strona.screenshot({ path: path.join(zrzuty, "e2e-dodawanie.png"), fullPage: true });
    await strona.locator("#przycisk-wyloguj").click();
    await strona.locator("#logowanie-haslo").waitFor({ timeout: 30000 });
    wynik("wylogowanie", await strona.locator("#logowanie").isVisible());
    await kontoProbne(przegladarka);
  } catch (blad) {
    wynik("scenariusz przerwany", false, String(blad.message).split("\n")[0]);
    await strona.screenshot({ path: path.join(zrzuty, "e2e-blad.png"), fullPage: true }).catch(() => {});
  }
  wynik("brak błędów skryptu strony", bledy.length === 0, JSON.stringify(bledy).slice(0, 500));
  await przegladarka.close();
  process.exitCode = nieudane ? 1 : 0;
})();
