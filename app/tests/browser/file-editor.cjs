// Scenariusze edytora plików i repozytorium plików w prawdziwej przeglądarce na serwerze próbnym API: karty otwartych plików (`?karta=`), tryb tylko do odczytu,
// podgląd różnic i zapis z potwierdzeniem (kopia w koszu, suma, hasło dla plików chronionych, zgoda na brak kopii), formatowanie JSON i YAML, wykrycie zmiany
// pliku na dysku w trakcie edycji, repozytorium plików (katalogi, szukanie po nazwie i treści, ulubione, wysyłanie z limitem, stany błędu i pusty),
// telefon 400 px i axe-core. Każdy scenariusz otwiera własną kartę, a serwer próbny jest zerowany przed każdym.
// Uruchomienie: node file-editor.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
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
const OKNO = "#file-save-dialog";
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
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "file-editor-" + nazwa + ".png"), fullPage: true });
}
function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}

async function otworz(przegladarka, trasa, opcje = {}) {
  const szerokosc = opcje.szerokosc || 1366;
  const kontekst = await przegladarka.newContext({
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
// Ten sam adres z tym samym fragmentem nie przeładowuje strony, więc ponowne wczytanie idzie przez pustą stronę i czeka na stan połączenia.
async function wczytajOdNowa(strona, trasa) {
  await strona.goto("about:blank");
  await strona.goto(plik("zywa.html", trasa));
  await strona.mouse.move(4, 300);
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
}
const przejdz = (strona, hash) => strona.evaluate((h) => { location.hash = h; }, hash);
const edycja = (sciezka) => "#/serwer/" + SERWER + "/edycja/" + encodeURIComponent(sciezka);
const hash = async (strona) => decodeURIComponent(await strona.evaluate(() => location.hash));
const poleEdytora = (strona) => strona.locator(".cm-content");
const trescEdytora = (strona) => strona.locator(".cm-line").evaluateAll((wiersze) => wiersze.map((w) => w.textContent).join("\n"));
const stanEdytora = (strona) => strona.locator(".editor-stan").innerText();
// Edytor kodu leży w cieniu DOM, więc `document.querySelector` go nie widzi: treść czeka się lokatorem Playwright.
async function czekajNaTresc(strona, warunek, ms = 8000) {
  for (const koniec = Date.now() + ms; Date.now() < koniec;) {
    const t = await trescEdytora(strona).catch(() => "");
    if (warunek(t)) return true;
    await pauza(100);
  }
  return false;
}
const widokTekst = (strona) => strona.locator("#widok").innerText();
async function otworzPlik(strona, sciezka) {
  await przejdz(strona, edycja(sciezka));
  await poleEdytora(strona).waitFor({ timeout: 10000 });
}
async function wpisz(strona, tekst) {
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+a");
  await strona.keyboard.insertText(tekst);
}
async function potwierdz(strona, haslo) {
  await strona.locator(OKNO + "[open] #file-save-confirm").waitFor({ timeout: 8000 });
  if (haslo !== null && (await strona.locator("#file-save-password").count())) await strona.locator("#file-save-password").fill(haslo || HASLO);
  await strona.waitForFunction(() => { const b = document.querySelector("#file-save-confirm"); return !!b && !b.disabled; }, null, { timeout: 8000 });
  await strona.locator("#file-save-confirm").click();
  await strona.locator(OKNO + ":not([open])").waitFor({ state: "attached", timeout: 8000 });
}
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
async function naruszeniaAxe(strona, axe, zakres) {
  await strona.mouse.move(4, 300);
  await pauza(300);
  await strona.evaluate(axe);
  return strona.evaluate(async ([znaczniki, selektor]) => (await window.axe.run({ include: [selektor] }, { runOnly: { type: "tag", values: znaczniki } }))
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")), [ZNACZNIKI_AXE, zakres]);
}

/* ---------- Karty otwartych plików ---------- */
async function scenariuszKart(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/serwer/" + SERWER + "/pliki/" + encodeURIComponent("/etc"));
  await strona.locator(".files-table").waitFor({ timeout: 8000 });
  await strona.locator(".files-table tr", { hasText: "hosts" }).locator("a", { hasText: "Edytuj" }).click();
  await poleEdytora(strona).waitFor({ timeout: 10000 });
  await strona.locator(".file-editor-tab").first().waitFor({ timeout: 4000 });
  await strona.waitForFunction(() => /\?karta=hosts-[a-z0-9]+$/.test(decodeURIComponent(location.hash)), null, { timeout: 4000 });
  wynik("karty: otwarcie z eksploratora dopisuje do adresu ?karta= i pokazuje jedną kartę", (await strona.locator(".file-editor-tab").count()) === 1 && /\/edycja\/\/etc\/hosts\?karta=hosts-[a-z0-9]+$/.test(await hash(strona)), await hash(strona));
  wynik("karty: aktywna karta ma aria-current i nazwę pliku", (await strona.locator('.file-editor-tab a[aria-current="page"]').innerText()).trim() === "hosts");
  await przejdz(strona, edycja("/etc/caddy/Caddyfile"));
  await strona.waitForFunction(() => document.querySelectorAll(".file-editor-tab").length === 2, null, { timeout: 8000 });
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  wynik("karty: drugi plik dopisuje drugą kartę, pierwsza zostaje", (await strona.locator(".file-editor-tab a").allInnerTexts()).map((t) => t.trim()).join(",") === "hosts,Caddyfile");
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("# moj dopisek");
  await strona.locator('.file-editor-tab a[data-tab^="hosts"]').click();
  await strona.waitForFunction(() => /\/edycja\/\/etc\/hosts/.test(decodeURIComponent(location.hash)), null, { timeout: 8000 });
  await czekajNaTresc(strona, (t) => /localhost/.test(t));
  wynik("karty: przejście na inną kartę z niezapisanymi zmianami nie pyta", (await strona.locator("#okno-edytora[open]").count()) === 0 && (await trescEdytora(strona)) === "127.0.0.1 localhost\n");
  const znacznik = await strona.locator('.file-editor-tab a[data-tab^="caddyfile"]').innerText();
  wynik("karty: karta z niezapisanymi zmianami ma znacznik", /●/.test(znacznik) && /niezapisane zmiany/.test(await strona.locator('.file-editor-tab a[data-tab^="caddyfile"]').evaluate((a) => a.textContent)), znacznik);
  await strona.locator('.file-editor-tab a[data-tab^="caddyfile"]').click();
  await czekajNaTresc(strona, (t) => /# moj dopisek/.test(t));
  wynik("karty: powrót do karty przywraca niezapisane zmiany i mówi o tym", /Przywrócono niezapisane zmiany z tej karty/.test(await widokTekst(strona)) && (await strona.locator(".editor-niezapisane").count()) === 1);
  await zrzut(strona, "karty-1366");
  // Zamknięcie nieaktywnej karty bez zmian, potem aktywnej ze zmianami.
  await strona.locator('button[aria-label="Zamknij kartę hosts"]').click();
  await strona.waitForFunction(() => document.querySelectorAll(".file-editor-tab").length === 1, null, { timeout: 4000 });
  wynik("karty: zamknięcie nieaktywnej karty usuwa ją z paska", (await strona.locator(".file-editor-tab a").allInnerTexts()).map((t) => t.replace(/[●\s]|\(niezapisane zmiany\)/g, "")).join(",").startsWith("Caddyfile"));
  await strona.locator('button[aria-label="Zamknij kartę Caddyfile"]').click();
  await strona.locator("#okno-edytora[open]").waitFor({ timeout: 4000 });
  wynik("karty: zamknięcie aktywnej karty ze zmianami pyta o decyzję", /Masz niezapisane zmiany/.test(await strona.locator("#okno-edytora").innerText()));
  await strona.locator("#okno-edytora button", { hasText: "Odrzuć zmiany" }).click();
  await strona.locator(".files-table").waitFor({ timeout: 8000 });
  wynik("karty: po odrzuceniu ostatniej karty wraca eksplorator katalogu pliku", /\/pliki\/\/etc\/caddy$/.test(await hash(strona)), await hash(strona));
  await przejdz(strona, edycja("/etc/hosts"));
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  wynik("karty: lista kart po zamknięciu wszystkich zaczyna od nowa", (await strona.locator(".file-editor-tab").count()) === 1);
  wynik("karty: brak błędów skryptu i naruszeń polityki treści", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Tryb tylko do odczytu ---------- */
async function scenariuszTrybuOdczytu(przegladarka) {
  await stub("/_plik", { sciezka: "/etc/tylko-odczyt.conf", tresc: "a = 1\n" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, edycja("/etc/tylko-odczyt.conf"));
  await poleEdytora(strona).waitFor({ timeout: 10000 });
  const tekst = await widokTekst(strona);
  wynik("odczyt: plik bez prawa zapisu ma plakietkę, powód i brak przycisku zapisu", (await strona.locator(".file-editor-badge-readonly").count()) === 1 && /prawa tylko do odczytu/.test(tekst) && (await strona.locator("#save-file-button").count()) === 0 && (await strona.locator("#format-file-button").count()) === 0, tekst.slice(0, 300));
  await poleEdytora(strona).click();
  await strona.keyboard.type("zmiana");
  await strona.keyboard.press("Control+s");
  wynik("odczyt: wpisywanie i Ctrl+S nic nie zmieniają ani nie otwierają zapisu", (await trescEdytora(strona)) === "a = 1\n" && (await strona.locator(OKNO + "[open]").count()) === 0 && !((await licznik()).edytor || {}).zapisz);
  wynik("odczyt: Właściwości przekazują tryb tylko do odczytu", (await strona.locator("button", { hasText: "Właściwości" }).count()) === 1);
  await stub("/_plik", { sciezka: "/srv/ro/plik.txt", tresc: "x\n" });
  await otworzPlik(strona, "/srv/ro/plik.txt");
  wynik("odczyt: system plików tylko do odczytu zgłasza powód", /zamontowany tylko do odczytu/.test(await widokTekst(strona)));
  await stub("/_ustaw", { edytor_stan: "blad" });
  await stub("/_plik", { sciezka: "/srv/dane/inny.txt", tresc: "y\n" });
  await otworzPlik(strona, "/srv/dane/inny.txt");
  wynik("odczyt: gdy serwer nie zna nowych operacji, edytor nie pozwala zapisać i podaje powód", /starsza wersja programu/.test(await widokTekst(strona)) && (await strona.locator("#save-file-button").count()) === 0);
  wynik("odczyt: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Podgląd różnic i zapis z potwierdzeniem ---------- */
async function scenariuszZapisu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, edycja("/srv/dane/notatki.txt"));
  await poleEdytora(strona).waitFor({ timeout: 10000 });
  wynik("zapis: plik poza /etc nie jest chroniony hasłem", (await strona.locator(".file-editor-badge-protected").count()) === 0);
  await wpisz(strona, "n\nnowy wiersz\n");
  await strona.locator("#save-file-button").click();
  await strona.locator(OKNO + "[open] #file-save-confirm").waitFor({ timeout: 8000 });
  const okno = (await strona.locator(OKNO).innerText()).replace(/\s+/g, " ");
  wynik("zapis: przycisk Zapisz otwiera podgląd zmian z różnicami, kopią w koszu i sumą", /Podgląd zmian przed zapisem/.test(okno) && /Zapisać zmiany w pliku notatki\.txt\?/.test(okno) && /\+1/.test(okno) && /trafi do kosza/.test(okno) && /Suma po zapisie/.test(okno) && /Ryzyko niskie/.test(okno), okno.slice(0, 400));
  wynik("zapis: różnice pokazują dodany wiersz zielono z oznaczeniem dla czytnika", (await strona.locator(OKNO + " .differences-wiersz-dodany").count()) === 1 && /dodany wiersz/.test(await strona.locator(OKNO + " .differences-wiersz-dodany").innerText()));
  wynik("zapis: bez hasła przy pliku niechronionym, plik jeszcze nie zapisany", (await strona.locator("#file-save-password").count()) === 0 && !((await licznik()).zapis));
  await zrzut(strona, "zapis-1366");
  await strona.locator(OKNO + " button", { hasText: "Anuluj" }).click();
  await strona.locator(OKNO + ":not([open])").waitFor({ state: "attached", timeout: 4000 });
  wynik("zapis: anulowanie zostawia zmiany w edytorze i niczego nie wysyła", !((await licznik()).zapis) && (await strona.locator(".editor-niezapisane").count()) === 1);
  await strona.locator("#save-file-button").click();
  await potwierdz(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  const widok = await widokTekst(strona);
  const l = await licznik();
  wynik("zapis: po potwierdzeniu plik jest zapisany z wersją, a suma po zapisie zgodna", l.zapis.sciezka === "/srv/dane/notatki.txt" && l.zapis.tresc === "n\nnowy wiersz\n" && l.zapis.zmieniono_ns === "1" && /Suma SHA-256 po zapisie zgodna z zatwierdzoną treścią \([0-9a-f]{12}…\)/.test(widok), widok.slice(0, 300));
  wynik("zapis: komunikat podaje poprzednią wersję w koszu i link do kosza", /notatki\.txt\.poprzednia-20261021-123045/.test(widok) && (await strona.locator('#widok a[href$="/kosz"]').count()) === 1);
  wynik("zapis: plakietka niezapisanych zmian znika", (await strona.locator(".editor-niezapisane").count()) === 0);
  await strona.locator("#widok button", { hasText: "Historia pliku" }).click();
  await strona.locator("#okno-wlasciwosci[open]").waitFor({ timeout: 4000 });
  wynik("zapis: Historia pliku otwiera właściwości na karcie historii", /Historia/.test(await strona.locator("#okno-wlasciwosci").innerText()));
  await strona.keyboard.press("Escape");
  // Treść identyczna z plikiem: podgląd nie daje tokenu, więc nie ma czego zapisywać.
  await strona.locator("#save-file-button").click();
  await strona.locator(OKNO + "[open]").waitFor({ timeout: 8000 });
  await strona.waitForFunction(() => /taka sama/.test(document.querySelector("#file-save-dialog").textContent), null, { timeout: 8000 });
  wynik("zapis: treść taka sama jak na serwerze nie pozwala zatwierdzić zapisu", await strona.locator("#file-save-confirm").isDisabled());
  await strona.locator(OKNO + " button", { hasText: "Anuluj" }).click();
  // Serwer bez kosza: zapis wymaga zgody na brak kopii poprzedniej wersji.
  await stub("/_plik", { sciezka: "/srv/bezkosza/plik.txt", tresc: "stary\n" });
  await otworzPlik(strona, "/srv/bezkosza/plik.txt");
  await wpisz(strona, "nowy\n");
  await strona.keyboard.press("Control+s");
  await strona.locator(OKNO + "[open] #file-save-no-copy").waitFor({ timeout: 8000 });
  wynik("zapis: bez kosza dla pliku jest ostrzeżenie i zapis zablokowany do czasu zgody", /nie zostanie zachowana/.test(await strona.locator(OKNO).innerText()) && (await strona.locator("#file-save-confirm").isDisabled()));
  await strona.locator("#file-save-no-copy").check();
  wynik("zapis: zgoda na brak kopii odblokowuje zatwierdzenie", !(await strona.locator("#file-save-confirm").isDisabled()));
  await potwierdz(strona);
  await strona.waitForFunction(() => /bez kopii poprzedniej wersji/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("zapis: bez kopii serwer dostaje jawne żądanie, a komunikat to potwierdza", (await licznik()).zapis.bez_kopii === true && /Zapisano/.test(await widokTekst(strona)));
  // Niezgodna suma po zapisie jest zgłaszana jako ostrzeżenie.
  await stub("/_ustaw", { edytor_suma: "niezgodna" });
  await otworzPlik(strona, "/srv/dane/notatki.txt");
  await wpisz(strona, "inna treść\n");
  await strona.keyboard.press("Control+s");
  await potwierdz(strona);
  await strona.waitForFunction(() => /suma pliku po zapisie różni się/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("zapis: niezgodna suma po zapisie jest zgłoszona jako błąd, nie sukces", (await strona.locator("#widok .field-blad").count()) >= 1);
  wynik("zapis: brak błędów skryptu i naruszeń polityki treści", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Hasło dla plików chronionych ---------- */
async function scenariuszHasla(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, edycja("/etc/hosts"));
  await poleEdytora(strona).waitFor({ timeout: 10000 });
  wynik("hasło: plik w /etc ma plakietkę „Chroniony hasłem”", (await strona.locator(".file-editor-badge-protected").count()) === 1 && /wymaga ponownego podania hasła/.test(await widokTekst(strona)));
  await wpisz(strona, "127.0.0.1 localhost\n10.77.0.2 nexus\n");
  await strona.keyboard.press("Control+s");
  await strona.locator(OKNO + "[open] #file-save-confirm").waitFor({ timeout: 8000 });
  wynik("hasło: okno zapisu prosi o hasło, a zatwierdzenie jest zablokowane bez niego", (await strona.locator("#file-save-password").count()) === 1 && (await strona.locator("#file-save-confirm").isDisabled()) && /Ryzyko wysokie/.test(await strona.locator(OKNO).innerText()));
  await strona.locator("#file-save-password").fill("zle");
  await strona.locator("#file-save-confirm").click();
  await strona.locator(OKNO + " [role=alert]", { hasText: "Nieprawidłowe hasło" }).waitFor({ timeout: 8000 });
  wynik("hasło: błędne hasło nie zapisuje, okno zostaje, pole hasła jest puste", !((await licznik()).zapis) && (await strona.locator("#file-save-password").inputValue()) === "");
  await strona.locator("#file-save-password").fill(HASLO);
  await strona.locator("#file-save-confirm").click();
  await strona.locator(OKNO + ":not([open])").waitFor({ state: "attached", timeout: 8000 });
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  const l = await licznik();
  wynik("hasło: poprawne hasło zapisuje plik, a hasła nie ma w żadnym polu strony", l.zapis.haslo_podane === true && !(await strona.evaluate((h) => document.documentElement.innerHTML.includes(h) || JSON.stringify(sessionStorage).includes(h) || JSON.stringify(localStorage).includes(h), HASLO)));
  wynik("hasło: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Formatowanie i walidacja JSON/YAML ---------- */
async function scenariuszFormatowania(przegladarka) {
  await stub("/_plik", { sciezka: "/srv/dane/a.json", tresc: "{\"b\":1,\"a\":[1,2]}" });
  await stub("/_plik", { sciezka: "/srv/dane/zly.json", tresc: "{\n  \"a\": 1,\n}\n" });
  await stub("/_plik", { sciezka: "/srv/dane/u.yml", tresc: "a: 1   \nb:  [1, 2]  \n\n\n" });
  await stub("/_plik", { sciezka: "/srv/dane/p.toml", tresc: "a = 1\n" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, edycja("/srv/dane/a.json"));
  await poleEdytora(strona).waitFor({ timeout: 10000 });
  await strona.locator("#format-file-button").click();
  await strona.waitForFunction(() => /Sformatowano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("format: JSON jest formatowany z wcięciem, zmiana cofalna i oznaczona jako niezapisana", (await trescEdytora(strona)) === "{\n  \"b\": 1,\n  \"a\": [\n    1,\n    2\n  ]\n}\n" && (await strona.locator(".editor-niezapisane").count()) === 1);
  await strona.locator(".editor-narzedzia button", { hasText: "Cofnij" }).click();
  wynik("format: Cofnij przywraca treść sprzed formatowania", (await trescEdytora(strona)) === "{\"b\":1,\"a\":[1,2]}");
  await strona.locator(".editor-narzedzia button", { hasText: "Ponów" }).click();
  await strona.locator("#format-file-button").click();
  await strona.waitForFunction(() => /już sformatowany/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("format: ponowne formatowanie mówi, że plik jest już sformatowany", true);
  await strona.keyboard.press("Control+s");
  await strona.locator(OKNO + "[open] #file-save-confirm").waitFor({ timeout: 8000 });
  wynik("format: podgląd zapisu pokazuje różnice po formatowaniu i poprawną składnię", /Składnia \(json\) jest poprawna/.test(await strona.locator(OKNO).innerText()) && (await strona.locator(OKNO + " .differences-wiersz-dodany").count()) >= 6);
  await strona.locator(OKNO + " button", { hasText: "Anuluj" }).click();
  await otworzPlik(strona, "/srv/dane/zly.json");
  await strona.locator("#format-file-button").click();
  await strona.locator("#widok button", { hasText: /^Przejdź do wiersza \d+$/ }).waitFor({ timeout: 8000 });
  const blad = await widokTekst(strona);
  wynik("format: błąd składni JSON podaje miejsce i nie zmienia pliku", /Nie można sformatować/.test(blad) && /wiersz \d+/.test(blad) && (await trescEdytora(strona)) === "{\n  \"a\": 1,\n}\n" && (await strona.locator(".editor-niezapisane").count()) === 0, blad.slice(0, 300));
  await strona.locator("#widok button", { hasText: /^Przejdź do wiersza \d+$/ }).click();
  wynik("format: „Przejdź do wiersza” ustawia kursor w wierszu błędu", /Wiersz [23],/.test(await stanEdytora(strona)), await stanEdytora(strona));
  await strona.keyboard.press("Control+s");
  await strona.locator(OKNO + "[open] #file-save-confirm").waitFor({ timeout: 8000 });
  await strona.keyboard.press("Escape");
  await otworzPlik(strona, "/srv/dane/u.yml");
  await strona.locator("#format-file-button").click();
  await strona.waitForFunction(() => /Sformatowano \(YAML\)/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("format: YAML traci tylko zbędne spacje i puste wiersze na końcu", (await trescEdytora(strona)) === "a: 1\nb:  [1, 2]\n", JSON.stringify(await trescEdytora(strona)));
  await otworzPlik(strona, "/srv/dane/p.toml");
  wynik("format: dla innych rodzajów plików nie ma przycisku formatowania", (await strona.locator("#format-file-button").count()) === 0);
  wynik("format: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Zmiana pliku na dysku w trakcie edycji ---------- */
async function scenariuszZmianyNaDysku(przegladarka) {
  await stub("/_ustaw", { edytor_sprawdzanie_s: 5 });
  const { kontekst, strona, bledy } = await otworz(przegladarka, edycja("/srv/dane/notatki.txt"));
  await poleEdytora(strona).waitFor({ timeout: 10000 });
  const stanPrzed = ((await licznik()).edytor || {}).stan;
  await stub("/_plik", { sciezka: "/srv/dane/notatki.txt", tresc: "zmiana z zewnątrz\n" });
  await strona.waitForFunction(() => /wczytano jego nową wersję/.test(document.querySelector("#widok").textContent), null, { timeout: 20000 });
  wynik("dysk: zmiana pliku bez zmian lokalnych wczytuje nową wersję i mówi o tym", (await trescEdytora(strona)) === "zmiana z zewnątrz\n" && ((await licznik()).edytor.stan) > stanPrzed);
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("moje");
  await stub("/_plik", { sciezka: "/srv/dane/notatki.txt", tresc: "druga zmiana z zewnątrz\n" });
  await strona.locator("#widok button", { hasText: "Zachowaj moje zmiany" }).waitFor({ timeout: 20000 });
  const tekst = await widokTekst(strona);
  wynik("dysk: zmiana pliku przy niezapisanych zmianach pokazuje ostrzeżenie z wyborem i nie rusza treści", /Plik zmienił się na serwerze podczas edycji, a Ty masz niezapisane zmiany/.test(tekst) && /moje/.test(await trescEdytora(strona))
    && (await strona.locator("#widok button", { hasText: "Wczytaj wersję z serwera" }).count()) === 1);
  await zrzut(strona, "zmiana-dysk-1366");
  await strona.locator("#widok button", { hasText: "Zachowaj moje zmiany" }).click();
  wynik("dysk: „Zachowaj moje zmiany” zamyka ostrzeżenie", (await strona.locator("#widok button", { hasText: "Zachowaj moje zmiany" }).count()) === 0);
  await strona.keyboard.press("Control+s");
  await strona.locator(OKNO + " #file-save-compare").waitFor({ timeout: 8000 });
  wynik("dysk: zapis po zmianie na dysku kończy się oknem konfliktu, a nie po cichu nadpisanym plikiem", !((await licznik()).zapis));
  await strona.locator(OKNO + " button", { hasText: "Wczytaj wersję z serwera" }).click();
  await strona.waitForFunction(() => /Wczytano wersję z serwera/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("dysk: wczytanie wersji z serwera zastępuje treść", (await trescEdytora(strona)) === "druga zmiana z zewnątrz\n");
  wynik("dysk: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Repozytorium plików ---------- */
async function danePliki() {
  await stub("/_plik", { sciezka: "/srv/wspolne/umowa-najmu.txt", tresc: "Umowa najmu lokalu\nczynsz: 2000 zł\nkaucja: 4000 zł\n" });
  await stub("/_plik", { sciezka: "/srv/wspolne/notatka.md", tresc: "nic o pieniądzach\n" });
  await stub("/_plik", { sciezka: "/srv/materialy/raport-czynsz.txt", tresc: "raport\nczynsz za wrzesień\n" });
}
const wspolneTrasa = "#/pliki-wspolne";

async function scenariuszWspolnych(przegladarka) {
  await danePliki();
  const { kontekst, strona, bledy } = await otworz(przegladarka, wspolneTrasa);
  await strona.locator(".shared-files-katalog").first().waitFor({ timeout: 10000 });
  const tekst = await widokTekst(strona);
  wynik("wspólne: strona pokazuje katalogi z ustawień z liczbą plików, rozmiarem i limitem wysyłania", (await strona.locator(".shared-files-katalog").count()) === 2 && /Skrzynka plików/.test(tekst) && /Materiały nexusa/.test(tekst) && /Limit wysyłanego pliku: 5\sMiB/.test(tekst), tekst.slice(0, 400));
  const skrzynka = strona.locator(".shared-files-katalog", { hasText: "Skrzynka plików" });
  wynik("wspólne: karta katalogu ma liczby plików i przejście do eksploratora", /Pliki\s*2/.test(await skrzynka.innerText()) && (await skrzynka.getByRole("link", { name: "Przeglądaj" }).getAttribute("href")) === "#/serwer/danaco-server/pliki/%2Fsrv%2Fwspolne");
  // Szukanie po nazwie i treści.
  await strona.locator("#shared-files-search-tekst").fill("czynsz");
  await strona.locator("#shared-files-search-przycisk").click();
  await strona.locator(".shared-files-wynik").first().waitFor({ timeout: 8000 });
  const wyniki = await strona.locator(".shared-files-wyniki").first().innerText();
  wynik("wspólne: szukanie po nazwie i treści pokazuje pliki z fragmentami i numerem wiersza", /umowa-najmu\.txt/.test(wyniki) && /raport-czynsz\.txt/.test(wyniki) && /wiersz 2/.test(wyniki) && /czynsz: 2000 zł/.test(wyniki) && !/notatka\.md/.test(wyniki), wyniki.slice(0, 300));
  wynik("wspólne: wynik szukania zapisuje zapytanie w adresie", /\?q=czynsz/.test(await hash(strona)), await hash(strona));
  await strona.locator("#shared-files-search-tryb").selectOption("nazwa");
  await strona.locator("#shared-files-search-przycisk").click();
  await strona.waitForFunction(() => document.querySelectorAll(".shared-files-wynik").length === 1, null, { timeout: 8000 });
  wynik("wspólne: tryb „Tylko nazwa” pomija dopasowania w treści", /raport-czynsz\.txt/.test(await strona.locator(".shared-files-wyniki").first().innerText()));
  await strona.locator("#shared-files-search-tryb").selectOption("oba");
  await strona.locator("#shared-files-search-katalog").selectOption("skrzynka");
  await strona.locator("#shared-files-search-przycisk").click();
  await strona.waitForFunction(() => /umowa-najmu/.test(document.querySelector(".shared-files-wyniki")?.textContent || ""), null, { timeout: 8000 });
  const zawezone = await strona.locator(".shared-files-wyniki").first().innerText();
  wynik("wspólne: wybór katalogu zawęża szukanie", /umowa-najmu\.txt/.test(zawezone) && /panel=skrzynka/.test(await hash(strona)), zawezone.slice(0, 200) + " | " + (await hash(strona)));
  // Pobieranie i otwieranie.
  const pobranie = strona.waitForEvent("download", { timeout: 8000 });
  await strona.locator(".shared-files-wynik button", { hasText: "Pobierz" }).first().click();
  await pobranie;
  wynik("wspólne: pobranie pliku z wyników idzie jednorazowym linkiem eksploratora", (await licznik()).pobierany === "/srv/wspolne/umowa-najmu.txt");
  wynik("wspólne: wynik ma linki do eksploratora i edytora", (await strona.locator(".shared-files-wynik a.shared-files-wynik-nazwa").getAttribute("href")) === "#/serwer/danaco-server/pliki/%2Fsrv%2Fwspolne?plik=umowa-najmu.txt"
    && (await strona.locator(".shared-files-wynik a", { hasText: "Otwórz w edytorze" }).getAttribute("href")) === "#/serwer/danaco-server/edycja/%2Fsrv%2Fwspolne%2Fumowa-najmu.txt");
  // Ulubione.
  await strona.locator(".shared-files-wynik button", { hasText: "Do ulubionych" }).click();
  await strona.locator('.shared-files-wynik button[aria-pressed="true"]').first().waitFor({ timeout: 8000 });
  await strona.locator("#widok h2", { hasText: "Ulubione" }).waitFor();
  wynik("wspólne: dodanie do ulubionych zaznacza przycisk i dopisuje plik do listy ulubionych z rozmiarem", /umowa-najmu\.txt/.test(await strona.locator('[aria-label="Ulubione pliki"]').innerText()) && /Dodano do ulubionych/.test(await widokTekst(strona)));
  await wczytajOdNowa(strona, wspolneTrasa);
  await strona.locator('[aria-label="Ulubione pliki"]').waitFor({ timeout: 10000 });
  wynik("wspólne: ulubione przetrwały ponowne wczytanie strony (zapis w usłudze)", /umowa-najmu\.txt/.test(await strona.locator('[aria-label="Ulubione pliki"]').innerText()));
  await strona.locator('[aria-label="Ulubione pliki"] button[aria-pressed="true"]').click();
  await strona.waitForFunction(() => /Nie masz jeszcze ulubionych/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("wspólne: usunięcie z ulubionych opróżnia listę", true);
  // Wysyłanie z limitem.
  const wejscie = strona.locator('input[type=file][aria-label="Wybierz plik do wysłania do katalogu Skrzynka plików"]');
  await wejscie.setInputFiles({ name: "raport.txt", mimeType: "text/plain", buffer: Buffer.from("treść raportu") });
  await strona.waitForFunction(() => /Wysłano plik raport\.txt do katalogu Skrzynka plików/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  const wyslane = (await licznik()).wyslaneWspolne;
  wynik("wspólne: wysłanie pliku do katalogu idzie z identyfikatorem magazynu i bez nadpisywania, a liczba plików rośnie", wyslane.length === 1 && wyslane[0].id === "skrzynka" && wyslane[0].nadpisz === "0" && wyslane[0].katalog === "/srv/wspolne"
    && /Pliki\s*3/.test(await strona.locator(".shared-files-katalog", { hasText: "Skrzynka plików" }).innerText()), JSON.stringify(wyslane));
  await wejscie.setInputFiles({ name: "raport.txt", mimeType: "text/plain", buffer: Buffer.from("druga wersja") });
  await strona.waitForFunction(() => /już plik o nazwie raport\.txt/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("wspólne: istniejący plik nie jest nadpisywany, komunikat podaje wyjście", /nadpisywanie jest tu wyłączone/.test(await widokTekst(strona)));
  await wejscie.setInputFiles({ name: "wielki.bin", mimeType: "application/octet-stream", buffer: Buffer.alloc(5 * 1024 * 1024 + 1) });
  await strona.waitForFunction(() => /jest za duży do repozytorium plików\. Limit: 5\sMiB/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("wspólne: plik ponad limit jest odrzucany przed wysłaniem", (await licznik()).wyslaneWspolne.length === 2);
  wynik("wspólne: brak błędów skryptu i naruszeń polityki treści", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszWspolnychAdresIStany(przegladarka) {
  await danePliki();
  const { kontekst, strona, bledy } = await otworz(przegladarka, wspolneTrasa + "?q=czynsz&panel=skrzynka");
  await strona.locator(".shared-files-wynik").first().waitFor({ timeout: 10000 });
  wynik("wspólne: zapytanie z adresu (?q= i ?panel=) uruchamia szukanie i wypełnia formularz", (await strona.locator("#shared-files-search-tekst").inputValue()) === "czynsz" && (await strona.locator("#shared-files-search-katalog").inputValue()) === "skrzynka"
    && (await strona.locator(".shared-files-wynik").count()) === 1);
  await strona.locator("button", { hasText: "Wyczyść wyniki" }).click();
  wynik("wspólne: „Wyczyść wyniki” usuwa wyniki i parametry z adresu", (await strona.locator(".shared-files-wynik").count()) === 0 && !/q=/.test(await hash(strona)));
  await stub("/_ustaw", { wspolne_nexus: "niedostepny" });
  await wczytajOdNowa(strona, wspolneTrasa);
  await strona.locator(".shared-files-katalog", { hasText: "Materiały nexusa" }).waitFor({ timeout: 10000 });
  const nexus = strona.locator(".shared-files-katalog", { hasText: "Materiały nexusa" });
  const nexusTekst = await nexus.innerText();
  wynik("wspólne: niedostępny serwer katalogu pokazuje błąd tego katalogu, bez przycisku wysyłania, a drugi katalog działa", /Błąd odczytu/.test(nexusTekst) && /Brak połączenia SSH/.test(nexusTekst)
    && (await nexus.getByText("Wyślij plik").count()) === 0 && /Dostępny/.test(await strona.locator(".shared-files-katalog", { hasText: "Skrzynka plików" }).innerText()), nexusTekst.slice(0, 300));
  await stub("/_ustaw", { wspolne: "blad" });
  await wczytajOdNowa(strona, wspolneTrasa);
  await strona.locator("#widok button", { hasText: "Spróbuj ponownie" }).waitFor({ timeout: 10000 });
  wynik("wspólne: błąd odczytu przeglądu pokazuje komunikat i ponowienie", /Nie udało się odczytać repozytorium plików/.test(await widokTekst(strona)));
  await stub("/_ustaw", { wspolne: null, wspolne_nexus: null });
  await strona.locator("#widok button", { hasText: "Spróbuj ponownie" }).click();
  await strona.locator(".shared-files-katalog").first().waitFor({ timeout: 10000 });
  wynik("wspólne: po ponowieniu strona się wczytuje", (await strona.locator(".shared-files-katalog").count()) === 2);
  await stub("/_ustaw", { wspolne: "pusty" });
  await wczytajOdNowa(strona, wspolneTrasa);
  await strona.waitForFunction(() => /nie ma żadnego katalogu repozytorium plików/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("wspólne: brak katalogów w ustawieniach daje stan pusty z nazwą pola", /pliki_wspolne\.katalogi/.test(await widokTekst(strona)) && (await strona.locator("#shared-files-search-tekst").count()) === 0);
  wynik("wspólne: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Telefon i dostępność ---------- */
async function scenariuszTelefonuIDostepnosci(przegladarka) {
  await danePliki();
  const axe = zrodloAxe();
  for (const szerokosc of [1366, 400]) {
    const edytor = await otworz(przegladarka, edycja("/etc/hosts"), { szerokosc });
    let { kontekst, strona, bledy } = edytor;
    await poleEdytora(strona).waitFor({ timeout: 10000 });
    await wpisz(strona, "127.0.0.1 localhost\n10.77.0.3 trzeci\n");
    wynik(`edytor ${szerokosc} px: bez przewijania strony w poziomie`, await bezNadmiaru(strona));
    wynik(`edytor ${szerokosc} px: przyciski kart i paska mają co najmniej 44 px wysokości`, await strona.evaluate(() => [...document.querySelectorAll(".file-editor-tab a, .file-editor-tab-close")].every((e) => e.getBoundingClientRect().height >= 43)));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe, "#widok");
      wynik(`edytor ${szerokosc} px: dostępność widoku edycji`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await zrzut(strona, "edytor-" + szerokosc);
    await strona.keyboard.press("Control+s");
    await strona.locator(OKNO + "[open] #file-save-password").waitFor({ timeout: 8000 });
    wynik(`okno zapisu ${szerokosc} px: mieści się w szerokości i wysokości ekranu`, await strona.locator(OKNO).evaluate((o) => { const r = o.getBoundingClientRect(); return r.left >= -1 && r.right <= window.innerWidth + 1 && r.top >= -1 && r.bottom <= window.innerHeight + 1; }));
    wynik(`okno zapisu ${szerokosc} px: przyciski w stopce są widoczne na ekranie bez przewijania strony`, await strona.locator(OKNO + " .window-stopka button").evaluateAll((b) => b.length >= 2 && b.every((x) => { const r = x.getBoundingClientRect(); return r.top >= 0 && r.bottom <= window.innerHeight; })));
    if (szerokosc === 400) wynik("okno zapisu 400 px: przyciski mają co najmniej 44 px wysokości", await strona.locator(OKNO + " button").evaluateAll((b) => b.filter((x) => x.offsetParent).every((x) => x.getBoundingClientRect().height >= 43)));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe, OKNO);
      wynik(`okno zapisu ${szerokosc} px: dostępność`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await zrzut(strona, "okno-zapisu-" + szerokosc);
    wynik(`edytor ${szerokosc} px: brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
    ({ kontekst, strona, bledy } = await otworz(przegladarka, wspolneTrasa, { szerokosc }));
    await strona.locator(".shared-files-katalog").first().waitFor({ timeout: 10000 });
    await strona.locator("#shared-files-search-tekst").fill("czynsz");
    await strona.locator("#shared-files-search-przycisk").click();
    await strona.locator(".shared-files-wynik").first().waitFor({ timeout: 8000 });
    wynik(`repozytorium ${szerokosc} px: bez przewijania strony w poziomie`, await bezNadmiaru(strona));
    if (szerokosc === 400) {
      const niskie = await strona.locator("#widok .content-strony button, #widok .content-strony .button, #widok .content-strony select, #widok .content-strony input:not([hidden])").evaluateAll((b) => b.filter((x) => x.offsetParent && x.getBoundingClientRect().height < 43).map((x) => x.tagName + ":" + (x.textContent || x.id).trim().slice(0, 20) + ":" + Math.round(x.getBoundingClientRect().height)));
      wynik("repozytorium 400 px: przyciski i pola mają co najmniej 44 px wysokości", niskie.length === 0, niskie.join(", "));
    }
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe, "#widok");
      wynik(`repozytorium ${szerokosc} px: dostępność`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await zrzut(strona, "repozytorium-" + szerokosc);
    wynik(`telefon ${szerokosc} px: brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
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
    const wszystkie = { scenariuszKart, scenariuszTrybuOdczytu, scenariuszZapisu, scenariuszHasla, scenariuszFormatowania, scenariuszZmianyNaDysku, scenariuszWspolnych, scenariuszWspolnychAdresIStany, scenariuszTelefonuIDostepnosci };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", dziennik: null, edytor: null, edytor_stan: null, edytor_suma: null, edytor_sprawdzanie_s: null, wspolne: null, wspolne_nexus: null });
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
