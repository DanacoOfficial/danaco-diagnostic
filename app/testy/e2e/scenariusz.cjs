// Test od początku do końca na prawdziwych serwerach: logowanie hasłem i kodem z e-maila, eksplorator plików na
// danaco-nexus i danaco-server (w katalogu próbnym /tmp/danaco-e2e-<czas>), dodawanie serwera bez dostępu SSH,
// wylogowanie. Usługa próbna: testy/e2e/usluga_probna.py; uruchomienie całości: testy/e2e/uruchom.sh.
// Użycie: node scenariusz.cjs <katalog-roboczy-usługi> <port> <katalog-na-zrzuty>
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const [, , katalog, port, zrzuty] = process.argv;
const ADRES = `http://127.0.0.1:${port}`;
const PROBA = "/tmp/danaco-e2e-" + Date.now();
// Nazwa katalogu próbnego dla sprzątania w uruchom.sh (gdy test przerwie się przed usunięciem go ze strony).
fs.writeFileSync(path.join(katalog, "katalog-probny"), PROBA);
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

async function eksplorator(strona, serwer) {
  await strona.evaluate(([s, p]) => { location.hash = "#/serwer/" + s + "/pliki/" + encodeURIComponent(p); }, [serwer, "/tmp"]);
  await strona.locator(".tabela-plikow, .pusty").first().waitFor({ timeout: 30000 });
  await strona.locator("button", { hasText: "Nowy katalog" }).click();
  await strona.locator(".nowy-wpis input").fill(path.basename(PROBA));
  await strona.locator(".nowy-wpis input").press("Enter");
  await czekajNaTekst(strona, new RegExp(path.basename(PROBA)), ".tabela-plikow");
  wynik(serwer + ": nowy katalog w /tmp", true);
  await strona.locator(".tabela-plikow a", { hasText: path.basename(PROBA) }).click();
  await czekajNaTekst(strona, /Katalog jest pusty/);
  await strona.locator("button", { hasText: "Nowy plik" }).click();
  await strona.locator(".nowy-wpis input").fill("notatka.txt");
  await strona.locator(".nowy-wpis input").press("Enter");
  await strona.locator("#edytor-pliku").waitFor({ timeout: 30000 });
  await strona.locator("#edytor-pliku").fill("pierwsza linia\nzażółć gęślą jaźń\n");
  await strona.locator("#edytor-pliku").press("Control+s");
  await czekajNaTekst(strona, /Zapisano/);
  wynik(serwer + ": nowy plik zapisany z polskimi znakami", true);
  await strona.reload();
  await strona.locator("#edytor-pliku").waitFor({ timeout: 30000 });
  wynik(serwer + ": treść po ponownym odczycie się zgadza", (await strona.locator("#edytor-pliku").inputValue()) === "pierwsza linia\nzażółć gęślą jaźń\n");
  await strona.locator("#edytor-pliku").fill("druga wersja\n");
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
  await strona.locator('input[type="file"]').setInputFiles({ name: "wyslany.bin", mimeType: "application/octet-stream", buffer: Buffer.alloc(3 * 1024 * 1024, 7) });
  await czekajNaTekst(strona, /Wysłano wyslany\.bin/, "#widok", 120000);
  const wiersz3 = await strona.locator(".tabela-plikow tr", { hasText: "wyslany.bin" }).innerText();
  wynik(serwer + ": wysłanie pliku 3 MiB", /\b3([,.]0+)?\s*MiB/.test(wiersz3), wiersz3.replace(/\s+/g, " "));
  const pobranie = strona.waitForEvent("download", { timeout: 60000 });
  await strona.locator(".tabela-plikow tr", { hasText: "wyslany.bin" }).locator("button", { hasText: "Pobierz" }).click();
  const plik = await (await pobranie).path();
  const dane = fs.readFileSync(plik);
  wynik(serwer + ": pobranie zwraca te same bajty", dane.length === 3 * 1024 * 1024 && dane.every((b) => b === 7), "rozmiar " + dane.length);
  const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+M8AAAMBAQDJ/pLvAAAAAElFTkSuQmCC", "base64");
  await strona.locator('input[type="file"]').setInputFiles({ name: "obrazek.png", mimeType: "image/png", buffer: png });
  await czekajNaTekst(strona, /Wysłano obrazek\.png/, "#widok", 60000);
  await strona.locator(".tabela-plikow a", { hasText: "obrazek.png" }).click();
  const obraz = await strona.locator("img.podglad-obrazu").waitFor({ timeout: 30000 }).then(() => strona.locator("img.podglad-obrazu").evaluate((i) => i.naturalWidth), () => 0);
  wynik(serwer + ": podgląd obrazu", obraz === 1);
  await strona.locator("a", { hasText: "Wróć do katalogu" }).click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 30000 });
  await strona.locator('.idz-do input[aria-label="Szukaj w tym katalogu"]').fill("NOTATKA");
  await strona.locator('.idz-do input[aria-label="Szukaj w tym katalogu"]').press("Enter");
  const znalezione = await czekajNaTekst(strona, /notatka-2\.txt/, "#widok", 60000).then(() => true, () => false);
  wynik(serwer + ": szukanie pliku", znalezione);
  await strona.locator("button", { hasText: "Wyczyść wyniki" }).click();
  for (const nazwa of ["obrazek.png", "notatka-2.txt"]) await strona.locator(".tabela-plikow tr", { hasText: nazwa }).locator("input[type=checkbox]").check();
  await strona.locator("button", { hasText: "Usuń zaznaczone" }).click();
  await strona.locator("button", { hasText: "Usuń zaznaczone (2)" }).click();
  // Katalog próbny leży w /tmp, które na obu serwerach nie ma kosza: zbiorcze usunięcie musi odmówić, a pliki zostać.
  const odmowa = await czekajNaTekst(strona, /usuń pojedynczo/, "#widok", 60000).then(() => true, () => false);
  wynik(serwer + ": usuwanie zaznaczonych poza koszem odmawia zamiast kasować", odmowa && /obrazek\.png/.test(await strona.locator(".tabela-plikow").innerText()));
  await strona.locator(".sciezka-plikow a", { hasText: "tmp" }).click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 30000 });
  const katalogProby = strona.locator(".tabela-plikow tr", { hasText: path.basename(PROBA) });
  await katalogProby.locator("button", { hasText: "Usuń" }).click();
  await katalogProby.locator("button.przycisk-niebezpieczny").click();
  await strona.locator("button", { hasText: "Usuń na stałe" }).waitFor({ timeout: 30000 });
  await strona.locator("button", { hasText: "Usuń na stałe" }).click();
  await czekajNaTekst(strona, /Usunięto na stałe/);
  const zniknal = await strona.waitForFunction((n) => !(document.querySelector(".tabela-plikow")?.textContent || "").includes(n), path.basename(PROBA), { timeout: 30000 }).then(() => true, () => false);
  wynik(serwer + ": usunięcie katalogu próbnego", zniknal);
  await strona.evaluate(([s]) => { location.hash = "#/serwer/" + s + "/pliki/" + encodeURIComponent("/etc"); }, [serwer]);
  await strona.locator(".tabela-plikow a", { hasText: "hostname" }).click();
  await strona.locator("#edytor-pliku").waitFor({ timeout: 30000 });
  wynik(serwer + ": odczyt /etc/hostname", (await strona.locator("#edytor-pliku").inputValue()).trim().length > 0);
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
    for (const serwer of ["danaco-nexus", "danaco-server"]) {
      await strona.evaluate((s) => { location.hash = "#/serwer/" + s + "/kopie"; }, serwer);
      const tekstKopii = await strona.waitForFunction(() => /Ostatnia udana kopia/.test(document.querySelector("#widok")?.textContent || "") && document.querySelector("#widok").textContent, null, { timeout: 120000 })
        .then((u) => u.jsonValue(), () => "");
      wynik(serwer + ": obszar kopii zapasowych z ostatnią próbą", /Ostatnia próba/.test(tekstKopii) && /Ostatnie kopie/.test(tekstKopii), tekstKopii.replace(/\s+/g, " ").slice(0, 200));
      await strona.screenshot({ path: path.join(zrzuty, "e2e-kopie-" + serwer + ".png"), fullPage: true });
    }
    await strona.evaluate(() => { location.hash = "#/odwiedziny?grupa=wszystkie&okres=7"; });
    await czekajNaTekst(strona, /Google \(wyszukiwarka\)/, "#widok", 90000);
    const liczbyOdwiedzin = (await strona.locator(".statystyka .k-liczba").allTextContents()).map((t) => t.trim());
    wynik("odwiedziny: trzy wizyty z dziennika próbnego, jedna z Google", liczbyOdwiedzin[0] === "3" && liczbyOdwiedzin[1] === "3", liczbyOdwiedzin.join(" | "));
    await strona.screenshot({ path: path.join(zrzuty, "e2e-odwiedziny.png"), fullPage: true });
    await strona.evaluate(() => { location.hash = "#/odwiedziny/wizyty?grupa=wszystkie&okres=7"; });
    await strona.locator("#tabela-wizyty tbody tr").first().waitFor({ timeout: 60000 });
    wynik("odwiedziny: lista wizyt z adresami IP", (await strona.locator("#tabela-wizyty tbody tr").count()) === 3 && /203\.0\.113\./.test(await strona.locator("#tabela-wizyty").innerText()));
    await strona.evaluate(() => { location.hash = "#/dodaj-serwer"; });
    await strona.locator("#serwer-nowy-nazwa").fill("e2e-proba");
    await strona.locator("#serwer-nowy-adres").fill("192.0.2.10");
    await strona.locator("#serwer-nowy-adres").press("Enter");
    await strona.locator(".klucz-publiczny pre").waitFor({ timeout: 90000 });
    wynik("dodawanie: serwer bez dostępu SSH pokazuje klucz do dopisania", /^ssh-/.test(await strona.locator(".klucz-publiczny pre").innerText()));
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
