// Scenariusze strony index.html w prawdziwej przeglądarce (Chromium z Playwright) na serwerze próbnym API.
// Uruchomienie: node scenariusze.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; katalog zawiera zywa.html, offline.html i stan.json.
// Z <fd-gniazda> (gniazdo nasłuchujące na <port>, otwarte przez test) serwer próbny przejmuje to gniazdo zamiast wiązać port.
// Kod wyjścia: 0 wszystko w porządku, 1 nieudane sprawdzenia, 3 brak przeglądarki (test Pythona jest wtedy pomijany).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED/;
const KOD_BRAK_PRZEGLADARKI = 3;
const SERWER = "danaco-nexus";
const TRASY = [
  "#/", "#/serwer/danaco-nexus", "#/serwer/danaco-server",
  ...["alarmy", "procesor", "pamiec", "dyski", "uslugi", "zadania", "kontenery", "procesy", "maszyny", "siec", "sesje", "kosz", "kopie", "aktualizacje", "dostep", "konta", "zapora", "dzienniki", "witryny", "trend", "naprawy"].map((o) => "#/serwer/danaco-nexus/" + o),
  "#/serwer/danaco-nexus/pamiec/procesy", "#/serwer/danaco-nexus/pamiec/swap",
  "#/serwer/danaco-nexus/pamiec/grupy/" + encodeURIComponent("sesja:session-12.scope (admin)"),
  "#/serwer/danaco-nexus/procesy/7002-8002", "#/serwer/danaco-nexus/procesy/544015-545015",
  "#/serwer/danaco-nexus/uslugi/danaco-zapis-kontrola.service", "#/serwer/danaco-nexus/kontenery/nexus-minio-1",
  "#/serwer/danaco-nexus/zadania/danaco-aio-kopia.timer", "#/serwer/danaco-nexus/zadania/danaco-nexus-seo-agregaty.timer", "#/serwer/danaco-nexus/zadania/apt-daily.timer", "#/serwer/danaco-nexus/zadania/danaco-nie-ma.timer",
  "#/serwer/danaco-nexus/alarmy/" + encodeURIComponent("zadanie:danaco-aio-kopia.timer:blad:krytyczny"),
  "#/serwer/danaco-nexus/maszyny/linux-1", "#/serwer/danaco-nexus/sesje/7101-8101",
  "#/serwer/danaco-nexus/alarmy/" + encodeURIComponent("usluga:danaco-zapis-kontrola.service:ostrzezenie"),
  "#/pomoc", "#/pomoc/slowniczek", "#/nie/ma/takiej", "#/serwer/nieznany",
];
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const stub = (sciezka, tresc) => fetch(STUB + sciezka, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(tresc) });
const licznik = () => fetch(STUB + "/_licznik").then((r) => r.json());
const plik = (nazwa, trasa) => "file://" + path.join(katalog, nazwa) + (trasa || "");
const stanBazowy = () => JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8"));

async function otworz(przegladarka, opcje = {}) {
  const kontekst = await przegladarka.newContext({
    viewport: { width: opcje.szerokosc || 1366, height: opcje.wysokosc || 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw",
    colorScheme: opcje.schemat || "light", reducedMotion: opcje.ruch || "no-preference",
    ...(opcje.userAgent ? { userAgent: opcje.userAgent } : {}),
  });
  if (!opcje.bezSesji) {
    await kontekst.addInitScript(() => { try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ } });
  }
  const strona = await kontekst.newPage();
  const bledy = [];
  strona.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text()); });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  return { kontekst, strona, bledy };
}
// Połączenie z usługą: „Na żywo”, a gdy dane próbne zestarzeją się w długim przebiegu — „Dane nieaktualne”.
const naZywo = (strona) => strona.waitForFunction(() => /Na żywo|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
const tytul = (strona) => strona.locator("#tytul-widoku").innerText();
const czekajNaTytul = (strona, wzor) => strona.waitForFunction((w) => new RegExp(w).test((document.querySelector("#tytul-widoku") || {}).textContent || ""), wzor.source, { timeout: 8000 });
async function przejdz(strona, trasa, czekajNaKosz) {
  await strona.evaluate((t) => { location.hash = t; }, trasa);
  await strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 });
  if (czekajNaKosz) await strona.locator(".tabela-kosza").waitFor({ timeout: 8000 });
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
  wynik("offline: powód wyłączenia widoczny na stronie obszaru", /Brak połączenia z usługą diagnostyki/.test(await strona.locator(".uwaga-naprawy").first().innerText()));
  await strona.locator('button[aria-disabled="true"]').first().click({ force: true });
  wynik("offline: kliknięcie wyłączonego przycisku tłumaczy powód", /Brak połączenia/.test(await strona.locator("#powiadomienia").innerText()));
  await przejdz(strona, "#/serwer/danaco-nexus/naprawy");
  wynik("offline: historia napraw wymaga połączenia", /Historia napraw jest dostępna, gdy strona ma połączenie/.test(await strona.locator("#widok").innerText()));
  wynik("offline: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

/* ---------- Każda trasa z pliku i na żywo ---------- */

async function scenariuszTras(przegladarka) {
  for (const [nazwa, plikStrony] of [["z pliku", "offline.html"], ["na żywo", "zywa.html"]]) {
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
}

/* ---------- Przejścia między podstronami i „wstecz” ---------- */

async function scenariuszPrzejsc(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  await strona.locator(`a.kafelek-serwera[href="#/serwer/${SERWER}"]`).click();
  await czekajNaTytul(strona, /^danaco-nexus$/);
  wynik("przejścia: kafelek serwera otwiera stronę serwera", (await strona.evaluate(() => location.hash)) === "#/serwer/danaco-nexus");
  wynik("przejścia: fokus trafia na tytuł nowej strony", await strona.evaluate(() => document.activeElement && document.activeElement.id === "tytul-widoku"));
  const okruszki = await strona.locator(".okruszki li").allInnerTexts();
  wynik("przejścia: okruszki prowadzą od pulpitu", okruszki.length === 2 && /pulpit/i.test(okruszki[0]) && /danaco-nexus/i.test(okruszki[1]), okruszki.join(" / "));
  await strona.locator(".kafelki-obszarow a", { hasText: "Usługi" }).click();
  await czekajNaTytul(strona, /^Usługi$/);
  await strona.locator('button[aria-pressed]', { hasText: "Działające" }).click();
  await strona.locator('[data-wiecej="tabela-uslugi"]').click();
  const wierszePrzed = await strona.locator("#tabela-uslugi tbody tr").count();
  const link = strona.locator("#tabela-uslugi a.nazwa-wiersza").nth(12);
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
    filtr: (document.querySelector('.filtry button[aria-pressed="true"]') || {}).textContent || "",
  }));
  wynik("wstecz: wraca przewinięcie, filtr i liczba pokazanych wierszy", Math.abs(po.przewiniecie - przewinieciePrzed) <= 2 && po.wiersze === wierszePrzed && /Działające/.test(po.filtr), JSON.stringify({ przewinieciePrzed, wierszePrzed, ...po }));
  await strona.goBack();
  await czekajNaTytul(strona, /^danaco-nexus$/);
  await strona.goBack();
  await czekajNaTytul(strona, /^Stan serwerów$/);
  wynik("wstecz: trzy kroki wstecz wracają na pulpit", (await strona.evaluate(() => location.hash)) === "#/");
  await strona.goForward();
  await czekajNaTytul(strona, /^danaco-nexus$/);
  wynik("naprzód: przycisk naprzód przeglądarki działa", (await strona.evaluate(() => location.hash)) === "#/serwer/danaco-nexus");
  wynik("przejścia: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
  const wejscie = await otworz(przegladarka);
  await wejscie.strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/procesy/7002-8002"));
  await naZywo(wejscie.strona);
  await wejscie.strona.locator("a.wroc").click();
  await czekajNaTytul(wejscie.strona, /^Procesy$/);
  wynik("wróć: link „Wróć” otwiera listę, gdy strona szczegółów była wejściem", (await wejscie.strona.evaluate(() => location.hash)) === "#/serwer/danaco-nexus/procesy");
  await wejscie.strona.locator("#tabela-procesy a.nazwa-wiersza", { hasText: /^node$/ }).first().click();
  await czekajNaTytul(wejscie.strona, /^node$/);
  await wejscie.strona.locator("a.wroc").click();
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
  const stan = () => strona.locator(".stan-listy").innerText();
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
    for (const el of op.querySelectorAll(".kol-akcja button, .kol-akcja .blokada")) {
      if (widoczny(el) && el.getBoundingClientRect().right > prawa + 1) { wynik0.push("akcja poza tabelą " + idTabeli); break; }
    }
    for (const td of op.querySelectorAll("td")) {
      if (widoczny(td) && td.scrollWidth > td.clientWidth + 1) { wynik0.push("przycięta komórka " + td.getAttribute("data-klucz")); break; }
    }
    const glowna = op.querySelector("thead th.komorka-glowna");
    const naglowekWidoczny = glowna && widoczny(glowna) && glowna.closest("thead").getBoundingClientRect().height > 1;
    if (naglowekWidoczny && glowna.getBoundingClientRect().width < 150) wynik0.push("ściśnięta kolumna główna " + idTabeli + " " + Math.round(glowna.getBoundingClientRect().width) + " px");
  }
  const gora = [...document.querySelectorAll("#gora .logo, #gora .gora-nazwa, #gora .nawigacja-link, #gora .stan-polaczenia .plakietka, #gora .stan-polaczenia-opis, #gora .przycisk-ikona")].filter(widoczny);
  for (let i = 0; i < gora.length; i += 1) {
    for (let j = i + 1; j < gora.length; j += 1) {
      const a = gora[i].getBoundingClientRect();
      const b = gora[j].getBoundingClientRect();
      if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) wynik0.push("nakładanie w nagłówku: " + gora[i].className + " i " + gora[j].className);
    }
    if (gora[i].getBoundingClientRect().right > window.innerWidth) wynik0.push("nagłówek poza ekranem: " + gora[i].className);
  }
  return wynik0;
}

