// Scenariusze strony index.html w prawdziwej przeglądarce (Chromium z Playwright) na serwerze próbnym API.
// Uruchomienie: node scenariusze.cjs <katalog-z-plikami> <port>; katalog zawiera zywa.html, offline.html i stan.json.
// Kod wyjścia: 0 wszystko w porządku, 1 nieudane sprawdzenia, 3 brak przeglądarki (test Pythona jest wtedy pomijany).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const [, , katalog, port] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED/;
const KOD_BRAK_PRZEGLADARKI = 3;
const SERWER = "danaco-nexus";
const TRASY = [
  "#/", "#/serwer/danaco-nexus", "#/serwer/danaco-server",
  ...["alarmy", "procesor", "pamiec", "dyski", "uslugi", "kontenery", "procesy", "maszyny", "siec", "sesje", "kosz", "trend", "naprawy"].map((o) => "#/serwer/danaco-nexus/" + o),
  "#/serwer/danaco-nexus/pamiec/procesy", "#/serwer/danaco-nexus/pamiec/swap",
  "#/serwer/danaco-nexus/pamiec/grupy/" + encodeURIComponent("sesja:session-12.scope (admin)"),
  "#/serwer/danaco-nexus/procesy/7002-8002", "#/serwer/danaco-nexus/procesy/544015-545015",
  "#/serwer/danaco-nexus/uslugi/danaco-zapis-kontrola.service", "#/serwer/danaco-nexus/kontenery/nexus-minio-1",
  "#/serwer/danaco-nexus/maszyny/linux-1", "#/serwer/danaco-nexus/sesje/7101-8101",
  "#/serwer/danaco-nexus/alarmy/" + encodeURIComponent("usluga:danaco-zapis-kontrola.service:ostrzezenie"),
  "#/odwiedziny", "#/odwiedziny/wizyty", "#/odwiedziny/google", "#/odwiedziny/wizyty/" + encodeURIComponent("danaco-nexus:1"),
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
async function przejdz(strona, trasa) {
  await strona.evaluate((t) => { location.hash = t; }, trasa);
  await strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 });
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
  const trasy = ["#/", "#/serwer/danaco-nexus", "#/serwer/danaco-nexus/uslugi", "#/serwer/danaco-nexus/pamiec/procesy", "#/serwer/danaco-nexus/pamiec/swap", "#/serwer/danaco-nexus/procesy", "#/serwer/danaco-nexus/sesje", "#/serwer/danaco-nexus/maszyny", "#/serwer/danaco-nexus/siec", "#/serwer/danaco-nexus/procesy/7002-8002",
    "#/serwer/danaco-nexus/alarmy/" + encodeURIComponent("dysk:/mnt/kopie_zapasowe/udzial_sieciowy_ovh_serwera_danaco:ostrzezenie")];
  for (const szerokosc of [400, 820, 1366, 1920]) {
    for (const schemat of ["light", "dark"]) {
      const { kontekst, strona, bledy } = await otworz(przegladarka, { szerokosc, schemat });
      await strona.goto(plik("zywa.html", "#/"));
      await naZywo(strona);
      const problemy = [];
      for (const trasa of trasy) {
        await przejdz(strona, trasa);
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
      await przejdz(strona, trasa);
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
  wynik("okno: sukces ze szczegółami po polsku", (await tytulOkna()) === "Naprawa wykonana" && /Stan po ponownym uruchomieniu działa/.test(await tekst()) && !/\b(active|running)\b/.test(await tekst()), await tekst());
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
  wynik("pliki: usunięcie kilku zaznaczonych po potwierdzeniu", !/obraz\.bin|logo\.png/.test(await strona.locator(".tabela-plikow").innerText()));
  await strona.locator('thead input[type="checkbox"]').check();
  wynik("pliki: zaznacz wszystkie", (await strona.locator('tbody input[type="checkbox"]:checked').count()) === (await strona.locator('tbody input[type="checkbox"]').count()));
  wynik("pliki: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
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
  const trasy = ["#/", "#/serwer/danaco-nexus", "#/serwer/danaco-nexus/uslugi", "#/serwer/danaco-nexus/pamiec/procesy", "#/serwer/danaco-nexus/procesy", "#/serwer/danaco-nexus/siec", "#/serwer/danaco-nexus/naprawy", "#/serwer/danaco-nexus/procesy/7002-8002", "#/serwer/danaco-nexus/uslugi/danaco-zapis-kontrola.service", "#/serwer/danaco-nexus/kontenery/nexus-minio-1", "#/pomoc", "#/odwiedziny", "#/odwiedziny/wizyty", "#/odwiedziny/google", "#/odwiedziny/wizyty/" + encodeURIComponent("danaco-nexus:1")];
  for (const [schemat, szerokosc] of [["light", 1366], ["dark", 1366], ["light", 400]]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, { schemat, szerokosc });
    await strona.goto(plik("zywa.html", "#/"));
    await naZywo(strona);
    const wszystkie = [];
    for (const trasa of trasy) {
      await przejdz(strona, trasa);
      for (const v of await naruszenia(strona)) wszystkie.push(trasa + " " + v);
    }
    const opis = `${schemat === "dark" ? "system ciemny" : "system jasny"}, ${szerokosc} px`;
    wynik(`dostępność (${opis}): ${trasy.length} stron bez naruszeń axe-core`, wszystkie.length === 0, wszystkie.slice(0, 6).join("; "));
    if (szerokosc === 1366) {
      await przejdz(strona, "#/serwer/danaco-nexus/uslugi/danaco-nexus-api.service");
      await strona.locator(".panel-akcji button").click();
      await strona.locator("#okno-akcji #okno-wykonaj").waitFor({ timeout: 10000 });
      const v2 = await naruszenia(strona);
      wynik(`dostępność (${opis}): okno potwierdzenia naprawy bez naruszeń axe-core`, v2.length === 0, v2.join("; "));
      await strona.keyboard.press("Escape");
    }
    wynik(`dostępność (${opis}): brak błędów skryptu`, bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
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
  wynik("odwiedziny: pozycja „Odwiedziny” w nawigacji głównej", (await strona.locator("#nawigacja-glowna a", { hasText: "Odwiedziny" }).count()) === 1);
  await strona.locator("#nawigacja-glowna a", { hasText: "Odwiedziny" }).click();
  await czekajNaTytul(strona, /^Odwiedziny$/);
  await strona.locator(".statystyka").first().waitFor({ timeout: 8000 });
  const etykiety = await strona.locator(".statystyka .k-etykieta").allTextContents();
  wynik("odwiedziny: liczby u góry", ["Odwiedziny", "Unikalni goście", "Odsłony stron", "Średni czas", "Odsetek odrzuceń", "Roboty"].every((e) => etykiety.includes(e)), etykiety.join(", "));
  const liczby = (await strona.locator(".statystyka .k-liczba").allTextContents()).map((t) => t.replace(/\s/g, " "));
  wynik("odwiedziny: wartości liczb (odwiedziny, goście, średni czas, odrzucenia)", /^1234$/.test(liczby[0]) && /^987$/.test(liczby[1]) && /^2 min$/.test(liczby[3]) && /^37/.test(liczby[4]), liczby.join(" | "));
  wynik("odwiedziny: nawigacja zaznacza bieżącą pozycję", (await strona.locator('#nawigacja-glowna a[aria-current="page"]').innerText()).trim().toLowerCase() === "odwiedziny");
  const svg = strona.locator("svg[data-wykres]").first();
  wynik("odwiedziny: wykres z opisem dla czytników ekranu", /Odwiedziny/.test((await svg.getAttribute("aria-label")) || ""));
  await svg.hover({ position: { x: 60, y: 40 } });
  await strona.waitForFunction(() => document.querySelector("#dymek") && !document.querySelector("#dymek").hidden, null, { timeout: 3000 });
  wynik("odwiedziny: najechanie na wykres pokazuje wartości punktu", /odwiedzin/.test(await strona.locator("#dymek").innerText()));
  await strona.mouse.move(5, 5);
  wynik("odwiedziny: wykres daje się przeglądać strzałkami", await (async () => {
    await strona.keyboard.press("Shift");
    await svg.focus();
    await strona.keyboard.press("ArrowLeft");
    return /odwiedzin/.test(await strona.locator("#dymek").innerText());
  })());
  const wiersze = async (id) => strona.locator(`#tabela-odw-${id} tbody tr`).allInnerTexts();
  wynik("odwiedziny: tabela „Skąd przyszli” z polskimi nazwami", (await wiersze("zrodla")).some((w) => /Google \(wyszukiwarka\)/.test(w)) && (await wiersze("zrodla")).some((w) => /Wejście bezpośrednie/.test(w)));
  wynik("odwiedziny: kraje i miasta po polsku", /Polska/.test((await wiersze("kraje")).join()) && /Warszawa, Polska/.test((await wiersze("miasta")).join()));
  wynik("odwiedziny: roboty osobno", /Googlebot/.test((await wiersze("roboty")).join()) && /wyszukiwarka/.test((await wiersze("rodzaje-robotow")).join()));
  wynik("odwiedziny: długa lista pokazuje 10 pozycji i „Pokaż kolejne”", (await strona.locator("#tabela-odw-strony tbody tr").count()) === 10 && (await strona.locator('[data-wiecej="tabela-odw-strony"]').count()) === 1);
  await strona.locator('[data-wiecej="tabela-odw-strony"]').click();
  wynik("odwiedziny: „Pokaż kolejne” dokłada pozycje", (await strona.locator("#tabela-odw-strony tbody tr").count()) === 14);
  const licencja = strona.locator('a[href="https://db-ip.com"]');
  wynik("odwiedziny: podpis licencji DB-IP z odnośnikiem", (await licencja.count()) === 1 && /IP geolocation by DB-IP/.test(await licencja.innerText()) && (await licencja.getAttribute("rel")) === "noopener noreferrer");
  const bezOpisu = await strona.evaluate(() => [...document.querySelectorAll("#widok button, #widok select, #widok input, #widok summary, #widok a.pigulka-link")].filter((e) => !e.closest("[data-opis]") && !e.closest("[data-opis-ref]")).map((e) => e.id || e.textContent.trim() || e.getAttribute("aria-label")));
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
  await strona.waitForFunction(() => document.querySelectorAll("svg[data-wykres] rect.slupek").length === 24, null, { timeout: 8000 }).catch(() => null);
  wynik("odwiedziny: okres „Dziś” rysuje wykres godzinowy", (await strona.locator("svg[data-wykres]").first().evaluate((e) => e.querySelectorAll("rect.slupek").length)) === 24);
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
  wynik("wizyty: 25 wizyt na stronie i licznik zakresu", (await strona.locator("#tabela-wizyty tbody tr").count()) === 25 && /Wizyty 1–25 z 60/.test(await strona.locator(".stan-listy").innerText()));
  wynik("wizyty: przycisk „Poprzednia” wyłączony na pierwszej stronie", await strona.locator("button", { hasText: "Poprzednia" }).isDisabled());
  await strona.locator("button", { hasText: "Następna" }).click();
  await czekajNaPytanie(strona, "strona=2");
  await strona.waitForFunction(() => /Wizyty 26–50 z 60/.test(document.querySelector(".stan-listy").textContent), null, { timeout: 8000 });
  wynik("wizyty: „Następna” pobiera kolejną stronę i zapisuje ją w adresie", /strona=2/.test(await strona.evaluate(() => location.hash)));
  await strona.locator("button", { hasText: "Poprzednia" }).click();
  await strona.waitForFunction(() => /Wizyty 1–25 z 60/.test(document.querySelector(".stan-listy").textContent), null, { timeout: 8000 });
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
  await strona.locator("#tabela-wizyty tbody tr").first().locator("a.nazwa-wiersza").click();
  await czekajNaTytul(strona, /Warszawa, Polska/);
  const karta = await strona.locator("#widok").innerText();
  wynik("karta wizyty: szczegóły i ścieżka stron", /91\.201\.1\./.test(karta) && /\/cennik/.test(karta) && /\/nie-ma/.test(karta) && (await strona.locator(".sciezka-wizyty li").count()) === 3);
  wynik("karta wizyty: błąd 404 oznaczony plakietką", (await strona.locator(".sciezka-wizyty li.z-bledem .plakietka").innerText()).includes("404"));
  wynik("karta wizyty: okruszki prowadzą do listy wizyt", /wizyty/i.test(await strona.locator(".okruszki").innerText()));
  await strona.locator("a.wroc").click();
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

async function scenariuszOdwiedzinGoogle(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka);
  const odswiez = async (trasa, plikStrony = "zywa.html") => {
    await strona.goto("about:blank");
    await strona.goto(plik(plikStrony, trasa));
  };
  await odswiez("#/odwiedziny");
  await naZywo(strona);
  await strona.locator("a.pigulka-link", { hasText: "Google" }).click();
  await czekajNaTytul(strona, /^Google$/);
  await strona.locator("#tabela-google-zapytania tbody tr").first().waitFor({ timeout: 8000 });
  const etykiety = await strona.locator(".statystyka .k-etykieta").allTextContents();
  wynik("google: kliknięcia, wyświetlenia, CTR i pozycja", ["Kliknięcia", "Wyświetlenia", "CTR", "Średnia pozycja"].every((e) => etykiety.includes(e)), etykiety.join(", "));
  wynik("google: wyszukiwane hasła z liczbami", /kancelaria online/.test(await strona.locator("#tabela-google-zapytania").innerText()) && /Polska/.test(await strona.locator("#tabela-google-kraje").innerText()) && /Telefon/.test(await strona.locator("#tabela-google-urzadzenia").innerText()));
  wynik("google: stan właściwości z brakiem dostępu", /Brak dostępu/.test(await strona.locator(".wlasciwosc-google").nth(1).innerText()) && /Dane do/.test(await strona.locator(".wlasciwosc-google").first().innerText()));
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
  await strona.locator(".statystyka").first().waitFor({ timeout: 8000 });
  wynik("stany: po wczytaniu pojawiają się liczby", (await strona.locator(".ladowanie").count()) === 0);
  await stub("/_scenariusz", { odwiedziny: "blad", odwiedzinyOpoznienie_ms: 0 });
  await odswiez("#/odwiedziny?okres=90");
  await naZywo(strona);
  await strona.locator(".komunikat.krytyczne").waitFor({ timeout: 8000 });
  wynik("stany: błąd usługi mówi, co się stało, i daje „Spróbuj ponownie”", /nie odpowiedział na czas/.test(await strona.locator(".komunikat").innerText()) && (await strona.locator("button", { hasText: "Spróbuj ponownie" }).count()) === 1);
  await stub("/_scenariusz", { odwiedziny: "ok" });
  await strona.locator("button", { hasText: "Spróbuj ponownie" }).click();
  await strona.locator(".statystyka").first().waitFor({ timeout: 8000 });
  wynik("stany: ponowienie po błędzie pokazuje dane", (await strona.locator(".komunikat.krytyczne").count()) === 0);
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
  wynik("stany: brak odpowiedzi drugiego serwera nie ukrywa danych pierwszego", (await strona.locator(".statystyka").count()) > 0);
  await przejdz(strona, "#/odwiedziny?okres=wlasny");
  wynik("stany: własny okres bez dat prosi o wybór dat", /Wybierz datę/.test(await strona.locator("#widok").innerText()));
  await stub("/_scenariusz", { odwiedziny: "ok" });
  await odswiez("#/odwiedziny", "offline.html");
  await strona.waitForFunction(() => /dostępne, gdy strona ma połączenie/.test(document.querySelector("#widok").textContent), null, { timeout: 15000 });
  wynik("stany: strona otwarta z pliku mówi, że statystyki wymagają połączenia", true);
  wynik("stany: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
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
  wynik("telefon: tabele zestawień przechodzą w karty", (await strona.locator('#widok [data-dopasowanie="karty"]').count()) > 0);
  wynik("telefon: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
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
  const serwerProbny = spawn("node", [path.join(__dirname, "stub-api.cjs"), port, path.join(katalog, "stan.json")], { stdio: "inherit" });
  const wybrane = process.env.DANACO_SCENARIUSZE ? process.env.DANACO_SCENARIUSZE.split(",") : null;
  try {
    await czekajNaSerwerProbny();
    const wszystkie = { scenariuszOffline, scenariuszTras, scenariuszPrzejsc, scenariuszPokazWiecej, scenariuszUkladu, scenariuszKrojow, scenariuszDymkowIKlawiatury, scenariuszOkienNaprawy, scenariuszLogowania, scenariuszBlokadyHasla, scenariuszProfiluIResetu, scenariuszDodawaniaSerwera, scenariuszEksploratora, scenariuszOkienKazdejNaprawy, scenariuszRestartuSerwera, scenariuszDanychNiepelnychIZatrutych, scenariuszOdpornosci, scenariuszOdwiedzin, scenariuszOdwiedzinWizyt, scenariuszOdwiedzinGoogle, scenariuszOdwiedzinStanow, scenariuszOdwiedzinWTelefonie, scenariuszDostepnosc };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if (wybrane && !wybrane.includes(nazwa)) continue;
      await stub("/_scenariusz", { przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, odwiedziny: "ok", google: "ok", odwiedzinyOpoznienie_ms: 0 });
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
