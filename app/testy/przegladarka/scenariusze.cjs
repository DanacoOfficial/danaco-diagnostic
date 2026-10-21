// Scenariusze strony index.html w prawdziwej przeglądarce (Chromium z Playwright) na serwerze próbnym API.
// Uruchomienie: node scenariusze.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; katalog zawiera zywa.html, offline.html i stan.json.
// Z <fd-gniazda> (gniazdo nasłuchujące na <port>, otwarte przez test) serwer próbny przejmuje to gniazdo zamiast wiązać port.
// Kod wyjścia: 0 wszystko w porządku, 1 nieudane sprawdzenia, 3 brak przeglądarki (test Pythona jest wtedy pomijany).
const { spawn } = require("child_process");
const { opcjaFiltra } = require("./pomoce-filtrow.cjs");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./kolejka.cjs");
// Zwarty pasek filtrów: wybór opcji listy rozwijanej po etykiecie (bez licznika w nawiasie); n — numer listy w pasku (0 = rodzaj/stan).
const wybierzOpcjeFiltra = (strona, tekst, n = 0) => strona.locator(".filtry select.filtry-lista").nth(n).evaluate((s, t) => {
  const opcja = [...s.options].find((x) => x.textContent.replace(/\s*\(\d+\)$/, "").trim() === t);
  if (!opcja) throw new Error("Brak opcji filtra: " + t);
  s.value = opcja.value;
  s.dispatchEvent(new Event("change", { bubbles: true }));
}, tekst);
const etykietyOpcjiFiltra = (strona, n = 0) => strona.locator(".filtry select.filtry-lista").nth(n).evaluate((s) => [...s.options].map((x) => x.textContent.replace(/\s*\(\d+\)$/, "").trim()));

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED/;
const KOD_BRAK_PRZEGLADARKI = 3;
const SERWER = "danaco-nexus";
const TRASY = [
  "#/", "#/serwer/danaco-nexus", "#/serwer/danaco-server",
  ...["alarmy", "procesor", "pamiec", "dyski", "uslugi", "zadania", "automatyzacje", "kontenery", "procesy", "maszyny", "siec", "polaczenia", "sesje", "kosz", "kopie", "aktualizacje", "dostep", "uwierzytelnienia", "konta", "zapora", "dzienniki", "witryny", "trend", "centrum-napraw", "naprawy"].map((o) => "#/serwer/danaco-nexus/" + o),
  "#/serwer/danaco-nexus/pamiec/procesy", "#/serwer/danaco-nexus/pamiec/swap",
  "#/serwer/danaco-nexus/pamiec/grupy/" + encodeURIComponent("sesja:session-12.scope (admin)"),
  "#/serwer/danaco-nexus/procesy/7002-8002", "#/serwer/danaco-nexus/procesy/544015-545015",
  "#/serwer/danaco-nexus/uslugi/danaco-zapis-kontrola.service", "#/serwer/danaco-nexus/kontenery/nexus-minio-1",
  "#/serwer/danaco-nexus/zadania/danaco-aio-kopia.timer", "#/serwer/danaco-nexus/zadania/danaco-nexus-seo-agregaty.timer", "#/serwer/danaco-nexus/zadania/apt-daily.timer", "#/serwer/danaco-nexus/zadania/danaco-nie-ma.timer",
  "#/serwer/danaco-nexus/alarmy/" + encodeURIComponent("zadanie:danaco-aio-kopia.timer:blad:krytyczny"),
  "#/serwer/danaco-nexus/maszyny/linux-1", "#/serwer/danaco-nexus/sesje/7101-8101", "#/serwer/danaco-nexus/procesy/7001-8001", "#/serwer/danaco-nexus/uslugi/ssh.service",
  "#/serwer/danaco-nexus/alarmy/" + encodeURIComponent("usluga:danaco-zapis-kontrola.service:ostrzezenie"),
  "#/odwiedziny", "#/odwiedziny/wizyty", "#/odwiedziny/google", "#/odwiedziny/wizyty/" + encodeURIComponent("danaco-nexus:1"),
  "#/pomoc", "#/pomoc/slowniczek", "#/nie/ma/takiej", "#/serwer/nieznany",
];
const TRASY_STRON = ["#/strony", "#/strony/" + encodeURIComponent("https:e-kancelaria.app"), "#/strony/" + encodeURIComponent("poczta:mail.danaco-nexus.pl:587"), "#/strony/" + encodeURIComponent("https:danaco-lex.pl")];
TRASY.push(...TRASY_STRON, "#/strony/" + encodeURIComponent("https:nie-ma.test"));
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
// Czeka, aż warunek (funkcja asynchroniczna) będzie spełniony, najwyżej `ms`; zwraca jego ostatnią wartość, więc wynik może od razu trafić do sprawdzenia.
async function doczekaj(warunek, ms = 8000) {
  const koniec = Date.now() + ms;
  let spelniony = await warunek();
  while (!spelniony && Date.now() < koniec) {
    await new Promise((r) => setTimeout(r, 100));
    spelniony = await warunek();
  }
  return spelniony;
}
// Czeka, aż liczniki usługi próbnej spełnią warunek (najwyżej `ms`); wynik sprawdza potem samo sprawdzenie.
const czekajNaLicznik = (warunek, ms = 5000) => doczekaj(async () => warunek(await licznik()), ms);
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
// Edytor kodu leży w otwartym cieniu DOM, który selektory CSS Playwright przeszukują; treść to teksty wierszy.
const poleEdytora = (strona) => strona.locator(".cm-content");
const trescEdytora = (strona) => strona.locator(".cm-line").evaluateAll((wiersze) => wiersze.map((w) => w.textContent).join("\n"));
async function wpiszWEdytorze(strona, tekst) {
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+a");
  await strona.keyboard.insertText(tekst);
}
// Zapis pliku jest czynnością z potwierdzeniem: Ctrl+S i „Zapisz” otwierają podgląd różnic, a plik trafia na serwer dopiero po „Zapisz plik” (hasło tylko dla plików chronionych).
const OKNO_ZAPISU = "#file-save-dialog";
async function potwierdzZapis(strona, haslo) {
  await strona.locator(OKNO_ZAPISU + "[open] #file-save-confirm").waitFor({ timeout: 8000 });
  // Pliki w /etc są chronione hasłem (usługa próbna przyjmuje HASLO z stub-file-editor.cjs).
  if (haslo !== null && (await strona.locator("#file-save-password").count())) await strona.locator("#file-save-password").fill(haslo || "haslo-testowe-1234");
  await strona.waitForFunction(() => { const b = document.querySelector("#file-save-confirm"); return !!b && !b.disabled; }, null, { timeout: 8000 });
  await strona.locator("#file-save-confirm").click();
  await strona.locator(OKNO_ZAPISU + ":not([open])").waitFor({ state: "attached", timeout: 8000 });
}
const stanBazowy = () => JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8"));

async function otworz(przegladarka, opcje = {}) {
  const kontekst = await przegladarka.newContext({
    viewport: { width: opcje.szerokosc || 1366, height: opcje.wysokosc || 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw",
    colorScheme: opcje.schemat || "light", reducedMotion: opcje.ruch || "no-preference",
    ...(opcje.userAgent ? { userAgent: opcje.userAgent } : {}),
    ...(opcje.dotyk ? { hasTouch: true, isMobile: opcje.szerokosc < 800 } : {}),
  });
  if (!opcje.bezSesji) {
    await kontekst.addInitScript(() => { try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ } });
  }
  const strona = await kontekst.newPage();
  // Po wczytaniu strony przeglądarka zgłasza kursor w punkcie (0, 0), czyli nad nagłówkiem, więc panel nawigacji wysuwa się nad treść; po każdym wczytaniu kursor wraca na margines.
  for (const nazwa of ["goto", "reload"]) {
    const oryginal = strona[nazwa].bind(strona);
    strona[nazwa] = async (...argumenty) => {
      const odpowiedz = await oryginal(...argumenty);
      await strona.mouse.move(4, 300);
      return odpowiedz;
    };
  }
  const bledy = [];
  strona.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text()); });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  return { kontekst, strona, bledy };
}
// Połączenie z usługą: „Bieżący”, a gdy dane próbne zestarzeją się w długim przebiegu — „Dane nieaktualne”.
const naZywo = (strona) => strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
// Chromium nie zachowuje pewnie sessionStorage stron file:// przy przeładowaniu (raz zostaje, raz znika), choć pod https
// karta go zachowuje. Pamięć karty przechodzi więc przez window.name i wraca do sessionStorage raz, na starcie nowego dokumentu.
const PREFIKS_PAMIECI_KARTY = "danaco-test-pamiec-karty:";
const stronyZOdtwarzaniemPamieci = new WeakSet();
async function przeladujZPamieciaKarty(strona) {
  if (!stronyZOdtwarzaniemPamieci.has(strona)) {
    stronyZOdtwarzaniemPamieci.add(strona);
    await strona.addInitScript((prefiks) => {
      if (!window.name.startsWith(prefiks)) return;
      const wpisy = JSON.parse(window.name.slice(prefiks.length));
      window.name = "";
      sessionStorage.clear();
      for (const [klucz, wartosc] of wpisy) sessionStorage.setItem(klucz, wartosc);
    }, PREFIKS_PAMIECI_KARTY);
  }
  await strona.evaluate((prefiks) => { window.name = prefiks + JSON.stringify(Object.entries(sessionStorage)); }, PREFIKS_PAMIECI_KARTY);
  await strona.reload();
}
const tytul = (strona) => strona.locator("#tytul-widoku").innerText();
const czekajNaTytul = (strona, wzor) => strona.waitForFunction((w) => new RegExp(w).test((document.querySelector("#tytul-widoku") || {}).textContent || ""), wzor.source, { timeout: 8000 });
// Wykres i przerwy celu strony przychodzą osobnym żądaniem po narysowaniu widoku; do tego czasu stoi w nich „Pobieram szczegóły…”.
const czekajNaSzczegolyStrony = (strona) => strona.waitForFunction(() => { const w = document.querySelector("#widok"); return w && !/Pobieram szczegóły/.test(w.textContent); }, null, { timeout: 8000 });
/* Kafelek obszaru na stronie serwera (klocek tile-group): kafelki „w normie” są za przyciskiem „Pokaż jeszcze N”, więc najpierw rozwija wszystkie grupy. */
async function kafelekObszaru(strona, id) {
  const zwiniete = strona.locator('[data-tile-group] [data-akcja="tile-more"][aria-expanded="false"]');
  while ((await zwiniete.count()) > 0) await zwiniete.first().click();
  return strona.locator(`[data-tile="${id}"]`);
}

async function przejdz(strona, trasa, czekajNaKosz) {
  await strona.evaluate((t) => { location.hash = t; }, trasa);
  await strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 });
  if (czekajNaKosz) await strona.locator(".kosz-tabela").waitFor({ timeout: 8000 });
}

/* ---------- Stan z pliku (file://) bez usługi ---------- */

async function scenariuszOffline(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("offline.html", "#/serwer/danaco-nexus/uslugi"));
  await strona.waitForFunction(() => /Bez połączenia/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  const baner = (await strona.locator("#baner").innerText()).replace(/\s+/g, " ");
  wynik("offline: baner z godziną stanu i informacją o wyłączonych naprawach", /Brak połączenia z usługą diagnostyki/.test(baner) && /stan zapisany o \d\d:\d\d/.test(baner) && /Naprawy są wyłączone/.test(baner), baner);
  const aktywne = await strona.locator('button.przycisk:not([aria-disabled="true"]):text-matches("Zakończ|Uruchom ponownie|Zatrzymaj")').count();
  wynik("offline: żaden przycisk naprawy nie jest aktywny", aktywne === 0 && (await strona.locator('button[aria-disabled="true"]').count()) > 3, "aktywnych: " + aktywne);
  wynik("offline: powód wyłączenia widoczny na stronie obszaru", /Brak połączenia z usługą diagnostyki/.test(await strona.locator(".komunikat-uwaga-naprawy").first().innerText()));
  await strona.locator('button[aria-disabled="true"]').first().click({ force: true });
  wynik("offline: kliknięcie wyłączonego przycisku tłumaczy powód", /Brak połączenia/.test(await strona.locator("#powiadomienia").innerText()));
  await przejdz(strona, "#/serwer/danaco-nexus/naprawy");
  wynik("offline: historia napraw wymaga połączenia", /Historia napraw jest dostępna, gdy strona ma połączenie/.test(await strona.locator("#widok").innerText()));
  wynik("offline: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Każda trasa z pliku i na żywo ---------- */

async function przebiegTras(przegladarka, nazwa, plikStrony) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  const naruszeniaCsp = [];
  strona.on("console", (m) => { if (/Content Security Policy/i.test(m.text())) naruszeniaCsp.push(m.text().slice(0, 120)); });
  await strona.goto(plik(plikStrony, "#/"));
  if (plikStrony === "zywa.html") await naZywo(strona);
  const puste = [];
  const zAwaria = [];
  for (const trasa of TRASY) {
    await przejdz(strona, trasa);
    const tekst = await strona.locator("body").innerText();
    if (!(await tytul(strona)).trim()) puste.push(trasa);
    if (/awari/i.test(tekst)) zAwaria.push(trasa);
    if (/undefined|NaN|\[object/.test(tekst)) puste.push(trasa + " (surowe wartości)");
  }
  wynik(`trasy ${nazwa}: każda z ${TRASY.length} tras ma tytuł i nie pokazuje surowych wartości`, puste.length === 0, puste.join(", "));
  wynik(`trasy ${nazwa}: w interfejsie nie ma słowa „awaria”`, zAwaria.length === 0, zAwaria.join(", "));
  await przejdz(strona, "#/nie/ma/takiej");
  wynik(`trasy ${nazwa}: nieznana trasa pokazuje „Nie ma takiej strony”`, /Nie ma takiej strony/.test(await tytul(strona)));
  await przejdz(strona, "#/serwer/nieznany/uslugi");
  wynik(`trasy ${nazwa}: nieznany serwer jest nazwany w komunikacie`, /Serwera nieznany nie ma w danych/.test(await strona.locator("#widok").innerText()));
  wynik(`trasy ${nazwa}: brak naruszeń polityki treści`, naruszeniaCsp.length === 0, naruszeniaCsp.join(" | "));
  wynik(`trasy ${nazwa}: brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}
const scenariuszTrasZPliku = (przegladarka) => przebiegTras(przegladarka, "z pliku", "offline.html");
const scenariuszTrasNaZywo = (przegladarka) => przebiegTras(przegladarka, "na żywo", "zywa.html");

/* ---------- Przejścia między podstronami i „wstecz” ---------- */

async function scenariuszPrzejsc(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  await strona.locator(`a.kafelek-serwera[href="#/serwer/${SERWER}"]`).click();
  await czekajNaTytul(strona, /^danaco-nexus$/);
  wynik("przejścia: kafelek serwera otwiera stronę serwera", (await strona.evaluate(() => location.hash)) === "#/serwer/danaco-nexus");
  wynik("przejścia: fokus trafia na tytuł nowej strony", await strona.evaluate(() => document.activeElement && document.activeElement.id === "tytul-widoku"));
  const okruszki = await strona.locator(".naglowek-strony-okruszki li").allInnerTexts();
  wynik("przejścia: okruszki prowadzą od pulpitu przez temat Serwery", okruszki.length === 3 && /pulpit/i.test(okruszki[0]) && /serwery/i.test(okruszki[1]) && /danaco-nexus/i.test(okruszki[2]), okruszki.join(" / "));
  // Kafelki obszarów (klocek tile-group): „w normie” są schowane za „Pokaż jeszcze N”, więc przed wyborem kafelka rozwija się wszystkie grupy.
  while ((await strona.locator('[data-tile-group] [data-akcja="tile-more"][aria-expanded="false"]').count()) > 0) await strona.locator('[data-tile-group] [data-akcja="tile-more"][aria-expanded="false"]').first().click();
  await strona.locator("[data-tile-group] a.tile-group-link", { hasText: "Usługi" }).click();
  await czekajNaTytul(strona, /^Usługi$/);
  await wybierzOpcjeFiltra(strona, "Działające");
  await strona.locator('[data-wiecej="tabela-uslugi"]').click();
  const wierszePrzed = await strona.locator("#tabela-uslugi tbody tr").count();
  const link = strona.locator("#tabela-uslugi a.tabela-nazwa-wiersza").nth(12);
  await link.evaluate((a) => a.scrollIntoView({ block: "center" }));
  await strona.waitForTimeout(400);
  const przewinieciePrzed = await strona.evaluate(() => Math.round(window.scrollY));
  const nazwaUslugi = (await link.innerText()).trim();
  await link.click();
  await czekajNaTytul(strona, new RegExp("^" + nazwaUslugi.replace(/\./g, "\\.") + "$"));
  wynik("przejścia: nazwa w tabeli otwiera szczegóły usługi", /USŁUGA · DANACO-NEXUS/i.test(await strona.locator(".k-kicker").first().innerText()));
  await strona.goBack();
  await czekajNaTytul(strona, /^Usługi$/);
  await strona.waitForTimeout(200);
  const po = await strona.evaluate(() => ({
    przewiniecie: Math.round(window.scrollY), wiersze: document.querySelectorAll("#tabela-uslugi tbody tr").length,
    filtr: ((document.querySelector(".filtry select.filtry-lista") || {}).selectedOptions || [{ textContent: "" }])[0].textContent,
  }));
  wynik("wstecz: wraca przewinięcie, filtr i liczba pokazanych wierszy", Math.abs(po.przewiniecie - przewinieciePrzed) <= 2 && po.wiersze === wierszePrzed && /Działające/.test(po.filtr), JSON.stringify({ przewinieciePrzed, wierszePrzed, ...po }));
  await strona.goBack();
  await czekajNaTytul(strona, /^danaco-nexus$/);
  await strona.goBack();
  await czekajNaTytul(strona, /^Stan serwerów$/);
  wynik("wstecz: trzy kroki wstecz wracają na pulpit", (await strona.evaluate(() => location.hash)) === "#/");
  await strona.goForward();
  await czekajNaTytul(strona, /^danaco-nexus$/);
  wynik("naprzód: przycisk naprzód przeglądarki działa", (await strona.evaluate(() => location.hash.split("?")[0])) === "#/serwer/danaco-nexus");
  wynik("przejścia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const wejscie = await otworz(przegladarka);
  await wejscie.strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/procesy/7002-8002"));
  await naZywo(wejscie.strona);
  await wejscie.strona.locator('a[data-akcja="back"]').click();
  await czekajNaTytul(wejscie.strona, /^Procesy$/);
  wynik("wróć: link „Wróć” otwiera listę, gdy strona szczegółów była wejściem", (await wejscie.strona.evaluate(() => location.hash)) === "#/serwer/danaco-nexus/procesy");
  await wejscie.strona.locator("#tabela-procesy a.tabela-nazwa-wiersza", { hasText: /^node$/ }).first().click();
  await czekajNaTytul(wejscie.strona, /^node$/);
  await wejscie.strona.locator('a[data-akcja="back"]').click();
  await czekajNaTytul(wejscie.strona, /^Procesy$/);
  wynik("wróć: po przejściu z listy „Wróć” cofa historię", (await wejscie.strona.evaluate(() => history.length)) >= 3 && (await wejscie.strona.evaluate(() => location.hash)) === "#/serwer/danaco-nexus/procesy");
  await wejscie.kontekst.close();
  const ruch = await otworz(przegladarka, { ruch: "reduce" });
  await ruch.strona.goto(plik("zywa.html", "#/"));
  await ruch.strona.locator(`a.kafelek-serwera[href="#/serwer/${SERWER}"]`).click();
  await czekajNaTytul(ruch.strona, /^danaco-nexus$/);
  const animacja = await ruch.strona.evaluate(() => getComputedStyle(document.querySelector("#widok")).animationName);
  wynik("przejścia: przy ograniczonym ruchu widok nie jest animowany", animacja === "none", animacja);
  await ruch.kontekst.close();
}

/* ---------- Stopniowe „Pokaż więcej” ---------- */

async function scenariuszPokazWiecej(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/pamiec/procesy"));
  await naZywo(strona);
  const wiersze = () => strona.locator("#tabela-najwieksze tbody tr").count();
  const stan = () => strona.locator(".lista-stopniowa-stan").innerText();
  wynik("pokaż więcej: na start 10 z 45", (await wiersze()) === 10 && /Widoczne 10 z 45 pozycji/.test(await stan()), await stan());
  await strona.locator('[data-wiecej="tabela-najwieksze"]').click();
  await strona.waitForFunction(() => document.querySelectorAll("#tabela-najwieksze tbody tr").length === 30, null, { timeout: 5000 });
  const fokus = await strona.evaluate(() => (document.activeElement.closest("tr") || {}).getAttribute ? document.activeElement.closest("tr").getAttribute("data-pozycja") : null);
  wynik("pokaż więcej: krok 20 i fokus na pierwszym nowym wierszu", /Widoczne 30 z 45 pozycji/.test(await stan()) && fokus === "10", "fokus w wierszu " + fokus);
  await strona.getByRole("button", { name: /Pokaż wszystkie \(45\)|Pokaż kolejne 15/ }).first().click();
  await strona.waitForFunction(() => document.querySelectorAll("#tabela-najwieksze tbody tr").length === 45, null, { timeout: 5000 });
  wynik("pokaż więcej: wszystkie 45 pozycji", /Widoczne wszystkie 45 pozycji/.test(await stan()), await stan());
  await strona.getByRole("button", { name: "Zwiń listę" }).click();
  await strona.waitForFunction(() => document.querySelectorAll("#tabela-najwieksze tbody tr").length === 10, null, { timeout: 5000 });
  wynik("pokaż więcej: „Zwiń listę” wraca do 10", /Widoczne 10 z 45 pozycji/.test(await stan()));
  await strona.locator('[data-wiecej="tabela-najwieksze"]').click();
  await strona.waitForTimeout(5600);
  wynik("pokaż więcej: odświeżenie co 5 s nie zwija listy", (await wiersze()) === 30);
  wynik("pokaż więcej: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Szerokości, jasny wygląd przy każdym ustawieniu systemu, brak przycinania ---------- */

/* Wykonywane w stronie: poziome przewijanie, tabela szersza niż jej miejsce, przycisk działania poza tabelą, przycięta komórka,
   kolumna z nazwą ściśnięta poniżej 150 px oraz nakładające się elementy nagłówka aplikacji. */
function problemyUkladu() {
  const wynik0 = [];
  const widoczny = (el) => el.getClientRects().length > 0 && getComputedStyle(el).display !== "none";
  if (document.documentElement.scrollWidth > window.innerWidth) wynik0.push("strona " + document.documentElement.scrollWidth + " > " + window.innerWidth);
  for (const el of document.querySelectorAll("#widok *")) {
    if (el.closest(".tabela-opakowanie, .tylko-czytnik") || !widoczny(el)) continue;
    if (el.getBoundingClientRect().right > window.innerWidth + 1) { wynik0.push("poza ekranem (ucięte): " + el.tagName.toLowerCase() + "." + String(el.className) + " «" + el.textContent.trim().slice(0, 40) + "»"); break; }
  }
  for (const op of document.querySelectorAll(".tabela-opakowanie")) {
    const idTabeli = op.querySelector("table").id;
    if (op.scrollWidth > op.clientWidth + 1) wynik0.push("tabela " + idTabeli + " " + op.scrollWidth + " > " + op.clientWidth);
    const prawa = op.getBoundingClientRect().right;
    for (const el of op.querySelectorAll(".tabela-kol-akcja button, .tabela-kol-akcja .przycisk-blokada")) {
      if (widoczny(el) && el.getBoundingClientRect().right > prawa + 1) { wynik0.push("akcja poza tabelą " + idTabeli); break; }
    }
    for (const td of op.querySelectorAll("td")) {
      if (widoczny(td) && td.scrollWidth > td.clientWidth + 1) { wynik0.push("przycięta komórka " + td.getAttribute("data-klucz")); break; }
    }
    const glowna = op.querySelector("thead th.tabela-komorka-glowna");
    const naglowekWidoczny = glowna && widoczny(glowna) && glowna.closest("thead").getBoundingClientRect().height > 1;
    if (naglowekWidoczny && glowna.getBoundingClientRect().width < 150) wynik0.push("ściśnięta kolumna główna " + idTabeli + " " + Math.round(glowna.getBoundingClientRect().width) + " px");
  }
  // Zakładki przewijanego paska liczą się tylko w jego widocznym polu (przewinięte poza pole są przycięte, nie nakładają się na przyciski).
  const pole = document.getElementById("nawigacja-glowna").getBoundingClientRect();
  const ramka = (el) => {
    const r = el.getBoundingClientRect();
    return el.classList.contains("naglowek-nawigacja-link") ? { left: Math.max(r.left, pole.left), right: Math.min(r.right, pole.right), top: r.top, bottom: r.bottom } : r;
  };
  const gora = [...document.querySelectorAll("#gora .naglowek-logo, #gora .naglowek-nawigacja-link, #gora .stan-polaczenia .plakietka, #gora .stan-polaczenia-opis, #gora .przycisk-ikona")].filter(widoczny)
    .filter((el) => { const r = ramka(el); return r.right > r.left; });
  for (let i = 0; i < gora.length; i += 1) {
    for (let j = i + 1; j < gora.length; j += 1) {
      const a = ramka(gora[i]);
      const b = ramka(gora[j]);
      if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) wynik0.push("nakładanie w nagłówku: " + gora[i].className + " i " + gora[j].className);
    }
    if (ramka(gora[i]).right > window.innerWidth) wynik0.push("nagłówek poza ekranem: " + gora[i].className);
  }
  return wynik0;
}

// Strona ma tylko jasny wygląd: bez reguł zależnych od schematu systemu (CSS @media i matchMedia) układ przy ciemnym ustawieniu
// jest ten sam co przy jasnym, więc ciemne ustawienie wystarczy sprawdzić raz (wygląd, błędy skryptu). Gdy takie reguły się
// pojawią, układ i dostępność są znów sprawdzane przy obu ustawieniach na wszystkich szerokościach.
const regulyCiemnegoSchematu = () => /prefers-color-scheme/.test(fs.readFileSync(path.join(katalog, "zywa.html"), "utf8"));

const TRASY_UKLADU = ["#/", "#/serwer/danaco-nexus", "#/serwer/danaco-nexus/dostep", "#/serwer/danaco-nexus/uslugi", "#/serwer/danaco-nexus/zadania", "#/serwer/danaco-nexus/zadania/danaco-aio-kopia.timer", "#/serwer/danaco-nexus/pamiec/procesy", "#/serwer/danaco-nexus/pamiec/swap", "#/serwer/danaco-nexus/procesy", "#/serwer/danaco-nexus/sesje", "#/serwer/danaco-nexus/maszyny", "#/serwer/danaco-nexus/siec", "#/serwer/danaco-nexus/kosz", "#/serwer/danaco-nexus/procesy/7002-8002", "#/serwer/danaco-nexus/aktualizacje",
  "#/serwer/danaco-nexus/alarmy/" + encodeURIComponent("dysk:/mnt/kopie_zapasowe/udzial_sieciowy_ovh_serwera_danaco:ostrzezenie"), ...TRASY_STRON];

async function scenariuszUkladu(przegladarka) {
  const trasy = TRASY_UKLADU;
  const ciemnyUklad = regulyCiemnegoSchematu();
  for (const szerokosc of [400, 820, 1366, 1920]) {
    for (const schemat of ["light", "dark"]) {
      const pelny = schemat === "light" || ciemnyUklad;
      if (!pelny && szerokosc !== 1366) continue;
      const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc, schemat });
      await strona.goto(plik("zywa.html", "#/"));
      await naZywo(strona);
      const problemy = [];
      for (const trasa of pelny ? trasy : []) {
        await przejdz(strona, trasa, /\/kosz$/.test(trasa));
        for (const x of await strona.evaluate(problemyUkladu)) problemy.push(trasa + ": " + x);
      }
      const system = schemat === "dark" ? "system ciemny" : "system jasny";
      if (szerokosc === 1366) {
        const wyglad = await strona.evaluate(() => {
          const [r, g, b] = getComputedStyle(document.body).backgroundColor.match(/\d+/g).map(Number);
          return { jasnosc: Math.round(0.2126 * r + 0.7152 * g + 0.0722 * b), przelacznik: !!document.getElementById("przycisk-motyw") };
        });
        wynik(`wygląd 1366 px, ${system}: strona zawsze jasna, bez przełącznika motywu`, wyglad.jasnosc > 200 && !wyglad.przelacznik, JSON.stringify(wyglad));
      }
      if (pelny) wynik(`układ ${szerokosc} px, ${system}: brak poziomego przewijania, przyciętych komórek, ściśniętych nazw i ukrytej kolumny działań`, problemy.length === 0, problemy.slice(0, 4).join(" | "));
      if (szerokosc === 400) {
        await przejdz(strona, "#/serwer/danaco-nexus/uslugi");
        const karta = await strona.evaluate(() => getComputedStyle(document.querySelector("#tabela-uslugi tbody tr")).display);
        wynik(`układ 400 px, ${system}: wiersze tabeli są kartami`, karta === "grid", karta);
      }
      wynik(`układ ${szerokosc} px, ${system}: brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
      await kontekst.close();
    }
  }
}

// Szerokości pośrednie w dwóch niezależnych scenariuszach (każdy zaczyna od 1460 px i zmienia rozmiar okna), żeby dzieliły się między procesy.
async function szerokosciPosrednie(przegladarka, szerokosci, opis) {
  const trasy = TRASY_UKLADU;
  const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc: 1460 });
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  const problemy = [];
  for (const szerokosc of szerokosci) {
    await strona.setViewportSize({ width: szerokosc, height: 900 });
    for (const trasa of trasy) {
      await przejdz(strona, trasa, /\/kosz$/.test(trasa));
      await strona.waitForTimeout(40);
      for (const x of await strona.evaluate(problemyUkladu)) problemy.push(szerokosc + " " + trasa + ": " + x);
    }
  }
  wynik(`układ: szerokości pośrednie ${opis} (także po zmianie rozmiaru okna) bez wystających tabel, ściśniętych nazw i nakładania w nagłówku`, problemy.length === 0, problemy.slice(0, 4).join(" | "));
  await przejdz(strona, "#/serwer/danaco-nexus/pamiec/swap");
  const swap = await strona.evaluate(() => ["swap", "pamiec"].map((k) => document.querySelector(`#tabela-swap tbody tr td[data-klucz$="|${k}"]`).textContent.trim().replace(/\s+/g, " ")));
  wynik(`układ (${opis}): w widoku swap kolumna „Pamięć” pokazuje pamięć RAM, a nie ponownie swap`, swap[0] === "700 MiB" && swap[1] === "250 MiB", JSON.stringify(swap));
  wynik(`układ (szerokości pośrednie ${opis}): brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}
const scenariuszUkladuWaskiego = (przegladarka) => szerokosciPosrednie(przegladarka, [560, 640, 720, 1040], "560–1040 px");
const scenariuszUkladuSzerokiego = (przegladarka) => szerokosciPosrednie(przegladarka, [1120, 1200, 1240, 1460], "1120–1460 px");

/* ---------- Kroje osadzone jako data: ---------- */

async function scenariuszKrojow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("offline.html", "#/pomoc/slowniczek"));
  await strona.evaluate(() => document.fonts.ready);
  await strona.waitForTimeout(300);
  const stan = await strona.evaluate(async () => {
    const proba = document.createElement("p");
    proba.textContent = "Zażółć gęślą jaźń ZAŻÓŁĆ GĘŚLĄ JAŹŃ 0123456789";
    document.body.appendChild(proba);
    const wynik0 = {};
    for (const [nazwa, font] of [["Manrope", "600 16px Manrope"], ["Plus Jakarta Sans", '300 40px "Plus Jakarta Sans"'], ["DM Sans", '600 12px "DM Sans"']]) {
      await document.fonts.load(font, proba.textContent);
      const twarze = [...document.fonts].filter((f) => f.family.replace(/"/g, "") === nazwa);
      wynik0[nazwa] = { check: document.fonts.check(font, proba.textContent), zaladowane: twarze.filter((f) => f.status === "loaded").length, wszystkie: twarze.length };
    }
    proba.remove();
    return wynik0;
  });
  const ok = Object.values(stan).every((x) => x.check && x.zaladowane === 2 && x.wszystkie === 2);
  wynik("kroje: Manrope, Plus Jakarta Sans i DM Sans wczytane z obu podzbiorów (łaciński i polskie znaki)", ok, JSON.stringify(stan));
  wynik("kroje: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Dymki i klawiatura ---------- */

async function scenariuszDymkowIKlawiatury(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/uslugi"));
  await naZywo(strona);
  await strona.locator("#tabela-uslugi th:not(:has(input[type=checkbox]))").first().hover();
  await strona.waitForFunction(() => document.querySelector("#dymek") && !document.querySelector("#dymek").hidden, null, { timeout: 3000 });
  wynik("dymki: dymek po najechaniu na nagłówek kolumny", /usługi/i.test(await strona.locator("#dymek").innerText()));
  await strona.keyboard.press("Escape");
  wynik("dymki: Esc chowa dymek", await strona.locator("#dymek").isHidden());
  wynik("siatka: jeden punkt wejścia", (await strona.locator('#tabela-uslugi [tabindex="0"]').count()) === 1);
  await strona.keyboard.press("Shift");
  await strona.locator('#tabela-uslugi [tabindex="0"]').focus();
  await strona.keyboard.press("ArrowDown");
  await strona.keyboard.press("ArrowRight");
  // Pierwsza kolumna to pole zaznaczania hurtowego, więc do kolumny stanu są dwa kroki w prawo.
  if ((await strona.evaluate(() => document.activeElement.closest("td,th").getAttribute("data-klucz"))).endsWith("|jednostka")) await strona.keyboard.press("ArrowRight");
  const kluczSiatki = await strona.evaluate(() => document.activeElement.closest("td,th").getAttribute("data-klucz"));
  wynik("siatka: strzałki przesuwają fokus i pokazują dymek", kluczSiatki.endsWith("|stan") && (await strona.locator("#dymek").isVisible()), kluczSiatki + " dymek: " + (await strona.locator("#dymek").isVisible()));
  const bezOpisu = await strona.evaluate(() => [...document.querySelectorAll("#widok button, #gora button")].filter((b) => !b.closest("[data-opis]") && !b.closest("[data-opis-ref]")).map((b) => b.textContent.trim() || b.getAttribute("aria-label")));
  wynik("dymki: każdy przycisk ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));
  wynik("dymki: każda kolumna ma opis", (await strona.evaluate(() => [...document.querySelectorAll("th")].filter((t) => !t.hasAttribute("data-opis") && !t.hasAttribute("data-opis-ref")).length)) === 0);
  for (const trasa of ["#/serwer/danaco-nexus/pamiec/procesy", "#/serwer/danaco-nexus/procesy", "#/serwer/danaco-nexus/sesje", "#/serwer/danaco-nexus/siec", "#/serwer/danaco-nexus/kontenery", "#/serwer/danaco-nexus/naprawy"]) {
    await przejdz(strona, trasa);
    const refy = await strona.evaluate(() => [...document.querySelectorAll("#widok [data-opis-ref]")].filter((e) => e.getClientRects().length).map((e) => e.getAttribute("data-opis-ref")));
    const brakujace = [];
    for (const ref of new Set(refy)) {
      const el = strona.locator(`#widok [data-opis-ref="${ref}"]:visible`).first();
      await el.scrollIntoViewIfNeeded();
      await strona.keyboard.press("Shift");
      await el.focus();
      if (!(await strona.locator("#dymek").isVisible()) || !(await strona.locator("#dymek").innerText()).trim()) brakujace.push(ref);
    }
    wynik(`dymki ${trasa}: wszystkie odwołania do rejestru opisów dają dymek`, brakujace.length === 0, brakujace.join(", "));
  }
  await przejdz(strona, "#/serwer/danaco-nexus/pamiec/procesy");
  const przyciskKrytycznego = strona.locator("#tabela-najwieksze tbody tr", { hasText: "systemd" }).first().locator("button", { hasText: "Zakończ" });
  await przyciskKrytycznego.scrollIntoViewIfNeeded();
  await strona.keyboard.press("Shift");
  await przyciskKrytycznego.focus();
  await strona.locator("#dymek").waitFor({ state: "visible", timeout: 3000 }).catch(() => {});
  const opisKrytycznego = await przyciskKrytycznego.getAttribute("data-opis");
  wynik("klawiatura: opis zakończenia procesu krytycznego w dymku po fokusie przycisku", (await strona.locator("#dymek").isVisible()) && (await strona.locator("#dymek").innerText()).includes("proces krytyczny dla serwera"), opisKrytycznego);
  await przejdz(strona, "#/serwer/danaco-nexus/procesy");
  const wiszacy = strona.locator("#tabela-procesy tbody tr", { hasText: "tar" }).first();
  wynik("procesy: proces czekający na dysk ma przycisk „Zakończ” i plakietkę „Czeka na dysk”", (await wiszacy.locator("button", { hasText: "Zakończ" }).count()) === 1 && /Czeka na dysk/.test(await wiszacy.innerText()));
  await strona.keyboard.press("Shift+?");
  await strona.locator("#okno-skrotow").waitFor({ state: "visible", timeout: 5000 });
  wynik("klawiatura: znak zapytania otwiera okno skrótów", /Skróty klawiszowe/.test(await strona.locator("#okno-skrotow").innerText()));
  await strona.locator("#okno-skrotow a", { hasText: "Pełna pomoc" }).click();
  await czekajNaTytul(strona, /Jak czytać/);
  wynik("klawiatura: z okna skrótów do pełnej pomocy", (await strona.evaluate(() => location.hash)) === "#/pomoc");
  await strona.setViewportSize({ width: 820, height: 900 });
  await strona.locator("#przycisk-panelu").click();
  wynik("panel stron: przycisk otwiera panel ze wszystkimi stronami", await strona.locator("#panel-nawigacji").isVisible() && (await strona.locator("#przycisk-panelu").getAttribute("aria-expanded")) === "true");
  await strona.keyboard.press("Escape");
  wynik("panel stron: Esc zamyka panel i oddaje fokus", (await strona.locator("#panel-nawigacji").isHidden()) && (await strona.evaluate(() => document.activeElement.id)) === "przycisk-panelu");
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/pamiec"));
  await naZywo(strona);
  await strona.setViewportSize({ width: 400, height: 900 });
  const lista = strona.locator("#lista-obszarow");
  const ukryta = await lista.isHidden();
  await strona.locator(".obszary-rozwin").click();
  wynik("panel obszarów: na telefonie lista obszarów rozwija się przyciskiem", ukryta && (await lista.isVisible()));
  wynik("dymki i klawiatura: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Okno naprawy ---------- */

async function scenariuszOkienNaprawy(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/uslugi/danaco-nexus-api.service"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const tytulOkna = async () => (await okno.locator("h2").innerText()).trim();
  const tekst = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const otworzOkno = async () => { await strona.locator(".panel-akcji button", { hasText: "Uruchom ponownie" }).click(); };
  const zamknij = async () => { await strona.keyboard.press("Escape"); await okno.evaluate((d) => !d.open); };
  const bezOpisu = [];
  const sprawdzOpisyPrzyciskow = async (faza) => {
    for (const t of await okno.evaluate((d) => [...d.querySelectorAll("button")].filter((b) => !b.closest("[data-opis]")).map((b) => b.textContent.trim() || b.getAttribute("aria-label")))) bezOpisu.push(faza + ": " + t);
  };

  await stub("/_scenariusz", { przygotuj: "cel-zmienil-sie", wykonaj: "ok", wygasa_s: 120 });
  await otworzOkno();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  await sprawdzOpisyPrzyciskow("błąd");
  wynik("okno: odmowa przygotowania pokazuje komunikat usługi", (await tytulOkna()) === "Naprawa się nie udała" && /Komunikat usługi dla kodu cel-zmienil-sie/.test(await tekst()));
  await zamknij();

  await stub("/_scenariusz", { przygotuj: "smieci" });
  await otworzOkno();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("okno: odpowiedź nie-JSON nie pokazuje surowej treści", /nie rozumie/.test(await tekst()) && !/<html>/.test(await tekst()));
  await zamknij();

  await stub("/_scenariusz", { przygotuj: "zerwij" });
  await otworzOkno();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("okno: zerwane połączenie daje komunikat o braku łączności", /Nie udało się połączyć/.test(await tekst()));
  await zamknij();

  await stub("/_scenariusz", { przygotuj: "ok", wygasa_s: 3 });
  await otworzOkno();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  await sprawdzOpisyPrzyciskow("potwierdzenie");
  wynik("okno: zalogowany nie wpisuje hasła przy naprawie", (await okno.locator("input[type=password]").count()) === 0);
  wynik("okno: opis z usługi, ryzyko i możliwość cofnięcia", /Wykonać akcję restart-uslugi/.test(await tekst()) && /Ryzyko średnie/.test(await tekst()) && /Częściowo\./.test(await tekst()));
  await strona.waitForFunction(() => document.querySelector("#okno-akcji h2").textContent === "Czas na potwierdzenie minął", null, { timeout: 8000 });
  await sprawdzOpisyPrzyciskow("wygaśnięcie");
  await stub("/_scenariusz", { wygasa_s: 120 });
  await okno.locator("#okno-ponow").click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("okno: po wygaśnięciu można otworzyć potwierdzenie ponownie", /Potwierdź w ciągu/.test(await tekst()));
  await zamknij();

  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok" });
  await otworzOkno();
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  await sprawdzOpisyPrzyciskow("sukces");
  wynik("okno: sukces ze szczegółami po polsku", (await tytulOkna()) === "Naprawa wykonana" && /Stan po zmianie działa/.test(await tekst()) && !/\b(active|running)\b/.test(await tekst()), await tekst());
  await zamknij();
  wynik("okno: po zamknięciu fokus wraca do przycisku", /Uruchom ponownie/.test(await strona.evaluate(() => document.activeElement.textContent)));

  await stub("/_scenariusz", { wykonaj: "zerwij" });
  await otworzOkno();
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("okno: utrata połączenia w trakcie naprawy daje uczciwy komunikat", /Nie wiadomo, czy naprawa została wykonana/.test(await tekst()));
  await zamknij();
  wynik("okno: każdy przycisk okna naprawy ma opis we wszystkich fazach", bezOpisu.length === 0, bezOpisu.join(" | "));
  wynik("okno: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Zarządzanie usługami ---------- */

async function scenariuszZarzadzaniaUslugami(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/uslugi"));
  await naZywo(strona);
  const tabela = strona.locator("#tabela-uslugi");
  const wiersz = (nazwa) => tabela.locator("tr", { has: strona.locator(`a:text-is("${nazwa}")`) });
  const wybierzFiltr = async (tekst) => { await wybierzOpcjeFiltra(strona, tekst); };
  const nazwy = async () => (await tabela.locator("tbody td.tabela-komorka-glowna a").allInnerTexts()).map((t) => t.trim());
  const szukaj = async (tekst) => { await strona.locator(".pole-szukaj").fill(tekst); };

  const etykietyFiltrow = await etykietyOpcjiFiltra(strona);
  wynik("usługi: filtry wszystkie, Danaco, działające, zatrzymane, z błędem", JSON.stringify(etykietyFiltrow) === JSON.stringify(["Wszystkie", "Danaco", "Działające", "Zatrzymane", "Z błędem"]), etykietyFiltrow.join(", "));
  await wybierzFiltr("Z błędem");
  wynik("usługi: filtr „Z błędem” pokazuje tylko usługi z błędem", JSON.stringify(await nazwy()) === JSON.stringify(["danaco-zapis-kontrola.service"]), (await nazwy()).join(", "));
  await wybierzFiltr("Zatrzymane");
  const zatrzymane = await nazwy();
  wynik("usługi: filtr „Zatrzymane” obejmuje także usługi dodatkowe (wyłączona, statyczna, zamaskowana)", ["danaco-kosz-czysc.service", "danaco-wylaczona-probna.service", "zablokowana-probna.service"].every((n) => zatrzymane.includes(n)), zatrzymane.join(", "));
  await wybierzFiltr("Działające");
  wynik("usługi: filtr „Działające” nie pokazuje zatrzymanych", !(await nazwy()).includes("danaco-kosz-czysc.service") && (await nazwy()).includes("danaco-caddy.service"));
  await wybierzFiltr("Danaco");
  wynik("usługi: filtr „Danaco” pokazuje tylko usługi Danaco", (await nazwy()).length > 0 && (await nazwy()).every((n) => n.startsWith("danaco-")));
  await wybierzFiltr("Wszystkie");
  await szukaj("zablokowana");
  wynik("usługi: szukanie po nazwie", JSON.stringify(await nazwy()) === JSON.stringify(["zablokowana-probna.service"]));
  wynik("usługi: zamaskowana ma etykietę z powodem zamiast przycisków", /Zamaskowana/.test(await wiersz("zablokowana-probna.service").innerText()) && (await wiersz("zablokowana-probna.service").locator("button").count()) === 0);
  await szukaj("");

  await wybierzFiltr("Wszystkie");
  const api = wiersz("danaco-nexus-api.service");
  await api.scrollIntoViewIfNeeded();
  const przyciskiApi = (await api.locator("button").allTextContents()).map((t) => t.trim()).sort();
  wynik("usługi: działająca zwykła usługa ma „Uruchom ponownie” i „Zatrzymaj”", JSON.stringify(przyciskiApi) === JSON.stringify(["Uruchom ponownie", "Zatrzymaj"]), przyciskiApi.join("|"));
  await szukaj("ssh");
  const przyciskiSsh = (await wiersz("ssh.service").locator("button").allTextContents()).map((t) => t.trim()).sort();
  wynik("usługi: SSH (usługa krytyczna) ma „Uruchom ponownie” i „Zatrzymaj”, bez etykiety „Chroniona”", !/Chroniona/.test(await wiersz("ssh.service").innerText()) && JSON.stringify(przyciskiSsh) === JSON.stringify(["Uruchom ponownie", "Zatrzymaj"]), przyciskiSsh.join("|"));
  await szukaj("caddy");
  const caddy = (await wiersz("danaco-caddy.service").locator("button").allTextContents()).map((t) => t.trim()).sort();
  wynik("usługi: Caddy ma „Uruchom ponownie” i „Zatrzymaj”", JSON.stringify(caddy) === JSON.stringify(["Uruchom ponownie", "Zatrzymaj"]), caddy.join("|"));
  await szukaj("");
  await wybierzFiltr("Wszystkie");

  const okno = strona.locator("#okno-akcji");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const zamknij = async () => { await strona.keyboard.press("Escape"); await okno.evaluate((d) => !d.open); };

  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/danaco-nexus-api.service");
  const panel = strona.locator(".panel-akcji");
  const przyciskiPanelu = async () => (await panel.locator("button").allTextContents()).map((t) => t.trim());
  wynik("usługa działająca: panel „Co możesz zrobić” ma Uruchom ponownie, Zatrzymaj i Wyłącz przy starcie", JSON.stringify((await przyciskiPanelu()).sort()) === JSON.stringify(["Uruchom ponownie", "Wyłącz przy starcie", "Zatrzymaj"]), (await przyciskiPanelu()).join("|"));
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120 });
  await panel.locator("button", { hasText: "Zatrzymaj" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const zapytanie = (await licznik()).ostatniePrzygotowanie;
  wynik("zatrzymanie: okno wysyła akcję i nazwę usługi", zapytanie && zapytanie.akcja === "zatrzymaj-usluge" && zapytanie.cel.jednostka === "danaco-nexus-api.service" && zapytanie.serwer === "danaco-nexus", JSON.stringify(zapytanie));
  wynik("zatrzymanie: okno pokazuje zależne usługi i witryny", /Zatrzymają się razem z nią danaco-worker-probny\.service/.test(await tekstOkna()) && /Witryny kierujące do niej ruch panel\.example\.pl/.test(await tekstOkna()), await tekstOkna());
  wynik("zatrzymanie: tytuł okna po polsku", (await okno.locator("h2").innerText()).trim() === "Zatrzymać usługę?");
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("zatrzymanie: wynik prostym językiem", (await okno.locator("h2").innerText()).trim() === "Naprawa wykonana" && /Akcja została wykonana/.test(await tekstOkna()));
  await zamknij();

  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/danaco-kosz-czysc.service");
  wynik("usługa zatrzymana: panel ma Uruchom i Włącz przy starcie", JSON.stringify((await przyciskiPanelu()).sort()) === JSON.stringify(["Uruchom", "Włącz przy starcie"]), (await przyciskiPanelu()).join("|"));
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "blad-z-dziennikiem", wygasa_s: 120 });
  await panel.locator("button", { hasText: /^Uruchom$/ }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("uruchomienie: tytuł i przycisk okna po polsku", (await okno.locator("h2").innerText()).trim() === "Uruchomić usługę?" && (await okno.locator("#okno-wykonaj").textContent()).trim() === "Uruchom");
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("błąd startu: komunikat i ostatnie wiersze dziennika", /start zakończył się błędem/.test(await tekstOkna()) && /brak pliku ustawień/.test(await okno.locator(".dziennik-bledu pre").innerText()), await tekstOkna());
  await zamknij();

  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/ssh.service");
  wynik("usługa krytyczna (SSH): panel ma uruchomienie ponowne, zatrzymanie i wyłączenie, bez napisu o ochronie", JSON.stringify((await przyciskiPanelu()).sort()) === JSON.stringify(["Uruchom ponownie", "Wyłącz przy starcie", "Zatrzymaj"]) && !/chronion|Zatrzymanie odcięłoby/i.test(await panel.innerText()), await panel.innerText());
  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/danaco-caddy.service");
  wynik("Caddy: uruchomienie ponowne i zatrzymanie jak każda usługa, bez powodu blokady", (await przyciskiPanelu()).includes("Uruchom ponownie") && (await przyciskiPanelu()).includes("Zatrzymaj") && !/chronion/i.test(await panel.innerText()), await panel.innerText());
  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/danaco-zadanie-statyczne.service");
  wynik("usługa statyczna: Uruchom, a włączanie z powodem", JSON.stringify(await przyciskiPanelu()) === JSON.stringify(["Uruchom"]) && /usługa wbudowana/.test(await panel.innerText()), await panel.innerText());
  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/zablokowana-probna.service");
  wynik("usługa zamaskowana: brak przycisków i powód", (await panel.locator("button").count()) === 0 && /zamaskowana/.test(await panel.innerText()), await panel.innerText());
  wynik("usługi: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszLogowania(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, { bezSesji: true });
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120 });
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/uslugi/danaco-nexus-api.service"));
  const ekran = strona.locator("#logowanie");
  const tekstEkranu = async () => (await ekran.innerText()).replace(/\s+/g, " ");
  const przycisk = strona.locator("#logowanie-zaloguj");
  await strona.waitForFunction(() => !document.querySelector("#logowanie-zaloguj")?.disabled, null, { timeout: 15000 });
  const ukryte = await strona.evaluate(() => ({ tresc: getComputedStyle(document.querySelector("#tresc")).display, nawigacja: getComputedStyle(document.querySelector(".naglowek-nawigacja")).display }));
  wynik("logowanie: bez hasła widać tylko ekran logowania", (await ekran.isVisible()) && ukryte.tresc === "none" && ukryte.nawigacja === "none" && !/Połączono|nie odpowiada|null|undefined/.test(await tekstEkranu()), JSON.stringify(ukryte));
  wynik("logowanie: bez hasła strona nie pobiera stanu", (await licznik()).stan === 0);
  await przycisk.click();
  wynik("logowanie: puste hasło jest odrzucane", /Wpisz hasło/.test(await strona.locator("#logowanie-blad-tekst").innerText()));
  await strona.locator("#logowanie-haslo").fill("zle");
  await przycisk.click();
  await strona.waitForFunction(() => /nieprawidłowe/.test(document.querySelector("#logowanie-blad-tekst")?.textContent || ""), null, { timeout: 8000 });
  wynik("logowanie: złe hasło zostawia ekran logowania", await ekran.isVisible());
  await strona.locator("#logowanie-haslo").fill("dobre");
  await strona.locator("#logowanie-haslo").press("Enter");
  await strona.locator("#logowanie-wyslij-kod").waitFor({ timeout: 8000 });
  wynik("logowanie: po haśle drugi krok, bez danych", (await ekran.isVisible()) && /Potwierdź, że to Ty/.test(await tekstEkranu()) && (await licznik()).stan === 0);
  await strona.locator("#logowanie-wyslij-kod").click();
  await strona.locator("#logowanie-kod").waitFor({ timeout: 8000 });
  await strona.locator("#logowanie-kod").fill("000000");
  await strona.locator("#logowanie-kod").press("Enter");
  await strona.waitForFunction(() => /nieprawidłowy/.test(document.querySelector("#logowanie-blad-tekst")?.textContent || ""), null, { timeout: 8000 });
  wynik("logowanie: zły kod zostawia ekran logowania", await ekran.isVisible());
  await strona.locator("#logowanie-kod").fill("123456");
  await strona.locator("#logowanie-kod").press("Enter");
  await naZywo(strona);
  wynik("logowanie: hasło i kod z e-maila otwierają stronę", !(await ekran.isVisible()) && /danaco-nexus-api/.test(await tytul(strona)));
  wynik("logowanie: stan pobierany z kluczem sesji", (await licznik()).autoryzacja === "Bearer sesja-2");

  const okno = strona.locator("#okno-akcji");
  await strona.locator(".panel-akcji button", { hasText: "Uruchom ponownie" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("logowanie: naprawa nie pyta o hasło", (await okno.locator("input[type=password]").count()) === 0);
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  const wyslane = (await licznik()).ostatnieWykonanie;
  wynik("logowanie: naprawa wysłana bez hasła, z kluczem sesji", wyslane && !wyslane.haslo && wyslane.autoryzacja === "Bearer sesja-2", JSON.stringify(wyslane));
  await strona.keyboard.press("Escape");

  await strona.reload();
  await naZywo(strona);
  wynik("logowanie: po odświeżeniu karta zostaje zalogowana", !(await ekran.isVisible()));

  await stub("/_scenariusz", { sesja: "wygasla" });
  await strona.waitForFunction(() => !document.querySelector("#logowanie").hidden, null, { timeout: 15000 });
  wynik("logowanie: wygaśnięcie sesji wraca do logowania z wyjaśnieniem", /Sesja wygasła/.test(await tekstEkranu()) && (await strona.evaluate(() => document.querySelectorAll("#widok .tabela, #widok table").length)) >= 0);
  await stub("/_scenariusz", { sesja: "ok" });
  await strona.locator("#logowanie-haslo").fill("dobre");
  await strona.locator("#logowanie-zaloguj").click();
  await strona.locator("#logowanie-wyslij-kod").click();
  await strona.locator("#logowanie-kod").fill("123456");
  await strona.locator("#logowanie-zaloguj").click();
  await naZywo(strona);
  await strona.locator("#przycisk-wyloguj").click();
  await strona.waitForFunction(() => !document.querySelector("#logowanie").hidden, null, { timeout: 8000 });
  // Strona najpierw wylogowuje się u siebie (ekran logowania), a dopiero potem wysyła wylogowanie do usługi.
  await czekajNaLicznik((l) => l.wyloguj >= 1);
  wynik("logowanie: kłódka wylogowuje i wysyła wylogowanie", (await licznik()).wyloguj === 1 && !(await strona.evaluate(() => sessionStorage.getItem("danaco-diagnostic-sesja"))));
  wynik("logowanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszBlokadyHasla(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, { bezSesji: true });
  await strona.goto(plik("zywa.html"));
  await strona.waitForFunction(() => !document.querySelector("#logowanie-zaloguj")?.disabled, null, { timeout: 15000 });
  await strona.locator("#logowanie-haslo").fill("zablokowane");
  await strona.locator("#logowanie-zaloguj").click();
  await strona.waitForFunction(() => /zablokowane/.test(document.querySelector("#logowanie-blad-tekst")?.textContent || ""), null, { timeout: 8000 });
  const przyciski = { zaloguj: await strona.locator("#logowanie-zaloguj").isDisabled(), niePamietam: await strona.locator("#logowanie-nie-pamietam").isDisabled() };
  wynik("blokada hasła: logowanie wyłączone, „Nie pamiętam hasła” dostępne", przyciski.zaloguj && !przyciski.niePamietam, JSON.stringify(przyciski));
  await strona.goto(plik("zywa.html", "?reset=bilet-1"));
  await strona.locator("#logowanie-nowe").waitFor({ timeout: 15000 });
  const formularz = { kod: await strona.locator("#logowanie-kod").count(), adres: await strona.evaluate(() => location.search) };
  wynik("blokada hasła: link z e-maila otwiera nowe hasło bez kodu i znika z adresu", formularz.kod === 0 && formularz.adres === "", JSON.stringify(formularz));
  await strona.locator("#logowanie-nowe").fill("odzyskane-1");
  await strona.locator("#logowanie-powtorz").fill("odzyskane-1");
  await strona.locator("#logowanie-zaloguj").click();
  await naZywo(strona);
  wynik("blokada hasła: nowe hasło z linku loguje od razu", !(await strona.locator("#logowanie").isVisible()) && (await licznik()).bilet === 1);
  wynik("blokada hasła: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}
async function scenariuszProfiluIResetu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120, sesja: "ok" });
  await strona.goto(plik("zywa.html", "#/profil"));
  await naZywo(strona);
  await strona.locator("#profil-obecne").waitFor({ timeout: 10000 });
  const widok = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("profil: sekcje hasła, adresu, urządzeń i zalogowanych urządzeń", /Hasło/.test(widok) && /wlasciciel@example\.pl/.test(widok) && /Komputer z Windows/.test(widok) && /To urządzenie/.test(widok), widok.slice(0, 300));
  await strona.locator("#profil-obecne").fill("dobre");
  await strona.locator("#profil-nowe").fill("nowe-haslo-1");
  await strona.locator("#profil-powtorz").fill("inne-haslo-1");
  await strona.locator("#profil-powtorz").press("Enter");
  wynik("profil: różne powtórzenie odrzucone bez wysyłki", /różnią/.test(await strona.locator("#widok").innerText()) && !(await licznik()).zmianaHasla);
  await strona.locator("#profil-powtorz").fill("nowe-haslo-1");
  await strona.locator("#profil-powtorz").press("Enter");
  await strona.waitForFunction(() => /Hasło zmienione/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("profil: zmiana hasła wysłana i potwierdzona", (await licznik()).zmianaHasla.nowe === "nowe-haslo-1");
  await strona.locator("#widok li", { hasText: "178.43.193.50" }).locator("button").click();
  // Samo „wylogowane” jest już w komunikacie o zmianie hasła („inne urządzenia zostały wylogowane”), więc czekanie idzie na komunikat tego działania.
  await strona.waitForFunction(() => /Urządzenie wylogowane/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("profil: wylogowanie innego urządzenia", (await licznik()).wylogowanaSesja === "s2");
  await strona.locator("#przycisk-wyloguj").click();
  await strona.locator("#logowanie-nie-pamietam").click();
  await strona.locator("#logowanie-nowe").waitFor({ timeout: 8000 });
  await strona.locator("#logowanie-kod").fill("123456");
  await strona.locator("#logowanie-nowe").fill("odzyskane-1");
  await strona.locator("#logowanie-powtorz").fill("odzyskane-1");
  await strona.locator("#logowanie-zaloguj").click();
  await strona.waitForFunction(() => document.querySelector("#logowanie").hidden || /nieprawid|różnią|Wpisz/.test(document.querySelector("#logowanie-blad-tekst")?.textContent || ""), null, { timeout: 8000 });
  const poResecie = { ekran: await strona.locator("#logowanie").isVisible(), reset: (await licznik()).reset, blad: await strona.evaluate(() => document.querySelector("#logowanie-blad-tekst")?.textContent || "") };
  wynik("reset: kod i nowe hasło logują od razu", !poResecie.ekran && poResecie.reset === 1, JSON.stringify(poResecie));
  wynik("profil i reset: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

// Aplikacja na telefon: manifest, service worker i sekcja „Telefon i powiadomienia”. Strona idzie z adresu http://127.0.0.1
// (kontekst bezpieczny), bo z dysku skrypt powiadomień się nie zarejestruje; subskrypcję push podmienia mock, bo prawdziwa
// wymaga usługi Google.
const MOCK_PUSH = () => {
  // Subskrypcja przeżywa odświeżenie strony jak prawdziwa: stan trzyma localStorage.
  const odczytaj = () => {
    if (!localStorage.getItem("mock-push")) return null;
    return {
      endpoint: "https://fcm.googleapis.com/fcm/send/probne-urzadzenie",
      options: { applicationServerKey: new Uint8Array(JSON.parse(localStorage.getItem("mock-push"))).buffer },
      toJSON() { return { endpoint: this.endpoint, expirationTime: null, keys: { p256dh: "BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8", auth: "BTBZMqHH6r4Tts7J_aSIgg" } }; },
      async unsubscribe() { localStorage.removeItem("mock-push"); return true; },
    };
  };
  const podmien = (nazwa, funkcja) => Object.defineProperty(PushManager.prototype, nazwa, { value: funkcja, configurable: true });
  podmien("getSubscription", async () => odczytaj());
  podmien("subscribe", async (opcje) => {
    localStorage.setItem("mock-push", JSON.stringify(Array.from(opcje.applicationServerKey)));
    return odczytaj();
  });
  Object.defineProperty(Notification, "requestPermission", { value: async () => "granted", configurable: true });
};
const UA_IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1";
const widokTekst = async (strona) => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
// Dodawanie urządzenia z kluczem dostępu: wirtualny uwierzytelniacz Chromium zachowuje się jak Windows Hello. Strona idzie z
// http://localhost, bo identyfikator strony (rpId) nie może być adresem IP.
async function scenariuszKluczaDostepu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120, sesja: "ok", dodawanieUrzadzen: true });
  const cdp = await kontekst.newCDPSession(strona);
  await cdp.send("WebAuthn.enable");
  await cdp.send("WebAuthn.addVirtualAuthenticator", { options: { protocol: "ctap2", transport: "internal", hasResidentKey: true, hasUserVerification: true, isUserVerified: true, automaticPresenceSimulation: true } });
  await strona.goto(STUB.replace("127.0.0.1", "localhost") + "/#/profil");
  await naZywo(strona);
  const dodaj = strona.getByRole("button", { name: "Dodaj to urządzenie" });
  await dodaj.waitFor({ timeout: 10000 });
  await dodaj.click();
  await strona.waitForFunction(() => /Urządzenie dodane\./.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("klucz dostępu: pierwsze dodanie urządzenia trafia do usługi", (await licznik()).urzadzenia === 1);
  await strona.getByRole("button", { name: "Dodaj to urządzenie" }).click();
  await strona.waitForFunction(() => /To urządzenie jest już na liście\./.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  const widok = await widokTekst(strona);
  wynik("klucz dostępu: to samo urządzenie dodane ponownie nie jest błędem i nie trafia drugi raz do usługi", (await licznik()).urzadzenia === 1 && !/Nie udało się dodać/.test(widok), widok.slice(0, 300));
  wynik("klucz dostępu: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszTelefonu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await kontekst.addInitScript(MOCK_PUSH);
  await strona.goto(STUB + "/#/profil");
  await strona.locator("text=Telefon i powiadomienia").first().waitFor({ timeout: 10000 });
  const manifest = await (await fetch(STUB + "/manifest.webmanifest")).json();
  const ikony = await Promise.all(manifest.icons.map(async (i) => { const r = await fetch(STUB + i.src); return r.status === 200 && r.headers.get("content-type") === "image/png"; }));
  wynik("telefon: manifest z nazwą, trybem aplikacji i dostępnymi ikonami", manifest.name === "Danaco Diagnostyka" && manifest.short_name === "Diagnostyka" && manifest.display === "standalone" && manifest.start_url === "/" && manifest.scope === "/"
    && manifest.icons.some((i) => i.sizes === "192x192") && manifest.icons.some((i) => i.sizes === "512x512") && manifest.icons.some((i) => i.purpose === "maskable") && ikony.every(Boolean), JSON.stringify(manifest));
  wynik("telefon: strona wskazuje manifest i ikonę dla iPhone'a", await strona.evaluate(() => document.querySelector('link[rel="manifest"]').getAttribute("href") === "/manifest.webmanifest" && document.querySelector('link[rel="apple-touch-icon"]').getAttribute("href") === "/ikony/apple-touch-ikona.png"));
  const skrypt = await strona.evaluate(async () => { const r = await navigator.serviceWorker.ready; return { adres: r.active.scriptURL, zakres: r.scope }; });
  wynik("telefon: service worker zarejestrowany i aktywny", skrypt.adres.endsWith("/service-worker.js") && skrypt.zakres === STUB + "/", JSON.stringify(skrypt));
  let widok = await widokTekst(strona);
  wynik("telefon: sekcja bez urządzeń i przycisk włączenia", /Powiadomienia nie są włączone na żadnym urządzeniu/.test(widok) && /Włącz powiadomienia na tym urządzeniu/i.test(widok) && !/Wyślij próbne powiadomienie/i.test(widok), widok.slice(0, 400));
  await strona.getByRole("button", { name: "Włącz powiadomienia na tym urządzeniu" }).click();
  await strona.waitForFunction(() => /Powiadomienia włączone na tym urządzeniu/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  const zapis = (await licznik()).subskrypcja;
  wynik("telefon: subskrypcja wysłana do usługi z kluczami i nazwą urządzenia", !!zapis && zapis.subskrypcja.endpoint.startsWith("https://fcm.googleapis.com/") && !!zapis.subskrypcja.keys.p256dh && !!zapis.subskrypcja.keys.auth && zapis.nazwa.length > 0, JSON.stringify(zapis));
  await strona.waitForFunction(() => /to urządzenie/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  widok = await widokTekst(strona);
  wynik("telefon: urządzenie na liście i bez drugiego przycisku włączenia", /to urządzenie/.test(widok) && !/Włącz powiadomienia na tym urządzeniu/i.test(widok) && /Wyślij próbne powiadomienie/i.test(widok), widok.slice(0, 500));
  await strona.getByRole("button", { name: "Wyślij próbne powiadomienie" }).click();
  await strona.waitForFunction(() => /Wysłano na 1 urządzenie/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("telefon: próbne powiadomienie zlecone", (await licznik()).proba === 1);
  await strona.reload();
  await strona.waitForFunction(() => /to urządzenie/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("telefon: po odświeżeniu strona rozpoznaje to urządzenie", true);
  await strona.locator("#widok li", { hasText: "to urządzenie" }).getByRole("button", { name: "Usuń" }).click();
  await strona.waitForFunction(() => /Powiadomienia nie są włączone na żadnym urządzeniu/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  // Lista urządzeń odświeża się równolegle z wyłączaniem subskrypcji w przeglądarce, więc jej treść nie oznacza końca wyłączania.
  const po = await doczekaj(() => strona.evaluate(async () => (await (await navigator.serviceWorker.ready).pushManager.getSubscription()) === null));
  wynik("telefon: usunięcie wyłącza też subskrypcję w przeglądarce", !!(await licznik()).usunietePowiadomienia && po);

  await strona.evaluate(() => window.dispatchEvent(Object.assign(new Event("beforeinstallprompt"), { prompt() {}, userChoice: Promise.resolve({ outcome: "accepted" }) })));
  await strona.getByRole("button", { name: "Zainstaluj aplikację" }).click();
  await strona.waitForFunction(() => /Aplikacja zainstalowana/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("telefon: przycisk instalacji aplikacji po zdarzeniu przeglądarki", true);
  wynik("telefon: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();

  const iphone = await otworz(przegladarka, { userAgent: UA_IPHONE, szerokosc: 390, wysokosc: 844 });
  await iphone.strona.goto(STUB + "/#/profil");
  await iphone.strona.locator("text=Telefon i powiadomienia").first().waitFor({ timeout: 10000 });
  widok = await widokTekst(iphone.strona);
  wynik("telefon: iPhone w przeglądarce pokazuje 3 kroki dodania do ekranu początkowego", /Dodaj do ekranu początkowego/.test(widok) && (await iphone.strona.locator("ol.telefon-kroki li").count()) === 3, widok.slice(0, 500));
  await iphone.kontekst.close();
  const aplikacjaIphone = await otworz(przegladarka, { userAgent: UA_IPHONE, szerokosc: 390, wysokosc: 844 });
  await aplikacjaIphone.kontekst.addInitScript(() => { Object.defineProperty(navigator, "standalone", { value: true }); });
  await aplikacjaIphone.strona.goto(STUB + "/#/profil");
  await aplikacjaIphone.strona.locator("text=Telefon i powiadomienia").first().waitFor({ timeout: 10000 });
  wynik("telefon: iPhone uruchomiony jako aplikacja bez instrukcji", (await aplikacjaIphone.strona.locator("ol.telefon-kroki").count()) === 0);
  await aplikacjaIphone.kontekst.close();
}

async function scenariuszDodawaniaSerwera(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await kontekst.grantPermissions(["clipboard-read", "clipboard-write"]);
  await stub("/_scenariusz", { dodawanie: "ok" });
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  await strona.locator("a", { hasText: "Dodaj serwer" }).click();
  await strona.locator("#serwer-nowy-nazwa").waitFor({ timeout: 8000 });
  wynik("dodawanie: formularz z kontem danaco-official", (await strona.locator("#serwer-nowy-konto").inputValue()) === "danaco-official");
  await strona.locator("#serwer-nowy-nazwa").fill("Zła Nazwa");
  await strona.locator("#serwer-nowy-adres").fill("51.68.10.20");
  await strona.locator("#serwer-nowy-adres").press("Enter");
  await strona.waitForFunction(() => /małe litery/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("dodawanie: błąd nazwy z usługi widoczny przy formularzu", true);
  await strona.locator("#serwer-nowy-nazwa").fill("danaco-backup");
  await strona.locator("button", { hasText: "Dodaj serwer" }).click();
  await strona.waitForFunction(() => /dodany/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  const zrobione = await strona.locator(".serwery-dodawanie-etap-zrobione").count();
  wynik("dodawanie: trzy etapy zakończone i komunikat sukcesu", zrobione === 3 && (await licznik()).dodanie.nazwa === "danaco-backup", "zrobione: " + zrobione);
  await strona.locator("button", { hasText: "Dodaj kolejny serwer" }).click();
  await stub("/_scenariusz", { dodawanie: "brak-dostepu" });
  await strona.locator("#serwer-nowy-nazwa").fill("danaco-backup");
  await strona.locator("#serwer-nowy-adres").fill("51.68.10.20");
  await strona.locator("#serwer-nowy-adres").press("Enter");
  await strona.locator(".serwery-dodawanie-klucz-publiczny pre").waitFor({ timeout: 10000 });
  wynik("dodawanie: brak dostępu SSH pokazuje klucz publiczny", /ssh-ed25519 AAAA/.test(await strona.locator(".serwery-dodawanie-klucz-publiczny pre").innerText()));
  await strona.locator("button", { hasText: "Kopiuj klucz" }).click();
  await strona.waitForFunction(() => /Skopiowano|ręcznie/.test(document.querySelector(".serwery-dodawanie-klucz-publiczny").textContent), null, { timeout: 5000 });
  wynik("dodawanie: przycisk kopiowania klucza reaguje", true);
  await przejdz(strona, "#/serwer/danaco-server");
  // „Usuń serwer” stoi w menu „Więcej ▾” szkieletu strony; potwierdzenie pokazuje wiersz nad treścią.
  await strona.locator('[data-akcja="more"]').click();
  await strona.locator("button", { hasText: "Usuń serwer" }).click();
  await strona.locator("button", { hasText: "Usuń danaco-server" }).click();
  await strona.waitForFunction(() => location.hash === "#/", null, { timeout: 8000 });
  wynik("usuwanie: potwierdzenie, wywołanie usługi i powrót na pulpit", (await licznik()).usuniety === "danaco-server");
  await przejdz(strona, "#/serwer/danaco-nexus");
  wynik("usuwanie: serwer naprawczy nie ma przycisku usunięcia", (await strona.locator("button", { hasText: "Usuń serwer" }).count()) === 0);
  wynik("dodawanie i usuwanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszEksploratora(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await strona.locator('a[href="#/serwer/danaco-nexus/pliki"]').first().click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  wynik("pliki: katalog główny z katalogami na początku", /danaco/.test(await strona.locator(".tabela-plikow tbody tr").first().innerText()));
  await strona.locator(".tabela-plikow a", { hasText: "etc" }).click();
  await strona.waitForFunction(() => /hosts/.test(document.querySelector(".tabela-plikow")?.textContent || ""), null, { timeout: 8000 });
  wynik("pliki: wejście do katalogu zmienia adres i ścieżkę", decodeURIComponent(await strona.evaluate(() => location.hash)).endsWith("/pliki//etc") && /etc/.test(await strona.locator(".eksplorator-sciezka").innerText()));
  await strona.locator(".tabela-plikow a", { hasText: "hosts" }).click();
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  wynik("edycja: treść pliku w edytorze", (await trescEdytora(strona)) === "127.0.0.1 localhost\n");
  await wpiszWEdytorze(strona, "127.0.0.1 localhost\n10.77.0.2 nexus\n");
  await strona.keyboard.press("Control+s");
  await potwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edycja: Ctrl+S zapisuje z czasem zmiany", (await licznik()).zapis.zmieniono_ns === "1" && /nexus/.test((await licznik()).zapis.tresc));
  await strona.locator("a", { hasText: "Zamknij" }).click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await strona.locator(".tabela-plikow a", { hasText: "obraz.bin" }).click();
  await strona.waitForFunction(() => /nie jest plik tekstowy/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edycja: plik binarny proponuje pobranie", (await strona.locator("#widok button", { hasText: "Pobierz" }).count()) === 1);
  await strona.locator("a", { hasText: "Wróć do katalogu" }).click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await strona.locator("button", { hasText: "Nowy katalog" }).click();
  await strona.locator(".eksplorator-nowy-wpis input").fill("nowy-katalog");
  await strona.locator(".eksplorator-nowy-wpis input").press("Enter");
  await strona.waitForFunction(() => /nowy-katalog/.test(document.querySelector(".tabela-plikow")?.textContent || ""), null, { timeout: 8000 });
  wynik("pliki: nowy katalog na liście", true);
  const wiersz = strona.locator(".tabela-plikow tr", { hasText: "hosts" });
  await wiersz.locator("button", { hasText: "Zmień nazwę" }).click();
  await strona.locator(".tabela-plikow input.pole-plikow").fill("hosts.stary");
  await strona.locator(".tabela-plikow input.pole-plikow").press("Enter");
  await strona.waitForFunction(() => /hosts\.stary/.test(document.querySelector(".tabela-plikow")?.textContent || ""), null, { timeout: 8000 });
  wynik("pliki: zmiana nazwy", true);
  const doUsuniecia = strona.locator(".tabela-plikow tr", { hasText: "hosts.stary" });
  await doUsuniecia.locator("button", { hasText: "Usuń" }).click();
  await doUsuniecia.locator("button.przycisk-niebezpieczny").click();
  await strona.waitForFunction(() => /do kosza/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("pliki: usunięcie po potwierdzeniu", (await licznik()).usunietyPlik === "/etc/hosts.stary");
  await strona.locator('input[type="file"][data-klucz^="wyslij-pole"]').setInputFiles({ name: "notatka.txt", mimeType: "text/plain", buffer: Buffer.from("treść notatki") });
  await strona.waitForFunction(() => /Wysłano notatka\.txt/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("pliki: wysłanie pliku do bieżącego katalogu", (await licznik()).wyslany.sciezka === "/etc/notatka.txt");
  await strona.locator('input[type="file"][data-klucz^="wyslij-pole"]').setInputFiles({ name: "notatka.txt", mimeType: "text/plain", buffer: Buffer.from("druga") });
  await strona.locator("button", { hasText: "Zastąp notatka.txt" }).click();
  await strona.waitForFunction(() => /Wysłano notatka\.txt/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("pliki: istniejący plik zastępowany dopiero po potwierdzeniu", (await licznik()).wyslany.nadpisz === "1");
  const pobranie = strona.waitForEvent("download", { timeout: 8000 });
  await strona.locator(".tabela-plikow tr", { hasText: "obraz.bin" }).locator("button", { hasText: "Pobierz" }).click();
  await pobranie;
  wynik("pliki: pobranie przez jednorazowy link", (await licznik()).pobierany === "/etc/obraz.bin");
  await strona.locator(".tabela-plikow a", { hasText: "logo.png" }).click();
  const podglad = await strona.locator("img.eksplorator-podglad-obrazu").waitFor({ timeout: 8000 }).then(() => true, () => false);
  wynik("pliki: podgląd obrazu zamiast komunikatu o pliku binarnym", podglad && (await licznik()).podglad === "/etc/logo.png" && await strona.locator("img.eksplorator-podglad-obrazu").evaluate((i) => i.naturalWidth === 1));
  await strona.locator("a", { hasText: "Wróć do katalogu" }).click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await strona.locator(".tabela-plikow a", { hasText: "caddy" }).click();
  const wierszCaddy = strona.locator(".tabela-plikow tr", { hasText: "Caddyfile" });
  await wierszCaddy.locator("button", { hasText: "Usuń" }).click();
  await wierszCaddy.locator("button.przycisk-niebezpieczny").click();
  await strona.locator("button", { hasText: "Usuń trwale" }).waitFor({ timeout: 8000 });
  wynik("pliki: poza koszem strona pyta o trwałe usunięcie", /nie trafi do kosza/.test(await strona.locator("#widok").innerText()));
  await strona.locator("button", { hasText: "Anuluj" }).click();
  await strona.locator(".tabela-plikow a", { hasText: "Caddyfile" }).click();
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  await wpiszWEdytorze(strona, "a\nb\nc\n");
  wynik("edycja: numery wierszy nadążają za treścią", (await strona.locator(".cm-lineNumbers .cm-gutterElement").allInnerTexts()).filter((x) => /^\d+$/.test(x)).length === 4);
  await strona.evaluate(() => { location.hash = "#/serwer/danaco-nexus/pliki/" + encodeURIComponent("/etc"); });
  await strona.locator("#okno-edytora button", { hasText: "Odrzuć zmiany" }).click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await strona.locator('.eksplorator-idz-do input[aria-label="Szukaj w tym katalogu"]').fill("caddy");
  await strona.locator('.eksplorator-idz-do input[aria-label="Szukaj w tym katalogu"]').press("Enter");
  await strona.waitForFunction(() => /\/etc\/caddy\/Caddyfile/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("pliki: szukanie w podkatalogach", (await licznik()).szukanie.wzor === "caddy");
  await strona.locator("button", { hasText: "Wyczyść wyniki" }).click();
  await strona.locator(".tabela-plikow tr", { hasText: "obraz.bin" }).locator("input[type=checkbox]").check();
  await strona.locator(".tabela-plikow tr", { hasText: "logo.png" }).locator("input[type=checkbox]").check();
  await strona.locator("button", { hasText: "Usuń zaznaczone" }).click();
  await strona.locator("button", { hasText: "Usuń zaznaczone (2)" }).click();
  await strona.waitForFunction(() => /Przeniesiono do kosza: 2/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  // Komunikat pojawia się przed nową listą (strona pobiera ją osobnym zapytaniem), więc czekamy na samą listę.
  const listaBezUsunietych = await strona.waitForFunction(() => !/obraz\.bin|logo\.png/.test(document.querySelector(".tabela-plikow")?.textContent || ""), null, { timeout: 8000 })
    .then(() => true, () => false);
  wynik("pliki: usunięcie kilku zaznaczonych po potwierdzeniu", listaBezUsunietych, (await strona.locator(".tabela-plikow").innerText()).replace(/\s+/g, " ").slice(0, 200));
  await strona.locator('thead input[type="checkbox"]').check();
  wynik("pliki: zaznacz wszystkie", (await strona.locator('tbody input[type="checkbox"]:checked').count()) === (await strona.locator('tbody input[type="checkbox"]').count()));
  wynik("pliki: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Kosz: przeglądanie i przywracanie ---------- */

async function scenariuszKosza(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await przejdz(strona, "#/serwer/danaco-nexus/kosz", true);
  const wiersze = strona.locator(".kosz-tabela tbody tr");
  const nazwy = async () => (await wiersze.locator(".tabela-plikow-kol-nazwa .tabela-plikow-nazwa").allInnerTexts()).map((x) => x.trim());
  wynik("kosz: lista wpisów, najnowsze usunięte na początku", JSON.stringify(await nazwy()) === JSON.stringify(["Caddyfile", "stary-projekt", "raport.txt", "dziennik-tygodnia.log"]), JSON.stringify(await nazwy()));
  const pierwszy = await wiersze.first().innerText();
  // Wpis mocka usunięto 3 godziny temu, więc tuż po północy czasu polskiego strona słusznie mówi „wczoraj”.
  const dzienPolski = (ms) => new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Warsaw" }).format(ms);
  const kiedyUsuniety = dzienPolski(Date.now() - 3 * 3600 * 1000) === dzienPolski(Date.now()) ? /dziś/ : /wczoraj/;
  wynik("kosz: skąd, kiedy, ile zajmuje i za ile zniknie", /\/etc\/caddy/.test(pierwszy) && kiedyUsuniety.test(pierwszy) && /4\sKiB/.test(pierwszy) && /za \d+ godz/.test(pierwszy), pierwszy.replace(/\s+/g, " "));
  await strona.waitForFunction(() => /1\sMiB/.test(document.querySelector(".kosz-tabela")?.textContent || ""), null, { timeout: 8000 });
  wynik("kosz: rozmiar katalogu liczony osobno po wczytaniu listy", (await licznik()).rozmiaryKosza.length === 1);
  wynik("kosz: wpis tuż przed opróżnieniem wyróżniony", (await strona.locator(".kosz-tabela tr", { hasText: "raport.txt" }).locator(".kosz-pilne").count()) === 1);

  await strona.locator("th button", { hasText: "Nazwa" }).click();
  wynik("kosz: sortowanie po nazwie", (await nazwy())[0] === "Caddyfile" && (await strona.locator("th[aria-sort=ascending]").count()) === 1, JSON.stringify(await nazwy()));
  await strona.locator("th button", { hasText: "Nazwa" }).click();
  wynik("kosz: drugie kliknięcie odwraca kolejność", (await nazwy())[0] === "stary-projekt", JSON.stringify(await nazwy()));
  await strona.locator('input[aria-label="Szukaj po nazwie lub ścieżce"]').fill("RAPORT");
  wynik("kosz: szukanie po nazwie bez względu na wielkość liter", JSON.stringify(await nazwy()) === JSON.stringify(["raport.txt"]), JSON.stringify(await nazwy()));
  await strona.locator('input[aria-label="Szukaj po nazwie lub ścieżce"]').fill("");
  await strona.locator('input[aria-label="Katalog źródłowy"]').fill("danaco-projects/x");
  wynik("kosz: filtr katalogu źródłowego", (await wiersze.count()) === 2);
  await strona.locator('input[aria-label="Usunięto od"]').fill("2099-01-01");
  wynik("kosz: filtr daty bez wyników pokazuje stan pusty", /Nic nie pasuje do filtrów/.test(await strona.locator("#widok").innerText()));
  await strona.locator("button", { hasText: "Wyczyść filtry" }).click();
  wynik("kosz: wyczyszczenie filtrów przywraca listę", (await wiersze.count()) === 4);

  await wiersze.filter({ hasText: "dziennik-tygodnia.log" }).locator("button", { hasText: "Przywróć" }).click();
  await strona.waitForFunction(() => /Przywrócono „dziennik-tygodnia\.log”: \/srv\/dane\/dziennik-tygodnia\.log/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  // Komunikat pojawia się przed odświeżeniem listy, więc liczba wierszy jest sprawdzana po odczekaniu na ponowne wczytanie.
  const liczbaWierszyPo = async (oczekiwana) => {
    const koniec = Date.now() + 8000;
    let liczba = await wiersze.count();
    while (liczba !== oczekiwana && Date.now() < koniec) {
      await strona.waitForTimeout(100);
      liczba = await wiersze.count();
    }
    return liczba;
  };
  wynik("kosz: przywrócenie jednym kliknięciem", (await licznik()).przywroc.konflikt === "zapytaj" && (await liczbaWierszyPo(3)) === 3);

  await wiersze.filter({ hasText: "raport.txt" }).locator("button", { hasText: "Przywróć" }).click();
  await strona.locator("#okno-kosza[open]").waitFor({ timeout: 8000 });
  const okno = await strona.locator("#okno-kosza").textContent();
  wynik("kosz: konflikt nazw pokazuje okno z trzema wyborami", /raport\.txt/.test(okno) && /Przywróć pod nową nazwą/.test(okno) && /Zamień — obecny trafi do kosza/.test(okno) && /Anuluj/.test(okno), okno.replace(/\s+/g, " "));
  await strona.locator("#okno-kosza button", { hasText: "Anuluj" }).click();
  wynik("kosz: anulowanie niczego nie zmienia", !(await strona.locator("#okno-kosza[open]").count()) && (await wiersze.count()) === 3 && (await licznik()).przywroc.konflikt === "zapytaj");
  await wiersze.filter({ hasText: "raport.txt" }).locator("button", { hasText: "Przywróć" }).click();
  await strona.locator("#okno-kosza[open]").waitFor({ timeout: 8000 });
  await strona.keyboard.press("Escape");
  wynik("kosz: Escape zamyka okno konfliktu bez zmian", !(await strona.locator("#okno-kosza[open]").count()) && (await wiersze.count()) === 3);
  await wiersze.filter({ hasText: "raport.txt" }).locator("button", { hasText: "Przywróć" }).click();
  await strona.locator("#okno-kosza[open]").waitFor({ timeout: 8000 });
  await strona.locator("#okno-kosza button", { hasText: "Przywróć pod nową nazwą" }).click();
  await strona.waitForFunction(() => /Przywrócono „raport\.txt”: \/danaco-nexus\/danaco-projects\/x\/raport \(przywrócone/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: przywrócenie pod nową nazwą", (await licznik()).przywroc.konflikt === "nowa-nazwa" && (await liczbaWierszyPo(2)) === 2);
  await wiersze.filter({ hasText: "Caddyfile" }).locator("button", { hasText: "Przywróć" }).click();
  await strona.locator("#okno-kosza[open]").waitFor({ timeout: 8000 });
  await strona.locator("#okno-kosza button", { hasText: "Zamień — obecny trafi do kosza" }).click();
  await strona.waitForFunction(() => /Przywrócono „Caddyfile”/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: zamiana istniejącego pliku", (await licznik()).przywroc.konflikt === "zamien" && (await liczbaWierszyPo(1)) === 1);

  await strona.locator("button", { hasText: "Usuń z kosza" }).first().click();
  wynik("kosz: usunięcie na stałe wymaga osobnego potwierdzenia", (await strona.locator("button", { hasText: "Usuń na stałe" }).count()) === 1 && (await licznik()).usunietoZKosza === undefined);
  await strona.locator("button", { hasText: "Anuluj" }).click();
  await strona.locator("button", { hasText: "Usuń z kosza" }).first().click();
  await strona.locator("button", { hasText: "Usuń na stałe" }).click();
  await strona.waitForFunction(() => /Kosz jest pusty/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: usunięcie na stałe po potwierdzeniu, pusty kosz", (await licznik()).usunietoZKosza.length === 1);
  wynik("kosz: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKoszaWielu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await przejdz(strona, "#/serwer/danaco-nexus/kosz", true);
  const wiersze = strona.locator(".kosz-tabela tbody tr");
  await wiersze.filter({ hasText: "dziennik-tygodnia.log" }).locator("input[type=checkbox]").check();
  await wiersze.filter({ hasText: "stary-projekt" }).locator("input[type=checkbox]").check();
  wynik("kosz: zaznaczanie kilku wpisów", /Zaznaczono: 2/.test(await strona.locator(".eksplorator-pasek-zaznaczonych").innerText()));
  await strona.locator("button", { hasText: "Przywróć zaznaczone (2)" }).click();
  await strona.waitForFunction(() => /Przywrócono: 2/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  // Komunikat pojawia się przed ponownym wczytaniem listy kosza (jak w scenariuszu kosza).
  wynik("kosz: przywracanie wielu naraz", (await licznik()).przywroc.wpisy.length === 2 && await doczekaj(async () => (await wiersze.count()) === 2));
  await wiersze.filter({ hasText: "Caddyfile" }).locator("input[type=checkbox]").check();
  await wiersze.filter({ hasText: "raport.txt" }).locator("input[type=checkbox]").check();
  await strona.locator("button", { hasText: "Przywróć zaznaczone (2)" }).click();
  await strona.locator("#okno-kosza[open]").waitFor({ timeout: 8000 });
  wynik("kosz: wiele konfliktów w jednym oknie", /Na tych miejscach coś już jest/.test(await strona.locator("#okno-kosza").innerText()) && (await strona.locator("#okno-kosza li").count()) === 2);
  await strona.locator("#okno-kosza button", { hasText: "Anuluj" }).click();
  await strona.locator("button", { hasText: "Usuń z kosza na stałe" }).click();
  await strona.locator("button", { hasText: "Usuń na stałe (2)" }).click();
  await strona.waitForFunction(() => /Usunięto z kosza na stałe: 2/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: usunięcie kilku wpisów na stałe po potwierdzeniu", (await licznik()).usunietoZKosza.length === 2);
  wynik("kosz (wielu): brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKoszaWyscigu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await przejdz(strona, "#/serwer/danaco-nexus/kosz", true);
  await stub("/_scenariusz", { kosz: "zniknal" });
  await strona.locator(".kosz-tabela tbody tr", { hasText: "dziennik-tygodnia.log" }).locator("button", { hasText: "Przywróć" }).click();
  await strona.waitForFunction(() => /już zniknął z kosza/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: wpis, który zniknął w trakcie, daje zrozumiały komunikat", (await strona.locator(".pole-blad").count()) >= 1 && !/kod|wyjątek/i.test(await strona.locator(".pole-blad").first().innerText()));
  wynik("kosz (wyścig): brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKoszaPustegoIBezKosza(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await stub("/_scenariusz", { kosz: "pusty" });
  await strona.evaluate(() => { location.hash = "#/serwer/danaco-nexus/kosz"; });
  await strona.waitForFunction(() => /Kosz jest pusty/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: stan pusty", true);
  await stub("/_scenariusz", { kosz: "brak-kosza" });
  await strona.evaluate(() => { location.hash = "#/serwer/danaco-server/kosz"; });
  await strona.waitForFunction(() => /nie ma kosza/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: serwer bez kosza mówi o tym wprost", true);
  wynik("kosz (stany): brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKoszaTylkoDoOdczytu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await przejdz(strona, "#/serwer/danaco-nexus/kosz", true);
  await strona.locator(".kosz-tabela a", { hasText: "stary-projekt" }).click();
  await strona.locator(".eksplorator-pasek").waitFor({ timeout: 8000 });
  await strona.locator(".tabela-plikow a", { hasText: "a.txt" }).waitFor({ timeout: 8000 });
  const tresc = await strona.locator("#widok").innerText();
  wynik("kosz: podgląd katalogu z kosza jest tylko do odczytu", /tylko do odczytu/.test(tresc) && !/Nowy katalog|Nowy plik|Wyślij pliki|Zmień nazwę|Usuń/.test(tresc) && /a\.txt/.test(tresc), tresc.replace(/\s+/g, " ").slice(0, 200));
  await strona.locator(".tabela-plikow a", { hasText: "a.txt" }).click();
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  wynik("kosz: podgląd pliku z kosza bez zapisu", (await strona.locator("button", { hasText: "Zapisz" }).count()) === 0 && (await trescEdytora(strona)) === "z kosza\n");
  await poleEdytora(strona).click();
  await strona.keyboard.type("x");
  await strona.keyboard.press("Control+s");
  wynik("kosz: podgląd nie pozwala wpisywać", (await trescEdytora(strona)) === "z kosza\n");
  wynik("kosz: Ctrl+S w podglądzie niczego nie zapisuje", (await licznik()).zapis === undefined);
  await strona.locator("#widok a", { hasText: "Wróć do kosza" }).click();
  await strona.locator(".kosz-tabela").waitFor({ timeout: 8000 });
  wynik("kosz: powrót z podglądu do kosza", true);
  await przejdz(strona, "#/serwer/danaco-nexus/pliki/" + encodeURIComponent("/etc"));
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await strona.locator(".eksplorator-pasek a", { hasText: "Kosz" }).click();
  await strona.locator(".kosz-tabela").waitFor({ timeout: 8000 });
  wynik("kosz: przycisk „Kosz” w eksploratorze", true);
  wynik("kosz (tylko do odczytu): brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKoszaWTelefonie(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc: 400 });
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await przejdz(strona, "#/serwer/danaco-nexus/kosz", true);
  const problemy = await strona.evaluate(problemyUkladu);
  wynik("kosz 400 px: bez poziomego przewijania i wystających elementów", problemy.length === 0, problemy.join(" | "));
  const etykiety = await strona.evaluate(() => [...document.querySelectorAll(".kosz-tabela tbody tr:first-child td[data-etykieta]")].map((td) => getComputedStyle(td, "::before").content));
  const tekst = await strona.locator(".kosz-tabela tbody tr").first().innerText();
  wynik("kosz 400 px: wiersz jako karta z datą, rozmiarem i terminem zniknięcia", etykiety.join("") === '"Usunięto: ""Rozmiar: ""Zniknie z kosza: "' && /Przywróć/i.test(tekst), JSON.stringify(etykiety));
  await strona.locator('select[aria-label="Sortuj wpisy"]').selectOption("nazwa-r");
  wynik("kosz 400 px: sortowanie z listy wyboru", (await strona.locator(".kosz-tabela tbody tr .tabela-plikow-nazwa").first().innerText()).trim() === "Caddyfile");
  const axe = zrodloAxe();
  if (axe !== null) {
    await strona.evaluate(axe);
    const naruszenia = await strona.evaluate(async () => (await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")));
    wynik("kosz 400 px: dostępność (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
    await strona.locator(".kosz-tabela tr", { hasText: "raport.txt" }).locator("button", { hasText: "Przywróć" }).click();
    await strona.locator("#okno-kosza[open]").waitFor({ timeout: 8000 });
    await strona.evaluate(axe);
    const wOknie = await strona.evaluate(async () => (await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")));
    wynik("kosz 400 px: okno konfliktu bez naruszeń axe-core", wOknie.length === 0, wOknie.join("; "));
    await strona.keyboard.press("Escape");
  }
  wynik("kosz 400 px: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOkienKazdejNaprawy(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const przyciski = [
    ["zakończ proces (szczegóły procesu)", "#/serwer/danaco-nexus/procesy/7001-8001", ".panel-akcji button"],
    ["zakończ program nadrzędny (lista procesów)", "#/serwer/danaco-nexus/procesy", "#tabela-procesy button:text-is('Zakończ nadrzędny'), #tabela-procesy button[data-tekst='Zakończ nadrzędny']"],
    ["uruchom ponownie usługę (lista usług)", "#/serwer/danaco-nexus/uslugi", "#tabela-uslugi button:text-is('Uruchom ponownie'), #tabela-uslugi button[data-tekst='Uruchom ponownie']"],
    ["zwolnienie pamięci (naprawy)", "#/serwer/danaco-nexus/naprawy", ".historia-napraw-karta button:text-is('Zwolnij pamięć podręczną'), .historia-napraw-karta button[data-tekst='Zwolnij pamięć podręczną']"],
    ["zatrzymanie maszyny (szczegóły maszyny)", "#/serwer/danaco-nexus/maszyny/windows-1", ".panel-akcji button"],
    ["restart serwera (naprawy)", "#/serwer/danaco-nexus/naprawy", ".historia-napraw-karta button:text-is('Uruchom serwer ponownie'), .historia-napraw-karta button[data-tekst='Uruchom serwer ponownie']"],
    ["uruchom zadanie teraz (lista zadań)", "#/serwer/danaco-nexus/zadania", "#tabela-zadania-danaco button:text-is('Uruchom teraz'), #tabela-zadania-danaco button[data-tekst='Uruchom teraz']"],
    ["wyłącz zadanie (szczegóły zadania)", "#/serwer/danaco-nexus/zadania/danaco-haslo-wyslij.timer", ".panel-akcji button:text-is('Wyłącz zadanie'), .panel-akcji button[data-tekst='Wyłącz zadanie']"],
    ["włącz zadanie (szczegóły zadania)", "#/serwer/danaco-nexus/zadania/danaco-nexus-2-releases-intake.timer", ".panel-akcji button:text-is('Włącz zadanie'), .panel-akcji button[data-tekst='Włącz zadanie']"],
  ];
  for (const [nazwa, trasa, selektor] of przyciski) {
    await przejdz(strona, trasa);
    const przycisk = strona.locator(selektor).first();
    await przycisk.scrollIntoViewIfNeeded();
    await przycisk.click();
    await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
    const t = (await okno.innerText()).replace(/\s+/g, " ");
    const tlo = await okno.locator(".okno-naprawy-ocena-akcji .okno-naprawy-ryzyko").first().evaluate((e) => getComputedStyle(e).backgroundColor);
    wynik(`okno „${nazwa}”: co się stanie, ryzyko w kolorze i czy można cofnąć`, /Co się stanie/i.test(t) && /Ryzyko (niskie|średnie|wysokie)/.test(t) && /Czy można cofnąć/i.test(t) && tlo !== "rgba(0, 0, 0, 0)", tlo);
    await okno.getByRole("button", { name: "Anuluj" }).click();
  }
  wynik("okna każdej naprawy: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Zadania zaplanowane ---------- */

async function scenariuszZadan(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const wiersze = (tabela) => strona.locator(`#${tabela} tbody tr:not(.tabela-wiersz-pusty)`);
  const nazwyWierszy = (tabela) => strona.locator(`#${tabela} tbody tr:not(.tabela-wiersz-pusty) td.tabela-komorka-glowna .tabela-nazwa-wiersza`).allInnerTexts();

  const pulpit = await widok();
  wynik("zadania, pulpit: kafelek każdego serwera pokazuje liczbę zadań z błędem", (pulpit.match(/Zadania z błędem: 2/g) || []).length === 2, pulpit.slice(0, 300));
  wynik("zadania, pulpit: karta w skrócie sumuje zadania z błędem obu serwerów", /Zadania z błędem 4/.test(await strona.locator(".naglowek-strony-skrot").innerText().then((t) => t.replace(/\s+/g, " "))));
  const kafelki = await strona.locator("[data-tile-group]").count();
  await przejdz(strona, "#/serwer/danaco-nexus");
  wynik("zadania, strona serwera: kafelek obszaru „Zadania” z liczbą zadań i błędów", /Zadania\s+13 zadań, 2 z błędem, 1 spóźnione/.test((await strona.locator("[data-tile-group]").innerText()).replace(/\s+/g, " ")), String(kafelki));

  await przejdz(strona, "#/serwer/danaco-nexus/zadania");
  await strona.locator("#tabela-zadania-danaco").waitFor({ timeout: 8000 });
  const statystyki = (await strona.locator(".statystyki").innerText()).replace(/\s+/g, " ");
  wynik("zadania: statystyki — zadania, z błędem, spóźnione, trwają, wyłączone", /13 zadania/i.test(statystyki) && /2 z błędem/i.test(statystyki) && /1 spóźnione/i.test(statystyki) && /1 trwają teraz/i.test(statystyki) && /1 wyłączone/i.test(statystyki), statystyki);
  const danaco = await nazwyWierszy("tabela-zadania-danaco");
  wynik("zadania: zadania Danaco, najpierw z błędem i spóźnione", danaco.length === 9 && danaco[0] === "danaco-aio-kopia" && danaco[1] === "danaco-wtyczki-synchronizacja", danaco.join(", "));
  const kopia = (await strona.locator("#tabela-zadania-danaco tbody tr").first().innerText()).replace(/\s+/g, " ");
  wynik("zadania: wiersz z błędem pokazuje wynik, przyczynę i harmonogram prostym językiem", /Błąd/.test(kopia) && /kod wyjścia 3/.test(kopia) && /codziennie o 21:15 UTC \(23:15 w Polsce\)/.test(kopia), kopia);
  wynik("zadania: zadanie spóźnione ma plakietkę „Spóźnione”", /Spóźnione/.test((await strona.locator("#tabela-zadania-danaco tbody tr").nth(1).innerText())));
  wynik("zadania: trwające zadanie nie ma przycisku, tylko „Trwa teraz”", /Trwa teraz/.test(await strona.locator("#tabela-zadania-danaco tbody tr", { hasText: "danaco-nexus-seo-agregaty" }).innerText()));
  wynik("zadania: zadanie bez możliwości uruchomienia jest oznaczone jako niedostępne", /Niedostępne/i.test(await strona.locator("#tabela-zadania-danaco tbody tr", { hasText: "danaco-diagnostic-restart" }).innerText()));
  wynik("zadania: wyłączone zadanie ma plakietkę „Wyłączone” i brak następnego uruchomienia", /Wyłączone/.test(await strona.locator("#tabela-zadania-danaco tbody tr", { hasText: "danaco-nexus-2-releases-intake" }).textContent()));
  wynik("zadania: zadania systemowe są zwinięte", (await strona.locator("#tabela-zadania-systemowe").count()) === 0 && /Pokaż zadania systemowe \(4\)/i.test(await widok()));
  await strona.getByRole("button", { name: "Pokaż zadania systemowe (4)" }).click();
  await strona.locator("#tabela-zadania-systemowe").waitFor({ timeout: 5000 });
  wynik("zadania: po rozwinięciu widać cztery zadania systemowe", (await nazwyWierszy("tabela-zadania-systemowe")).length === 4);
  await strona.getByRole("button", { name: "Ukryj zadania systemowe (4)" }).click();
  wynik("zadania: zadania systemowe można znów zwinąć", (await strona.locator("#tabela-zadania-systemowe").count()) === 0);

  await opcjaFiltra(strona, /Wymagają uwagi/).click();
  wynik("zadania: filtr „Wymagają uwagi” pokazuje błąd, spóźnienie i błąd systemowy (grupa systemowa sama się rozwija)",
    (await wiersze("tabela-zadania-danaco").count()) === 2 && (await wiersze("tabela-zadania-systemowe").count()) === 1, (await nazwyWierszy("tabela-zadania-danaco")).join(", "));
  await opcjaFiltra(strona, /^Danaco \(/).click();
  wynik("zadania: filtr „Danaco” ukrywa zadania systemowe", (await wiersze("tabela-zadania-danaco").count()) === 9 && (await strona.getByText("Zadania systemowe", { exact: true }).count()) === 0);
  await opcjaFiltra(strona, /^Wszystkie \(/).click();
  await strona.getByPlaceholder("Szukaj zadania").fill("kosz");
  await strona.waitForFunction(() => document.querySelectorAll("#tabela-zadania-danaco tbody tr:not(.tabela-wiersz-pusty)").length === 1);
  wynik("zadania: szukanie po nazwie zawęża listę", (await nazwyWierszy("tabela-zadania-danaco"))[0] === "danaco-kosz-czysc");
  await strona.getByPlaceholder("Szukaj zadania").fill("zzzz");
  wynik("zadania: pusty wynik szukania daje podpowiedź z „Wyczyść filtr”", /Żadne zadanie nie pasuje do filtra/.test(await widok()));
  await strona.getByRole("button", { name: "Wyczyść filtr" }).first().click();

  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok" });
  await strona.locator("#tabela-zadania-danaco tbody tr", { hasText: "danaco-kosz-czysc" }).getByRole("button", { name: "Uruchom teraz" }).click();
  const okno = strona.locator("#okno-akcji");
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("zadania: „Uruchom teraz” prosi usługę o przygotowanie akcji dla właściwego timera", przygotowanie && przygotowanie.akcja === "uruchom-zadanie-teraz" && przygotowanie.cel.jednostka === "danaco-kosz-czysc.timer" && przygotowanie.serwer === "danaco-nexus", JSON.stringify(przygotowanie));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("zadania: po potwierdzeniu akcja jest wykonana i okno pokazuje sukces", /Naprawa wykonana/.test(await okno.innerText()) && (await licznik()).wykonaj >= 1);
  await strona.keyboard.press("Escape");

  await przejdz(strona, "#/serwer/danaco-nexus/zadania/danaco-aio-kopia.timer");
  await strona.locator("#tabela-przebiegi-zadania").waitFor({ timeout: 8000 });
  const szczegoly = await widok();
  wynik("zadania, szczegóły: tytuł, harmonogram i wynik", /danaco-aio-kopia/.test(await tytul(strona)) && /codziennie o 21:15 UTC \(23:15 w Polsce\)/.test(szczegoly) && /Błąd/.test(szczegoly), szczegoly.slice(0, 200));
  wynik("zadania, szczegóły: przyczyna błędu z kodem wyjścia", /Co poszło nie tak.*kod wyjścia 3/.test(szczegoly) && /To kopia zapasowa/.test(szczegoly));
  wynik("zadania, szczegóły: historia ma trzy przebiegi z wynikami", (await wiersze("tabela-przebiegi-zadania").count()) === 3 && /Udany/.test(szczegoly) && /Bez wpisu o końcu/.test(szczegoly));
  const dziennik = await strona.locator(".dziennik-zadania").innerText();
  wynik("zadania, szczegóły: dziennik ostatniego przebiegu z kolorami poziomów i bez sekretów", /pg_dump: error/.test(dziennik) && /password=•••/.test(dziennik) && !/hunter2/.test(dziennik)
    && (await strona.locator(".dziennik-zadania .tekst-krytyczne").count()) === 2 && (await strona.locator(".dziennik-zadania .tekst-uwaga").count()) === 1, dziennik.slice(0, 160));
  const zapytanie = (await licznik()).ostatnieSzczegolyZadania;
  wynik("zadania, szczegóły: strona pyta o właściwy serwer i zadanie", zapytanie && zapytanie.serwer === "danaco-nexus" && zapytanie.zadanie === "danaco-aio-kopia.timer", JSON.stringify(zapytanie));
  const panel = (await strona.locator(".panel-akcji").innerText()).replace(/\s+/g, " ");
  wynik("zadania, szczegóły: panel „Co możesz zrobić” ma przyciski uruchomienia i wyłączenia także dla kopii (zadanie krytyczne), bez etykiety „Chronione”", /Uruchom teraz/i.test(panel) && /Wyłącz zadanie/i.test(panel) && !/Chronione/i.test(panel), panel);
  wynik("zadania, szczegóły: ostrzeżenie o kopii w ryzyku", /Ryzyko średnie/.test(panel) || /średnie/.test(panel));
  const alarmPowiazany = await strona.locator("nav.szczegoly-powiazane a", { hasText: "Alarm" }).count();
  wynik("zadania, szczegóły: link do alarmu zadania w powiązanych", alarmPowiazany >= 1);

  await przejdz(strona, "#/serwer/danaco-nexus/zadania/man-db.timer");
  await strona.locator("#tabela-przebiegi-zadania").waitFor({ timeout: 8000 });
  await strona.locator(".panel-akcji button", { hasText: "Wyłącz zadanie" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const wylaczenie = (await licznik()).ostatniePrzygotowanie;
  wynik("zadania, szczegóły: „Wyłącz zadanie” dla zwykłego zadania prosi o właściwą akcję", wylaczenie && wylaczenie.akcja === "wylacz-zadanie" && wylaczenie.cel.jednostka === "man-db.timer", JSON.stringify(wylaczenie));
  await strona.keyboard.press("Escape");
  await przejdz(strona, "#/serwer/danaco-nexus/zadania/danaco-nexus-2-releases-intake.timer");
  wynik("zadania, szczegóły: wyłączone zadanie ma przycisk „Włącz zadanie”", (await strona.locator(".panel-akcji button", { hasText: "Włącz zadanie" }).count()) === 1);
  await przejdz(strona, "#/serwer/danaco-nexus/zadania/danaco-diagnostic-proba-zadania.timer");
  wynik("zadania, szczegóły: zadanie tymczasowe nie ma przełącznika włączenia", /Bez zmiany/i.test(await strona.locator(".panel-akcji").innerText()));
  await przejdz(strona, "#/serwer/danaco-nexus/zadania/danaco-nexus-seo-agregaty.timer");
  wynik("zadania, szczegóły: trwające zadanie nie ma przycisku uruchomienia", !/Uruchom teraz/i.test(await strona.locator(".panel-akcji").innerText()) && /Trwa teraz/i.test(await strona.locator(".panel-akcji").innerText()));
  await przejdz(strona, "#/serwer/danaco-nexus/zadania/danaco-nie-ma.timer");
  wynik("zadania, szczegóły: zadanie, którego już nie ma, daje komunikat zamiast pustej strony", /już nie ma na serwerze/.test(await widok()));

  await przejdz(strona, "#/serwer/danaco-nexus/alarmy");
  wynik("zadania, alarmy: alarm zadania prowadzi do jego szczegółów", (await strona.locator('.alarmy a[href*="zadania/danaco-aio-kopia.timer"]').count()) >= 1 && /Kopia zapasowa nie została wykonana/.test(await widok()));

  await stub("/_scenariusz", { zadania: "blad" });
  await przejdz(strona, "#/serwer/danaco-nexus/zadania/danaco-wtyczki-synchronizacja.timer");
  await strona.getByText(/Brak połączenia SSH/).first().waitFor({ timeout: 10000 });
  wynik("zadania, szczegóły: błąd odczytu historii daje komunikat i przycisk „Spróbuj ponownie”", (await strona.getByRole("button", { name: "Spróbuj ponownie" }).count()) === 1);
  await stub("/_scenariusz", { zadania: "pusty" });
  await strona.getByRole("button", { name: "Spróbuj ponownie" }).click();
  await strona.locator("#tabela-przebiegi-zadania").waitFor({ timeout: 10000 });
  wynik("zadania, szczegóły: zadanie bez przebiegów pokazuje pustą historię i pusty dziennik", /nie ma jeszcze żadnych przebiegów/.test(await widok()) && /Dziennik ostatniego przebiegu jest pusty/.test(await widok()));
  await stub("/_scenariusz", { zadania: "ok" });

  await strona.setViewportSize({ width: 400, height: 900 });
  await przejdz(strona, "#/serwer/danaco-nexus/zadania");
  const karta = await strona.evaluate(() => getComputedStyle(document.querySelector("#tabela-zadania-danaco tbody tr")).display);
  wynik("zadania, 400 px: wiersze tabeli są kartami", karta === "grid", karta);

  const offline = await otworz(przegladarka);
  await offline.strona.goto(plik("offline.html", "#/serwer/danaco-nexus/zadania/danaco-aio-kopia.timer"));
  await offline.strona.waitForFunction(() => /Bez połączenia/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  const tekstOffline = (await offline.strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("zadania, bez połączenia: historia i dziennik wymagają połączenia, a przyciski napraw są wyłączone", /Historia i dziennik są dostępne, gdy strona ma połączenie/.test(tekstOffline)
    && (await offline.strona.locator('.panel-akcji button:not([aria-disabled="true"])').count()) === 0, tekstOffline.slice(0, 200));
  wynik("zadania: brak błędów skryptu", bledy.length === 0 && offline.bledy.length === 0, JSON.stringify([...bledy, ...offline.bledy]));
  await offline.kontekst.close();
  await kontekst.close();
}

async function scenariuszRestartuSerwera(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120 });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/naprawy"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  await strona.locator(".historia-napraw-karta button", { hasText: "Uruchom serwer ponownie" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("restart serwera: zwykłe okno z ryzykiem wysokim, bez hasła i bez pola do wpisywania nazwy serwera", (await okno.locator("input").count()) === 0 && /Ryzyko wysokie/.test(await okno.innerText()) && !/wpisz/i.test(await okno.innerText()));
  await strona.mouse.move(0, 0);
  const zaslonieta = await strona.evaluate(() => {
    const przycisk = document.querySelector("#okno-wykonaj");
    przycisk.scrollIntoView({ block: "center" });
    const r = przycisk.getBoundingClientRect();
    return !przycisk.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2));
  });
  wynik("restart serwera: przycisk zatwierdzenia nie jest zasłonięty dymkiem", !zaslonieta);
  wynik("restart serwera: samo otwarcie okna niczego nie wysyła", (await licznik()).wykonaj === 0);
  await okno.getByRole("button", { name: "Anuluj" }).click();
  wynik("restart serwera: anulowanie zamyka okno i oddaje fokus przyciskowi", !(await okno.evaluate((d) => d.open)) && /Uruchom serwer ponownie/.test(await strona.evaluate(() => document.activeElement.textContent)));
  wynik("restart serwera: historia napraw z dziennika usługi", /Zwolnienie pamięci podręcznej/.test(await strona.locator("#tabela-naprawy").innerText()) && /Odmowa: złe hasło/.test(await strona.locator("#tabela-naprawy").innerText()));
  wynik("restart serwera: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Dostęp: sprawdzenie, wzorzec, przywracanie, obcy klucz, tunel ---------- */

async function scenariuszDostepu(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120, dostep: "nie-zapisany" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/dostep"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const bezOpisu = [];
  const opisyOkna = async (faza) => {
    for (const t of await okno.evaluate((d) => [...d.querySelectorAll("button")].filter((b) => !b.closest("[data-opis]")).map((b) => b.textContent.trim() || b.getAttribute("aria-label")))) bezOpisu.push(faza + ": " + t);
  };
  await strona.waitForFunction(() => /wzorzec nie jest jeszcze zapamiętany/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dostęp: bez wzorca strona mówi prosto, że wzorca nie ma", /Klucze logowania.*wzorzec nie jest jeszcze zapamiętany/.test(await widok()));
  const przywroc = strona.locator('button:text-is("Przywróć dostęp"), button[data-tekst="Przywróć dostęp"]');
  wynik("dostęp: przycisk „Przywróć dostęp” jest wyłączony bez wzorca", (await przywroc.getAttribute("aria-disabled")) === "true");
  await przywroc.click({ force: true });
  wynik("dostęp: kliknięcie wyłączonego przycisku podaje powód", /Najpierw zapamiętaj obecny dostęp jako wzorzec/.test(await strona.locator("#powiadomienia").innerText()));

  await stub("/_scenariusz", { dostep: "roznice" });
  await strona.locator('button:text-is("Sprawdź dostęp"), button[data-tekst="Sprawdź dostęp"]').click();
  await strona.waitForFunction(() => /1 brakuje/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const t = await widok();
  wynik("dostęp: stan w prostych słowach (klucze, tunel, komputer, dyski, sesje Claude)",
    /Klucze logowania.*1 brakuje, 1 obcy klucz/.test(t) && /Tunel między serwerami.*nie działa połączenie z danaco-server/.test(t) && /Komputer właściciela.*nie połączył się z tunelem/.test(t)
    && /Dyski sieciowe komputera.*ostatnie połączenie/.test(t) && /Sesje Claude.*hasło ustawione/.test(t), t.slice(0, 400));
  wynik("dostęp: tabela kluczy pokazuje brakujący i obcy klucz oraz przycisk usunięcia tylko dla obcego",
    /Brakuje/.test(t) && /Obcy/.test(t) && (await strona.locator('button:text-is("Usuń obcy klucz"), button[data-tekst="Usuń obcy klucz"]').count()) === 1);
  wynik("dostęp: odcisk jest skrócony, a treści klucza nie ma na stronie", !/ssh-ed25519 AAAA/.test(t) && /SHA256:[A-Za-z0-9+/]{4,}…/.test(t));
  wynik("dostęp: przycisk „Przywróć dostęp” jest duży i aktywny przy różnicach", (await przywroc.getAttribute("aria-disabled")) === null && (await przywroc.evaluate((e) => e.getBoundingClientRect().height)) >= 60);

  await przywroc.click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  await opisyOkna("przywracanie");
  wynik("dostęp: przywracanie to zwykłe okno potwierdzenia, bez hasła i bez pola do wpisywania słowa", (await okno.locator("input").count()) === 0 && !/wpisz/i.test(await tekstOkna()));
  wynik("dostęp: samo otwarcie okna nie wysyła żądania", (await licznik()).wykonaj === 0);
  const przed = (await licznik()).dostep;
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  await opisyOkna("sukces");
  const sukces = await tekstOkna();
  wynik("dostęp: sukces wypisuje zmiany po polsku", /Gotowe/.test(sukces) && /Dostęp przywrócony \(2 zmiany\)/.test(sukces) && /Konto admin: dodano klucz danaco-admin@danaco-pc/.test(sukces) && /Przywrócono plik ustawień sshd/.test(sukces), sukces);
  wynik("dostęp: do usługi poszedł sam token, bez wpisanego słowa", JSON.stringify((await licznik()).wykonanieDostepu.pola) === JSON.stringify(["token"]), JSON.stringify((await licznik()).wykonanieDostepu));
  await strona.keyboard.press("Escape");
  await czekajNaLicznik((l) => l.dostep > przed);
  wynik("dostęp: po naprawie stan jest sprawdzany ponownie", (await licznik()).dostep > przed, String((await licznik()).dostep) + " > " + przed);

  await strona.locator('button:text-is("Usuń obcy klucz"), button[data-tekst="Usuń obcy klucz"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("dostęp: usunięcie obcego klucza ma osobne okno z ryzykiem, bez słowa do wpisania", /Usunąć obcy klucz/.test(await tekstOkna()) && !/wpisz/i.test(await tekstOkna()) && (await okno.locator("input").count()) === 0);
  await opisyOkna("obcy klucz");
  await okno.getByRole("button", { name: "Anuluj" }).click();

  await strona.locator('button:text-is("Zapamiętaj obecny dostęp jako wzorzec"), button[data-tekst="Zapamiętaj obecny dostęp jako wzorzec"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("dostęp: zapamiętanie wzorca ma własne okno potwierdzenia", /Zapamiętać obecny dostęp jako wzorzec/.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Anuluj" }).click();

  await strona.locator('button:text-is("Uruchom tunel ponownie"), button[data-tekst="Uruchom tunel ponownie"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("dostęp: restart tunelu nie wymaga wpisywania słowa", (await okno.locator("input").count()) === 0 && /Uruchomić tunel ponownie/.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Anuluj" }).click();

  await przejdz(strona, "#/serwer/danaco-nexus");
  const kafelek = (await (await kafelekObszaru(strona, "dostep")).innerText()).replace(/\s+/g, " ");
  wynik("dostęp: kafelek serwera pokazuje, co jest do naprawy", /Klucze logowania/.test(kafelek) && /Wymaga reakcji/.test(kafelek), kafelek);

  await stub("/_scenariusz", { dostep: "zgodny" });
  await przejdz(strona, "#/serwer/danaco-server/dostep");
  await strona.waitForFunction(() => /Dostęp serwera danaco-server/.test(document.querySelector("#widok").textContent) && /Zapamiętany/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const zgodny = strona.locator('button:text-is("Przywróć dostęp"), button[data-tekst="Przywróć dostęp"]');
  wynik("dostęp: zgodny stan wyłącza przywracanie", (await zgodny.getAttribute("aria-disabled")) === "true" && /Klucze logowania.*w porządku/.test(await widok()));
  await zgodny.click({ force: true });
  wynik("dostęp: przycisk przy zgodnym stanie mówi, że nie ma czego przywracać", /nie ma czego przywracać/.test(await strona.locator("#powiadomienia").innerText()));

  await stub("/_scenariusz", { dostep: "blad" });
  await strona.locator('button:text-is("Sprawdź dostęp"), button[data-tekst="Sprawdź dostęp"]').click();
  await strona.waitForFunction(() => /Nie udało się sprawdzić dostępu/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dostęp: błąd sprawdzenia pokazany po polsku, bez surowej odpowiedzi", /Nie udało się sprawdzić dostępu/.test(await widok()) && !/blad-wykonania/.test(await widok()));
  wynik("dostęp: każdy przycisk okien ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));
  wynik("dostęp: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Aktualizacje systemu ---------- */

function stanZAktualizacjami(zmiana) {
  const stan = stanBazowy();
  const nexus = stan.serwery["danaco-nexus"];
  zmiana(nexus.aktualizacje, nexus, stan);
  return stan;
}
const zadanieProbne = (pola) => Object.assign({ stan: "trwa", rodzaj: "wszystkie", start: new Date(Date.now() - 90000).toISOString().replace(/\.\d+Z$/, "Z"), koniec: null, przyczyna: null, wiersze: ["Pobieranie: libsoup-3.0-0", "Rozpakowywanie libsoup-3.0-0"] }, pola);

// Wyłączony serwer (na produkcji danaco-system, danaco-web, danaco-data) nie ma czego odczytać: widoki mówią o tym same i nie pytają usługi
// (dotąd każde wejście dawało 404 z odczytu zarządzania albo 502 ze sprawdzenia dostępu i czerwony błąd w konsoli).
async function scenariuszWylaczonegoSerwera(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120, dostep: "roznice" });
  const stan = stanBazowy();
  stan.serwery["danaco-web"] = { serwer: "danaco-web", osiagalny: false, wylaczony: true, powod: "Serwer danaco-web jest wyłączony.", ostatni_stan: null };
  stan.kolejnosc = [...stan.kolejnosc, "danaco-web"];
  await stub("/_stan", stan);
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  try {
    await strona.goto(plik("zywa.html", "#/serwer/danaco-web/procesor"));
    await naZywo(strona);
    const przed = await licznik();
    for (const obszar of ["procesor", "pamiec", "dyski", "dostep", "kontenery", "konta"]) {
      await przejdz(strona, "#/serwer/danaco-web/" + obszar);
      await strona.waitForFunction(() => /wyłączony/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
    }
    await przejdz(strona, "#/serwer/danaco-web");
    await strona.waitForTimeout(500);
    const po = await licznik();
    wynik("wyłączony serwer: widoki mówią, że serwer jest wyłączony", /wyłączony/.test(await strona.locator("#widok").innerText()));
    wynik("wyłączony serwer: wejście w obszary nie pyta usługi o odczyty zarządzania", (po.odczytyZarzadzania || 0) === (przed.odczytyZarzadzania || 0), JSON.stringify([przed.odczytyZarzadzania, po.odczytyZarzadzania]));
    wynik("wyłączony serwer: wejście w dostęp nie pyta usługi o sprawdzenie dostępu", (po.dostep || 0) === (przed.dostep || 0), JSON.stringify([przed.dostep, po.dostep]));
    wynik("wyłączony serwer: brak błędów w konsoli", bledy.length === 0, bledy.join(" | "));
  } finally {
    await kontekst.close();
    await stub("/_stan", stanBazowy());
  }
}

async function scenariuszAktualizacji(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", wygasa_s: 120 });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/aktualizacje"));
  await naZywo(strona);
  const widok = strona.locator("#widok");
  const tresc = async () => (await widok.innerText()).replace(/\s+/g, " ").toLowerCase();
  const t = await tresc();
  wynik("aktualizacje: liczby u góry (bezpieczeństwa, wszystkie, restart)", /3 bezpieczeństwa/.test(t) && /6 wszystkie i 1 wstrzymana/.test(t) && /potrzebny restart od/.test(t), t.slice(0, 400));
  const liczbaWPanelu = await strona.locator(".obszary-lista a", { hasText: "Aktualizacje" }).first().innerText();
  wynik("aktualizacje: liczba poprawek bezpieczeństwa w panelu obszarów", /3/.test(liczbaWPanelu), liczbaWPanelu);
  const tabela = (await strona.locator("#tabela-aktualizacje").innerText()).replace(/\s+/g, " ").toLowerCase();
  wynik("aktualizacje: tabela pakietów z wersjami i rodzajem", /libsoup-3\.0-0/.test(tabela) && /3\.6\.6-1 → 3\.6\.6-1ubuntu0\.1/.test(tabela) && /bezpieczeństwo/.test(tabela) && /nowy pakiet/.test(tabela) && /openssh-server.*wstrzymana/.test(tabela), tabela.slice(0, 500));
  wynik("aktualizacje: powód restartu i dziennik automatycznych aktualizacji", /powód: linux-base, linux-image-7\.0\.0-38-generic/.test(t) && /zainstalowano poprawki/.test(t) && /12 pakietów/.test(t));
  const nazwyPrzyciskow = (await widok.locator(".przycisk-rzad button").allTextContents()).map((x) => x.trim());
  wynik("aktualizacje: cztery przyciski we wskazanej kolejności", JSON.stringify(nazwyPrzyciskow) === JSON.stringify(["Zainstaluj poprawki bezpieczeństwa", "Zainstaluj wszystkie", "Sprawdź teraz", "Uruchom ponownie serwer"]), nazwyPrzyciskow.join(" | "));

  const okno = strona.locator("#okno-akcji");
  for (const [przycisk, ryzyko] of [["Zainstaluj poprawki bezpieczeństwa", /ryzyko (średnie|niskie)/i], ["Zainstaluj wszystkie", /ryzyko (średnie|niskie)/i], ["Sprawdź teraz", /ryzyko (średnie|niskie)/i]]) {
    await widok.locator(".przycisk-rzad button", { hasText: przycisk }).click();
    await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
    wynik(`aktualizacje: okno „${przycisk}” pokazuje skutek, ryzyko i cofnięcie`, /co się stanie/i.test(await okno.innerText()) && ryzyko.test(await okno.innerText()) && /czy można cofnąć/i.test(await okno.innerText()));
    await okno.getByRole("button", { name: "Anuluj" }).click();
  }
  await widok.locator(".przycisk-rzad button", { hasText: "Uruchom ponownie serwer" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("aktualizacje: restart ostrzega o stronie i nie ma pola do wpisywania nazwy serwera", (await okno.locator("input").count()) === 0 && !/wpisz/i.test(await okno.innerText()) && /zniknie na kilka minut/i.test(await okno.innerText()) && /zalogować się ponownie/i.test(await okno.innerText()));
  wynik("aktualizacje: samo otwarcie okna restartu niczego nie wysyła", (await licznik()).wykonaj === 0);
  await okno.getByRole("button", { name: "Anuluj" }).click();
  await widok.locator(".przycisk-rzad button", { hasText: "Zainstaluj poprawki bezpieczeństwa" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  const wyslane = await licznik();
  wynik("aktualizacje: potwierdzenie instalacji wysyła jedno wykonanie i pokazuje wynik", wyslane.wykonaj === 1 && /naprawa wykonana/i.test(await okno.innerText()), JSON.stringify(wyslane.ostatnieWykonanie));
  await okno.locator("#okno-zamknij-koncowe").click();

  await stub("/_stan", stanZAktualizacjami((a) => { a.zadanie = zadanieProbne({}); }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Instalacja wszystkich aktualizacji/.test(document.querySelector("#widok").innerText), null, { timeout: 8000 });
  const w1 = await tresc();
  const wylaczone = await widok.locator(".przycisk-rzad button[aria-disabled=true]").count();
  wynik("aktualizacje: w trakcie instalacji widać stan „Trwa”, wiersze dziennika i wyłączone przyciski", /trwa od/.test(w1) && /rozpakowywanie libsoup-3\.0-0/.test(w1) && wylaczone === 4, `wyłączone: ${wylaczone}`);
  const przygotowanPrzed = (await licznik()).przygotuj;
  await widok.locator(".przycisk-rzad button", { hasText: "Uruchom ponownie serwer" }).dispatchEvent("click");
  wynik("aktualizacje: restart w trakcie instalacji jest zablokowany z powodem, bez okna", (await licznik()).przygotuj === przygotowanPrzed && !(await okno.evaluate((d) => d.open)) && /Trwa instalacja aktualizacji/.test(await strona.locator("#powiadomienia").innerText()));

  await stub("/_stan", stanZAktualizacjami((a) => { a.apt = { zajety: true, proces: "unattended-upgr" }; }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => !/instalacja wszystkich aktualizacji/i.test(document.querySelector("#widok").innerText) && document.querySelectorAll("#widok .przycisk-rzad button[aria-disabled=true]").length === 4, null, { timeout: 8000 });
  await widok.locator(".przycisk-rzad button", { hasText: "Sprawdź teraz" }).dispatchEvent("click");
  wynik("aktualizacje: zajęty apt wyłącza przyciski z komunikatem „Trwa inna instalacja”", /Trwa inna instalacja, spróbuj za kilka minut\./.test(await strona.locator("#powiadomienia").innerText()));

  await stub("/_stan", stanZAktualizacjami((a) => { a.zadanie = zadanieProbne({ stan: "blad", koniec: new Date().toISOString().replace(/\.\d+Z$/, "Z"), przyczyna: "Instalacja zakończyła się błędem (kod 100).", wiersze: ["E: Unable to correct problems"] }); a.restart = { potrzebny: false, od: null, pakiety: [] }; a.liczby = { wszystkie: 0, bezpieczenstwa: 0, wstrzymane: 0 }; a.pakiety = []; }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /zakończyła się błędem \(kod 100\)/.test(document.querySelector("#widok").innerText), null, { timeout: 8000 });
  const w2 = await tresc();
  wynik("aktualizacje: błąd instalacji, pusta lista i brak restartu", /błąd/.test(w2) && /wszystko jest zaktualizowane/.test(w2) && /nie restart/.test(w2) && !/serwer czeka na ponowne uruchomienie/.test(w2));
  wynik("aktualizacje: bez poprawek przyciski instalacji są wyłączone z powodem", (await widok.locator(".przycisk-rzad button[aria-disabled=true]").count()) >= 2);

  await stub("/_stan", stanZAktualizacjami((a, nexus) => { nexus.aktualizacje = { dostepne: false, powod: "apt-get nie potrafi policzyć zmian: Broken packages", restart: { potrzebny: false, od: null, pakiety: [] }, zadanie: { stan: "brak", wiersze: [] }, apt: { zajety: false } }; }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Nie udało się odczytać: apt-get nie potrafi policzyć zmian/.test(document.querySelector("#widok").innerText), null, { timeout: 8000 });
  wynik("aktualizacje: niedostępna lista pokazuje powód, a przyciski zostają", (await widok.locator(".przycisk-rzad button").count()) === 4 && !/undefined|NaN|\[object/.test(await tresc()));

  await stub("/_stan", stanZAktualizacjami((a) => { a.zmierzono = null; a.pakiety = []; a.liczby = { wszystkie: 0, bezpieczenstwa: 0, wstrzymane: 0 }; }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Sprawdzam, czy są aktualizacje/.test(document.querySelector("#widok").innerText), null, { timeout: 8000 });
  wynik("aktualizacje: przed pierwszym pomiarem strona mówi, że sprawdza, zamiast pokazywać zera", !/wszystko jest zaktualizowane/i.test(await tresc()) && (await widok.locator(".statystyki").count()) === 0);

  await stub("/_stan", stanZAktualizacjami((a, nexus) => { delete nexus.aktualizacje; }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Brak danych o aktualizacjach/.test(document.querySelector("#widok").innerText), null, { timeout: 8000 });
  wynik("aktualizacje: serwer bez tej sekcji (starsza wersja) pokazuje brak danych", true);

  await stub("/_stan", stanZAktualizacjami((a, nexus, stan) => {
    nexus.alarmy.unshift({ id: "aktualizacje:bezpieczenstwa:ostrzezenie", poziom: "ostrzezenie", obszar: "aktualizacje", tekst: "Na serwerze czeka 3 poprawki bezpieczeństwa, najdłużej od 4 dni. Automatyczna instalacja ich nie wykonała.", od: new Date(Date.now() - 4 * 86400000).toISOString().replace(/\.\d+Z$/, "Z"), cel: null, rada: "Zainstaluj je w obszarze Aktualizacje." });
  }));
  await przejdz(strona, "#/");
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /czeka 3 poprawki bezpieczeństwa/.test(document.querySelector("#widok").innerText), null, { timeout: 8000 });
  await strona.locator("#widok .alarm a", { hasText: "Aktualizacje" }).first().click();
  await czekajNaTytul(strona, /Aktualizacje/);
  wynik("aktualizacje: alarm na pulpicie prowadzi do obszaru i jest ostrzeżeniem", /ostrzeżenie/.test(await tresc()) && /#\/serwer\/danaco-nexus\/aktualizacje/.test(await strona.evaluate(() => location.hash)));
  wynik("aktualizacje: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Dane zatrute, niepełne i znikające ---------- */

function zatruj(wartosc, klucz) {
  const strukturalne = new Set(["serwer", "stan", "rodzaj", "poziom", "obszar", "droga", "zdrowie", "akcje", "zrodlo", "kolejnosc", "adresy_strony", "strefa", "pod_stan", "system_plikow", "od", "t", "zebrano", "wygenerowano", "rozruch", "najstarszy", "nastepne_czyszczenie", "zmierzono", "ostatni_kontakt", "ostatnia_aktywnosc", "ostatnie_uzgodnienie", "start", "ryzyko", "wersja", "adres", "punkt", "urzadzenie", "uruchomiono", "zakonczono", "utworzono"]);
  if (typeof wartosc === "string") return strukturalne.has(klucz) ? wartosc : '<img src=x onerror="window.__xss=1"><script>window.__xss=2</script>' + wartosc;
  if (Array.isArray(wartosc)) return wartosc.map((x) => zatruj(x, klucz));
  if (wartosc && typeof wartosc === "object") return Object.fromEntries(Object.entries(wartosc).map(([k, v]) => [k, zatruj(v, k)]));
  return wartosc;
}

async function scenariuszDanychZatrutych(przegladarka) {
  const bazowy = stanBazowy();
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  await stub("/_stan", zatruj(bazowy, ""));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => document.body.innerText.includes("<img src=x onerror"), null, { timeout: 5000 });
  const problemy = [];
  for (const trasa of TRASY) {
    await przejdz(strona, trasa);
    const d = await strona.evaluate(() => ({ xss: window.__xss, obrazy: document.querySelectorAll('img[src="x"], script:not([id])').length }));
    if (d.xss !== undefined || d.obrazy) problemy.push(trasa + " " + JSON.stringify(d));
  }
  await przejdz(strona, "#/serwer/danaco-nexus/uslugi");
  const zatrutaNazwa = await strona.locator("#tabela-uslugi a.tabela-nazwa-wiersza").first().getAttribute("href");
  await strona.locator("#tabela-uslugi a.tabela-nazwa-wiersza").first().click();
  await strona.waitForTimeout(200);
  const d2 = await strona.evaluate(() => ({ xss: window.__xss, hash: location.hash }));
  wynik("dane zatrute: tekst wyświetlony dosłownie na wszystkich trasach, bez wykonania kodu", problemy.length === 0 && d2.xss === undefined && /%3Cimg/.test(zatrutaNazwa), problemy.join(" | ") + " " + zatrutaNazwa);
  wynik("dane zatrute: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await stub("/_stan", bazowy);
  await kontekst.close();
}

async function scenariuszDanychNiepelnych(przegladarka) {
  const bazowy = stanBazowy();
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  const bezSekcji = JSON.parse(JSON.stringify(bazowy));
  const nexus = bezSekcji.serwery["danaco-nexus"];
  for (const klucz of ["procesor", "pamiec", "kontenery", "maszyny", "siec", "sesje", "kosz", "procesy"]) nexus[klucz] = { dostepne: false, powod: `Źródło danych (${klucz}) nie odpowiada.` };
  nexus.uslugi = [];
  nexus.dyski = [];
  nexus.alarmy = [];
  nexus.trend = { krok_s: 60, punkty: [] };
  bezSekcji.serwery["danaco-server"] = { serwer: "danaco-server", osiagalny: false, powod: "Brak połączenia z danaco-server.", ostatni_stan: null };
  await stub("/_stan", bezSekcji);
  await przejdz(strona, "#/");
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Brak łączności/.test(document.body.innerText), null, { timeout: 5000 });
  const kafelek = (await strona.locator(".kafelek-serwera").first().innerText()).replace(/\s+/g, " ");
  wynik("dane niepełne: kafelek nie twierdzi, że wszystko jest w porządku", !/Wszystko w porządku/.test(kafelek) && /brak danych/.test(kafelek), kafelek.slice(0, 160));
  const surowe = [];
  for (const trasa of TRASY) {
    await przejdz(strona, trasa);
    const tekst = await strona.locator("#widok").innerText();
    if (/undefined|NaN|\[object|\bnull\b/.test(tekst)) surowe.push(trasa);
  }
  wynik("dane niepełne: komunikaty po polsku, bez surowych wartości", surowe.length === 0, surowe.join(", "));
  await przejdz(strona, "#/serwer/danaco-nexus/pamiec");
  wynik("dane niepełne: obszar bez danych pokazuje powód", /Nie udało się odczytać: Źródło danych \(pamiec\) nie odpowiada/.test(await strona.locator("#widok").innerText()));
  wynik("dane niepełne: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));

  await stub("/_stan", bazowy);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/procesy/7001-8001"));
  await naZywo(strona);
  await strona.click("#przycisk-odswiez");
  await czekajNaTytul(strona, /^node$/);
  const bezProcesu =JSON.parse(JSON.stringify(bazowy));
  bezProcesu.serwery["danaco-nexus"].procesy.sieroty = [];
  await stub("/_stan", bezProcesu);
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Tej pozycji już nie ma na serwerze/.test(document.body.innerText), null, { timeout: 6000 });
  const t = await strona.locator("#widok").innerText();
  wynik("znikający element: komunikat, ostatnio widziane dane i brak przycisku naprawy", /Tej pozycji już nie ma/.test(t) && /Polecenie uruchomienia/.test(t) && (await strona.locator(".panel-akcji").count()) === 0, t.replace(/\s+/g, " ").slice(0, 300));
  wynik("znikający element: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await stub("/_stan", bazowy);
  await kontekst.close();
}

async function odpornosc(przegladarka, od, doN) {
  const bazowy = stanBazowy();
  const { kontekst, strona } = await otworz(przegladarka);
  const defekty = [];
  strona.on("console", (m) => { if (m.type() === "error" && /Nie udało się zbudować sekcji/.test(m.text())) defekty.push(m.text().slice(0, 160)); });
  strona.on("pageerror", (blad) => defekty.push("wyjątek: " + blad.message));
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  let ziarno = 4242;
  const los = () => { ziarno = (ziarno * 1103515245 + 12345) % 2147483648; return ziarno / 2147483648; };
  const sciezki = [];
  const zbierz = (w, prefiks) => { if (w && typeof w === "object") for (const k of Object.keys(w)) { sciezki.push(prefiks.concat(k)); zbierz(w[k], prefiks.concat(k)); } };
  zbierz(bazowy.serwery, ["serwery"]);
  const kandydaci = sciezki.filter((s) => s.length >= 3);
  const wartosci = [null, "tekst", 0, -5, [], {}, true, 1e99, "2026-13-45T99:99:99Z", [null], [{}], { x: 1 }];
  for (let i = 0; i < doN; i += 1) {
    const kopiaStanu = JSON.parse(JSON.stringify(bazowy));
    const sciezka = kandydaci[Math.floor(los() * kandydaci.length)];
    let cel = kopiaStanu;
    for (const k of sciezka.slice(0, -1)) cel = cel && cel[k];
    if (!cel || typeof cel !== "object") continue;
    const rodzaj = Math.floor(los() * (wartosci.length + 1));
    if (i < od) continue;
    if (rodzaj === wartosci.length) delete cel[sciezka[sciezka.length - 1]]; else cel[sciezka[sciezka.length - 1]] = JSON.parse(JSON.stringify(wartosci[rodzaj]));
    await stub("/_stan", kopiaStanu);
    if (i % 4 === 0) await przejdz(strona, TRASY[(i / 4) % TRASY.length]);
    await strona.click("#przycisk-odswiez");
    await strona.waitForTimeout(80);
  }
  wynik(`odporność: uszkodzone stany ${od + 1}–${doN} ze 120 na kolejnych trasach nie wywołują błędów`, defekty.length === 0, defekty.slice(0, 3).join(" | "));
  await stub("/_stan", bazowy);
  await kontekst.close();
}
const scenariuszOdpornosci = (przegladarka) => odpornosc(przegladarka, 0, 60);
const scenariuszOdpornosciDalszej = (przegladarka) => odpornosc(przegladarka, 60, 120);

/* ---------- Dostępność (axe-core) ---------- */

/* ---------- Uprawnienia plików i katalogów ---------- */

async function scenariuszUprawnien(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  const katalog = async (sciezka) => {
    await strona.evaluate((t) => { location.hash = t; }, "#/serwer/danaco-nexus/pliki/" + encodeURIComponent(sciezka));
    await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  };
  const okno = strona.locator("#okno-wlasciwosci");
  const zapisane = async () => (await licznik()).uprawnienia || [];
  const zrzut = async (nazwa) => { if (process.env.DANACO_ZRZUTY_UPRAWNIEN) await okno.screenshot({ path: path.join(process.env.DANACO_ZRZUTY_UPRAWNIEN, nazwa + ".png") }); };
  await katalog("/srv/dane");
  await strona.locator(".tabela-plikow tr", { hasText: "projekt" }).locator("button", { hasText: "Uprawnienia" }).click();
  await okno.locator("select").first().waitFor({ timeout: 8000 });
  wynik("uprawnienia: okno z nazwą wpisu, właścicielem i prawami ósemkowo", /projekt/.test(await okno.locator("h2").innerText()) && (await okno.locator('select').first().inputValue()) === "admin"
    && (await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').inputValue()) === "755");
  await okno.locator('input[aria-label="Pozostali: odczyt"]').uncheck();
  await okno.locator('input[aria-label="Pozostali: wykonanie"]').uncheck();
  wynik("uprawnienia: pola wyboru praw aktualizują zapis ósemkowy", (await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').inputValue()) === "750");
  await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').fill("700");
  await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').press("Tab");
  wynik("uprawnienia: wpisanie ósemkowe ustawia pola wyboru", (await okno.locator('input[aria-label="Grupa: odczyt"]').isChecked()) === false && (await okno.locator('input[aria-label="Właściciel: wykonanie"]').isChecked()) === true);
  await okno.locator('select[data-klucz="upr|acl|nazwa"]').selectOption("agent");
  await okno.locator('input[data-klucz="upr|acl|nowy|2"]').check();
  await okno.locator("button", { hasText: "Dodaj wpis" }).first().click();
  wynik("uprawnienia: dodany wpis ACL widać w tabeli jako nowy", /Konto agent/.test(await okno.locator(".uprawnienia-tabela").innerText()) && /nowy/.test(await okno.locator(".uprawnienia-tabela").innerText()));
  await okno.locator(".uprawnienia-tabela").scrollIntoViewIfNeeded();
  await zrzut("acl");
  await okno.locator("button", { hasText: "Pokaż zmiany" }).click();
  await okno.locator(".uprawnienia-karta").waitFor({ timeout: 8000 });
  await zrzut("podglad-zwykly");
  const bylo = await okno.locator(".uprawnienia-karta dl").innerText();
  wynik("uprawnienia: także zwykła zmiana najpierw pokazuje „było → będzie”", /Było\s+admin:danaco-projekty · 0755/.test(bylo) && /Będzie\s+admin:danaco-projekty · 0700/.test(bylo) && (await zapisane()).length === 0, bylo.replace(/\s+/g, " "));
  await okno.locator("button", { hasText: "Zapisz zmiany" }).click();
  await okno.locator(".okno-sukces").waitFor({ timeout: 8000 });
  await zrzut("wynik");
  const pierwsza = (await zapisane())[0];
  wynik("uprawnienia: zmiana wysyła tylko to, co zmieniono", pierwsza.sciezka === "/srv/dane/projekt" && pierwsza.prawa === "700" && /^token-podgladu-/.test(pierwsza.token_podgladu) && !("wlasciciel" in pierwsza) && !pierwsza.rekurencja
    && JSON.stringify(pierwsza.acl) === JSON.stringify([{ dzialanie: "ustaw", rodzaj: "konto", nazwa: "agent", prawa: 6, domyslne: false }]), JSON.stringify(pierwsza));
  wynik("uprawnienia: wynik mówi, ile wpisów zmieniono", /zmieniono 1 wpis/.test(await okno.innerText()));
  await okno.locator("button", { hasText: "Zamknij" }).last().click();
  await strona.locator(".tabela-plikow tr", { hasText: "projekt" }).locator("button", { hasText: "Uprawnienia" }).click();
  await okno.locator("select").first().waitFor({ timeout: 8000 });
  wynik("uprawnienia: po ponownym otwarciu widać zapisany stan i wpis ACL", (await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').inputValue()) === "700" && /Konto agent/.test(await okno.locator(".uprawnienia-tabela").innerText()));
  await okno.locator("button", { hasText: "Usuń" }).first().click();
  wynik("uprawnienia: wpis ACL oznaczony do usunięcia można przywrócić", (await okno.locator("button", { hasText: "Przywróć" }).count()) === 1);
  await okno.locator("button", { hasText: "Przywróć" }).click();
  wynik("uprawnienia: bez zmian przycisk podglądu jest wyłączony", await okno.locator("button", { hasText: "Pokaż zmiany" }).isDisabled());
  await okno.getByLabel("Także zawartość katalogu").check();
  await okno.locator("button", { hasText: "Pliki 644, katalogi 755" }).click();
  wynik("uprawnienia: zawartość katalogu ma osobne prawa plików i katalogów", (await okno.locator('input[data-klucz="upr|pliki|oktalnie"]').inputValue()) === "644" && (await okno.locator('input[data-klucz="upr|katalogi|oktalnie"]').inputValue()) === "755");
  await okno.locator('input[data-klucz="upr|pliki|oktalnie"]').fill("600");
  await okno.locator('input[data-klucz="upr|pliki|oktalnie"]').press("Tab");
  await okno.locator("button", { hasText: "Pokaż zmiany" }).click();
  await okno.locator("button", { hasText: /^Zmień \d+ wpis/ }).waitFor({ timeout: 8000 });
  await zrzut("podglad");
  wynik("uprawnienia: rekurencja najpierw liczy zmiany i prosi o potwierdzenie", /Zmienisz 4 wpisy/.test(await okno.innerText()) && (await zapisane()).length === 1);
  const pominiete = await okno.locator(".uprawnienia-karta dl").innerText();
  wynik("uprawnienia: podgląd opisuje pominięte wpisy z poprawną odmianą", /1 dowiązanie, 2 pliki z twardym dowiązaniem/.test(pominiete), pominiete.replace(/\s+/g, " "));
  await okno.locator("button", { hasText: "Wróć" }).click();
  await okno.locator("button", { hasText: "Pokaż zmiany" }).click();
  await okno.locator("button", { hasText: /^Zmień \d+ wpis/ }).click();
  await okno.locator(".pole-blad").waitFor({ timeout: 8000 });
  const tekstWyniku = await okno.innerText();
  wynik("uprawnienia: wynik z błędami wymienia ścieżkę i kod oraz plik cofania", /z błędami: 1/.test(tekstWyniku) && /glowny\.txt/.test(tekstWyniku) && /eperm/.test(tekstWyniku) && /uprawnienia-cofanie-probne\.jsonl/.test(tekstWyniku), tekstWyniku.replace(/\s+/g, " "));
  const druga = (await zapisane())[1];
  wynik("uprawnienia: potwierdzona rekurencja niesie token podglądu i prawa osobno", druga.rekurencja === true && !("podglad_wpisow" in druga) && /^token-podgladu-/.test(druga.token_podgladu) && druga.zawartosc.prawa_plikow === "600" && druga.zawartosc.prawa_katalogow === "755", JSON.stringify(druga));
  await strona.keyboard.press("Escape");
  wynik("uprawnienia: Esc zamyka okno", !(await okno.evaluate((o) => o.open)));
  await strona.locator(".tabela-plikow tr", { hasText: "notatki.txt" }).locator("input[type=checkbox]").check();
  await strona.locator(".tabela-plikow tr", { hasText: "projekt" }).locator("input[type=checkbox]").check();
  await strona.locator("button", { hasText: "Uprawnienia zaznaczonych" }).click();
  await okno.locator("select").first().waitFor({ timeout: 8000 });
  wynik("uprawnienia: wiele wpisów — bez zmian domyślnie, zapis wyłączony", /2 wpisy/.test(await okno.locator("h2").innerText()) && await okno.locator("button", { hasText: "Pokaż zmiany" }).isDisabled()
    && (await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').count()) === 0);
  await okno.locator('select[data-klucz="upr|grupa"]').selectOption("danaco-admini");
  await okno.locator("button", { hasText: "Pokaż zmiany" }).click();
  await okno.locator("button", { hasText: "Zapisz zmiany" }).click();
  await okno.locator(".okno-sukces").first().waitFor({ timeout: 8000 });
  const grupy = (await zapisane()).slice(2);
  wynik("uprawnienia: zmiana grupy trafia do każdego zaznaczonego wpisu", grupy.length === 2 && grupy.every((z) => z.grupa === "danaco-admini" && !("prawa" in z)), JSON.stringify(grupy));
  await okno.locator("button", { hasText: "Zamknij" }).last().click();
  await strona.locator(".tabela-plikow tr", { hasText: "notatki.txt" }).locator("button", { hasText: "Uprawnienia" }).click();
  await okno.locator("select").first().waitFor({ timeout: 8000 });
  await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').fill("777");
  await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').press("Tab");
  await okno.locator("button", { hasText: "Pokaż zmiany" }).click();
  await okno.locator(".komunikat").waitFor({ timeout: 8000 });
  wynik("uprawnienia: podgląd ostrzega o zdjęciu setuid i setgid", /Zdejmę bity setuid i setgid z 1 pliku/.test(await okno.innerText()));
  await okno.locator("button", { hasText: "Zapisz zmiany" }).click();
  await okno.locator('button[aria-label="Zamknij okno"]').click();
  const pytanie = await okno.locator(".uprawnienia-pytanie").innerText();
  wynik("uprawnienia: zamknięcie w trakcie pracy pyta o potwierdzenie", /trwa/.test(pytanie) && await okno.evaluate((o) => o.open), pytanie.replace(/\s+/g, " "));
  await okno.locator("button", { hasText: "Zostań" }).click();
  wynik("uprawnienia: „Zostań” zostawia okno otwarte", await okno.evaluate((o) => o.open) && (await okno.locator(".uprawnienia-pytanie").count()) === 0);
  await strona.keyboard.press("Escape");
  wynik("uprawnienia: Esc w trakcie pracy też pyta", (await okno.locator(".uprawnienia-pytanie").count()) === 1 && await okno.evaluate((o) => o.open));
  await okno.locator("button", { hasText: "Zamknij mimo to" }).click();
  wynik("uprawnienia: „Zamknij mimo to” zamyka okno", !(await okno.evaluate((o) => o.open)));
  await katalog("/etc");
  await strona.locator(".tabela-plikow tr", { hasText: "hosts" }).locator("button", { hasText: "Uprawnienia" }).click();
  await okno.locator(".komunikat").waitFor({ timeout: 8000 });
  wynik("uprawnienia: plik systemowy dostaje ostrzeżenie ze skutkami i formularz, bez odmowy (R-08)", /plik systemowy/.test(await okno.innerText()) && (await okno.locator("select").count()) > 0);
  await strona.keyboard.press("Escape");
  const axe = zrodloAxe();
  if (axe !== null) {
    await katalog("/srv/dane");
    await strona.locator(".tabela-plikow tr", { hasText: "projekt" }).locator("button", { hasText: "Uprawnienia" }).click();
    await okno.locator("select").first().waitFor({ timeout: 8000 });
    await okno.getByLabel("Także zawartość katalogu").check();
    await strona.evaluate(axe);
    const naruszenia = await strona.evaluate(async () => (await window.axe.run(document.querySelector("#okno-wlasciwosci"), { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => v.id + " (" + v.nodes.length + ")"));
    wynik("uprawnienia: okno bez naruszeń dostępności axe-core", naruszenia.length === 0, naruszenia.join(", "));
    await zrzut("zawartosc");
    await strona.keyboard.press("Escape");
  }
  wynik("uprawnienia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszUprawnienWTelefonie(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc: 400, wysokosc: 800 });
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await strona.evaluate((t) => { location.hash = t; }, "#/serwer/danaco-nexus/pliki/" + encodeURIComponent("/srv/dane"));
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  const okno = strona.locator("#okno-wlasciwosci");
  await strona.locator(".tabela-plikow tr", { hasText: "projekt" }).locator("button", { hasText: "Uprawnienia" }).click();
  await okno.locator("select").first().waitFor({ timeout: 8000 });
  await okno.getByLabel("Także zawartość katalogu").check();
  await okno.locator("button", { hasText: "Pliki 644, katalogi 755" }).click();
  const zmierz = () => okno.evaluate((o) => { const t = o.querySelector(".okno-tresc"); return { okno: o.scrollWidth <= o.clientWidth, tresc: t.scrollWidth <= t.clientWidth, szerokosc: o.getBoundingClientRect().width }; });
  const miary = await zmierz();
  wynik("uprawnienia (telefon): okno mieści się w ekranie bez przewijania w poziomie", miary.okno && miary.tresc && miary.szerokosc <= 400, JSON.stringify(miary));
  if (process.env.DANACO_ZRZUTY_UPRAWNIEN) await okno.screenshot({ path: path.join(process.env.DANACO_ZRZUTY_UPRAWNIEN, "telefon.png") });
  wynik("uprawnienia (telefon): brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Właściwości plików i katalogów ---------- */

async function przygotujWlasciwosci(przegladarka, opcje) {
  const otwarte = await otworz(przegladarka, opcje);
  const { strona } = otwarte;
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  const katalog = async (sciezka) => {
    await strona.evaluate((t) => { location.hash = t; }, "#/serwer/danaco-nexus/pliki/" + encodeURIComponent(sciezka));
    await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  };
  const okno = strona.locator("#okno-wlasciwosci");
  const wiersz = (nazwa) => strona.locator(".tabela-plikow tbody tr").filter({ has: strona.locator(".tabela-plikow-nazwa span", { hasText: new RegExp("^" + nazwa.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "$") }) });
  const otworzOkno = async (nazwa) => {
    await wiersz(nazwa).getByRole("button", { name: "Właściwości" }).click();
    await okno.getByRole("tab").first().waitFor({ timeout: 8000 });
  };
  const zakladka = (nazwa) => okno.getByRole("tab", { name: nazwa, exact: true });
  const wybierz = async (nazwa) => { await zakladka(nazwa).click(); };
  const tekst = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const miary = () => okno.evaluate((o) => { const t = o.querySelector(".okno-tresc"); const p = o.querySelector(".wlasciwosci-zakladki"); return { okno: o.scrollWidth <= o.clientWidth, tresc: !t || t.scrollWidth <= t.clientWidth, zakladki: !p || p.scrollWidth <= p.clientWidth + 1 || getComputedStyle(p).overflowX === "auto", szerokosc: o.getBoundingClientRect().width, wysokosc: o.getBoundingClientRect().height }; });
  const axe = zrodloAxe();
  const sprawdzAxe = async (opis) => {
    if (axe === null) return;
    await strona.evaluate(axe);
    const naruszenia = await strona.evaluate(async () => (await window.axe.run(document.querySelector("#okno-wlasciwosci"), { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => v.id + ": " + v.nodes.map((n) => n.target.join(" ")).join(" | ")));
    wynik("właściwości: " + opis + " bez naruszeń dostępności axe-core", naruszenia.length === 0, naruszenia.join("; "));
  };
  const zrzut = async (nazwa) => { if (process.env.DANACO_ZRZUTY_WLASCIWOSCI) await okno.screenshot({ path: path.join(process.env.DANACO_ZRZUTY_WLASCIWOSCI, nazwa + ".png") }); };
  return { ...otwarte, katalog, okno, wiersz, otworzOkno, zakladka, wybierz, tekst, miary, sprawdzAxe, zrzut };
}

async function scenariuszWlasciwosci(przegladarka) {
  const { kontekst, strona, bledy, katalog, okno, otworzOkno, zakladka, wybierz, tekst, miary, sprawdzAxe, zrzut } = await przygotujWlasciwosci(przegladarka);
  await strona.evaluate(() => {
    window.__schowek = null;
    Object.defineProperty(navigator, "clipboard", { value: { writeText: async (t) => { window.__schowek = t; } }, configurable: true });
  });
  await katalog("/srv/dane");
  await otworzOkno("projekt");
  await okno.getByText("Zawartość", { exact: true }).waitFor({ timeout: 8000 });
  wynik("właściwości: okno z nazwą wpisu i serwerem", (await okno.locator("h2").innerText()) === "projekt" && /Właściwości\s*·\s*danaco-nexus/i.test(await okno.locator(".k-kicker").innerText()));
  wynik("właściwości: cztery zakładki, pierwsza wybrana", (await okno.getByRole("tab").count()) === 4 && (await zakladka("Ogólne").getAttribute("aria-selected")) === "true"
    && (await okno.getByRole("tabpanel").getAttribute("aria-labelledby")) === "wl-zakladka-ogolne");
  const ogolne = await tekst();
  wynik("właściwości: typ, ścieżka, właściciel, grupa i prawa", /Typ Katalog/.test(ogolne) && /Ścieżka \/srv\/dane\/projekt/.test(ogolne) && /Właściciel admin \(1001\)/.test(ogolne) && /Grupa danaco-projekty \(1001\)/.test(ogolne)
    && /Prawa drwxr-xr-x · 0755/.test(ogolne), ogolne.slice(0, 400));
  wynik("właściwości: daty w pełnym zapisie (czas Polski)", /Zmieniono 6 października 2026[ ,]+22:00:00/.test(ogolne) && /Ostatni dostęp 7 października 2026/.test(ogolne), ogolne.slice(0, 500));
  wynik("właściwości: katalog liczy wpisy bezpośrednie, rozmiar tylko na żądanie", /Zawartość 2 wpisy bezpośrednio: 1 plik, 1 katalog/.test(ogolne) && /Rozmiar Nie policzono/.test(ogolne) && ((await licznik()).rozmiarKatalogu || 0) === 0, ogolne);
  wynik("właściwości: system plików z miejscem", /System plików ext4 · \/dev\/sda1 · zamontowany w \/ · wolne 50 GiB z 100 GiB/.test(ogolne), ogolne.slice(-200));
  await okno.getByRole("button", { name: "Policz rozmiar" }).click();
  await okno.getByText("W całym drzewie", { exact: false }).waitFor({ timeout: 8000 });
  const poRozmiarze = await tekst();
  wynik("właściwości: rozmiar katalogu liczony po kliknięciu, z liczbą plików", /Rozmiar 121 KiB \(123 458 B\), na dysku 256 KiB/.test(poRozmiarze) && /W całym drzewie: 2 pliki, 1 katalog, 1 dowiązanie/.test(poRozmiarze) && !/Wynik częściowy/.test(poRozmiarze), poRozmiarze.slice(300, 700));
  await okno.locator('[data-klucz="wl|kopiuj|sciezka"]').click();
  await okno.getByText("Skopiowano", { exact: true }).waitFor({ timeout: 4000 });
  wynik("właściwości: przycisk kopiowania wkłada ścieżkę do schowka", (await strona.evaluate(() => window.__schowek)) === "/srv/dane/projekt");
  await strona.evaluate(() => { Object.defineProperty(navigator, "clipboard", { value: undefined, configurable: true }); window.__polecenia = []; document.execCommand = (k) => { window.__polecenia.push(k); return true; }; });
  await okno.locator('[data-klucz="wl|kopiuj|sciezka"]').click();
  await okno.getByText("Skopiowano", { exact: true }).waitFor({ timeout: 4000 });
  wynik("właściwości: bez API schowka działa zaznaczenie i kopiowanie poleceniem", (await strona.evaluate(() => window.__polecenia)).includes("copy") && (await okno.locator(".wlasciwosci-schowek").count()) === 0);
  await sprawdzAxe("zakładka Ogólne");
  await zrzut("ogolne-katalog");
  wynik("właściwości: okno mieści się w ekranie", Object.values(await miary()).every((v) => v === true || typeof v === "number"), JSON.stringify(await miary()));
  await strona.keyboard.press("Escape");
  wynik("właściwości: Esc zamyka okno, fokus wraca do przycisku w wierszu", !(await okno.evaluate((o) => o.open)) && (await strona.evaluate(() => document.activeElement && document.activeElement.textContent)) === "Właściwości");

  // Klawiatura na zakładkach.
  await otworzOkno("projekt");
  await zakladka("Ogólne").focus();
  await strona.keyboard.press("ArrowRight");
  await okno.locator("select").first().waitFor({ timeout: 8000 });
  wynik("właściwości: strzałka w prawo otwiera Uprawnienia i przenosi fokus", (await zakladka("Uprawnienia").getAttribute("aria-selected")) === "true" && (await strona.evaluate(() => document.activeElement.id)) === "wl-zakladka-uprawnienia"
    && (await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').inputValue()) === "755");
  await strona.keyboard.press("ArrowRight");
  await okno.getByText("Zmień nazwę", { exact: true }).first().waitFor({ timeout: 8000 });
  wynik("właściwości: strzałka w prawo otwiera Operacje", (await zakladka("Operacje").getAttribute("aria-selected")) === "true");
  await strona.keyboard.press("End");
  await okno.getByText("Brak zapisanych zmian tej ścieżki.").waitFor({ timeout: 8000 });
  wynik("właściwości: End otwiera Historię, pusta historia ma komunikat", (await zakladka("Historia").getAttribute("aria-selected")) === "true" && (await licznik()).historia === 1);
  await strona.keyboard.press("ArrowRight");
  wynik("właściwości: strzałka za ostatnią zakładką wraca na pierwszą", (await zakladka("Ogólne").getAttribute("aria-selected")) === "true");
  await strona.keyboard.press("Home");
  wynik("właściwości: Home wybiera pierwszą zakładkę", (await zakladka("Ogólne").getAttribute("aria-selected")) === "true");
  await strona.keyboard.press("Escape");

  // Link „Uprawnienia” otwiera okno od razu na zakładce uprawnień; edytowane prawa zostają po przełączeniu zakładek.
  await strona.locator(".tabela-plikow tr", { hasText: "projekt" }).getByRole("button", { name: "Uprawnienia", exact: true }).click();
  await okno.locator("select").first().waitFor({ timeout: 8000 });
  wynik("właściwości: link „Uprawnienia” otwiera okno na zakładce uprawnień", (await zakladka("Uprawnienia").getAttribute("aria-selected")) === "true" && /projekt/.test(await okno.locator("h2").innerText()));
  await okno.locator('input[aria-label="Pozostali: odczyt"]').uncheck();
  await wybierz("Ogólne");
  await wybierz("Uprawnienia");
  wynik("właściwości: niezapisane zmiany uprawnień przetrwają zmianę zakładki", (await okno.locator('input[data-klucz="upr|prawa|oktalnie"]').inputValue()) === "751");
  await sprawdzAxe("zakładka Uprawnienia");
  await zrzut("uprawnienia");
  await strona.keyboard.press("Escape");

  // Zaznaczenie jednego wpisu: przycisk na pasku, wiele wpisów: tylko uprawnienia.
  await strona.locator(".tabela-plikow tr", { hasText: "notatki.txt" }).locator("input[type=checkbox]").check();
  await strona.locator(".eksplorator-pasek-zaznaczonych").getByRole("button", { name: "Właściwości" }).click();
  await okno.getByRole("tab").first().waitFor({ timeout: 8000 });
  wynik("właściwości: przycisk na pasku zaznaczonych otwiera okno wpisu", (await okno.locator("h2").innerText()) === "notatki.txt");
  await strona.keyboard.press("Escape");
  await strona.locator(".tabela-plikow tr", { hasText: "projekt" }).locator("input[type=checkbox]").check();
  wynik("właściwości: przy dwóch zaznaczonych nie ma przycisku właściwości", (await strona.locator(".eksplorator-pasek-zaznaczonych").getByRole("button", { name: "Właściwości" }).count()) === 0);
  await strona.locator(".eksplorator-pasek-zaznaczonych").getByRole("button", { name: "Uprawnienia zaznaczonych" }).click();
  await okno.locator("select").first().waitFor({ timeout: 8000 });
  wynik("właściwości: wiele wpisów otwiera same uprawnienia, bez zakładek", (await okno.getByRole("tab").count()) === 0 && /2 wpisy/.test(await okno.locator("h2").innerText()) && /Uprawnienia\s*·/i.test(await okno.locator(".k-kicker").innerText()));
  await strona.keyboard.press("Escape");

  // Plik: rozmiar, typ zawartości, suma SHA-256 policzona na żądanie.
  await katalog("/srv/dane/projekt");
  await otworzOkno("glowny.txt");
  await okno.getByText("SHA-256", { exact: true }).waitFor({ timeout: 8000 });
  const plik1 = await tekst();
  wynik("właściwości: plik ma rozmiar bajtowy, typ zawartości i zajęte miejsce", /Rozmiar 2 B \(2 B\)/.test(plik1) && /Typ zawartości text\/plain · Tekst UTF-8/.test(plik1) && /Zajmuje na dysku 4 KiB/.test(plik1), plik1.slice(0, 400));
  wynik("właściwości: suma SHA-256 nie jest liczona bez kliknięcia", ((await licznik()).suma || 0) === 0);
  await okno.getByRole("button", { name: "Policz sumę SHA-256" }).click();
  const oczekiwana = require("crypto").createHash("sha256").update("g\n").digest("hex");
  await okno.getByText(oczekiwana).waitFor({ timeout: 8000 });
  await okno.locator('[data-klucz="wl|kopiuj|sha"]').click();
  await zrzut("ogolne-plik");
  wynik("właściwości: suma SHA-256 po kliknięciu, z kopiowaniem", (await okno.locator(".wlasciwosci-suma").innerText()) === oczekiwana, oczekiwana);
  await strona.keyboard.press("Escape");

  // Dowiązanie symboliczne.
  await katalog("/srv/dane");
  await otworzOkno("skrot");
  await okno.getByText("Cel dowiązania").waitFor({ timeout: 8000 });
  const link = await tekst();
  wynik("właściwości: dowiązanie pokazuje cel i rodzaj celu", /Typ Dowiązanie symboliczne do katalogu/.test(link) && /Cel dowiązania \/etc/.test(link), link.slice(0, 300));
  await strona.keyboard.press("Escape");
  wynik("właściwości: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszWlasciwosciOperacji(przegladarka) {
  const { kontekst, strona, bledy, katalog, okno, otworzOkno, wybierz, tekst, sprawdzAxe, zrzut } = await przygotujWlasciwosci(przegladarka);
  const operacje = async () => (await licznik()).operacjeNaWpisie || [];
  await katalog("/srv/dane");

  // Zmiana nazwy: okno i lista idą za nową nazwą, historia pokazuje zmianę.
  await otworzOkno("projekt");
  await wybierz("Operacje");
  await okno.getByLabel("Nowa nazwa").waitFor({ timeout: 8000 });
  await okno.getByLabel("Nowa nazwa").fill("");
  await okno.getByRole("button", { name: "Zmień nazwę", exact: true }).click();
  wynik("operacje: pusta nazwa daje komunikat zamiast żądania", /Wpisz nową nazwę\./.test(await tekst()));
  await okno.getByLabel("Nowa nazwa").fill("projekt-nowy");
  await okno.getByLabel("Nowa nazwa").press("Enter");
  await okno.getByText("Zmieniono nazwę na projekt-nowy.").waitFor({ timeout: 8000 });
  await strona.waitForFunction(() => /projekt-nowy/.test(document.querySelector(".tabela-plikow")?.textContent || ""), null, { timeout: 8000 });
  wynik("operacje: zmiana nazwy przestawia okno i listę", (await okno.locator("h2").innerText()) === "projekt-nowy" && (await okno.getByLabel("Nowa nazwa").inputValue()) === "projekt-nowy");
  await wybierz("Historia");
  await okno.getByText("Zmiana nazwy").waitFor({ timeout: 8000 });
  const historia = await tekst();
  wynik("operacje: historia pokazuje zmianę nazwy z miejscem przed i po", /Zmiana nazwy Wykonano/.test(historia) && /Z \/srv\/dane\/projekt Do \/srv\/dane\/projekt-nowy/.test(historia), historia);
  await sprawdzAxe("zakładka Historia");
  await zrzut("historia");

  // Przeniesienie pliku do innego katalogu, kopiowanie z konfliktem nazwy.
  await strona.keyboard.press("Escape");
  await otworzOkno("notatki.txt");
  await wybierz("Operacje");
  await okno.getByLabel("Katalog docelowy").first().fill("/srv/dane/projekt-nowy");
  await okno.getByRole("button", { name: "Przenieś", exact: true }).click();
  await okno.getByText("Przeniesiono do /srv/dane/projekt-nowy/notatki.txt.").waitFor({ timeout: 8000 });
  const przeniesienie = (await operacje())[0];
  wynik("operacje: przeniesienie wysyła ścieżkę, katalog i nazwę", przeniesienie.rodzaj === "przenies" && przeniesienie.sciezka === "/srv/dane/notatki.txt" && przeniesienie.katalog === "/srv/dane/projekt-nowy" && przeniesienie.nazwa === "notatki.txt" && !("konflikt" in przeniesienie), JSON.stringify(przeniesienie));
  await strona.waitForFunction(() => !/notatki\.txt/.test(document.querySelector(".tabela-plikow")?.textContent || ""), null, { timeout: 8000 });
  await wybierz("Ogólne");
  await okno.getByText("/srv/dane/projekt-nowy/notatki.txt").first().waitFor({ timeout: 8000 });
  wynik("operacje: po przeniesieniu okno pokazuje nową ścieżkę, a lista traci wpis", /Ścieżka \/srv\/dane\/projekt-nowy\/notatki\.txt/.test(await tekst()));
  await strona.keyboard.press("Escape");
  await katalog("/srv/dane/projekt-nowy");
  await otworzOkno("glowny.txt");
  await wybierz("Operacje");
  await okno.getByLabel("Katalog docelowy").first().fill("/srv/dane/projekt-nowy");
  await okno.getByRole("button", { name: "Kopiuj", exact: true }).click();
  await okno.getByText(/W katalogu docelowym jest już wpis/).waitFor({ timeout: 8000 });
  const konflikt = await tekst();
  wynik("operacje: konflikt nazwy pyta i proponuje nową nazwę", /„glowny\.txt”/.test(konflikt) && /Zapisz jako „glowny \(kopia 2026-10-08 12-00\)\.txt”/i.test(konflikt) && /Zastąp — obecny trafi do kosza/i.test(konflikt), konflikt.slice(-400));
  const przyciskNazwy = okno.getByRole("button", { name: /Zapisz jako/i });
  wynik("operacje: przycisk „Zapisz jako” pokazuje nazwę dosłownie, bez wielkich liter", (await przyciskNazwy.innerText()) === "Zapisz jako „glowny (kopia 2026-10-08 12-00).txt”" && (await przyciskNazwy.evaluate((e) => getComputedStyle(e).textTransform)) === "none", await przyciskNazwy.innerText());
  await sprawdzAxe("konflikt nazwy na zakładce Operacje");
  await zrzut("operacje-konflikt");
  await okno.getByRole("button", { name: "Anuluj", exact: true }).click();
  wynik("operacje: Anuluj zamyka pytanie o konflikt", (await okno.locator(".wlasciwosci-konflikt").count()) === 0);
  await okno.getByRole("button", { name: "Kopiuj", exact: true }).click();
  await okno.getByRole("button", { name: /Zapisz jako/ }).click();
  await okno.getByText(/Skopiowano do \/srv\/dane\/projekt-nowy\/glowny \(kopia 2026-10-08 12-00\)\.txt\./).waitFor({ timeout: 8000 });
  const kopia = (await operacje()).filter((o) => o.rodzaj === "kopiuj");
  wynik("operacje: kopia z nową nazwą wysyła wybrany sposób rozwiązania konfliktu", kopia.length === 3 && !("konflikt" in kopia[0]) && !("konflikt" in kopia[1]) && kopia[2].konflikt === "nowa-nazwa", JSON.stringify(kopia));
  wynik("operacje: po kopii jest link do katalogu z kopią", (await okno.getByRole("link", { name: "Pokaż w katalogu" }).count()) === 1);
  await okno.getByRole("button", { name: "Kopiuj", exact: true }).click();
  await okno.getByRole("button", { name: /Zastąp/ }).click();
  await okno.getByText("Nie można zastąpić wpisu nim samym.").waitFor({ timeout: 8000 });
  wynik("operacje: zastąpienie wpisu nim samym kończy się odmową", (await operacje()).filter((o) => o.rodzaj === "kopiuj").pop().konflikt === "zamien" && (await okno.locator("p.pole-blad").count()) === 1);
  await okno.getByLabel("Nazwa w katalogu docelowym").fill("notatki.txt");
  await okno.getByRole("button", { name: "Kopiuj", exact: true }).click();
  await okno.getByRole("button", { name: /Zastąp/ }).click();
  await okno.getByText("Skopiowano do /srv/dane/projekt-nowy/notatki.txt.").waitFor({ timeout: 8000 });
  wynik("operacje: zastąpienie innego wpisu wysyła konflikt „zamien” i nazwę", (await operacje()).filter((o) => o.rodzaj === "kopiuj").pop().nazwa === "notatki.txt");

  // Pakowanie do ZIP.
  await strona.keyboard.press("Escape");
  await katalog("/srv/dane");
  await otworzOkno("projekt-nowy");
  await wybierz("Operacje");
  await okno.getByLabel("Nazwa archiwum").waitFor({ timeout: 8000 });
  wynik("operacje: nazwa archiwum jest domyślnie nazwą wpisu z .zip", (await okno.getByLabel("Nazwa archiwum").inputValue()) === "projekt-nowy.zip");
  await okno.getByLabel("Nazwa archiwum").fill("za-duze.zip");
  await okno.getByRole("button", { name: "Spakuj", exact: true }).click();
  await okno.getByText(/przekraczają limit 2 GiB/).waitFor({ timeout: 8000 });
  wynik("operacje: przekroczony limit rozmiaru daje czytelny komunikat", (await okno.locator("p.pole-blad").count()) === 1);
  await okno.getByLabel("Nazwa archiwum").fill("projekt-nowy.zip");
  await okno.getByRole("button", { name: "Spakuj", exact: true }).click();
  await okno.getByText(/Utworzono \/srv\/dane\/projekt-nowy\.zip \(2\sKiB, \d+ wpis[a-zó]*\)/).waitFor({ timeout: 8000 });
  const pobranie = strona.waitForEvent("download", { timeout: 8000 });
  await okno.getByRole("button", { name: "Pobierz archiwum" }).click();
  await pobranie;
  wynik("operacje: archiwum powstaje obok i można je od razu pobrać", (await licznik()).pobierany === "/srv/dane/projekt-nowy.zip");
  await strona.waitForFunction(() => /projekt-nowy\.zip/.test(document.querySelector(".tabela-plikow")?.textContent || ""), null, { timeout: 8000 });
  await okno.getByRole("link", { name: "Pokaż w katalogu" }).click();
  wynik("operacje: „Pokaż w katalogu” zamyka okno i otwiera katalog z archiwum", !(await okno.evaluate((o) => o.open)) && decodeURIComponent(await strona.evaluate(() => location.hash)).endsWith("/pliki//srv/dane"));
  await otworzOkno("projekt-nowy");
  await wybierz("Operacje");
  await okno.getByLabel("Nazwa archiwum").waitFor({ timeout: 8000 });

  // Zamknięcie okna w trakcie długiej operacji.
  await stub("/_ustaw", { opoznienieOperacji: 1500 });
  await okno.getByRole("button", { name: "Spakuj", exact: true }).click();
  await okno.getByRole("button", { name: "Pakuję…" }).waitFor({ timeout: 4000 });
  wynik("operacje: w trakcie pracy przyciski są wyłączone", await okno.getByRole("button", { name: "Przenieś", exact: true }).isDisabled());
  await strona.keyboard.press("Escape");
  await okno.getByText("Operacja trwa. Zamknięcie okna jej nie przerwie").waitFor({ timeout: 4000 });
  wynik("operacje: Esc w trakcie pracy pyta o zamknięcie, okno zostaje", await okno.evaluate((o) => o.open));
  await okno.getByRole("button", { name: "Zostań" }).click();
  await okno.getByText(/W katalogu docelowym jest już wpis/).waitFor({ timeout: 8000 });
  wynik("operacje: po „Zostań” widać wynik operacji", await okno.evaluate((o) => o.open));
  await stub("/_ustaw", { opoznienieOperacji: 0 });
  await strona.keyboard.press("Escape");
  await katalog("/srv/dane");
  await otworzOkno("projekt-nowy");
  await wybierz("Operacje");

  // Usunięcie do kosza z potwierdzeniem.
  await okno.getByRole("button", { name: "Usuń do kosza", exact: true }).click();
  await okno.getByText("zostanie przeniesiony do kosza").waitFor({ timeout: 4000 });
  await okno.getByRole("button", { name: "Anuluj", exact: true }).click();
  wynik("operacje: usunięcie wymaga potwierdzenia, Anuluj je cofa", (await okno.getByRole("button", { name: "Usuń do kosza", exact: true }).count()) === 1 && (await licznik()).usunietyPlik === undefined);
  await okno.getByRole("button", { name: "Usuń do kosza", exact: true }).click();
  await okno.getByRole("button", { name: "Usuń do kosza", exact: true }).click();
  await okno.getByText("Przeniesiono do kosza: projekt-nowy.").waitFor({ timeout: 8000 });
  wynik("operacje: usunięcie przenosi do kosza i zamyka możliwość dalszych operacji", (await licznik()).usunietyPlik === "/srv/dane/projekt-nowy" && (await okno.getByLabel("Nowa nazwa").count()) === 0);
  await strona.waitForFunction(() => !/projekt-nowy(?!\.zip)/.test(document.querySelector(".tabela-plikow")?.textContent || ""), null, { timeout: 8000 });
  await strona.keyboard.press("Escape");
  wynik("operacje: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszWlasciwosciWyjatkow(przegladarka) {
  const { kontekst, strona, bledy, katalog, okno, otworzOkno, zakladka, wybierz, tekst } = await przygotujWlasciwosci(przegladarka);

  // Wpis krytyczny dla serwera: wszystkie operacje dostępne, a okno ostrzega o skutkach.
  await katalog("/etc");
  await otworzOkno("caddy");
  await okno.getByText("Zawartość", { exact: true }).waitFor({ timeout: 8000 });
  wynik("wyjątki: wpis krytyczny ma ostrzeżenie w zakładce Ogólne", /Ten wpis jest krytyczny dla serwera/.test(await tekst()));
  await wybierz("Operacje");
  await okno.getByLabel("Nowa nazwa").waitFor({ timeout: 8000 });
  wynik("wyjątki: dla wpisu krytycznego zmiana nazwy, przeniesienie i usunięcie są dostępne", await okno.getByLabel("Nowa nazwa").isEnabled() && await okno.getByRole("button", { name: "Zmień nazwę", exact: true }).isEnabled()
    && await okno.getByRole("button", { name: "Przenieś", exact: true }).isEnabled() && await okno.getByRole("button", { name: "Usuń do kosza", exact: true }).isEnabled());
  await okno.getByRole("button", { name: "Usuń do kosza", exact: true }).click();
  wynik("wyjątki: usunięcie wpisu krytycznego pokazuje ostrzeżenie o skutkach przed potwierdzeniem", /krytyczny dla serwera/.test(await tekst()) && await okno.getByRole("button", { name: "Anuluj", exact: true }).isVisible());
  await okno.getByRole("button", { name: "Anuluj", exact: true }).click();
  wynik("wyjątki: kopiowanie i pakowanie wpisu krytycznego zostają dostępne", await okno.getByRole("button", { name: "Kopiuj", exact: true }).isEnabled() && await okno.getByRole("button", { name: "Spakuj", exact: true }).isEnabled());
  await strona.keyboard.press("Escape");

  // Odmowy serwera na każdej zakładce.
  await stub("/_scenariusz", { wlasciwosci: "blad" });
  await katalog("/srv/dane");
  await otworzOkno("projekt");
  await okno.getByText("Brak dostępu do /srv/dane/projekt.").waitFor({ timeout: 8000 });
  wynik("wyjątki: błąd odczytu ma komunikat i przycisk ponowienia", (await okno.getByRole("button", { name: "Spróbuj ponownie" }).count()) === 1);
  await stub("/_scenariusz", { wlasciwosci: null });
  await okno.getByRole("button", { name: "Spróbuj ponownie" }).click();
  await okno.getByText("Zawartość", { exact: true }).waitFor({ timeout: 8000 });
  await strona.keyboard.press("Escape");

  // Wynik częściowy rozmiaru i błąd liczenia.
  await stub("/_scenariusz", { rozmiar: "czesciowy", suma: "zmieniony", historia: "blad" });
  await katalog("/srv/dane");
  await otworzOkno("projekt");
  await okno.getByRole("button", { name: "Policz rozmiar" }).click();
  await okno.getByText(/Wynik częściowy/).waitFor({ timeout: 8000 });
  const czesciowy = await tekst();
  wynik("wyjątki: przerwane liczenie rozmiaru jest oznaczone jako częściowe", /Co najmniej 121 KiB/.test(czesciowy) && /Wynik częściowy: liczenie przerwano po 30 s \(limit czasu\)/.test(czesciowy) && /Pominięto 1 katalog z innego systemu plików/.test(czesciowy), czesciowy.slice(300, 800));
  await wybierz("Historia");
  await okno.getByText("Wewnętrzny błąd.").waitFor({ timeout: 8000 });
  wynik("wyjątki: błąd historii ma komunikat i ponowienie", (await okno.getByRole("button", { name: "Spróbuj ponownie" }).count()) === 1);
  await strona.keyboard.press("Escape");
  await katalog("/srv/dane/projekt");
  await otworzOkno("glowny.txt");
  await okno.getByRole("button", { name: "Policz sumę SHA-256" }).click();
  await okno.getByText(/zmieniał się w trakcie liczenia/).waitFor({ timeout: 8000 });
  wynik("wyjątki: plik zmieniony w trakcie liczenia sumy ma ostrzeżenie", true);
  await strona.keyboard.press("Escape");
  await stub("/_scenariusz", { rozmiar: "blad", suma: "blad", historia: null });
  await katalog("/srv/dane");
  await otworzOkno("projekt");
  await okno.getByRole("button", { name: "Policz rozmiar" }).click();
  await okno.getByText("Serwer danaco-nexus nie odpowiedział na czas.").waitFor({ timeout: 8000 });
  wynik("wyjątki: błąd liczenia rozmiaru można ponowić", (await okno.getByRole("button", { name: "Spróbuj ponownie" }).count()) === 1);
  await strona.keyboard.press("Escape");

  // Kosz: tylko do odczytu, bez zakładki uprawnień i bez zmian.
  await stub("/_scenariusz", { rozmiar: null, suma: null });
  await katalog("/danaco-nexus/danaco-trash/danaco-nexus/danaco-projects/x/2026-10-07T07-30-00-12-23_stary-projekt");
  await otworzOkno("a.txt");
  await okno.getByText("To wpis z kosza, tylko do odczytu.").waitFor({ timeout: 8000 });
  wynik("wyjątki: wpis z kosza nie ma zakładki uprawnień", (await okno.getByRole("tab").count()) === 3 && (await zakladka("Uprawnienia").count()) === 0);
  await wybierz("Operacje");
  await okno.getByRole("button", { name: "Pobierz plik" }).waitFor({ timeout: 8000 });
  wynik("wyjątki: wpis z kosza ma w operacjach tylko pobranie", (await okno.locator("fieldset").count()) === 1 && (await okno.getByLabel("Nowa nazwa").count()) === 0 && (await okno.getByRole("button", { name: "Usuń do kosza" }).count()) === 0);
  await strona.keyboard.press("Escape");

  // Edytor: przycisk właściwości obok pobierania.
  await katalog("/srv/dane/projekt");
  await strona.locator(".tabela-plikow a", { hasText: "glowny.txt" }).click();
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  await strona.getByRole("button", { name: "Właściwości" }).click();
  await okno.getByText("Zmieniono", { exact: true }).waitFor({ timeout: 8000 });
  wynik("wyjątki: edytor ma przycisk właściwości otwartego pliku", (await okno.locator("h2").innerText()) === "glowny.txt");
  await strona.keyboard.press("Escape");
  wynik("wyjątki: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszWlasciwosciWTelefonie(przegladarka) {
  const { kontekst, strona, bledy, katalog, okno, otworzOkno, wybierz, miary, sprawdzAxe, zrzut } = await przygotujWlasciwosci(przegladarka, { szerokosc: 400, wysokosc: 800 });
  await katalog("/srv/dane");
  await otworzOkno("projekt");
  await okno.getByText("Zawartość", { exact: true }).waitFor({ timeout: 8000 });
  await okno.getByRole("button", { name: "Policz rozmiar" }).click();
  await okno.getByText("W całym drzewie", { exact: false }).waitFor({ timeout: 8000 });
  const ogolne = await miary();
  wynik("właściwości (telefon): zakładka Ogólne mieści się w ekranie", ogolne.okno && ogolne.tresc && ogolne.szerokosc <= 400, JSON.stringify(ogolne));
  await sprawdzAxe("zakładka Ogólne w telefonie");
  await zrzut("telefon-ogolne");
  const kolejnosc = [["Operacje", okno.getByLabel("Nowa nazwa")], ["Historia", okno.getByText("Brak zapisanych zmian tej ścieżki.")], ["Uprawnienia", okno.locator("select").first()]];
  for (const [nazwa, gotowe] of kolejnosc) {
    await wybierz(nazwa);
    await gotowe.waitFor({ timeout: 8000 });
    const m = await miary();
    const pasek = await okno.locator(".wlasciwosci-zakladki").evaluate((e) => e.getBoundingClientRect().height);
    wynik("właściwości (telefon): pasek zakładek w zakładce " + nazwa + " nie jest ściśnięty", pasek >= 44, String(pasek));
    wynik("właściwości (telefon): zakładka " + nazwa + " mieści się w ekranie", m.okno && m.tresc && m.szerokosc <= 400, JSON.stringify(m));
    await zrzut("telefon-" + nazwa.toLowerCase());
  }
  const przyciski = await okno.getByRole("tab").evaluateAll((el) => el.map((e) => { const r = e.getBoundingClientRect(); return { w: Math.round(r.width), h: Math.round(r.height) }; }));
  wynik("właściwości (telefon): zakładki mają co najmniej 44 px wysokości", przyciski.every((p) => p.h >= 44), JSON.stringify(przyciski));
  await strona.keyboard.press("Escape");
  wynik("właściwości (telefon): brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) {
    if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  }
  return null;
}

async function scenariuszDostepnosc(przegladarka) {
  const axe = zrodloAxe();
  if (axe === null) {
    console.log("POMIN  dostępność: brak biblioteki axe-core (ustaw AXE_CORE na ścieżkę axe.min.js)");
    return;
  }
  const naruszenia = async (strona) => {
    if (!(await strona.evaluate(() => !!window.axe))) await strona.evaluate(axe);
    return await strona.evaluate(async () => {
      const w = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } });
      return w.violations.map((v) => `${v.id} (${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")})`);
    });
  };
  const trasy = ["#/", "#/serwer/danaco-nexus", "#/serwer/danaco-nexus/dostep", "#/serwer/danaco-nexus/uslugi", "#/serwer/danaco-nexus/pamiec/procesy", "#/serwer/danaco-nexus/procesy", "#/serwer/danaco-nexus/sesje", "#/serwer/danaco-nexus/siec", "#/serwer/danaco-nexus/kosz", "#/serwer/danaco-nexus/naprawy", "#/serwer/danaco-nexus/aktualizacje", "#/serwer/danaco-nexus/procesy/7002-8002", "#/serwer/danaco-nexus/uslugi/danaco-zapis-kontrola.service", "#/serwer/danaco-nexus/kontenery/nexus-minio-1", "#/serwer/danaco-nexus/zadania", "#/serwer/danaco-nexus/zadania/danaco-aio-kopia.timer", "#/pomoc", "#/odwiedziny", "#/odwiedziny/wizyty", "#/odwiedziny/google", "#/odwiedziny/wizyty/" + encodeURIComponent("danaco-nexus:1")];
  trasy.push(...TRASY_STRON);
  for (const [schemat, szerokosc] of [["light", 1366], ...(regulyCiemnegoSchematu() ? [["dark", 1366]] : []), ["light", 400]]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, { schemat, szerokosc });
    await strona.goto(plik("zywa.html", "#/"));
    await naZywo(strona);
    const wszystkie = [];
    for (const trasa of trasy) {
      await przejdz(strona, trasa, /\/kosz$/.test(trasa));
      for (const v of await naruszenia(strona)) wszystkie.push(trasa + " " + v);
    }
    const opis = `${schemat === "dark" ? "system ciemny" : "system jasny"}, ${szerokosc} px`;
    wynik(`dostępność (${opis}): ${trasy.length} stron bez naruszeń axe-core`, wszystkie.length === 0, wszystkie.slice(0, 6).join("; "));
    if (szerokosc === 1366) {
      await przejdz(strona, "#/serwer/danaco-nexus/uslugi/danaco-nexus-api.service");
      await strona.locator(".panel-akcji button", { hasText: "Uruchom ponownie" }).click();
      await strona.locator("#okno-akcji #okno-wykonaj").waitFor({ timeout: 10000 });
      const v2 = await naruszenia(strona);
      wynik(`dostępność (${opis}): okno potwierdzenia naprawy bez naruszeń axe-core`, v2.length === 0, v2.join("; "));
      await strona.keyboard.press("Escape");
    }
    wynik(`dostępność (${opis}): brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
}

/* ---------- Kopie zapasowe: restore points, podgląd kopii i przywracanie plików ---------- */

const KORZEN_KOPII = "/danaco-nexus/danaco-projects/danaco-diagnostic/environments/production/data/punkty-kopii/montaz";
const WOLUMIN_KOPII = KORZEN_KOPII + "/md5";
const adresKatalogu = (sciezka) => "#/serwer/danaco-nexus/pliki/" + encodeURIComponent(sciezka);

async function przygotujKopie(przegladarka, opcje) {
  const otwarte = await otworz(przegladarka, opcje);
  const { strona } = otwarte;
  await stub("/_ustaw", { kopie: null, opoznienieMontowania: 0, opoznieniePrzywracania: 0, kopiaBezMiejsca: false });
  await stub("/_kopia-wygasla", {});
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/kopie"));
  await naZywo(strona);
  const okno = strona.locator("#okno-przywracania");
  const wiersz = (nazwa) => strona.locator(".tabela-plikow tbody tr").filter({ has: strona.locator(".tabela-plikow-nazwa span", { hasText: new RegExp("^" + nazwa.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "$") }) });
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const zamontuj = async () => {
    await strona.locator("#widok button", { hasText: "Przeglądaj" }).click();
    await strona.locator(".eksplorator-sciezka").waitFor({ timeout: 10000 });
    await strona.locator(".tabela-plikow").waitFor({ timeout: 10000 });
  };
  const otworzPrzywracanie = async (nazwa) => {
    await wiersz(nazwa).getByRole("button", { name: "Przywróć " + nazwa }).click();
    await okno.locator("h2").waitFor({ timeout: 8000 });
    await okno.getByText("Sprawdzam miejsce przywrócenia", { exact: false }).waitFor({ state: "detached", timeout: 8000 });
  };
  const axe = zrodloAxe();
  const sprawdzAxe = async (opis, selektor) => {
    if (axe === null) return;
    await strona.evaluate(axe);
    const naruszenia = await strona.evaluate(async (sel) => (await window.axe.run(document.querySelector(sel), { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => `${v.id} (${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")})`), selektor);
    wynik("kopie: " + opis + " bez naruszeń dostępności axe-core", naruszenia.length === 0, naruszenia.join("; "));
  };
  return { ...otwarte, okno, wiersz, tekstOkna, zamontuj, otworzPrzywracanie, sprawdzAxe };
}

async function scenariuszKopiiPunktow(przegladarka) {
  const { kontekst, strona, bledy, okno, wiersz, tekstOkna, zamontuj, otworzPrzywracanie, sprawdzAxe } = await przygotujKopie(przegladarka);
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  await strona.locator("#widok button", { hasText: "Przeglądaj" }).waitFor({ timeout: 8000 });
  const lista = await widok();
  wynik("kopie: lista punktów z datą, rodzajem i stanem", /Restore points/.test(lista) && /Pełna/.test(lista) && /Sprawny/.test(lista) && /Kopia z/i.test(lista), lista.slice(0, 600));
  wynik("kopie: uwaga o retencji (dziś 1 punkt, po 14 dniach 14)", /Dziś dostępny jest 1 punkt z \d+ \S+ 2026/.test(lista) && /po 14 dniach będzie ich 14/.test(lista) && /przechowywana 14 dni/.test(lista), lista.slice(0, 700));
  await sprawdzAxe("restore points", "#widok");

  await zamontuj();
  await strona.locator(".eksplorator-pasek").waitFor({ timeout: 8000 });
  const wPunkcie = await widok();
  wynik("kopie: po zamontowaniu eksplorator otwiera wolumin kopii", strona.url().includes(encodeURIComponent(WOLUMIN_KOPII)) && /etc/.test(wPunkcie) && /srv/.test(wPunkcie), strona.url());
  wynik("kopie: kopia jest oznaczona i tylko do odczytu, bez zmieniania", /To kopia z .*tylko do odczytu/.test(wPunkcie) && !/Nowy katalog|Nowy plik|Wyślij pliki|Zmień nazwę|Usuń|Uprawnienia/.test(wPunkcie), wPunkcie.slice(0, 400));
  wynik("kopie: wpisy najwyższego poziomu woluminu da się przywrócić", (await strona.getByRole("button", { name: /^Przywróć / }).count()) === 2);
  await przejdz(strona, adresKatalogu(KORZEN_KOPII));
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  wynik("kopie: na liście woluminów nie ma przycisku Przywróć (całego woluminu nie przywraca się)", (await strona.getByRole("button", { name: /^Przywróć / }).count()) === 0 && /md5/.test(await widok()));
  wynik("kopie: montowanie trafiło do usługi z identyfikatorem punktu", ((await licznik()).montowania || []).length === 1 && (await licznik()).montowania[0].id === "f90b2d6b-9679-4a79-938e-2e8b3bc149fc");

  await przejdz(strona, adresKatalogu(WOLUMIN_KOPII + "/etc"));
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await otworzPrzywracanie("hosts");
  const plan = await tekstOkna();
  wynik("kopie: okno przywracania opisuje co, skąd, dokąd i los obecnej wersji", /Co hosts \(plik/.test(plan) && /Skąd kopia z .*\(pełna\)/.test(plan) && /Dokąd \/etc\/hosts/.test(plan) && /W tym miejscu jest teraz plik/.test(plan)
    && /Obecna wersja trafi do kosza serwera/.test(plan) && /obecna wersja trafi do kosza/.test(plan), plan);
  wynik("kopie: zastąpienie jest wybrane domyślnie, przycisk mówi co zrobi", (await okno.getByRole("radio", { name: /Zastąp ją wersją z kopii/ }).isChecked()) && (await okno.getByRole("button", { name: "Przywróć i zastąp" }).isEnabled()));
  await sprawdzAxe("okno przywracania", "#okno-przywracania");
  await okno.getByRole("radio", { name: /Zachowaj obie/ }).check();
  wynik("kopie: wybór „zachowaj obie” zmienia przycisk i opis", (await okno.getByRole("button", { name: "Przywróć", exact: true }).isEnabled()) && /pod nową nazwą/.test(await tekstOkna()));
  await okno.getByRole("radio", { name: /Zastąp ją wersją z kopii/ }).check();

  await okno.getByRole("button", { name: "Porównaj z obecną wersją" }).click();
  await okno.locator(".przywracanie-kopii-roznica").waitFor({ timeout: 8000 });
  const roznica = await okno.locator(".przywracanie-kopii-roznica").innerText();
  wynik("kopie: porównanie pokazuje linie z kopii i obecne", /-10\.0\.0\.5 stary-host/.test(roznica) && /obecny/.test(roznica) && /1 wiersz z kopii, których nie ma teraz/.test(await tekstOkna()), roznica);
  wynik("kopie: różnice oznaczone też znakami, nie tylko kolorem", (await okno.locator(".przywracanie-kopii-roznica-usunieto").count()) === 1 && /^-/.test(await okno.locator(".przywracanie-kopii-roznica-usunieto").innerText()));
  await sprawdzAxe("porównanie wersji", "#okno-przywracania");
  await okno.getByRole("button", { name: "Wróć do przywracania" }).click();
  await okno.getByRole("button", { name: "Przywróć i zastąp" }).click();
  await okno.getByText("Przywrócono", { exact: false }).first().waitFor({ timeout: 10000 });
  const wynikTekst = await tekstOkna();
  const przywrocenie = (await licznik()).przywracania.at(-1);
  wynik("kopie: przywrócenie wysyła katalog, decyzję o zastąpieniu i pokazuje wynik z koszem",
    przywrocenie.sciezka === WOLUMIN_KOPII + "/etc/hosts" && przywrocenie.katalog === "/etc" && przywrocenie.konflikt === "zamien" && /Przywrócono „hosts” z kopii z .* do \/etc\/hosts/.test(wynikTekst) && /Poprzednia wersja jest w koszu/.test(wynikTekst), wynikTekst + JSON.stringify(przywrocenie));
  await okno.getByRole("link", { name: "Otwórz kosz" }).click();
  await strona.locator(".kosz-tabela").waitFor({ timeout: 8000 });
  wynik("kopie: obecna wersja leży w koszu serwera", (await strona.locator(".kosz-tabela").innerText()).includes("hosts"));

  await przejdz(strona, adresKatalogu(WOLUMIN_KOPII + "/etc"));
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await otworzPrzywracanie("fstab");
  const krytyczny = await tekstOkna();
  wynik("kopie: plik krytyczny ma ostrzeżenie w oknie, a przycisk nie jest zablokowany", /plik krytyczny dla serwera/.test(krytyczny) && !(await okno.getByRole("button", { name: "Przywróć", exact: true }).isDisabled()) && !/Rozumiem i chcę przywrócić/.test(krytyczny), krytyczny);
  await okno.getByRole("button", { name: "Przywróć", exact: true }).click();
  await okno.getByText("Przywrócono", { exact: false }).first().waitFor({ timeout: 10000 });
  wynik("kopie: plik krytyczny jest przywracany po zatwierdzeniu przyciskiem, bez dodatkowego parametru", (await licznik()).przywracania.at(-1).potwierdzam_plik_krytyczny === undefined);
  await okno.getByRole("button", { name: "Zamknij" }).last().click();

  await przejdz(strona, adresKatalogu(WOLUMIN_KOPII + "/etc/caddy"));
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await otworzPrzywracanie("Caddyfile");
  const bezKosza = await tekstOkna();
  wynik("kopie: wpis, który nie trafiłby do kosza, nie może być zastąpiony", /nie trafiłaby do kosza, więc nie zostanie zastąpiona/.test(bezKosza) && (await okno.getByRole("radio", { name: /Zastąp ją wersją z kopii/ }).isDisabled())
    && (await okno.getByRole("radio", { name: /Zachowaj obie/ }).isChecked()), bezKosza);
  await okno.getByRole("button", { name: "Przywróć", exact: true }).click();
  await okno.getByText("Przywrócono", { exact: false }).first().waitFor({ timeout: 10000 });
  const nowa = (await licznik()).przywracania.at(-1);
  wynik("kopie: bez kosza przywrócenie idzie pod nową nazwą, obecny plik zostaje", nowa.konflikt === "nowa-nazwa" && /\(kopia 2026-10-09 20-00\)\.?/.test(await tekstOkna()) && !/Poprzednia wersja jest w koszu/.test(await tekstOkna()), await tekstOkna());
  await okno.getByRole("button", { name: "Zamknij" }).last().click();

  await przejdz(strona, adresKatalogu(WOLUMIN_KOPII + "/srv/dane"));
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await otworzPrzywracanie("zgubiony.txt");
  wynik("kopie: wpis, którego nie ma na serwerze, zostanie utworzony", /W tym miejscu nic teraz nie ma/.test(await tekstOkna()) && (await okno.getByRole("button", { name: "Przywróć", exact: true }).isEnabled()));
  const pole = okno.getByRole("textbox", { name: "Katalog docelowy" });
  await pole.fill("/nie/ma/takiego");
  await pole.press("Enter");
  await okno.getByText("Nie ma katalogu", { exact: false }).waitFor({ timeout: 8000 });
  wynik("kopie: nieistniejący katalog docelowy blokuje przywrócenie", await okno.getByRole("button", { name: "Przywróć", exact: true }).isDisabled());
  await pole.fill("/srv/dane/projekt");
  await pole.press("Enter");
  await okno.getByText("W tym miejscu nic teraz nie ma", { exact: false }).waitFor({ timeout: 8000 });
  await okno.getByRole("button", { name: "Przywróć", exact: true }).click();
  await okno.getByText("Przywrócono", { exact: false }).first().waitFor({ timeout: 10000 });
  wynik("kopie: przywrócenie do innego katalogu", (await licznik()).przywracania.at(-1).katalog === "/srv/dane/projekt" && /do \/srv\/dane\/projekt\/zgubiony\.txt/.test(await tekstOkna()), await tekstOkna());
  await okno.getByRole("button", { name: "Zamknij" }).last().click();

  await otworzPrzywracanie("program.sh");
  wynik("kopie: uwaga o bitach SUID i SGID w oknie przywracania", /Bity SUID i SGID tego pliku nie zostaną przywrócone/.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Anuluj" }).click();
  wynik("kopie: anulowanie zamyka okno bez przywracania", !(await okno.evaluate((o) => o.open)) && (await licznik()).przywracania.length === 4);

  await wiersz("notatki.txt").getByRole("button", { name: "Właściwości" }).click();
  const wl = strona.locator("#okno-wlasciwosci");
  await wl.getByRole("tab", { name: "Operacje" }).click();
  await wl.getByText("Przywróć z kopii", { exact: true }).waitFor({ timeout: 8000 });
  const operacje = (await wl.innerText()).replace(/\s+/g, " ");
  wynik("kopie: Właściwości kopii: tylko pobranie i przywrócenie, bez zmiany nazwy, usuwania i przenoszenia", !/Zmień nazwę|Usuń do kosza|Przenieś lub kopiuj|Spakuj do ZIP/i.test(operacje) && /Pobierz/i.test(operacje), operacje);
  await wl.getByRole("button", { name: "Przywróć…" }).click();
  await okno.getByRole("button", { name: "Porównaj z obecną wersją" }).waitFor({ timeout: 8000 });
  wynik("kopie: Właściwości przekazują do tego samego okna przywracania", !(await wl.evaluate((o) => o.open)) && /Co notatki\.txt/.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Porównaj z obecną wersją" }).click();
  await okno.locator(".przywracanie-kopii-roznica").waitFor({ timeout: 8000 });
  wynik("kopie: porównanie notatek", /-stara linia/.test(await okno.locator(".przywracanie-kopii-roznica").innerText()));
  await okno.getByRole("button", { name: "Zamknij" }).last().click();

  await wiersz("notatki.txt").getByRole("link", { name: "Podgląd notatki.txt" }).click();
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  const edycja = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("kopie: podgląd pliku z kopii bez zapisu, z przyciskami Przywróć i Porównaj", (await strona.locator("button", { hasText: /^Zapisz$/ }).count()) === 0 && /To kopia z .*tylko do odczytu/.test(edycja)
    && (await strona.getByRole("button", { name: "Przywróć", exact: true }).count()) === 1 && (await strona.getByRole("button", { name: "Porównaj z obecną" }).count()) === 1 && (await trescEdytora(strona)) === "n\nstara linia\n", edycja.slice(0, 300));
  await strona.getByRole("button", { name: "Porównaj z obecną" }).click();
  await okno.locator(".przywracanie-kopii-roznica").waitFor({ timeout: 8000 });
  wynik("kopie: porównanie z widoku pliku otwiera się od razu", /-stara linia/.test(await okno.locator(".przywracanie-kopii-roznica").innerText()) && (await okno.getByRole("button", { name: "Wróć do przywracania" }).count()) === 1);
  await okno.getByRole("button", { name: "Zamknij" }).last().click();

  await przejdz(strona, adresKatalogu(WOLUMIN_KOPII + "/etc"));
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await wiersz("obraz.bin").getByRole("button", { name: "Przywróć obraz.bin" }).click();
  await okno.getByText("Sprawdzam miejsce", { exact: false }).waitFor({ state: "detached", timeout: 8000 });
  await okno.getByRole("button", { name: "Porównaj z obecną wersją" }).click();
  await okno.getByText("To nie jest plik tekstowy", { exact: false }).waitFor({ timeout: 8000 });
  wynik("kopie: porównanie pliku binarnego kończy się czytelnym komunikatem", true);
  await okno.getByRole("button", { name: "Zamknij" }).last().click();

  await strona.locator("#widok button", { hasText: "Odmontuj kopię" }).click();
  await strona.locator("#widok").getByText("Odmontowano kopię", { exact: false }).waitFor({ timeout: 8000 });
  const poOdmontowaniu = await widok();
  wynik("kopie: odmontowanie wraca do punktów, zostawia komunikat i pozwala montować znowu", /Restore points/.test(poOdmontowaniu) && (await strona.locator("#widok button", { hasText: "Przeglądaj" }).isEnabled()) && (await licznik()).odmontowania === 1, poOdmontowaniu.slice(0, 300));
  wynik("kopie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKopiiBledowIWygasniecia(przegladarka) {
  const { kontekst, strona, bledy } = await przygotujKopie(przegladarka);
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  await strona.locator("#widok button", { hasText: "Przeglądaj" }).waitFor({ timeout: 8000 });
  await stub("/_ustaw", { kopie: "fuse", opoznienieMontowania: 700 });
  await strona.locator("#widok button", { hasText: "Przeglądaj" }).click();
  await strona.getByText("Montuję kopię", { exact: false }).waitFor({ timeout: 4000 });
  wynik("kopie: w trakcie montowania widać postęp i wyłączone przyciski", await strona.locator("#widok button", { hasText: "Montuję…" }).isDisabled());
  await strona.locator("#widok .pole-blad").waitFor({ timeout: 8000 });
  const blad = await widok();
  wynik("kopie: niezgodna biblioteka FUSE ma zrozumiały komunikat i nie otwiera eksploratora", /serwer ma bibliotekę FUSE w wersji 3\.18, a agent oczekuje 3\.16/.test(blad) && !strona.url().includes("/pliki/") && !/Mount\.FuseLoopMount|veeamconfig/.test(blad), blad.slice(0, 500));
  wynik("kopie: po błędzie przycisk Przeglądaj znów działa", await strona.locator("#widok button", { hasText: "Przeglądaj" }).isEnabled());

  await stub("/_ustaw", { kopie: null, opoznienieMontowania: 0 });
  const stanZDrugimPunktem = stanBazowy();
  stanZDrugimPunktem.serwery[SERWER].kopie.punkty.unshift({ id: "a1b2c3d4-9679-4a79-938e-2e8b3bc149fc", kopia: "b4fa9aed-5ae7-4157-963d-43d8603ce3c8", zadanie: "vspc-danaco-nexus-14d_retention", utworzono: new Date(Date.now() - 3600000).toISOString().replace(/\.\d+Z$/, "Z"), rodzaj: "increment", uszkodzony: false });
  stanZDrugimPunktem.serwery[SERWER].kopie.punkty.push({ id: "dead0000-9679-4a79-938e-2e8b3bc149fc", kopia: "b4fa9aed-5ae7-4157-963d-43d8603ce3c8", zadanie: "vspc-danaco-nexus-14d_retention", utworzono: new Date(Date.now() - 86400000 * 3).toISOString().replace(/\.\d+Z$/, "Z"), rodzaj: "full", uszkodzony: true });
  await stub("/_stan", stanZDrugimPunktem);
  await strona.reload();
  await naZywo(strona);
  await strona.locator("#widok button", { hasText: "Przeglądaj" }).first().waitFor({ timeout: 8000 });
  const kilka = await widok();
  wynik("kopie: kilka punktów, przyrostowy i uszkodzony", /Przyrostowa/.test(kilka) && /Uszkodzony/.test(kilka) && /Dziś dostępne są 3 punkty z zakresu od/.test(kilka), kilka.slice(0, 600));
  wynik("kopie: uszkodzonego punktu nie da się zamontować", await strona.locator("tr", { hasText: "Uszkodzony" }).getByRole("button", { name: "Przeglądaj" }).isDisabled());
  await strona.locator("tr", { hasText: "Przyrostowa" }).getByRole("button", { name: "Przeglądaj" }).click();
  await strona.locator(".eksplorator-sciezka").waitFor({ timeout: 8000 });
  await przejdz(strona, "#/serwer/danaco-nexus/kopie");
  await strona.locator("#widok .przywracanie-kopii-panel-zamontowanej-kopii").waitFor({ timeout: 8000 });
  const panel = await widok();
  wynik("kopie: panel zamontowanej kopii mówi o odmontowaniu po bezczynności", /Zamontowana jest kopia z .*przyrostowa.*tylko do odczytu\. Odmontuje się sama po 15 minutach bez czynności/.test(panel), panel.slice(0, 500));
  wynik("kopie: przy zamontowanej kopii inne punkty są wyłączone (jeden punkt na serwer)", (await strona.locator("tr", { hasText: "Pełna" }).first().getByRole("button", { name: "Przeglądaj" }).isDisabled()) && (await strona.locator("tr", { hasText: "Przyrostowa" }).getByRole("link", { name: "Otwórz" }).count()) === 1);

  await strona.locator("#widok").getByRole("link", { name: "Otwórz w eksploratorze" }).click();
  await strona.locator(".eksplorator-sciezka").waitFor({ timeout: 8000 });
  await stub("/_kopia-wygasla", {});
  await strona.locator('#widok [data-akcja="refresh"]').first().click();
  await strona.locator("#widok").getByText("nie jest już zamontowany", { exact: false }).waitFor({ timeout: 8000 });
  wynik("kopie: po samoczynnym odmontowaniu przeglądanie mówi, że kopia nie jest już zamontowana", true);
  wynik("kopie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKopiiBezMiejscaIBezPolaczenia(przegladarka) {
  const { kontekst, strona, bledy, okno, wiersz, tekstOkna, zamontuj, otworzPrzywracanie } = await przygotujKopie(przegladarka);
  await stub("/_ustaw", { kopiaBezMiejsca: true });
  await zamontuj();
  await przejdz(strona, adresKatalogu(WOLUMIN_KOPII + "/srv/dane"));
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await wiersz("notatki.txt").getByRole("button", { name: "Przywróć notatki.txt" }).click();
  await okno.getByText("Nie da się ustalić dawnego miejsca", { exact: false }).waitFor({ timeout: 8000 });
  wynik("kopie: bez ustalonego dawnego miejsca okno prosi o katalog i blokuje przywrócenie", await okno.getByRole("button", { name: "Przywróć", exact: true }).isDisabled() && (await okno.getByRole("button", { name: "Porównaj z obecną wersją" }).isDisabled()));
  const pole = okno.getByRole("textbox", { name: "Katalog docelowy" });
  await pole.fill("/srv/dane");
  await pole.press("Enter");
  await okno.getByText("W tym miejscu jest teraz plik", { exact: false }).waitFor({ timeout: 8000 });
  await okno.getByRole("button", { name: "Przywróć i zastąp" }).click();
  await okno.getByText("Przywrócono", { exact: false }).first().waitFor({ timeout: 10000 });
  wynik("kopie: katalog wpisany ręcznie jest używany", (await licznik()).przywracania.at(-1).katalog === "/srv/dane");
  await okno.getByRole("button", { name: "Zamknij" }).last().click();
  wynik("kopie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();

  const offline = await otworz(przegladarka);
  await offline.strona.goto(plik("offline.html", "#/serwer/danaco-nexus/kopie"));
  await offline.strona.waitForFunction(() => /Bez połączenia/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  const tekst = (await offline.strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("kopie: bez połączenia z usługą lista punktów jest widoczna, a przeglądanie wyłączone", /Restore points/.test(tekst) && /Dziś dostępny jest 1 punkt/.test(tekst) && (await offline.strona.locator("#widok button", { hasText: "Przeglądaj" }).count()) === 0
    && /dostępne, gdy strona ma połączenie z usługą diagnostyki/.test(tekst), tekst.slice(0, 500));
  wynik("kopie (bez połączenia): brak błędów skryptu", offline.bledy.length === 0, JSON.stringify(offline.bledy));
  await offline.kontekst.close();
}

async function scenariuszKopiiWTelefonie(przegladarka) {
  const bezPrzewijaniaStrony = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
  for (const szerokosc of [400, 1366]) {
    const { kontekst, strona, bledy, okno, zamontuj, otworzPrzywracanie, sprawdzAxe } = await przygotujKopie(przegladarka, { szerokosc, dotyk: szerokosc < 800 });
    const opis = szerokosc + " px";
    wynik(`kopie (${opis}): strona punktów nie przewija się w poziomie`, await bezPrzewijaniaStrony(strona));
    wynik(`kopie (${opis}): tabela punktów mieści się w swojej ramce`, await strona.locator('[data-klucz="punkty-kopii-tabela"]').evaluate((r) => r.scrollWidth <= r.clientWidth + 1));
    await sprawdzAxe(`blok punktów (${opis})`, '[data-klucz="blok|punkty-kopii"]');
    await zamontuj();
    await przejdz(strona, adresKatalogu(WOLUMIN_KOPII + "/etc"));
    await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
    wynik(`kopie (${opis}): podgląd kopii nie przewija strony w poziomie`, await bezPrzewijaniaStrony(strona));
    const przycisk = strona.getByRole("button", { name: "Przywróć hosts" });
    await przycisk.scrollIntoViewIfNeeded();
    const pole = await przycisk.boundingBox();
    wynik(`kopie (${opis}): przycisk Przywróć jest w obszarze ekranu i ma dość miejsca na dotyk`, pole !== null && pole.x >= 0 && pole.x + pole.width <= szerokosc + 1 && pole.height >= 16, JSON.stringify(pole));
    await sprawdzAxe(`informacja o kopii (${opis})`, '#widok [data-klucz="kopia|odmontuj"]');
    await otworzPrzywracanie("hosts");
    const miary = await okno.evaluate((o) => { const t = o.querySelector(".okno-tresc"); const f = o.querySelector(".okno-stopka"); return { okno: o.scrollWidth <= o.clientWidth, tresc: !t || t.scrollWidth <= t.clientWidth, stopka: !f || f.scrollWidth <= f.clientWidth, szerokosc: o.getBoundingClientRect().width }; });
    wynik(`kopie (${opis}): okno przywracania mieści się w ekranie`, miary.okno && miary.tresc && miary.stopka && miary.szerokosc <= szerokosc, JSON.stringify(miary));
    await sprawdzAxe(`okno przywracania (${opis})`, "#okno-przywracania");
    await okno.getByRole("button", { name: "Porównaj z obecną wersją" }).click();
    await okno.locator(".przywracanie-kopii-roznica").waitFor({ timeout: 8000 });
    wynik(`kopie (${opis}): porównanie nie rozpycha okna`, await okno.evaluate((o) => o.scrollWidth <= o.clientWidth));
    await sprawdzAxe(`porównanie wersji (${opis})`, "#okno-przywracania");
    await okno.getByRole("button", { name: "Zamknij" }).last().click();
    wynik(`kopie (${opis}): brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
}

/* ---------- Zarządzanie serwerem: konta, zapora, dzienniki, kontenery, witryny, dyski ---------- */

const bezOpisuWWidoku = (strona) => strona.locator("#widok").evaluate((w) => [...w.querySelectorAll("button, select, input")]
  .filter((b) => !b.closest("[data-opis],[data-opis-ref]") && !b.closest("label")).map((b) => (b.textContent.trim() || b.getAttribute("aria-label") || b.id)));

async function scenariuszKont(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", zarzadzanie: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/konta"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const wiersz = (nazwa) => strona.locator("#tabela-konta tbody tr").filter({ has: strona.locator(".tabela-nazwa-wiersza", { hasText: new RegExp("^" + nazwa + "$") }) });
  await strona.waitForFunction(() => /anna-kowalska/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const t = await widok();
  wynik("konta: lista z kontami, grupami i liczbą kluczy", /root/.test(t) && /anna-kowalska/.test(t) && /UID 1005/.test(t) && /docker/.test(t) && /druzyna/.test(t), t.slice(0, 300));
  wynik("konta: konta właściciela i usług mają te same przyciski co inne, bez etykiety „Chronione”",
    !(await wiersz("root").innerText()).includes("Chronione") && !(await wiersz("danaco-nexus-2-languagetool").innerText()).includes("Chronione")
    && (await wiersz("admin").locator('button:text-is("Zablokuj"), button[data-tekst="Zablokuj"]').count()) === 1 && (await wiersz("admin").locator('button:text-is("Usuń konto"), button[data-tekst="Usuń konto"]').count()) === 1 && (await wiersz("root").locator('button:text-is("Ustaw hasło"), button[data-tekst="Ustaw hasło"]').count()) === 1);
  wynik("konta: konto zablokowane ma plakietkę i przycisk odblokowania", (await wiersz("jan").innerText()).includes("Zablokowane") && (await wiersz("jan").locator('button:text-is("Odblokuj"), button[data-tekst="Odblokuj"]').count()) === 1);
  wynik("konta: grupy o szerokich uprawnieniach są wyróżnione", (await wiersz("admin").locator(".konta-grupa.konta-grupa-wrazliwa").count()) === 2);
  wynik("konta: kolumna kluczy kieruje do obszaru Dostęp", (await wiersz("admin").locator('a[href$="/dostep"]').count()) === 1 && (await wiersz("anna-kowalska").locator('a[href$="/dostep"]').count()) === 0);

  await wiersz("anna-kowalska").locator('button:text-is("Zablokuj"), button[data-tekst="Zablokuj"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("konta: blokada ma okno z pytaniem o konto", /Zablokować konto anna-kowalska/.test(await tekstOkna()) || /Wykonać akcję zablokuj-konto/.test(await tekstOkna()), await tekstOkna());
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("konta: do usługi poszedł cel z nazwą konta", przygotowanie.akcja === "zablokuj-konto" && przygotowanie.cel.konto === "anna-kowalska" && przygotowanie.serwer === "danaco-nexus", JSON.stringify(przygotowanie));
  const odczyty = (await licznik()).odczytyZarzadzania;
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("konta: po wykonaniu okno pokazuje wynik, a strona pobiera listę od nowa", /Akcja została wykonana/.test(await tekstOkna()));
  await strona.keyboard.press("Escape");
  await czekajNaLicznik((l) => l.odczytyZarzadzania > odczyty);
  wynik("konta: lista kont jest odświeżana po akcji", (await licznik()).odczytyZarzadzania > odczyty, String((await licznik()).odczytyZarzadzania) + " > " + odczyty);

  const wybierz = async (etykieta, wartosc) => strona.getByLabel(etykieta, { exact: true }).selectOption(wartosc);
  await wybierz("Konto", "anna-kowalska");
  await wybierz("Grupa", "docker");
  const dodaj = strona.locator('button:text-is("Dodaj do grupy"), button[data-tekst="Dodaj do grupy"]');
  const usun = strona.locator('button:text-is("Usuń z grupy"), button[data-tekst="Usuń z grupy"]');
  wynik("konta: konto już należące do grupy nie ma aktywnego „Dodaj do grupy”", (await dodaj.getAttribute("aria-disabled")) === "true" && (await usun.getAttribute("aria-disabled")) === null);
  await dodaj.click({ force: true });
  wynik("konta: kliknięcie wyłączonego przycisku podaje powód", /już należy do tej grupy/.test(await strona.locator("#powiadomienia").innerText()));
  await wybierz("Konto", "jan");
  await wybierz("Grupa", "sudo");
  wynik("konta: grupa z wpisem w sudoers nie jest zablokowana, a lista wyróżnia jej szerokie uprawnienia",
    (await dodaj.getAttribute("aria-disabled")) === null && /sudo \(szerokie uprawnienia\)/.test(await strona.getByLabel("Grupa", { exact: true }).innerText()));
  await wybierz("Grupa", "docker");
  const wykonaniaPrzed = (await licznik()).wykonaj;
  await dodaj.click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("konta: grupa o szerokich uprawnieniach otwiera zwykłe okno, bez pola do wpisywania nazwy konta", (await okno.locator("input").count()) === 0 && !/wpisz/i.test(await tekstOkna()) && /Ryzyko/.test(await tekstOkna()));
  wynik("konta: samo otwarcie okna grupy nie wysyła żądania", (await licznik()).wykonaj === wykonaniaPrzed);
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("konta: dodanie do grupy przeszło po zatwierdzeniu przyciskiem", (await licznik()).ostatniePrzygotowanie.cel.grupa === "docker" && (await licznik()).wykonaj === wykonaniaPrzed + 1);
  await strona.keyboard.press("Escape");

  const czyscPowiadomienia = () => strona.evaluate(() => document.querySelector("#powiadomienia").replaceChildren());
  const nazwa = strona.getByLabel("Nazwa konta", { exact: true });
  const zaloz = strona.locator('button:text-is("Załóż konto"), button[data-tekst="Załóż konto"]');
  wynik("konta: pusta nazwa blokuje zakładanie konta", (await zaloz.getAttribute("aria-disabled")) === "true");
  await nazwa.fill("Danaco-x");
  await czyscPowiadomienia();
  await zaloz.click({ force: true });
  wynik("konta: zła nazwa daje powód", /Nazwa konta jest niepoprawna/.test(await strona.locator("#powiadomienia").innerText()));
  await nazwa.fill("nexus-test");
  await czyscPowiadomienia();
  await zaloz.click({ force: true });
  wynik("konta: nazwa zarezerwowana dla usług jest odrzucona", /zarezerwowane dla kont usług/.test(await strona.locator("#powiadomienia").innerText()));
  await nazwa.fill("jan");
  await czyscPowiadomienia();
  await zaloz.click({ force: true });
  wynik("konta: istniejąca nazwa jest odrzucona", /już istnieje/.test(await strona.locator("#powiadomienia").innerText()));
  await nazwa.fill("nowy-uzytkownik");
  await strona.getByLabel("Powłoka", { exact: true }).selectOption("/usr/sbin/nologin");
  wynik("konta: poprawna nazwa odblokowuje przycisk", (await zaloz.getAttribute("aria-disabled")) === null);
  await zaloz.click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const nowe = (await licznik()).ostatniePrzygotowanie;
  wynik("konta: założenie konta niesie nazwę i powłokę", nowe.akcja === "utworz-konto" && nowe.cel.konto === "nowy-uzytkownik" && nowe.cel.powloka === "/usr/sbin/nologin", JSON.stringify(nowe));
  await okno.getByRole("button", { name: "Anuluj" }).click();

  const bezOpisu = await bezOpisuWWidoku(strona);
  wynik("konta: każdy przycisk i pole ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));
  await przejdz(strona, "#/serwer/danaco-nexus");
  const kafelek = (await (await kafelekObszaru(strona, "konta")).innerText()).replace(/\s+/g, " ");
  wynik("konta: kafelek serwera pokazuje liczbę kont", /Konta/.test(kafelek) && /5 kont/.test(kafelek), kafelek);

  await stub("/_scenariusz", { zarzadzanie: "blad" });
  await strona.reload();
  await naZywo(strona);
  await przejdz(strona, "#/serwer/danaco-nexus/dostep");
  await przejdz(strona, "#/serwer/danaco-server/konta");
  await strona.waitForFunction(() => /Brak połączenia SSH z serwerem danaco-server/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("konta: błąd pobrania pokazany po polsku z przyciskiem ponowienia", (await strona.locator('#widok button:text-is("Spróbuj ponownie"), #widok button[data-tekst="Spróbuj ponownie"]').count()) === 1 && !/serwer-niedostepny/.test(await widok()));
  wynik("konta: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszZapory(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", zarzadzanie: "ok", zapora: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/zapora"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const wiersz = (cel) => strona.locator("#tabela-zapora tbody tr").filter({ has: strona.locator(".tabela-nazwa-wiersza", { hasText: new RegExp("^" + cel + "$") }) });
  const naLaczu = (cel) => cel.replace(" on ", " na łączu ");
  const czyscPowiadomienia = () => strona.evaluate(() => document.querySelector("#powiadomienia").replaceChildren());
  await strona.waitForFunction(() => /80\/tcp/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const t = await widok();
  wynik("zapora: lista reguł z działaniem, źródłem i komentarzem", /80\/tcp/.test(t) && /Przepuszcza/.test(t) && /Caddy HTTP/.test(t) && /Każdy adres/.test(t) && /198\.51\.100\.0\/24/.test(t), t.slice(0, 300));
  wynik("zapora: stan zapory i domyślna polityka w statystykach", /Włączona\s+zapora/i.test(t) && /Blokuje\s+ruch przychodzący/i.test(t) && /6\s+reguły/i.test(t), t.slice(0, 260));
  for (const cel of ["22/tcp", "51820/udp", "9180/tcp on danaco-vrack"]) {
    wynik("zapora: reguła " + naLaczu(cel) + " ma przycisk usuwania i nie jest oznaczona jako chroniona", !(await wiersz(naLaczu(cel)).innerText()).includes("Chroniona") && (await wiersz(naLaczu(cel)).locator('button:text-is("Usuń regułę"), button[data-tekst="Usuń regułę"]').count()) === 1);
  }
  wynik("zapora: opisy reguł są po polsku („na łączu”), bez angielskiego „on”", /na łączu danaco-vrack/.test(t) && !/ on danaco-vrack/.test(t));
  wynik("zapora: każda reguła ma przycisk usunięcia albo zdjęcia blokady", (await strona.locator('#tabela-zapora button:text-is("Usuń regułę"), #tabela-zapora button[data-tekst="Usuń regułę"], #tabela-zapora button:text-is("Zdejmij blokadę"), button[data-tekst="Zdejmij blokadę"]').count()) === (await strona.locator("#tabela-zapora tbody tr").count()));

  await wiersz("80/tcp").locator('button:text-is("Usuń regułę"), button[data-tekst="Usuń regułę"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const usuwanie = (await licznik()).ostatniePrzygotowanie;
  wynik("zapora: usunięcie niesie numery wierszy i opis reguły", usuwanie.akcja === "usun-regule-zapory" && JSON.stringify(usuwanie.cel.numery) === "[2,9]" && /^80\/tcp \| ALLOW IN/.test(usuwanie.cel.regula), JSON.stringify(usuwanie));
  wynik("zapora: usunięcie to zwykłe okno potwierdzenia, bez słów do wpisania", (await okno.locator("input").count()) === 0 && !/wpisz/i.test(await tekstOkna()));
  wynik("zapora: samo otwarcie okna nie wysyła żądania", (await licznik()).wykonaj === 0);
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("zapora: usunięcie kończy się komunikatem sukcesu", /Gotowe/.test(await tekstOkna()) && (await licznik()).wykonaj === 1);
  await strona.keyboard.press("Escape");

  const port = strona.getByLabel("Port", { exact: true });
  const dodaj = strona.locator('button:text-is("Dodaj regułę"), button[data-tekst="Dodaj regułę"]');
  const sprobuj = async (powod) => {
    await czyscPowiadomienia();
    await dodaj.dispatchEvent("click");
    const tekst = await strona.locator("#powiadomienia").innerText();
    return powod.test(tekst);
  };
  wynik("zapora: pusty port blokuje dodanie", (await dodaj.getAttribute("aria-disabled")) === "true" && await sprobuj(/Wpisz numer portu/));
  await port.fill("99999");
  wynik("zapora: port poza zakresem jest odrzucony", await sprobuj(/od 1 do 65535/));
  await port.fill("8000:8010");
  await strona.getByLabel("Protokół", { exact: true }).selectOption("dowolny");
  wynik("zapora: zakres portów wymaga protokołu", await sprobuj(/wymaga wskazania protokołu/));
  await strona.getByLabel("Protokół", { exact: true }).selectOption("tcp");
  await strona.getByLabel("Komentarz", { exact: true }).fill("biuro O'Brien");
  wynik("zapora: komentarz z apostrofem jest odrzucony", await sprobuj(/apostrofu/));
  await port.fill("8080");
  await strona.getByLabel("Źródło (puste: każdy adres)", { exact: true }).fill("198.51.100.0/24");
  await strona.getByLabel("Interfejs (puste: każdy)", { exact: true }).fill("eth0");
  await strona.getByLabel("Komentarz", { exact: true }).fill("biuro");
  wynik("zapora: poprawne pola odblokowują przycisk", (await dodaj.getAttribute("aria-disabled")) === null);
  await dodaj.click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const nowa = (await licznik()).ostatniePrzygotowanie;
  wynik("zapora: dodanie niesie port, protokół, źródło, interfejs i komentarz",
    nowa.akcja === "dodaj-regule-zapory" && JSON.stringify(nowa.cel) === JSON.stringify({ port: 8080, protokol: "tcp", zrodlo: "198.51.100.0/24", interfejs: "eth0", komentarz: "biuro" }), JSON.stringify(nowa));
  wynik("zapora: dodanie nie wymaga wpisywania numeru portu w oknie", (await okno.locator("input").count()) === 0 && !/wpisz/i.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Anuluj" }).click();

  const bezOpisu = await bezOpisuWWidoku(strona);
  wynik("zapora: każdy przycisk i pole ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));
  await przejdz(strona, "#/serwer/danaco-nexus");
  wynik("zapora: kafelek serwera pokazuje liczbę reguł", /Zapora włączona, 6 reguł/.test((await (await kafelekObszaru(strona, "zapora")).innerText()).replace(/\s+/g, " ")));

  await stub("/_scenariusz", { zapora: "wylaczona" });
  await strona.reload();
  await naZywo(strona);
  await przejdz(strona, "#/serwer/danaco-nexus/zapora");
  await strona.waitForFunction(() => /Zapora jest wyłączona/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  await strona.getByLabel("Port", { exact: true }).fill("8080");
  wynik("zapora: wyłączona zapora blokuje dodawanie reguł", (await strona.locator('button:text-is("Dodaj regułę"), button[data-tekst="Dodaj regułę"]').getAttribute("aria-disabled")) === "true" && /Wyłączona/.test(await widok()));
  wynik("zapora: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszDziennikow(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", zarzadzanie: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/dzienniki"));
  await naZywo(strona);
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const czyscPowiadomienia = () => strona.evaluate(() => document.querySelector("#powiadomienia").replaceChildren());
  const wiersze = () => strona.locator("#tabela-dziennik tbody tr:not(.tabela-wiersz-pusty)").count();
  await strona.waitForFunction(() => /wpis próbny numer 1/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dzienniki: po wejściu pierwsza strona wpisów z ostatniej godziny", (await wiersze()) === 100 && /Strona 1/.test(await widok()));
  const pierwsze = (await licznik()).ostatniOdczytZarzadzania;
  wynik("dzienniki: żądanie niesie domyślne filtry", pierwsze.odczyt === "dziennik" && pierwsze.parametry.przedzial === "1h" && pierwsze.parametry.poziom === 7 && pierwsze.parametry.strona === 1, JSON.stringify(pierwsze));
  wynik("dzienniki: kod HTML we wpisie jest tekstem, nie elementem", (await strona.locator("#tabela-dziennik img").count()) === 0 && /<img src=x onerror=window.__xss=1>/.test(await widok()) && (await strona.evaluate(() => window.__xss)) === undefined);
  wynik("dzienniki: plakietki poziomów i maskowana treść", (await strona.locator("#tabela-dziennik .plakietka-krytyczne").count()) > 0 && /password=•••/.test(await widok()));

  await strona.locator('button:text-is("Starsze"), button[data-tekst="Starsze"]').click();
  await strona.waitForFunction(() => /Strona 2/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const druga = (await licznik()).ostatniOdczytZarzadzania;
  wynik("dzienniki: druga strona powtarza kotwicę czasu pierwszej", druga.parametry.strona === 2 && typeof druga.parametry.kotwica === "string", JSON.stringify(druga));
  wynik("dzienniki: na drugiej stronie są wpisy i wolno wrócić", (await wiersze()) === 100 && (await strona.locator('button:text-is("Nowsze"), button[data-tekst="Nowsze"]').getAttribute("aria-disabled")) === null);
  await strona.locator('button:text-is("Starsze"), button[data-tekst="Starsze"]').click();
  await strona.waitForFunction(() => /Strona 3/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dzienniki: ostatnia strona nie ma „Starsze”", (await wiersze()) === 30 && (await strona.locator('button:text-is("Starsze"), button[data-tekst="Starsze"]').getAttribute("aria-disabled")) === "true");

  await strona.getByLabel("Jednostka (puste: cały system)", { exact: true }).fill("ssh.service");
  await strona.getByLabel("Poziom", { exact: true }).selectOption("3");
  await strona.getByLabel("Szukany tekst", { exact: true }).fill("próbny");
  await strona.locator('button:text-is("Pokaż dziennik"), button[data-tekst="Pokaż dziennik"]').click();
  await strona.waitForFunction(() => /Strona 1/.test(document.querySelector("#widok").textContent) && !/wpis próbny numer 1\b/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const filtr = (await licznik()).ostatniOdczytZarzadzania.parametry;
  wynik("dzienniki: filtry jednostki, poziomu i tekstu idą do usługi", filtr.jednostka === "ssh.service" && filtr.poziom === 3 && filtr.szukaj === "próbny" && filtr.strona === 1, JSON.stringify(filtr));
  wynik("dzienniki: wyniki spełniają filtr", (await strona.locator("#tabela-dziennik tbody tr:not(.tabela-wiersz-pusty) td.tabela-komorka-glowna").count()) > 0 && (await strona.locator("#tabela-dziennik tbody tr:not(.tabela-wiersz-pusty) .plakietka:not(.plakietka-krytyczne)").count()) === 0);

  await strona.getByLabel("Przedział czasu", { exact: true }).selectOption("dowolny");
  await czyscPowiadomienia();
  await strona.locator('button:text-is("Pokaż dziennik"), button[data-tekst="Pokaż dziennik"]').click();
  wynik("dzienniki: przedział dowolny bez początku jest odrzucony", /Podaj początek przedziału/.test(await strona.locator("#powiadomienia").innerText()));
  await strona.getByLabel("Od", { exact: true }).fill("2026-10-07T12:00");
  await strona.getByLabel("Do (puste: teraz)", { exact: true }).fill("2026-10-07T10:00");
  await czyscPowiadomienia();
  await strona.locator('button:text-is("Pokaż dziennik"), button[data-tekst="Pokaż dziennik"]').click();
  wynik("dzienniki: odwrócony przedział jest odrzucony", /wcześniejszy niż koniec/.test(await strona.locator("#powiadomienia").innerText()));
  await strona.getByLabel("Do (puste: teraz)", { exact: true }).fill("2026-10-07T13:00");
  await strona.locator('button:text-is("Pokaż dziennik"), button[data-tekst="Pokaż dziennik"]').click();
  await strona.waitForFunction(() => true);
  await strona.waitForTimeout(500);
  const zakres = (await licznik()).ostatniOdczytZarzadzania.parametry;
  wynik("dzienniki: przedział dowolny niesie daty w UTC", zakres.przedzial === "dowolny" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00Z$/.test(zakres.od) && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00Z$/.test(zakres.do), JSON.stringify(zakres));

  await strona.getByLabel("Szukany tekst", { exact: true }).fill("tego nie ma");
  await strona.locator('button:text-is("Pokaż dziennik"), button[data-tekst="Pokaż dziennik"]').click();
  await strona.waitForFunction(() => /Brak wpisów w tym przedziale/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dzienniki: pusty wynik ma komunikat", /Brak wpisów w tym przedziale/.test(await widok()));
  const bezOpisu = await bezOpisuWWidoku(strona);
  wynik("dzienniki: każdy przycisk i pole ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));

  await stub("/_scenariusz", { zarzadzanie: "blad" });
  await przejdz(strona, "#/serwer/danaco-server/dzienniki");
  await strona.waitForFunction(() => /Brak połączenia SSH z serwerem danaco-server/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dzienniki: błąd pobrania ma komunikat po polsku i przycisk ponowienia", (await strona.locator('#widok button:text-is("Spróbuj ponownie"), #widok button[data-tekst="Spróbuj ponownie"]').count()) === 1);
  await stub("/_scenariusz", { zarzadzanie: "ok" });
  await strona.locator('#widok button:text-is("Spróbuj ponownie"), #widok button[data-tekst="Spróbuj ponownie"]').click();
  await strona.waitForFunction(() => /wpis próbny numer/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dzienniki: ponowienie po błędzie pobiera wpisy", (await wiersze()) > 0);
  wynik("dzienniki: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKontenerow(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", zarzadzanie: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/kontenery"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const wiersz = (nazwa) => strona.locator("#tabela-kontenery tbody tr").filter({ has: strona.locator(".tabela-nazwa-wiersza", { hasText: new RegExp("^" + nazwa + "$") }) });
  await strona.waitForFunction(() => /nexus-minio-1/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("kontenery: działający kontener ma „Uruchom ponownie” i „Zatrzymaj”", (await wiersz("nexus-minio-1").locator('button:text-is("Uruchom ponownie"), button[data-tekst="Uruchom ponownie"]').count()) === 1 && (await wiersz("nexus-minio-1").locator('button:text-is("Zatrzymaj"), button[data-tekst="Zatrzymaj"]').count()) === 1);
  wynik("kontenery: zatrzymany kontener ma „Uruchom” i „Usuń”", (await wiersz("nexus-migracja-1").locator('button:text-is("Uruchom"), button[data-tekst="Uruchom"]').count()) === 1 && (await wiersz("nexus-migracja-1").locator('button:text-is("Usuń"), button[data-tekst="Usuń"]').count()) === 1 && (await wiersz("nexus-migracja-1").locator("button").count()) === 2);
  wynik("kontenery: kontener krytyczny ma „Uruchom ponownie” i „Zatrzymaj” jak każdy inny", (await wiersz("nexus-api-1").locator('button:text-is("Uruchom ponownie"), button[data-tekst="Uruchom ponownie"]').count()) === 1 && (await wiersz("nexus-api-1").locator('button:text-is("Zatrzymaj"), button[data-tekst="Zatrzymaj"]').count()) === 1);
  wynik("kontenery: kontener ciągle restartujący się można zatrzymać albo usunąć", (await wiersz("nexus-worker-1").locator('button:text-is("Zatrzymaj"), button[data-tekst="Zatrzymaj"]').count()) === 1 && (await wiersz("nexus-worker-1").locator('button:text-is("Usuń"), button[data-tekst="Usuń"]').count()) === 1 && (await wiersz("nexus-worker-1").locator("button").count()) === 2, (await wiersz("nexus-worker-1").locator("button").allInnerTexts()).join("|"));
  wynik("kontenery: strona nie twierdzi już, że kontenera nie da się zatrzymać", !/nie można zatrzymać ani uruchomić kontenera/.test(await widok()));
  await wiersz("nexus-minio-1").locator('button:text-is("Zatrzymaj"), button[data-tekst="Zatrzymaj"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const zatrzymanie = (await licznik()).ostatniePrzygotowanie;
  wynik("kontenery: zatrzymanie niesie nazwę kontenera i ma okno potwierdzenia", zatrzymanie.akcja === "zatrzymaj-kontener" && zatrzymanie.cel.kontener === "nexus-minio-1" && /Zatrzymać kontener/.test(await tekstOkna()), JSON.stringify(zatrzymanie));
  wynik("kontenery: zatrzymanie nie wymaga wpisywania nazwy kontenera", (await okno.locator("input").count()) === 0 && !/wpisz/i.test(await tekstOkna()));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("kontenery: po wykonaniu okno pokazuje wynik", /Gotowe/.test(await tekstOkna()));
  await strona.keyboard.press("Escape");

  await przejdz(strona, "#/serwer/danaco-nexus/kontenery/nexus-minio-1");
  await strona.waitForFunction(() => /wiersz kontenera numer 299/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const t = await widok();
  wynik("kontenery: szczegóły mają przyciski w panelu i dziennik kontenera", /Co możesz zrobić/.test(t) && (await strona.locator('.panel-akcji button:text-is("Zatrzymaj"), .panel-akcji button[data-tekst="Zatrzymaj"]').count()) === 1 && (await strona.locator('.panel-akcji button:text-is("Uruchom ponownie"), .panel-akcji button[data-tekst="Uruchom ponownie"]').count()) === 1);
  wynik("kontenery: dziennik ma ostatnie wiersze, znaczek błędów i maskowanie", /wiersz kontenera numer 299/.test(t) && !/docker logs/.test(t) && (await strona.locator(".dziennik-zadania .tekst-uwaga").count()) > 0);
  const pierwszy = (await licznik()).ostatniOdczytZarzadzania;
  wynik("kontenery: pierwsze pobranie dziennika ma domyślne 200 wierszy", pierwszy.odczyt === "kontener-dziennik" && pierwszy.parametry.kontener === "nexus-minio-1" && pierwszy.parametry.wiersze === 200, JSON.stringify(pierwszy));
  await strona.getByLabel("Liczba wierszy", { exact: true }).selectOption("50");
  await strona.getByLabel("Szukany tekst", { exact: true }).fill("numer 29");
  await strona.locator('button:text-is("Pobierz dziennik"), button[data-tekst="Pobierz dziennik"]').click();
  await strona.waitForFunction(() => !/numer 299\b/.test(document.querySelector("#widok").textContent) || /numer 290/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  // Warunek wyżej bywa spełniony jeszcze przed wysłaniem zapytania (wiersz „numer 290” jest już na stronie), więc czekamy na samo zapytanie z filtrem.
  for (const koniec = Date.now() + 8000; Date.now() < koniec && ((await licznik()).ostatniOdczytZarzadzania.parametry || {}).wiersze !== 50;) await new Promise((r) => setTimeout(r, 100));
  const filtr = (await licznik()).ostatniOdczytZarzadzania.parametry;
  wynik("kontenery: liczba wierszy i szukany tekst idą do usługi", filtr.wiersze === 50 && filtr.szukaj === "numer 29", JSON.stringify(filtr));
  await strona.getByLabel("Szukany tekst", { exact: true }).fill("tego nie ma");
  await strona.locator('button:text-is("Pobierz dziennik"), button[data-tekst="Pobierz dziennik"]').click();
  await strona.waitForFunction(() => /Żaden wiersz dziennika nie zawiera tego tekstu/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("kontenery: brak wyników ma komunikat", /Żaden wiersz dziennika nie zawiera tego tekstu/.test(await widok()));
  await strona.locator('.panel-akcji button:text-is("Uruchom ponownie"), .panel-akcji button[data-tekst="Uruchom ponownie"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("kontenery: restart z panelu ma okno potwierdzenia", (await licznik()).ostatniePrzygotowanie.akcja === "restartuj-kontener" && /Uruchomić kontener ponownie/.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Anuluj" }).click();
  const bezOpisu = await bezOpisuWWidoku(strona);
  wynik("kontenery: każdy przycisk i pole ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));

  await przejdz(strona, "#/serwer/danaco-nexus/kontenery/nexus-migracja-1");
  wynik("kontenery: zatrzymany kontener oferuje uruchomienie", (await strona.locator('.panel-akcji button:text-is("Uruchom"), .panel-akcji button[data-tekst="Uruchom"]').count()) === 1);
  await przejdz(strona, "#/serwer/danaco-nexus/kontenery/nexus-api-1");
  await strona.locator(".panel-akcji").waitFor({ timeout: 10000 });
  wynik("kontenery: panel kontenera krytycznego oferuje zatrzymanie i zapowiada opis skutku", (await strona.locator('.panel-akcji button:text-is("Zatrzymaj"), .panel-akcji button[data-tekst="Zatrzymaj"]').count()) === 1 && /kontener krytyczny/.test(await strona.locator(".panel-akcji").innerText()));
  await strona.locator('.panel-akcji button:text-is("Uruchom ponownie"), .panel-akcji button[data-tekst="Uruchom ponownie"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("kontenery: restart kontenera krytycznego pokazuje opis skutku, „Uruchom ponownie” i „Anuluj”, bez wpisywania nazwy",
    /Obiekt krytyczny dla serwera/.test(await tekstOkna()) && /przerwie połączenia/.test(await tekstOkna()) && (await okno.locator("input").count()) === 0 && (await okno.getByRole("button", { name: "Anuluj" }).count()) >= 1, await tekstOkna());
  await okno.getByRole("button", { name: "Anuluj" }).click();
  await stub("/_scenariusz", { zarzadzanie: "blad" });
  await przejdz(strona, "#/serwer/danaco-nexus/kontenery/nexus-test-1");
  await strona.waitForFunction(() => /Brak połączenia SSH z serwerem danaco-server/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("kontenery: błąd pobrania dziennika jest po polsku", !/serwer-niedostepny/.test(await widok()));
  wynik("kontenery: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszWitryn(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", zarzadzanie: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/witryny"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const wiersze = () => strona.locator("#tabela-witryny tbody tr:not(.tabela-wiersz-pusty)");
  await strona.waitForFunction(() => /app\.example\.pl/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const t = await widok();
  wynik("witryny: lista witryn z celem i plikiem konfiguracji", (await wiersze().count()) === 5 && /127\.0\.0\.1:8100/.test(t) && /aplikacja\.caddy/.test(t) && /Przekazuje ruch do usługi/.test(t), t.slice(0, 300));
  wynik("witryny: certyfikaty z dniami do wygaśnięcia", /wygasł 3 dni temu/.test(t) && /wygasa za 9 dni/.test(t) && /ważny jeszcze 71 dni/.test(t) && /brak odczytu/.test(t) && /Bez sprawdzenia/.test(t), t.slice(0, 500));
  wynik("witryny: najpierw te, którym certyfikat kończy się najszybciej", /stara\.example\.pl/.test(await wiersze().first().innerText()));
  wynik("witryny: wiersze z problemem są oznaczone", (await strona.locator("#tabela-witryny tbody tr.tabela-blad").count()) === 1 && (await strona.locator("#tabela-witryny tbody tr.tabela-problem").count()) === 1);
  wynik("witryny: statystyki pokazują najbliższe wygaśnięcie", /Najbliższe wygaśnięcie/i.test(t) && /Wygasł/.test(t) && /3 dni temu/.test(t) && !/-3|−3/.test(t) && /Wygasają w ciągu 14 dni\s*2|2\s*Wygasają w ciągu 14 dni/i.test(t), t.slice(0, 400));

  wynik("witryny: znaczek strony nie mówi „W normie” przy wygasłym certyfikacie", /Witryny\s+Wymaga reakcji/.test(t) && !/Witryny\s+W normie/.test(t), t.slice(0, 200));

  await opcjaFiltra(strona, "Wygasają wkrótce").click();
  wynik("witryny: filtr „Wygasają wkrótce”", (await wiersze().count()) === 2);
  await opcjaFiltra(strona, "Bez odczytu").click();
  wynik("witryny: filtr „Bez odczytu”", (await wiersze().count()) === 1 && /poczta\.example\.pl/.test(await wiersze().first().innerText()));
  await opcjaFiltra(strona, "Bez certyfikatu").click();
  wynik("witryny: filtr „Bez certyfikatu”", (await wiersze().count()) === 1 && /127\.0\.0\.1:8079/.test(await wiersze().first().innerText()));
  await opcjaFiltra(strona, "Wszystkie").click();
  await strona.getByPlaceholder("Szukaj witryny").fill("zdrowa");
  wynik("witryny: szukanie po adresie", (await wiersze().count()) === 1);
  await strona.getByPlaceholder("Szukaj witryny").fill("");

  await strona.locator('button:text-is("Przeładuj Caddy"), button[data-tekst="Przeładuj Caddy"]').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("witryny: przeładowanie ma okno potwierdzenia", (await licznik()).ostatniePrzygotowanie.akcja === "przeladuj-caddy" && /Przeładować Caddy/.test(await tekstOkna()));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("witryny: po przeładowaniu okno pokazuje wynik", /Gotowe/.test(await tekstOkna()));
  await strona.keyboard.press("Escape");
  const bezOpisu = await bezOpisuWWidoku(strona);
  wynik("witryny: każdy przycisk i pole ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));

  await przejdz(strona, "#/serwer/danaco-nexus");
  const kafelek = (await (await kafelekObszaru(strona, "witryny")).innerText()).replace(/\s+/g, " ");
  wynik("witryny: kafelek serwera ostrzega o wygasłym certyfikacie", /Wymaga reakcji/.test(kafelek) && /certyfikat wygasł/.test(kafelek), kafelek);
  await przejdz(strona, "#/serwer/danaco-nexus/alarmy");
  const alarmy = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("witryny: strona nie zgłasza własnego alarmu o certyfikatach (robi to obszar Strony i usługi)", !/Certyfikat witryny/.test(alarmy) && (await strona.locator('a[href$="/witryny"]:has-text("Witryna ")').count()) === 0, alarmy.slice(0, 300));

  await stub("/_scenariusz", { zarzadzanie: "blad" });
  await przejdz(strona, "#/serwer/danaco-server/witryny");
  await strona.waitForFunction(() => /Brak połączenia SSH z serwerem danaco-server/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("witryny: błąd pobrania nie blokuje przycisku przeładowania", (await strona.locator('button:text-is("Przeładuj Caddy"), button[data-tekst="Przeładuj Caddy"]').count()) === 1);
  wynik("witryny: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszDyskow(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", zarzadzanie: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/dyski"));
  await naZywo(strona);
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const montowania = () => strona.locator("#tabela-montowania tbody tr:not(.tabela-wiersz-pusty)");
  await strona.waitForFunction(() => document.querySelector("#tabela-montowania"), null, { timeout: 10000 });
  wynik("dyski: tabela zajętości z poprzedniej wersji nadal jest", (await strona.locator("#tabela-dyski").count()) === 1);
  wynik("dyski: montowania bez systemów wirtualnych", (await montowania().count()) === 4 && !/sysfs/.test(await montowania().first().innerText()));
  wynik("dyski: montowanie tylko do odczytu jest oznaczone", /Tylko odczyt/.test(await strona.locator("#tabela-montowania tbody tr", { hasText: "/boot" }).innerText()));
  wynik("dyski: opcja noexec jest oznaczona", /Bez uruchamiania/.test(await strona.locator("#tabela-montowania tbody tr", { hasText: "/danaco-nexus" }).first().innerText()));
  wynik("dyski: pominięte montowania kontenerów są policzone", /29 montowań kontenerów i sesji jest pominiętych/.test(await widok()));
  await opcjaFiltra(strona, "Wirtualne").click();
  wynik("dyski: filtr „Wirtualne” pokazuje sysfs i proc", (await montowania().count()) === 2 && /sysfs/.test(await widok()));
  await opcjaFiltra(strona, "Dyski i udziały").click();
  await strona.getByPlaceholder("Szukaj montowania").fill("cifs");
  wynik("dyski: szukanie po typie systemu plików", (await montowania().count()) === 1);
  await strona.getByPlaceholder("Szukaj montowania").fill("");

  const katalog = strona.getByLabel("Katalog", { exact: true });
  const zmierz = strona.locator('button:text-is("Zmierz katalog"), button[data-tekst="Zmierz katalog"]');
  await katalog.fill("dane");
  await zmierz.dispatchEvent("click");
  wynik("dyski: ścieżka niebezwzględna jest odrzucona", /ścieżkę bezwzględną/.test(await strona.locator("#powiadomienia").innerText()) && (await licznik()).odczytyZarzadzania > 0);
  await katalog.fill("/danaco-nexus");
  await zmierz.click();
  await strona.waitForFunction(() => /zajmuje 10\s+GiB/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  const t = await widok();
  wynik("dyski: wynik pomiaru ma sumę i pliki leżące bezpośrednio", /Katalog \/danaco-nexus zajmuje 10 GiB, z czego 1 GiB to pliki leżące bezpośrednio w nim/.test(t), t.slice(t.indexOf("Katalog /danaco")).slice(0, 200));
  wynik("dyski: podkatalogi są posortowane od największego z udziałem procentowym", /\/danaco-nexus\/projekty/.test(t) && /60%/.test(t) && (await strona.locator("#tabela-pomiar tbody tr").first().innerText()).includes("/danaco-nexus/projekty"), t.slice(-300));
  const wywolania = (await licznik()).odczytyZarzadzania;
  wynik("dyski: strona odpytuje o wynik, aż pomiar się skończy", wywolania >= 3, String(wywolania));

  await katalog.fill("/nie-ma");
  await zmierz.click();
  await strona.waitForFunction(() => /Tej ścieżki nie ma na serwerze/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dyski: błąd uruchomienia pomiaru jest po polsku", !/nie-katalog/.test(await widok()));
  await katalog.fill("/dlugi");
  await zmierz.click();
  await strona.waitForFunction(() => /Pomiar przerwano po przekroczeniu limitu czasu/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  wynik("dyski: przerwany pomiar jest oznaczony jako niepełny", true);
  const bezOpisu = await bezOpisuWWidoku(strona);
  wynik("dyski: każdy przycisk i pole ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));
  wynik("dyski: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Porządek procesów, sesje i opis usług ---------- */

async function scenariuszPorzadkuProcesow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/procesy"));
  await naZywo(strona);
  await strona.locator("#tabela-porzadek").waitFor({ timeout: 10000 });
  const wiersze = strona.locator("#tabela-porzadek tbody tr:not(.tabela-wiersz-pusty)");
  const tekstTabeli = async () => (await strona.locator("#tabela-porzadek").innerText()).replace(/\s+/g, " ");
  const filtr = (nazwa) => opcjaFiltra(strona, nazwa);
  const wymiar = (grupa, nazwa) => opcjaFiltra(strona, nazwa, grupa);
  const okno = strona.locator("#okno-akcji");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  wynik("porządek: blok z listą grup i podsumowaniem pozostałości", /Pozostałości po sesjach: 3 grupy, 14 procesów/.test(await strona.locator("[data-lista=tabela-porzadek]").locator("xpath=ancestor::section[1]").innerText()));
  wynik("porządek: pierwsze 10 grup, pozostałości na początku listy", (await wiersze.count()) === 10 && /Pozostałość/.test(await wiersze.first().innerText()));
  await filtr("Pozostałości (3)").click();
  wynik("porządek: filtr pozostałości zostawia trzy grupy", (await wiersze.count()) === 3);
  const t = await tekstTabeli();
  wynik("porządek: grupa ma sesję, jej stan i powód", /Przejęcie sesji danaco-server/.test(t) && /Sesja zakończona 20 godz\. temu · „Przejęcie sesji danaco-server”/.test(t) && /Proces Claude \(PID 4000000\)/.test(t));
  wynik("porządek: grupa z procesami do kończenia pojedynczo pokazuje „Tylko pojedynczo” zamiast przycisku zbiorczego", (await wiersze.nth(2).locator("button", { hasText: "Zakończ pozostałość" }).count()) === 0 && /Tylko pojedynczo/.test(await wiersze.nth(2).innerText()) && !/Chroniona/.test(await wiersze.nth(2).innerText()));
  await filtr("Wszystkie (12)").click();
  await wymiar("Filtr według projektu", "Nexus 1.0 (2)").click();
  const poProjekcie = await tekstTabeli();
  wynik("porządek: filtr projektu pokazuje usługę i kontener Nexusa", (await wiersze.count()) === 2 && /danaco-nexus-api\.service/.test(poProjekcie) && /Kontener nexus-minio-1/.test(poProjekcie));
  await wymiar("Filtr według projektu", "Wszystkie projekty").click();
  await wymiar("Filtr według ważności", /^System \(1\)/).click();
  wynik("porządek: filtr ważności „System” zostawia usługę systemową", (await wiersze.count()) === 1 && /ssh\.service/.test(await tekstTabeli()));
  await wymiar("Filtr według ważności", /^Każda ważność/).click();
  await wymiar("Filtr według projektu", "Bez projektu (1)").click();
  wynik("porządek: usługa bez projektu i oceny ma długą nazwę w jednej komórce", (await wiersze.count()) === 1 && /Bez oceny/.test(await tekstTabeli()));
  await wymiar("Filtr według projektu", "Wszystkie projekty").click();
  await filtr("Pozostałości (3)").click();

  await wiersze.first().locator("button", { hasText: "Zakończ pozostałość" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const podglad = await tekstOkna();
  wynik("porządek: podgląd wylicza procesy i pamięć, bez pola do wpisywania słowa", /Zakończyć 10 procesów/.test(podglad) && /PID 4000/.test(podglad) && /pamięć 90,0 MiB/.test(podglad) && !/wpisz/i.test(podglad) && (await okno.locator("input").count()) === 0, podglad.slice(0, 300));
  wynik("porządek: samo otwarcie podglądu niczego nie wykonuje", (await licznik()).wykonaj === 0);
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  const wykonanie = (await licznik()).zakonczPozostalosci;
  wynik("porządek: wykonanie dla jednej grupy niesie identyfikator grupy, bez wpisanego słowa", wykonanie && wykonanie.cel.grupa === "przegladarka:4100:1" && !wykonanie.pola.includes("potwierdzenie"), JSON.stringify(wykonanie));
  wynik("porządek: wynik pokazuje liczby po polsku", /Zakończono 11 procesów z 11/.test(await tekstOkna()) && /Zakończone siłą 1/.test(await tekstOkna()), await tekstOkna());
  await strona.keyboard.press("Escape");

  await strona.locator("button", { hasText: "Zakończ wszystkie pozostałości (2)" }).click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("porządek: zbiorcze zakończenie pokazuje wszystkie procesy", /Zakończyć wszystkie|Zakończyć 11 procesów \(2 grup\)/.test(await tekstOkna()) && /PID 4000/.test(await tekstOkna()));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("porządek: zbiorcze wykonanie niesie „wszystkie”", ((await licznik()).zakonczPozostalosci || {}).cel && (await licznik()).zakonczPozostalosci.cel.wszystkie === true);
  await strona.keyboard.press("Escape");

  const statystyka = (await strona.locator(".statystyki-statystyka", { hasText: "Pozostałości po sesjach" }).first().innerText()).replace(/\s+/g, " ");
  wynik("porządek: statystyka pozostałości w obszarze procesów", /^4 pozostałości po sesjach/i.test(statystyka) && /24 procesy/.test(statystyka), statystyka);
  wynik("porządek: proces pozostawiony ma znacznik pozostałości na liście procesów", (await strona.locator("#tabela-procesy").innerText()).includes("Pozostałość po sesji"));

  wynik("porządek: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();

  await stub("/_scenariusz", { porzadek: "blad" });
  const zBledem = await otworz(przegladarka);
  await zBledem.strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/procesy"));
  await naZywo(zBledem.strona);
  const ponow = zBledem.strona.locator("button", { hasText: "Spróbuj ponownie" });
  await ponow.waitFor({ timeout: 10000 });
  wynik("porządek: błąd pobrania pokazuje komunikat usługi i przycisk ponowienia", /Brak połączenia SSH z serwerem danaco-server/.test(await zBledem.strona.locator("main").innerText()));
  await stub("/_scenariusz", { porzadek: "ok" });
  await ponow.click();
  await zBledem.strona.locator("#tabela-porzadek").waitFor({ timeout: 10000 });
  wynik("porządek: ponowienie po błędzie pokazuje listę", (await zBledem.strona.locator("#tabela-porzadek tbody tr").count()) > 0);
  await zBledem.kontekst.close();

  const bezUslugi = await otworz(przegladarka);
  await bezUslugi.strona.goto(plik("offline.html", "#/serwer/danaco-nexus/procesy"));
  await bezUslugi.strona.waitForFunction(() => document.querySelector("#tytul-widoku"), null, { timeout: 8000 });
  wynik("porządek: bez połączenia z usługą lista jest wyjaśniona, nie pusta", /dostępna, gdy strona ma połączenie z usługą diagnostyki/.test(await bezUslugi.strona.locator("main").innerText()));
  await bezUslugi.kontekst.close();
}

async function scenariuszOpisuUslugISesji(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/uslugi"));
  await naZywo(strona);
  const wiersze = strona.locator("#tabela-uslugi tbody tr:not(.tabela-wiersz-pusty)");
  const wymiar = (grupa, nazwa) => opcjaFiltra(strona, nazwa, grupa);
  const naglowki = (await strona.locator("#tabela-uslugi thead").innerText()).replace(/\s+/g, " ").toLowerCase();
  wynik("usługi: kolumny ważności i projektu", /ważność/.test(naglowki) && /projekt/.test(naglowki), naglowki);
  await strona.locator("input.pole-szukaj").fill("ssh.service");
  const ssh = wiersze.first();
  wynik("usługi: SSH to system z opisem prostym językiem", /System/.test(await ssh.innerText()) && /Zdalne logowanie na serwer/.test(await ssh.innerText()), await ssh.innerText());
  await strona.locator("input.pole-szukaj").fill("");
  await wymiar("Filtr według projektu", /^Nexus 1\.0/).click();
  wynik("usługi: filtr projektu zostawia tylko usługi Nexusa 1.0", (await wiersze.count()) === 1 && /danaco-nexus-api\.service/.test(await wiersze.first().innerText()));
  await wymiar("Filtr według projektu", "Wszystkie projekty").click();
  await wymiar("Filtr według projektu", /^Poczta/).click();
  wynik("usługi: filtr projektu Poczta zostawia usługę poczty", (await wiersze.count()) === 1 && /danaco-poczta\.service/.test(await wiersze.first().innerText()));
  await wymiar("Filtr według projektu", "Wszystkie projekty").click();
  await wymiar("Filtr według ważności", /^Projekt \(/).click();
  wynik("usługi: filtr ważności „Projekt” zostawia usługi działające dla klientów", (await wiersze.count()) >= 1 && !/ssh\.service/.test(await strona.locator("#tabela-uslugi").innerText()));
  await wymiar("Filtr według ważności", /^Każda ważność/).click();
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/uslugi/ssh.service"));
  await naZywo(strona);
  const strony = (await strona.locator("main").innerText()).replace(/\s+/g, " ");
  wynik("usługi: strona usługi tłumaczy, do czego służy i jak ważna jest", /Do czego służy/.test(strony) && /System — nie ruszać/.test(strony));

  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/sesje"));
  await naZywo(strona);
  const sesje = (await strona.locator("#tabela-sesje").innerText()).replace(/\s+/g, " ");
  wynik("sesje: stan aktywna i bezczynna od 3 godz. z celem sesji", /Aktywna/.test(sesje) && /Bezczynna od 3 godz\./.test(sesje) && /Rozbudowa asystenta w Nexusie/.test(sesje), sesje.slice(0, 300));
  wynik("sesje: statystyka pozostałości prowadzi do obszaru procesów", (await strona.locator("a.statystyki-statystyka-link", { hasText: "Pozostałości po sesjach" }).getAttribute("href")) === "#/serwer/danaco-nexus/procesy");

  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/procesy/7001-8001"));
  await naZywo(strona);
  const proces = (await strona.locator("main").innerText()).replace(/\s+/g, " ");
  wynik("proces: strona pokazuje sesję i grupę, do której należy", /Sesja i grupa/.test(proces) && /Procesy zakończonej sesji/.test(proces) && /Stara próba logowania/.test(proces), proces.slice(0, 200));
  wynik("opis: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

const otworzPlik = async (strona, sciezka) => {
  await przejdz(strona, "#/serwer/danaco-nexus/edycja/" + encodeURIComponent(sciezka));
  await poleEdytora(strona).waitFor({ timeout: 8000 });
};
const stanEdytora = (strona) => strona.locator(".edytor-stan").innerText();

async function scenariuszEdytora(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/pliki/" + encodeURIComponent("/etc")));
  await naZywo(strona);
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });

  // Odkrywalność: „Edytuj” przy plikach tekstowych, brak przy binarnych i katalogach, „Nowy plik” prowadzi do edytora.
  const wierszHosts = strona.locator(".tabela-plikow tr", { hasText: "hosts" });
  wynik("edytor: przycisk „Edytuj” w wierszu pliku tekstowego", (await wierszHosts.locator("a", { hasText: "Edytuj" }).count()) === 1);
  wynik("edytor: brak „Edytuj” przy pliku binarnym, obrazie i katalogu",
    (await strona.locator(".tabela-plikow tr", { hasText: "obraz.bin" }).locator("a", { hasText: "Edytuj" }).count()) === 0
    && (await strona.locator(".tabela-plikow tr", { hasText: "logo.png" }).locator("a", { hasText: "Edytuj" }).count()) === 0
    && (await strona.locator(".tabela-plikow tr", { hasText: "caddy" }).locator("a", { hasText: "Edytuj" }).count()) === 0);
  await wierszHosts.locator("input[type=checkbox]").check();
  wynik("edytor: „Edytuj” także na pasku zaznaczonego pliku", (await strona.locator(".eksplorator-pasek-zaznaczonych a", { hasText: "Edytuj" }).count()) === 1);
  await wierszHosts.locator("input[type=checkbox]").uncheck();
  await wierszHosts.locator("a", { hasText: "Edytuj" }).click();
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  wynik("edytor: „Edytuj” otwiera plik w edytorze", (await trescEdytora(strona)) === "127.0.0.1 localhost\n" && /\/edycja\//.test(decodeURIComponent(await strona.evaluate(() => location.hash))));
  wynik("edytor: pasek stanu pokazuje wiersz, język i kodowanie", /Wiersz 1, kolumna 1/.test(await stanEdytora(strona)) && /UTF-8/.test(await stanEdytora(strona)));
  for (const nazwa of ["Cofnij", "Ponów", "Szukaj", "Zamień", "Przejdź do wiersza", "Zawijanie wierszy"]) {
    if ((await strona.locator(".edytor-narzedzia button", { hasText: nazwa }).count()) !== 1) wynik("edytor: narzędzie „" + nazwa + "”", false);
  }
  wynik("edytor: Szukaj / Zamień / Przejdź do wiersza / Zawijanie / Cofnij / Ponów na pasku", true);
  await strona.locator("a", { hasText: "Zamknij" }).click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  wynik("edytor: bez zmian zamknięcie nie pyta o nic", (await strona.locator("#okno-edytora[open]").count()) === 0);

  // Kliknięcie nazwy nadal otwiera plik.
  await strona.locator(".tabela-plikow a.tabela-plikow-nazwa", { hasText: "hosts" }).click();
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  wynik("edytor: kliknięcie nazwy pliku nadal otwiera edytor", (await trescEdytora(strona)) === "127.0.0.1 localhost\n");

  // Edycja, cofnij i ponów, zapis klawiszem.
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("10.77.0.2 nexus");
  wynik("edytor: wpisany tekst i plakietka niezapisanych zmian", /10\.77\.0\.2 nexus/.test(await trescEdytora(strona)) && (await strona.locator(".edytor-niezapisane").count()) === 1);
  await strona.locator(".edytor-narzedzia button", { hasText: "Cofnij" }).click();
  wynik("edytor: cofnij przywraca treść", (await trescEdytora(strona)) === "127.0.0.1 localhost\n" && (await strona.locator(".edytor-niezapisane").count()) === 0);
  await strona.locator(".edytor-narzedzia button", { hasText: "Ponów" }).click();
  wynik("edytor: ponów przywraca zmianę", /10\.77\.0\.2 nexus/.test(await trescEdytora(strona)));

  // Szukaj i zamień (Ctrl+H), przejdź do wiersza (Ctrl+G).
  await strona.keyboard.press("Control+h");
  await strona.locator(".cm-search input[name=search]").fill("nexus");
  await strona.locator(".cm-search input[name=replace]").fill("nexus-1");
  await strona.locator(".cm-search button[name=replaceAll]").click();
  wynik("edytor: zamień wszystkie w panelu Ctrl+H", /10\.77\.0\.2 nexus-1/.test(await trescEdytora(strona)) && /Zamień wszystkie/i.test(await strona.locator(".cm-search button[name=replaceAll]").innerText()));
  await strona.keyboard.press("Escape");
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+f");
  wynik("edytor: Ctrl+F otwiera szukanie z polskimi napisami", (await strona.locator(".cm-search input[name=search]").count()) === 1 && /Dalej/i.test(await strona.locator(".cm-search button[name=next]").innerText()));
  await strona.keyboard.press("Escape");
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+g");
  await strona.locator(".cm-goto-line input").fill("2");
  await strona.keyboard.press("Enter");
  wynik("edytor: Ctrl+G przechodzi do wiersza", /Wiersz 2,/.test(await stanEdytora(strona)));
  await strona.locator(".edytor-narzedzia button", { hasText: "Zawijanie wierszy" }).click();
  wynik("edytor: przełącznik zawijania wierszy", (await strona.locator(".edytor-narzedzia button", { hasText: "Zawijanie wierszy" }).getAttribute("aria-pressed")) === "true" && (await strona.locator(".cm-content.cm-lineWrapping").count()) === 1);
  await strona.locator(".edytor-narzedzia button", { hasText: "Zawijanie wierszy" }).click();
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+s");
  await strona.locator(OKNO_ZAPISU + "[open] #file-save-confirm").waitFor({ timeout: 8000 });
  const podglad =(await strona.locator(OKNO_ZAPISU).innerText()).replace(/\s+/g, " ");
  wynik("edytor: Ctrl+S pokazuje podgląd różnic, a plik jeszcze nie jest zapisany", /Podgląd zmian przed zapisem/.test(podglad) && /10\.77\.0\.2 nexus-1/.test(podglad) && /\+1/.test(podglad) && !((await licznik()).zapis), podglad.slice(0, 300));
  wynik("edytor: plik w /etc wymaga hasła w oknie zapisu", (await strona.locator("#file-save-password").count()) === 1 && (await strona.locator("#file-save-confirm").isDisabled()));
  await strona.locator("#file-save-password").fill("zle-haslo");
  await strona.locator("#file-save-confirm").click();
  await strona.locator("#file-save-dialog [role=alert]", { hasText: "Nieprawidłowe hasło" }).waitFor({ timeout: 8000 });
  wynik("edytor: złe hasło nie zapisuje i zostawia okno z komunikatem", !((await licznik()).zapis) && (await strona.locator(OKNO_ZAPISU + "[open]").count()) === 1);
  await potwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: po zapisie suma SHA-256 jest zgodna, a poprzednia wersja w koszu", /Suma SHA-256 po zapisie zgodna/.test(await strona.locator("#widok").innerText()) && /poprzednia-20261021/.test(await strona.locator("#widok").innerText()));
  const zapis = (await licznik()).zapis;
  wynik("edytor: Ctrl+S zapisuje z czasem zmiany, plakietka znika", zapis.zmieniono_ns !== null && /nexus-1/.test(zapis.tresc) && (await strona.locator(".edytor-niezapisane").count()) === 0);

  // Ostrzeżenie o niezapisanych zmianach: przycisk Zamknij, menu i „Wstecz”.
  await poleEdytora(strona).click();
  await strona.keyboard.type("zmiana");
  await strona.locator("a", { hasText: "Zamknij" }).click();
  await strona.locator("#okno-edytora[open]").waitFor({ timeout: 4000 });
  wynik("edytor: Zamknij z niezapisanymi zmianami pyta o decyzję", /Masz niezapisane zmiany/.test(await strona.locator("#okno-edytora").innerText()) && (await strona.locator("#okno-edytora button").count()) === 4);
  await strona.locator("#okno-edytora button", { hasText: "Wróć do edycji" }).click();
  wynik("edytor: „Wróć do edycji” zostaje w edytorze z zachowaną treścią", (await strona.locator(".cm-content").count()) === 1 && /zmiana/.test(await trescEdytora(strona)));
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji a", { hasText: /^Pomoc/ }).click();
  await strona.locator("#okno-edytora[open]").waitFor({ timeout: 4000 });
  wynik("edytor: przejście do innej strony aplikacji też pyta", /\/edycja\//.test(decodeURIComponent(await strona.evaluate(() => location.hash))));
  await strona.keyboard.press("Escape");
  await strona.locator("#okno-edytora:not([open])").waitFor({ state: "attached", timeout: 4000 });
  await strona.evaluate(() => history.back());
  await strona.locator("#okno-edytora[open]").waitFor({ timeout: 4000 });
  wynik("edytor: przycisk Wstecz też pyta, a adres wraca do edytora", /\/edycja\//.test(decodeURIComponent(await strona.evaluate(() => location.hash))));
  await strona.locator("#okno-edytora button", { hasText: "Zapisz i wyjdź" }).click();
  await potwierdzZapis(strona);
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  wynik("edytor: „Zapisz i wyjdź” zapisuje po potwierdzeniu w oknie zapisu i opuszcza edytor", /zmiana/.test((await licznik()).zapis.tresc));
  await otworzPlik(strona, "/etc/hosts");
  await poleEdytora(strona).click();
  await strona.keyboard.type("x");
  await strona.locator("a", { hasText: "Zamknij" }).click();
  await strona.locator("#okno-edytora button", { hasText: "Odrzuć zmiany" }).click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await otworzPlik(strona, "/etc/hosts");
  wynik("edytor: „Odrzuć zmiany” nie zapisuje, a ponowne otwarcie czyta plik z serwera", !/x$/m.test((await trescEdytora(strona)).split("\n")[0]) && (await strona.locator(".edytor-niezapisane").count()) === 0);

  // Konflikt: plik zmienił się na serwerze po otwarciu.
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("moja linia");
  await stub("/_plik", { sciezka: "/etc/hosts", tresc: "zmieniony na serwerze\n" });
  const zapisPrzedKonfliktem = JSON.stringify((await licznik()).zapis);
  await strona.keyboard.press("Control+s");
  await strona.locator(OKNO_ZAPISU + " #file-save-compare").waitFor({ timeout: 8000 });
  const oknoKonfliktu = await strona.locator(OKNO_ZAPISU).innerText();
  wynik("edytor: konflikt wstrzymuje zapis i proponuje dalsze kroki", /zmienił się na serwerze/.test(oknoKonfliktu) && /moja linia/.test(await trescEdytora(strona)) && (await strona.locator(OKNO_ZAPISU + " button", { hasText: "Zapisz kopię na komputerze" }).count()) === 1
    && JSON.stringify((await licznik()).zapis) === zapisPrzedKonfliktem, oknoKonfliktu.slice(0, 200));
  const pobranieKopii = strona.waitForEvent("download", { timeout: 8000 });
  await strona.locator(OKNO_ZAPISU + " button", { hasText: "Zapisz kopię na komputerze" }).click();
  wynik("edytor: kopia własnej wersji na komputer", (await pobranieKopii).suggestedFilename() === "hosts");
  await strona.locator(OKNO_ZAPISU + " button", { hasText: "Wczytaj wersję z serwera" }).click();
  await strona.waitForFunction(() => /Wczytano wersję z serwera/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: wczytanie wersji z serwera zastępuje treść", (await trescEdytora(strona)) === "zmieniony na serwerze\n" && (await strona.locator(".edytor-niezapisane").count()) === 0);
  await strona.keyboard.press("Control+End");
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("druga");
  await stub("/_plik", { sciezka: "/etc/hosts", tresc: "znowu zmieniony\n" });
  await strona.keyboard.press("Control+s");
  await strona.locator(OKNO_ZAPISU + " #file-save-compare").click();
  await strona.locator(OKNO_ZAPISU + " #file-save-confirm").waitFor({ timeout: 8000 });
  const oknoNadpisania = (await strona.locator(OKNO_ZAPISU).innerText()).replace(/\s+/g, " ");
  wynik("edytor: nadpisanie po konflikcie pokazuje różnice względem wersji z serwera i ostrzega", /znowu zmieniony/.test(oknoNadpisania) && /druga/.test(oknoNadpisania) && /nadpisze zmiany/.test(oknoNadpisania), oknoNadpisania.slice(0, 400));
  await potwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: nadpisanie po konflikcie zapisuje własną wersję", (await licznik()).zapis.tresc === "zmieniony na serwerze\ndruga");

  // Limit 2 MiB z komunikatem, co zrobić.
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+a");
  await strona.keyboard.insertText("a".repeat(2 * 1024 * 1024 + 10));
  await strona.keyboard.press("Control+s");
  await strona.locator("button", { hasText: "Zapisz kopię na komputerze" }).waitFor({ timeout: 8000 });
  wynik("edytor: za duży tekst nie jest wysyłany, komunikat podaje wyjście", /limit edycji na stronie \(2 MiB\)/.test(await strona.locator("#widok").innerText()) && (await licznik()).zapis.tresc === "zmieniony na serwerze\ndruga");
  await strona.locator("a", { hasText: "Zamknij" }).click();
  await strona.locator("#okno-edytora button", { hasText: "Odrzuć zmiany" }).click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });

  // Nowy plik prosto do edytora, kolorowanie składni.
  await strona.locator("button", { hasText: "Nowy plik" }).click();
  await strona.locator(".eksplorator-nowy-wpis input").fill("skrypt.py");
  wynik("edytor: przycisk tworzący nowy plik zapowiada edytor", (await strona.locator(".eksplorator-nowy-wpis button", { hasText: "Utwórz i edytuj" }).count()) === 1);
  await strona.locator(".eksplorator-nowy-wpis input").press("Enter");
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  wynik("edytor: nowy plik otwiera pusty edytor z rozpoznanym językiem", /Nowy plik/.test(await strona.locator("#widok").innerText()) && /Python/.test(await stanEdytora(strona)));
  await poleEdytora(strona).click();
  await strona.keyboard.type("def liczba(x):");
  await strona.keyboard.press("Enter");
  await strona.keyboard.type("return 42  # odpowiedz");
  const kolory = await strona.locator(".cm-line span").evaluateAll((el) => el.map((e) => ({ t: e.textContent, k: getComputedStyle(e).color })));
  const kolorTekstu = await strona.locator(".cm-line").first().evaluate((e) => getComputedStyle(e).color);
  const kolorDla = (t) => (kolory.find((x) => x.t === t) || {}).k;
  wynik("edytor: kolorowanie składni Pythona (słowo kluczowe, liczba, komentarz)", kolorDla("def") && kolorDla("def") !== kolorTekstu && kolorDla("42") && kolorDla("42") !== kolorDla("def") && (kolory.find((x) => /odpowiedz/.test(x.t)) || {}).k !== kolorTekstu, JSON.stringify(kolory.slice(0, 6)));
  wynik("edytor: automatyczne wcięcie po dwukropku", /^ {4}return 42/.test((await trescEdytora(strona)).split("\n")[1]));
  await strona.keyboard.press("Control+s");
  await potwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  const nowyZapis = (await licznik()).zapis;
  wynik("edytor: zapis nowego pliku bez czasu zmiany", nowyZapis.sciezka === "/etc/skrypt.py" && nowyZapis.zmieniono_ns === null);

  // Inne języki: rozpoznanie po nazwie.
  const jezyki = { "/etc/ustawienia.json": "JSON", "/etc/uslugi.yml": "YAML", "/etc/danaco.service": "Jednostka systemd", "/etc/caddy/Caddyfile": "Caddyfile", "/etc/skrypt.sh": "Bash", "/etc/README.md": "Markdown", "/etc/zapytanie.sql": "SQL", "/etc/styl.css": "CSS", "/etc/pyproject.toml": "TOML", "/etc/plik.conf": "INI / conf", "/etc/strona.html": "HTML" };
  for (const [sciezka, jezyk] of Object.entries(jezyki)) {
    await stub("/_plik", { sciezka, tresc: "x\n" });
    await przejdz(strona, "#/serwer/danaco-nexus/edycja/" + encodeURIComponent(sciezka));
    await poleEdytora(strona).waitFor({ timeout: 8000 });
    if (!(await stanEdytora(strona)).includes(jezyk)) wynik("edytor: język " + jezyk + " dla " + sciezka, false, await stanEdytora(strona));
  }
  wynik("edytor: rozpoznawanie języków po nazwie pliku", true);
  wynik("edytor: pakiet pobrany raz na sesję", (await licznik()).pakietEdytora === 1, String((await licznik()).pakietEdytora));
  wynik("edytor: brak błędów skryptu i naruszeń polityki treści", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszEdytoraBezPakietu(przegladarka) {
  await stub("/_scenariusz", { edytor: "brak" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/edycja/" + encodeURIComponent("/etc/hosts")));
  await naZywo(strona);
  await strona.locator("#edytor-pliku").waitFor({ timeout: 8000 });
  wynik("edytor: bez pakietu działa prosty edytor tekstu z komunikatem", /Edytor kodu się nie wczytał/.test(await strona.locator("#widok").innerText()) && (await strona.locator("#edytor-pliku").inputValue()) === "127.0.0.1 localhost\n");
  await strona.locator("#edytor-pliku").fill("a\nb\n");
  await strona.locator("#edytor-pliku").press("Control+s");
  await potwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: prosty edytor zapisuje", (await licznik()).zapis.tresc === "a\nb\n" && (await strona.locator(".edytor-niezapisane").count()) === 0);
  await stub("/_plik", { sciezka: "/etc/crlf.txt", tresc: "a\r\nb\r\n" });
  await przejdz(strona, "#/serwer/danaco-nexus/edycja/" + encodeURIComponent("/etc/crlf.txt"));
  await strona.locator("#edytor-pliku").waitFor({ timeout: 8000 });
  await strona.locator("#edytor-pliku").fill("a\nb\nc\n");
  await strona.locator("#edytor-pliku").press("Control+s");
  await potwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: prosty edytor przywraca CRLF przy zapisie", (await licznik()).zapis.tresc === "a\r\nb\r\nc\r\n", JSON.stringify((await licznik()).zapis.tresc));
  await strona.locator("#edytor-pliku").fill("c\n");
  await strona.locator("a", { hasText: "Zamknij" }).click();
  await strona.locator("#okno-edytora[open]").waitFor({ timeout: 4000 });
  wynik("edytor: prosty edytor też pyta o niezapisane zmiany", true);
  await kontekst.close();
  wynik("edytor bez pakietu: brak błędów skryptu", bledy.filter((b) => !/404|Not Found/.test(b)).length === 0, JSON.stringify(bledy));
}

async function scenariuszEdytoraDostepnosci(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await otworzPlik(strona, "/etc/hosts");
  const axe = zrodloAxe();
  if (axe === null) console.log("POMIN  edytor: dostępność (brak biblioteki axe-core)");
  else {
    await strona.evaluate(axe);
    const naruszenia = await strona.evaluate(async () => {
      const w = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } });
      return w.violations.map((v) => `${v.id} (${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")})`);
    });
    wynik("edytor: widok edycji bez naruszeń axe-core", naruszenia.length === 0, naruszenia.join("; "));
  }
  wynik("edytor: pole edycji ma etykietę z nazwą pliku", (await poleEdytora(strona).getAttribute("aria-label")) === "Treść pliku /etc/hosts");
  await poleEdytora(strona).focus();
  wynik("edytor: klawiatura dochodzi do pola edycji", await strona.evaluate(() => !!document.querySelector(".edytor-miejsce").shadowRoot.activeElement));
  await strona.keyboard.press("Escape");
  await strona.keyboard.press("Tab");
  wynik("edytor: Escape i Tab opuszczają pole edycji (bez pułapki klawiatury)", await strona.evaluate(() => !document.querySelector(".edytor-miejsce").shadowRoot.activeElement));
  await kontekst.close();
  wynik("edytor: dostępność bez błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
}

async function scenariuszEdytoraPoprawek(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  strona.on("dialog", (d) => d.accept());
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  const komunikatStrony = () => strona.locator("#widok").innerText();

  // Zakończenia wierszy: CRLF i CR wracają bajt w bajt, mieszane pytają o ujednolicenie.
  await stub("/_plik", { sciezka: "/etc/crlf.txt", tresc: "a\r\nb\r\n" });
  await otworzPlik(strona, "/etc/crlf.txt");
  wynik("edytor: pasek stanu podaje CRLF", /UTF-8, CRLF/.test(await stanEdytora(strona)) && (await trescEdytora(strona)) === "a\nb\n" || /UTF-8, CRLF/.test(await stanEdytora(strona)));
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+Home");
  await strona.keyboard.press("End");
  await strona.keyboard.type("X");
  await strona.keyboard.press("Control+s");
  await potwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: plik CRLF po edycji jednego znaku zostaje CRLF bajt w bajt", (await licznik()).zapis.tresc === "aX\r\nb\r\n", JSON.stringify((await licznik()).zapis.tresc));
  await stub("/_plik", { sciezka: "/etc/cr.txt", tresc: "a\rb\r" });
  await otworzPlik(strona, "/etc/cr.txt");
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("Y");
  await strona.keyboard.press("Control+s");
  await potwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: plik z samymi CR zostaje z CR", (await licznik()).zapis.tresc === "a\rb\rY", JSON.stringify((await licznik()).zapis.tresc));
  await stub("/_plik", { sciezka: "/etc/mieszany.txt", tresc: "a\r\nb\nc\n" });
  await otworzPlik(strona, "/etc/mieszany.txt");
  wynik("edytor: mieszane zakończenia wierszy mają ostrzeżenie", /mieszane zakończenia wierszy/.test(await komunikatStrony()) && (await strona.locator(".edytor-niezapisane").count()) === 0);
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("d");
  const probyPrzed = (await licznik()).proby;
  await strona.keyboard.press("Control+s");
  await strona.locator(OKNO_ZAPISU + "[open] #file-save-confirm").waitFor({ timeout: 8000 });
  wynik("edytor: mieszane zakończenia: podgląd zapowiada zmianę zakończeń wierszy", /zmieni zakończenia wierszy/.test(await strona.locator(OKNO_ZAPISU).innerText()));
  await strona.locator(OKNO_ZAPISU + " button", { hasText: "Anuluj" }).click();
  await strona.locator(OKNO_ZAPISU + ":not([open])").waitFor({ state: "attached", timeout: 4000 });
  wynik("edytor: mieszane zakończenia: bez potwierdzenia nic nie jest wysyłane", (await licznik()).proby === probyPrzed);
  await strona.keyboard.press("Control+s");
  await potwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: mieszane zakończenia: po potwierdzeniu zapis z LF", (await licznik()).zapis.tresc === "a\nb\nc\nd");

  // Plik krytyczny: ostrzeżenie, potwierdzenie przy zapisie, odmowa walidatora zostawia zmiany w edytorze.
  await stub("/_plik", { sciezka: "/etc/sudoers.d/admin", tresc: "admin ALL=(ALL) NOPASSWD: ALL\n" });
  await otworzPlik(strona, "/etc/sudoers.d/admin");
  wynik("edytor: plik krytyczny ma ostrzeżenie przy otwarciu", /Plik krytyczny dla serwera/.test(await komunikatStrony()));
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("# nowy");
  await strona.keyboard.press("Control+s");
  await strona.locator(OKNO_ZAPISU + "[open] #file-save-confirm").waitFor({ timeout: 8000 });
  const oknoKrytyczne = await strona.locator(OKNO_ZAPISU).innerText();
  wynik("edytor: zapis pliku krytycznego opisuje skutek, ocenia ryzyko jako wysokie i prosi o hasło", /Plik wpływa na działanie serwera/.test(oknoKrytyczne) && /Ryzyko wysokie/.test(oknoKrytyczne) && (await strona.locator("#file-save-password").count()) === 1);
  const przedProba = (await licznik()).proby || 0;
  await strona.locator(OKNO_ZAPISU + " button", { hasText: "Anuluj" }).click();
  await strona.locator(OKNO_ZAPISU + ":not([open])").waitFor({ state: "attached", timeout: 4000 });
  wynik("edytor: anulowanie potwierdzenia niczego nie wysyła", ((await licznik()).proby || 0) === przedProba);
  await strona.keyboard.press("Control+s");
  await potwierdzZapis(strona);
  await strona.waitForFunction(() => /Zapisano/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("edytor: zapis pliku krytycznego po zatwierdzeniu w oknie nie niesie dodatkowego parametru potwierdzenia", (await licznik()).zapis.potwierdzam_plik_krytyczny === undefined && (await licznik()).zapis.haslo_podane === true);
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("BŁĄD");
  await strona.keyboard.press("Control+s");
  await strona.locator(OKNO_ZAPISU + "[open] #file-save-password").fill("haslo-testowe-1234");
  await strona.locator(OKNO_ZAPISU + " #file-save-confirm").click();
  await strona.locator(OKNO_ZAPISU + " .edytor-wielowierszowy").waitFor({ timeout: 8000 });
  const oknoOdmowy = await strona.locator(OKNO_ZAPISU).innerText();
  wynik("edytor: odmowa walidatora pokazuje jego wynik, a zmiany zostają w edytorze", /visudo/.test(oknoOdmowy) && /błąd składni/.test(oknoOdmowy) && /BŁĄD/.test(await trescEdytora(strona)) && (await strona.locator(".edytor-niezapisane").count()) === 1
    && (await strona.locator(OKNO_ZAPISU + " #file-save-again").count()) === 1 && (await strona.locator(OKNO_ZAPISU + " #file-save-confirm").isDisabled()));
  await strona.locator(OKNO_ZAPISU + " button", { hasText: "Anuluj" }).click();
  await strona.locator(OKNO_ZAPISU + ":not([open])").waitFor({ state: "attached", timeout: 4000 });
  await strona.locator("a", { hasText: "Zamknij" }).click();
  await strona.locator("#okno-edytora button", { hasText: "Odrzuć zmiany" }).click();

  // Historia: wyjście po „Wstecz” nie dodaje wpisu, „Dalej” wraca do edytora.
  await przejdz(strona, "#/serwer/danaco-nexus/pliki/" + encodeURIComponent("/etc"));
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await strona.locator(".tabela-plikow tr", { hasText: "hosts" }).locator("a", { hasText: "Edytuj" }).click();
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  const dlugosc = await strona.evaluate(() => history.length);
  await poleEdytora(strona).click();
  await strona.keyboard.type("q");
  await strona.evaluate(() => history.back());
  await strona.locator("#okno-edytora[open]").waitFor({ timeout: 4000 });
  await strona.locator("#okno-edytora button", { hasText: "Odrzuć zmiany" }).click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  wynik("edytor: „Wstecz” i „Odrzuć zmiany” lądują na liście bez nowego wpisu historii", /\/pliki\//.test(decodeURIComponent(await strona.evaluate(() => location.hash))) && (await strona.evaluate(() => history.length)) === dlugosc);
  await strona.evaluate(() => history.forward());
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  wynik("edytor: „Dalej” wraca do edytora bez pytania, treść z serwera", (await strona.locator("#okno-edytora[open]").count()) === 0 && !/q/.test((await trescEdytora(strona)).split("\n")[0].slice(-1)));
  await strona.evaluate(() => history.back());
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await strona.evaluate(() => history.forward());
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  await poleEdytora(strona).click();
  await strona.keyboard.type("z");
  await strona.evaluate(() => history.back());
  await strona.locator("#okno-edytora[open]").waitFor({ timeout: 4000 });
  await strona.locator("#okno-edytora button", { hasText: "Zapisz i wyjdź" }).click();
  await potwierdzZapis(strona);
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  wynik("edytor: „Wstecz” i „Zapisz i wyjdź” też nie dodają wpisu, dwukrotne Wstecz i Dalej działają", (await strona.evaluate(() => history.length)) === dlugosc && /z/.test((await licznik()).zapis.tresc));
  await strona.evaluate(() => history.forward());
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  wynik("edytor: po zapisie „Dalej” otwiera zapisany plik", /z/.test(await trescEdytora(strona)));

  // Szkic na telefon: przy ukryciu karty zmiany idą do sessionStorage i wracają po ponownym otwarciu.
  await stub("/_plik", { sciezka: "/etc/szkic.txt", tresc: "pierwotna\n" });
  await otworzPlik(strona, "/etc/szkic.txt");
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+End");
  await strona.keyboard.type("moj szkic");
  await strona.evaluate(() => { Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true }); document.dispatchEvent(new Event("visibilitychange")); });
  await przeladujZPamieciaKarty(strona);
  await naZywo(strona);
  await strona.locator("button", { hasText: "Przywróć szkic" }).waitFor({ timeout: 10000 });
  wynik("edytor: po ponownym otwarciu pliku strona proponuje przywrócenie szkicu", /niezapisane zmiany z poprzedniego otwarcia/.test(await komunikatStrony()) && !/zmienił się na serwerze/.test(await komunikatStrony()));
  await strona.locator("button", { hasText: "Przywróć szkic" }).click();
  wynik("edytor: przywrócony szkic wraca do edytora jako niezapisana zmiana", /moj szkic/.test(await trescEdytora(strona)) && (await strona.locator(".edytor-niezapisane").count()) === 1 && (await strona.locator("button", { hasText: "Przywróć szkic" }).count()) === 0);
  await strona.evaluate(() => { Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true }); document.dispatchEvent(new Event("visibilitychange")); });
  await stub("/_plik", { sciezka: "/etc/szkic.txt", tresc: "ktos zmienil\n" });
  await przeladujZPamieciaKarty(strona);
  await naZywo(strona);
  await strona.locator("button", { hasText: "Przywróć szkic" }).waitFor({ timeout: 10000 });
  wynik("edytor: szkic starszy od wersji pliku ostrzega o zmianie na serwerze", /zmienił się na serwerze od zapisania szkicu/.test(await komunikatStrony()));
  await strona.locator("button", { hasText: "Przywróć szkic" }).click();
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+s");
  await strona.locator(OKNO_ZAPISU + " #file-save-compare").waitFor({ timeout: 8000 });
  wynik("edytor: zapis przywróconego szkicu starszej wersji zgłasza konflikt", /zmienił się na serwerze/.test(await strona.locator(OKNO_ZAPISU).innerText()));
  await strona.locator(OKNO_ZAPISU + " button", { hasText: "Wczytaj wersję z serwera" }).click();
  await strona.waitForFunction(() => /Wczytano wersję z serwera/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  await przeladujZPamieciaKarty(strona);
  await naZywo(strona);
  await poleEdytora(strona).waitFor({ timeout: 8000 });
  wynik("edytor: po zapisie lub wczytaniu wersji szkic nie wraca", (await strona.locator("button", { hasText: "Przywróć szkic" }).count()) === 0);
  wynik("edytor (poprawki): brak błędów skryptu i naruszeń polityki treści", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszEdytoraWTelefonie(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc: 400, wysokosc: 800 });
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus"));
  await naZywo(strona);
  await otworzPlik(strona, "/etc/hosts");
  await poleEdytora(strona).click();
  await strona.keyboard.press("Control+h");
  const szerPanelu = await strona.locator(".cm-panel.cm-search").evaluate((p) => p.getBoundingClientRect().width);
  const szerPola = await strona.locator(".cm-search input[name=search]").evaluate((p) => p.getBoundingClientRect().width);
  const wysokosc = await strona.locator(".cm-panel.cm-search").evaluate((p) => p.getBoundingClientRect().height);
  wynik("edytor w telefonie: pola szukaj i zamień na całą szerokość panelu", szerPola > szerPanelu * 0.8, `${szerPola} z ${szerPanelu}`);
  wynik("edytor w telefonie: panel szukaj i zamień zajmuje niewiele miejsca", wysokosc < 230, String(wysokosc));
  const szerokosci = await strona.evaluate(() => ({ strona: document.documentElement.scrollWidth, okno: document.documentElement.clientWidth }));
  wynik("edytor w telefonie: strona nie przewija się poziomo", szerokosci.strona <= szerokosci.okno, JSON.stringify(szerokosci));
  wynik("edytor w telefonie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  await kontekst.close();
}

/* ---------- Poczta: domeny, konta, skrzynki, przekazywanie (klocki data-table, filter-list, form, confirm, Resource, detail-panel; selektory po atrybutach data-*) ---------- */

// Sprawdza treść strony (#widok), bez nagłówka z miernikiem połączenia, który przy „Dane nieaktualne” wystaje poza ekran telefonu niezależnie od poczty.
const bezPoziomegoPrzewijania = (strona) => strona.evaluate(() => { const w = document.querySelector("#widok"); return w.scrollWidth <= w.clientWidth + 1 && w.getBoundingClientRect().right <= document.documentElement.clientWidth + 1; });
const WIERSZ_POCZTY = (id) => `tr[data-row="${id}"]`;
const OKNO_POTWIERDZENIA = "#okno-potwierdzenia[open]";
// Zrzuty widoków Poczty (cały widok, nie tylko ekran) do katalogu z DANACO_ZRZUTY.
async function zrzutPoczty(strona, nazwa) {
  const katalogZrzutow = process.env.DANACO_ZRZUTY || null;
  if (!katalogZrzutow) return;
  fs.mkdirSync(katalogZrzutow, { recursive: true });
  await strona.screenshot({ path: path.join(katalogZrzutow, "poczta-" + nazwa + ".png"), fullPage: true });
}
async function czekajNaTekstPoczty(strona, wzor) {
  try {
    await strona.waitForFunction((w) => new RegExp(w).test(document.querySelector("#widok").textContent), wzor.source, { timeout: 8000 });
  } catch (blad) {
    console.log("OCZEKIWANO " + wzor + "; STRONA: " + (await widokTekst(strona)).slice(0, 700));
    throw blad;
  }
}
// Powiadomienia (toasty) po zmianie: tekst z kontenera #powiadomienia.
async function czekajNaPowiadomienie(strona, wzor) {
  try {
    await strona.waitForFunction((w) => new RegExp(w).test(document.querySelector("#powiadomienia").textContent), wzor.source, { timeout: 8000 });
  } catch (blad) {
    console.log("OCZEKIWANO POWIADOMIENIA " + wzor + "; JEST: " + (await strona.locator("#powiadomienia").innerText()).slice(0, 400));
    throw blad;
  }
}
async function wejdzDoPoczty(strona, trasa) {
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  await przejdz(strona, trasa || "#/poczta");
  await strona.waitForFunction(() => !document.querySelector('#widok [data-stan-zasobu="loading"]'), null, { timeout: 8000 }).catch(() => {});
}
// Okno potwierdzenia: czeka na otwarcie, zwraca jego tekst; `potwierdz` klika czasownik, `anuluj` rezygnuje.
async function oknoPotwierdzenia(strona) {
  await strona.locator(OKNO_POTWIERDZENIA).waitFor({ timeout: 8000 });
  return (await strona.locator(OKNO_POTWIERDZENIA).innerText()).replace(/\s+/g, " ");
}
const potwierdzOkno = async (strona) => { await strona.locator(OKNO_POTWIERDZENIA + ' [data-akcja="confirm"]').click(); };
const anulujOkno = async (strona) => { await strona.locator(OKNO_POTWIERDZENIA + ' [data-akcja="confirm-cancel"]').click(); await strona.locator("#okno-potwierdzenia:not([open])").waitFor({ state: "attached", timeout: 5000 }); };
async function czekajNaZamknieciePotwierdzenia(strona) {
  await strona.locator("#okno-potwierdzenia:not([open])").waitFor({ state: "attached", timeout: 8000 });
}
const wywolaniaPoczty = async (operacja) => ((await licznik()).poczta || []).filter((w) => w.adres === "/api/poczta/" + operacja);
const tabelaPoczty = (strona, klucz) => strona.locator(`[data-table="${klucz}"]`);
const wierszeTabeli = (strona, klucz) => strona.locator(`[data-table="${klucz}"] tbody tr[data-row]`);
const polePoczty = (strona, formularz, pole) => strona.locator(`[data-form^="${formularz}"] [data-pole="${pole}"]`);
async function wypelnijPole(strona, formularz, pole, wartosc) {
  const kontrolka = polePoczty(strona, formularz, pole).locator("input, select, textarea").first();
  if ((await kontrolka.evaluate((el) => el.tagName)) === "SELECT") await kontrolka.selectOption(wartosc); else await kontrolka.fill(wartosc);
}
// „Zastosuj” bez zmian ma aria-disabled (podpowiedź „Brak zmian…”), ale nadal sprawdza pola, więc klik wymuszony pokazuje błędy wymaganych pól.
const zastosujFormularz = (strona, formularz) => strona.locator(`[data-form-actions^="${formularz}"] [data-akcja="apply"]`).click({ force: true });
const zaznaczWiersz = (strona, klucz, id) => strona.locator(`[data-table="${klucz}"] ${WIERSZ_POCZTY(id)} [data-akcja="table-select"]`).check();
const menuWiersza = async (strona, klucz, id, pozycja) => {
  await strona.locator(`[data-table="${klucz}"] ${WIERSZ_POCZTY(id)} [data-akcja="more"]`).click();
  await strona.locator(`[data-table="${klucz}"] ${WIERSZ_POCZTY(id)} [data-akcja="${pozycja}"]`).click();
};
const menuStrony = async (strona, pozycja) => {
  await strona.locator('.naglowek-strony-akcje [data-akcja="more"]').click();
  await strona.locator(`.naglowek-strony-akcje [data-akcja="${pozycja}"]`).click();
};

async function scenariuszPoczty(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  await strona.locator('#nawigacja-glowna a[data-temat="office"]').click();
  await czekajNaTytul(strona, /^Poczta$/);
  await tabelaPoczty(strona, "mail-accounts").waitFor({ timeout: 8000 });
  const tekst = await strona.locator("#widok").textContent();
  wynik("poczta: lista kont z rozmiarem, limitem i aliasami", /danaco-group\.pl/.test(tekst) && /support@danaco-core\.pl/.test(tekst) && /4,5\sMiB z 5\sMiB\s\(90%\)/.test(tekst) && /1\salias/.test(tekst), tekst.replace(/\s+/g, " ").slice(-700));
  wynik("poczta: konto administracyjne i prawie pełna skrzynka są oznaczone", /Administrator/.test(tekst) && /Prawie pełne/.test(tekst));
  wynik("poczta: zakładka Biuro w nawigacji jest bieżąca", /biuro/i.test(await strona.locator('#nawigacja-glowna a[aria-current="page"]').innerText()));
  wynik("poczta: wiersze kont i licznik „N z M”", (await wierszeTabeli(strona, "mail-accounts").count()) === 4 && (await strona.locator('[data-filter-list="mail-accounts"] [data-licznik]').getAttribute("data-licznik")) === "4/4");
  const kartyStrony = async () => (await strona.locator(".page-tabs-tab").allInnerTexts()).map((t) => t.replace(/\s+/g, "")).join("|");
  wynik("poczta: karty Konta, Domeny i Przekazywanie z licznikami, domyślna Konta", (await doczekaj(async () => (await kartyStrony()) === "Konta4|Domeny3|Przekazywanie1")) && (await strona.locator('.page-tabs-tab[aria-current="page"]').getAttribute("data-karta")) === "konta", await kartyStrony());
  wynik("poczta: podtytuł podsumowuje domeny, konta i zajęte miejsce", /3 domeny · 4 konta · zajęte/.test(await strona.locator("#widok .naglowek-strony").innerText()));
  await zrzutPoczty(strona, "konta-1366");

  // szukanie i filtry (stan w adresie)
  const szukaj = strona.locator('[data-filter-list="mail-accounts"] [data-akcja="list-search"]');
  await szukaj.fill("postmaster");
  wynik("poczta: szukanie znajduje konto po aliasie i chowa pozostałe", (await wierszeTabeli(strona, "mail-accounts").count()) === 1 && /dariusz@danaco-group\.pl/.test(await widokTekst(strona)) && /q=postmaster/.test(await strona.evaluate(() => location.hash)));
  await szukaj.fill("nie-ma-takiego");
  wynik("poczta: brak wyników szukania ma komunikat i „Wyczyść”", /Nic nie pasuje do filtrów/.test(await widokTekst(strona)) && (await strona.locator('[data-akcja="list-clear"]').count()) >= 1);
  await strona.locator('[data-filter-list="mail-accounts"] .filter-list-toolbar [data-akcja="list-clear"]').click();
  wynik("poczta: „Wyczyść” przywraca wszystkie konta", (await wierszeTabeli(strona, "mail-accounts").count()) === 4 && !/q=/.test(await strona.evaluate(() => location.hash)));
  await strona.locator('[data-filter="stan.prawie-pelne"]').click();
  wynik("poczta: filtr stanu „Prawie pełne” zostawia jedno konto", (await wierszeTabeli(strona, "mail-accounts").count()) === 1 && /f=stan\.prawie-pelne/.test(await strona.evaluate(() => location.hash)));
  await strona.locator('[data-filter="stan.prawie-pelne"]').click();
  await strona.locator('[data-filter="domena.b"]').click();
  wynik("poczta: filtr domeny zostawia konta jednej domeny", (await wierszeTabeli(strona, "mail-accounts").count()) === 3);
  await strona.locator('[data-filter="rozmiar.do-1-gib"]').click();
  wynik("poczta: filtr rozmiaru łączy się z filtrem domeny („i”)", (await wierszeTabeli(strona, "mail-accounts").count()) === 1 && /dariusz/.test(await widokTekst(strona)));
  await strona.locator('[data-filter-list="mail-accounts"] .filter-list-toolbar [data-akcja="list-clear"]').click();
  await strona.locator('[data-table="mail-accounts"] th button[data-kolumna="size"]').click();
  await strona.locator('[data-table="mail-accounts"] th button[data-kolumna="size"]').click();
  wynik("poczta: sortowanie malejąco po zajętym miejscu zapisane w adresie", /sort=-size/.test(await strona.evaluate(() => location.hash)) && (await wierszeTabeli(strona, "mail-accounts").first().getAttribute("data-row")) === "k");

  // rozwijany wiersz
  await strona.locator(`[data-table="mail-accounts"] ${WIERSZ_POCZTY("k")} [data-akcja="table-toggle"]`).click();
  await strona.locator('[data-table="mail-accounts"] [data-detail="k"]').waitFor({ timeout: 5000 });
  wynik("poczta: wiersz konta rozwija aliasy w miejscu (?row=)", /postmaster@danaco-core\.pl/.test(await strona.locator('[data-table="mail-accounts"] [data-detail="k"]').innerText()) && /row=k/.test(await strona.evaluate(() => location.hash)));
  await strona.locator(`[data-table="mail-accounts"] ${WIERSZ_POCZTY("k")} [data-akcja="table-toggle"]`).click();

  // działania zbiorcze: jedno okno, administrator pominięty
  await zaznaczWiersz(strona, "mail-accounts", "a");
  await zaznaczWiersz(strona, "mail-accounts", "f");
  await zaznaczWiersz(strona, "mail-accounts", "k");
  wynik("poczta: pasek zbiorczy pokazuje liczbę zaznaczonych kont", /Zaznaczone: 3/.test(await strona.locator("[data-zaznaczone]").innerText()));
  await strona.locator('[data-akcja="mail-bulk-disable"]').click();
  let okno = await oknoPotwierdzenia(strona);
  wynik("poczta: wyłączenie zbiorcze to jedno okno z kontami i pominiętym administratorem", /Wyłączyć konta \(2\)\?/.test(okno) && /noreply@danaco-group\.pl/.test(okno) && /dariusz@danaco-group\.pl/.test(okno) && /Pominięte\s*admin@danaco-group\.pl \(konto administracyjne\)/.test(okno) && (await strona.locator(OKNO_POTWIERDZENIA).count()) === 1, okno.slice(0, 300));
  await anulujOkno(strona);
  wynik("poczta: anulowanie nie zmienia żadnego konta", (await wywolaniaPoczty("konto-wlacz")).length === 0);
  await strona.locator('[data-akcja="mail-bulk-disable"]').click();
  await oknoPotwierdzenia(strona);
  await potwierdzOkno(strona);
  await czekajNaZamknieciePotwierdzenia(strona);
  await czekajNaPowiadomienie(strona, /Wyłączono 2 konta/);
  const wylaczenia = await wywolaniaPoczty("konto-wlacz");
  wynik("poczta: potwierdzone wyłączenie wysyła po jednej zmianie na konto, bez administratora", wylaczenia.length === 2 && wylaczenia.every((w) => w.cialo.wlaczone === false && w.cialo.id !== "a"), JSON.stringify(wylaczenia.map((w) => w.cialo)));
  wynik("poczta: wyłączone konta mają stan „Wyłączone” po odświeżeniu listy", await doczekaj(async () => (await strona.locator('[data-table="mail-accounts"] tbody tr', { hasText: "Wyłączone" }).count()) === 2));
  await strona.locator('[data-filter="stan.wylaczone"]').click();
  wynik("poczta: filtr „Wyłączone” pokazuje dwa konta", (await wierszeTabeli(strona, "mail-accounts").count()) === 2);
  await strona.locator('[data-akcja="table-select-all"]').check();
  await strona.locator('[data-akcja="mail-bulk-enable"]').click();
  okno = await oknoPotwierdzenia(strona);
  wynik("poczta: włączenie zbiorcze zaznaczonych kont", /Włączyć konta \(2\)\?/.test(okno), okno.slice(0, 200));
  await potwierdzOkno(strona);
  await czekajNaZamknieciePotwierdzenia(strona);
  wynik("poczta: włączenie zbiorcze wysyła dwie zmiany", await doczekaj(async () => (await wywolaniaPoczty("konto-wlacz")).filter((w) => w.cialo.wlaczone === true).length === 2));
  await strona.locator('[data-filter-list="mail-accounts"] .filter-list-toolbar [data-akcja="list-clear"]').click();
  await strona.locator('[data-akcja="table-clear-selection"]').click();
  wynik("poczta: „Odznacz” czyści zaznaczenie i pasek zbiorczy znika", (await strona.locator("[data-zaznaczone]").count()) === 0);
  await zaznaczWiersz(strona, "mail-accounts", "f");
  await strona.locator('[data-akcja="mail-bulk-delete"]').click();
  okno = await oknoPotwierdzenia(strona);
  wynik("poczta: usunięcie zbiorcze ma czerwony przycisk i pokazuje ryzyko oraz brak cofnięcia", /Usunąć konta \(1\)\?/.test(okno) && /Ryzyko/i.test(okno) && /Czy da się cofnąć\s*Nie/i.test(okno) && (await strona.locator(OKNO_POTWIERDZENIA + ' [data-akcja="confirm"]').getAttribute("class")).includes("przycisk-niebezpieczny"), okno.slice(0, 300));
  wynik("poczta: samo otwarcie okna niczego nie usuwa", !((await licznik()).pocztaUsuniecia || []).length);
  await anulujOkno(strona);

  // pojedyncze konto z menu wiersza
  await menuWiersza(strona, "mail-accounts", "j", "toggle");
  okno = await oknoPotwierdzenia(strona);
  wynik("poczta: wyłączenie jednego konta z menu wiersza przez okno potwierdzenia", /Wyłączyć konto\?/.test(okno) && /support@danaco-core\.pl/.test(okno));
  await anulujOkno(strona);
  await strona.locator(`[data-table="mail-accounts"] ${WIERSZ_POCZTY("a")} [data-akcja="more"]`).click();
  wynik("poczta: konto administracyjne ma w menu wiersza zablokowane zmiany (zmienia się je na jego stronie)", (await strona.locator(`[data-table="mail-accounts"] ${WIERSZ_POCZTY("a")} [data-akcja="delete"]`).getAttribute("aria-disabled")) === "true");
  await strona.keyboard.press("Escape");

  // nowe konto: formularz, walidacja, błędy usługi w oknie, jednorazowe hasło
  await strona.locator('.naglowek-strony-akcje [data-akcja="add-account"]').click();
  await strona.locator('[data-form^="mail-new-account"]').waitFor({ timeout: 5000 });
  wynik("poczta: otwarcie formularza przenosi fokus na nazwę konta", await strona.evaluate(() => document.activeElement && document.activeElement.closest('[data-pole="name"]') !== null));
  wynik("poczta: pole hasła jest ukryte, a przycisk pokazuje i chowa wpisywany tekst", (await polePoczty(strona, "mail-new-account", "password").locator("input").getAttribute("type")) === "password");
  // Pole nazwy traci fokus przy kliknięciu i pokazuje błąd „wymagane”, co przesuwa przycisk między naciśnięciem a puszczeniem myszy; sprawdzamy więc samo przełączenie (klik programowy).
  const przelaczHaslo = () => strona.evaluate(() => document.querySelector('[data-akcja="mail-reveal"]').click());
  await przelaczHaslo();
  wynik("poczta: po „Pokaż hasło” pole jest jawne, a przycisk zmienia nazwę", (await polePoczty(strona, "mail-new-account", "password").locator("input").getAttribute("type")) === "text" && (await strona.locator('[data-akcja="mail-reveal"]').textContent()) === "Ukryj hasło");
  await przelaczHaslo();
  await zastosujFormularz(strona, "mail-new-account");
  wynik("poczta: pusta nazwa konta jest zgłoszona przy polu, bez okna", /To pole jest wymagane/.test(await polePoczty(strona, "mail-new-account", "name").innerText()) && (await strona.locator(OKNO_POTWIERDZENIA).count()) === 0);
  await wypelnijPole(strona, "mail-new-account", "name", "Zły Adres");
  await wypelnijPole(strona, "mail-new-account", "domain", "c");
  await wypelnijPole(strona, "mail-new-account", "password", "krótkie");
  await zastosujFormularz(strona, "mail-new-account");
  wynik("poczta: za krótkie hasło jest odrzucone na stronie (12 do 128 znaków)", /od 12 do 128/.test(await polePoczty(strona, "mail-new-account", "password").innerText()));
  await wypelnijPole(strona, "mail-new-account", "password", "");
  await zastosujFormularz(strona, "mail-new-account");
  okno = await oknoPotwierdzenia(strona);
  wynik("poczta: zapis pokazuje podgląd „było → będzie” z hasłem ukrytym", /Utworzyć konto\?/.test(okno) && /Nazwa przed @/.test(okno) && /Zły Adres/.test(okno) && !/krótkie/.test(okno), okno.slice(0, 300));
  await potwierdzOkno(strona);
  await strona.locator(OKNO_POTWIERDZENIA + ' [data-confirm="error"]').waitFor({ timeout: 8000 });
  wynik("poczta: błąd nazwy z usługi zostaje w oknie potwierdzenia", /małe litery, cyfry/.test(await strona.locator(OKNO_POTWIERDZENIA + ' [data-confirm="error"]').innerText()));
  await anulujOkno(strona);
  await wypelnijPole(strona, "mail-new-account", "name", "support");
  await zastosujFormularz(strona, "mail-new-account");
  await oknoPotwierdzenia(strona);
  await potwierdzOkno(strona);
  await strona.locator(OKNO_POTWIERDZENIA + ' [data-confirm="error"]').waitFor({ timeout: 8000 });
  wynik("poczta: zajęty adres jest zgłoszony w oknie", /jest już zajęty/.test(await strona.locator(OKNO_POTWIERDZENIA + ' [data-confirm="error"]').innerText()));
  await anulujOkno(strona);
  await wypelnijPole(strona, "mail-new-account", "name", "nowe.konto");
  await wypelnijPole(strona, "mail-new-account", "description", "Konto próbne");
  await wypelnijPole(strona, "mail-new-account", "limit", "25");
  await zastosujFormularz(strona, "mail-new-account");
  await oknoPotwierdzenia(strona);
  await potwierdzOkno(strona);
  await strona.locator('[data-mail-password="value"]').waitFor({ timeout: 8000 });
  const haslo = await strona.locator('[data-mail-password="value"]').inputValue();
  const wywolanie = (await wywolaniaPoczty("konto-utworz")).pop().cialo;
  wynik("poczta: nowe konto pokazuje wygenerowane hasło do skopiowania i nie wysyła hasła, gdy go nie wpisano", /^ProbneHaslo/.test(haslo) && wywolanie.haslo === null && wywolanie.limit_b === 26214400 && wywolanie.domena_id === "c" && wywolanie.nazwa === "nowe.konto", JSON.stringify(wywolanie));
  wynik("poczta: nowe konto jest na liście, a formularz zniknął", (await doczekaj(async () => /nowe\.konto@danaco-core\.pl/.test(await tabelaPoczty(strona, "mail-accounts").textContent()))) && (await strona.locator('[data-form^="mail-new-account"]').count()) === 0);
  await zrzutPoczty(strona, "haslo-jednorazowe");
  await strona.locator('[data-section="mail-password"] button', { hasText: "Kopiuj" }).click();
  await strona.waitForFunction(() => /Skopiowano|ręcznie/.test(document.querySelector('[data-section="mail-password"]').textContent), null, { timeout: 5000 });
  wynik("poczta: przycisk kopiowania hasła reaguje", true);
  await strona.locator('[data-akcja="mail-password-done"]').click();
  wynik("poczta: hasło znika ze strony po zamknięciu i nie zostaje w drzewie DOM", (await strona.locator('[data-mail-password="value"]').count()) === 0 && !(await strona.content()).includes(haslo));
  // formularz zamykany bez zapisu pyta o zgodę, gdy ma wpisane dane
  await strona.locator('.naglowek-strony-akcje [data-akcja="add-account"]').click();
  await wypelnijPole(strona, "mail-new-account", "name", "tymczasowe");
  await strona.locator('[data-akcja="mail-form-close"]').click();
  okno = await oknoPotwierdzenia(strona);
  wynik("poczta: zamknięcie formularza z wpisanymi danymi pyta o zgodę", /Odrzucić wpisane dane\?/.test(okno));
  await potwierdzOkno(strona);
  await czekajNaZamknieciePotwierdzenia(strona);
  wynik("poczta: po odrzuceniu formularz znika", (await strona.locator('[data-form^="mail-new-account"]').count()) === 0);
  wynik("poczta: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  // Karta Domeny ma osobną funkcję scenariusza, uruchamianą tu na świeżym stanie próbnym (lista scenariuszy w pliku zostaje bez zmian).
  await stub("/_scenariusz", { poczta: null });
  await scenariuszDomenPoczty(przegladarka);
}

async function scenariuszDomenPoczty(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await wejdzDoPoczty(strona, "#/poczta?karta=domeny");
  await tabelaPoczty(strona, "mail-domains").waitFor({ timeout: 8000 });
  const tekst = await tabelaPoczty(strona, "mail-domains").textContent();
  wynik("domeny: lista domen z liczbą kont, miejscem i stanem", /danaco-group\.pl/.test(tekst) && /pusta\.pl/.test(tekst) && /Włączona/.test(tekst) && (await wierszeTabeli(strona, "mail-domains").count()) === 3, tekst.replace(/\s+/g, " ").slice(0, 300));
  wynik("domeny: karta Domeny jest bieżąca, tytuł strony ją nazywa", (await strona.locator('.page-tabs-tab[aria-current="page"]').getAttribute("data-karta")) === "domeny" && /Poczta · Domeny/.test(await strona.title()));
  await strona.locator('[data-filter="konta.puste"]').click();
  wynik("domeny: filtr „Bez kont” zostawia domenę pusta.pl", (await wierszeTabeli(strona, "mail-domains").count()) === 1 && /pusta\.pl/.test(await widokTekst(strona)));
  await strona.locator('[data-filter-list="mail-domains"] .filter-list-toolbar [data-akcja="list-clear"]').click();
  await strona.locator('[data-filter="stan.wlaczona"]').click();
  wynik("domeny: filtr stanu „Włączona” pokazuje wszystkie trzy domeny, „Wyłączona” ma licznik 0", (await wierszeTabeli(strona, "mail-domains").count()) === 3 && /Wyłączona \(0\)/.test(await strona.locator('[data-filter-list="mail-domains"]').innerText()));
  await strona.locator('[data-filter-list="mail-domains"] .filter-list-toolbar [data-akcja="list-clear"]').click();
  await zrzutPoczty(strona, "domeny-1366");

  // menu wiersza: konta domeny i dodanie konta w tej domenie
  await strona.locator(`[data-table="mail-domains"] ${WIERSZ_POCZTY("b")} [data-akcja="more"]`).click();
  wynik("domeny: domena z kontami ma zablokowane usuwanie z powodem w menu", (await strona.locator(`[data-table="mail-domains"] ${WIERSZ_POCZTY("b")} [data-akcja="delete"]`).getAttribute("aria-disabled")) === "true");
  await strona.locator(`[data-table="mail-domains"] ${WIERSZ_POCZTY("b")} [data-akcja="accounts"]`).click();
  await tabelaPoczty(strona, "mail-accounts").waitFor({ timeout: 8000 });
  wynik("domeny: „Pokaż konta” otwiera listę kont z filtrem domeny", /f=domena\.b/.test(await strona.evaluate(() => location.hash)) && (await wierszeTabeli(strona, "mail-accounts").count()) === 3);
  await przejdz(strona, "#/poczta?karta=domeny");
  await tabelaPoczty(strona, "mail-domains").waitFor({ timeout: 8000 });
  await menuWiersza(strona, "mail-domains", "c", "add-account");
  await strona.locator('[data-form^="mail-new-account"]').waitFor({ timeout: 5000 });
  wynik("domeny: „Dodaj konto…” z domeny otwiera formularz na karcie Konta z tą domeną", (await polePoczty(strona, "mail-new-account", "domain").locator("select").inputValue()) === "c" && (await strona.locator('.page-tabs-tab[aria-current="page"]').getAttribute("data-karta")) === "konta");
  await strona.locator('[data-akcja="mail-form-close"]').click();
  await przejdz(strona, "#/poczta?karta=domeny");
  await tabelaPoczty(strona, "mail-domains").waitFor({ timeout: 8000 });

  // nowa domena
  await strona.locator('.naglowek-strony-akcje [data-akcja="add-domain"]').click();
  await strona.locator('[data-form^="mail-new-domain"]').waitFor({ timeout: 5000 });
  await wypelnijPole(strona, "mail-new-domain", "name", "zła domena");
  await zastosujFormularz(strona, "mail-new-domain");
  wynik("domeny: niepoprawna nazwa domeny jest zgłoszona przy polu, bez okna", /np\. przyklad\.pl/.test(await polePoczty(strona, "mail-new-domain", "name").innerText()) && (await strona.locator(OKNO_POTWIERDZENIA).count()) === 0);
  await wypelnijPole(strona, "mail-new-domain", "name", "przyklad.pl");
  await zastosujFormularz(strona, "mail-new-domain");
  const okno = await oknoPotwierdzenia(strona);
  wynik("domeny: zapis nowej domeny pokazuje podgląd i potwierdzenie", /Dodać domenę\?/.test(okno) && /przyklad\.pl/.test(okno), okno.slice(0, 250));
  await potwierdzOkno(strona);
  await czekajNaTytul(strona, /^przyklad\.pl$/);
  await czekajNaTekstPoczty(strona, /Serwer pocztowy nie podaje rekordów: MX, SPF, DKIM, DMARC/);
  wynik("domeny: dodana domena otwiera swoją stronę z informacją o brakujących rekordach", true);
  await czekajNaPowiadomienie(strona, /Domena dodana/);
  await zrzutPoczty(strona, "domena-pusta");
  await menuStrony(strona, "delete-domain");
  const oknoUsuniecia = await oknoPotwierdzenia(strona);
  wynik("domeny: usunięcie domeny pokazuje ostrzeżenie w oknie, bez pola do wpisywania nazwy", /Usunąć domenę\?/.test(oknoUsuniecia) && (await strona.locator(OKNO_POTWIERDZENIA + " input").count()) === 0 && /Czy da się cofnąć/i.test(oknoUsuniecia), oknoUsuniecia.slice(0, 250));
  wynik("domeny: samo otwarcie okna niczego nie usuwa", !((await licznik()).pocztaUsuniecia || []).length);
  await potwierdzOkno(strona);
  await czekajNaTytul(strona, /^Poczta/);
  await czekajNaPowiadomienie(strona, /Usunięto domenę przyklad\.pl/);
  wynik("domeny: po usunięciu wraca lista domen bez tej domeny", await doczekaj(async () => !/przyklad\.pl/.test(await tabelaPoczty(strona, "mail-domains").textContent())) && /karta=domeny/.test(await strona.evaluate(() => location.hash)));

  // działania zbiorcze: domena z kontami jest pominięta
  await zaznaczWiersz(strona, "mail-domains", "b");
  await zaznaczWiersz(strona, "mail-domains", "e");
  await strona.locator('[data-akcja="mail-bulk-delete-domains"]').click();
  const oknoZbiorcze = await oknoPotwierdzenia(strona);
  wynik("domeny: usunięcie zbiorcze to jedno okno, domena z kontami jest pominięta", /Usunąć domeny \(1\)\?/.test(oknoZbiorcze) && /pusta\.pl/.test(oknoZbiorcze) && /Pominięte\s*danaco-group\.pl \(ma jeszcze 3 konta\)/.test(oknoZbiorcze), oknoZbiorcze.slice(0, 300));
  await potwierdzOkno(strona);
  await czekajNaZamknieciePotwierdzenia(strona);
  await czekajNaPowiadomienie(strona, /Usunięto 1 domenę/);
  const usuniete = await wywolaniaPoczty("domena-usun");
  wynik("domeny: zbiorcze usunięcie wysyła tylko pustą domenę", usuniete.length === 2 && usuniete[1].cialo.id === "e", JSON.stringify(usuniete.map((w) => w.cialo)));

  // strona domeny z rekordami DNS
  await przejdz(strona, "#/poczta/domena/c");
  await tabelaPoczty(strona, "mail-dns").waitFor({ timeout: 8000 });
  const dns = await widokTekst(strona);
  wynik("domeny: strona domeny pokazuje MX, SPF, DKIM i DMARC do ustawienia u dostawcy", /10 mail\.danaco-group\.pl\./.test(dns) && /v=spf1 mx -all/.test(dns) && /_domainkey\.danaco-core\.pl/.test(dns) && /v=DMARC1/.test(dns), dns.replace(/\s+/g, " ").slice(0, 300));
  wynik("domeny: rekordy DNS mają filtr rodzaju z licznikami", (await strona.locator('[data-filter-list="mail-dns"] [data-filter^="rodzaj."]').count()) === 5);
  await strona.locator('[data-filter="rodzaj.spf"]').click();
  wynik("domeny: filtr rodzaju zostawia rekord SPF", (await wierszeTabeli(strona, "mail-dns").count()) === 1);
  wynik("domeny: domena z kontami nie ma aktywnego usuwania, powód w menu", (await (async () => { await strona.locator('.naglowek-strony-akcje [data-akcja="more"]').click(); return strona.locator('.naglowek-strony-akcje [data-akcja="delete-domain"]').getAttribute("aria-disabled"); })()) === "true");
  await strona.keyboard.press("Escape");
  await strona.locator('[data-table="mail-dns"] button', { hasText: "Kopiuj" }).first().click();
  await zrzutPoczty(strona, "domena-dns");
  wynik("domeny: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszKontaPoczty(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await wejdzDoPoczty(strona, "#/poczta/konto/j");
  await czekajNaTytul(strona, /^support@danaco-core\.pl$/);
  const tekst = await widokTekst(strona);
  wynik("konto poczty: rozmiar, limit i stan", /4,5 MiB/.test(tekst) && /z 5\sMiB/.test(tekst) && /Prawie pełne/.test(tekst), tekst.replace(/\s+/g, " ").slice(0, 200));
  wynik("konto poczty: Wstecz ze szkieletu i karty Ustawienia, Aliasy", (await strona.locator('[data-akcja="back"]').count()) === 1 && (await strona.locator(".page-tabs-tab").allInnerTexts()).map((t) => t.replace(/\s+/g, "")).join("|") === "Ustawienia|Aliasy0");
  await zrzutPoczty(strona, "konto-1366");

  // limit i hasło w jednym formularzu
  wynik("konto poczty: limit w formularzu to bieżąca wartość w MiB", (await polePoczty(strona, "mail-settings-j", "limit").locator("input").inputValue()) === "5");
  await wypelnijPole(strona, "mail-settings", "limit", "abc");
  await zastosujFormularz(strona, "mail-settings");
  wynik("konto poczty: limit niebędący liczbą jest odrzucony przy polu, bez okna", /Podaj liczbę/.test(await polePoczty(strona, "mail-settings", "limit").innerText()) && (await strona.locator(OKNO_POTWIERDZENIA).count()) === 0);
  await wypelnijPole(strona, "mail-settings", "limit", "10");
  wynik("konto poczty: licznik zmian i przywracanie wartości", /1 zmiana/.test(await strona.locator("[data-form-actions] [data-zmiany]").innerText()));
  await zastosujFormularz(strona, "mail-settings");
  let okno = await oknoPotwierdzenia(strona);
  wynik("konto poczty: zmiana limitu pokazuje podgląd „było → będzie”", /Zapisać ustawienia konta\?/.test(okno) && /Limit \(MiB\)\s*było: 5\s*→\s*będzie: 10/.test(okno), okno.slice(0, 300));
  await potwierdzOkno(strona);
  await czekajNaZamknieciePotwierdzenia(strona);
  await czekajNaPowiadomienie(strona, /Ustawienia konta zapisane/);
  wynik("konto poczty: zmiana limitu", (await wywolaniaPoczty("konto-limit")).pop().cialo.limit_b === 10485760);
  await wypelnijPole(strona, "mail-settings", "limit", "");
  await zastosujFormularz(strona, "mail-settings");
  await oknoPotwierdzenia(strona);
  await potwierdzOkno(strona);
  await czekajNaZamknieciePotwierdzenia(strona);
  wynik("konto poczty: zdjęcie limitu (puste pole)", (await wywolaniaPoczty("konto-limit")).pop().cialo.limit_b === null && await doczekaj(async () => !/ z 10\sMiB/.test(await widokTekst(strona))));
  await wypelnijPole(strona, "mail-settings", "password", "krótkie");
  await zastosujFormularz(strona, "mail-settings");
  wynik("konto poczty: za krótkie hasło jest odrzucone na stronie", /od 12 do 128/.test(await polePoczty(strona, "mail-settings", "password").innerText()) && (await strona.locator(OKNO_POTWIERDZENIA).count()) === 0);
  await wypelnijPole(strona, "mail-settings", "password", "Wlasne-Haslo-12345");
  await zastosujFormularz(strona, "mail-settings");
  okno = await oknoPotwierdzenia(strona);
  wynik("konto poczty: podgląd zmiany hasła ukrywa hasło", /Nowe hasło/.test(okno) && !/Wlasne-Haslo-12345/.test(okno) && /Dotychczasowe hasło przestaje działać/.test(okno), okno.slice(0, 300));
  await potwierdzOkno(strona);
  await strona.locator('[data-section="mail-password"]').waitFor({ timeout: 8000 });
  wynik("konto poczty: wpisane hasło nie jest pokazywane z powrotem", /Hasło, które wpisałeś/.test(await widokTekst(strona)) && !(await strona.content()).includes("Wlasne-Haslo-12345") && (await polePoczty(strona, "mail-settings", "password").locator("input").inputValue()) === "");
  await strona.locator('[data-akcja="mail-password-done"]').click();
  await menuStrony(strona, "generate-password");
  okno = await oknoPotwierdzenia(strona);
  wynik("konto poczty: generowanie hasła przez okno z ryzykiem", /Wygenerować nowe hasło\?/.test(okno) && /Dotychczasowe hasło przestaje działać/.test(okno));
  await potwierdzOkno(strona);
  await strona.locator('[data-mail-password="value"]').waitFor({ timeout: 8000 });
  wynik("konto poczty: wygenerowane hasło pojawia się raz do skopiowania", /^NoweProbneHaslo/.test(await strona.locator('[data-mail-password="value"]').inputValue()));
  await strona.locator('[data-akcja="mail-password-done"]').click();

  // aliasy
  await strona.locator('.page-tabs-tab[data-karta="aliasy"]').click();
  await tabelaPoczty(strona, "mail-aliases").waitFor({ timeout: 5000 });
  wynik("konto poczty: karta Aliasy w adresie, pusta lista ma komunikat", /karta=aliasy/.test(await strona.evaluate(() => location.hash)) && /To konto nie ma aliasów/.test(await tabelaPoczty(strona, "mail-aliases").innerText()));
  await wypelnijPole(strona, "mail-alias", "name", "biuro");
  await wypelnijPole(strona, "mail-alias", "domain", "b");
  await zastosujFormularz(strona, "mail-alias");
  await oknoPotwierdzenia(strona);
  await potwierdzOkno(strona);
  await czekajNaZamknieciePotwierdzenia(strona);
  await czekajNaPowiadomienie(strona, /Alias dodany/);
  wynik("konto poczty: alias dodany i widoczny na liście", await doczekaj(async () => /biuro@danaco-group\.pl/.test(await tabelaPoczty(strona, "mail-aliases").innerText())));
  // Po zapisie lista domen wraca do domeny konta (wartości formularza odświeżają się z danych), więc domenę wybieramy znów.
  await wypelnijPole(strona, "mail-alias", "name", "biuro");
  await wypelnijPole(strona, "mail-alias", "domain", "b");
  await zastosujFormularz(strona, "mail-alias");
  await oknoPotwierdzenia(strona);
  await potwierdzOkno(strona);
  await strona.locator(OKNO_POTWIERDZENIA + ' [data-confirm="error"]').waitFor({ timeout: 8000 });
  wynik("konto poczty: zajęty alias jest zgłoszony w oknie", /jest już zajęty/.test(await strona.locator(OKNO_POTWIERDZENIA + ' [data-confirm="error"]').innerText()));
  await anulujOkno(strona);
  // Wpisana, niezapisana nazwa aliasu chroni przed opuszczeniem strony (okno „Opuścić stronę bez zapisu?”), więc pole czyścimy.
  await wypelnijPole(strona, "mail-alias", "name", "");
  await wypelnijPole(strona, "mail-alias", "domain", "c");
  await menuWiersza(strona, "mail-aliases", "biuro@danaco-group.pl", "delete");
  okno = await oknoPotwierdzenia(strona);
  wynik("konto poczty: usunięcie aliasu wymaga potwierdzenia w oknie", /Usunąć alias\?/.test(okno) && /biuro@danaco-group\.pl/.test(okno));
  await potwierdzOkno(strona);
  await czekajNaPowiadomienie(strona, /Usunięto alias biuro@danaco-group\.pl/);
  wynik("konto poczty: alias znika po usunięciu", await doczekaj(async () => /To konto nie ma aliasów/.test(await tabelaPoczty(strona, "mail-aliases").innerText())) && (await wywolaniaPoczty("alias-usun")).length === 1);

  // wyłączenie i włączenie
  await strona.locator('.page-tabs-tab[data-karta="ustawienia"]').click();
  await strona.locator('[data-akcja="mail-toggle-account"]').click();
  okno = await oknoPotwierdzenia(strona);
  wynik("konto poczty: wyłączenie przez okno z opisem skutku", /Wyłączyć konto\?/.test(okno) && /poczta nadal dochodzi/.test(okno));
  await potwierdzOkno(strona);
  await czekajNaPowiadomienie(strona, /Wyłączono konto/);
  wynik("konto poczty: wyłączenie zmienia stan i przycisk", await doczekaj(async () => /Wyłączone/.test(await widokTekst(strona)) && (await strona.locator('[data-akcja="mail-toggle-account"]').textContent()) === "Włącz konto…"));
  await strona.locator('[data-akcja="mail-toggle-account"]').click();
  await oknoPotwierdzenia(strona);
  await potwierdzOkno(strona);
  await czekajNaPowiadomienie(strona, /Włączono konto/);

  // usunięcie przez okno potwierdzenia
  await menuStrony(strona, "delete-account");
  okno = await oknoPotwierdzenia(strona);
  wynik("konto poczty: usunięcie pokazuje ryzyko, brak cofnięcia i aktywny przycisk, bez pola do wpisywania adresu", /Usunąć konto\?/.test(okno) && /Konta i jego wiadomości nie da się odzyskać/.test(okno) && (await strona.locator(OKNO_POTWIERDZENIA + " input").count()) === 0);
  wynik("konto poczty: samo otwarcie potwierdzenia niczego nie usuwa", !((await licznik()).pocztaUsuniecia || []).length);
  await anulujOkno(strona);
  wynik("konto poczty: anulowanie zamyka okno bez usuwania", !((await licznik()).pocztaUsuniecia || []).length);
  await menuStrony(strona, "delete-account");
  await oknoPotwierdzenia(strona);
  await potwierdzOkno(strona);
  await czekajNaTytul(strona, /^Poczta$/).catch(async (blad) => {
    console.log("PO USUNIĘCIU KONTA: " + (await strona.evaluate(() => location.hash)) + " okno: " + (await strona.locator("#okno-potwierdzenia").innerText()).replace(/\s+/g, " ").slice(0, 300) + " widok: " + (await widokTekst(strona)).slice(0, 300));
    throw blad;
  });
  await czekajNaPowiadomienie(strona, /Usunięto konto support@danaco-core\.pl/);
  wynik("konto poczty: po usunięciu wraca przegląd bez tego konta", await doczekaj(async () => (await strona.locator(`[data-table="mail-accounts"] ${WIERSZ_POCZTY("j")}`).count()) === 0 && (await wierszeTabeli(strona, "mail-accounts").count()) === 3));

  // konto administracyjne ma ostrzeżenie i te same zmiany
  await przejdz(strona, "#/poczta/konto/a");
  await czekajNaTytul(strona, /^admin@danaco-group\.pl$/);
  wynik("konto poczty: konto administracyjne ma ostrzeżenie o skutku i te same przyciski zmian", /konto administracyjne/i.test(await widokTekst(strona)) && /odetnie diagnostykę/.test(await widokTekst(strona)) && (await strona.locator('[data-akcja="mail-toggle-account"]').count()) === 1);
  await przejdz(strona, "#/poczta/konto/nie-ma");
  await czekajNaTekstPoczty(strona, /Nie ma takiego konta/);
  wynik("konto poczty: nieznane konto ma komunikat", true);
  wynik("konto poczty: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszSkrzynkiPoczty(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await kontekst.grantPermissions(["clipboard-read", "clipboard-write"]);
  await wejdzDoPoczty(strona, "#/poczta/skrzynka/j");
  await tabelaPoczty(strona, "mail-messages").waitFor({ timeout: 8000 });
  const foldery = (await strona.locator(".page-tabs-tab").allInnerTexts()).map((t) => t.replace(/\s+/g, " ").trim());
  wynik("skrzynka: foldery jako karty z licznikiem nieprzeczytanych", foldery.length === 4 && /^Odebrane\s*1$/.test(foldery[0]) && /Faktury/.test(foldery[1]) && /Wysłane/.test(foldery[2]) && /Archiwum/.test(foldery[3]), JSON.stringify(foldery));
  wynik("skrzynka: otwiera się folder Odebrane, a nieprzeczytana wiadomość jest wyróżniona", (await strona.locator(".poczta-unread").count()) === 1 && /Odebrane/.test(await strona.locator('.page-tabs-tab[aria-current="page"]').innerText()));
  wynik("skrzynka: Wstecz ze szkieletu i podtytuł „tylko do odczytu”", (await strona.locator('[data-akcja="back"]').count()) === 1 && /Tylko do odczytu/.test(await strona.locator("#widok .naglowek-strony").innerText()));
  wynik("skrzynka: temat z kodem HTML jest tylko tekstem", (await strona.locator('[data-table="mail-messages"] tbody button').first().innerText()).includes("<b>pilne</b>") && (await strona.locator('[data-table="mail-messages"] tbody b').count()) === 0);
  await zrzutPoczty(strona, "skrzynka-lista");
  await strona.locator('[data-filter="stan.nieprzeczytane"]').click();
  wynik("skrzynka: filtr „Nieprzeczytane” zostawia jedną wiadomość", (await wierszeTabeli(strona, "mail-messages").count()) === 1);
  await strona.locator('[data-filter-list="mail-messages"] .filter-list-toolbar [data-akcja="list-clear"]').click();

  // wiadomość w panelu szczegółów
  await strona.locator('[data-table="mail-messages"] tbody button', { hasText: "Zapytanie ofertowe" }).click();
  await strona.locator('[data-detail-panel="mail-message"] .poczta-message-frame').waitFor({ timeout: 8000 });
  wynik("skrzynka: wiadomość otwiera się w panelu obok listy, adres ma ?panel=", /panel=m1/.test(await strona.evaluate(() => location.hash)) && (await strona.locator('[data-detail-panel="mail-message"] .detail-panel-title').innerText()).includes("Zapytanie ofertowe"));
  const ramka = strona.locator(".poczta-message-frame");
  wynik("skrzynka: treść HTML jest w sandboxie bez skryptów", (await ramka.getAttribute("sandbox")) === "allow-popups allow-popups-to-escape-sandbox" && !/allow-scripts|allow-same-origin/.test(await ramka.getAttribute("sandbox")));
  const wnetrze = await (await ramka.elementHandle()).contentFrame();
  await wnetrze.locator("#tresc-html").waitFor({ timeout: 5000 });
  wynik("skrzynka: skrypt z wiadomości nie wykonał się, a obrazu z internetu nie pobrano", (await wnetrze.evaluate(() => window.hacked === undefined)) && (await strona.evaluate(() => window.xss === undefined && window.hacked === undefined)));
  wynik("skrzynka: nadawca z kodem HTML jest tylko tekstem", /Jan <img src=x onerror=window\.xss=1>/.test(await strona.locator("[data-detail-panel]").innerText()) && (await strona.locator("[data-detail-panel] .fact-list img").count()) === 0);
  await zrzutPoczty(strona, "skrzynka-panel");
  await strona.locator('[data-akcja="mail-message-mode"]').click();
  wynik("skrzynka: widok tekstowy zamiast ramki", /Treść wiadomości w wersji tekstowej/.test(await strona.locator(".poczta-message-text").innerText()) && (await strona.locator(".poczta-message-frame").count()) === 0);
  const pobranie = strona.waitForEvent("download", { timeout: 8000 });
  await strona.locator('[data-detail-panel] [data-akcja="mail-attachment-0"]').click();
  const plikZalacznika = await pobranie;
  wynik("skrzynka: załącznik z panelu jest pobierany jako plik z prawdziwą nazwą", plikZalacznika.suggestedFilename() === "oferta.pdf" && (await licznik()).zalacznik.blob === "blob1");
  await strona.keyboard.press("Escape");
  wynik("skrzynka: Esc zamyka panel, a fokus wraca na temat", (await strona.locator("[data-detail-panel]").count()) === 0 && !/panel=/.test(await strona.evaluate(() => location.hash)) && await strona.evaluate(() => document.activeElement && document.activeElement.getAttribute("data-panel-opener") === "m1"));

  // wiadomość jako osobna strona
  await strona.locator('[data-table="mail-messages"] tbody button', { hasText: "Zapytanie ofertowe" }).click();
  await strona.locator('[data-detail-panel="mail-message"] [data-akcja="panel-page"]').click();
  // Tryb „jako tekst” wybrany w panelu jest pamiętany dla tej wiadomości, więc strona może ją pokazać jako tekst.
  await strona.locator('[data-section^="mail-wiadomosc-"] .poczta-message-body').waitFor({ timeout: 8000 }).catch(async (blad) => {
    console.log("STRONA WIADOMOŚCI: " + (await strona.evaluate(() => location.hash)) + " " + (await widokTekst(strona)).slice(0, 500));
    throw blad;
  });
  await strona.locator('[data-akcja="mail-message-mode"]').click();
  await strona.locator('[data-section^="mail-wiadomosc-"] .poczta-message-frame').waitFor({ timeout: 8000 });
  wynik("skrzynka: „Otwórz jako stronę” pokazuje pełną wiadomość pod adresem folderu i wiadomości", /#\/poczta\/skrzynka\/j\/i1\/m1$/.test(await strona.evaluate(() => location.hash)) && /Zapytanie ofertowe/.test(await strona.locator('[data-section^="mail-wiadomosc-"] .section-title').innerText()));
  wynik("skrzynka: załączniki na stronie wiadomości", (await strona.locator(".poczta-attachments li").count()) === 1);
  await zrzutPoczty(strona, "skrzynka-wiadomosc");
  await strona.locator('[data-akcja="back"]').click();
  await tabelaPoczty(strona, "mail-messages").waitFor({ timeout: 8000 });
  wynik("skrzynka: Wstecz wraca do listy folderu", /#\/poczta\/skrzynka\/j/.test(await strona.evaluate(() => location.hash)));
  await strona.locator('[data-table="mail-messages"] tbody button', { hasText: "Zwykły tekst" }).click();
  await strona.locator("[data-detail-panel] .poczta-message-text").waitFor({ timeout: 8000 });
  wynik("skrzynka: wiadomość tylko tekstowa pokazuje zawartość bez przełącznika", /Sam tekst\nbez formatowania/.test(await strona.locator(".poczta-message-text").innerText()) && (await strona.locator('[data-akcja="mail-message-mode"]').count()) === 0);
  await strona.keyboard.press("Escape");

  // duży folder: strony, szukanie w usłudze
  await strona.locator('.page-tabs-tab', { hasText: "Archiwum" }).click();
  await strona.locator('[data-table="mail-messages"] tbody tr[data-row]').first().waitFor({ timeout: 8000 });
  await czekajNaTekstPoczty(strona, /Wiadomości 1–50 z 120/);
  wynik("skrzynka: pierwsza strona folderu ma 50 z 120 wiadomości", await doczekaj(async () => (await wierszeTabeli(strona, "mail-messages").count()) === 50), String(await wierszeTabeli(strona, "mail-messages").count()));
  await strona.locator('[data-akcja="mail-older"]').click();
  await czekajNaTekstPoczty(strona, /Wiadomości 51–100 z 120/);
  wynik("skrzynka: starsze wiadomości na kolejnej stronie", await doczekaj(async () => /Archiwalna 51/.test(await widokTekst(strona))));
  await strona.locator('[data-filter-list="mail-messages"] [data-akcja="list-search"]').fill("Archiwalna 7");
  await czekajNaTekstPoczty(strona, /Wiadomości 1–11 z 11/);
  wynik("skrzynka: szukanie w folderze idzie do usługi i wraca na pierwszą stronę wyników (?q=)", /q=Archiwalna/.test(await strona.evaluate(() => location.hash)));
  wynik("skrzynka: ułożenie bez poziomego przewijania", await bezPoziomegoPrzewijania(strona));
  // Przeglądarka zgłasza w konsoli zablokowany skrypt i obraz z treści wiadomości: to oczekiwany skutek sandboxu.
  const nieoczekiwane = bledy.filter((b) => !/Blocked script execution|violates the following Content Security Policy|Refused to|Failed to execute 'postMessage'/.test(b));
  wynik("skrzynka: brak błędów skryptu poza zablokowanymi elementami wiadomości", nieoczekiwane.length === 0 && bledy.length >= 1, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszPrzekazywaniaPoczty(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await wejdzDoPoczty(strona, "#/poczta?karta=przekazywanie");
  await tabelaPoczty(strona, "mail-rules").waitFor({ timeout: 8000 });
  const tekst = await widokTekst(strona);
  wynik("przekazywanie: strefa Cloudflare z regułą i adresami docelowymi", /e-kancelaria\.app/.test(tekst) && /kontakt@e-kancelaria\.app/.test(tekst) && /wlasciciel@example\.pl/.test(tekst) && /Czeka na potwierdzenie/.test(tekst), tekst.replace(/\s+/g, " ").slice(-500));
  wynik("przekazywanie: strefy ze stanem przekazywania i pozostałą pocztą", /Przekazywanie włączone/.test(await tabelaPoczty(strona, "mail-zones").textContent()));
  await zrzutPoczty(strona, "przekazywanie-1366");
  await strona.locator('.naglowek-strony-akcje [data-akcja="add-rule"]').click();
  await strona.locator('[data-form^="mail-new-rule"]').waitFor({ timeout: 5000 });
  wynik("przekazywanie: do wyboru są tylko potwierdzone adresy", (await strona.locator('[data-form^="mail-new-rule"] input[role="switch"]').count()) === 1);
  await wypelnijPole(strona, "mail-new-rule", "local", "biuro");
  await zastosujFormularz(strona, "mail-new-rule");
  wynik("przekazywanie: reguła bez adresu docelowego jest odrzucona na stronie", /Zaznacz co najmniej jeden adres docelowy/.test(await strona.locator('[data-form^="mail-new-rule"]').innerText()) && (await strona.locator(OKNO_POTWIERDZENIA).count()) === 0);
  await strona.locator('[data-form^="mail-new-rule"] input[role="switch"]').check();
  await zastosujFormularz(strona, "mail-new-rule");
  let okno = await oknoPotwierdzenia(strona);
  wynik("przekazywanie: zapis reguły pokazuje podgląd i potwierdzenie", /Dodać regułę\?/.test(okno) && /biuro@e-kancelaria\.app/.test(okno), okno.slice(0, 250));
  await potwierdzOkno(strona);
  await czekajNaZamknieciePotwierdzenia(strona);
  await czekajNaPowiadomienie(strona, /Reguła przekazywania dodana/);
  wynik("przekazywanie: nowa reguła trafia do usługi i na listę", (await doczekaj(async () => /biuro@e-kancelaria\.app/.test(await tabelaPoczty(strona, "mail-rules").textContent()))) && (await wywolaniaPoczty("cloudflare/regula-dodaj")).pop().cialo.cele[0] === "wlasciciel@example.pl");
  await menuWiersza(strona, "mail-rules", "c".repeat(32), "delete");
  okno = await oknoPotwierdzenia(strona);
  wynik("przekazywanie: usunięcie reguły wymaga potwierdzenia w oknie", /Usunąć regułę\?/.test(okno) && /kontakt@e-kancelaria\.app/.test(okno) && /Dokąd/.test(okno));
  await potwierdzOkno(strona);
  await czekajNaPowiadomienie(strona, /Usunięto regułę/);
  // Komunikat pojawia się przed ponownym wczytaniem reguł Cloudflare.
  wynik("przekazywanie: reguła znika po usunięciu", await doczekaj(async () => !/kontakt@e-kancelaria\.app/.test(await tabelaPoczty(strona, "mail-rules").textContent())));
  await menuStrony(strona, "add-address");
  await strona.locator('[data-form^="mail-new-address"]').waitFor({ timeout: 5000 });
  await wypelnijPole(strona, "mail-new-address", "email", "to-nie-adres");
  await zastosujFormularz(strona, "mail-new-address");
  wynik("przekazywanie: niepoprawny adres e-mail jest odrzucony przy polu", /poprawny adres e-mail/.test(await polePoczty(strona, "mail-new-address", "email").innerText()));
  await wypelnijPole(strona, "mail-new-address", "email", "nowy@example.pl");
  await zastosujFormularz(strona, "mail-new-address");
  await oknoPotwierdzenia(strona);
  await potwierdzOkno(strona);
  await czekajNaZamknieciePotwierdzenia(strona);
  await czekajNaPowiadomienie(strona, /link potwierdzający/);
  wynik("przekazywanie: nowy adres docelowy czeka na potwierdzenie", await doczekaj(async () => /nowy@example\.pl/.test(await tabelaPoczty(strona, "mail-targets").textContent())));

  // zbiorcze usunięcie adresów docelowych
  await strona.locator('[data-table="mail-targets"] [data-akcja="table-select-all"]').check();
  await strona.locator('[data-akcja="mail-bulk-delete-targets"]').click();
  okno = await oknoPotwierdzenia(strona);
  wynik("przekazywanie: usunięcie zbiorcze adresów to jedno okno z liczbą", /Usunąć adresy docelowe \(3\)\?/.test(okno), okno.slice(0, 200));
  await potwierdzOkno(strona);
  await czekajNaZamknieciePotwierdzenia(strona);
  wynik("przekazywanie: wszystkie zaznaczone adresy usunięte po jednym wywołaniu na adres", await doczekaj(async () => (await wywolaniaPoczty("cloudflare/adres-usun")).length === 3));
  await stub("/_scenariusz", { poczta: "bez-tokenu" });
  await strona.locator('[data-akcja="refresh"]').click();
  await czekajNaTekstPoczty(strona, /Brak tokenu Cloudflare do poczty/);
  wynik("przekazywanie: brak tokenu daje komunikat z miejscem wpisania", /cloudflare-poczta\.token/.test(await widokTekst(strona)));
  await przejdz(strona, "#/poczta");
  wynik("przekazywanie: konta pocztowe nadal działają bez tokenu Cloudflare", (await tabelaPoczty(strona, "mail-accounts").waitFor({ timeout: 8000 }), /support@danaco-core\.pl/.test(await widokTekst(strona))));
  wynik("przekazywanie: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszBledowPoczty(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await stub("/_scenariusz", { poczta: "blad" });
  await wejdzDoPoczty(strona);
  await czekajNaTekstPoczty(strona, /Serwer pocztowy nie odpowiada/);
  wynik("poczta w błędzie: komunikat z usługi i przycisk ponowienia", /Nie udało się pobrać listę domen i kont: Serwer pocztowy nie odpowiada/.test(await widokTekst(strona)) && (await strona.locator('#widok [data-akcja="retry"]').count()) >= 1);
  await zrzutPoczty(strona, "blad");
  await stub("/_scenariusz", { poczta: null });
  await strona.locator('#widok [data-akcja="retry"]').first().click();
  await tabelaPoczty(strona, "mail-accounts").waitFor({ timeout: 8000 });
  wynik("poczta w błędzie: ponowienie wczytuje dane", true);
  await stub("/_scenariusz", { poczta: "pusta-skrzynka" });
  await przejdz(strona, "#/poczta/skrzynka/k");
  await czekajNaTekstPoczty(strona, /Brak folderów/);
  wynik("poczta w błędzie: skrzynka bez folderów ma stan pusty", true);
  await stub("/_scenariusz", { poczta: null });
  await przejdz(strona, "#/poczta/skrzynka/j/i1/nie-ma");
  await czekajNaTekstPoczty(strona, /Nie ma takiej wiadomości/);
  wynik("poczta w błędzie: nieistniejąca wiadomość ma komunikat z usługi, Wstecz i ponowienie", (await strona.locator('[data-akcja="back"]').count()) === 1 && (await strona.locator('#widok [data-akcja="retry"]').count()) >= 1);
  await przejdz(strona, "#/poczta/nie/ma");
  wynik("poczta w błędzie: nieznana podstrona to „Nie ma takiej strony”", /Nie ma takiej strony/.test(await tytul(strona)));
  wynik("poczta w błędzie: brak błędów skryptu", bledy.length === 0 || bledy.every((b) => /Failed to load resource|status of 5\d\d/.test(b)), JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszPocztyWTelefonieIDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  const trasy = ["#/poczta", "#/poczta?karta=domeny", "#/poczta?karta=przekazywanie", "#/poczta/konto/j", "#/poczta/konto/j?karta=aliasy", "#/poczta/konto/a", "#/poczta/domena/c", "#/poczta/skrzynka/j", "#/poczta/skrzynka/j/i1?panel=m1", "#/poczta/skrzynka/j/i1/m1"];
  for (const [schemat, szerokosc] of [["light", 400], ["light", 1366], ["dark", 1366]]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, { schemat, szerokosc });
    await wejdzDoPoczty(strona);
    const wszystkie = [];
    const poziome = [];
    for (const trasa of trasy) {
      await przejdz(strona, trasa);
      await strona.waitForTimeout(500);
      await strona.waitForFunction(() => !document.querySelector('#widok [data-stan-zasobu="loading"]'), null, { timeout: 8000 }).catch(() => {});
      if (!(await bezPoziomegoPrzewijania(strona))) poziome.push(trasa);
      if (axe !== null) {
        await strona.evaluate(axe);
        const naruszenia = await strona.evaluate(async () => {
          const w = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } });
          return w.violations.map((v) => `${v.id} (${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")})`);
        });
        for (const n of naruszenia) wszystkie.push(trasa + " " + n);
      }
    }
    const opis = `${schemat === "dark" ? "system ciemny" : "system jasny"}, ${szerokosc} px`;
    wynik(`poczta (${opis}): strony bez poziomego przewijania`, poziome.length === 0, poziome.join(", "));
    if (szerokosc === 400) {
      await przejdz(strona, "#/poczta");
      await tabelaPoczty(strona, "mail-accounts").waitFor({ timeout: 8000 });
      const karta = await strona.evaluate(() => { const tr = document.querySelector('[data-table="mail-accounts"] tbody tr[data-row]'); const td = tr.querySelector("td.data-table-main"); return { komorka: getComputedStyle(td).display, tabela: getComputedStyle(tr.closest("table")).display, adres: td.scrollWidth <= td.clientWidth + 1 }; });
      wynik("poczta (telefon): tabela kont jest kartami z pełnym adresem, bez ucinania", karta.tabela === "block" && karta.adres, JSON.stringify(karta));
      const stanKarty = await strona.locator('[data-table="mail-accounts"] tbody tr[data-row]').first().innerText();
      wynik("poczta (telefon): karta konta ma opisane pola i działanie", /Administrator/i.test(stanKarty) && /Skrzynka/i.test(stanKarty), stanKarty.replace(/\s+/g, " "));
      const cele = await strona.evaluate(() => Array.from(document.querySelectorAll('[data-table="mail-accounts"] tbody tr[data-row] [data-akcja="table-action"], [data-table="mail-accounts"] tbody tr[data-row] [data-akcja="more"]')).filter((el) => el.offsetParent !== null).map((el) => Math.round(Math.min(el.getBoundingClientRect().height, el.getBoundingClientRect().width))));
      wynik("poczta (telefon): przyciski działań w karcie konta mają co najmniej 24 px (cel dotyku)", cele.length > 0 && cele.every((wymiar) => wymiar >= 24), JSON.stringify(cele));
      await zrzutPoczty(strona, "konta-400");
      await przejdz(strona, "#/poczta?karta=domeny");
      await zrzutPoczty(strona, "domeny-400");
      await przejdz(strona, "#/poczta/skrzynka/j/i1?panel=m1");
      await strona.locator("[data-detail-panel]").waitFor({ timeout: 8000 });
      await zrzutPoczty(strona, "skrzynka-panel-400");
    }
    if (axe !== null) wynik(`poczta (${opis}): ${trasy.length} stron bez naruszeń axe-core`, wszystkie.length === 0, wszystkie.slice(0, 6).join("; "));
    const nieoczekiwane = bledy.filter((b) => !/Blocked script execution|violates the following Content Security Policy|Refused to|Failed to execute 'postMessage'/.test(b));
    wynik(`poczta (${opis}): brak błędów skryptu poza zablokowanymi elementami wiadomości`, nieoczekiwane.length === 0, JSON.stringify(nieoczekiwane));
    await kontekst.close();
  }
}

/* ---------- Strony i usługi firmy ---------- */

async function scenariuszStron(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  const kafelek = (await strona.locator(".kafelek-stron").innerText()).replace(/\s+/g, " ");
  wynik("strony: kafelek na pulpicie mówi, co nie działa", /Strony i usługi/.test(kafelek) && /1 nie działa/.test(kafelek) && /e-kancelaria\.app/.test(kafelek), kafelek);
  const pozycja = strona.locator(".naglowek-nawigacja-link", { hasText: /^Witryny/ });
  wynik("strony: zakładka „Witryny” w nawigacji ma znacznik z liczbą niedziałających", /1/.test(await pozycja.innerText()), await pozycja.innerText());
  const alarm = strona.locator("ul.alarmy li.alarm", { hasText: "e-kancelaria.app" }).first();
  wynik("strony: alarm o stronie jest w „Co wymaga uwagi” z linkiem do szczegółów", (await alarm.locator('a[href^="#/strony/"]').count()) === 1, await alarm.innerText());
  await pozycja.click();
  await czekajNaTytul(strona, /^Strony i usługi$/);
  const tytuly = await strona.locator("#widok h2").allInnerTexts();
  wynik("strony: grupy Witryny, Usługi dla klientów, Poczta i Testowe", ["Witryny", "Usługi dla klientów", "Poczta", "Testowe i zaparkowane"].every((g) => tytuly.some((t) => t.trim() === g)), tytuly.join(" | "));
  const pierwszy = (await strona.locator("#tabela-strony-witryny tbody tr").first().innerText()).replace(/\s+/g, " ");
  wynik("strony: niedziałająca strona jest w grupie pierwsza i opisana prostym językiem", /e-kancelaria\.app/.test(pierwszy) && /Nie działa/.test(pierwszy), pierwszy);
  const wiersze = (await strona.locator("#tabela-strony-witryny tbody tr").allInnerTexts()).map((t) => t.replace(/\s+/g, " "));
  wynik("strony: certyfikat bliski wygaśnięcia i domena bez witryny są widoczne w tabeli", wiersze.some((t) => /danaco-lex\.pl.*Wymaga uwagi.*9 dni/.test(t)) && wiersze.some((t) => /danaco-core\.pl.*Nie odpowiada/.test(t)), wiersze.join(" | "));
  wynik("strony: tabela pokazuje dostępność z 24 godzin, 7 i 30 dni", /98,3%/.test(pierwszy) && /99,7%/.test(pierwszy) && /99,8%/.test(pierwszy), pierwszy);
  wynik("strony: grupa testowa jest zwinięta", (await strona.locator("#tabela-strony-testowe").count()) === 0 && (await strona.locator('button[aria-expanded="false"]', { hasText: "Pokaż grupę" }).count()) === 1);
  await strona.locator("button", { hasText: "Pokaż grupę" }).click();
  await strona.locator("#tabela-strony-testowe").waitFor({ timeout: 4000 });
  await strona.click("#przycisk-odswiez");
  await strona.waitForTimeout(300);
  wynik("strony: rozwinięta grupa testowa zostaje rozwinięta po odświeżeniu stanu", (await strona.locator("#tabela-strony-testowe").count()) === 1 && /test\.danaco-nexus\.pl/.test(await strona.locator("#tabela-strony-testowe").innerText()));
  await strona.locator("button", { hasText: "Zwiń grupę" }).click();
  wynik("strony: grupę testową można zwinąć", (await strona.locator("#tabela-strony-testowe").count()) === 0);
  await strona.locator("#tabela-strony-witryny a.tabela-nazwa-wiersza", { hasText: "e-kancelaria.app" }).click();
  await czekajNaTytul(strona, /^e-kancelaria\.app$/);
  await czekajNaSzczegolyStrony(strona);
  const szczegoly = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("strony: szczegóły pokazują stan, dostępność, powód i trwającą przerwę", /Nie działa/.test(szczegoly) && /98,3%/.test(szczegoly) && /Serwer odmówił połączenia/.test(szczegoly) && /Trwa/.test(szczegoly), szczegoly.slice(0, 400));
  wynik("strony: wykres czasu odpowiedzi to SVG z oznaczeniem sprawdzeń bez odpowiedzi", (await strona.locator("figure.wykres svg polyline").count()) >= 1 && (await strona.locator("figure.wykres svg .wykres-awaria").count()) >= 7);
  const otworz2 = strona.locator("a", { hasText: "Otwórz stronę" });
  wynik("strony: odnośnik do strony otwiera nową kartę bez przekazywania powiązania", (await otworz2.getAttribute("href")) === "https://e-kancelaria.app/" && (await otworz2.getAttribute("target")) === "_blank" && /noopener/.test(await otworz2.getAttribute("rel")));
  const okruszki = await strona.locator(".naglowek-strony-okruszki li").allInnerTexts();
  wynik("strony: okruszki prowadzą z pulpitu przez temat i listę", okruszki.length === 4 && /^witryny$/i.test(okruszki[1].trim()) && /^strony$/i.test(okruszki[2].trim()), okruszki.join(" / "));
  wynik("strony: szczegóły są pobierane osobną trasą, a nie ze stanu zbiorczego", (await licznik()).szczegoly >= 1);
  await stub("/_scenariusz", { szczegoly: "blad" });
  await przejdz(strona, "#/strony/" + encodeURIComponent("https:danaco-lex.pl"));
  await strona.waitForFunction(() => /Nie udało się pobrać wykresu i przerw/.test((document.querySelector("#widok") || {}).textContent || ""), null, { timeout: 6000 });
  const bezSzczegolow = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("strony: błąd pobrania szczegółów zastępuje wykres komunikatem, a reszta widoku zostaje", /Sprawdzenia/.test(bezSzczegolow) && (await strona.locator("figure.wykres").count()) === 0, bezSzczegolow.slice(0, 300));
  await stub("/_scenariusz", { szczegoly: "ok" });
  await strona.goBack();
  await czekajNaTytul(strona, /^e-kancelaria\.app$/);
  await strona.goBack();
  await czekajNaTytul(strona, /^Strony i usługi$/);
  await przejdz(strona, "#/strony/" + encodeURIComponent("poczta:mail.danaco-nexus.pl:587"));
  await czekajNaSzczegolyStrony(strona);
  const poczta = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("strony: szczegóły usługi pocztowej pokazują port, serwer i brak przerw", /Port 587/.test(poczta) && /danaco-nexus/.test(poczta) && /Nie było żadnej przerwy/.test(poczta), poczta.slice(0, 300));
  await przejdz(strona, "#/strony/" + encodeURIComponent("https:nie-ma.test"));
  wynik("strony: nieznana pozycja ma czytelny komunikat", /Nie ma takiej pozycji/.test(await tytul(strona)));
  await przejdz(strona, "#/");
  await strona.locator(".alarmy a", { hasText: "Strona lub usługa" }).first().click();
  await czekajNaTytul(strona, /^e-kancelaria\.app$/);
  wynik("strony: link z alarmu prowadzi do szczegółów strony", true);
  wynik("strony: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszStronBezAwarii(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  const zdrowy = stanBazowy();
  for (const serwer of Object.values(zdrowy.serwery)) {
    for (const w of serwer.strony.wyniki) { w.stan = "ok"; w.potwierdzony = "ok"; w.powody = []; w.poziom_alarmu = null; w.nieudane_z_rzedu = 0; w.certyfikat_dni = 60; }
    serwer.alarmy = serwer.alarmy.filter((a) => a.obszar !== "strony");
  }
  await stub("/_stan", zdrowy);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Wszystko działa/.test((document.querySelector(".kafelek-stron") || {}).textContent || ""), null, { timeout: 6000 });
  wynik("strony bez awarii: kafelek mówi, że wszystko działa", /Wszystko działa/.test(await strona.locator(".kafelek-stron").innerText()));
  wynik("strony bez awarii: zakładka „Witryny” w nawigacji bez znacznika", (await strona.locator(".naglowek-nawigacja-link", { hasText: /^Witryny/ }).locator(".naglowek-znacznik-liczby").count()) === 0);
  await przejdz(strona, "#/strony");
  wynik("strony bez awarii: nagłówek mówi, że wszystko działa", /Wszystkie strony i usługi firmy działają/.test(await strona.locator("#widok").innerText()));

  const bezSekcji = stanBazowy();
  for (const serwer of Object.values(bezSekcji.serwery)) delete serwer.strony;
  await stub("/_stan", bezSekcji);
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Brak danych/.test((document.querySelector("#widok") || {}).textContent || ""), null, { timeout: 6000 });
  const brak = await strona.locator("#widok").innerText();
  wynik("strony bez sekcji: widok mówi o braku danych, bez surowych wartości", /Brak danych o stronach i usługach/.test(brak) && !/undefined|NaN|\[object|\bnull\b/.test(brak), brak.slice(0, 200));
  await przejdz(strona, "#/");
  wynik("strony bez sekcji: kafelek na pulpicie nie twierdzi, że wszystko działa", !/Wszystko działa/.test(await strona.locator(".kafelek-stron").innerText()));

  const nieaktualne = stanBazowy();
  nieaktualne.serwery["danaco-server"] = { serwer: "danaco-server", osiagalny: false, powod: "Brak połączenia z danaco-server.", ostatni_stan: nieaktualne.serwery["danaco-server"] };
  await stub("/_stan", nieaktualne);
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Brak łączności/.test(document.body.innerText), null, { timeout: 6000 });
  await przejdz(strona, "#/strony/" + encodeURIComponent("https:danaco-lex.pl"));
  wynik("strony, serwer sprawdzający nie odpowiada: wynik jest oznaczony jako nieaktualny", /nieaktualny/.test(await strona.locator("#widok").innerText()) || /nieaktualne/.test(await strona.locator("#widok").innerText()));
  wynik("strony, ostatnie scenariusze: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Odwiedziny ---------- */

const ostatniePytanie = async (fragment) => ((await licznik()).odwiedziny || []).filter((w) => w.includes(fragment)).pop() || "";
async function czekajNaPytanie(strona, fragment) {
  const koniec = Date.now() + 8000;
  while (Date.now() < koniec) {
    if (((await licznik()).odwiedziny || []).some((w) => w.includes(fragment))) return;
    await strona.waitForTimeout(100);
  }
  throw new Error("Usługa nie dostała zapytania: " + fragment);
}

async function scenariuszOdwiedzin(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  await strona.locator("#przycisk-panelu").click();
  wynik("odwiedziny: pozycja „Odwiedziny” w panelu stron", (await strona.locator('#panel-nawigacji a.panel-nawigacji-link[href="#/odwiedziny"]').count()) === 1);
  await strona.locator('#panel-nawigacji a.panel-nawigacji-link[href="#/odwiedziny"]').click();
  await czekajNaTytul(strona, /^Analityka$/);
  await strona.locator(".statystyki-statystyka").first().waitFor({ timeout: 8000 });
  await strona.locator("#tabela-odw-teraz").waitFor({ timeout: 8000 });
  const etykiety = await strona.locator(".statystyki-statystyka .k-etykieta").allTextContents();
  wynik("odwiedziny: liczby u góry", ["Odwiedziny", "Niepewni", "Unikalni goście", "Odsłony stron", "Średni czas", "Odsetek odrzuceń", "Roboty"].every((e) => etykiety.includes(e)), etykiety.join(", "));
  const liczby = (await strona.locator(".statystyki-statystyka .k-liczba").allTextContents()).map((t) => t.replace(/\s/g, " "));
  wynik("odwiedziny: wartości liczb (odwiedziny, goście, średni czas, odrzucenia)", /^1234$/.test(liczby[0]) && /^300$/.test(liczby[1]) && /^987$/.test(liczby[2]) && /^2 min$/.test(liczby[4]) && /^37/.test(liczby[5]), liczby.join(" | "));
  const zmiany = (await strona.locator(".statystyki-statystyka .zmiana-okresu").allTextContents()).map((t) => t.replace(/\s/g, " "));
  wynik("odwiedziny: liczby pokazują zmianę względem poprzedniego okresu", zmiany.length === 7 && zmiany[0] === "+23% wobec poprzedniego okresu" && zmiany[1] === "+20% wobec poprzedniego okresu" && zmiany[3] === "+15% wobec poprzedniego okresu"
    && zmiany[4] === "+56% wobec poprzedniego okresu" && zmiany[5] === "−8 p.p. wobec poprzedniego okresu" && zmiany[6] === "+23% wobec poprzedniego okresu", zmiany.join(" | "));
  await strona.locator("#przycisk-panelu").click();
  wynik("odwiedziny: nawigacja zaznacza bieżącą zakładkę i pozycję panelu", (await strona.locator('#nawigacja-glowna a[aria-current="page"]').innerText()).trim().toLowerCase().startsWith("statystyka") && (await strona.locator('#panel-nawigacji .panel-nawigacji-link[aria-current="page"]').getAttribute("href")) === "#/odwiedziny");
  await strona.keyboard.press("Escape");
  const teraz = await strona.locator("#blok-odw-teraz").locator("xpath=ancestor::section[1]").innerText();
  wynik("odwiedziny: „Teraz na stronach” pokazuje wizyty z ostatnich 30 minut", /W ostatnich 30 minutach: wizyt 2, gości 2\./.test(teraz) && (await strona.locator("#tabela-odw-teraz tbody tr").count()) === 2 && /Warszawa, Polska/.test(teraz) && /\/cennik/.test(teraz), teraz.replace(/\s+/g, " "));
  const fakty = await strona.evaluate(() => Object.fromEntries([...document.querySelectorAll(".odwiedziny-karta-wazne dl > div")].map((d) => [d.querySelector("dt").textContent, d.querySelector("dd").textContent])));
  wynik("odwiedziny: karta „Najważniejsze w tym okresie” odpowiada na skąd, kto, co i czego szukali", fakty["Najczęstsze źródło"] === "Wejście bezpośrednie · 600 odwiedzin" && fakty["Najczęstsza kampania"] === "wiosna (Google Ads) · 15 odwiedzin"
    && fakty["Najczęstsze miasto"] === "Warszawa, Polska · 300 odwiedzin" && fakty["Najczęstszy kraj"] === "Polska · 900 odwiedzin" && fakty["Najczęściej oglądana strona"] === "/instytucje/jednostka/1000 · 40 odsłon"
    && fakty["Najczęstsza fraza z Google"] === "kancelaria online · 10 kliknięć" && fakty["Odsetek telefonów"] === "42%", JSON.stringify(fakty));
  wynik("odwiedziny: karta stoi nad liczbami", await strona.evaluate(() => document.querySelector(".odwiedziny-karta-wazne").getBoundingClientRect().top < document.querySelector(".statystyki").getBoundingClientRect().top));
  const opisLiczby = await strona.locator(".statystyki-statystyka").first().getAttribute("data-opis");
  wynik("odwiedziny: dymek liczby „Odwiedziny” wylicza, czego nie liczymy", /Niepewne wizyty \(300\) są osobno\. Zalogowani w aplikacji \(7\) też\. Nie liczymy: ruch własny 40, centra danych 0, automaty z chmury z przeglądarką 120, prawdopodobne automaty 0, pozostałe roboty i programy 9\s?716/i.test(opisLiczby), opisLiczby);
  await strona.locator(".odwiedziny-co-liczymy summary").click();
  wynik("odwiedziny: rozwinięcie „Co liczymy jako ludzi?” pokazuje liczby każdej grupy", (await strona.locator(".odwiedziny-co-liczymy li").count()) === 5 && /Ruch własny[^:]*: 40 wizyt/.test(await strona.locator(".odwiedziny-co-liczymy").innerText()) && /Niepewne, osobno: 300 wizyt/.test(await strona.locator(".odwiedziny-co-liczymy").innerText())
    && /Zalogowani w aplikacji, osobno: 7 wizyt/.test(await strona.locator(".odwiedziny-co-liczymy").innerText()));
  wynik("odwiedziny: na szerokim ekranie filtry nie są zwinięte", (await strona.locator(".odwiedziny-filtry-zwijane").count()) === 0);
  const tabelaWitryn = (await strona.locator("#tabela-odw-witryny tbody tr").allInnerTexts()).map((t) => t.replace(/\s+/g, " "));
  wynik("odwiedziny: zestawienie witryn pokazuje odwiedziny, gości i odsłony obok siebie", tabelaWitryn.length === 3 && /danaco-nexus\.pl.*800.*600.*2.?400/.test(tabelaWitryn[0]) && /e-kancelaria\.app.*434.*387/.test(tabelaWitryn[1]), tabelaWitryn.join(" || "));
  wynik("odwiedziny: witryna bez dziennika jest ukryta w zestawieniu witryn", !tabelaWitryn.join().includes("bez-ruchu.example.pl"), tabelaWitryn.join(" || "));
  const svg = strona.locator("svg[data-wykres]").first();
  wynik("odwiedziny: wykres z opisem dla czytników ekranu", /Odwiedziny/.test((await svg.getAttribute("aria-label")) || ""));
  await svg.hover({ position: { x: 60, y: 40 } });
  await strona.waitForFunction(() => document.querySelector("#dymek") && !document.querySelector("#dymek").hidden, null, { timeout: 3000 });
  wynik("odwiedziny: najechanie na wykres pokazuje wartości punktu", /odwiedzin/.test(await strona.locator("#dymek").innerText()));
  wynik("odwiedziny: wykres ma drugi przebieg z poprzedniego okresu i podpis w legendzie", (await svg.locator("polyline.wykres-linia-3").count()) === 1 && /poprzednio: \d+/.test(await strona.locator("#dymek").innerText())
    && /Poprzedni okres/.test(await strona.locator("figure.wykres .wykres-legenda").first().innerText()));
  await strona.mouse.move(5, 5);
  wynik("odwiedziny: wykres daje się przeglądać strzałkami", await (async () => {
    await strona.keyboard.press("Shift");
    await svg.focus();
    await strona.keyboard.press("ArrowLeft");
    return /odwiedzin/.test(await strona.locator("#dymek").innerText());
  })());
  const wiersze = async (id) => strona.locator(`#tabela-odw-${id} tbody tr`).allInnerTexts();
  wynik("odwiedziny: tabela „Skąd przyszli” z polskimi nazwami", (await wiersze("zrodla")).some((w) => /Google \(wyszukiwarka\)/.test(w)) && (await wiersze("zrodla")).some((w) => /Wejście bezpośrednie/.test(w)));
  wynik("odwiedziny: zestawienie „Ruch do sprawdzenia” pokazuje kraj", /Chiny/.test((await wiersze("podejrzany")).join()));
  wynik("odwiedziny: kraje i miasta po polsku", /Polska/.test((await wiersze("kraje")).join()) && /Warszawa, Polska/.test((await wiersze("miasta")).join()));
  wynik("odwiedziny: roboty osobno", /Googlebot/.test((await wiersze("roboty")).join()) && /wyszukiwarka/.test((await wiersze("rodzaje-robotow")).join()));
  wynik("odwiedziny: ruch wewnętrzny jest osobnym rodzajem poza ludźmi", /ruch wewnętrzny/.test((await wiersze("rodzaje-robotow")).join()));
  wynik("odwiedziny: długa lista pokazuje 10 pozycji i „Pokaż kolejne”", (await strona.locator("#tabela-odw-strony tbody tr").count()) === 10 && (await strona.locator('[data-wiecej="tabela-odw-strony"]').count()) === 1);
  await strona.locator('[data-wiecej="tabela-odw-strony"]').click();
  wynik("odwiedziny: „Pokaż kolejne” dokłada pozycje", (await strona.locator("#tabela-odw-strony tbody tr").count()) === 14);
  const licencja = strona.locator('a[href="https://db-ip.com"]');
  wynik("odwiedziny: podpis licencji DB-IP z odnośnikiem", (await licencja.count()) === 1 && /IP geolocation by DB-IP/.test(await licencja.innerText()) && (await licencja.getAttribute("rel")) === "noopener noreferrer");
  const bezOpisu = await strona.evaluate(() => [...document.querySelectorAll("#widok button, #widok select, #widok input, #widok summary, #widok .page-tabs-tab")].filter((e) => !e.closest("[data-opis]") && !e.closest("[data-opis-ref]")).map((e) => e.id || e.textContent.trim() || e.getAttribute("aria-label")));
  wynik("odwiedziny: każdy przycisk, pole i przełącznik ma opis w dymku", bezOpisu.length === 0, bezOpisu.join(" | "));
  wynik("odwiedziny: każda kolumna ma opis", (await strona.evaluate(() => [...document.querySelectorAll("#widok th")].filter((t) => !t.hasAttribute("data-opis") && !t.hasAttribute("data-opis-ref")).length)) === 0);
  const refy = await strona.evaluate(() => [...new Set([...document.querySelectorAll("#widok [data-opis-ref]")].filter((e) => e.getClientRects().length).map((e) => e.getAttribute("data-opis-ref")))]);
  const brakujace = [];
  for (const ref of refy) {
    const el = strona.locator(`#widok [data-opis-ref="${ref}"]:visible`).first();
    await el.scrollIntoViewIfNeeded();
    await strona.keyboard.press("Shift");
    await el.focus();
    if (!(await strona.locator("#dymek").isVisible()) || !(await strona.locator("#dymek").innerText()).trim()) brakujace.push(ref);
  }
  wynik("odwiedziny: wszystkie odwołania do rejestru opisów dają dymek", brakujace.length === 0 && refy.length > 5, brakujace.join(", "));

  // Okres, grupa, witryna i własny zakres.
  await strona.evaluate(() => window.scrollTo(0, 0));
  await strona.getByRole("button", { name: "30 dni", exact: true }).click();
  await czekajNaPytanie(strona, "przeglad?okres=30");
  wynik("odwiedziny: zmiana okresu trafia do adresu i do zapytania", /okres=30/.test(await strona.evaluate(() => location.hash)) && (await strona.locator('button[aria-pressed="true"]', { hasText: "30 dni" }).count()) === 1);
  await strona.getByRole("button", { name: "Usługi", exact: true }).click();
  await czekajNaPytanie(strona, "grupa=uslugi");
  const opcje = await strona.locator("#odw-witryna option").allTextContents();
  wynik("odwiedziny: lista witryn zawiera tylko witryny wybranej grupy", opcje.includes("panel.example.pl") && !opcje.includes("danaco-nexus.pl") && !opcje.includes("test.example.pl") && !opcje.includes("bez-ruchu.example.pl"), opcje.join(", "));
  await strona.getByRole("button", { name: "Witryny", exact: true }).click();
  await czekajNaPytanie(strona, "grupa=witryny");
  const opcjeWitryn = await strona.locator("#odw-witryna option").allTextContents();
  wynik("odwiedziny: witryna bez dziennika jest na liście z dopiskiem", opcjeWitryn.includes("bez-ruchu.example.pl — brak dziennika") && opcjeWitryn.includes("danaco-nexus.pl"), opcjeWitryn.join(", "));
  await strona.locator("#odw-witryna").selectOption("bez-ruchu.example.pl");
  await czekajNaPytanie(strona, "witryna=bez-ruchu.example.pl");
  await strona.waitForFunction(() => /Brak dziennika dla tej witryny/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  const widokBezDziennika = await strona.locator("#widok").innerText();
  wynik("odwiedziny: wybrana witryna bez dziennika mówi o tym zamiast pokazywać zera", (await strona.locator(".statystyki-statystyka").count()) === 0 && !/Odsetek odrzuceń/.test(widokBezDziennika) && (await strona.locator("#tabela-odw-teraz").count()) === 0);
  await strona.locator("#odw-witryna").selectOption("");
  await strona.getByRole("button", { name: "Usługi", exact: true }).click();
  await czekajNaPytanie(strona, "grupa=uslugi");
  await strona.locator("#odw-witryna").selectOption("panel.example.pl");
  await czekajNaPytanie(strona, "witryna=panel.example.pl");
  wynik("odwiedziny: wybrana witryna trafia do adresu", /witryna=panel\.example\.pl/.test(await strona.evaluate(() => location.hash)));
  await strona.getByRole("button", { name: "Testowe", exact: true }).click();
  await czekajNaPytanie(strona, "grupa=testowe");
  wynik("odwiedziny: zmiana grupy czyści wybraną witrynę", !/witryna=/.test(await strona.evaluate(() => location.hash)));
  await strona.getByRole("button", { name: "Własny", exact: true }).click();
  await strona.locator("#odw-od").waitFor({ timeout: 4000 });
  await strona.locator("#odw-od").fill("2026-09-01");
  await strona.locator("#odw-do").fill("2026-09-30");
  await czekajNaPytanie(strona, "od=2026-09-01");
  wynik("odwiedziny: własny zakres dat trafia do zapytania", /od=2026-09-01/.test(await ostatniePytanie("przeglad?")) && /do=2026-09-30/.test(await ostatniePytanie("przeglad?")));
  await strona.getByRole("button", { name: "Dziś", exact: true }).click();
  await czekajNaPytanie(strona, "okres=dzis");
  await strona.waitForFunction(() => document.querySelectorAll("svg[data-wykres] rect.wykres-slupek").length === 24, null, { timeout: 8000 }).catch(() => null);
  wynik("odwiedziny: okres „Dziś” rysuje wykres godzinowy", (await strona.locator("svg[data-wykres]").first().evaluate((e) => e.querySelectorAll("rect.wykres-slupek").length)) === 24);
  await strona.goBack();
  await czekajNaTytul(strona, /Stan serwerów|danaco-nexus|Pulpit/).catch(() => null);
  wynik("odwiedziny: zmiany filtrów nie zapełniają historii przeglądarki („wstecz” wraca na pulpit)", (await strona.evaluate(() => location.hash)) === "#/" || (await strona.evaluate(() => location.hash)) === "");
  wynik("odwiedziny: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOdwiedzinWizyt(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await stub("/_scenariusz", { odwiedziny: "wiele" });
  await strona.goto(plik("zywa.html", "#/odwiedziny/wizyty"));
  await naZywo(strona);
  await czekajNaTytul(strona, /^Wizyty$/);
  await strona.locator("#tabela-wizyty tbody tr").first().waitFor({ timeout: 8000 });
  wynik("wizyty: 25 wizyt na stronie i licznik zakresu", (await strona.locator("#tabela-wizyty tbody tr").count()) === 25 && /Wizyty 1–25 z 60/.test(await strona.locator(".lista-stopniowa-stan").innerText()));
  wynik("wizyty: przycisk „Poprzednia” wyłączony na pierwszej stronie", await strona.locator("button", { hasText: "Poprzednia" }).isDisabled());
  await strona.locator("button", { hasText: "Następna" }).click();
  await czekajNaPytanie(strona, "strona=2");
  await strona.waitForFunction(() => /Wizyty 26–50 z 60/.test(document.querySelector(".lista-stopniowa-stan").textContent), null, { timeout: 8000 });
  wynik("wizyty: „Następna” pobiera kolejną stronę i zapisuje ją w adresie", /strona=2/.test(await strona.evaluate(() => location.hash)));
  await strona.locator("button", { hasText: "Poprzednia" }).click();
  await strona.waitForFunction(() => /Wizyty 1–25 z 60/.test(document.querySelector(".lista-stopniowa-stan").textContent), null, { timeout: 8000 });
  await stub("/_scenariusz", { odwiedziny: "ok" });
  await strona.getByRole("button", { name: "Wszyscy", exact: true }).click();
  await strona.waitForFunction(() => document.querySelectorAll("#tabela-wizyty tbody tr").length === 3, null, { timeout: 8000 });
  const tekst = await strona.locator("#tabela-wizyty").innerText();
  wynik("wizyty: wiersz pokazuje adres IP, miejsce, firmę, źródło i urządzenie", /91\.201\.1\.1/.test(tekst) && /Warszawa, Polska/.test(tekst) && /Orange Polska/.test(tekst) && /Google/.test(tekst) && /Windows/.test(tekst));
  wynik("wizyty: robot z niepotwierdzonym adresem jest oznaczony", /Googlebot \(niepotwierdzony\)/.test(tekst));
  await strona.locator(".pole-szukaj").fill("googlebot");
  await czekajNaPytanie(strona, "q=googlebot");
  await strona.waitForFunction(() => document.querySelectorAll("#tabela-wizyty tbody tr").length === 1, null, { timeout: 8000 });
  wynik("wizyty: szukanie zawęża listę po krótkiej zwłoce", /q=googlebot/.test(await strona.evaluate(() => location.hash)));
  await strona.locator(".pole-szukaj").fill("");
  await strona.waitForFunction(() => document.querySelectorAll("#tabela-wizyty tbody tr").length === 3, null, { timeout: 8000 });
  await strona.locator("summary", { hasText: "Więcej filtrów" }).click();
  await strona.locator("#odw-miasto").fill("Warszawa");
  await czekajNaPytanie(strona, "miasto=Warszawa");
  wynik("wizyty: dodatkowe filtry trafiają do zapytania", /miasto=Warszawa/.test(await ostatniePytanie("wizyty?")), await ostatniePytanie("wizyty?"));
  await strona.locator("#odw-miasto").fill("");
  await strona.waitForFunction(() => !/miasto=/.test(location.hash), null, { timeout: 8000 });

  // Karta wizyty.
  await strona.locator("#tabela-wizyty tbody tr").first().locator("a.tabela-nazwa-wiersza").click();
  await czekajNaTytul(strona, /Warszawa, Polska/);
  const karta = await strona.locator("#widok").innerText();
  wynik("karta wizyty: szczegóły i ścieżka stron", /91\.201\.1\./.test(karta) && /\/cennik/.test(karta) && /\/nie-ma/.test(karta) && (await strona.locator(".odwiedziny-sciezka-wizyty li").count()) === 3);
  wynik("karta wizyty: błąd 404 oznaczony plakietką", (await strona.locator(".odwiedziny-sciezka-wizyty li.odwiedziny-z-bledem .plakietka").innerText()).includes("404"));
  wynik("karta wizyty: okruszki prowadzą do listy wizyt", /wizyty/i.test(await strona.locator(".naglowek-strony-okruszki").innerText()) || /analityka/i.test(await strona.locator(".naglowek-strony-okruszki").innerText()));
  await strona.locator('a[data-akcja="back"]').click();
  await czekajNaTytul(strona, /^Wizyty$/);
  await strona.goto(plik("zywa.html", "#/odwiedziny/wizyty/" + encodeURIComponent("danaco-nexus:999")));
  await naZywo(strona);
  await strona.waitForFunction(() => /nie ma już w bazie/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("karta wizyty: brak szczegółów po 90 dniach tłumaczy powód", true);
  await przejdz(strona, "#/odwiedziny/wizyty?kto=roboty");
  await strona.waitForFunction(() => /Googlebot/.test((document.querySelector("#tabela-wizyty") || { textContent: "" }).textContent), null, { timeout: 8000 });
  wynik("wizyty: filtr „Roboty” z adresu jest zaznaczony i trafia do zapytania", (await strona.locator('button[aria-pressed="true"]', { hasText: "Roboty" }).count()) === 1 && /kto=roboty/.test(await ostatniePytanie("wizyty?")));
  wynik("wizyty: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOdwiedzinEksportu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  const fs = require("fs");
  const pobierz = async (klik) => {
    const [pobranie] = await Promise.all([strona.waitForEvent("download", { timeout: 8000 }), klik()]);
    return { nazwa: pobranie.suggestedFilename(), tresc: fs.readFileSync(await pobranie.path(), "utf8") };
  };
  await stub("/_scenariusz", { odwiedziny: "ok" });
  await strona.goto(plik("zywa.html", "#/odwiedziny"));
  await naZywo(strona);
  await strona.locator("#tabela-odw-zrodla").waitFor({ timeout: 8000 });
  const zestawienie = await pobierz(() => strona.locator("#blok-odw-zrodla").locator("xpath=ancestor::section[1]").getByRole("button", { name: "Pobierz CSV" }).click());
  const wierszeZestawienia = zestawienie.tresc.split("\r\n").filter(Boolean);
  wynik("eksport: zestawienie trafia do pliku CSV z nagłówkiem i polskimi nazwami", /^odwiedziny-zrodla-2026-10-01_2026-10-07\.csv$/.test(zestawienie.nazwa) && zestawienie.tresc.startsWith("\ufeffŹródło;Odwiedziny;Odsłony")
    && wierszeZestawienia.includes("Google (wyszukiwarka);400;1200") && wierszeZestawienia.length === 5, zestawienie.nazwa + " " + JSON.stringify(wierszeZestawienia));
  const witryny = await pobierz(() => strona.locator("#blok-odw-witryny").locator("xpath=ancestor::section[1]").getByRole("button", { name: "Pobierz CSV" }).click());
  wynik("eksport: zestawienie hostów ma grupę i domenę nadrzędną oraz zaznacza brak dziennika", /Host;Grupa;Domena nadrzędna;Odwiedziny;Goście;Odsłony;Niepewni;Roboty;Dziennik Caddy/.test(witryny.tresc) && /bez-ruchu\.example\.pl;witryny;;;;;;;brak/.test(witryny.tresc)
    && /danaco-nexus\.pl;witryny;;800;600;2400;20;5000;jest/.test(witryny.tresc) && /panel\.example\.pl;uslugi;danaco-nexus\.pl;12;10;30;1;40;jest/.test(witryny.tresc), witryny.tresc);
  await stub("/_scenariusz", { odwiedziny: "wiele" });
  await strona.goto("about:blank");
  await strona.goto(plik("zywa.html", "#/odwiedziny/wizyty"));
  await naZywo(strona);
  await strona.locator("#tabela-wizyty tbody tr").first().waitFor({ timeout: 8000 });
  const wizyty = await pobierz(() => strona.getByRole("button", { name: "Pobierz CSV" }).click());
  const wiersze = wizyty.tresc.split("\r\n").filter(Boolean);
  wynik("eksport: lista wizyt pobiera wszystkie wizyty, nie tylko widoczną stronę", /^odwiedziny-wizyty-\d{4}-\d{2}-\d{2}\.csv$/.test(wizyty.nazwa) && wiersze.length === 61, wizyty.nazwa + " wierszy " + wiersze.length);
  wynik("eksport: pole zaczynające się od znaku formuły jest zabezpieczone apostrofem, a cudzysłów i średnik zapisane w cudzysłowie", wiersze.some((w) => w.includes(`;'=HYPERLINK(""x"";""y"")`.replace(/;(?=')/, ";\"")) || w.includes(";\"'=HYPERLINK(\"\"x\"\";\"\"y\"\")\";")), wiersze[2]);
  wynik("eksport: wiersz wizyty ma adres IP, miejsce, źródło i czas", wiersze[0].startsWith("\ufeffPoczątek;Witryna;Adres IP") && /91\.201\.1\.1;Polska;Warszawa;Orange Polska;Google;3;1;120;nie/.test(wiersze[1]), wiersze[1]);
  const pytania = ((await licznik()).odwiedziny || []).filter((w) => w.startsWith("wizyty?") && /na_stronie=100/.test(w));
  wynik("eksport: wizyty pobierane są stronami po 100 z tymi samymi filtrami", pytania.length === 1 && /strona=1/.test(pytania[0]) && /okres=7/.test(pytania[0]), JSON.stringify(pytania));
  await strona.locator("#widok .k-maly[role=status]").waitFor({ timeout: 4000 });
  wynik("eksport: po pobraniu strona podaje, ile wizyt trafiło do pliku", /Pobrano plik z wizytami\. Wizyt w pliku: 60\./.test(await strona.locator("#widok .k-maly[role=status]").innerText()));
  await stub("/_scenariusz", { odwiedziny: "pusto" });
  await strona.goto("about:blank");
  await strona.goto(plik("zywa.html", "#/odwiedziny/wizyty"));
  await naZywo(strona);
  await strona.locator("#tabela-wizyty").waitFor({ timeout: 8000 });
  wynik("eksport: pusta lista wizyt ma wyłączony przycisk pobierania", await strona.getByRole("button", { name: "Pobierz CSV" }).isDisabled());
  wynik("eksport: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await stub("/_scenariusz", { odwiedziny: "ok" });
  await kontekst.close();
}

async function scenariuszOdwiedzinGoogle(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  const odswiez = async (trasa, plikStrony = "zywa.html") => {
    await strona.goto("about:blank");
    await strona.goto(plik(plikStrony, trasa));
  };
  await odswiez("#/odwiedziny");
  await naZywo(strona);
  await strona.locator(".page-tabs-tab", { hasText: "Google" }).click();
  await czekajNaTytul(strona, /^Google$/);
  await strona.locator("#tabela-google-zapytania tbody tr").first().waitFor({ timeout: 8000 });
  const etykiety = await strona.locator(".statystyki-statystyka .k-etykieta").allTextContents();
  wynik("google: kliknięcia, wyświetlenia, CTR i pozycja", ["Kliknięcia", "Wyświetlenia", "CTR", "Średnia pozycja"].every((e) => etykiety.includes(e)), etykiety.join(", "));
  wynik("google: wyszukiwane hasła z liczbami", /kancelaria online/.test(await strona.locator("#tabela-google-zapytania").innerText()) && /Polska/.test(await strona.locator("#tabela-google-kraje").innerText()) && /Telefon/.test(await strona.locator("#tabela-google-urzadzenia").innerText()));
  wynik("google: stan właściwości z brakiem dostępu", /Brak dostępu/.test(await strona.locator(".odwiedziny-wlasciwosc-google").nth(1).innerText()) && /Dane do/.test(await strona.locator(".odwiedziny-wlasciwosc-google").first().innerText()));
  await strona.locator("#odw-wlasciwosc").selectOption("sc-domain:danaco-nexus.pl");
  await czekajNaPytanie(strona, "wlasciwosc=sc-domain%3Adanaco-nexus.pl");
  wynik("google: wybór właściwości trafia do zapytania", /wlasciwosc=sc-domain/.test(await strona.evaluate(() => location.hash)));
  await stub("/_scenariusz", { google: "brak" });
  await odswiez("#/odwiedziny/google?okres=30");
  await naZywo(strona);
  await strona.waitForFunction(() => /nie jest ustawione/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("google: bez konfiguracji strona mówi, że połączenie nie jest ustawione", true);
  await stub("/_scenariusz", { google: "ok", odwiedziny: "pusto" });
  await odswiez("#/odwiedziny/google?okres=30");
  await naZywo(strona);
  await strona.waitForFunction(() => /Nie ma jeszcze danych z Google/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("google: pusty wynik pokazuje komunikat o opóźnieniu danych", true);
  wynik("google: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOdwiedzinStanow(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  const odswiez = async (trasa, plikStrony = "zywa.html") => {
    await strona.goto("about:blank");
    await strona.goto(plik(plikStrony, trasa));
  };
  await stub("/_scenariusz", { odwiedziny: "ok", odwiedzinyOpoznienie_ms: 1500 });
  await odswiez("#/odwiedziny");
  await naZywo(strona);
  await strona.locator(".ladowanie", { hasText: "Wczytuję dane" }).waitFor({ timeout: 4000 });
  wynik("stany: ładowanie pokazuje wskaźnik i komunikat", true);
  await strona.locator(".statystyki-statystyka").first().waitFor({ timeout: 8000 });
  await strona.waitForFunction(() => document.querySelectorAll(".ladowanie").length === 0, null, { timeout: 8000 });
  wynik("stany: po wczytaniu pojawiają się liczby", (await strona.locator(".statystyki-statystyka").count()) === 7);
  await stub("/_scenariusz", { odwiedziny: "blad", odwiedzinyOpoznienie_ms: 0 });
  await odswiez("#/odwiedziny?okres=90");
  await naZywo(strona);
  await strona.locator(".komunikat-krytyczne").waitFor({ timeout: 8000 });
  wynik("stany: błąd usługi mówi, co się stało, i daje „Spróbuj ponownie”", /nie odpowiedział na czas/.test(await strona.locator(".komunikat").innerText()) && (await strona.locator("button", { hasText: "Spróbuj ponownie" }).count()) === 1);
  await stub("/_scenariusz", { odwiedziny: "ok" });
  await strona.locator("button", { hasText: "Spróbuj ponownie" }).click();
  await strona.locator(".statystyki-statystyka").first().waitFor({ timeout: 8000 });
  wynik("stany: ponowienie po błędzie pokazuje dane", (await strona.locator(".komunikat-krytyczne").count()) === 0);
  await stub("/_scenariusz", { odwiedziny: "pusto" });
  await odswiez("#/odwiedziny?okres=30");
  await naZywo(strona);
  await strona.waitForFunction(() => /nie ma odwiedzin/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("stany: pusty okres mówi, że nie ma odwiedzin, i nie pokazuje „NaN”", !/NaN|undefined/.test(await strona.locator("#widok").innerText()));
  await stub("/_scenariusz", { odwiedziny: "wczytywanie" });
  await odswiez("#/odwiedziny?okres=7");
  await naZywo(strona);
  await strona.waitForFunction(() => /Trwa wczytywanie historii/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("stany: trwające wczytywanie historii jest zaznaczone", true);
  await stub("/_scenariusz", { odwiedziny: "brak-serwera" });
  await odswiez("#/odwiedziny?okres=30");
  await naZywo(strona);
  await strona.waitForFunction(() => /Brak danych z serwera danaco-server/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("stany: brak odpowiedzi drugiego serwera nie ukrywa danych pierwszego", (await strona.locator(".statystyki-statystyka").count()) > 0);
  await przejdz(strona, "#/odwiedziny?okres=wlasny");
  wynik("stany: własny okres bez dat prosi o wybór dat", /Wybierz datę/.test(await strona.locator("#widok").innerText()));
  await stub("/_scenariusz", { odwiedziny: "ok" });
  await odswiez("#/odwiedziny", "offline.html");
  await strona.waitForFunction(() => /dostępne, gdy strona ma połączenie/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  wynik("stany: strona otwarta z pliku mówi, że statystyki wymagają połączenia", true);
  wynik("stany: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOdwiedzinHierarchii(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/odwiedziny"));
  await naZywo(strona);
  await strona.locator("#tabela-odw-witryny").waitFor({ timeout: 8000 });
  const wiersze = (await strona.locator("#tabela-odw-witryny tbody tr").allInnerTexts()).map((t) => t.replace(/\s+/g, " ").trim());
  wynik("hierarchia: główna tabela ma tylko witryny z dziennikiem i domenę usług bez witryny", wiersze.length === 3 && /^danaco-nexus\.pl/.test(wiersze[0]) && /^e-kancelaria\.app/.test(wiersze[1]) && /^example\.org domena bez witryny, tylko usługi Usługi: 1\s*$/.test(wiersze[2]), wiersze.join(" || "));
  wynik("hierarchia: alias jest doliczony do witryny głównej i nie ma własnego wiersza", /razem z: www\.danaco-nexus\.pl/.test(wiersze[0]) && !wiersze.some((w) => /^www\.danaco-nexus\.pl/.test(w)) && /800/.test(wiersze[0]), wiersze[0]);
  wynik("hierarchia: usługi domeny są zwiniętym wierszem pod domeną", (await strona.locator("#tabela-odw-witryny details.odwiedziny-uslugi-domeny").count()) === 2 && (await strona.locator("#tabela-odw-witryny details.odwiedziny-uslugi-domeny[open]").count()) === 0);
  await strona.locator("#tabela-odw-witryny details.odwiedziny-uslugi-domeny summary").first().click();
  const uslugi = await strona.locator("#tabela-odw-witryny details.odwiedziny-uslugi-domeny").first().innerText();
  wynik("hierarchia: rozwinięte usługi pokazują nazwę, odwiedziny, gości i odsłony", /Usługi: 1/.test(uslugi) && /panel\.example\.pl · 12 odwiedzin, goście 10, 30 odsłon/.test(uslugi.replace(/\s+/g, " ")), uslugi);
  const sekcje = await strona.locator("details.odwiedziny-sekcja-hostow summary").allInnerTexts();
  wynik("hierarchia: sekcje testowe, techniczne, zaparkowane i hosty bez dziennika są zwinięte", sekcje.length === 4 && /^Testowe: 1$/.test(sekcje[0].trim()) && /^Techniczne: 1 z dziennikiem, 2 razem$/.test(sekcje[1].trim())
    && /^Zaparkowane: 0 z dziennikiem, 1 razem$/.test(sekcje[2].trim()) && /^Hosty bez dziennika: 3$/.test(sekcje[3].trim()) && (await strona.locator("details.odwiedziny-sekcja-hostow[open]").count()) === 0, sekcje.join(" | "));
  await strona.locator("details.odwiedziny-sekcja-hostow summary", { hasText: "Testowe" }).click();
  wynik("hierarchia: rozwinięta sekcja testowa pokazuje hosty testowe", /test\.example\.pl/.test(await strona.locator("#tabela-odw-hosty-testowe").innerText()));
  await strona.locator("details.odwiedziny-sekcja-hostow summary", { hasText: "Hosty bez dziennika" }).click();
  const brak = (await strona.locator("details.odwiedziny-sekcja-hostow", { hasText: "Hosty bez dziennika" }).innerText()).replace(/\s+/g, " ");
  wynik("hierarchia: lista hostów bez dziennika wymienia grupę każdego hosta", /bez-ruchu\.example\.pl \(witryna\)/.test(brak) && /autoconfig\.example\.pl \(techniczny\)/.test(brak) && /parkowana\.example\.pl \(zaparkowany\)/.test(brak), brak);
  const kpi = (await strona.locator(".statystyki-statystyka .k-etykieta").allTextContents());
  wynik("hierarchia: niepewni są osobną liczbą obok odwiedzin", kpi[0] === "Odwiedziny" && kpi[1] === "Niepewni" && (await strona.locator(".statystyki-statystyka .k-liczba").nth(1).innerText()).trim() === "300");
  const uwaga = await strona.locator("#widok").innerText();
  wynik("hierarchia: zmiana źródła danych (Cloudflare) jest opisana nad liczbami", /Uwaga do porównania okresów \(e-kancelaria\.app, od 7 paź\)[^.]*: Od 7 października witryna jest za Cloudflare/.test(uwaga.replace(/\s+/g, " ")), uwaga.slice(0, 300));
  wynik("hierarchia: próby błędnych adresów robotów są osobno od wizyt robotów", /Skaner podatności/.test(await strona.locator("#tabela-odw-proby").innerText()) && /7\s?000/.test(await strona.locator("#tabela-odw-proby").innerText())
    && /Wizyty niepewne/.test(await strona.locator("#widok").innerText()) && /Zagraniczne wejście bezpośrednie/.test(await strona.locator("#tabela-odw-niepewni").innerText()));
  wynik("hierarchia: kampania Google Ads ma rozbicie na kampanie", /wiosna \(Google Ads\)/.test(await strona.locator("#tabela-odw-kampanie").innerText()));
  wynik("hierarchia: nazwa kampanii z kodem HTML jest wyświetlana jako tekst i nie wykonuje skryptu", (await strona.locator("#tabela-odw-kampanie script").count()) === 0
    && /<script>window\.__xss=1<\/script> \(Google Ads\)/.test(await strona.locator("#tabela-odw-kampanie").innerText()) && (await strona.evaluate(() => window.__xss)) === undefined);
  const przyciski = await strona.locator('[aria-label="Grupa witryn"] button').allTextContents();
  wynik("hierarchia: przełącznik zakresu zawiera grupy techniczne i zaparkowane", przyciski.join("|") === "Witryny|Usługi|Witryny i usługi|Testowe|Techniczne|Zaparkowane", przyciski.join("|"));
  await strona.getByRole("button", { name: "Techniczne", exact: true }).click();
  await czekajNaPytanie(strona, "grupa=techniczne");
  wynik("hierarchia: zakres „Techniczne” trafia do zapytania", /grupa=techniczne/.test(await ostatniePytanie("przeglad?")));
  const bezOpisu = await strona.evaluate(() => [...document.querySelectorAll("#widok button, #widok select, #widok input, #widok summary")].filter((e) => !e.closest("[data-opis]") && !e.closest("[data-opis-ref]")).map((e) => e.id || e.textContent.trim()));
  wynik("hierarchia: każdy nowy przełącznik ma opis w dymku", bezOpisu.length === 0, bezOpisu.join(" | "));
  await przejdz(strona, "#/odwiedziny/wizyty");
  await strona.locator("#tabela-wizyty").waitFor({ timeout: 8000 });
  const kto = await strona.locator('[aria-label="Kto"] button').allTextContents();
  wynik("hierarchia: lista wizyt ma filtry „Niepewni” i „Próby”", kto.join("|") === "Ludzie|Niepewni|Zalogowani|Roboty|Próby|Wszyscy", kto.join("|"));
  wynik("hierarchia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOdwiedzinWTelefonie(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc: 400 });
  for (const trasa of ["#/odwiedziny", "#/odwiedziny/wizyty", "#/odwiedziny/google", "#/odwiedziny/wizyty/" + encodeURIComponent("danaco-nexus:1")]) {
    await strona.goto(plik("zywa.html", trasa));
    await naZywo(strona);
    await strona.waitForFunction(() => !document.querySelector(".ladowanie") && document.querySelector("#tytul-widoku"), null, { timeout: 8000 });
    await strona.evaluate(() => document.fonts.ready);
    await strona.waitForTimeout(300);
    const przewijanie = await strona.evaluate(() => ({
      szerokosc: document.querySelector("#tresc").scrollWidth, okno: window.innerWidth,
      szeroki: [...document.querySelectorAll("#tresc *")].filter((e) => e.getBoundingClientRect().right > window.innerWidth + 1 && e.getClientRects().length).slice(0, 4).map((e) => e.tagName + "." + e.className),
    }));
    wynik(`telefon ${trasa}: strona nie przewija się w poziomie`, przewijanie.szerokosc <= przewijanie.okno + 1, JSON.stringify(przewijanie));
  }
  await strona.goto(plik("zywa.html", "#/odwiedziny"));
  await naZywo(strona);
  await strona.locator("#tabela-odw-zrodla").waitFor({ timeout: 8000 });
  const zwiniete = await strona.evaluate(() => { const d = document.querySelector("details.odwiedziny-filtry-zwijane"); return d ? { otwarte: d.open, tekst: d.querySelector("summary").textContent, licznik: document.querySelector(".statystyki-statystyka").getBoundingClientRect().top } : null; });
  wynik("telefon: filtry są zwinięte w jeden przycisk „Filtry”, a liczby zaczynają się wysoko", !!zwiniete && !zwiniete.otwarte && /^Filtry/.test(zwiniete.tekst) && zwiniete.licznik < 700, JSON.stringify(zwiniete));
  await strona.locator("details.odwiedziny-filtry-zwijane summary").click();
  wynik("telefon: przycisk „Filtry” rozwija okres, grupę i witrynę", (await strona.getByRole("button", { name: "30 dni", exact: true }).isVisible()) && (await strona.locator("#odw-witryna").isVisible()));
  wynik("telefon: tabele zestawień przechodzą w karty", (await strona.locator('#widok [data-dopasowanie="karty"]').count()) > 0);
  wynik("telefon: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Nagłówek: tematy główne i panel ze wszystkimi stronami ---------- */

// Dziesięć zakładek z rejestru tras (jedno słowo każda); grupy zakładki „Serwery”: Sprzęt, System, Łączność i Bezpieczeństwo.
const TEMATY_PASKA = [["pulpit", "Pulpit"], ["serwery", "Serwery"], ["maintenance", "Utrzymanie"], ["files", "Pliki"], ["witryny", "Witryny"], ["statistics", "Statystyka"], ["office", "Biuro"],
  ["agents", "Agenci"], ["configuration", "Konfiguracja"], ["settings", "Ustawienia"]];
const OBSZARY_SERWERA = ["alarmy", "procesor", "pamiec", "dyski", "uslugi", "zadania", "automatyzacje", "kontenery", "procesy", "maszyny", "siec", "polaczenia", "sesje", "agenci", "kosz", "kopie", "aktualizacje",
  "dostep", "uwierzytelnienia", "konta", "zapora", "dzienniki", "witryny", "danaco-too", "trend", "centrum-napraw", "naprawy"];
const ZRZUTY = process.env.DANACO_ZRZUTY || null;
const zrzut = async (strona, nazwa) => { if (ZRZUTY) await strona.screenshot({ path: path.join(ZRZUTY, nazwa + ".png") }); };

// Chwile wejścia kursora, otwarcia, wyjścia i zamknięcia panelu mierzone w przeglądarce, bo opóźnienia to dziesiątki milisekund.
const zmierzCzasyPanelu = (strona) => strona.evaluate(() => {
  const gora = document.getElementById("gora");
  const panel = document.getElementById("panel-nawigacji");
  window.__czasyPanelu = { wejscie: null, otwarty: null, wyjscie: null, zamkniety: null };
  gora.addEventListener("pointerenter", () => { window.__czasyPanelu.wejscie = performance.now(); });
  gora.addEventListener("pointerleave", () => { window.__czasyPanelu.wyjscie = performance.now(); });
  new MutationObserver(() => { window.__czasyPanelu[panel.hidden ? "zamkniety" : "otwarty"] = performance.now(); }).observe(panel, { attributes: true, attributeFilter: ["hidden"] });
});
const ukladPanelu = (strona) => strona.evaluate(() => {
  const panel = document.getElementById("panel-nawigacji");
  const okno = document.documentElement.clientWidth;
  const problemy = [];
  if (document.documentElement.scrollWidth > window.innerWidth) problemy.push("strona " + document.documentElement.scrollWidth + " > " + window.innerWidth);
  if (panel.scrollWidth > panel.clientWidth + 1) problemy.push("panel " + panel.scrollWidth + " > " + panel.clientWidth);
  for (const el of panel.querySelectorAll("*")) {
    if (el.getClientRects().length && el.getBoundingClientRect().right > okno + 1) { problemy.push("poza oknem: " + el.className + " «" + el.textContent.trim().slice(0, 30) + "»"); break; }
  }
  const r = panel.getBoundingClientRect();
  return { problemy, lewy: Math.round(r.left), szerokosc: Math.round(r.width), okno, wysokosc: Math.round(r.height), tlo: getComputedStyle(panel).backgroundColor, animacja: getComputedStyle(panel).animationName };
});

async function scenariuszNaglowka(przegladarka) {
  // Okno wysokie (1300 px): pełna mapa menu ma ok. 860 px, więc kursor „poza nagłówkiem i panelem” leży poniżej niej.
  const { kontekst, strona, bledy } = await otworz(przegladarka, { wysokosc: 1300 });
  const panel = strona.locator("#panel-nawigacji");
  const przycisk = strona.locator("#przycisk-panelu");
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  const serwery = stanBazowy().kolejnosc;
  const [pierwszy, drugi] = serwery;
  const tematy = await strona.evaluate(() => [...document.querySelectorAll("#nawigacja-glowna a")].map((a) => [a.getAttribute("data-temat"), a.firstChild.textContent.trim()]));
  wynik("nagłówek: w pasku tylko zakładki główne w ustalonej kolejności", JSON.stringify(tematy) === JSON.stringify(TEMATY_PASKA), JSON.stringify(tematy));
  wynik("nagłówek: panel jest domyślnie zamknięty, przycisk ma aria-expanded i aria-controls", (await panel.isHidden()) && (await przycisk.getAttribute("aria-expanded")) === "false" && (await przycisk.getAttribute("aria-controls")) === "panel-nawigacji");
  wynik("nagłówek: na pulpicie bieżący jest temat Pulpit", (await strona.locator('#nawigacja-glowna a[aria-current="page"]').allInnerTexts()).map((t) => t.trim().toLowerCase()).join("|") === "pulpit");
  await zrzut(strona, "naglowek-1366-zamkniety");

  // Najechanie kursorem na pasek wysuwa panel po ok. 150 ms, zjechanie zamyka go po ok. 250 ms.
  await zmierzCzasyPanelu(strona);
  await strona.mouse.move(700, 1100);
  await strona.mouse.move(600, 36);
  await panel.waitFor({ state: "visible", timeout: 3000 });
  const czasy1 = await strona.evaluate(() => window.__czasyPanelu);
  const opoznienieOtwarcia = czasy1.otwarty - czasy1.wejscie;
  wynik("nagłówek: najechanie na pasek wysuwa panel po krótkim opóźnieniu (ok. 150 ms)", opoznienieOtwarcia >= 100 && opoznienieOtwarcia <= 500, Math.round(opoznienieOtwarcia) + " ms");
  wynik("nagłówek: otwarty panel ustawia aria-expanded na true", (await przycisk.getAttribute("aria-expanded")) === "true");
  const uklad = await ukladPanelu(strona);
  wynik("nagłówek: panel zajmuje całą szerokość okna, ma pełne tło i nie wywołuje przewijania w poziomie", uklad.lewy === 0 && uklad.szerokosc === uklad.okno && !/rgba\(0, 0, 0, 0\)/.test(uklad.tlo) && uklad.problemy.length === 0, JSON.stringify(uklad));
  wynik("nagłówek: pełna mapa mieści się w oknie 1080 px bez własnego przewijania (najwyżej 1008 px pod nagłówkiem)", uklad.wysokosc <= 1008 && await panel.evaluate((el) => el.scrollHeight <= el.clientHeight), uklad.wysokosc + " px");
  await zrzut(strona, "naglowek-1366-otwarty");

  const tresc = await strona.evaluate(() => ({
    adresy: [...document.querySelectorAll("#panel-nawigacji a[href]")].map((a) => a.getAttribute("href")),
    bezOpisu: [...document.querySelectorAll("#panel-nawigacji .panel-nawigacji-link")].filter((a) => !a.querySelector(".panel-nawigacji-link-opis").textContent.trim()).map((a) => a.textContent),
    etykiety: [...document.querySelectorAll("#panel-nawigacji .k-etykieta")].map((e) => e.textContent.trim()),
    naglowki: [...document.querySelectorAll("#panel-nawigacji .panel-nawigacji-temat-link")].map((a) => a.firstChild.textContent.trim()),
    serwery: [...document.querySelectorAll("#panel-nawigacji .panel-nawigacji-serwer")].map((b) => [b.querySelector(".panel-nawigacji-serwer-nazwa").textContent.trim(), b.getAttribute("aria-pressed")]),
  }));
  // „Naprawy”, „Sesje Claude” i „Agenci i konta modelu” nie mają własnych pozycji: są scalone z „Naprawy” (Centrum napraw) i „Sesje” (strona #/sesje); adresy obszarów działają.
  const oczekiwane = [...OBSZARY_SERWERA.filter((o) => !["agenci", "naprawy", "sesje"].includes(o)).map((o) => "#/serwer/" + pierwszy + "/" + o), "#/sesje", "#/serwer/" + pierwszy, "#/serwer/" + pierwszy + "/pliki", "#/serwer/" + pierwszy + "/konfiguracja", "#/dodaj-serwer", "#/", "#/strony",
    "#/odwiedziny", "#/odwiedziny/wizyty", "#/odwiedziny/google", "#/poczta", "#/pomoc", "#/profil", "#/drukarka", "#/zlecenia", "#/koszty", "#/konta-modelu", "#/danaco-config", "#/dostepy", "#/wydania"];
  const brakujace = oczekiwane.filter((a) => !tresc.adresy.includes(a));
  wynik("nagłówek: panel zawiera wszystkie obszary serwera (poza dwoma scalonymi) i pozostałe strony programu", brakujace.length === 0, "brakuje: " + brakujace.join(", "));
  wynik("nagłówek: każda pozycja panelu ma jednozdaniowy opis", tresc.bezOpisu.length === 0, tresc.bezOpisu.join(" | "));
  // Kolejność nagłówków kolumn wynika z układu pełnej mapy w rejestrze tras (`MENU_LAYOUT`), a nie ze stałej listy w teście.
  const rejestr = await import(require("url").pathToFileURL(path.join(__dirname, "..", "..", "szablon", "wspolne", "route-registry.js")).href);
  const naglowkiMapy = rejestr.MENU_LAYOUT.flat().map((tematId) => rejestr.TOPICS.find((x) => x.id === tematId).label);
  wynik("nagłówek: panel grupuje serwer na Sprzęt, System, Łączność i Bezpieczeństwo, a zakładki mają nagłówki-skróty", ["Sprzęt", "System", "Łączność", "Bezpieczeństwo"].every((g) => tresc.etykiety.includes(g))
    && tresc.naglowki.join("|") === naglowkiMapy.join("|"), JSON.stringify([tresc.etykiety, tresc.naglowki, naglowkiMapy]));
  wynik("nagłówek: wybór serwera w panelu ma wszystkie serwery, domyślnie pierwszy", JSON.stringify(tresc.serwery) === JSON.stringify(serwery.map((n, i) => [n, i === 0 ? "true" : "false"])), JSON.stringify(tresc.serwery));
  wynik("nagłówek: pozycje Sprzętu to procesor, pamięć, dyski i ostatnia godzina", await panel.locator(".panel-nawigacji-grupa", { has: strona.locator(".k-etykieta", { hasText: /^Sprzęt$/ }) }).locator(".panel-nawigacji-link-gora").allInnerTexts().then((t) => t.map((x) => x.trim()).join("|") === "Procesor|Pamięć|Dyski|Ostatnia godzina"));

  // Przejście kursora z paska do panelu nie zamyka go.
  await strona.mouse.move(600, 300, { steps: 6 });
  await strona.waitForTimeout(500);
  wynik("nagłówek: przejście kursora z paska do panelu nie zamyka panelu", await panel.isVisible());

  // Wybór serwera zmienia obszary, ale nie zamyka panelu.
  await panel.locator(".panel-nawigacji-serwer", { hasText: drugi }).click();
  const poWyborze = await strona.evaluate(() => [...document.querySelectorAll("#panel-nawigacji a[href]")].map((a) => a.getAttribute("href")));
  wynik("nagłówek: wybór serwera przełącza adresy obszarów i zostawia panel otwarty", poWyborze.includes("#/serwer/" + drugi + "/dyski") && !poWyborze.includes("#/serwer/" + pierwszy + "/dyski") && (await panel.isVisible()) && (await panel.locator(".panel-nawigacji-serwer[aria-pressed=true]").innerText()).includes(drugi));
  wynik("nagłówek: skrót Serwery w pasku prowadzi do serwera wybranego w panelu", (await strona.locator('#nawigacja-glowna a[data-temat="serwery"]').getAttribute("href")) === "#/serwer/" + drugi);

  // Wybór pozycji przechodzi do trasy i zamyka panel.
  await panel.locator('a[href="#/serwer/' + drugi + '/dyski"]').click();
  await panel.waitFor({ state: "hidden", timeout: 3000 });
  await czekajNaTytul(strona, /Dyski/);
  wynik("nagłówek: wybór pozycji przechodzi do trasy i zamyka panel", (await strona.evaluate(() => location.hash)) === "#/serwer/" + drugi + "/dyski" && (await przycisk.getAttribute("aria-expanded")) === "false");
  await strona.waitForTimeout(500);
  wynik("nagłówek: po wyborze pozycji panel nie otwiera się sam, choć kursor jest nad paskiem lub panelem", await panel.isHidden());
  wynik("nagłówek: na stronie obszaru bieżący jest temat Serwery", (await strona.locator('#nawigacja-glowna a[aria-current="page"]').allInnerTexts()).map((t) => t.replace(/\d+$/, "").trim().toLowerCase()).join("|") === "serwery");

  await strona.mouse.move(700, 1100);
  await strona.mouse.move(600, 36);
  await panel.waitFor({ state: "visible", timeout: 3000 });
  wynik("nagłówek: w panelu bieżąca pozycja ma aria-current, a serwer trasy jest wybrany", (await panel.locator('a[aria-current="page"]').evaluateAll((a) => a.map((x) => x.getAttribute("href")))).includes("#/serwer/" + drugi + "/dyski") && (await panel.locator(".panel-nawigacji-serwer[aria-pressed=true]").innerText()).includes(drugi));
  await strona.mouse.move(700, 1200);
  await panel.waitFor({ state: "hidden", timeout: 3000 });
  const czasy2 = await strona.evaluate(() => window.__czasyPanelu);
  const opoznienieZamkniecia = czasy2.zamkniety - czasy2.wyjscie;
  wynik("nagłówek: zjechanie kursorem z nagłówka zamyka panel po krótkim opóźnieniu (ok. 250 ms)", opoznienieZamkniecia >= 200 && opoznienieZamkniecia <= 800, Math.round(opoznienieZamkniecia) + " ms");
  const poZamknieciu = await strona.evaluate(() => ({ display: getComputedStyle(document.getElementById("panel-nawigacji")).display, nad: !!document.elementFromPoint(683, 200).closest("#panel-nawigacji") }));
  wynik("nagłówek: zamknięty panel nie przykrywa treści", poZamknieciu.display === "none" && !poZamknieciu.nad, JSON.stringify(poZamknieciu));

  // Skróty tematów w pasku.
  await strona.locator('#nawigacja-glowna a[data-temat="serwery"]').click();
  await czekajNaTytul(strona, new RegExp(drugi));
  wynik("nagłówek: temat Serwery w pasku jest skrótem do bieżącego serwera", (await strona.evaluate(() => location.hash)) === "#/serwer/" + drugi);
  await strona.locator('#nawigacja-glowna a[data-temat="witryny"]').click();
  await czekajNaTytul(strona, /^Strony i usługi$/);
  wynik("nagłówek: temat Witryny i ruch w pasku prowadzi do stron i ma znacznik niedziałających", (await strona.evaluate(() => location.hash)) === "#/strony" && /1/.test(await strona.locator('#nawigacja-glowna a[data-temat="witryny"]').innerText()));
  await strona.locator('#nawigacja-glowna a[data-temat="pulpit"]').click();
  await czekajNaTytul(strona, /./);
  wynik("nagłówek: temat Pulpit w pasku prowadzi na pulpit", (await strona.evaluate(() => location.hash)) === "#/");
  await strona.mouse.move(700, 1100);
  await strona.waitForTimeout(500);

  // Klawiatura: strzałka w dół na temacie otwiera panel w jego kolumnie, Esc zamyka i oddaje fokus.
  await strona.locator('#nawigacja-glowna a[data-temat="office"]').focus();
  await strona.keyboard.press("ArrowDown");
  await panel.waitFor({ state: "visible", timeout: 3000 });
  wynik("nagłówek: strzałka w dół na zakładce otwiera panel i ustawia fokus w jej kolumnie", await strona.evaluate(() => { const k = document.activeElement.closest("[data-temat]"); return !!k && k.getAttribute("data-temat") === "office" && document.getElementById("panel-nawigacji").contains(document.activeElement); }));
  await strona.keyboard.press("Escape");
  wynik("nagłówek: Esc zamyka panel i oddaje fokus na zakładkę, z której go otwarto", (await panel.isHidden()) && (await strona.evaluate(() => document.activeElement.getAttribute("data-temat"))) === "office" && (await przycisk.getAttribute("aria-expanded")) === "false");
  await przycisk.focus();
  await strona.keyboard.press("Enter");
  await panel.waitFor({ state: "visible", timeout: 3000 });
  const pierwszyFokus = await strona.evaluate(() => document.activeElement.getAttribute("href"));
  await strona.keyboard.press("Tab");
  const drugiFokus = await strona.evaluate(() => ({ href: document.activeElement.getAttribute("href"), wPanelu: document.getElementById("panel-nawigacji").contains(document.activeElement) }));
  wynik("nagłówek: Enter na przycisku otwiera panel, a Tab przechodzi po jego pozycjach", (await przycisk.getAttribute("aria-expanded")) === "true" && !!pierwszyFokus && drugiFokus.wPanelu && drugiFokus.href !== pierwszyFokus, pierwszyFokus + " -> " + drugiFokus.href);
  await strona.keyboard.press("Escape");
  wynik("nagłówek: Esc po otwarciu przyciskiem oddaje fokus przyciskowi", (await panel.isHidden()) && (await strona.evaluate(() => document.activeElement.id)) === "przycisk-panelu");
  await strona.keyboard.press("Enter");
  await panel.waitFor({ state: "visible", timeout: 3000 });
  await panel.locator("a[href]").last().focus();
  await strona.keyboard.press("Tab");
  wynik("nagłówek: Tab za ostatnią pozycją wyprowadza z panelu i zamyka go", await panel.isHidden());

  // Kliknięcie poza nagłówkiem zamyka panel otwarty przyciskiem; przycisk działa też jako przełącznik.
  await przycisk.click();
  await panel.waitFor({ state: "visible", timeout: 3000 });
  await strona.mouse.move(700, 1100);
  await strona.waitForTimeout(500);
  wynik("nagłówek: panel otwarty przyciskiem nie zamyka się po zjechaniu kursorem", await panel.isVisible());
  await strona.evaluate(() => document.getElementById("tresc").click());
  wynik("nagłówek: kliknięcie poza nagłówkiem zamyka panel", await panel.isHidden());
  await przycisk.click();
  await panel.waitFor({ state: "visible", timeout: 3000 });
  await przycisk.click();
  wynik("nagłówek: przycisk działa jak przełącznik", await panel.isHidden());

  await strona.mouse.move(700, 1100);
  await strona.locator("#gora .naglowek-logo").hover();
  await panel.waitFor({ state: "visible", timeout: 3000 });
  await strona.keyboard.press("Escape");
  wynik("nagłówek: Esc zamyka także panel otwarty najechaniem", await panel.isHidden());
  // Najechanie na przyciski po prawej (odśwież, wyloguj, stan) nie otwiera panelu; logo i pasek tematów tak.
  await strona.mouse.move(700, 1100);
  const odswiez = await strona.locator("#przycisk-odswiez").boundingBox();
  await strona.mouse.move(odswiez.x + odswiez.width / 2, odswiez.y + odswiez.height / 2, { steps: 4 });
  await strona.mouse.move(odswiez.x + 3 + odswiez.width / 2, odswiez.y + odswiez.height / 2, { steps: 4 });
  await strona.waitForTimeout(500);
  wynik("nagłówek: najechanie na przyciski po prawej nie otwiera panelu", await panel.isHidden());
  const temat = await strona.locator('#nawigacja-glowna a[data-temat="office"]').boundingBox();
  await strona.mouse.move(temat.x + temat.width / 2, temat.y + temat.height / 2, { steps: 6 });
  await panel.waitFor({ state: "visible", timeout: 3000 });
  wynik("nagłówek: dojechanie z przycisków po prawej na pasek tematów otwiera panel", true);
  await strona.mouse.move(700, 1200);
  await panel.waitFor({ state: "hidden", timeout: 3000 });

  // Dostępność: tematy i grupy jako nagłówki, sekcje z nazwami, opis pozycji poza nazwą linku.
  await przycisk.click();
  await panel.waitFor({ state: "visible", timeout: 3000 });
  const dostepnosc = await strona.evaluate(() => {
    const p = document.getElementById("panel-nawigacji");
    const ids = [...p.querySelectorAll("[id]")].map((e) => e.id);
    return {
      naglowki: [...p.querySelectorAll("h2, h3")].map((n) => n.tagName.toLowerCase() + ":" + n.textContent.trim().replace(/\d+$/, "")),
      landmarkiTematow: p.querySelectorAll("section").length,
      grupyBezNazwy: [...p.querySelectorAll('[role="group"]')].filter((g) => !document.getElementById(g.getAttribute("aria-labelledby"))).length,
      opisyZleOdwolane: [...p.querySelectorAll("a.panel-nawigacji-link")].filter((a) => { const d = document.getElementById(a.getAttribute("aria-describedby")); return !d || !d.textContent.trim(); }).length,
      powtorzoneId: ids.length - new Set(ids).size,
    };
  });
  wynik("nagłówek: zakładki (h2) i grupy (h3) panelu są nagłówkami, zakładki nie są dodatkowymi landmarkami, grupy mają nazwy, opisy i identyfikatory są poprawne",
    dostepnosc.naglowki.filter((n) => n.startsWith("h2:")).length === 10 && ["h3:Serwer", "h3:Sprzęt", "h3:System", "h3:Łączność", "h3:Bezpieczeństwo"].every((n) => dostepnosc.naglowki.includes(n))
    && dostepnosc.landmarkiTematow === 0 && dostepnosc.grupyBezNazwy === 0 && dostepnosc.opisyZleOdwolane === 0 && dostepnosc.powtorzoneId === 0, JSON.stringify(dostepnosc));
  wynik("nagłówek: nazwa linku pozycji to sam tytuł, a opis jest opisem dostępnościowym", (await panel.getByRole("link", { name: "Dyski", exact: true }).count()) === 1
    && (await panel.getByRole("link", { name: "Dyski", exact: true }).first().getAttribute("aria-describedby")) !== null);
  const strony = await strona.evaluate(() => {
    const a = [...document.querySelectorAll("#panel-nawigacji a.panel-nawigacji-link")].find((x) => x.getAttribute("href") === "#/strony");
    const t = a.querySelector(".panel-nawigacji-link-gora");
    const tytul = t.firstChild;
    const r = document.createRange();
    r.selectNodeContents(tytul);
    return { tytulPrawy: Math.round(r.getBoundingClientRect().right), znacznikLewy: Math.round(t.querySelector(".naglowek-znacznik-liczby").getBoundingClientRect().left) };
  });
  wynik("nagłówek: znacznik przy pozycji Strony leży tuż obok tytułu", strony.znacznikLewy - strony.tytulPrawy < 24, JSON.stringify(strony));
  const sumaPlakietek = await strona.evaluate(() => [...document.querySelectorAll("#panel-nawigacji .panel-nawigacji-serwer .naglowek-znacznik-liczby")].reduce((a, e) => a + (e.textContent === "!" ? 1 : Number(e.textContent)), 0));
  wynik("nagłówek: plakietka tematu Serwery to suma plakietek serwerów w panelu", Number(await strona.locator('#nawigacja-glowna a[data-temat="serwery"] .naglowek-znacznik-liczby').innerText()) === sumaPlakietek && sumaPlakietek > 0, String(sumaPlakietek));

  // Ctrl i inne modyfikatory nie zamykają panelu; wybór serwera bez przejścia nie zmienia skrótu po zamknięciu.
  await strona.evaluate(() => document.addEventListener("click", (e) => e.preventDefault(), { once: true }));
  await panel.locator('a[href="#/serwer/' + pierwszy + '/dyski"]').dispatchEvent("click", { ctrlKey: true, bubbles: true, cancelable: true });
  wynik("nagłówek: kliknięcie pozycji z Ctrl nie zamyka panelu", await panel.isVisible());
  await panel.locator(".panel-nawigacji-serwer", { hasText: drugi }).click();
  await strona.keyboard.press("Escape");
  wynik("nagłówek: wybór serwera w panelu bez przejścia nie zmienia skrótu Serwery po zamknięciu", (await panel.isHidden()) && (await strona.locator('#nawigacja-glowna a[data-temat="serwery"]').getAttribute("href")) === "#/serwer/" + pierwszy);
  wynik("nagłówek: brak błędów skryptu (kursor i klawiatura)", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();

  for (const schemat of ["light", "dark"]) {
    const ctx = await otworz(przegladarka, { schemat });
    await ctx.strona.goto(plik("zywa.html", "#/serwer/" + pierwszy + "/uslugi"));
    await naZywo(ctx.strona);
    await ctx.strona.locator("#przycisk-panelu").click();
    await ctx.strona.locator("#panel-nawigacji").waitFor({ state: "visible" });
    const u = await ukladPanelu(ctx.strona);
    // Kontrast liczy się dopiero po zakończeniu animacji wejścia, bo w jej trakcie panel jest półprzezroczysty.
    await ctx.strona.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished)));
    wynik(`nagłówek (${schemat === "dark" ? "system ciemny" : "system jasny"}): panel bez przepełnienia, z pełnym tłem i animacją wejścia`, u.problemy.length === 0 && !/rgba\(0, 0, 0, 0\)/.test(u.tlo) && u.animacja === "panel-wejscie", JSON.stringify(u));
    await zrzut(ctx.strona, "naglowek-1366-" + schemat);
    const axe = zrodloAxe();
    if (axe !== null) {
      await ctx.strona.evaluate(axe);
      const naruszenia = await ctx.strona.evaluate(async () => {
        const w = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } });
        return w.violations.map((v) => `${v.id} (${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")})`);
      });
      wynik(`nagłówek (${schemat === "dark" ? "system ciemny" : "system jasny"}): otwarty panel bez naruszeń axe-core`, naruszenia.length === 0, naruszenia.join("; "));
    }
    await ctx.kontekst.close();
  }

  const ruch = await otworz(przegladarka, { ruch: "reduce" });
  await ruch.strona.goto(plik("zywa.html", "#/"));
  await naZywo(ruch.strona);
  await ruch.strona.locator("#przycisk-panelu").click();
  await ruch.strona.locator("#panel-nawigacji").waitFor({ state: "visible" });
  wynik("nagłówek: przy ograniczonym ruchu panel pojawia się bez animacji", (await ukladPanelu(ruch.strona)).animacja === "none");
  await ruch.kontekst.close();

  // Telefon: panel jako pełnoekranowa lista ze zwijanymi grupami.
  const tel = await otworz(przegladarka, { szerokosc: 400, wysokosc: 800, dotyk: true });
  const p2 = tel.strona.locator("#panel-nawigacji");
  const przycisk2 = tel.strona.locator("#przycisk-panelu");
  await tel.strona.goto(plik("zywa.html", "#/"));
  await naZywo(tel.strona);
  wynik("nagłówek (400 px): pasek tematów jest ukryty, a przycisk panelu widoczny", (await tel.strona.locator("#nawigacja-glowna").isHidden()) && (await przycisk2.isVisible()));
  await przycisk2.tap();
  await p2.waitFor({ state: "visible" });
  const u2 = await ukladPanelu(tel.strona);
  wynik("nagłówek (400 px): dotknięcie przycisku otwiera panel na cały ekran bez przewijania w poziomie", (await przycisk2.getAttribute("aria-expanded")) === "true" && u2.problemy.length === 0 && u2.szerokosc === 400 && u2.wysokosc >= 800 - 60 - 2, JSON.stringify(u2));
  const przyciskiTematow = tel.strona.locator(".panel-nawigacji-temat-przycisk");
  wynik("nagłówek (400 px): zakładki z podstronami to zwijane grupy (akordeon), Pulpit to zwykła pozycja", (await przyciskiTematow.count()) === 9 && (await p2.locator(".panel-nawigacji-temat > a.panel-nawigacji-link").allInnerTexts()).length === 1);
  const stanGrup = () => przyciskiTematow.evaluateAll((b) => b.map((x) => x.getAttribute("aria-expanded")).join(","));
  const ROZWINIETE = (...numery) => Array.from({ length: 9 }, (_, i) => (numery.includes(i) ? "true" : "false")).join(",");
  wynik("nagłówek (400 px): domyślnie rozwinięta jest grupa Serwery", (await stanGrup()) === ROZWINIETE(0) && (await p2.getByRole("link", { name: /^Dyski/ }).isVisible()) && !(await p2.getByRole("link", { name: /^Strony/ }).isVisible()));
  await zrzut(tel.strona, "naglowek-400-otwarty");
  await przyciskiTematow.nth(3).tap();
  wynik("nagłówek (400 px): dotknięcie nagłówka grupy rozwija ją", (await stanGrup()) === ROZWINIETE(0, 3) && (await p2.getByRole("link", { name: /^Strony/ }).isVisible()));
  await przyciskiTematow.nth(3).tap();
  await przyciskiTematow.nth(0).tap();
  wynik("nagłówek (400 px): ponowne dotknięcie zwija grupę", (await stanGrup()) === ROZWINIETE() && !(await p2.getByRole("link", { name: /^Dyski/ }).isVisible()));
  await przyciskiTematow.nth(0).tap();
  await zrzut(tel.strona, "naglowek-400-serwery");
  const wTele = await ukladPanelu(tel.strona);
  wynik("nagłówek (400 px): rozwinięta grupa Serwery mieści się bez przewijania w poziomie", wTele.problemy.length === 0, JSON.stringify(wTele));
  await p2.getByRole("link", { name: /^Dyski/ }).tap();
  await p2.waitFor({ state: "hidden", timeout: 3000 });
  wynik("nagłówek (400 px): dotknięcie pozycji przechodzi do trasy i zamyka panel", (await tel.strona.evaluate(() => location.hash)) === "#/serwer/" + pierwszy + "/dyski");
  await przycisk2.tap();
  await p2.waitFor({ state: "visible" });
  await przycisk2.tap();
  wynik("nagłówek (400 px): dotknięcie przycisku zamyka otwarty panel", await p2.isHidden());
  wynik("nagłówek (400 px): brak błędów skryptu", tel.bledy.length === 0, JSON.stringify(tel.bledy));
  await tel.kontekst.close();

  // Ekran dotykowy z szerokim oknem: dotknięcie tematu w pasku tylko otwiera panel, a nagłówek kolumny prowadzi do skrótu.
  const tablet = await otworz(przegladarka, { szerokosc: 1366, wysokosc: 900, dotyk: true });
  const p3 = tablet.strona.locator("#panel-nawigacji");
  await tablet.strona.goto(plik("zywa.html", "#/"));
  await naZywo(tablet.strona);
  const bezNajechania = await tablet.strona.evaluate(() => window.matchMedia("(hover: none)").matches);
  if (bezNajechania) {
    await tablet.strona.locator('#nawigacja-glowna a[data-temat="witryny"]').tap();
    await p3.waitFor({ state: "visible" });
    wynik("nagłówek (ekran dotykowy 1366 px): dotknięcie tematu w pasku otwiera panel zamiast przechodzić", (await tablet.strona.evaluate(() => location.hash)) === "#/");
    await tablet.strona.locator('#nawigacja-glowna a[data-temat="witryny"]').tap();
    wynik("nagłówek (ekran dotykowy 1366 px): kolejne dotknięcie zamyka panel", await p3.isHidden());
    await tablet.strona.locator('#nawigacja-glowna a[data-temat="witryny"]').tap();
    await p3.waitFor({ state: "visible" });
    await p3.locator(".panel-nawigacji-temat-link", { hasText: "Witryny" }).tap();
    await czekajNaTytul(tablet.strona, /Strony/);
    wynik("nagłówek (ekran dotykowy 1366 px): nagłówek zakładki jest skrótem do jej strony głównej", (await tablet.strona.evaluate(() => location.hash)) === "#/strony" && (await p3.isHidden()));
  } else {
    console.log("POMIN  nagłówek: emulacja dotyku nie ustawia hover: none, pominięto sprawdzenie dotknięcia w szerokim oknie");
  }
  wynik("nagłówek (ekran dotykowy 1366 px): brak błędów skryptu", tablet.bledy.length === 0, JSON.stringify(tablet.bledy));
  await tablet.kontekst.close();

  // Progi nagłówka liczą się od jego szerokości: pełny pasek od 1330 px, wariant kompaktowy od 1024 px, a otwarty panel asystenta zawęża nagłówek.
  // Dziesięć zakładek mieści się bez przewijania od 1220 px (w tym w 1366 px); węższy pasek przewija się poziomo, ale zakładki zostają w jednym wierszu.
  const opisProgow = async (strona) => strona.evaluate(() => {
    const widoczny = (el) => el.getClientRects().length > 0 && getComputedStyle(el).display !== "none";
    const nav = document.getElementById("nawigacja-glowna");
    const linki = [...nav.querySelectorAll("a")].filter(widoczny);
    const witryny = nav.querySelector('[data-temat="witryny"]');
    const tekstStanu = document.querySelector("#stan-polaczenia .plakietka-tekst");
    return {
      gora: Math.round(document.getElementById("gora").getBoundingClientRect().width), tematy: linki.length, przepelnienie: nav.scrollWidth - nav.clientWidth,
      wiersze: new Set(linki.map((a) => Math.round(a.getBoundingClientRect().top))).size,
      witryny: witryny ? witryny.innerText.replace(/\d+$/, "").trim() : null, tekstStanuWidoczny: !!tekstStanu && tekstStanu.getBoundingClientRect().width > 2,
    };
  });
  for (const szerokosc of [1024, 1100, 1219, 1279, 1280, 1329, 1330, 1366, 1399, 1449, 1450, 1920]) {
    const ctx = await otworz(przegladarka, { szerokosc });
    await ctx.strona.goto(plik("zywa.html", "#/"));
    await naZywo(ctx.strona);
    // Zwykły stan połączenia: od 1366 px dziesięć zakładek mieści się w pasku bez przewijania.
    const zwykly = await opisProgow(ctx.strona);
    wynik(`nagłówek (${szerokosc} px): dziesięć zakładek w jednym wierszu${szerokosc >= 1220 ? " i bez przewijania paska" : " (węższy pasek się przewija)"}`, zwykly.tematy === 10 && zwykly.wiersze === 1 && (szerokosc < 1220 || zwykly.przepelnienie <= 0), JSON.stringify(zwykly));
    // Najdłuższy napis stanu połączenia, żeby sprawdzić najgorszy przypadek (po minucie przebiegu strona sama pokazuje „Dane nieaktualne”): bez nakładania, pasek w razie potrzeby się przewija.
    await ctx.strona.evaluate(() => { document.querySelector("#stan-polaczenia .plakietka-tekst").textContent = "Dane nieaktualne"; });
    const o = await opisProgow(ctx.strona);
    const problemy = await ctx.strona.evaluate(problemyUkladu);
    const kompaktowy = szerokosc < 1330;
    wynik(`nagłówek (${szerokosc} px): dziesięć zakładek w jednym wierszu, bez nakładania, ${kompaktowy ? "wariant kompaktowy" : "pełny wariant"}`,
      o.tematy === 10 && o.wiersze === 1 && problemy.length === 0 && o.witryny.toLowerCase() === "witryny" && o.tekstStanuWidoczny === (szerokosc >= 1450), JSON.stringify({ o, problemy }));
    const wyrownanie = await ctx.strona.evaluate(() => ({ logo: Math.round(document.querySelector("#gora .naglowek-logo").getBoundingClientRect().left), tresc: Math.round((() => { const o = document.querySelector("#widok .opakowanie"); return o.getBoundingClientRect().left + parseFloat(getComputedStyle(o).paddingLeft); })()) }));
    wynik(`nagłówek (${szerokosc} px): logo leży w osi lewej krawędzi treści strony`, Math.abs(wyrownanie.logo - wyrownanie.tresc) <= 1, JSON.stringify(wyrownanie));
    if ([1024, 1280, 1366].includes(szerokosc)) await zrzut(ctx.strona, "naglowek-zamkniety-" + szerokosc);
    await ctx.kontekst.close();
  }
  const waski = await otworz(przegladarka, { szerokosc: 1000 });
  await waski.strona.goto(plik("zywa.html", "#/"));
  await naZywo(waski.strona);
  wynik("nagłówek (1000 px): poniżej 1024 px zostaje tylko przycisk panelu", (await opisProgow(waski.strona)).tematy === 0 && (await waski.strona.locator("#przycisk-panelu").isVisible()));
  await waski.kontekst.close();

  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, zadania: "ok", kosz: null, edytor: null, odwiedziny: "ok", google: "ok", odwiedzinyOpoznienie_ms: 0, poczta: null, porzadek: "ok", zarzadzanie: "ok", zapora: "ok", asystent: "ok", asystent_odpowiedz: "zwykla", sesja: "ok" });
  const asyst = await otworz(przegladarka);
  await asyst.strona.goto(plik("zywa.html", "#/"));
  await naZywo(asyst.strona);
  await asyst.strona.locator("#przycisk-asystent").waitFor({ state: "visible", timeout: 10000 });
  await asyst.strona.locator("#przycisk-asystent").click();
  await asyst.strona.waitForFunction(() => document.body.classList.contains("asystent-panel-otwarty") && document.getElementById("gora").getBoundingClientRect().width < 1024, null, { timeout: 5000 });
  await asyst.strona.waitForTimeout(500);
  const zAsystentem = await opisProgow(asyst.strona);
  const nakladanie = await asyst.strona.evaluate(problemyUkladu);
  const przyciski = await asyst.strona.evaluate(() => ["przycisk-asystent", "przycisk-wyloguj", "przycisk-odswiez", "przycisk-panelu"].map((idp) => {
    const el = document.getElementById(idp);
    const r = el.getBoundingClientRect();
    const nad = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return [idp, !!nad && el.contains(nad)];
  }));
  wynik("nagłówek (1366 px, otwarty panel asystenta): nagłówek ma poniżej 1024 px, tematy ustępują, a przyciski są klikalne i nie nakładają się", zAsystentem.tematy === 0 && nakladanie.length === 0 && przyciski.every((x) => x[1]), JSON.stringify({ zAsystentem, nakladanie, przyciski }));
  await zrzut(asyst.strona, "naglowek-1366-z-asystentem");
  const axeAsyst = zrodloAxe();
  if (axeAsyst !== null) {
    await asyst.strona.evaluate(axeAsyst);
    const naruszeniaAsyst = await asyst.strona.evaluate(async () => {
      const w = await window.axe.run(document.getElementById("gora"), { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } });
      return w.violations.map((v) => `${v.id} (${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")})`);
    });
    wynik("nagłówek (1366 px, otwarty panel asystenta): nagłówek bez naruszeń axe-core, w tym rozmiaru celu", naruszeniaAsyst.length === 0, naruszeniaAsyst.join("; "));
  }
  await asyst.strona.locator("#przycisk-panelu").click();
  await asyst.strona.locator("#panel-nawigacji").waitFor({ state: "visible", timeout: 3000 });
  const ukladZAsystentem = await ukladPanelu(asyst.strona);
  wynik("nagłówek (1366 px, otwarty panel asystenta): panel stron otwiera się przyciskiem i nie wychodzi poza okno", ukladZAsystentem.problemy.length === 0, JSON.stringify(ukladZAsystentem));
  await asyst.strona.keyboard.press("Escape");
  wynik("nagłówek (1366 px, otwarty panel asystenta): brak błędów skryptu", asyst.bledy.length === 0, JSON.stringify(asyst.bledy));
  await asyst.kontekst.close();

  // Tryb głosowy asystenta: panel boczny się chowa, nagłówek liczy miejsce od pełnej szerokości, a pływające okno nie zasłania nagłówka ani panelu stron.
  const przyciskiNaglowka = (strona) => strona.evaluate(() => ["przycisk-asystent", "przycisk-wyloguj", "przycisk-odswiez", "przycisk-panelu"].map((idp) => {
    const el = document.getElementById(idp);
    const r = el.getBoundingClientRect();
    const nad = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return [idp, !!nad && el.contains(nad)];
  }));
  const oknoPodNaglowkiem = (strona) => strona.evaluate(() => {
    const k = document.getElementById("asystent-karta").getBoundingClientRect();
    return { gora: Math.round(k.top), dolNaglowka: Math.ceil(document.getElementById("gora").getBoundingClientRect().bottom), szer: Math.round(k.width) };
  });
  const glos = await otworz(przegladarka);
  await glos.strona.goto(plik("zywa.html", "#/"));
  await naZywo(glos.strona);
  await glos.strona.locator("#przycisk-asystent").waitFor({ state: "visible", timeout: 10000 });
  await glos.strona.locator("#przycisk-asystent").click();
  await glos.strona.locator("[data-asystent-tryb-glosowy]").click();
  await glos.strona.locator("#asystent-karta").waitFor({ state: "visible", timeout: 5000 });
  await glos.strona.waitForTimeout(500);
  const wTrybieGlosowym = await opisProgow(glos.strona);
  const naglowekGlos = await glos.strona.evaluate(() => ({ szer: Math.round(document.getElementById("gora").getBoundingClientRect().width), okno: document.documentElement.clientWidth, panel: document.body.classList.contains("asystent-panel-otwarty"), dopelnienie: parseFloat(getComputedStyle(document.body).paddingRight) }));
  wynik("nagłówek (1366 px, tryb głosowy): panel boczny nie zabiera miejsca, nagłówek ma całą szerokość i dziesięć zakładek, bez nakładania", !naglowekGlos.panel && naglowekGlos.dopelnienie === 0 && naglowekGlos.szer === naglowekGlos.okno && wTrybieGlosowym.tematy === 10 && (await glos.strona.evaluate(problemyUkladu)).length === 0, JSON.stringify({ naglowekGlos, wTrybieGlosowym }));
  wynik("nagłówek (1366 px, tryb głosowy): przyciski nagłówka są klikalne, a okno kontekstu leży pod nagłówkiem", (await przyciskiNaglowka(glos.strona)).every((x) => x[1]) && (await oknoPodNaglowkiem(glos.strona)).gora >= (await oknoPodNaglowkiem(glos.strona)).dolNaglowka);
  await zrzut(glos.strona, "naglowek-1366-tryb-glosowy");
  for (let i = 0; i < 3; i += 1) await glos.strona.locator("#asystent-karta [data-asystent-przypnij]").click();
  const wRogu = await oknoPodNaglowkiem(glos.strona);
  wynik("nagłówek (1366 px, tryb głosowy): okno przypięte w prawym górnym rogu zostaje pod nagłówkiem i nie zasłania jego przycisków", wRogu.gora >= wRogu.dolNaglowka && wRogu.gora - wRogu.dolNaglowka <= 12 && (await przyciskiNaglowka(glos.strona)).every((x) => x[1]), JSON.stringify(wRogu));
  await zrzut(glos.strona, "naglowek-1366-tryb-glosowy-prawy-gorny");
  await glos.strona.locator("#przycisk-panelu").click();
  await glos.strona.locator("#panel-nawigacji").waitFor({ state: "visible", timeout: 3000 });
  wynik("nagłówek (1366 px, tryb głosowy): panel stron otwiera się nad oknem, mieści się w oknie i go zasłania", (await ukladPanelu(glos.strona)).problemy.length === 0 && await glos.strona.evaluate(() => {
    const k = document.getElementById("asystent-karta").getBoundingClientRect();
    const nad = document.elementFromPoint(k.left + k.width / 2, k.top + 24);
    return !!nad && !!nad.closest("#panel-nawigacji");
  }));
  await glos.strona.keyboard.press("Escape");
  const axeGlos = zrodloAxe();
  if (axeGlos !== null) {
    await glos.strona.evaluate(axeGlos);
    const naruszeniaGlos = await glos.strona.evaluate(async () => {
      const w = await window.axe.run(document.getElementById("gora"), { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } });
      return w.violations.map((v) => `${v.id} (${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")})`);
    });
    wynik("nagłówek (1366 px, tryb głosowy): nagłówek bez naruszeń axe-core", naruszeniaGlos.length === 0, naruszeniaGlos.join("; "));
  }
  wynik("nagłówek (1366 px, tryb głosowy): brak błędów skryptu", glos.bledy.length === 0, JSON.stringify(glos.bledy));
  await glos.kontekst.close();

  const glosTel = await otworz(przegladarka, { szerokosc: 400, wysokosc: 800, dotyk: true });
  await glosTel.strona.goto(plik("zywa.html", "#/"));
  await naZywo(glosTel.strona);
  await glosTel.strona.locator("#przycisk-asystent").tap();
  await glosTel.strona.locator("[data-asystent-tryb-glosowy]").tap();
  await glosTel.strona.locator("#asystent-karta").waitFor({ state: "visible", timeout: 5000 });
  const pasek = await oknoPodNaglowkiem(glosTel.strona);
  const przewiniecieTel = await glosTel.strona.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  wynik("nagłówek (400 px, tryb głosowy): okno jest paskiem u dołu pod nagłówkiem, a przyciski nagłówka są klikalne i się nie nakładają", pasek.szer === 400 && pasek.gora > pasek.dolNaglowka && przewiniecieTel <= 0 && (await przyciskiNaglowka(glosTel.strona)).every((x) => x[1]) && (await glosTel.strona.evaluate(problemyUkladu)).length === 0, JSON.stringify({ pasek, przewiniecieTel }));
  await zrzut(glosTel.strona, "naglowek-400-tryb-glosowy");
  await glosTel.kontekst.close();

  // Przemiatanie szerokości okna 1000–2000 px bez asystenta i z panelem asystenta w najwęższej, domyślnej i najszerszej postaci:
  // żaden element nagłówka nie może się nakładać ani wychodzić poza ekran, a zakładki w pasku zostają w jednym wierszu (pasek, gdy nie mieści zakładek, przewija się).
  const szerokosciPanelu = [null, 320, 400, 720];
  const wazne = [1440, 1680, 1700, 1920];
  const przemiatane = [...new Set([...Array.from({ length: 26 }, (_, i) => 1000 + i * 40), ...wazne])].sort((x, y) => x - y);
  for (const panelAsystenta of szerokosciPanelu) {
    const sw = await otworz(przegladarka, { szerokosc: 1000, wysokosc: 900 });
    await sw.strona.goto(plik("zywa.html", "#/"));
    await naZywo(sw.strona);
    if (panelAsystenta !== null) {
      await sw.strona.locator("#przycisk-asystent").waitFor({ state: "visible", timeout: 10000 });
      await sw.strona.locator("#przycisk-asystent").click();
      await sw.strona.waitForFunction(() => document.body.classList.contains("asystent-panel-otwarty"), null, { timeout: 5000 });
      await sw.strona.evaluate((px) => document.documentElement.style.setProperty("--asystent-szerokosc", px + "px"), panelAsystenta);
      if (panelAsystenta === 400) for (const sz of [1440, 1680]) { await sw.strona.setViewportSize({ width: sz, height: 900 }); await zrzut(sw.strona, "naglowek-" + sz + "-z-asystentem"); }
    }
    // Najgorszy przypadek: najdłuższy napis stanu i trzycyfrowe plakietki w pasku.
    await sw.strona.evaluate(() => {
      document.querySelector("#stan-polaczenia .plakietka-tekst").textContent = "Dane nieaktualne";
      for (const z of document.querySelectorAll("#nawigacja-glowna .naglowek-znacznik-liczby")) z.textContent = "100";
    });
    const zle = [];
    for (const szerokosc of przemiatane) {
      await sw.strona.setViewportSize({ width: szerokosc, height: 900 });
      const wynikUkladu = (await sw.strona.evaluate(problemyUkladu)).filter((x) => /nagłówk/.test(x));
      const opis = await opisProgow(sw.strona);
      if (wynikUkladu.length || (opis.tematy > 0 && opis.wiersze !== 1)) zle.push(szerokosc + " (nagłówek " + opis.gora + "): " + wynikUkladu.concat(opis.wiersze !== 1 && opis.tematy > 0 ? ["zakładki w " + opis.wiersze + " wierszach"] : []).join(", "));
    }
    wynik(`nagłówek: brak nakładania i łamania zakładek w przemiataniu 1000–2000 px, ${panelAsystenta === null ? "bez asystenta" : "panel asystenta " + panelAsystenta + " px"}`, zle.length === 0, zle.slice(0, 4).join(" | "));
    await sw.kontekst.close();
  }
}

async function czekajNaSerwerProbny() {
  for (let proba = 0; proba < 50; proba += 1) {
    try {
      await licznik();
      return;
    } catch {
      await new Promise((gotowe) => setTimeout(gotowe, 100));
    }
  }
  throw new Error("Serwer próbny API nie odpowiedział w ciągu 5 sekund.");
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
    const wszystkie = { scenariuszOffline, scenariuszTrasZPliku, scenariuszTrasNaZywo, scenariuszPrzejsc, scenariuszPokazWiecej, scenariuszUkladu, scenariuszUkladuWaskiego, scenariuszUkladuSzerokiego, scenariuszKrojow, scenariuszDymkowIKlawiatury, scenariuszOkienNaprawy, scenariuszZarzadzaniaUslugami, scenariuszLogowania, scenariuszBlokadyHasla, scenariuszProfiluIResetu, scenariuszKluczaDostepu, scenariuszTelefonu, scenariuszDodawaniaSerwera, scenariuszEksploratora, scenariuszUprawnien, scenariuszUprawnienWTelefonie, scenariuszWlasciwosci, scenariuszWlasciwosciOperacji, scenariuszWlasciwosciWyjatkow, scenariuszWlasciwosciWTelefonie, scenariuszEdytora, scenariuszEdytoraBezPakietu, scenariuszEdytoraDostepnosci, scenariuszEdytoraPoprawek, scenariuszEdytoraWTelefonie, scenariuszKosza, scenariuszKoszaWielu, scenariuszKoszaWyscigu, scenariuszKoszaPustegoIBezKosza, scenariuszKoszaTylkoDoOdczytu, scenariuszKoszaWTelefonie, scenariuszKopiiPunktow, scenariuszKopiiBledowIWygasniecia, scenariuszKopiiBezMiejscaIBezPolaczenia, scenariuszKopiiWTelefonie, scenariuszOkienKazdejNaprawy, scenariuszRestartuSerwera, scenariuszPorzadkuProcesow, scenariuszOpisuUslugISesji, scenariuszZadan, scenariuszAktualizacji, scenariuszWylaczonegoSerwera, scenariuszDostepu, scenariuszKont, scenariuszZapory, scenariuszDziennikow, scenariuszKontenerow, scenariuszWitryn, scenariuszDyskow, scenariuszDanychZatrutych, scenariuszDanychNiepelnych, scenariuszOdpornosci, scenariuszOdpornosciDalszej, scenariuszOdwiedzin, scenariuszOdwiedzinWizyt, scenariuszOdwiedzinGoogle, scenariuszOdwiedzinStanow, scenariuszOdwiedzinWTelefonie, scenariuszOdwiedzinHierarchii, scenariuszDostepnosc, scenariuszStron, scenariuszStronBezAwarii, scenariuszPoczty, scenariuszKontaPoczty, scenariuszSkrzynkiPoczty, scenariuszPrzekazywaniaPoczty, scenariuszBledowPoczty, scenariuszPocztyWTelefonieIDostepnosci, scenariuszOdwiedzinEksportu, scenariuszNaglowka };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, zadania: "ok", kosz: null, edytor: null, odwiedziny: "ok", google: "ok", odwiedzinyOpoznienie_ms: 0, wlasciwosci: null, rozmiar: null, suma: null, historia: null, opoznienieOperacji: 0, kopie: null, opoznienieMontowania: 0, opoznieniePrzywracania: 0, kopiaBezMiejsca: false, poczta: null, porzadek: "ok", zarzadzanie: "ok", zapora: "ok" });
      await stub("/_stan", stanBazowy());
      const poczatek = performance.now();
      try {
        await scenariusz(przegladarka);
      } catch (blad) {
        wynik(nazwa + ": scenariusz przerwany wyjątkiem", false, String(blad.stack).split("\n").slice(0, 8).join(" / "));
      }
      console.log(`CZAS  ${nazwa} ${((performance.now() - poczatek) / 1000).toFixed(1)} s`);
    }
  } finally {
    await przegladarka.close();
    serwerProbny.kill();
  }
  process.exitCode = nieudane ? 1 : 0;
})();