async function scenariuszUkladu(przegladarka) {
  const trasy = ["#/", "#/serwer/danaco-nexus", "#/serwer/danaco-nexus/dostep", "#/serwer/danaco-nexus/uslugi", "#/serwer/danaco-nexus/zadania", "#/serwer/danaco-nexus/zadania/danaco-aio-kopia.timer", "#/serwer/danaco-nexus/pamiec/procesy", "#/serwer/danaco-nexus/pamiec/swap", "#/serwer/danaco-nexus/procesy", "#/serwer/danaco-nexus/sesje", "#/serwer/danaco-nexus/maszyny", "#/serwer/danaco-nexus/siec", "#/serwer/danaco-nexus/kosz", "#/serwer/danaco-nexus/procesy/7002-8002", "#/serwer/danaco-nexus/aktualizacje",
    "#/serwer/danaco-nexus/alarmy/" + encodeURIComponent("dysk:/mnt/kopie_zapasowe/udzial_sieciowy_ovh_serwera_danaco:ostrzezenie")];
  for (const szerokosc of [400, 820, 1366, 1920]) {
    for (const schemat of ["light", "dark"]) {
      const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc, schemat });
      await strona.goto(plik("zywa.html", "#/"));
      await naZywo(strona);
      const problemy = [];
      for (const trasa of trasy) {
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
      wynik(`układ ${szerokosc} px, ${system}: brak poziomego przewijania, przyciętych komórek, ściśniętych nazw i ukrytej kolumny działań`, problemy.length === 0, problemy.slice(0, 4).join(" | "));
      if (szerokosc === 400) {
        await przejdz(strona, "#/serwer/danaco-nexus/uslugi");
        const karta = await strona.evaluate(() => getComputedStyle(document.querySelector("#tabela-uslugi tbody tr")).display);
        wynik(`układ 400 px, ${system}: wiersze tabeli są kartami`, karta === "grid", karta);
      }
      wynik(`układ ${szerokosc} px, ${system}: brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
      await kontekst.close();
    }
  }
  const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc: 1460 });
  await strona.goto(plik("zywa.html", "#/"));
  await naZywo(strona);
  const problemy = [];
  for (const szerokosc of [560, 640, 720, 1040, 1120, 1200, 1240, 1460]) {
    await strona.setViewportSize({ width: szerokosc, height: 900 });
    for (const trasa of trasy) {
      await przejdz(strona, trasa, /\/kosz$/.test(trasa));
      await strona.waitForTimeout(40);
      for (const x of await strona.evaluate(problemyUkladu)) problemy.push(szerokosc + " " + trasa + ": " + x);
    }
  }
  wynik("układ: szerokości pośrednie 560–1460 px (także po zmianie rozmiaru okna) bez wystających tabel, ściśniętych nazw i nakładania w nagłówku", problemy.length === 0, problemy.slice(0, 4).join(" | "));
  await przejdz(strona, "#/serwer/danaco-nexus/pamiec/swap");
  const swap = await strona.evaluate(() => ["swap", "pamiec"].map((k) => document.querySelector(`#tabela-swap tbody tr td[data-klucz$="|${k}"]`).textContent.trim().replace(/\s+/g, " ")));
  wynik("układ: w widoku swap kolumna „Pamięć” pokazuje pamięć RAM, a nie ponownie swap", swap[0] === "700 MiB" && swap[1] === "250 MiB", JSON.stringify(swap));
  wynik("układ (szerokości pośrednie): brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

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
  await strona.locator("#tabela-uslugi th").first().hover();
  await strona.waitForFunction(() => document.querySelector("#dymek") && !document.querySelector("#dymek").hidden, null, { timeout: 3000 });
  wynik("dymki: dymek po najechaniu na nagłówek kolumny", /usługi/i.test(await strona.locator("#dymek").innerText()));
  await strona.keyboard.press("Escape");
  wynik("dymki: Esc chowa dymek", await strona.locator("#dymek").isHidden());
  wynik("siatka: jeden punkt wejścia", (await strona.locator('#tabela-uslugi [tabindex="0"]').count()) === 1);
  await strona.keyboard.press("Shift");
  await strona.locator('#tabela-uslugi [tabindex="0"]').focus();
  await strona.keyboard.press("ArrowDown");
  await strona.keyboard.press("ArrowRight");
  wynik("siatka: strzałki przesuwają fokus i pokazują dymek", (await strona.evaluate(() => document.activeElement.closest("td,th").getAttribute("data-klucz"))).endsWith("|stan") && (await strona.locator("#dymek").isVisible()));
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
  const blokada = strona.locator("#tabela-najwieksze td .blokada").first();
  const komorka = blokada.locator("xpath=ancestor::td[1]");
  await komorka.scrollIntoViewIfNeeded();
  await strona.keyboard.press("Shift");
  await komorka.focus();
  const powod = (await blokada.getAttribute("data-opis")).replace(/^Niedostępne: /, "");
  wynik("klawiatura: powód ochrony procesu w dymku po fokusie komórki", (await strona.locator("#dymek").isVisible()) && (await strona.locator("#dymek").innerText()).includes(powod), powod);
  await przejdz(strona, "#/serwer/danaco-nexus/procesy");
  const wiszacy = strona.locator("#tabela-procesy tbody tr", { hasText: "tar" }).first();
  wynik("procesy: proces czekający na dysk ma etykietę zamiast przycisku", (await wiszacy.locator("button").count()) === 0 && /Czeka na dysk/.test(await wiszacy.locator(".blokada").innerText()));
  await strona.keyboard.press("Shift+?");
  await czekajNaTytul(strona, /Jak czytać/);
  wynik("klawiatura: znak zapytania otwiera pomoc", (await strona.evaluate(() => location.hash)) === "#/pomoc");
  await strona.setViewportSize({ width: 820, height: 900 });
  await strona.locator("#przycisk-menu").click();
  wynik("menu: przycisk menu otwiera listę stron", await strona.locator("#menu").isVisible() && (await strona.locator("#przycisk-menu").getAttribute("aria-expanded")) === "true");
  await strona.keyboard.press("Escape");
  wynik("menu: Esc zamyka menu i oddaje fokus", (await strona.locator("#menu").isHidden()) && (await strona.evaluate(() => document.activeElement.id)) === "przycisk-menu");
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
  const wybierzFiltr = async (tekst) => { await strona.locator(".filtry .grupa-przyciskow button", { hasText: tekst }).click(); };
  const nazwy = async () => (await tabela.locator("tbody td.komorka-glowna a").allInnerTexts()).map((t) => t.trim());
  const szukaj = async (tekst) => { await strona.locator(".pole-szukaj").fill(tekst); };

  const etykietyFiltrow = (await strona.locator(".filtry .grupa-przyciskow button").allTextContents()).map((t) => t.replace(/\s*\(\d+\)$/, "").trim());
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
  wynik("usługi: SSH jest chroniona i nie ma przycisków", /Chroniona/.test(await wiersz("ssh.service").innerText()) && (await wiersz("ssh.service").locator("button").count()) === 0);
  await szukaj("caddy");
  const caddy = (await wiersz("danaco-caddy.service").locator("button").allTextContents()).map((t) => t.trim());
  wynik("usługi: Caddy ma tylko „Uruchom ponownie”", JSON.stringify(caddy) === JSON.stringify(["Uruchom ponownie"]), caddy.join("|"));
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
  wynik("usługa chroniona: brak przycisków zatrzymania, powód prostym językiem", (await panel.locator("button").count()) === 0 && /Zatrzymanie odcięłoby dostęp do serwera \(SSH\)/.test(await panel.innerText()), await panel.innerText());
  await przejdz(strona, "#/serwer/danaco-nexus/uslugi/danaco-caddy.service");
  wynik("Caddy: tylko ponowne uruchomienie, zatrzymanie z powodem", JSON.stringify(await przyciskiPanelu()) === JSON.stringify(["Uruchom ponownie"]) && /wszystkie strony na tym serwerze/.test(await panel.innerText()), await panel.innerText());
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
  const ukryte = await strona.evaluate(() => ({ tresc: getComputedStyle(document.querySelector("#tresc")).display, nawigacja: getComputedStyle(document.querySelector(".nawigacja-glowna")).display }));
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
  await strona.waitForFunction(() => /wylogowane/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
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
// (kontekst bezpieczny), bo z dysku skrypt powiadomień się nie zarejestruje; subskrypcję push podmienia atrapa, bo prawdziwa
// wymaga usługi Google.
const ATRAPA_PUSH = () => {
  // Subskrypcja przeżywa odświeżenie strony jak prawdziwa: stan trzyma localStorage.
  const odczytaj = () => {
    if (!localStorage.getItem("atrapa-push")) return null;
    return {
      endpoint: "https://fcm.googleapis.com/fcm/send/probne-urzadzenie",
      options: { applicationServerKey: new Uint8Array(JSON.parse(localStorage.getItem("atrapa-push"))).buffer },
      toJSON() { return { endpoint: this.endpoint, expirationTime: null, keys: { p256dh: "BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8", auth: "BTBZMqHH6r4Tts7J_aSIgg" } }; },
      async unsubscribe() { localStorage.removeItem("atrapa-push"); return true; },
    };
  };
  const podmien = (nazwa, funkcja) => Object.defineProperty(PushManager.prototype, nazwa, { value: funkcja, configurable: true });
  podmien("getSubscription", async () => odczytaj());
  podmien("subscribe", async (opcje) => {
    localStorage.setItem("atrapa-push", JSON.stringify(Array.from(opcje.applicationServerKey)));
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
  await kontekst.addInitScript(ATRAPA_PUSH);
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
  const po = await strona.evaluate(async () => (await (await navigator.serviceWorker.ready).pushManager.getSubscription()) === null);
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
  wynik("telefon: iPhone w przeglądarce pokazuje 3 kroki dodania do ekranu początkowego", /Dodaj do ekranu początkowego/.test(widok) && (await iphone.strona.locator("ol.kroki li").count()) === 3, widok.slice(0, 500));
  await iphone.kontekst.close();
  const aplikacjaIphone = await otworz(przegladarka, { userAgent: UA_IPHONE, szerokosc: 390, wysokosc: 844 });
  await aplikacjaIphone.kontekst.addInitScript(() => { Object.defineProperty(navigator, "standalone", { value: true }); });
  await aplikacjaIphone.strona.goto(STUB + "/#/profil");
  await aplikacjaIphone.strona.locator("text=Telefon i powiadomienia").first().waitFor({ timeout: 10000 });
  wynik("telefon: iPhone uruchomiony jako aplikacja bez instrukcji", (await aplikacjaIphone.strona.locator("ol.kroki").count()) === 0);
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
  wynik("dodawanie: formularz z kontem admin", (await strona.locator("#serwer-nowy-konto").inputValue()) === "admin");
  await strona.locator("#serwer-nowy-nazwa").fill("Zła Nazwa");
  await strona.locator("#serwer-nowy-adres").fill("51.68.10.20");
  await strona.locator("#serwer-nowy-adres").press("Enter");
  await strona.waitForFunction(() => /małe litery/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("dodawanie: błąd nazwy z usługi widoczny przy formularzu", true);
  await strona.locator("#serwer-nowy-nazwa").fill("danaco-backup");
  await strona.locator("button", { hasText: "Dodaj serwer" }).click();
  await strona.waitForFunction(() => /dodany/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  const zrobione = await strona.locator(".etap-dodawania.zrobione").count();
  wynik("dodawanie: trzy etapy zakończone i komunikat sukcesu", zrobione === 3 && (await licznik()).dodanie.nazwa === "danaco-backup", "zrobione: " + zrobione);
  await strona.locator("button", { hasText: "Dodaj kolejny serwer" }).click();
  await stub("/_scenariusz", { dodawanie: "brak-dostepu" });
  await strona.locator("#serwer-nowy-nazwa").fill("danaco-backup");
  await strona.locator("#serwer-nowy-adres").fill("51.68.10.20");
  await strona.locator("#serwer-nowy-adres").press("Enter");
  await strona.locator(".klucz-publiczny pre").waitFor({ timeout: 10000 });
  wynik("dodawanie: brak dostępu SSH pokazuje klucz publiczny", /ssh-ed25519 AAAA/.test(await strona.locator(".klucz-publiczny pre").innerText()));
  await strona.locator("button", { hasText: "Kopiuj klucz" }).click();
  await strona.waitForFunction(() => /Skopiowano|ręcznie/.test(document.querySelector(".klucz-publiczny").textContent), null, { timeout: 5000 });
  wynik("dodawanie: przycisk kopiowania klucza reaguje", true);
  await przejdz(strona, "#/serwer/danaco-server");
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
  await strona.locator("a", { hasText: "Pliki" }).first().click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  wynik("pliki: katalog główny z katalogami na początku", /danaco/.test(await strona.locator(".tabela-plikow tbody tr").first().innerText()));
  await strona.locator(".tabela-plikow a", { hasText: "etc" }).click();
  await strona.waitForFunction(() => /hosts/.test(document.querySelector(".tabela-plikow")?.textContent || ""), null, { timeout: 8000 });
  wynik("pliki: wejście do katalogu zmienia adres i ścieżkę", decodeURIComponent(await strona.evaluate(() => location.hash)).endsWith("/pliki//etc") && /etc/.test(await strona.locator(".sciezka-plikow").innerText()));
  await strona.locator(".tabela-plikow a", { hasText: "hosts" }).click();
  await strona.locator("#edytor-pliku").waitFor({ timeout: 8000 });
  wynik("edycja: treść pliku w edytorze", (await strona.locator("#edytor-pliku").inputValue()) === "127.0.0.1 localhost\n");
  await strona.locator("#edytor-pliku").fill("127.0.0.1 localhost\n10.77.0.2 nexus\n");
  await strona.locator("#edytor-pliku").press("Control+s");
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
  await strona.locator(".nowy-wpis input").fill("nowy-katalog");
  await strona.locator(".nowy-wpis input").press("Enter");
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
  await strona.locator('input[type="file"]').setInputFiles({ name: "notatka.txt", mimeType: "text/plain", buffer: Buffer.from("treść notatki") });
  await strona.waitForFunction(() => /Wysłano notatka\.txt/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("pliki: wysłanie pliku do bieżącego katalogu", (await licznik()).wyslany.sciezka === "/etc/notatka.txt");
  await strona.locator('input[type="file"]').setInputFiles({ name: "notatka.txt", mimeType: "text/plain", buffer: Buffer.from("druga") });
  await strona.locator("button", { hasText: "Zastąp notatka.txt" }).click();
  await strona.waitForFunction(() => /Wysłano notatka\.txt/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("pliki: istniejący plik zastępowany dopiero po potwierdzeniu", (await licznik()).wyslany.nadpisz === "1");
  const pobranie = strona.waitForEvent("download", { timeout: 8000 });
  await strona.locator(".tabela-plikow tr", { hasText: "obraz.bin" }).locator("button", { hasText: "Pobierz" }).click();
  await pobranie;
  wynik("pliki: pobranie przez jednorazowy link", (await licznik()).pobierany === "/etc/obraz.bin");
  await strona.locator(".tabela-plikow a", { hasText: "logo.png" }).click();
  const podglad = await strona.locator("img.podglad-obrazu").waitFor({ timeout: 8000 }).then(() => true, () => false);
  wynik("pliki: podgląd obrazu zamiast komunikatu o pliku binarnym", podglad && (await licznik()).podglad === "/etc/logo.png" && await strona.locator("img.podglad-obrazu").evaluate((i) => i.naturalWidth === 1));
  await strona.locator("a", { hasText: "Wróć do katalogu" }).click();
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await strona.locator(".tabela-plikow a", { hasText: "caddy" }).click();
  const wierszCaddy = strona.locator(".tabela-plikow tr", { hasText: "Caddyfile" });
  await wierszCaddy.locator("button", { hasText: "Usuń" }).click();
  await wierszCaddy.locator("button.przycisk-niebezpieczny").click();
  await strona.locator("button", { hasText: "Usuń na stałe" }).waitFor({ timeout: 8000 });
  wynik("pliki: poza koszem strona pyta o trwałe usunięcie", /nie trafi do kosza/.test(await strona.locator("#widok").innerText()));
  await strona.locator("button", { hasText: "Anuluj" }).click();
  await strona.locator(".tabela-plikow a", { hasText: "Caddyfile" }).click();
  await strona.locator("#edytor-pliku").waitFor({ timeout: 8000 });
  await strona.locator("#edytor-pliku").fill("a\nb\nc\n");
  wynik("edycja: numery wierszy nadążają za treścią", (await strona.locator(".numery-wierszy").innerText()).trim().split("\n").length === 4);
  await strona.evaluate(() => { location.hash = "#/serwer/danaco-nexus/pliki/" + encodeURIComponent("/etc"); });
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await strona.locator('.idz-do input[aria-label="Szukaj w tym katalogu"]').fill("caddy");
  await strona.locator('.idz-do input[aria-label="Szukaj w tym katalogu"]').press("Enter");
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
  const wiersze = strona.locator(".tabela-kosza tbody tr");
  const nazwy = async () => (await wiersze.locator(".kol-nazwa .nazwa-pliku").allInnerTexts()).map((x) => x.trim());
  wynik("kosz: lista wpisów, najnowsze usunięte na początku", JSON.stringify(await nazwy()) === JSON.stringify(["Caddyfile", "stary-projekt", "raport.txt", "dziennik-tygodnia.log"]), JSON.stringify(await nazwy()));
  const pierwszy = await wiersze.first().innerText();
  wynik("kosz: skąd, kiedy, ile zajmuje i za ile zniknie", /\/etc\/caddy/.test(pierwszy) && /dziś/.test(pierwszy) && /4\sKiB/.test(pierwszy) && /za \d+ godz/.test(pierwszy), pierwszy.replace(/\s+/g, " "));
  await strona.waitForFunction(() => /1\sMiB/.test(document.querySelector(".tabela-kosza")?.textContent || ""), null, { timeout: 8000 });
  wynik("kosz: rozmiar katalogu liczony osobno po wczytaniu listy", (await licznik()).rozmiaryKosza.length === 1);
  wynik("kosz: wpis tuż przed opróżnieniem wyróżniony", (await strona.locator(".tabela-kosza tr", { hasText: "raport.txt" }).locator(".kosz-pilne").count()) === 1);

  await strona.locator("th button", { hasText: "Nazwa" }).click();
  wynik("kosz: sortowanie po nazwie", (await nazwy())[0] === "Caddyfile" && (await strona.locator("th[aria-sort=ascending]").count()) === 1, JSON.stringify(await nazwy()));
  await strona.locator("th button", { hasText: "Nazwa" }).click();
  wynik("kosz: drugie kliknięcie odwraca kolejność", (await nazwy())[0] === "stary-projekt", JSON.stringify(await nazwy()));
  await strona.locator('input[aria-label="Szukaj po nazwie lub ścieżce"]').fill("RAPORT");
  wynik("kosz: szukanie po nazwie bez względu na wielkość liter", JSON.stringify(await nazwy()) === JSON.stringify(["raport.txt"]), JSON.stringify(await nazwy()));
  await strona.locator('input[aria-label="Szukaj po nazwie lub ścieżce"]').fill("");
  await strona.locator('input[aria-label="Katalog źródłowy"]').fill("projekty/x");
  wynik("kosz: filtr katalogu źródłowego", (await wiersze.count()) === 2);
  await strona.locator('input[aria-label="Usunięto od"]').fill("2099-01-01");
  wynik("kosz: filtr daty bez wyników pokazuje stan pusty", /Nic nie pasuje do filtrów/.test(await strona.locator("#widok").innerText()));
  await strona.locator("button", { hasText: "Wyczyść filtry" }).click();
  wynik("kosz: wyczyszczenie filtrów przywraca listę", (await wiersze.count()) === 4);

  await wiersze.filter({ hasText: "dziennik-tygodnia.log" }).locator("button", { hasText: "Przywróć" }).click();
  await strona.waitForFunction(() => /Przywrócono „dziennik-tygodnia\.log”: \/srv\/dane\/dziennik-tygodnia\.log/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: przywrócenie jednym kliknięciem", (await licznik()).przywroc.konflikt === "zapytaj" && (await wiersze.count()) === 3);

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
  await strona.waitForFunction(() => /Przywrócono „raport\.txt”: \/danaco\/projekty\/x\/raport \(przywrócone/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: przywrócenie pod nową nazwą", (await licznik()).przywroc.konflikt === "nowa-nazwa" && (await wiersze.count()) === 2);
  await wiersze.filter({ hasText: "Caddyfile" }).locator("button", { hasText: "Przywróć" }).click();
  await strona.locator("#okno-kosza[open]").waitFor({ timeout: 8000 });
  await strona.locator("#okno-kosza button", { hasText: "Zamień — obecny trafi do kosza" }).click();
  await strona.waitForFunction(() => /Przywrócono „Caddyfile”/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: zamiana istniejącego pliku", (await licznik()).przywroc.konflikt === "zamien" && (await wiersze.count()) === 1);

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
  const wiersze = strona.locator(".tabela-kosza tbody tr");
  await wiersze.filter({ hasText: "dziennik-tygodnia.log" }).locator("input[type=checkbox]").check();
  await wiersze.filter({ hasText: "stary-projekt" }).locator("input[type=checkbox]").check();
  wynik("kosz: zaznaczanie kilku wpisów", /Zaznaczono: 2/.test(await strona.locator(".pasek-zaznaczonych").innerText()));
  await strona.locator("button", { hasText: "Przywróć zaznaczone (2)" }).click();
  await strona.waitForFunction(() => /Przywrócono: 2/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: przywracanie wielu naraz", (await licznik()).przywroc.wpisy.length === 2 && (await wiersze.count()) === 2);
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
  await strona.locator(".tabela-kosza tbody tr", { hasText: "dziennik-tygodnia.log" }).locator("button", { hasText: "Przywróć" }).click();
  await strona.waitForFunction(() => /już zniknął z kosza/.test(document.querySelector("#widok").textContent), null, { timeout: 8000 });
  wynik("kosz: wpis, który zniknął w trakcie, daje zrozumiały komunikat", (await strona.locator(".blad-pola").count()) >= 1 && !/kod|wyjątek/i.test(await strona.locator(".blad-pola").first().innerText()));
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
  await strona.locator(".tabela-kosza a", { hasText: "stary-projekt" }).click();
  await strona.locator(".pasek-plikow").waitFor({ timeout: 8000 });
  await strona.locator(".tabela-plikow a", { hasText: "a.txt" }).waitFor({ timeout: 8000 });
  const tresc = await strona.locator("#widok").innerText();
  wynik("kosz: podgląd katalogu z kosza jest tylko do odczytu", /tylko do odczytu/.test(tresc) && !/Nowy katalog|Nowy plik|Wyślij pliki|Zmień nazwę|Usuń/.test(tresc) && /a\.txt/.test(tresc), tresc.replace(/\s+/g, " ").slice(0, 200));
  await strona.locator(".tabela-plikow a", { hasText: "a.txt" }).click();
  await strona.locator("#edytor-pliku").waitFor({ timeout: 8000 });
  wynik("kosz: podgląd pliku z kosza bez zapisu", (await strona.locator("#edytor-pliku").getAttribute("readonly")) !== null && (await strona.locator("button", { hasText: "Zapisz" }).count()) === 0 && (await strona.locator("#edytor-pliku").inputValue()) === "z kosza\n");
  await strona.locator("#edytor-pliku").press("Control+s");
  wynik("kosz: Ctrl+S w podglądzie niczego nie zapisuje", (await licznik()).zapis === undefined);
  await strona.locator("#widok a", { hasText: "Wróć do kosza" }).click();
  await strona.locator(".tabela-kosza").waitFor({ timeout: 8000 });
  wynik("kosz: powrót z podglądu do kosza", true);
  await przejdz(strona, "#/serwer/danaco-nexus/pliki/" + encodeURIComponent("/etc"));
  await strona.locator(".tabela-plikow").waitFor({ timeout: 8000 });
  await strona.locator(".pasek-plikow a", { hasText: "Kosz" }).click();
  await strona.locator(".tabela-kosza").waitFor({ timeout: 8000 });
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
  const etykiety = await strona.evaluate(() => [...document.querySelectorAll(".tabela-kosza tbody tr:first-child td[data-etykieta]")].map((td) => getComputedStyle(td, "::before").content));
  const tekst = await strona.locator(".tabela-kosza tbody tr").first().innerText();
  wynik("kosz 400 px: wiersz jako karta z datą, rozmiarem i terminem zniknięcia", etykiety.join("") === '"Usunięto: ""Rozmiar: ""Zniknie z kosza: "' && /Przywróć/i.test(tekst), JSON.stringify(etykiety));
  await strona.locator('select[aria-label="Sortuj wpisy"]').selectOption("nazwa-r");
  wynik("kosz 400 px: sortowanie z listy wyboru", (await strona.locator(".tabela-kosza tbody tr .nazwa-pliku").first().innerText()).trim() === "Caddyfile");
  const axe = zrodloAxe();
  if (axe !== null) {
    await strona.evaluate(axe);
    const naruszenia = await strona.evaluate(async () => (await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } })).violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")));
    wynik("kosz 400 px: dostępność (axe-core)", naruszenia.length === 0, naruszenia.join("; "));
    await strona.locator(".tabela-kosza tr", { hasText: "raport.txt" }).locator("button", { hasText: "Przywróć" }).click();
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
    ["zakończ program nadrzędny (lista procesów)", "#/serwer/danaco-nexus/procesy", "#tabela-procesy button:text-is('Zakończ nadrzędny')"],
    ["uruchom ponownie usługę (lista usług)", "#/serwer/danaco-nexus/uslugi", "#tabela-uslugi button:text-is('Uruchom ponownie')"],
    ["zwolnienie pamięci (naprawy)", "#/serwer/danaco-nexus/naprawy", ".karta-naprawy button:text-is('Zwolnij pamięć podręczną')"],
    ["zatrzymanie maszyny (szczegóły maszyny)", "#/serwer/danaco-nexus/maszyny/windows-1", ".panel-akcji button"],
    ["restart serwera (naprawy)", "#/serwer/danaco-nexus/naprawy", ".karta-naprawy button:text-is('Uruchom serwer ponownie')"],
    ["uruchom zadanie teraz (lista zadań)", "#/serwer/danaco-nexus/zadania", "#tabela-zadania-danaco button:text-is('Uruchom teraz')"],
    ["wyłącz zadanie (szczegóły zadania)", "#/serwer/danaco-nexus/zadania/danaco-haslo-wyslij.timer", ".panel-akcji button:text-is('Wyłącz zadanie')"],
    ["włącz zadanie (szczegóły zadania)", "#/serwer/danaco-nexus/zadania/danaco-nexus-2-releases-intake.timer", ".panel-akcji button:text-is('Włącz zadanie')"],
  ];
  for (const [nazwa, trasa, selektor] of przyciski) {
    await przejdz(strona, trasa);
    const przycisk = strona.locator(selektor).first();
    await przycisk.scrollIntoViewIfNeeded();
    await przycisk.click();
    await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
    const t = (await okno.innerText()).replace(/\s+/g, " ");
    const tlo = await okno.locator(".ocena-akcji .ryzyko").first().evaluate((e) => getComputedStyle(e).backgroundColor);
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
  const wiersze = (tabela) => strona.locator(`#${tabela} tbody tr:not(.wiersz-pusty)`);
  const nazwyWierszy = (tabela) => strona.locator(`#${tabela} tbody tr:not(.wiersz-pusty) td.komorka-glowna .nazwa-wiersza`).allInnerTexts();

  const pulpit = await widok();
  wynik("zadania, pulpit: kafelek każdego serwera pokazuje liczbę zadań z błędem", (pulpit.match(/Zadania z błędem: 2/g) || []).length === 2, pulpit.slice(0, 300));
  wynik("zadania, pulpit: karta w skrócie sumuje zadania z błędem obu serwerów", /Zadania z błędem 4/.test(await strona.locator(".skrot").innerText().then((t) => t.replace(/\s+/g, " "))));
  const kafelki = await strona.locator(".kafelki-obszarow").count();
  await przejdz(strona, "#/serwer/danaco-nexus");
  wynik("zadania, strona serwera: kafelek obszaru „Zadania” z liczbą zadań i błędów", /Zadania\s+13 zadań, 2 z błędem, 1 spóźnione/.test((await strona.locator(".kafelki-obszarow").innerText()).replace(/\s+/g, " ")), String(kafelki));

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

  await strona.getByRole("button", { name: /Wymagają uwagi/ }).click();
  wynik("zadania: filtr „Wymagają uwagi” pokazuje błąd, spóźnienie i błąd systemowy (grupa systemowa sama się rozwija)",
    (await wiersze("tabela-zadania-danaco").count()) === 2 && (await wiersze("tabela-zadania-systemowe").count()) === 1, (await nazwyWierszy("tabela-zadania-danaco")).join(", "));
  await strona.getByRole("button", { name: /^Danaco \(/ }).click();
  wynik("zadania: filtr „Danaco” ukrywa zadania systemowe", (await wiersze("tabela-zadania-danaco").count()) === 9 && (await strona.getByText("Zadania systemowe", { exact: true }).count()) === 0);
  await strona.getByRole("button", { name: /^Wszystkie \(/ }).click();
  await strona.getByPlaceholder("Szukaj zadania").fill("kosz");
  await strona.waitForFunction(() => document.querySelectorAll("#tabela-zadania-danaco tbody tr:not(.wiersz-pusty)").length === 1);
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
  wynik("zadania, szczegóły: panel „Co możesz zrobić” ma przycisk uruchomienia, a kopia jest chroniona przed wyłączeniem", /Uruchom teraz/i.test(panel) && /Chronione/i.test(panel) && !/Wyłącz zadanie/i.test(panel), panel);
  wynik("zadania, szczegóły: ostrzeżenie o kopii w ryzyku", /Ryzyko średnie/.test(panel) || /średnie/.test(panel));
  const alarmPowiazany = await strona.locator("nav.powiazane a", { hasText: "Alarm" }).count();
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
  await strona.locator(".karta-naprawy button", { hasText: "Uruchom serwer ponownie" }).click();
  await okno.locator("#okno-potwierdzenie").waitFor({ timeout: 10000 });
  wynik("restart serwera: wymagane wpisanie nazwy serwera i ryzyko wysokie, bez hasła", (await okno.locator("input[type=password]").count()) === 0 && /Ryzyko wysokie/.test(await okno.innerText()));
  await strona.mouse.move(0, 0);
  const zaslonieta = await strona.evaluate(() => {
    const pole = document.querySelector("#okno-potwierdzenie");
    pole.scrollIntoView({ block: "center" });
    const r = pole.getBoundingClientRect();
    return document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) !== pole;
  });
  wynik("restart serwera: pole nazwy serwera nie jest zasłonięte dymkiem", !zaslonieta);
  await okno.locator("#okno-potwierdzenie").fill("zla-nazwa");
  await okno.locator("#okno-wykonaj").click();
  wynik("restart serwera: zła nazwa odrzucona w oknie, bez wysłania żądania", /nie zgadza się/.test(await okno.locator("#okno-blad-tekst").innerText()) && (await licznik()).wykonaj === 0);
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
  const przywroc = strona.locator('button:text-is("Przywróć dostęp")');
  wynik("dostęp: przycisk „Przywróć dostęp” jest wyłączony bez wzorca", (await przywroc.getAttribute("aria-disabled")) === "true");
  await przywroc.click({ force: true });
  wynik("dostęp: kliknięcie wyłączonego przycisku podaje powód", /Najpierw zapamiętaj obecny dostęp jako wzorzec/.test(await strona.locator("#powiadomienia").innerText()));

  await stub("/_scenariusz", { dostep: "roznice" });
  await strona.locator('button:text-is("Sprawdź dostęp")').click();
  await strona.waitForFunction(() => /1 brakuje/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const t = await widok();
  wynik("dostęp: stan w prostych słowach (klucze, tunel, komputer, dyski, sesje Claude)",
    /Klucze logowania.*1 brakuje, 1 obcy klucz/.test(t) && /Tunel między serwerami.*nie działa połączenie z danaco-server/.test(t) && /Komputer właściciela.*nie połączył się z tunelem/.test(t)
    && /Dyski sieciowe komputera.*ostatnie połączenie/.test(t) && /Sesje Claude.*hasło ustawione/.test(t), t.slice(0, 400));
  wynik("dostęp: tabela kluczy pokazuje brakujący i obcy klucz oraz przycisk usunięcia tylko dla obcego",
    /Brakuje/.test(t) && /Obcy/.test(t) && (await strona.locator('button:text-is("Usuń obcy klucz")').count()) === 1);
  wynik("dostęp: odcisk jest skrócony, a treści klucza nie ma na stronie", !/ssh-ed25519 AAAA/.test(t) && /SHA256:[A-Za-z0-9+/]{4,}…/.test(t));
  wynik("dostęp: przycisk „Przywróć dostęp” jest duży i aktywny przy różnicach", (await przywroc.getAttribute("aria-disabled")) === null && (await przywroc.evaluate((e) => e.getBoundingClientRect().height)) >= 60);

  await przywroc.click();
  await okno.locator("#okno-potwierdzenie").waitFor({ timeout: 10000 });
  await opisyOkna("przywracanie");
  wynik("dostęp: przywracanie wymaga wpisania słowa „klucze”, bez hasła", (await okno.locator("input[type=password]").count()) === 0 && /wpisz słowo: klucze/.test(await tekstOkna()));
  await okno.locator("#okno-potwierdzenie").fill("cos-innego");
  await okno.locator("#okno-wykonaj").click();
  wynik("dostęp: złe słowo potwierdzenia nie wysyła żądania", /nie zgadza się/.test(await okno.locator("#okno-blad-tekst").innerText()) && (await licznik()).wykonaj === 0);
  const przed = (await licznik()).dostep;
  await okno.locator("#okno-potwierdzenie").fill("klucze");
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  await opisyOkna("sukces");
  const sukces = await tekstOkna();
  wynik("dostęp: sukces wypisuje zmiany po polsku", /Gotowe/.test(sukces) && /Dostęp przywrócony \(2 zmiany\)/.test(sukces) && /Konto admin: dodano klucz danaco-admin@danaco-pc/.test(sukces) && /Przywrócono plik ustawień sshd/.test(sukces), sukces);
  wynik("dostęp: do usługi poszło potwierdzenie „klucze”", (await licznik()).wykonanieDostepu.potwierdzenie === "klucze");
  await strona.keyboard.press("Escape");
  await strona.waitForFunction((n) => true, null);
  await strona.waitForTimeout(1800);
  wynik("dostęp: po naprawie stan jest sprawdzany ponownie", (await licznik()).dostep > przed, String((await licznik()).dostep) + " > " + przed);

  await strona.locator('button:text-is("Usuń obcy klucz")').click();
  await okno.locator("#okno-potwierdzenie").waitFor({ timeout: 10000 });
  wynik("dostęp: usunięcie obcego klucza ma osobne okno z ryzykiem i słowem „usuń klucz”", /Usunąć obcy klucz/.test(await tekstOkna()) && /wpisz: usuń klucz/.test(await tekstOkna()));
  await opisyOkna("obcy klucz");
  await okno.getByRole("button", { name: "Anuluj" }).click();

  await strona.locator('button:text-is("Zapamiętaj obecny dostęp jako wzorzec")').click();
  await okno.locator("#okno-potwierdzenie").waitFor({ timeout: 10000 });
  wynik("dostęp: zapamiętanie wzorca ma własne okno potwierdzenia", /Zapamiętać obecny dostęp jako wzorzec/.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Anuluj" }).click();

  await strona.locator('button:text-is("Uruchom tunel ponownie")').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("dostęp: restart tunelu nie wymaga wpisywania słowa", (await okno.locator("#okno-potwierdzenie").count()) === 0 && /Uruchomić tunel ponownie/.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Anuluj" }).click();

  await przejdz(strona, "#/serwer/danaco-nexus");
  const kafelek = (await strona.locator('.kafelek:has(h3:text-is("Dostęp"))').innerText()).replace(/\s+/g, " ");
  wynik("dostęp: kafelek serwera pokazuje, co jest do naprawy", /Klucze logowania/.test(kafelek) && /Wymaga reakcji/.test(kafelek), kafelek);

  await stub("/_scenariusz", { dostep: "zgodny" });
  await przejdz(strona, "#/serwer/danaco-server/dostep");
  await strona.waitForFunction(() => /Dostęp serwera danaco-server/.test(document.querySelector("#widok").textContent) && /Zapamiętany/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const zgodny = strona.locator('button:text-is("Przywróć dostęp")');
  wynik("dostęp: zgodny stan wyłącza przywracanie", (await zgodny.getAttribute("aria-disabled")) === "true" && /Klucze logowania.*w porządku/.test(await widok()));
  await zgodny.click({ force: true });
  wynik("dostęp: przycisk przy zgodnym stanie mówi, że nie ma czego przywracać", /nie ma czego przywracać/.test(await strona.locator("#powiadomienia").innerText()));

  await stub("/_scenariusz", { dostep: "blad" });
  await strona.locator('button:text-is("Sprawdź dostęp")').click();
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
  const nazwyPrzyciskow = (await widok.locator(".rzad-przyciskow button").allTextContents()).map((x) => x.trim());
  wynik("aktualizacje: cztery przyciski we wskazanej kolejności", JSON.stringify(nazwyPrzyciskow) === JSON.stringify(["Zainstaluj poprawki bezpieczeństwa", "Zainstaluj wszystkie", "Sprawdź teraz", "Uruchom ponownie serwer"]), nazwyPrzyciskow.join(" | "));

  const okno = strona.locator("#okno-akcji");
  for (const [przycisk, ryzyko] of [["Zainstaluj poprawki bezpieczeństwa", /ryzyko (średnie|niskie)/i], ["Zainstaluj wszystkie", /ryzyko (średnie|niskie)/i], ["Sprawdź teraz", /ryzyko (średnie|niskie)/i]]) {
    await widok.locator(".rzad-przyciskow button", { hasText: przycisk }).click();
    await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
    wynik(`aktualizacje: okno „${przycisk}” pokazuje skutek, ryzyko i cofnięcie`, /co się stanie/i.test(await okno.innerText()) && ryzyko.test(await okno.innerText()) && /czy można cofnąć/i.test(await okno.innerText()));
    await okno.getByRole("button", { name: "Anuluj" }).click();
  }
  await widok.locator(".rzad-przyciskow button", { hasText: "Uruchom ponownie serwer" }).click();
  await okno.locator("#okno-potwierdzenie").waitFor({ timeout: 10000 });
  wynik("aktualizacje: restart wymaga wpisania nazwy serwera i ostrzega o stronie", (await okno.locator("input[type=password]").count()) === 0 && /zniknie na kilka minut/i.test(await okno.innerText()) && /zalogować się ponownie/i.test(await okno.innerText()));
  await okno.locator("#okno-potwierdzenie").fill("zla-nazwa");
  await okno.locator("#okno-wykonaj").click();
  wynik("aktualizacje: zła nazwa serwera nie wysyła restartu", /nie zgadza się/.test(await okno.locator("#okno-blad-tekst").innerText()) && (await licznik()).wykonaj === 0);
  await okno.getByRole("button", { name: "Anuluj" }).click();
  await widok.locator(".rzad-przyciskow button", { hasText: "Zainstaluj poprawki bezpieczeństwa" }).click();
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
  const wylaczone = await widok.locator(".rzad-przyciskow button[aria-disabled=true]").count();
  wynik("aktualizacje: w trakcie instalacji widać stan „Trwa”, wiersze dziennika i wyłączone przyciski", /trwa od/.test(w1) && /rozpakowywanie libsoup-3\.0-0/.test(w1) && wylaczone === 4, `wyłączone: ${wylaczone}`);
  const przygotowanPrzed = (await licznik()).przygotuj;
  await widok.locator(".rzad-przyciskow button", { hasText: "Uruchom ponownie serwer" }).dispatchEvent("click");
  wynik("aktualizacje: restart w trakcie instalacji jest zablokowany z powodem, bez okna", (await licznik()).przygotuj === przygotowanPrzed && !(await okno.evaluate((d) => d.open)) && /Trwa instalacja aktualizacji/.test(await strona.locator("#powiadomienia").innerText()));

  await stub("/_stan", stanZAktualizacjami((a) => { a.apt = { zajety: true, proces: "unattended-upgr" }; }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => !/instalacja wszystkich aktualizacji/i.test(document.querySelector("#widok").innerText) && document.querySelectorAll("#widok .rzad-przyciskow button[aria-disabled=true]").length === 4, null, { timeout: 8000 });
  await widok.locator(".rzad-przyciskow button", { hasText: "Sprawdź teraz" }).dispatchEvent("click");
  wynik("aktualizacje: zajęty apt wyłącza przyciski z komunikatem „Trwa inna instalacja”", /Trwa inna instalacja, spróbuj za kilka minut\./.test(await strona.locator("#powiadomienia").innerText()));

  await stub("/_stan", stanZAktualizacjami((a) => { a.zadanie = zadanieProbne({ stan: "blad", koniec: new Date().toISOString().replace(/\.\d+Z$/, "Z"), przyczyna: "Instalacja zakończyła się błędem (kod 100).", wiersze: ["E: Unable to correct problems"] }); a.restart = { potrzebny: false, od: null, pakiety: [] }; a.liczby = { wszystkie: 0, bezpieczenstwa: 0, wstrzymane: 0 }; a.pakiety = []; }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /zakończyła się błędem \(kod 100\)/.test(document.querySelector("#widok").innerText), null, { timeout: 8000 });
  const w2 = await tresc();
  wynik("aktualizacje: błąd instalacji, pusta lista i brak restartu", /błąd/.test(w2) && /wszystko jest zaktualizowane/.test(w2) && /nie restart/.test(w2) && !/serwer czeka na ponowne uruchomienie/.test(w2));
  wynik("aktualizacje: bez poprawek przyciski instalacji są wyłączone z powodem", (await widok.locator(".rzad-przyciskow button[aria-disabled=true]").count()) >= 2);

  await stub("/_stan", stanZAktualizacjami((a, nexus) => { nexus.aktualizacje = { dostepne: false, powod: "apt-get nie potrafi policzyć zmian: Broken packages", restart: { potrzebny: false, od: null, pakiety: [] }, zadanie: { stan: "brak", wiersze: [] }, apt: { zajety: false } }; }));
  await strona.click("#przycisk-odswiez");
  await strona.waitForFunction(() => /Nie udało się odczytać: apt-get nie potrafi policzyć zmian/.test(document.querySelector("#widok").innerText), null, { timeout: 8000 });
  wynik("aktualizacje: niedostępna lista pokazuje powód, a przyciski zostają", (await widok.locator(".rzad-przyciskow button").count()) === 4 && !/undefined|NaN|\[object/.test(await tresc()));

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

async function scenariuszDanychNiepelnychIZatrutych(przegladarka) {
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
  const zatrutaNazwa = await strona.locator("#tabela-uslugi a.nazwa-wiersza").first().getAttribute("href");
  await strona.locator("#tabela-uslugi a.nazwa-wiersza").first().click();
  await strona.waitForTimeout(200);
  const d2 = await strona.evaluate(() => ({ xss: window.__xss, hash: location.hash }));
  wynik("dane zatrute: tekst wyświetlony dosłownie na wszystkich trasach, bez wykonania kodu", problemy.length === 0 && d2.xss === undefined && /%3Cimg/.test(zatrutaNazwa), problemy.join(" | ") + " " + zatrutaNazwa);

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
  wynik("dane niepełne i zatrute: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));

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

async function scenariuszOdpornosci(przegladarka) {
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
  for (let i = 0; i < 120; i += 1) {
    const kopiaStanu = JSON.parse(JSON.stringify(bazowy));
    const sciezka = kandydaci[Math.floor(los() * kandydaci.length)];
    let cel = kopiaStanu;
    for (const k of sciezka.slice(0, -1)) cel = cel && cel[k];
    if (!cel || typeof cel !== "object") continue;
    const rodzaj = Math.floor(los() * (wartosci.length + 1));
    if (rodzaj === wartosci.length) delete cel[sciezka[sciezka.length - 1]]; else cel[sciezka[sciezka.length - 1]] = JSON.parse(JSON.stringify(wartosci[rodzaj]));
    await stub("/_stan", kopiaStanu);
    if (i % 4 === 0) await przejdz(strona, TRASY[(i / 4) % TRASY.length]);
    await strona.click("#przycisk-odswiez");
    await strona.waitForTimeout(80);
  }
  wynik("odporność: 120 uszkodzonych stanów na wszystkich trasach nie wywołuje błędów", defekty.length === 0, defekty.slice(0, 3).join(" | "));
  await stub("/_stan", bazowy);
  await kontekst.close();
}

/* ---------- Dostępność (axe-core) ---------- */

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
    await strona.evaluate(axe);
    return await strona.evaluate(async () => {
      const w = await window.axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } });
      return w.violations.map((v) => `${v.id} (${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(", ")})`);
    });
  };
  const trasy = ["#/", "#/serwer/danaco-nexus", "#/serwer/danaco-nexus/dostep", "#/serwer/danaco-nexus/uslugi", "#/serwer/danaco-nexus/pamiec/procesy", "#/serwer/danaco-nexus/procesy", "#/serwer/danaco-nexus/siec", "#/serwer/danaco-nexus/kosz", "#/serwer/danaco-nexus/naprawy", "#/serwer/danaco-nexus/aktualizacje", "#/serwer/danaco-nexus/procesy/7002-8002", "#/serwer/danaco-nexus/uslugi/danaco-zapis-kontrola.service", "#/serwer/danaco-nexus/kontenery/nexus-minio-1", "#/serwer/danaco-nexus/zadania", "#/serwer/danaco-nexus/zadania/danaco-aio-kopia.timer", "#/pomoc"];
  for (const [schemat, szerokosc] of [["light", 1366], ["dark", 1366], ["light", 400]]) {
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
  const wiersz = (nazwa) => strona.locator("#tabela-konta tbody tr").filter({ has: strona.locator(".nazwa-wiersza", { hasText: new RegExp("^" + nazwa + "$") }) });
  await strona.waitForFunction(() => /anna-kowalska/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const t = await widok();
  wynik("konta: lista z kontami, grupami i liczbą kluczy", /root/.test(t) && /anna-kowalska/.test(t) && /UID 1005/.test(t) && /docker/.test(t) && /druzyna/.test(t), t.slice(0, 300));
  wynik("konta: konta właściciela i usług są oznaczone jako chronione, bez przycisków blokady",
    (await wiersz("root").innerText()).includes("Chronione") && (await wiersz("danaco-nexus-2-languagetool").innerText()).includes("Chronione") && (await wiersz("admin").locator("button").count()) === 0);
  wynik("konta: konto zablokowane ma plakietkę i przycisk odblokowania", (await wiersz("jan").innerText()).includes("Zablokowane") && (await wiersz("jan").locator('button:text-is("Odblokuj")').count()) === 1);
  wynik("konta: grupy o szerokich uprawnieniach są wyróżnione", (await wiersz("admin").locator(".grupa-konta.wrazliwa").count()) === 2);
  wynik("konta: kolumna kluczy kieruje do obszaru Dostęp", (await wiersz("admin").locator('a[href$="/dostep"]').count()) === 1 && (await wiersz("anna-kowalska").locator('a[href$="/dostep"]').count()) === 0);

  await wiersz("anna-kowalska").locator('button:text-is("Zablokuj")').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("konta: blokada ma okno z pytaniem o konto", /Zablokować konto anna-kowalska/.test(await tekstOkna()) || /Wykonać akcję zablokuj-konto/.test(await tekstOkna()), await tekstOkna());
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("konta: do usługi poszedł cel z nazwą konta", przygotowanie.akcja === "zablokuj-konto" && przygotowanie.cel.konto === "anna-kowalska" && przygotowanie.serwer === "danaco-nexus", JSON.stringify(przygotowanie));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("konta: po wykonaniu okno pokazuje wynik, a strona pobiera listę od nowa", /Akcja została wykonana/.test(await tekstOkna()));
  const odczyty = (await licznik()).odczytyZarzadzania;
  await strona.keyboard.press("Escape");
  await strona.waitForFunction((n) => true, null);
  await strona.waitForTimeout(1800);
  wynik("konta: lista kont jest odświeżana po akcji", (await licznik()).odczytyZarzadzania > odczyty, String((await licznik()).odczytyZarzadzania) + " > " + odczyty);

  const wybierz = async (etykieta, wartosc) => strona.getByLabel(etykieta, { exact: true }).selectOption(wartosc);
  await wybierz("Konto", "anna-kowalska");
  await wybierz("Grupa", "docker");
  const dodaj = strona.locator('button:text-is("Dodaj do grupy")');
  const usun = strona.locator('button:text-is("Usuń z grupy")');
  wynik("konta: konto już należące do grupy nie ma aktywnego „Dodaj do grupy”", (await dodaj.getAttribute("aria-disabled")) === "true" && (await usun.getAttribute("aria-disabled")) === null);
  await dodaj.click({ force: true });
  wynik("konta: kliknięcie wyłączonego przycisku podaje powód", /już należy do tej grupy/.test(await strona.locator("#powiadomienia").innerText()));
  await wybierz("Konto", "jan");
  await wybierz("Grupa", "sudo");
  await dodaj.click();
  await okno.locator("#okno-potwierdzenie").waitFor({ timeout: 10000 });
  wynik("konta: grupa o szerokich uprawnieniach wymaga wpisania nazwy konta", /wpisz nazwę konta: jan/.test(await tekstOkna()));
  await okno.locator("#okno-potwierdzenie").fill("inne");
  await okno.locator("#okno-wykonaj").click();
  wynik("konta: złe potwierdzenie nie wysyła żądania", /nie zgadza się/.test(await okno.locator("#okno-blad-tekst").innerText()));
  await okno.locator("#okno-potwierdzenie").fill("jan");
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("konta: dodanie do grupy przeszło z potwierdzeniem", (await licznik()).ostatniePrzygotowanie.cel.grupa === "sudo" && (await licznik()).wykonaj >= 2);
  await strona.keyboard.press("Escape");

  const czyscPowiadomienia = () => strona.evaluate(() => document.querySelector("#powiadomienia").replaceChildren());
  const nazwa = strona.getByLabel("Nazwa konta", { exact: true });
  const zaloz = strona.locator('button:text-is("Załóż konto")');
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
  const kafelek = (await strona.locator('.kafelek:has(h3:text-is("Konta"))').innerText()).replace(/\s+/g, " ");
  wynik("konta: kafelek serwera pokazuje liczbę kont", /Konta/.test(kafelek) && /5 kont/.test(kafelek), kafelek);

  await stub("/_scenariusz", { zarzadzanie: "blad" });
  await strona.reload();
  await naZywo(strona);
  await przejdz(strona, "#/serwer/danaco-nexus/dostep");
  await przejdz(strona, "#/serwer/danaco-server/konta");
  await strona.waitForFunction(() => /Brak połączenia SSH z serwerem danaco-server/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("konta: błąd pobrania pokazany po polsku z przyciskiem ponowienia", (await strona.locator('#widok button:text-is("Spróbuj ponownie")').count()) === 1 && !/serwer-niedostepny/.test(await widok()));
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
  const wiersz = (cel) => strona.locator("#tabela-zapora tbody tr").filter({ has: strona.locator(".nazwa-wiersza", { hasText: new RegExp("^" + cel + "$") }) });
  const czyscPowiadomienia = () => strona.evaluate(() => document.querySelector("#powiadomienia").replaceChildren());
  await strona.waitForFunction(() => /80\/tcp/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const t = await widok();
  wynik("zapora: lista reguł z działaniem, źródłem i komentarzem", /80\/tcp/.test(t) && /Przepuszcza/.test(t) && /Caddy HTTP/.test(t) && /Każdy adres/.test(t) && /198\.51\.100\.0\/24/.test(t), t.slice(0, 300));
  wynik("zapora: stan zapory i domyślna polityka w statystykach", /Włączona\s+zapora/i.test(t) && /Blokuje\s+ruch przychodzący/i.test(t) && /6\s+reguły/i.test(t), t.slice(0, 260));
  for (const cel of ["22/tcp", "51820/udp", "9180/tcp on danaco-vrack"]) {
    wynik("zapora: reguła " + cel + " jest chroniona i nie ma przycisku usuwania", (await wiersz(cel).innerText()).includes("Chroniona") && (await wiersz(cel).locator("button").count()) === 0);
  }
  wynik("zapora: pozostałe reguły mają przycisk usunięcia", (await strona.locator('#tabela-zapora button:text-is("Usuń regułę")').count()) === 3);

  await wiersz("80/tcp").locator('button:text-is("Usuń regułę")').click();
  await okno.locator("#okno-potwierdzenie").waitFor({ timeout: 10000 });
  const usuwanie = (await licznik()).ostatniePrzygotowanie;
  wynik("zapora: usunięcie niesie numery wierszy i opis reguły", usuwanie.akcja === "usun-regule-zapory" && JSON.stringify(usuwanie.cel.numery) === "[2,9]" && /^80\/tcp \| ALLOW IN/.test(usuwanie.cel.regula), JSON.stringify(usuwanie));
  wynik("zapora: usunięcie ma drugie potwierdzenie słowami „usuń regułę”", /wpisz słowa: usuń regułę/.test(await tekstOkna()));
  await okno.locator("#okno-potwierdzenie").fill("usun");
  await okno.locator("#okno-wykonaj").click();
  wynik("zapora: złe słowa nie wysyłają żądania", /nie zgadza się/.test(await okno.locator("#okno-blad-tekst").innerText()) && (await licznik()).wykonaj === 0);
  await okno.locator("#okno-potwierdzenie").fill("usuń regułę");
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("zapora: usunięcie kończy się komunikatem sukcesu", /Gotowe/.test(await tekstOkna()) && (await licznik()).wykonaj === 1);
  await strona.keyboard.press("Escape");

  const port = strona.getByLabel("Port", { exact: true });
  const dodaj = strona.locator('button:text-is("Dodaj regułę")');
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
  await strona.getByLabel("Komentarz", { exact: true }).fill("mój WireGuard");
  wynik("zapora: komentarz z nazwą reguły chronionej jest odrzucony", await sprobuj(/nazw reguł chronionych/));
  await port.fill("8080");
  await strona.getByLabel("Źródło (puste: każdy adres)", { exact: true }).fill("198.51.100.0/24");
  await strona.getByLabel("Interfejs (puste: każdy)", { exact: true }).fill("eth0");
  await strona.getByLabel("Komentarz", { exact: true }).fill("biuro");
  wynik("zapora: poprawne pola odblokowują przycisk", (await dodaj.getAttribute("aria-disabled")) === null);
  await dodaj.click();
  await okno.locator("#okno-potwierdzenie").waitFor({ timeout: 10000 });
  const nowa = (await licznik()).ostatniePrzygotowanie;
  wynik("zapora: dodanie niesie port, protokół, źródło, interfejs i komentarz",
    nowa.akcja === "dodaj-regule-zapory" && JSON.stringify(nowa.cel) === JSON.stringify({ port: 8080, protokol: "tcp", zrodlo: "198.51.100.0/24", interfejs: "eth0", komentarz: "biuro" }), JSON.stringify(nowa));
  wynik("zapora: dodanie wymaga wpisania numeru portu", /wpisz numer portu: 8080/.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Anuluj" }).click();

  const bezOpisu = await bezOpisuWWidoku(strona);
  wynik("zapora: każdy przycisk i pole ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));
  await przejdz(strona, "#/serwer/danaco-nexus");
  wynik("zapora: kafelek serwera pokazuje liczbę reguł", /Zapora włączona, 6 reguł/.test((await strona.locator('.kafelek:has(h3:text-is("Zapora"))').innerText()).replace(/\s+/g, " ")));

  await stub("/_scenariusz", { zapora: "wylaczona" });
  await strona.reload();
  await naZywo(strona);
  await przejdz(strona, "#/serwer/danaco-nexus/zapora");
  await strona.waitForFunction(() => /Zapora jest wyłączona/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  await strona.getByLabel("Port", { exact: true }).fill("8080");
  wynik("zapora: wyłączona zapora blokuje dodawanie reguł", (await strona.locator('button:text-is("Dodaj regułę")').getAttribute("aria-disabled")) === "true" && /Wyłączona/.test(await widok()));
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
  const wiersze = () => strona.locator("#tabela-dziennik tbody tr:not(.wiersz-pusty)").count();
  await strona.waitForFunction(() => /wpis próbny numer 1/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dzienniki: po wejściu pierwsza strona wpisów z ostatniej godziny", (await wiersze()) === 100 && /Strona 1/.test(await widok()));
  const pierwsze = (await licznik()).ostatniOdczytZarzadzania;
  wynik("dzienniki: żądanie niesie domyślne filtry", pierwsze.odczyt === "dziennik" && pierwsze.parametry.przedzial === "1h" && pierwsze.parametry.poziom === 7 && pierwsze.parametry.strona === 1, JSON.stringify(pierwsze));
  wynik("dzienniki: kod HTML we wpisie jest tekstem, nie elementem", (await strona.locator("#tabela-dziennik img").count()) === 0 && /<img src=x onerror=window.__xss=1>/.test(await widok()) && (await strona.evaluate(() => window.__xss)) === undefined);
  wynik("dzienniki: plakietki poziomów i maskowana treść", (await strona.locator("#tabela-dziennik .plakietka.krytyczne").count()) > 0 && /password=•••/.test(await widok()));

  await strona.locator('button:text-is("Starsze")').click();
  await strona.waitForFunction(() => /Strona 2/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const druga = (await licznik()).ostatniOdczytZarzadzania;
  wynik("dzienniki: druga strona powtarza kotwicę czasu pierwszej", druga.parametry.strona === 2 && typeof druga.parametry.kotwica === "string", JSON.stringify(druga));
  wynik("dzienniki: na drugiej stronie są wpisy i wolno wrócić", (await wiersze()) === 100 && (await strona.locator('button:text-is("Nowsze")').getAttribute("aria-disabled")) === null);
  await strona.locator('button:text-is("Starsze")').click();
  await strona.waitForFunction(() => /Strona 3/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dzienniki: ostatnia strona nie ma „Starsze”", (await wiersze()) === 30 && (await strona.locator('button:text-is("Starsze")').getAttribute("aria-disabled")) === "true");

  await strona.getByLabel("Jednostka (puste: cały system)", { exact: true }).fill("ssh.service");
  await strona.getByLabel("Poziom", { exact: true }).selectOption("3");
  await strona.getByLabel("Szukany tekst", { exact: true }).fill("próbny");
  await strona.locator('button:text-is("Pokaż dziennik")').click();
  await strona.waitForFunction(() => /Strona 1/.test(document.querySelector("#widok").textContent) && !/wpis próbny numer 1\b/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const filtr = (await licznik()).ostatniOdczytZarzadzania.parametry;
  wynik("dzienniki: filtry jednostki, poziomu i tekstu idą do usługi", filtr.jednostka === "ssh.service" && filtr.poziom === 3 && filtr.szukaj === "próbny" && filtr.strona === 1, JSON.stringify(filtr));
  wynik("dzienniki: wyniki spełniają filtr", (await strona.locator("#tabela-dziennik tbody tr:not(.wiersz-pusty) td.komorka-glowna").count()) > 0 && (await strona.locator("#tabela-dziennik tbody tr:not(.wiersz-pusty) .plakietka:not(.krytyczne)").count()) === 0);

  await strona.getByLabel("Przedział czasu", { exact: true }).selectOption("dowolny");
  await czyscPowiadomienia();
  await strona.locator('button:text-is("Pokaż dziennik")').click();
  wynik("dzienniki: przedział dowolny bez początku jest odrzucony", /Podaj początek przedziału/.test(await strona.locator("#powiadomienia").innerText()));
  await strona.getByLabel("Od", { exact: true }).fill("2026-10-07T12:00");
  await strona.getByLabel("Do (puste: teraz)", { exact: true }).fill("2026-10-07T10:00");
  await czyscPowiadomienia();
  await strona.locator('button:text-is("Pokaż dziennik")').click();
  wynik("dzienniki: odwrócony przedział jest odrzucony", /wcześniejszy niż koniec/.test(await strona.locator("#powiadomienia").innerText()));
  await strona.getByLabel("Do (puste: teraz)", { exact: true }).fill("2026-10-07T13:00");
  await strona.locator('button:text-is("Pokaż dziennik")').click();
  await strona.waitForFunction(() => true);
  await strona.waitForTimeout(500);
  const zakres = (await licznik()).ostatniOdczytZarzadzania.parametry;
  wynik("dzienniki: przedział dowolny niesie daty w UTC", zakres.przedzial === "dowolny" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00Z$/.test(zakres.od) && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00Z$/.test(zakres.do), JSON.stringify(zakres));

  await strona.getByLabel("Szukany tekst", { exact: true }).fill("tego nie ma");
  await strona.locator('button:text-is("Pokaż dziennik")').click();
  await strona.waitForFunction(() => /Brak wpisów w tym przedziale/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dzienniki: pusty wynik ma komunikat", /Brak wpisów w tym przedziale/.test(await widok()));
  const bezOpisu = await bezOpisuWWidoku(strona);
  wynik("dzienniki: każdy przycisk i pole ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));

  await stub("/_scenariusz", { zarzadzanie: "blad" });
  await przejdz(strona, "#/serwer/danaco-server/dzienniki");
  await strona.waitForFunction(() => /Brak połączenia SSH z serwerem danaco-server/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("dzienniki: błąd pobrania ma komunikat po polsku i przycisk ponowienia", (await strona.locator('#widok button:text-is("Spróbuj ponownie")').count()) === 1);
  await stub("/_scenariusz", { zarzadzanie: "ok" });
  await strona.locator('#widok button:text-is("Spróbuj ponownie")').click();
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
  const wiersz = (nazwa) => strona.locator("#tabela-kontenery tbody tr").filter({ has: strona.locator(".nazwa-wiersza", { hasText: new RegExp("^" + nazwa + "$") }) });
  await strona.waitForFunction(() => /nexus-minio-1/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("kontenery: działający kontener ma „Uruchom ponownie” i „Zatrzymaj”", (await wiersz("nexus-minio-1").locator('button:text-is("Uruchom ponownie")').count()) === 1 && (await wiersz("nexus-minio-1").locator('button:text-is("Zatrzymaj")').count()) === 1);
  wynik("kontenery: zatrzymany kontener ma tylko „Uruchom”", (await wiersz("nexus-migracja-1").locator('button:text-is("Uruchom")').count()) === 1 && (await wiersz("nexus-migracja-1").locator("button").count()) === 1);
  wynik("kontenery: kontener ciągle restartujący się można zatrzymać", (await wiersz("nexus-worker-1").locator('button:text-is("Zatrzymaj")').count()) === 1 && (await wiersz("nexus-worker-1").locator("button").count()) === 1);
  wynik("kontenery: strona nie twierdzi już, że kontenera nie da się zatrzymać", !/nie można zatrzymać ani uruchomić kontenera/.test(await widok()));
  await wiersz("nexus-minio-1").locator('button:text-is("Zatrzymaj")').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  const zatrzymanie = (await licznik()).ostatniePrzygotowanie;
  wynik("kontenery: zatrzymanie niesie nazwę kontenera i ma okno potwierdzenia", zatrzymanie.akcja === "zatrzymaj-kontener" && zatrzymanie.cel.kontener === "nexus-minio-1" && /Zatrzymać kontener/.test(await tekstOkna()), JSON.stringify(zatrzymanie));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("kontenery: po wykonaniu okno pokazuje wynik", /Gotowe/.test(await tekstOkna()));
  await strona.keyboard.press("Escape");

  await przejdz(strona, "#/serwer/danaco-nexus/kontenery/nexus-minio-1");
  await strona.waitForFunction(() => /wiersz kontenera numer 299/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const t = await widok();
  wynik("kontenery: szczegóły mają przyciski w panelu i dziennik kontenera", /Co możesz zrobić/.test(t) && (await strona.locator('.panel-akcji button:text-is("Zatrzymaj")').count()) === 1 && (await strona.locator('.panel-akcji button:text-is("Uruchom ponownie")').count()) === 1);
  wynik("kontenery: dziennik ma ostatnie wiersze, znaczek błędów i maskowanie", /wiersz kontenera numer 299/.test(t) && !/docker logs/.test(t) && (await strona.locator(".dziennik-zadania .tekst-uwaga").count()) > 0);
  const pierwszy = (await licznik()).ostatniOdczytZarzadzania;
  wynik("kontenery: pierwsze pobranie dziennika ma domyślne 200 wierszy", pierwszy.odczyt === "kontener-dziennik" && pierwszy.parametry.kontener === "nexus-minio-1" && pierwszy.parametry.wiersze === 200, JSON.stringify(pierwszy));
  await strona.getByLabel("Liczba wierszy", { exact: true }).selectOption("50");
  await strona.getByLabel("Szukany tekst", { exact: true }).fill("numer 29");
  await strona.locator('button:text-is("Pobierz dziennik")').click();
  await strona.waitForFunction(() => !/numer 299\b/.test(document.querySelector("#widok").textContent) || /numer 290/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const filtr = (await licznik()).ostatniOdczytZarzadzania.parametry;
  wynik("kontenery: liczba wierszy i szukany tekst idą do usługi", filtr.wiersze === 50 && filtr.szukaj === "numer 29", JSON.stringify(filtr));
  await strona.getByLabel("Szukany tekst", { exact: true }).fill("tego nie ma");
  await strona.locator('button:text-is("Pobierz dziennik")').click();
  await strona.waitForFunction(() => /Żaden wiersz dziennika nie zawiera tego tekstu/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("kontenery: brak wyników ma komunikat", /Żaden wiersz dziennika nie zawiera tego tekstu/.test(await widok()));
  await strona.locator('.panel-akcji button:text-is("Uruchom ponownie")').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("kontenery: restart z panelu ma okno potwierdzenia", (await licznik()).ostatniePrzygotowanie.akcja === "restartuj-kontener" && /Uruchomić kontener ponownie/.test(await tekstOkna()));
  await okno.getByRole("button", { name: "Anuluj" }).click();
  const bezOpisu = await bezOpisuWWidoku(strona);
  wynik("kontenery: każdy przycisk i pole ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));

  await przejdz(strona, "#/serwer/danaco-nexus/kontenery/nexus-migracja-1");
  wynik("kontenery: zatrzymany kontener oferuje uruchomienie", (await strona.locator('.panel-akcji button:text-is("Uruchom")').count()) === 1);
  await stub("/_scenariusz", { zarzadzanie: "blad" });
  await przejdz(strona, "#/serwer/danaco-nexus/kontenery/nexus-api-1");
  await strona.waitForFunction(() => /Brak połączenia SSH z serwerem danaco-server/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("kontenery: błąd pobrania dziennika jest po polsku", !/serwer-niedostepny/.test(await widok()));
  wynik("kontenery: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszWitryn(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", zarzadzanie: "ok" });
  await stub("/_stan", stanZAktualizacjami((_, nexus) => {
    const teraz = new Date().toISOString().replace(/\.\d+Z$/, "Z");
    nexus.witryny = { dostepne: true, powod: null, liczba: 5, liczba_certyfikatow: 5, bez_odczytu: 1, najblizsze_dni: -3, wygasajace: [{ host: "stara.example.pl", dni: -3 }, { host: "app.example.pl", dni: 9 }], sprawdzono: teraz };
    nexus.alarmy = nexus.alarmy.concat([{ id: "witryny:stara.example.pl:krytyczny", poziom: "krytyczny", obszar: "witryny", tekst: "Certyfikat witryny stara.example.pl wygasł 3 dni temu. Przeglądarki odrzucają połączenia z tą witryną.", od: teraz, cel: "stara.example.pl", rada: "Sprawdź w obszarze Witryny, czy Caddy odnawia certyfikat." }]);
  }));
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/witryny"));
  await naZywo(strona);
  const okno = strona.locator("#okno-akcji");
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const tekstOkna = async () => (await okno.innerText()).replace(/\s+/g, " ");
  const wiersze = () => strona.locator("#tabela-witryny tbody tr:not(.wiersz-pusty)");
  await strona.waitForFunction(() => /app\.example\.pl/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  const t = await widok();
  wynik("witryny: lista witryn z celem i plikiem konfiguracji", (await wiersze().count()) === 5 && /127\.0\.0\.1:8100/.test(t) && /aplikacja\.caddy/.test(t) && /Przekazuje ruch do usługi/.test(t), t.slice(0, 300));
  wynik("witryny: certyfikaty z dniami do wygaśnięcia", /wygasł 3 dni temu/.test(t) && /wygasa za 9 dni/.test(t) && /ważny jeszcze 71 dni/.test(t) && /brak odczytu/.test(t) && /Bez sprawdzenia/.test(t), t.slice(0, 500));
  wynik("witryny: najpierw te, którym certyfikat kończy się najszybciej", /stara\.example\.pl/.test(await wiersze().first().innerText()));
  wynik("witryny: wiersze z problemem są oznaczone", (await strona.locator("#tabela-witryny tbody tr.blad").count()) === 1 && (await strona.locator("#tabela-witryny tbody tr.problem").count()) === 1);
  wynik("witryny: statystyki pokazują najbliższe wygaśnięcie", /Najbliższe wygaśnięcie\s*-3|-3\s*dni/i.test(t) && /Wygasają w 14 dni\s*2|2\s*Wygasają w 14 dni/i.test(t), t.slice(0, 400));

  await strona.locator('.filtry button:has-text("Wygasają wkrótce")').click();
  wynik("witryny: filtr „Wygasają wkrótce”", (await wiersze().count()) === 2);
  await strona.locator('.filtry button:has-text("Bez odczytu")').click();
  wynik("witryny: filtr „Bez odczytu”", (await wiersze().count()) === 1 && /poczta\.example\.pl/.test(await wiersze().first().innerText()));
  await strona.locator('.filtry button:has-text("Bez certyfikatu")').click();
  wynik("witryny: filtr „Bez certyfikatu”", (await wiersze().count()) === 1 && /127\.0\.0\.1:8079/.test(await wiersze().first().innerText()));
  await strona.locator('.filtry button:has-text("Wszystkie")').click();
  await strona.getByPlaceholder("Szukaj witryny").fill("zdrowa");
  wynik("witryny: szukanie po adresie", (await wiersze().count()) === 1);
  await strona.getByPlaceholder("Szukaj witryny").fill("");

  await strona.locator('button:text-is("Przeładuj Caddy")').click();
  await okno.locator("#okno-wykonaj").waitFor({ timeout: 10000 });
  wynik("witryny: przeładowanie ma okno potwierdzenia", (await licznik()).ostatniePrzygotowanie.akcja === "przeladuj-caddy" && /Przeładować Caddy/.test(await tekstOkna()));
  await okno.locator("#okno-wykonaj").click();
  await okno.locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  wynik("witryny: po przeładowaniu okno pokazuje wynik", /Gotowe/.test(await tekstOkna()));
  await strona.keyboard.press("Escape");
  const bezOpisu = await bezOpisuWWidoku(strona);
  wynik("witryny: każdy przycisk i pole ma opis", bezOpisu.length === 0, bezOpisu.join(" | "));

  await przejdz(strona, "#/serwer/danaco-nexus");
  const kafelek = (await strona.locator('.kafelek:has(h3:text-is("Witryny"))').innerText()).replace(/\s+/g, " ");
  wynik("witryny: kafelek serwera ostrzega o wygasłym certyfikacie", /Wymaga reakcji/.test(kafelek) && /certyfikat wygasł/.test(kafelek), kafelek);
  await przejdz(strona, "#/serwer/danaco-nexus/alarmy");
  const alarmy = (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  wynik("witryny: alarm o certyfikacie kieruje do obszaru Witryny", /Certyfikat witryny stara\.example\.pl wygasł/.test(alarmy) && (await strona.locator('a[href$="/witryny"]:has-text("Witryna stara.example.pl")').count()) >= 1, alarmy.slice(0, 300));

  await stub("/_scenariusz", { zarzadzanie: "blad" });
  await przejdz(strona, "#/serwer/danaco-server/witryny");
  await strona.waitForFunction(() => /Brak połączenia SSH z serwerem danaco-server/.test(document.querySelector("#widok").textContent), null, { timeout: 10000 });
  wynik("witryny: błąd pobrania nie blokuje przycisku przeładowania", (await strona.locator('button:text-is("Przeładuj Caddy")').count()) === 1);
  wynik("witryny: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszDyskow(przegladarka) {
  await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", zarzadzanie: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  await strona.goto(plik("zywa.html", "#/serwer/danaco-nexus/dyski"));
  await naZywo(strona);
  const widok = async () => (await strona.locator("#widok").innerText()).replace(/\s+/g, " ");
  const montowania = () => strona.locator("#tabela-montowania tbody tr:not(.wiersz-pusty)");
  await strona.waitForFunction(() => document.querySelector("#tabela-montowania"), null, { timeout: 10000 });
  wynik("dyski: tabela zajętości z poprzedniej wersji nadal jest", (await strona.locator("#tabela-dyski").count()) === 1);
  wynik("dyski: montowania bez systemów wirtualnych", (await montowania().count()) === 4 && !/sysfs/.test(await montowania().first().innerText()));
  wynik("dyski: montowanie tylko do odczytu jest oznaczone", /Tylko odczyt/.test(await strona.locator("#tabela-montowania tbody tr", { hasText: "/boot" }).innerText()));
  wynik("dyski: opcja noexec jest oznaczona", /Bez uruchamiania/.test(await strona.locator("#tabela-montowania tbody tr", { hasText: "/danaco" }).first().innerText()));
  wynik("dyski: pominięte montowania kontenerów są policzone", /29 montowań kontenerów i sesji jest pominiętych/.test(await widok()));
  await strona.locator('.filtry button:has-text("Wirtualne")').click();
  wynik("dyski: filtr „Wirtualne” pokazuje sysfs i proc", (await montowania().count()) === 2 && /sysfs/.test(await widok()));
  await strona.locator('.filtry button:has-text("Dyski i udziały")').click();
  await strona.getByPlaceholder("Szukaj montowania").fill("cifs");
  wynik("dyski: szukanie po typie systemu plików", (await montowania().count()) === 1);
  await strona.getByPlaceholder("Szukaj montowania").fill("");

  const katalog = strona.getByLabel("Katalog", { exact: true });
  const zmierz = strona.locator('button:text-is("Zmierz katalog")');
  await katalog.fill("dane");
  await zmierz.dispatchEvent("click");
  wynik("dyski: ścieżka niebezwzględna jest odrzucona", /ścieżkę bezwzględną/.test(await strona.locator("#powiadomienia").innerText()) && (await licznik()).odczytyZarzadzania > 0);
  await katalog.fill("/danaco");
  await zmierz.click();
  await strona.waitForFunction(() => /zajmuje 10\s+GiB/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  const t = await widok();
  wynik("dyski: wynik pomiaru ma sumę i pliki leżące bezpośrednio", /Katalog \/danaco zajmuje 10 GiB, z czego 1 GiB to pliki leżące bezpośrednio w nim/.test(t), t.slice(t.indexOf("Katalog /danaco")).slice(0, 200));
  wynik("dyski: podkatalogi są posortowane od największego z udziałem procentowym", /\/danaco\/projekty/.test(t) && /60%/.test(t) && (await strona.locator("#tabela-pomiar tbody tr").first().innerText()).includes("/danaco/projekty"), t.slice(-300));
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
    const wszystkie = { scenariuszOffline, scenariuszTras, scenariuszPrzejsc, scenariuszPokazWiecej, scenariuszUkladu, scenariuszKrojow, scenariuszDymkowIKlawiatury, scenariuszOkienNaprawy, scenariuszZarzadzaniaUslugami, scenariuszLogowania, scenariuszBlokadyHasla, scenariuszProfiluIResetu, scenariuszKluczaDostepu, scenariuszTelefonu, scenariuszDodawaniaSerwera, scenariuszEksploratora, scenariuszKosza, scenariuszKoszaWielu, scenariuszKoszaWyscigu, scenariuszKoszaPustegoIBezKosza, scenariuszKoszaTylkoDoOdczytu, scenariuszKoszaWTelefonie, scenariuszOkienKazdejNaprawy, scenariuszRestartuSerwera, scenariuszZadan, scenariuszAktualizacji, scenariuszDostepu, scenariuszKont, scenariuszZapory, scenariuszDziennikow, scenariuszKontenerow, scenariuszWitryn, scenariuszDyskow, scenariuszDanychNiepelnychIZatrutych, scenariuszOdpornosci, scenariuszDostepnosc };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if (wybrane && !wybrane.includes(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, zadania: "ok", kosz: null, zarzadzanie: "ok", zapora: "ok" });
      await stub("/_stan", stanBazowy());
      try {
        await scenariusz(przegladarka);
      } catch (blad) {
        wynik(nazwa + ": scenariusz przerwany wyjątkiem", false, String(blad.message).split("\n")[0]);
      }
    }
  } finally {
    await przegladarka.close();
    serwerProbny.kill();
  }
  process.exitCode = nieudane ? 1 : 0;
})();
