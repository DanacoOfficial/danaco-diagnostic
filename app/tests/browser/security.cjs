// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze paczki „bezpieczeństwo” na wspólnych klockach (etap C3b): Zapora (reguły, blokada adresu, blokady Fail2ban, porty opublikowane przez Docker), Dostęp (dodanie klucza SSH,
// Scenariusze paczki „bezpieczeństwo” na wspólnych klockach: Zapora (reguły, blokada adresu, blokady Fail2ban, porty opublikowane przez Docker), Dostęp (dodanie klucza SSH,
// pliki kluczy i ustawień SSH w eksploratorze), Konta (usunięcie konta, ustawienie hasła), „Zablokuj adres” z karty wizyty, telefon 400 px i axe-core.
// Selektory po atrybutach `data-*` klocków (`data-table`, `data-row`, `data-filter`, `data-detail-panel`, `data-akcja`, `data-section`). Karty widoków: `?karta=`.
// Każdy scenariusz otwiera własną kartę, a serwer próbny jest zerowany przed każdym.
// Uruchomienie: node security.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { dtKlikAkcje } = require("./data-table-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const ZAPORA = "#/serwer/danaco-nexus/zapora";
const ZAPORA_BLOKADY = ZAPORA + "?karta=blokady";
const ZAPORA_DOCKER = ZAPORA + "?karta=docker";
const DOSTEP = "#/serwer/danaco-nexus/dostep";
const KONTA = "#/serwer/danaco-nexus/konta";
const WIZYTA = "#/odwiedziny/wizyty/" + encodeURIComponent("danaco-nexus:1");
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const KLUCZ_PUBLICZNY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl nowy-laptop";
const HASLO = "Zupelnie-Nowe-Haslo-91";
const SCENARIUSZ_POCZATKOWY = {
  przygotuj: "ok", wykonaj: "ok", stan: "ok", wygasa_s: 120, sesja: "ok", zarzadzanie: "ok", odwiedziny: "ok", zapora: "ok", fail2ban: "ok", docker: "ok", dostep: "roznice",
};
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
  if (process.env.DANACO_ZRZUTY) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, "bezpieczenstwo-" + nazwa + ".png"), fullPage: false });
}
function zrodloAxe() {
  const kandydaci = [process.env.AXE_CORE, path.join(process.env.NODE_PATH || "", "axe-core", "axe.min.js"),
    path.join(process.env.NODE_PATH || "", "@axe-core", "cli", "node_modules", "axe-core", "axe.min.js")];
  for (const sciezka of kandydaci) if (sciezka && fs.existsSync(sciezka)) return fs.readFileSync(sciezka, "utf8");
  return null;
}
const czekajNaWidok = (strona) => strona.waitForFunction(() => document.querySelector("#tytul-widoku") && !/wejscie-/.test(document.querySelector("#widok").className), null, { timeout: 8000 });
async function otworz(przegladarka, trasa, opcje = {}) {
  const szerokosc = opcje.szerokosc || 1366;
  const kontekst = await przegladarka.newContext({
    viewport: { width: szerokosc, height: szerokosc < 600 ? 800 : 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw", colorScheme: "light",
    hasTouch: szerokosc < 600, isMobile: szerokosc < 600,
  });
  await kontekst.addInitScript(() => { try { sessionStorage.setItem("danaco-diagnostic-sesja", "sesja-testowa"); } catch (_) { /* brak pamięci karty */ } });
  const strona = await kontekst.newPage();
  const bledy = [];
  strona.on("console", (m) => { if (["error", "warning"].includes(m.type()) && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text()); });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  await strona.goto(plik("zywa.html", trasa || "#/"));
  await strona.mouse.move(4, 300);
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await czekajNaWidok(strona);
  return { kontekst, strona, bledy };
}
async function przejdz(strona, trasa) {
  await strona.evaluate((t) => { location.hash = t; }, trasa);
  await czekajNaWidok(strona);
}
const sekcja = (strona, klucz) => strona.locator(`[data-section="${klucz}"]`);
const klucz = (strona, k) => strona.locator(`[data-klucz="${k}"]`);
const okno = (strona) => strona.locator("#okno-akcji");
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
const pole = (strona, k) => strona.locator(`[data-klucz="zarz|wejscie|${k}"]`);
const tabela = (strona, k) => strona.locator(`[data-table="${k}"]`);
const wiersze = (strona, k) => tabela(strona, k).locator("tr[data-row]");
/* Wiersz tabeli, którego komórka główna ma dokładnie podany tekst (nazwa konta, reguła, adres). */
const wierszO = (strona, k, tekst) => wiersze(strona, k).filter({ has: strona.locator("td.data-table-main", { hasText: tekst instanceof RegExp ? tekst : new RegExp("^\\s*" + tekst.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&") + "\\b") }) });
const tekstWiersza = (w) => w.evaluate((el) => el.textContent.replace(/\s+/g, " "));
async function czekajNaTabele(strona, k) {
  await tabela(strona, k).waitFor({ timeout: 10000 });
}
async function wybierzZMenu(strona, w, etykieta) {
  await w.locator('[data-akcja="more"]').click();
  await strona.locator('.action-menu-open [role="menuitem"]', { hasText: etykieta }).click();
}
async function wpisz(strona, k, tekst) {
  await pole(strona, k).fill(tekst);
}
async function otworzOknoPrzyciskiem(strona, przycisk) {
  await dtKlikAkcje(przycisk);
  await okno(strona).locator("#okno-wykonaj").waitFor({ timeout: 8000 });
}
async function potwierdz(strona) {
  await okno(strona).locator("#okno-wykonaj").click();
}
async function oknoBezWpisywania(strona) {
  const o = okno(strona);
  return (await o.locator("input, textarea").count()) === 0 && !/\bwpisz/i.test(await o.innerText());
}
async function zamknijPoSukcesie(strona) {
  await okno(strona).locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  await okno(strona).locator("#okno-zamknij-koncowe").click();
  await strona.waitForFunction(() => !document.querySelector("#okno-akcji").open, null, { timeout: 5000 });
}
/* Akcje kont idą przez okno klocka `confirm` (`potwierdzAkcje`); reszta obszarów bezpieczeństwa korzysta jeszcze z dawnego okna naprawy (`#okno-akcji`). */
const oknoK = (strona) => strona.locator("#okno-potwierdzenia");
async function oknoBezWpisywaniaK(strona) {
  const o = oknoK(strona);
  return (await o.locator("input, textarea").count()) === 0 && !/\bwpisz/i.test(await o.innerText());
}
async function potwierdzK(strona) {
  await oknoK(strona).locator('[data-akcja="confirm"]').click();
}
async function zamknijPoSukcesieK(strona) {
  await strona.waitForFunction(() => !document.querySelector("#okno-potwierdzenia").open, null, { timeout: 10000 });
}
async function naruszeniaAxe(strona, axe, selektory) {
  await strona.evaluate(() => window.scrollTo(0, 0));
  await strona.mouse.move(4, 300);
  await pauza(400);
  await strona.evaluate(axe);
  return strona.evaluate(async ([znaczniki, zakres]) => (await window.axe.run({ include: zakres.map((s) => [s]) }, { runOnly: { type: "tag", values: znaczniki } }))
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ") + " (" + String(n.failureSummary).replace(/\s+/g, " ").slice(0, 200) + ")").join(", ")), [ZNACZNIKI_AXE, selektory]);
}

/* ---------- Zapora: blokada adresu, reguły, Fail2ban, porty Dockera ---------- */

async function scenariuszZaporyBlokada(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ZAPORA_BLOKADY);
  await sekcja(strona, "zapora-blokada").waitFor({ timeout: 10000 });
  const przycisk = klucz(strona, "zapora|blokada|zablokuj");
  wynik("blokada: przycisk jest wyłączony bez adresu i podaje powód", (await przycisk.getAttribute("aria-disabled")) === "true", await przycisk.getAttribute("data-opis"));
  for (const [adres, fragment] of [["abc", "Adres musi być"], ["203.0.113.5/40", "Maska sieci jest za duża"]]) {
    await wpisz(strona, "adres-blokady", adres);
    wynik(`blokada: adres ${adres} jest odrzucany już w formularzu`, (await przycisk.getAttribute("aria-disabled")) === "true" && (await przycisk.getAttribute("data-opis")).includes(fragment), await przycisk.getAttribute("data-opis"));
  }
  for (const adres of ["10.0.0.0/8", "2001:db8::/32"]) {
    await wpisz(strona, "adres-blokady", adres);
    wynik(`blokada: szeroka sieć ${adres} nie jest odrzucana w formularzu (okno opisze skutek)`, (await przycisk.getAttribute("aria-disabled")) === null, await przycisk.getAttribute("data-opis"));
  }
  await wpisz(strona, "adres-blokady", "203.0.113.50");
  await wpisz(strona, "komentarz-blokady", "atak z sieci");
  wynik("blokada: poprawny adres odblokowuje przycisk", (await przycisk.getAttribute("aria-disabled")) === null);
  await otworzOknoPrzyciskiem(strona, przycisk);
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("blokada: okno dostaje akcję, adres i komentarz", przygotowanie.akcja === "zablokuj-adres-w-zaporze" && przygotowanie.serwer === "danaco-nexus"
    && JSON.stringify(przygotowanie.cel) === JSON.stringify({ adres: "203.0.113.50", komentarz: "atak z sieci" }), JSON.stringify(przygotowanie));
  wynik("blokada: okno nie wymaga wpisywania adresu, ma ryzyko i przyciski Zablokuj oraz Anuluj", await oknoBezWpisywania(strona) && /Ryzyko/.test(await okno(strona).innerText())
    && (await okno(strona).locator("button", { hasText: "Anuluj" }).count()) === 1);
  wynik("blokada: samo otwarcie okna niczego nie wykonuje", (await licznik()).wykonaj === 0);
  await potwierdz(strona);
  const poczatek = Date.now();
  await zamknijPoSukcesie(strona);
  await przejdz(strona, ZAPORA);
  const wiersz = wiersze(strona, "zapora-reguly").filter({ hasText: "203.0.113.50" });
  await wiersz.waitFor({ timeout: 4000 });
  wynik("blokada: reguła jest widoczna w tabeli reguł zaraz po zamknięciu okna (bez czekania na cykl)", Date.now() - poczatek < 6000, `${Date.now() - poczatek} ms`);
  const tekst = await tekstWiersza(wiersz);
  wynik("blokada: reguła ma działanie „Blokuje” i komentarz", /Blokuje/.test(tekst) && /atak z sieci/.test(tekst), tekst);
  await wiersz.locator('[data-akcja="more"]').click();
  wynik("blokada: przy regule blokującej menu ma „Zdejmij blokadę”", (await strona.locator('.action-menu-open [role="menuitem"]', { hasText: "Zdejmij blokadę" }).count()) === 1);
  await strona.locator('.action-menu-open [role="menuitem"]', { hasText: "Zdejmij blokadę" }).click();
  await okno(strona).locator("#okno-wykonaj").waitFor({ timeout: 8000 });
  wynik("blokada: zdjęcie blokady ma własny tytuł i nie wymaga wpisywania słów", /Zdjąć blokadę zapory\?/.test(await okno(strona).locator("h2").innerText()) && await oknoBezWpisywania(strona));
  await potwierdz(strona);
  await zamknijPoSukcesie(strona);
  await strona.waitForFunction(() => !/203\.0\.113\.50/.test(document.querySelector('[data-table="zapora-reguly"]').textContent), null, { timeout: 4000 });
  wynik("blokada: po zdjęciu blokady reguła znika z tabeli od razu", true);
  const wpis = (await licznik()).bezpieczenstwo;
  wynik("blokada: usunięcie reguły blokującej idzie zwykłą akcją usuwania reguły", wpis.akcja === "usun-regule-zapory", JSON.stringify(wpis));
  wynik("blokada: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszFail2ban(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ZAPORA_BLOKADY);
  await czekajNaTabele(strona, "zapora-blokady");
  const adresy = await wiersze(strona, "zapora-blokady").locator("td.data-table-main .mono").allInnerTexts();
  wynik("fail2ban: lista pokazuje zablokowane adresy (IPv4 i IPv6) z więzieniem", JSON.stringify(adresy) === JSON.stringify(["203.0.113.7", "2001:db8::5"]) && /sshd/.test(await tekstWiersza(wiersze(strona, "zapora-blokady").first())), JSON.stringify(adresy));
  await zrzut(strona, "zapora-1366");
  const pierwszy = wiersze(strona, "zapora-blokady").first();
  await wybierzZMenu(strona, pierwszy, "Zablokuj w zaporze");
  await okno(strona).locator("#okno-wykonaj").waitFor({ timeout: 8000 });
  const zapora = (await licznik()).ostatniePrzygotowanie;
  wynik("fail2ban: „Zablokuj w zaporze” otwiera blokadę adresu z komentarzem o więzieniu", zapora.akcja === "zablokuj-adres-w-zaporze" && zapora.cel.adres === "203.0.113.7" && zapora.cel.komentarz === "Fail2ban: sshd", JSON.stringify(zapora));
  await okno(strona).locator("button", { hasText: "Anuluj" }).click();
  await strona.waitForFunction(() => !document.querySelector("#okno-akcji").open);

  await otworzOknoPrzyciskiem(strona, pierwszy.locator('[data-akcja="firewall-unban"]'));
  const zdjecie = (await licznik()).ostatniePrzygotowanie;
  wynik("fail2ban: zdjęcie blokady wskazuje więzienie i adres", zdjecie.akcja === "zdejmij-blokade-fail2ban" && JSON.stringify(zdjecie.cel) === JSON.stringify({ wiezienie: "sshd", adres: "203.0.113.7" }), JSON.stringify(zdjecie));
  wynik("fail2ban: okno nie wymaga wpisywania adresu", await oknoBezWpisywania(strona));
  await potwierdz(strona);
  await zamknijPoSukcesie(strona);
  await strona.waitForFunction(() => !/203\.0\.113\.7\b/.test(document.querySelector('[data-table="zapora-blokady"]').textContent), null, { timeout: 4000 });
  wynik("fail2ban: zdjęty adres znika z listy od razu, drugi zostaje", /2001:db8::5/.test(await tabela(strona, "zapora-blokady").innerText()));
  wynik("fail2ban: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszFail2banZbiorczo(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ZAPORA_BLOKADY);
  await czekajNaTabele(strona, "zapora-blokady");
  await strona.locator('[data-table="zapora-blokady"] [data-akcja="table-select-all"]').check();
  wynik("fail2ban: pasek zbiorczy liczy zaznaczone adresy", (await strona.locator(".data-table-bulk").getAttribute("data-zaznaczone")) === "2");
  await strona.locator('[data-akcja="firewall-bulk-unban"]').click();
  const potwierdzenie = strona.locator("#okno-potwierdzenia");
  await potwierdzenie.locator('[data-akcja="confirm"]').waitFor({ timeout: 5000 });
  const tresc = (await potwierdzenie.innerText()).replace(/\s+/g, " ");
  wynik("fail2ban: jedno okno potwierdzenia wymienia oba adresy, ryzyko i cofnięcie", /203\.0\.113\.7/.test(tresc) && /2001:db8::5/.test(tresc) && /Ryzyko/.test(tresc) && /Czy da się cofnąć/i.test(tresc), tresc.slice(0, 260));
  wynik("fail2ban: samo otwarcie okna niczego nie wykonuje", (await licznik()).wykonaj === 0);
  await potwierdzenie.locator('[data-akcja="confirm"]').click();
  for (let i = 0; i < 80 && (await licznik()).wykonaj < 2; i += 1) await pauza(100);
  const l = await licznik();
  wynik("fail2ban: potwierdzenie wykonuje zdjęcie obu blokad istniejącą akcją", l.wykonaj === 2 && l.ostatniePrzygotowanie.akcja === "zdejmij-blokade-fail2ban", JSON.stringify(l.ostatniePrzygotowanie));
  wynik("fail2ban: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszStanowZapory(przegladarka) {
  await stub("/_ustaw", { fail2ban: "brak", docker: "niedostepny" });
  let { kontekst, strona, bledy } = await otworz(przegladarka, ZAPORA_BLOKADY);
  await sekcja(strona, "zapora-fail2ban").waitFor({ timeout: 10000 });
  wynik("stany: brak Fail2ban to komunikat z powodem, nie błąd", /Fail2ban nie jest zainstalowany na tym serwerze\./.test(await sekcja(strona, "zapora-fail2ban").innerText()));
  await przejdz(strona, ZAPORA_DOCKER);
  await sekcja(strona, "zapora-docker").waitFor({ timeout: 10000 });
  wynik("stany: niedostępny Docker to komunikat z powodem", /Docker nie odpowiada albo brak dostępu do jego gniazda\./.test(await sekcja(strona, "zapora-docker").innerText()));
  await kontekst.close();
  await stub("/_ustaw", { fail2ban: "ok", docker: "puste" });
  ({ kontekst, strona } = await otworz(przegladarka, ZAPORA_DOCKER));
  await sekcja(strona, "zapora-docker").waitFor({ timeout: 10000 });
  wynik("stany: brak publikowanych portów to stan pusty", /Żaden działający kontener nie publikuje portów na tym serwerze\./.test(await sekcja(strona, "zapora-docker").innerText()));
  await kontekst.close();
  await stub("/_ustaw", { zapora: "wylaczona" });
  ({ kontekst, strona } = await otworz(przegladarka, ZAPORA_BLOKADY));
  await sekcja(strona, "zapora-blokada").waitFor({ timeout: 10000 });
  const przycisk = klucz(strona, "zapora|blokada|zablokuj");
  await wpisz(strona, "adres-blokady", "203.0.113.50");
  wynik("stany: przy wyłączonej zaporze blokada jest niedostępna z powodem", (await przycisk.getAttribute("aria-disabled")) === "true" && /Zapora jest wyłączona/.test(await przycisk.getAttribute("data-opis")));
  await kontekst.close();
  wynik("stany: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
}

async function scenariuszPortowDockera(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ZAPORA_DOCKER);
  await czekajNaTabele(strona, "zapora-docker");
  const teksty = await wiersze(strona, "zapora-docker").evaluateAll((l) => l.map((r) => r.textContent.replace(/\s+/g, " ")));
  wynik("docker: trzy porty, od najszerszego zasięgu", teksty.length === 3 && /nexus-caddy-1/.test(teksty[0]) && /Cały internet/.test(teksty[0]) && /Tylko ten serwer/.test(teksty[2]), JSON.stringify(teksty));
  wynik("docker: port dostępny z internetu jest oznaczony jako omijający UFW", /Omija UFW/.test(teksty[0]) && /Poza internetem/.test(teksty[2]), teksty[0]);
  const link = await wiersze(strona, "zapora-docker").first().locator("td.data-table-main a").getAttribute("href");
  wynik("docker: nazwa kontenera prowadzi do jego strony", link === "#/serwer/danaco-nexus/kontenery/nexus-caddy-1", link);
  const statystyki = await strona.locator("#widok").innerText();
  wynik("docker: statystyka liczy porty dostępne z internetu", /1 porty dockera dostępne z internetu mimo ufw/i.test(statystyki.replace(/\s+/g, " ")), statystyki.replace(/\s+/g, " ").slice(0, 400));
  await dtKlikAkcje(wiersze(strona, "zapora-docker").first().locator('[data-akcja="table-action"]'));
  const panel = strona.locator('[data-detail-panel="zapora-docker"]');
  await panel.waitFor({ timeout: 5000 });
  wynik("docker: panel portu ma zasięg, zapora i przejście do kontenera", /Cały internet/.test(await panel.innerText()) && /Omija UFW/.test(await panel.innerText()) && (await panel.locator('a[href$="/kontenery/nexus-caddy-1"]').count()) >= 1);
  wynik("docker: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszPortowDockeraOdcietychRegula(przegladarka) {
  await stub("/_ustaw", { docker: "odciete" });
  for (const szerokosc of [1366, 400]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, ZAPORA_DOCKER, { szerokosc });
    await czekajNaTabele(strona, "zapora-docker");
    const wiersz = (nazwa) => wiersze(strona, "zapora-docker").filter({ hasText: nazwa });
    const opisy = async (nazwa) => wiersz(nazwa).locator(".badge").evaluateAll((l) => l.map((e) => e.getAttribute("data-opis") + " " + e.textContent));
    const odcieteSiec = (await opisy("nexus-redis-1")).join(" | ");
    const odcieteLokalnie = (await opisy("nexus-db-1")).join(" | ");
    wynik(`docker odcięty regułą ${szerokosc} px: port odcięty od internetu jest dostępny z sieci prywatnej`, /Poza internetem/.test(odcieteSiec) && /odcięty od internetu regułą zapory Dockera, dostępny z sieci prywatnej\./.test(odcieteSiec) && !/Omija UFW/.test(odcieteSiec), odcieteSiec);
    wynik(`docker odcięty regułą ${szerokosc} px: port odcięty całkowicie jest dostępny tylko z tego serwera`, /odcięty od internetu regułą zapory Dockera, dostępny tylko z tego serwera\./.test(odcieteLokalnie), odcieteLokalnie);
    wynik(`docker odcięty regułą ${szerokosc} px: port na adresie lokalnym zachowuje dotychczasowy opis`, /Port nasłuchuje tylko na tym serwerze/.test((await opisy("nexus-api-1")).join(" | ")));
    wynik(`docker odcięty regułą ${szerokosc} px: port nieodcięty nadal omija UFW`, /Omija UFW/.test(await tekstWiersza(wiersze(strona, "zapora-docker").first())));
    wynik(`docker odcięty regułą ${szerokosc} px: statystyka nie liczy portów odciętych`, /1 porty dockera dostępne z internetu mimo ufw/i.test((await strona.locator("#widok").innerText()).replace(/\s+/g, " ")));
    await tabela(strona, "zapora-docker").scrollIntoViewIfNeeded();
    await zrzut(strona, `porty-dockera-odciete-${szerokosc}`);
    wynik(`docker odcięty regułą ${szerokosc} px: brak błędów skryptu`, bledy.length === 0, bledy.join(" | "));
    await kontekst.close();
  }
}

/* ---------- Dostęp: pliki w eksploratorze i dodanie klucza ---------- */

async function scenariuszDostepu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, DOSTEP + "?karta=klucze");
  await sekcja(strona, "dostep-klucze").waitFor({ timeout: 10000 });
  const pliki = await strona.locator('[data-element-sciezki$="/.ssh/authorized_keys"]').count();
  wynik("dostęp: plik kluczy każdego konta ma element ścieżki", pliki === 3, String(pliki));
  const akcje = await strona.locator('[data-element-sciezki$="/.ssh/authorized_keys"]').first().evaluate((el) => [...el.querySelectorAll("[data-dzialanie-sciezki]")].map((a) => [a.getAttribute("data-dzialanie-sciezki"), a.getAttribute("href")]));
  const plikRoot = await strona.locator('[data-element-sciezki$="/.ssh/authorized_keys"]').first().getAttribute("data-element-sciezki");
  wynik("dostęp: plik kluczy otwiera się w edytorze i w eksploratorze", akcje.some(([a, h]) => a === "podglad" && h === "#/serwer/danaco-nexus/edycja/" + encodeURIComponent(plikRoot))
    && akcje.some(([a, h]) => a === "eksplorator" && h.startsWith("#/serwer/danaco-nexus/pliki/")), JSON.stringify(akcje));
  await przejdz(strona, DOSTEP + "?karta=ssh");
  await czekajNaTabele(strona, "dostep-ssh");
  const katalogSshd = strona.locator('[data-element-sciezki="/etc/ssh/sshd_config.d"]');
  wynik("dostęp: katalog ustawień SSH otwiera się w eksploratorze", (await katalogSshd.count()) === 1
    && (await katalogSshd.first().evaluate((el) => [...el.querySelectorAll("[data-dzialanie-sciezki=eksplorator]")].map((a) => a.getAttribute("href")))).includes("#/serwer/danaco-nexus/pliki/" + encodeURIComponent("/etc/ssh/sshd_config.d")));
  await dtKlikAkcje(wiersze(strona, "dostep-ssh").filter({ hasText: "40-danaco-root-sftp.conf" }).locator('[data-akcja="table-action"]'));
  const panelPliku = strona.locator('[data-detail-panel="dostep-ssh"]');
  await panelPliku.waitFor({ timeout: 5000 });
  const plikSshd = panelPliku.locator('[data-element-sciezki="/etc/ssh/sshd_config.d/40-danaco-root-sftp.conf"]');
  wynik("dostęp: plik ustawień SSH ma podgląd w edytorze (w panelu pliku)", (await plikSshd.count()) >= 1
    && (await plikSshd.first().evaluate((el) => [...el.querySelectorAll("[data-dzialanie-sciezki=podglad]")].map((a) => a.getAttribute("href")))).includes("#/serwer/danaco-nexus/edycja/" + encodeURIComponent("/etc/ssh/sshd_config.d/40-danaco-root-sftp.conf")));

  await przejdz(strona, DOSTEP + "?karta=nowy");
  const dodaj = klucz(strona, "dostep|klucz|dodaj");
  await dodaj.waitFor({ timeout: 8000 });
  wynik("dostęp: bez klucza przycisk jest wyłączony z powodem", (await dodaj.getAttribute("aria-disabled")) === "true" && /Wklej wiersz klucza publicznego/.test(await dodaj.getAttribute("data-opis")));
  const poleKlucza = klucz(strona, "dostep|wejscie-klucza");
  await poleKlucza.fill("to nie jest klucz");
  wynik("dostęp: tekst niebędący kluczem jest odrzucany w formularzu", (await dodaj.getAttribute("aria-disabled")) === "true" && /nie wygląda na klucz publiczny/.test(await dodaj.getAttribute("data-opis")));
  await poleKlucza.fill(KLUCZ_PUBLICZNY + "\n" + KLUCZ_PUBLICZNY);
  wynik("dostęp: dwa wiersze są odrzucane", (await dodaj.getAttribute("aria-disabled")) === "true" && /dokładnie jeden wiersz/.test(await dodaj.getAttribute("data-opis")));
  await poleKlucza.fill(KLUCZ_PUBLICZNY);
  await strona.locator('[data-klucz="zarz|pole|konto-klucza"] select').selectOption("agent");
  wynik("dostęp: poprawny klucz odblokowuje przycisk", (await dodaj.getAttribute("aria-disabled")) === null);
  await otworzOknoPrzyciskiem(strona, dodaj);
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("dostęp: okno dostaje konto i wiersz klucza", przygotowanie.akcja === "dodaj-klucz-ssh" && przygotowanie.cel.konto === "agent" && przygotowanie.cel.klucz === KLUCZ_PUBLICZNY, JSON.stringify(przygotowanie));
  wynik("dostęp: okno nie wymaga wpisywania nazwy konta", await oknoBezWpisywania(strona));
  await potwierdz(strona);
  await zamknijPoSukcesie(strona);
  wynik("dostęp: wykonanie dopisuje klucz do wskazanego konta, bez pola z wpisanym słowem", (await licznik()).bezpieczenstwo.akcja === "dodaj-klucz-ssh" && !(await licznik()).bezpieczenstwo.pola.includes("potwierdzenie"));
  wynik("dostęp: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Konta: usunięcie konta i ustawienie hasła ---------- */

async function scenariuszKont(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, KONTA);
  await czekajNaTabele(strona, "konta");
  const menu = async (nazwa) => {
    await wierszO(strona, "konta", nazwa).locator('[data-akcja="more"]').click();
    const pozycje = await strona.locator('.action-menu-open [role="menuitem"]').evaluateAll((l) => l.map((b) => b.textContent.trim()));
    await strona.keyboard.press("Escape");
    return pozycje.filter((p) => p !== "Szczegóły").join("|");
  };
  wynik("konta: konta właściciela i usług mają te same działania w menu co inne konta", (await menu("root")) === "Zablokuj konto|Ustaw hasło|Usuń konto" && (await menu("admin")) === "Zablokuj konto|Ustaw hasło|Usuń konto"
    && (await menu("danaco-nexus-2-languagetool")) === "Zablokuj konto|Ustaw hasło|Usuń konto");
  wynik("konta: zwykłe konto ma zablokowanie, hasło i usunięcie", (await menu("anna-kowalska")) === "Zablokuj konto|Ustaw hasło|Usuń konto");
  wynik("konta: konto zablokowane ma plakietkę i „Odblokuj konto” w menu", /Zablokowane/.test(await tekstWiersza(wierszO(strona, "konta", "jan"))) && (await menu("jan")) === "Odblokuj konto|Ustaw hasło|Usuń konto");

  await wybierzZMenu(strona, wierszO(strona, "konta", "jan"), "Usuń konto");
  await oknoK(strona).waitFor({ state: "visible", timeout: 8000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("konta: usunięcie wskazuje konto i nie niesie sekretu", przygotowanie.akcja === "usun-konto" && JSON.stringify(przygotowanie.cel) === JSON.stringify({ konto: "jan" }) && !("sekret" in przygotowanie), JSON.stringify(przygotowanie));
  wynik("konta: okno usuwania pyta o usunięcie konta i nie wymaga wpisywania jego nazwy", await oknoBezWpisywaniaK(strona) && /Usunąć konto\?/.test(await oknoK(strona).locator("h2").innerText()));
  wynik("konta: samo otwarcie okna nie usuwa konta", (await licznik()).wykonaj === 0);
  await potwierdzK(strona);
  await zamknijPoSukcesieK(strona);
  await strona.waitForFunction(() => !/\bjan\b/.test(document.querySelector('[data-table="konta"]').textContent), null, { timeout: 4000 });
  wynik("konta: usunięte konto znika z listy od razu", (await wierszO(strona, "konta", "jan").count()) === 0);
  wynik("konta: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszKontZbiorczo(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, KONTA);
  await czekajNaTabele(strona, "konta");
  await wierszO(strona, "konta", "anna-kowalska").locator('[data-akcja="table-select"]').check();
  await wierszO(strona, "konta", "root").locator('[data-akcja="table-select"]').check();
  await strona.locator('[data-akcja="accounts-bulk-block"]').click();
  const potwierdzenie = strona.locator("#okno-potwierdzenia");
  await potwierdzenie.locator('[data-akcja="confirm"]').waitFor({ timeout: 5000 });
  const tresc = (await potwierdzenie.innerText()).replace(/\s+/g, " ");
  wynik("konta: jedno okno blokowania wymienia konto zwykłe i pomija krytyczne", /Zablokować zaznaczone konta\?/.test(tresc) && /anna-kowalska/.test(tresc) && /Pominie \(1\)/.test(tresc) && /root/.test(tresc) && /tylko pojedynczo/.test(tresc), tresc.slice(0, 300));
  wynik("konta: samo otwarcie okna niczego nie wykonuje", (await licznik()).wykonaj === 0);
  await potwierdzenie.locator('[data-akcja="confirm"]').click();
  for (let i = 0; i < 80 && (await licznik()).wykonaj < 1; i += 1) await pauza(100);
  const l = await licznik();
  wynik("konta: potwierdzenie blokuje tylko konto zwykłe istniejącą akcją", l.wykonaj === 1 && l.ostatniePrzygotowanie.akcja === "zablokuj-konto" && l.ostatniePrzygotowanie.cel.konto === "anna-kowalska", JSON.stringify(l.ostatniePrzygotowanie));
  wynik("konta: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszHasla(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, KONTA + "?karta=haslo");
  await pole(strona, "nowe-haslo").waitFor({ timeout: 10000 });
  await strona.locator('[data-klucz="zarz|pole|konto-hasla"] select').selectOption("anna-kowalska");
  const ustaw = klucz(strona, "konta|haslo|ustaw");
  wynik("hasło: bez hasła przycisk jest wyłączony z powodem", (await ustaw.getAttribute("aria-disabled")) === "true" && /co najmniej 12 znaków/.test(await ustaw.getAttribute("data-opis")));
  await wpisz(strona, "nowe-haslo", "Krotkie-1");
  wynik("hasło: za krótkie hasło jest odrzucane", /co najmniej 12 znaków/.test(await ustaw.getAttribute("data-opis")));
  await wpisz(strona, "nowe-haslo", "anna-kowalska-haslo-1");
  wynik("hasło: hasło z nazwą konta jest odrzucane", /nie może zawierać nazwy konta/.test(await ustaw.getAttribute("data-opis")));
  await wpisz(strona, "nowe-haslo", HASLO);
  await wpisz(strona, "powtorz-haslo", HASLO + "x");
  wynik("hasło: różne wpisy są odrzucane", /muszą być takie same/.test(await ustaw.getAttribute("data-opis")));
  wynik("hasło: pola hasła są maskowane", (await pole(strona, "nowe-haslo").getAttribute("type")) === "password" && (await pole(strona, "powtorz-haslo").getAttribute("type")) === "password");
  await wpisz(strona, "powtorz-haslo", HASLO);
  wynik("hasło: zgodne hasła odblokowują przycisk", (await ustaw.getAttribute("aria-disabled")) === null);
  await ustaw.click();
  await oknoK(strona).waitFor({ state: "visible", timeout: 8000 });
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("hasło: hasło idzie tylko w treści przygotowania, poza celem akcji", przygotowanie.akcja === "ustaw-haslo-konta" && przygotowanie.sekret === HASLO && JSON.stringify(przygotowanie.cel) === JSON.stringify({ konto: "anna-kowalska" }), JSON.stringify(przygotowanie.cel));
  const adres = await strona.evaluate(() => location.href);
  wynik("hasło: hasła nie ma w adresie strony", !adres.includes(HASLO) && !adres.includes(encodeURIComponent(HASLO)), adres);
  const tekstOkna = await oknoK(strona).innerText();
  wynik("hasło: okno potwierdzenia nie pokazuje hasła", !tekstOkna.includes(HASLO));
  wynik("hasło: pola formularza są już puste", (await pole(strona, "nowe-haslo").inputValue()) === "" && (await pole(strona, "powtorz-haslo").inputValue()) === "");
  wynik("hasło: okno nie wymaga wpisywania nazwy konta", await oknoBezWpisywaniaK(strona));
  await potwierdzK(strona);
  await zamknijPoSukcesieK(strona);
  const wpis = (await licznik()).bezpieczenstwo;
  wynik("hasło: wykonanie nie niesie hasła, tylko token", wpis.akcja === "ustaw-haslo-konta" && !wpis.pola.includes("sekret") && JSON.stringify(wpis).indexOf(HASLO) === -1, JSON.stringify(wpis));
  const pamiec = await strona.evaluate((haslo) => ({
    tekst: document.body.innerText.includes(haslo), html: document.documentElement.outerHTML.includes(haslo),
    magazyny: JSON.stringify([{ ...localStorage }, { ...sessionStorage }]).includes(haslo),
  }), HASLO);
  wynik("hasło: po zamknięciu okna hasła nie ma w stronie ani w pamięci przeglądarki", !pamiec.tekst && !pamiec.html && !pamiec.magazyny, JSON.stringify(pamiec));
  await przejdz(strona, KONTA);
  await czekajNaTabele(strona, "konta");
  await wybierzZMenu(strona, wierszO(strona, "konta", "jan"), "Ustaw hasło");
  await strona.waitForFunction(() => document.activeElement && document.activeElement.id === "zarz-nowe-haslo", null, { timeout: 4000 });
  wynik("hasło: wiersz konta przenosi je do formularza i ustawia fokus na hasło", (await strona.locator('[data-klucz="zarz|pole|konto-hasla"] select').inputValue()) === "jan");
  wynik("hasło: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Karta wizyty: „Zablokuj adres” ---------- */

async function scenariuszKartyWizyty(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, WIZYTA);
  // Karta wizyty na klockach: „Zablokuj adres” jest pozycją menu „Więcej ▾” w szkielecie strony; zapora serwera to cel akcji (okno skutków), nie osobny odnośnik.
  await strona.locator('.naglowek-strony-akcje [data-akcja="more"]').waitFor({ timeout: 8000 });
  await strona.locator('.naglowek-strony-akcje [data-akcja="more"]').click();
  const przycisk = strona.locator('.naglowek-strony-akcje .action-menu-item[data-akcja="block-address"]');
  await przycisk.waitFor({ timeout: 8000 });
  wynik("wizyta: karta ma w menu „Więcej” działanie „Zablokuj adres”", (await przycisk.getAttribute("aria-disabled")) !== "true");
  await otworzOknoPrzyciskiem(strona, przycisk);
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("wizyta: blokada dostaje adres wizyty, serwer wizyty i komentarz z witryną", przygotowanie.akcja === "zablokuj-adres-w-zaporze" && przygotowanie.serwer === "danaco-nexus"
    && przygotowanie.cel.adres === "91.201.1.1" && przygotowanie.cel.komentarz === "Wizyta: danaco-nexus.pl", JSON.stringify(przygotowanie));
  wynik("wizyta: okno nie wymaga wpisywania adresu", await oknoBezWpisywania(strona));
  await potwierdz(strona);
  await zamknijPoSukcesie(strona);
  wynik("wizyta: blokada wykonana", (await licznik()).bezpieczenstwo.cel.adres === "91.201.1.1");
  await przejdz(strona, ZAPORA);
  await wiersze(strona, "zapora-reguly").filter({ hasText: "91.201.1.1" }).waitFor({ timeout: 8000 });
  wynik("wizyta: zablokowany adres jest od razu na liście reguł zapory", true);
  wynik("wizyta: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Telefon i dostępność ---------- */

async function scenariuszTelefonu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ZAPORA_BLOKADY, { szerokosc: 400 });
  await czekajNaTabele(strona, "zapora-blokady");
  wynik("telefon: Zapora bez przewijania w poziomie", await bezNadmiaru(strona));
  const wysokosci = await strona.evaluate(() => [...document.querySelectorAll('[data-table="zapora-blokady"] .data-table-actions .action-menu-toggle, [data-klucz="zapora|blokada|zablokuj"]')].map((b) => Math.round(b.getBoundingClientRect().height)));
  wynik("telefon: przyciski blokad mają co najmniej 24 px", wysokosci.length >= 3 && wysokosci.every((w) => w >= 24), JSON.stringify(wysokosci));
  await zrzut(strona, "zapora-400");
  await przejdz(strona, DOSTEP + "?karta=nowy");
  await sekcja(strona, "dostep-nowy-klucz").waitFor({ timeout: 8000 });
  wynik("telefon: Dostęp z formularzem klucza bez przewijania w poziomie", await bezNadmiaru(strona));
  await przejdz(strona, KONTA + "?karta=haslo");
  await sekcja(strona, "konta-haslo").waitFor({ timeout: 8000 });
  wynik("telefon: Konta z formularzem hasła bez przewijania w poziomie", await bezNadmiaru(strona));
  await zrzut(strona, "konta-400");
  wynik("telefon: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszDostepnosci(przegladarka) {
  const axe = zrodloAxe();
  if (axe === null) {
    console.log("POMIN  dostępność paczki bezpieczeństwa: brak biblioteki axe-core (ustaw AXE_CORE na ścieżkę axe.min.js)");
    return;
  }
  const widoki = [
    [ZAPORA, ['[data-table="zapora-reguly"]'], "Zapora: reguły"],
    [ZAPORA_BLOKADY, ['[data-section="zapora-fail2ban"]', '[data-section="zapora-blokada"]'], "Zapora: blokady"],
    [ZAPORA_DOCKER, ['[data-section="zapora-docker"]'], "Zapora: Docker"],
    [DOSTEP + "?karta=klucze", ['[data-section="dostep-klucze"]'], "Dostęp: klucze"],
    [DOSTEP + "?karta=nowy", ['[data-section="dostep-nowy-klucz"]'], "Dostęp: nowy klucz"],
    [KONTA, ['[data-table="konta"]'], "Konta"],
    [KONTA + "?karta=haslo", ['[data-section="konta-haslo"]'], "Konta: hasło"],
    [WIZYTA, ['[data-section="odw-fakty"]'], "karta wizyty"],
  ];
  for (const szerokosc of [1366, 400]) {
    for (const [trasa, selektory, nazwa] of widoki) {
      const { kontekst, strona } = await otworz(przegladarka, trasa, { szerokosc });
      await strona.locator(selektory[0]).first().waitFor({ timeout: 10000 });
      const naruszenia = await naruszeniaAxe(strona, axe, selektory);
      wynik(`dostępność ${szerokosc} px: ${nazwa}`, naruszenia.length === 0, naruszenia.join("; "));
      await kontekst.close();
    }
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
    const wszystkie = {
      scenariuszZaporyBlokada, scenariuszFail2ban, scenariuszFail2banZbiorczo, scenariuszStanowZapory, scenariuszPortowDockera, scenariuszPortowDockeraOdcietychRegula, scenariuszDostepu, scenariuszKont,
      scenariuszKontZbiorczo, scenariuszHasla, scenariuszKartyWizyty, scenariuszTelefonu, scenariuszDostepnosci,
    };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await stub("/_scenariusz", SCENARIUSZ_POCZATKOWY);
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
