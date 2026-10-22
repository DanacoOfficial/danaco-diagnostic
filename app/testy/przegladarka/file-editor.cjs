// Scenariusze edytora plików i repozytorium plików w prawdziwej przeglądarce na serwerze próbnym API: karty otwartych plików na page-tabs (`?karta=`), tryb tylko do odczytu,
// zapis w oknie potwierdzenia (różnice, kopia w koszu, suma, hasło dla plików chronionych, zgoda na brak kopii), formatowanie JSON i YAML, wykrycie zmiany
// pliku na dysku w trakcie edycji, repozytorium plików (katalogi, szukanie po nazwie i treści, ulubione, wysyłanie z limitem, stany błędu i pusty),
// telefon 400 px i axe-core. Każdy scenariusz otwiera własną kartę, a serwer próbny jest zerowany przed każdym. Selektory po atrybutach data-*.
// Uruchomienie: node file-editor.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./kolejka.cjs");
const { dtKlikAkcje } = require("./data-table-pomoc.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const SERWER = "danaco-nexus";
const HASLO = "haslo-testowe-1234";
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const OKNO = "#okno-potwierdzenia";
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
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "file-editor-" + nazwa + ".png"), fullPage: false });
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
async function doczekaj(warunek, ms = 8000) {
  const koniec = Date.now() + ms;
  let spelniony = await warunek();
  while (!spelniony && Date.now() < koniec) {
    await pauza(100);
    spelniony = await warunek();
  }
  return spelniony;
}
const przejdz = (strona, hash) => strona.evaluate((h) => { location.hash = h; }, hash);
const edycja = (sciezka) => "#/serwer/" + SERWER + "/edycja/" + encodeURIComponent(sciezka);
const hash = async (strona) => decodeURIComponent(await strona.evaluate(() => location.hash));
const poleEdytora = (strona) => strona.locator(".cm-content");
const trescEdytora = (strona) => strona.locator(".cm-line").evaluateAll((wiersze) => wiersze.map((w) => w.textContent).join("\n"));
const stanEdytora = (strona) => strona.locator(".edytor-stan").innerText();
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
// Szkielet strony: akcja główna „Zapisz”, „Więcej ▾” (formatowanie, pobranie, karty), karty plików na page-tabs.
const przyciskZapisu = (strona) => strona.locator('.naglowek-strony-akcje [data-akcja="save-file"]');
const karty = (strona) => strona.locator(".page-tabs-tab");
async function zMenuStrony(strona, akcja) {
  const pozycja = strona.locator('.naglowek-strony-akcje .action-menu-item[data-akcja="' + akcja + '"]');
  // Menu mogło zostać otwarte wcześniejszym krokiem: kliknięcie przycisku zamknęłoby je, więc otwieramy tylko zamknięte.
  if (!(await pozycja.isVisible())) await strona.locator('.naglowek-strony-akcje [data-akcja="more"]').click();
  await pozycja.click();
}
const menuStrony = async (strona) => {
  await strona.locator('.naglowek-strony-akcje [data-akcja="more"]').click();
  const pozycje = await strona.locator(".naglowek-strony-akcje .action-menu-item").evaluateAll((p) => p.map((x) => x.getAttribute("data-akcja")));
  await strona.keyboard.press("Escape");
  return pozycje;
};
// Okno zapisu to klocek confirm: czeka na otwarcie, hasło tylko dla plików chronionych (pole w treści okna), potwierdza i czeka na zamknięcie.
const czekajNaOknoZapisu = (strona) => strona.locator(OKNO + "[open]").waitFor({ timeout: 8000 });
const trescOkna = async (strona) => (await strona.locator(OKNO).innerText()).replace(/\s+/g, " ");
const anulujOkno = async (strona) => {
  await strona.locator(OKNO + ' [data-akcja="confirm-cancel"]').click();
  await strona.locator(OKNO + ":not([open])").waitFor({ state: "attached", timeout: 4000 });
};
async function potwierdz(strona, haslo) {
  await czekajNaOknoZapisu(strona);
  if (haslo !== null && (await strona.locator(OKNO + " #file-save-password").count())) await strona.locator(OKNO + " #file-save-password").fill(haslo || HASLO);
  await strona.locator(OKNO + ' [data-akcja="confirm"]').click();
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

/* ---------- Karty otwartych plików (page-tabs) ---------- */
async function scenariuszKart(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/serwer/" + SERWER + "/pliki/" + encodeURIComponent("/etc"));
  await strona.locator(".data-table-row").first().waitFor({ timeout: 8000 });
  await strona.locator('.data-table-row[data-row="hosts"] [data-akcja="more"]').click();
  await strona.locator('.data-table-row[data-row="hosts"] .action-menu-item[data-akcja="edit"]').click();
  await poleEdytora(strona).waitFor({ timeout: 10000 });
  await karty(strona).first().waitFor({ timeout: 4000 });
  await strona.waitForFunction(() => /\?karta=hosts-[a-z0-9]+$/.test(decodeURIComponent(location.hash)), null, { timeout: 4000 });
  wynik("karty: otwarcie z eksploratora dopisuje do adresu ?karta= i pokazuje jedną kartę", (await karty(strona).count()) === 1 && /\/edycja\/\/etc\/hosts\?karta=hosts-[a-z0-9]+$/.test(await hash(strona)), await hash(strona));
  wynik("karty: aktywna karta ma aria-current i nazwę pliku", (await strona.locator('.page-tabs-tab[aria-current="page"]').innerText()).trim() === "hosts");
  wynik("karty: karty to nawigacja page-tabs w szkielecie strony", (await strona.locator(".naglowek-strony-karty nav.page-tabs").count()) === 1 && (await strona.locator("nav.page-tabs").getAttribute("aria-label")) === "Otwarte pliki");
  await przejdz(strona, edycja("/etc/caddy/Caddyfile"));
  await strona.waitForFunction(() => document.querySelectorAll(".page-tabs-tab").length === 2, null, { timeout: 8000 });
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  wynik("karty: drugi plik dopisuje drugą kartę, pierwsza zostaje", (await karty(strona).allInnerTexts()).map((t) => t.trim()).join(",") === "hosts,Caddyfile");
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("# moj dopisek");
  await strona.locator('.page-tabs-tab[data-karta^="hosts"]').click();
  await strona.waitForFunction(() => /\/edycja\/\/etc\/hosts/.test(decodeURIComponent(location.hash)), null, { timeout: 8000 });
  await czekajNaTresc(strona, (t) => /localhost/.test(t));
  wynik("karty: przejście na inną kartę z niezapisanymi zmianami nie pyta", (await strona.locator("#okno-edytora[open]").count()) === 0 && (await trescEdytora(strona)) === "127.0.0.1 localhost\n");
  const znacznik = await strona.locator('.page-tabs-tab[data-karta^="caddyfile"]').innerText();
  wynik("karty: karta z niezapisanymi zmianami ma znacznik ● i opis w podpowiedzi", /●/.test(znacznik) && /niezapisane zmiany/.test((await strona.locator('.page-tabs-tab[data-karta^="caddyfile"]').getAttribute("data-opis")) || ""), znacznik);
  await strona.locator('.page-tabs-tab[data-karta^="caddyfile"]').click();
  await czekajNaTresc(strona, (t) => /# moj dopisek/.test(t));
  wynik("karty: powrót do karty przywraca niezapisane zmiany i mówi o tym", /Przywrócono niezapisane zmiany z tej karty/.test(await widokTekst(strona)) && (await strona.locator(".edytor-niezapisane").count()) === 1);
  await zrzut(strona, "karty-1366");
  // „Zamknij pozostałe”: zamknięcie karty z niezapisanymi zmianami (hosts nie ma szkicu, więc bez pytania), potem zamknięcie aktywnej karty ze zmianami.
  wynik("karty: menu „Więcej” ma zamknięcie karty i pozostałych (są dwie karty)", (await menuStrony(strona)).includes("close-tab") && (await menuStrony(strona)).includes("close-others"));
  await zMenuStrony(strona, "close-others");
  await strona.waitForFunction(() => document.querySelectorAll(".page-tabs-tab").length === 1, null, { timeout: 4000 });
  wynik("karty: „Zamknij pozostałe” zostawia tylko aktywną kartę", (await karty(strona).allInnerTexts()).map((t) => t.replace(/[●\s]/g, "")).join(",") === "Caddyfile");
  wynik("karty: przy jednej karcie nie ma „Zamknij pozostałe”", !(await menuStrony(strona)).includes("close-others"));
  await zMenuStrony(strona, "close-tab");
  await strona.locator("#okno-edytora[open]").waitFor({ timeout: 4000 });
  wynik("karty: zamknięcie aktywnej karty ze zmianami pyta o decyzję", /Masz niezapisane zmiany/.test(await strona.locator("#okno-edytora").innerText()));
  await strona.locator("#okno-edytora button", { hasText: "Odrzuć zmiany" }).click();
  await strona.locator(".data-table-row").first().waitFor({ timeout: 8000 });
  wynik("karty: po odrzuceniu ostatniej karty wraca eksplorator katalogu pliku", /\/pliki\/\/etc\/caddy$/.test(await hash(strona)), await hash(strona));
  await przejdz(strona, edycja("/etc/hosts"));
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  wynik("karty: lista kart po zamknięciu wszystkich zaczyna od nowa", (await karty(strona).count()) === 1);
  // Karta ze szkicem zamykana przez „Zamknij pozostałe”: jedno okno potwierdzenia.
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("# szkic");
  await przejdz(strona, edycja("/etc/caddy/Caddyfile"));
  await strona.waitForFunction(() => document.querySelectorAll(".page-tabs-tab").length === 2, null, { timeout: 8000 });
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  await zMenuStrony(strona, "close-others");
  await czekajNaOknoZapisu(strona);
  wynik("karty: pozostałe karty z niezapisanymi zmianami zamykają się po potwierdzeniu w oknie", /Zamknąć pozostałe karty\?/i.test(await trescOkna(strona)) && /hosts/.test(await trescOkna(strona)), (await trescOkna(strona)).slice(0, 300));
  await anulujOkno(strona);
  wynik("karty: „Anuluj” zostawia obie karty", (await karty(strona).count()) === 2);
  wynik("karty: brak błędów skryptu i naruszeń polityki treści", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Tryb tylko do odczytu ---------- */
async function scenariuszTrybuOdczytu(przegladarka) {
  await stub("/_plik", { sciezka: "/etc/tylko-odczyt.conf", tresc: "a = 1\n" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, edycja("/etc/tylko-odczyt.conf"));
  await poleEdytora(strona).waitFor({ timeout: 10000 });
  const tekst = await widokTekst(strona);
  const menu = await menuStrony(strona);
  wynik("odczyt: plik bez prawa zapisu ma plakietkę, powód i brak akcji zapisu oraz formatowania", (await strona.locator(".file-editor-badge-readonly").count()) === 1 && /prawa tylko do odczytu/.test(tekst) && (await przyciskZapisu(strona).count()) === 0 && !menu.includes("format-file"), tekst.slice(0, 300) + JSON.stringify(menu));
  await poleEdytora(strona).click();
  await strona.keyboard.type("zmiana");
  await strona.keyboard.press("Control+s");
  wynik("odczyt: wpisywanie i Ctrl+S nic nie zmieniają ani nie otwierają zapisu", (await trescEdytora(strona)) === "a = 1\n" && (await strona.locator(OKNO + "[open]").count()) === 0 && !((await licznik()).edytor || {}).zapisz);
  wynik("odczyt: Właściwości w menu prowadzą do panelu pliku na liście katalogu", menu.includes("file-properties")
    && (await strona.locator('.naglowek-strony-akcje [data-akcja="more"]').click().then(() => strona.locator('.action-menu-item[data-akcja="file-properties"]').getAttribute("href"))) === "#/serwer/danaco-nexus/pliki/%2Fetc?panel=tylko-odczyt.conf");
  await strona.keyboard.press("Escape");
  await stub("/_plik", { sciezka: "/srv/ro/plik.txt", tresc: "x\n" });
  await otworzPlik(strona, "/srv/ro/plik.txt");
  wynik("odczyt: system plików tylko do odczytu zgłasza powód", /zamontowany tylko do odczytu/.test(await widokTekst(strona)));
  await stub("/_ustaw", { edytor_stan: "blad" });
  await stub("/_plik", { sciezka: "/srv/dane/inny.txt", tresc: "y\n" });
  await otworzPlik(strona, "/srv/dane/inny.txt");
  wynik("odczyt: gdy serwer nie zna nowych operacji, edytor nie pozwala zapisać i podaje powód", /starsza wersja programu/.test(await widokTekst(strona)) && (await przyciskZapisu(strona).count()) === 0);
  wynik("odczyt: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Okno zapisu: różnice, ryzyko, kopia w koszu, suma ---------- */
async function scenariuszZapisu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, edycja("/srv/dane/notatki.txt"));
  await poleEdytora(strona).waitFor({ timeout: 10000 });
  wynik("zapis: plik poza /etc nie jest chroniony hasłem", (await strona.locator(".file-editor-badge-protected").count()) === 0);
  wynik("zapis: akcja główna szkieletu to „Zapisz”", /zapisz/i.test(await przyciskZapisu(strona).innerText()));
  await wpisz(strona, "n\nnowy wiersz\n");
  await przyciskZapisu(strona).click();
  await czekajNaOknoZapisu(strona);
  const okno = await trescOkna(strona);
  wynik("zapis: „Zapisz” otwiera okno potwierdzenia z różnicami, kopią w koszu i sumą", /Zapisać zmiany w pliku notatki\.txt\?/i.test(okno) && /\+1/.test(okno) && /trafi do kosza/.test(okno) && /Suma po zapisie/i.test(okno) && /Ryzyko niskie/i.test(okno) && /Czy da się cofnąć Tak/i.test(okno), okno.slice(0, 500));
  wynik("zapis: różnice w oknie pokazują dodany wiersz z oznaczeniem dla czytnika", (await strona.locator(OKNO + ' [data-confirm="diff"] .roznice-wiersz-dodany').count()) === 1 && /dodany wiersz/.test(await strona.locator(OKNO + " .roznice-wiersz-dodany").innerText()));
  wynik("zapis: okno ma podgląd „było → będzie” rozmiaru i przycisk „Zapisz”", (await strona.locator(OKNO + ' [data-confirm="preview"]').count()) === 1 && (await strona.locator(OKNO + ' [data-akcja="confirm"]').innerText()).trim().toLowerCase() === "zapisz");
  wynik("zapis: bez hasła przy pliku niechronionym, plik jeszcze nie zapisany", (await strona.locator("#file-save-password").count()) === 0 && !((await licznik()).zapis));
  await zrzut(strona, "zapis-1366");
  await anulujOkno(strona);
  wynik("zapis: anulowanie zostawia zmiany w edytorze i niczego nie wysyła", !((await licznik()).zapis) && (await strona.locator(".edytor-niezapisane").count()) === 1);
  await przyciskZapisu(strona).click();
  await potwierdz(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  const widok = await widokTekst(strona);
  const l = await licznik();
  wynik("zapis: po potwierdzeniu plik jest zapisany z wersją, a suma po zapisie zgodna", l.zapis.sciezka === "/srv/dane/notatki.txt" && l.zapis.tresc === "n\nnowy wiersz\n" && l.zapis.zmieniono_ns === "1" && /Suma SHA-256 po zapisie zgodna z zatwierdzoną treścią \([0-9a-f]{12}…\)/.test(widok), widok.slice(0, 300));
  wynik("zapis: komunikat podaje poprzednią wersję w koszu i link do kosza", /notatki\.txt\.poprzednia-20261021-123045/.test(widok) && (await strona.locator('#widok a[href$="/kosz"]').count()) === 1);
  wynik("zapis: plakietka niezapisanych zmian znika", (await strona.locator(".edytor-niezapisane").count()) === 0);
  await strona.locator('#widok [data-akcja="file-history"]').click();
  await strona.locator('[data-detail-panel="pliki"]').waitFor({ timeout: 8000 });
  wynik("zapis: Historia pliku otwiera panel Właściwości pliku na liście katalogu", /notatki\.txt/.test(await strona.locator(".detail-panel-title").innerText()) && (await hash(strona)).includes("?panel=notatki.txt"), await hash(strona));
  await przejdz(strona, edycja("/srv/dane/notatki.txt"));
  await poleEdytora(strona).waitFor({ timeout: 10000 });
  // Treść identyczna z plikiem: podgląd nie daje tokenu, więc nie ma czego zapisywać i okno się nie otwiera.
  await przyciskZapisu(strona).click();
  await strona.waitForFunction(() => /taka sama/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("zapis: treść taka sama jak na serwerze nie otwiera okna zapisu i mówi, że nie ma czego zapisywać", (await strona.locator(OKNO + "[open]").count()) === 0);
  // Serwer bez kosza: zapis tylko po wyraźnym przycisku „Zapisz bez kopii”.
  await stub("/_plik", { sciezka: "/srv/bezkosza/plik.txt", tresc: "stary\n" });
  await otworzPlik(strona, "/srv/bezkosza/plik.txt");
  await wpisz(strona, "nowy\n");
  await strona.keyboard.press("Control+s");
  await czekajNaOknoZapisu(strona);
  const bezKosza = await trescOkna(strona);
  wynik("zapis: bez kosza dla pliku okno ostrzega, ma czerwony przycisk „Zapisz bez kopii” i mówi, że nie da się cofnąć", /nie zostanie zachowana/.test(bezKosza) && /Czy da się cofnąć Nie/i.test(bezKosza) && (await strona.locator(OKNO + ' [data-akcja="confirm"]').innerText()).trim().toLowerCase() === "zapisz bez kopii"
    && /przycisk-niebezpieczny/.test((await strona.locator(OKNO + ' [data-akcja="confirm"]').getAttribute("class")) || ""), bezKosza.slice(0, 400));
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
  wynik("zapis: niezgodna suma po zapisie jest zgłoszona jako błąd, nie sukces", (await strona.locator("#widok .pole-blad").count()) >= 1);
  wynik("zapis: brak błędów skryptu i naruszeń polityki treści", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Hasło dla plików chronionych (pole w oknie potwierdzenia) ---------- */
async function scenariuszHasla(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, edycja("/etc/hosts"));
  await poleEdytora(strona).waitFor({ timeout: 10000 });
  wynik("hasło: plik w /etc ma plakietkę „Chroniony hasłem”", (await strona.locator(".file-editor-badge-protected").count()) === 1 && /wymaga ponownego podania hasła/.test(await widokTekst(strona)));
  await wpisz(strona, "127.0.0.1 localhost\n10.77.0.2 nexus\n");
  await strona.keyboard.press("Control+s");
  await czekajNaOknoZapisu(strona);
  wynik("hasło: okno zapisu ma pole hasła i ryzyko wysokie", (await strona.locator(OKNO + ' [data-confirm="password"] input#file-save-password').count()) === 1 && /Ryzyko wysokie/i.test(await trescOkna(strona)));
  await strona.locator(OKNO + ' [data-akcja="confirm"]').click();
  await strona.locator(OKNO + ' [data-confirm="error"]', { hasText: "Wpisz hasło" }).waitFor({ timeout: 8000 });
  wynik("hasło: zatwierdzenie bez hasła zostaje w oknie z podpowiedzią i niczego nie wysyła", !((await licznik()).zapis));
  await strona.locator(OKNO + " #file-save-password").fill("zle");
  await strona.locator(OKNO + ' [data-akcja="confirm"]').click();
  await strona.locator(OKNO + ' [data-confirm="error"]', { hasText: "Nieprawidłowe hasło" }).waitFor({ timeout: 8000 });
  wynik("hasło: błędne hasło nie zapisuje, okno zostaje, pole hasła jest puste", !((await licznik()).zapis) && (await strona.locator(OKNO + " #file-save-password").inputValue()) === "");
  await strona.locator(OKNO + " #file-save-password").fill(HASLO);
  await strona.locator(OKNO + ' [data-akcja="confirm"]').click();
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
  await zMenuStrony(strona, "format-file");
  await strona.waitForFunction(() => /Sformatowano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("format: JSON jest formatowany z wcięciem, zmiana cofalna i oznaczona jako niezapisana", (await trescEdytora(strona)) === "{\n  \"b\": 1,\n  \"a\": [\n    1,\n    2\n  ]\n}\n" && (await strona.locator(".edytor-niezapisane").count()) === 1);
  await strona.locator(".edytor-narzedzia button", { hasText: "Cofnij" }).click();
  wynik("format: Cofnij przywraca treść sprzed formatowania", (await trescEdytora(strona)) === "{\"b\":1,\"a\":[1,2]}");
  await strona.locator(".edytor-narzedzia button", { hasText: "Ponów" }).click();
  await zMenuStrony(strona, "format-file");
  await strona.waitForFunction(() => /już sformatowany/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("format: ponowne formatowanie mówi, że plik jest już sformatowany", true);
  await strona.keyboard.press("Control+s");
  await czekajNaOknoZapisu(strona);
  wynik("format: okno zapisu pokazuje różnice po formatowaniu i poprawną składnię", /Składnia \(json\) jest poprawna/.test(await trescOkna(strona)) && (await strona.locator(OKNO + " .roznice-wiersz-dodany").count()) >= 6);
  await anulujOkno(strona);
  await otworzPlik(strona, "/srv/dane/zly.json");
  await zMenuStrony(strona, "format-file");
  await strona.locator('#widok [data-akcja="file-goto-line"]').waitFor({ timeout: 8000 });
  const blad = await widokTekst(strona);
  wynik("format: błąd składni JSON podaje miejsce i nie zmienia pliku", /Nie można sformatować/.test(blad) && /wiersz \d+/.test(blad) && (await trescEdytora(strona)) === "{\n  \"a\": 1,\n}\n" && (await strona.locator(".edytor-niezapisane").count()) === 0, blad.slice(0, 300));
  await strona.locator('#widok [data-akcja="file-goto-line"]').click();
  wynik("format: „Przejdź do wiersza” ustawia kursor w wierszu błędu", /Wiersz [23],/.test(await stanEdytora(strona)), await stanEdytora(strona));
  await strona.keyboard.press("Control+s");
  await strona.waitForFunction(() => /składni/i.test(document.querySelector("#widok").textContent + (document.querySelector("#okno-potwierdzenia") || {}).textContent), null, { timeout: 8000 }).catch(() => null);
  if (await strona.locator(OKNO + "[open]").count()) {
    wynik("format: okno zapisu pliku ze złą składnią pokazuje błąd kontroli", (await strona.locator(OKNO + ' [data-confirm="syntax-error"]').count()) === 1, (await trescOkna(strona)).slice(0, 300));
    await anulujOkno(strona);
  }
  await otworzPlik(strona, "/srv/dane/u.yml");
  await zMenuStrony(strona, "format-file");
  await strona.waitForFunction(() => /Sformatowano \(YAML\)/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("format: YAML traci tylko zbędne spacje i puste wiersze na końcu", (await trescEdytora(strona)) === "a: 1\nb:  [1, 2]\n", JSON.stringify(await trescEdytora(strona)));
  await otworzPlik(strona, "/srv/dane/p.toml");
  wynik("format: dla innych rodzajów plików nie ma pozycji formatowania w menu", !(await menuStrony(strona)).includes("format-file"));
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
  await strona.locator('#widok [data-akcja="file-keep-mine"]').waitFor({ timeout: 20000 });
  const tekst = await widokTekst(strona);
  wynik("dysk: zmiana pliku przy niezapisanych zmianach pokazuje ostrzeżenie z wyborem i nie rusza treści", /Plik zmienił się na serwerze podczas edycji, a Ty masz niezapisane zmiany/.test(tekst) && /moje/.test(await trescEdytora(strona))
    && (await strona.locator('#widok [data-akcja="file-load-server"]').count()) === 1);
  await zrzut(strona, "zmiana-dysk-1366");
  await strona.locator('#widok [data-akcja="file-keep-mine"]').click();
  wynik("dysk: „Zachowaj moje zmiany” zamyka ostrzeżenie", (await strona.locator('#widok [data-akcja="file-keep-mine"]').count()) === 0);
  await strona.keyboard.press("Control+s");
  await czekajNaOknoZapisu(strona);
  wynik("dysk: zapis po zmianie na dysku kończy się oknem konfliktu z „Porównaj i zapisz”, a nie po cichu nadpisanym plikiem", /Plik zmienił się na serwerze/i.test(await trescOkna(strona)) && (await strona.locator(OKNO + ' [data-akcja="confirm"]').innerText()).trim().toLowerCase() === "porównaj i zapisz" && !((await licznik()).zapis));
  await zrzut(strona, "konflikt-1366");
  await anulujOkno(strona);
  wynik("dysk: po anulowaniu konfliktu na stronie zostają wybory „Wczytaj wersję z serwera” i „Porównaj i nadpisz”", (await strona.locator('#widok [data-akcja="file-load-server"]').count()) === 1 && (await strona.locator('#widok [data-akcja="file-compare-overwrite"]').count()) === 1);
  await strona.locator('#widok [data-akcja="file-load-server"]').click();
  await strona.waitForFunction(() => /Wczytano wersję z serwera/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("dysk: wczytanie wersji z serwera zastępuje treść", (await trescEdytora(strona)) === "druga zmiana z zewnątrz\n");
  // Porównanie i świadome nadpisanie: zmiana lokalna, kolejna zmiana na dysku, zapis z drugim potwierdzeniem.
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("moje2");
  await stub("/_plik", { sciezka: "/srv/dane/notatki.txt", tresc: "trzecia zmiana z zewnątrz\n" });
  await strona.keyboard.press("Control+s");
  await czekajNaOknoZapisu(strona);
  await strona.locator(OKNO + ' [data-akcja="confirm"]').click();
  await strona.waitForFunction(() => /Zapisać zmiany w pliku notatki\.txt\?/i.test((document.querySelector("#okno-potwierdzenia") || {}).textContent || "") && /nadpisze zmiany/.test((document.querySelector("#okno-potwierdzenia") || {}).textContent || ""), null, { timeout: 8000 });
  wynik("dysk: „Porównaj i zapisz” pokazuje okno zapisu z ostrzeżeniem o nadpisaniu cudzych zmian", /Ryzyko wysokie/i.test(await trescOkna(strona)) && !((await licznik()).zapis));
  await potwierdz(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("dysk: po drugim potwierdzeniu plik jest zapisany z nową wersją", /moje2/.test((await licznik()).zapis.tresc));
  wynik("dysk: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Repozytorium plików: data-table (katalogi, wyniki z rozwijanym wierszem, ulubione) ---------- */
async function danePliki() {
  await stub("/_plik", { sciezka: "/srv/wspolne/umowa-najmu.txt", tresc: "Umowa najmu lokalu\nczynsz: 2000 zł\nkaucja: 4000 zł\n" });
  await stub("/_plik", { sciezka: "/srv/wspolne/notatka.md", tresc: "nic o pieniądzach\n" });
  await stub("/_plik", { sciezka: "/srv/materialy/raport-czynsz.txt", tresc: "raport\nczynsz za wrzesień\n" });
}
const wspolneTrasa = "#/pliki-wspolne";
const wierszeWspolnych = (strona, sekcja) => strona.locator('[data-shared="' + sekcja + '"] .data-table-row');
const nazwyWspolnych = (strona, sekcja) => wierszeWspolnych(strona, sekcja).evaluateAll((w) => w.map((x) => x.getAttribute("data-row")));
const szukajWspolnych = async (strona) => { await strona.locator('[data-akcja="shared-search"]').click(); };
async function wysylanieWspolnych(strona, katalogId, plikDoWyslania) {
  const wiersz = strona.locator('.data-table-row[data-row="' + katalogId + '"]');
  await wiersz.locator('[data-akcja="more"]').click();
  const [wybor] = await Promise.all([strona.waitForEvent("filechooser", { timeout: 8000 }), wiersz.locator('.action-menu-item[data-akcja="upload"]').click()]);
  await wybor.setFiles(plikDoWyslania);
}

async function scenariuszWspolnych(przegladarka) {
  await danePliki();
  const { kontekst, strona, bledy } = await otworz(przegladarka, wspolneTrasa);
  await strona.locator('[data-shared="page"] .data-table-row').first().waitFor({ timeout: 10000 });
  const tekst = await widokTekst(strona);
  wynik("wspólne: strona pokazuje katalogi z ustawień w tabeli, z limitem wysyłania", (await wierszeWspolnych(strona, "page").count()) >= 2 && /Skrzynka plików/.test(tekst) && /Materiały nexusa/.test(tekst) && /Limit wysyłanego pliku: 5\sMiB/.test(tekst), tekst.slice(0, 400));
  const skrzynka = strona.locator('.data-table-row[data-row="skrzynka"]');
  wynik("wspólne: wiersz katalogu ma stan, serwer i liczby plików oraz przejście do eksploratora", /Dostępny/.test(await skrzynka.innerText()) && /danaco-server/.test(await skrzynka.innerText()) && (await skrzynka.locator('[data-shared="browse"]').getAttribute("href")) === "#/serwer/danaco-server/pliki/%2Fsrv%2Fwspolne", (await skrzynka.innerText()).replace(/\s+/g, " "));
  wynik("wspólne: akcja główna szkieletu to „Szukaj”, „Więcej ▾” ma wysyłanie do każdego katalogu", /szukaj/i.test(await strona.locator('.naglowek-strony-akcje [data-akcja="shared-focus-search"]').innerText())
    && (await (async () => { await strona.locator('.naglowek-strony-akcje [data-akcja="more"]').click(); const p = await strona.locator(".naglowek-strony-akcje .action-menu-item").evaluateAll((x) => x.map((y) => y.textContent.trim())); await strona.keyboard.press("Escape"); return p.length === 2 && p.every((x) => /^Wyślij do: /.test(x)); })()));
  await zrzut(strona, "repozytorium-1366");
  // Szukanie po nazwie i treści: wyniki w tabeli, fragmenty w rozwijanym wierszu.
  await strona.locator("#shared-files-search-tekst").fill("czynsz");
  await szukajWspolnych(strona);
  await strona.locator('[data-shared="results"] .data-table-row').first().waitFor({ timeout: 8000 });
  const wyniki = await strona.locator('[data-shared="results"]').innerText();
  wynik("wspólne: szukanie po nazwie i treści pokazuje oba pliki, bez pliku bez dopasowania", /umowa-najmu\.txt/.test(wyniki) && /raport-czynsz\.txt/.test(wyniki) && !/notatka\.md/.test(wyniki), wyniki.slice(0, 300));
  await strona.locator('[data-shared="results"] .data-table-row[data-row$="umowa-najmu.txt"] [data-akcja="table-toggle"]').click();
  await strona.locator('[data-shared="results"] .data-table-detail').waitFor({ timeout: 8000 });
  wynik("wspólne: rozwinięty wiersz pokazuje fragment z numerem wiersza", /wiersz 2/.test(await strona.locator('[data-shared="results"] .data-table-detail').innerText()) && /czynsz: 2000 zł/.test(await strona.locator('[data-shared="results"] .data-table-detail').innerText()));
  wynik("wspólne: wynik szukania zapisuje zapytanie w adresie", /\?q=czynsz/.test(await hash(strona)), await hash(strona));
  await strona.locator("#shared-files-search-tryb").selectOption("nazwa");
  await szukajWspolnych(strona);
  await strona.waitForFunction(() => document.querySelectorAll('[data-shared="results"] .data-table-row').length === 1, null, { timeout: 8000 });
  wynik("wspólne: tryb „Tylko nazwa” pomija dopasowania w treści", /raport-czynsz\.txt/.test(await strona.locator('[data-shared="results"]').innerText()));
  await strona.locator("#shared-files-search-tryb").selectOption("oba");
  await strona.locator("#shared-files-search-katalog").selectOption("skrzynka");
  await szukajWspolnych(strona);
  await strona.waitForFunction(() => /umowa-najmu/.test((document.querySelector('[data-shared="results"]') || {}).textContent || ""), null, { timeout: 8000 });
  wynik("wspólne: wybór katalogu zawęża szukanie", /umowa-najmu\.txt/.test(await strona.locator('[data-shared="results"]').innerText()) && /panel=skrzynka/.test(await hash(strona)), await hash(strona));
  // Pobieranie i otwieranie.
  const wynikWiersz = strona.locator('[data-shared="results"] .data-table-row').first();
  const pobranie = strona.waitForEvent("download", { timeout: 8000 });
  await wynikWiersz.locator('[data-akcja="more"]').click();
  await wynikWiersz.locator('.action-menu-item[data-akcja="download"]').click();
  await pobranie;
  wynik("wspólne: pobranie pliku z wyników idzie jednorazowym linkiem eksploratora", (await licznik()).pobierany === "/srv/wspolne/umowa-najmu.txt");
  wynik("wspólne: wynik ma linki do eksploratora (nazwa) i edytora (akcja „Edytuj”)", (await wynikWiersz.locator('[data-shared="result-name"]').getAttribute("href")) === "#/serwer/danaco-server/pliki/%2Fsrv%2Fwspolne?plik=umowa-najmu.txt"
    && (await wynikWiersz.locator('[data-akcja="table-action"]').getAttribute("href")) === "#/serwer/danaco-server/edycja/%2Fsrv%2Fwspolne%2Fumowa-najmu.txt");
  // Ulubione: jedno kliknięcie z „Cofnij” w powiadomieniu.
  await wynikWiersz.locator('[data-akcja="more"]').click();
  await wynikWiersz.locator('.action-menu-item[data-akcja="favorite"]').click();
  await strona.locator('[data-shared="favorites"] .data-table-row').first().waitFor({ timeout: 8000 });
  wynik("wspólne: dodanie do ulubionych dopisuje plik do tabeli ulubionych, bez okna, z „Cofnij”", /umowa-najmu\.txt/.test(await strona.locator('[data-shared="favorites"]').innerText()) && /Dodano do ulubionych/.test(await widokTekst(strona)) && (await strona.locator('[data-confirm="undo-toast"]').count()) === 1 && (await strona.locator(OKNO + "[open]").count()) === 0);
  await strona.locator('[data-akcja="undo"]').click();
  await strona.waitForFunction(() => /Nie masz jeszcze ulubionych/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("wspólne: „Cofnij” w powiadomieniu usuwa z ulubionych", true);
  await wynikWiersz.locator('[data-akcja="more"]').click();
  await wynikWiersz.locator('.action-menu-item[data-akcja="favorite"]').click();
  await strona.locator('[data-shared="favorites"] .data-table-row').first().waitFor({ timeout: 8000 });
  await wczytajOdNowa(strona, wspolneTrasa);
  await strona.locator('[data-shared="favorites"]').waitFor({ timeout: 10000 });
  wynik("wspólne: ulubione przetrwały ponowne wczytanie strony (zapis w usłudze)", /umowa-najmu\.txt/.test(await strona.locator('[data-shared="favorites"]').innerText()));
  await dtKlikAkcje(strona.locator('[data-shared="favorites"] [data-shared="unfavorite"]'));
  await strona.waitForFunction(() => /Nie masz jeszcze ulubionych/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("wspólne: usunięcie z ulubionych opróżnia listę", true);
  // Wysyłanie z limitem: okno potwierdzenia, potem postęp i wynik.
  await wysylanieWspolnych(strona, "skrzynka", { name: "raport.txt", mimeType: "text/plain", buffer: Buffer.from("treść raportu") });
  await czekajNaOknoZapisu(strona);
  const oknoWysylania = await trescOkna(strona);
  wynik("wspólne: wysyłanie przez okno z katalogiem, serwerem i rozmiarem", /Wysłać plik raport\.txt\?/i.test(oknoWysylania) && /\/srv\/wspolne/.test(oknoWysylania) && /Skrzynka plików/.test(oknoWysylania), oknoWysylania.slice(0, 300));
  await anulujOkno(strona);
  wynik("wspólne: „Anuluj” niczego nie wysyła", ((await licznik()).wyslaneWspolne || []).length === 0);
  await wysylanieWspolnych(strona, "skrzynka", { name: "raport.txt", mimeType: "text/plain", buffer: Buffer.from("treść raportu") });
  await potwierdz(strona);
  await strona.waitForFunction(() => /Wysłano plik raport\.txt do katalogu Skrzynka plików/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  const wyslane = (await licznik()).wyslaneWspolne;
  wynik("wspólne: wysłanie pliku do katalogu idzie z identyfikatorem magazynu i bez nadpisywania, a liczba plików rośnie", wyslane.length === 1 && wyslane[0].id === "skrzynka" && wyslane[0].nadpisz === "0" && wyslane[0].katalog === "/srv/wspolne"
    && await doczekaj(async () => /3/.test(await strona.locator('.data-table-row[data-row="skrzynka"]').innerText())), JSON.stringify(wyslane));
  await wysylanieWspolnych(strona, "skrzynka", { name: "raport.txt", mimeType: "text/plain", buffer: Buffer.from("druga wersja") });
  await potwierdz(strona);
  await strona.waitForFunction(() => /już plik o nazwie raport\.txt/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("wspólne: istniejący plik nie jest nadpisywany, komunikat podaje wyjście", /nadpisywanie jest tu wyłączone/.test(await widokTekst(strona)));
  await wysylanieWspolnych(strona, "skrzynka", { name: "wielki.bin", mimeType: "application/octet-stream", buffer: Buffer.alloc(5 * 1024 * 1024 + 1) });
  await strona.waitForFunction(() => /jest za duży do repozytorium plików\. Limit: 5\sMiB/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("wspólne: plik ponad limit jest odrzucany przed oknem i wysłaniem", (await licznik()).wyslaneWspolne.length === 2 && (await strona.locator(OKNO + "[open]").count()) === 0);
  wynik("wspólne: brak błędów skryptu i naruszeń polityki treści", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszWspolnychAdresIStany(przegladarka) {
  await danePliki();
  const { kontekst, strona, bledy } = await otworz(przegladarka, wspolneTrasa + "?q=czynsz&panel=skrzynka");
  await strona.locator('[data-shared="results"] .data-table-row').first().waitFor({ timeout: 10000 });
  wynik("wspólne: zapytanie z adresu (?q= i ?panel=) uruchamia szukanie i wypełnia formularz", (await strona.locator("#shared-files-search-tekst").inputValue()) === "czynsz" && (await strona.locator("#shared-files-search-katalog").inputValue()) === "skrzynka"
    && (await wierszeWspolnych(strona, "results").count()) === 1);
  await strona.locator('[data-akcja="shared-search-clear"]').click();
  wynik("wspólne: „Wyczyść wyniki” usuwa wyniki i parametry z adresu", (await wierszeWspolnych(strona, "results").count()) === 0 && !/q=/.test(await hash(strona)));
  await stub("/_ustaw", { wspolne_nexus: "niedostepny" });
  await wczytajOdNowa(strona, wspolneTrasa);
  await strona.locator('.data-table-row[data-row="nexus"]').waitFor({ timeout: 10000 });
  const nexus = strona.locator('.data-table-row[data-row="nexus"]');
  const nexusTekst = await nexus.innerText();
  wynik("wspólne: niedostępny serwer katalogu pokazuje błąd tego katalogu, bez wysyłania, a drugi katalog działa", /Błąd odczytu/.test(nexusTekst) && (await (async () => { await nexus.locator('[data-akcja="more"]').count(); return nexus.locator('.action-menu-item[data-akcja="upload"]').count(); })()) === 0
    && /Dostępny/.test(await strona.locator('.data-table-row[data-row="skrzynka"]').innerText()), nexusTekst.replace(/\s+/g, " ").slice(0, 300));
  await stub("/_ustaw", { wspolne: "blad" });
  await wczytajOdNowa(strona, wspolneTrasa);
  await strona.locator('#widok [data-akcja="retry"]').waitFor({ timeout: 10000 });
  wynik("wspólne: błąd odczytu przeglądu pokazuje komunikat i „Spróbuj ponownie” (stan zasobu)", /Nie udało się pobrać repozytorium plików/.test(await widokTekst(strona)) && (await strona.locator('[data-stan-zasobu="error"]').count()) === 1);
  await stub("/_ustaw", { wspolne: null, wspolne_nexus: null });
  await strona.locator('#widok [data-akcja="retry"]').click();
  await strona.locator('[data-shared="page"] .data-table-row').first().waitFor({ timeout: 10000 });
  wynik("wspólne: po ponowieniu strona się wczytuje", (await wierszeWspolnych(strona, "page").count()) >= 2);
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
    const { kontekst, strona, bledy } = await otworz(przegladarka, edycja("/etc/hosts"), { szerokosc });
    await poleEdytora(strona).waitFor({ timeout: 10000 });
    await wpisz(strona, "127.0.0.1 localhost\n10.77.0.3 trzeci\n");
    wynik(`edytor ${szerokosc} px: bez przewijania strony w poziomie`, await bezNadmiaru(strona));
    wynik(`edytor ${szerokosc} px: karty i akcje szkieletu mają co najmniej 24 px wysokości`, await strona.evaluate(() => [...document.querySelectorAll(".page-tabs-tab, .naglowek-strony-akcje button")].filter((e) => e.offsetParent).every((e) => e.getBoundingClientRect().height >= 24)));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe, "#widok");
      wynik(`edytor ${szerokosc} px: dostępność widoku edycji`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await zrzut(strona, "edytor-" + szerokosc);
    await strona.keyboard.press("Control+s");
    await strona.locator(OKNO + "[open] #file-save-password").waitFor({ timeout: 8000 });
    wynik(`okno zapisu ${szerokosc} px: mieści się w szerokości i wysokości ekranu`, await strona.locator(OKNO).evaluate((o) => { const r = o.getBoundingClientRect(); return r.left >= -1 && r.right <= window.innerWidth + 1 && r.top >= -1 && r.bottom <= window.innerHeight + 1; }));
    wynik(`okno zapisu ${szerokosc} px: przyciski w stopce są widoczne na ekranie bez przewijania strony`, await strona.locator(OKNO + " .okno-stopka button").evaluateAll((b) => b.length >= 2 && b.every((x) => { const r = x.getBoundingClientRect(); return r.top >= 0 && r.bottom <= window.innerHeight; })));
    if (szerokosc === 400) wynik("okno zapisu 400 px: przyciski mają co najmniej 24 px wysokości", await strona.locator(OKNO + " button").evaluateAll((b) => b.filter((x) => x.offsetParent).every((x) => x.getBoundingClientRect().height >= 24)));
    if (axe) {
      const naruszenia = await naruszeniaAxe(strona, axe, OKNO);
      wynik(`okno zapisu ${szerokosc} px: dostępność`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await zrzut(strona, "okno-zapisu-" + szerokosc);
    wynik(`edytor ${szerokosc} px: brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
    const wspolne = await otworz(przegladarka, wspolneTrasa, { szerokosc });
    const s2 = wspolne.strona;
    await s2.locator('[data-shared="page"] .data-table-row').first().waitFor({ timeout: 10000 });
    await s2.locator("#shared-files-search-tekst").fill("czynsz");
    await szukajWspolnych(s2);
    await s2.locator('[data-shared="results"] .data-table-row').first().waitFor({ timeout: 8000 });
    wynik(`repozytorium ${szerokosc} px: bez przewijania strony w poziomie`, await bezNadmiaru(s2));
    const niskie = await s2.locator("#widok .tresc-strony button, #widok .tresc-strony .przycisk, #widok .tresc-strony select, #widok .tresc-strony input:not([hidden])").evaluateAll((b) => b.filter((x) => x.offsetParent && x.getBoundingClientRect().height < 24).map((x) => x.tagName + ":" + (x.textContent || x.id).trim().slice(0, 20) + ":" + Math.round(x.getBoundingClientRect().height)));
    wynik(`repozytorium ${szerokosc} px: przyciski i pola mają co najmniej 24 px wysokości`, niskie.length === 0, niskie.join(", "));
    if (axe) {
      const naruszenia = await naruszeniaAxe(s2, axe, "#widok");
      wynik(`repozytorium ${szerokosc} px: dostępność`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await zrzut(s2, "repozytorium-wyniki-" + szerokosc);
    wynik(`telefon ${szerokosc} px: brak błędów skryptu`, wspolne.bledy.length === 0, JSON.stringify(wspolne.bledy));
    await wspolne.kontekst.close();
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
