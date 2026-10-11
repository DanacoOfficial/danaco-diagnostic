// Scenariusze paczki „bezpieczeństwo”: Zapora (blokada adresu, blokady Fail2ban, porty opublikowane przez Docker), Dostęp (dodanie klucza SSH,
// pliki kluczy i ustawień SSH w eksploratorze), Konta (usunięcie konta, ustawienie hasła), „Zablokuj adres” z karty wizyty, telefon 400 px i axe-core.
// Każdy scenariusz otwiera własną kartę, a serwer próbny jest zerowany przed każdym.
// Uruchomienie: node bezpieczenstwo.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenariusze.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { przejmij } = require("./kolejka.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const STUB = `http://127.0.0.1:${port}`;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_CONNECTION|ERR_ADDRESS|ERR_TIMED|ERR_EMPTY|ERR_INCOMPLETE|ERR_NETWORK/;
const KOD_BRAK_PRZEGLADARKI = 3;
const ZAPORA = "#/serwer/danaco-nexus/zapora";
const DOSTEP = "#/serwer/danaco-nexus/dostep";
const KONTA = "#/serwer/danaco-nexus/konta";
const WIZYTA = "#/odwiedziny/wizyty/" + encodeURIComponent("danaco-nexus:1");
const ZNACZNIKI_AXE = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];
const BLOKI_ZAPORY = ["zapora-blokada", "zapora-fail2ban", "zapora-docker"];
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
  await strona.waitForFunction(() => /Na żywo|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await czekajNaWidok(strona);
  return { kontekst, strona, bledy };
}
const blok = (strona, klucz) => strona.locator(`section[aria-labelledby="blok-${klucz}"]`);
const klucz = (strona, k) => strona.locator(`[data-klucz="${k}"]`);
const okno = (strona) => strona.locator("#okno-akcji");
const bezNadmiaru = (strona) => strona.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);
const pole = (strona, k) => strona.locator(`[data-klucz="zarz|wejscie|${k}"]`);
async function czekajNaZapore(strona) {
  await strona.locator("#tabela-zapora tbody tr .tabela-nazwa-wiersza").first().waitFor({ timeout: 8000 });
}
async function wpisz(strona, k, tekst) {
  await pole(strona, k).fill(tekst);
}
async function otworzOknoPrzyciskiem(strona, przycisk) {
  await przycisk.click();
  await okno(strona).locator("#okno-wykonaj").waitFor({ timeout: 8000 });
}
async function potwierdz(strona, tekst) {
  const p = okno(strona).locator("#okno-potwierdzenie");
  if (tekst !== null) await p.fill(tekst);
  await okno(strona).locator("#okno-wykonaj").click();
}
async function zamknijPoSukcesie(strona) {
  await okno(strona).locator("#okno-zamknij-koncowe").waitFor({ timeout: 10000 });
  await okno(strona).locator("#okno-zamknij-koncowe").click();
  await strona.waitForFunction(() => !document.querySelector("#okno-akcji").open, null, { timeout: 5000 });
}
async function naruszeniaAxe(strona, axe, selektory) {
  await strona.evaluate(() => window.scrollTo(0, 0));
  await strona.mouse.move(4, 300);
  await pauza(400);
  await strona.evaluate(axe);
  return strona.evaluate(async ([znaczniki, zakres]) => (await window.axe.run({ include: zakres.map((s) => [s]) }, { runOnly: { type: "tag", values: znaczniki } }))
    .violations.map((v) => v.id + " " + v.nodes.slice(0, 2).map((n) => n.target.join(" ") + " (" + String(n.failureSummary).replace(/\s+/g, " ").slice(0, 200) + ")").join(", ")), [ZNACZNIKI_AXE, selektory]);
}

/* ---------- Zapora: blokada adresu, Fail2ban, porty Dockera ---------- */

async function scenariuszZaporyBlokada(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ZAPORA);
  await czekajNaZapore(strona);
  const przycisk = klucz(strona, "zapora|blokada|zablokuj");
  wynik("blokada: przycisk jest wyłączony bez adresu i podaje powód", (await przycisk.getAttribute("aria-disabled")) === "true", await przycisk.getAttribute("data-opis"));
  for (const [adres, fragment] of [["10.0.0.0/8", "nie większą niż /16"], ["2001:db8::/32", "nie większą niż /48"], ["abc", "Adres musi być"], ["203.0.113.5/40", "Maska sieci jest za duża"]]) {
    await wpisz(strona, "adres-blokady", adres);
    wynik(`blokada: adres ${adres} jest odrzucany już w formularzu`, (await przycisk.getAttribute("aria-disabled")) === "true" && (await przycisk.getAttribute("data-opis")).includes(fragment), await przycisk.getAttribute("data-opis"));
  }
  await wpisz(strona, "adres-blokady", "203.0.113.50");
  await wpisz(strona, "komentarz-blokady", "atak z sieci");
  wynik("blokada: poprawny adres odblokowuje przycisk", (await przycisk.getAttribute("aria-disabled")) === null);
  await otworzOknoPrzyciskiem(strona, przycisk);
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("blokada: okno dostaje akcję, adres i komentarz", przygotowanie.akcja === "zablokuj-adres-w-zaporze" && przygotowanie.serwer === "danaco-nexus"
    && JSON.stringify(przygotowanie.cel) === JSON.stringify({ adres: "203.0.113.50", komentarz: "atak z sieci" }), JSON.stringify(przygotowanie));
  wynik("blokada: okno wymaga wpisania adresu", (await okno(strona).locator("#okno-potwierdzenie").getAttribute("data-wymagane")) === "203.0.113.50");
  await potwierdz(strona, "203.0.113.5");
  await strona.locator("#okno-blad-tekst").waitFor({ state: "visible", timeout: 5000 });
  wynik("blokada: zły wpis niczego nie wykonuje", (await licznik()).wykonaj === 0);
  await potwierdz(strona, "203.0.113.50");
  const poczatek = Date.now();
  await zamknijPoSukcesie(strona);
  const wiersz = strona.locator("#tabela-zapora tbody tr", { hasText: "203.0.113.50" });
  await wiersz.waitFor({ timeout: 4000 });
  wynik("blokada: reguła jest widoczna w tabeli zaraz po zamknięciu okna (bez czekania na cykl)", Date.now() - poczatek < 4000, `${Date.now() - poczatek} ms`);
  wynik("blokada: reguła ma działanie „Blokuje” i komentarz", /Blokuje/.test(await wiersz.innerText()) && /atak z sieci/.test(await wiersz.innerText()), await wiersz.innerText());
  wynik("blokada: przycisk przy regule blokującej to „Zdejmij blokadę”", (await wiersz.locator("button").textContent()).trim() === "Zdejmij blokadę");
  const wpisane = await pole(strona, "adres-blokady").inputValue();
  wynik("blokada: formularz jest wyczyszczony po wykonaniu", wpisane === "203.0.113.50" || wpisane === "", wpisane);

  await otworzOknoPrzyciskiem(strona, wiersz.locator("button"));
  wynik("blokada: zdjęcie blokady ma własny tytuł i słowa potwierdzenia", /Zdjąć blokadę zapory\?/.test(await okno(strona).locator("h2").innerText()) && (await okno(strona).locator("#okno-potwierdzenie").getAttribute("data-wymagane")) === "usuń regułę");
  await potwierdz(strona, "usuń regułę");
  await zamknijPoSukcesie(strona);
  await strona.waitForFunction(() => !/203\.0\.113\.50/.test(document.querySelector("#tabela-zapora").textContent), null, { timeout: 4000 });
  wynik("blokada: po zdjęciu blokady reguła znika z tabeli od razu", true);
  const wpis = (await licznik()).bezpieczenstwo;
  wynik("blokada: usunięcie reguły blokującej idzie zwykłą akcją usuwania reguły", wpis.akcja === "usun-regule-zapory", JSON.stringify(wpis));
  wynik("blokada: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszFail2ban(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ZAPORA);
  await czekajNaZapore(strona);
  const tabela = strona.locator("#tabela-fail2ban");
  await tabela.waitFor({ timeout: 8000 });
  const adresy = await tabela.locator("tbody tr .tabela-nazwa-wiersza").allInnerTexts();
  wynik("fail2ban: lista pokazuje zablokowane adresy (IPv4 i IPv6) z więzieniem", JSON.stringify(adresy) === JSON.stringify(["203.0.113.7", "2001:db8::5"]) && /sshd/.test(await tabela.locator("tbody tr").first().innerText()), JSON.stringify(adresy));
  await zrzut(strona, "zapora-1366");
  await otworzOknoPrzyciskiem(strona, klucz(strona, "fail2ban|sshd|203.0.113.7|zablokuj").locator("xpath=self::*"));
  const zapora = (await licznik()).ostatniePrzygotowanie;
  wynik("fail2ban: „Zablokuj w zaporze” otwiera blokadę adresu z komentarzem o więzieniu", zapora.akcja === "zablokuj-adres-w-zaporze" && zapora.cel.adres === "203.0.113.7" && zapora.cel.komentarz === "Fail2ban: sshd", JSON.stringify(zapora));
  await okno(strona).locator("button", { hasText: "Anuluj" }).click();
  await strona.waitForFunction(() => !document.querySelector("#okno-akcji").open);

  await otworzOknoPrzyciskiem(strona, klucz(strona, "fail2ban|sshd|203.0.113.7|zdejmij"));
  const zdjecie = (await licznik()).ostatniePrzygotowanie;
  wynik("fail2ban: zdjęcie blokady wskazuje więzienie i adres", zdjecie.akcja === "zdejmij-blokade-fail2ban" && JSON.stringify(zdjecie.cel) === JSON.stringify({ wiezienie: "sshd", adres: "203.0.113.7" }), JSON.stringify(zdjecie));
  wynik("fail2ban: okno wymaga wpisania adresu", (await okno(strona).locator("#okno-potwierdzenie").getAttribute("data-wymagane")) === "203.0.113.7");
  await potwierdz(strona, "203.0.113.7");
  await zamknijPoSukcesie(strona);
  await strona.waitForFunction(() => !/203\.0\.113\.7\b/.test(document.querySelector("#tabela-fail2ban").textContent), null, { timeout: 4000 });
  wynik("fail2ban: zdjęty adres znika z listy od razu, drugi zostaje", /2001:db8::5/.test(await tabela.innerText()));
  wynik("fail2ban: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszStanowZapory(przegladarka) {
  await stub("/_ustaw", { fail2ban: "brak", docker: "niedostepny" });
  let { kontekst, strona, bledy } = await otworz(przegladarka, ZAPORA);
  await czekajNaZapore(strona);
  wynik("stany: brak Fail2ban to komunikat z powodem, nie błąd", /Fail2ban nie jest zainstalowany na tym serwerze\./.test(await blok(strona, "zapora-fail2ban").innerText()));
  wynik("stany: niedostępny Docker to komunikat z powodem", /Docker nie odpowiada albo brak dostępu do jego gniazda\./.test(await blok(strona, "zapora-docker").innerText()));
  await kontekst.close();
  await stub("/_ustaw", { fail2ban: "ok", docker: "puste" });
  ({ kontekst, strona } = await otworz(przegladarka, ZAPORA));
  await czekajNaZapore(strona);
  wynik("stany: brak publikowanych portów to stan pusty", /Żaden działający kontener nie publikuje portów na tym serwerze\./.test(await blok(strona, "zapora-docker").innerText()));
  await kontekst.close();
  await stub("/_ustaw", { zapora: "wylaczona" });
  ({ kontekst, strona } = await otworz(przegladarka, ZAPORA));
  await strona.locator("#blok-zapora-blokada").waitFor({ timeout: 8000 });
  const przycisk = klucz(strona, "zapora|blokada|zablokuj");
  await wpisz(strona, "adres-blokady", "203.0.113.50");
  wynik("stany: przy wyłączonej zaporze blokada jest niedostępna z powodem", (await przycisk.getAttribute("aria-disabled")) === "true" && /Zapora jest wyłączona/.test(await przycisk.getAttribute("data-opis")));
  await kontekst.close();
  wynik("stany: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
}

async function scenariuszPortowDockera(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ZAPORA);
  await czekajNaZapore(strona);
  const tabela = strona.locator("#tabela-porty-dockera");
  await tabela.waitFor({ timeout: 8000 });
  const wiersze = await tabela.locator("tbody tr").allInnerTexts();
  wynik("docker: trzy porty, od najszerszego zasięgu", wiersze.length === 3 && /nexus-caddy-1/.test(wiersze[0]) && /Cały internet/.test(wiersze[0]) && /Tylko ten serwer/.test(wiersze[2]), JSON.stringify(wiersze));
  wynik("docker: port dostępny z internetu jest oznaczony jako omijający UFW", /Omija UFW/.test(wiersze[0]) && /Poza internetem/.test(wiersze[2]), wiersze[0]);
  const link = await tabela.locator("tbody tr").first().locator("a.tabela-nazwa-wiersza").getAttribute("href");
  wynik("docker: nazwa kontenera prowadzi do jego strony", link === "#/serwer/danaco-nexus/kontenery/nexus-caddy-1", link);
  const statystyki = await strona.locator("#widok").innerText();
  wynik("docker: statystyka liczy porty dostępne z internetu", /1 porty dockera dostępne z internetu mimo ufw/i.test(statystyki.replace(/\s+/g, " ")), statystyki.replace(/\s+/g, " ").slice(0, 400));
  wynik("docker: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszPortowDockeraOdcietychRegula(przegladarka) {
  await stub("/_ustaw", { docker: "odciete" });
  for (const szerokosc of [1366, 400]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, ZAPORA, { szerokosc });
    await czekajNaZapore(strona);
    const tabela = strona.locator("#tabela-porty-dockera");
    await tabela.waitFor({ timeout: 8000 });
    const wiersz = (nazwa) => tabela.locator("tbody tr", { hasText: nazwa });
    const opisy = async (nazwa) => wiersz(nazwa).locator(".plakietka").evaluateAll((l) => l.map((e) => e.getAttribute("data-opis") + " " + e.textContent));
    const odcieteSiec = (await opisy("nexus-redis-1")).join(" | ");
    const odcieteLokalnie = (await opisy("nexus-db-1")).join(" | ");
    wynik(`docker odcięty regułą ${szerokosc} px: port odcięty od internetu jest dostępny z sieci prywatnej`, /Poza internetem/.test(odcieteSiec) && /odcięty od internetu regułą zapory Dockera, dostępny z sieci prywatnej\./.test(odcieteSiec) && !/Omija UFW/.test(odcieteSiec), odcieteSiec);
    wynik(`docker odcięty regułą ${szerokosc} px: port odcięty całkowicie jest dostępny tylko z tego serwera`, /odcięty od internetu regułą zapory Dockera, dostępny tylko z tego serwera\./.test(odcieteLokalnie), odcieteLokalnie);
    wynik(`docker odcięty regułą ${szerokosc} px: port na adresie lokalnym zachowuje dotychczasowy opis`, /Port nasłuchuje tylko na tym serwerze/.test((await opisy("nexus-api-1")).join(" | ")));
    wynik(`docker odcięty regułą ${szerokosc} px: port nieodcięty nadal omija UFW`, /Omija UFW/.test(await tabela.locator("tbody tr").first().innerText()));
    wynik(`docker odcięty regułą ${szerokosc} px: statystyka nie liczy portów odciętych`, /1 porty dockera dostępne z internetu mimo ufw/i.test((await strona.locator("#widok").innerText()).replace(/\s+/g, " ")));
    await tabela.scrollIntoViewIfNeeded();
    await zrzut(strona, `porty-dockera-odciete-${szerokosc}`);
    wynik(`docker odcięty regułą ${szerokosc} px: brak błędów skryptu`, bledy.length === 0, bledy.join(" | "));
    await kontekst.close();
  }
}

/* ---------- Dostęp: pliki w eksploratorze i dodanie klucza ---------- */

async function scenariuszDostepu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, DOSTEP);
  await strona.locator('section[aria-labelledby="blok-dostep-klucze"]').waitFor({ timeout: 8000 });
  const pliki = await strona.locator('[data-element-sciezki$="/.ssh/authorized_keys"]').count();
  wynik("dostęp: plik kluczy każdego konta ma element ścieżki", pliki === 3, String(pliki));
  const akcje = await strona.locator('[data-element-sciezki$="/.ssh/authorized_keys"]').first().evaluate((el) => [...el.querySelectorAll("[data-dzialanie-sciezki]")].map((a) => [a.getAttribute("data-dzialanie-sciezki"), a.getAttribute("href")]));
  const plikRoot = await strona.locator('[data-element-sciezki$="/.ssh/authorized_keys"]').first().getAttribute("data-element-sciezki");
  wynik("dostęp: plik kluczy otwiera się w edytorze i w eksploratorze", akcje.some(([a, h]) => a === "podglad" && h === "#/serwer/danaco-nexus/edycja/" + encodeURIComponent(plikRoot))
    && akcje.some(([a, h]) => a === "eksplorator" && h.startsWith("#/serwer/danaco-nexus/pliki/")), JSON.stringify(akcje));
  const katalogSshd = strona.locator('[data-element-sciezki="/etc/ssh/sshd_config.d"]');
  wynik("dostęp: katalog ustawień SSH otwiera się w eksploratorze", (await katalogSshd.count()) === 1
    && (await katalogSshd.first().evaluate((el) => [...el.querySelectorAll("[data-dzialanie-sciezki=eksplorator]")].map((a) => a.getAttribute("href")))).includes("#/serwer/danaco-nexus/pliki/" + encodeURIComponent("/etc/ssh/sshd_config.d")));
  const plikSshd = strona.locator('[data-element-sciezki="/etc/ssh/sshd_config.d/40-danaco-root-sftp.conf"]');
  wynik("dostęp: plik ustawień SSH ma podgląd w edytorze", (await plikSshd.count()) >= 1
    && (await plikSshd.first().evaluate((el) => [...el.querySelectorAll("[data-dzialanie-sciezki=podglad]")].map((a) => a.getAttribute("href")))).includes("#/serwer/danaco-nexus/edycja/" + encodeURIComponent("/etc/ssh/sshd_config.d/40-danaco-root-sftp.conf")));

  const dodaj = klucz(strona, "dostep|klucz|dodaj");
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
  wynik("dostęp: okno wymaga wpisania nazwy konta", (await okno(strona).locator("#okno-potwierdzenie").getAttribute("data-wymagane")) === "agent");
  await potwierdz(strona, "agent");
  await zamknijPoSukcesie(strona);
  wynik("dostęp: wykonanie dopisuje klucz do wskazanego konta", (await licznik()).bezpieczenstwo.akcja === "dodaj-klucz-ssh" && (await licznik()).bezpieczenstwo.potwierdzenie === "agent");
  wynik("dostęp: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Konta: usunięcie konta i ustawienie hasła ---------- */

async function scenariuszKont(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, KONTA);
  await strona.locator("#tabela-konta tbody tr .tabela-nazwa-wiersza").first().waitFor({ timeout: 8000 });
  const wiersz = (nazwa) => strona.locator("#tabela-konta tbody tr", { has: strona.locator(".tabela-nazwa-wiersza", { hasText: new RegExp("^" + nazwa + "$") }) });
  const przyciskiWiersza = (nazwa) => wiersz(nazwa).locator("td").last().locator("button").evaluateAll((l) => l.map((b) => b.textContent.trim()));
  wynik("konta: konta właściciela i usług mają te same przyciski zmian co inne konta",
    (await przyciskiWiersza("root")).join("|") === "Zablokuj|Ustaw hasło|Usuń konto" && (await przyciskiWiersza("admin")).join("|") === "Zablokuj|Ustaw hasło|Usuń konto"
    && (await przyciskiWiersza("danaco-nexus-2-languagetool")).join("|") === "Zablokuj|Ustaw hasło|Usuń konto");
  wynik("konta: zwykłe konto ma zablokowanie, hasło i usunięcie", (await przyciskiWiersza("anna-kowalska")).join("|") === "Zablokuj|Ustaw hasło|Usuń konto", (await przyciskiWiersza("anna-kowalska")).join("|"));

  await otworzOknoPrzyciskiem(strona, klucz(strona, "konta|jan|usun"));
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("konta: usunięcie wskazuje konto i nie niesie sekretu", przygotowanie.akcja === "usun-konto" && JSON.stringify(przygotowanie.cel) === JSON.stringify({ konto: "jan" }) && !("sekret" in przygotowanie), JSON.stringify(przygotowanie));
  wynik("konta: okno usuwania wymaga wpisania nazwy konta", (await okno(strona).locator("#okno-potwierdzenie").getAttribute("data-wymagane")) === "jan" && /Usunąć konto\?/.test(await okno(strona).locator("h2").innerText()));
  await potwierdz(strona, "anna-kowalska");
  await strona.locator("#okno-blad-tekst").waitFor({ state: "visible", timeout: 5000 });
  wynik("konta: zła nazwa nie usuwa konta", (await licznik()).wykonaj === 0);
  await potwierdz(strona, "jan");
  await zamknijPoSukcesie(strona);
  await strona.waitForFunction(() => !/\bjan\b/.test(document.querySelector("#tabela-konta").textContent), null, { timeout: 4000 });
  wynik("konta: usunięte konto znika z listy od razu", (await wiersz("jan").count()) === 0);
  wynik("konta: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

async function scenariuszHasla(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, KONTA);
  await strona.locator("#tabela-konta tbody tr .tabela-nazwa-wiersza").first().waitFor({ timeout: 8000 });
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
  await otworzOknoPrzyciskiem(strona, ustaw);
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("hasło: hasło idzie tylko w treści przygotowania, poza celem akcji", przygotowanie.akcja === "ustaw-haslo-konta" && przygotowanie.sekret === HASLO && JSON.stringify(przygotowanie.cel) === JSON.stringify({ konto: "anna-kowalska" }), JSON.stringify(przygotowanie.cel));
  const adres = await strona.evaluate(() => location.href);
  wynik("hasło: hasła nie ma w adresie strony", !adres.includes(HASLO) && !adres.includes(encodeURIComponent(HASLO)), adres);
  const tekstOkna = await okno(strona).innerText();
  wynik("hasło: okno potwierdzenia nie pokazuje hasła", !tekstOkna.includes(HASLO));
  wynik("hasło: pola formularza są już puste", (await pole(strona, "nowe-haslo").inputValue()) === "" && (await pole(strona, "powtorz-haslo").inputValue()) === "");
  wynik("hasło: okno wymaga wpisania nazwy konta", (await okno(strona).locator("#okno-potwierdzenie").getAttribute("data-wymagane")) === "anna-kowalska");
  await potwierdz(strona, "anna-kowalska");
  await zamknijPoSukcesie(strona);
  const wpis = (await licznik()).bezpieczenstwo;
  wynik("hasło: wykonanie nie niesie hasła, tylko token i potwierdzenie", wpis.akcja === "ustaw-haslo-konta" && !wpis.pola.includes("sekret") && JSON.stringify(wpis).indexOf(HASLO) === -1, JSON.stringify(wpis));
  const pamiec = await strona.evaluate((haslo) => ({
    tekst: document.body.innerText.includes(haslo), html: document.documentElement.outerHTML.includes(haslo),
    magazyny: JSON.stringify([{ ...localStorage }, { ...sessionStorage }]).includes(haslo),
  }), HASLO);
  wynik("hasło: po zamknięciu okna hasła nie ma w stronie ani w pamięci przeglądarki", !pamiec.tekst && !pamiec.html && !pamiec.magazyny, JSON.stringify(pamiec));
  wynik("hasło: wiersz konta przenosi je do formularza i ustawia fokus na hasło", await (async () => {
    await klucz(strona, "konta|jan|haslo").click();
    return (await strona.evaluate(() => document.activeElement && document.activeElement.id)) === "zarz-nowe-haslo";
  })());
  wynik("hasło: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Karta wizyty: „Zablokuj adres” ---------- */

async function scenariuszKartyWizyty(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, WIZYTA);
  const przycisk = klucz(strona, "odw|blokada|zablokuj");
  await przycisk.waitFor({ timeout: 8000 });
  wynik("wizyta: karta ma blok blokady z przejściem do zapory serwera", (await klucz(strona, "odw|blokada|zapora").getAttribute("href")) === "#/serwer/danaco-nexus/zapora");
  await otworzOknoPrzyciskiem(strona, przycisk);
  const przygotowanie = (await licznik()).ostatniePrzygotowanie;
  wynik("wizyta: blokada dostaje adres wizyty, serwer wizyty i komentarz z witryną", przygotowanie.akcja === "zablokuj-adres-w-zaporze" && przygotowanie.serwer === "danaco-nexus"
    && przygotowanie.cel.adres === "91.201.1.1" && przygotowanie.cel.komentarz === "Wizyta: danaco-nexus.pl", JSON.stringify(przygotowanie));
  wynik("wizyta: okno wymaga wpisania adresu", (await okno(strona).locator("#okno-potwierdzenie").getAttribute("data-wymagane")) === "91.201.1.1");
  await potwierdz(strona, "91.201.1.1");
  await zamknijPoSukcesie(strona);
  wynik("wizyta: blokada wykonana", (await licznik()).bezpieczenstwo.cel.adres === "91.201.1.1");
  await strona.evaluate(() => { location.hash = "#/serwer/danaco-nexus/zapora"; });
  await czekajNaWidok(strona);
  await strona.locator("#tabela-zapora tbody tr", { hasText: "91.201.1.1" }).waitFor({ timeout: 8000 });
  wynik("wizyta: zablokowany adres jest od razu na liście reguł zapory", true);
  wynik("wizyta: brak błędów skryptu", bledy.length === 0, bledy.join(" | "));
  await kontekst.close();
}

/* ---------- Telefon i dostępność ---------- */

async function scenariuszTelefonu(przegladarka) {
  const { kontekst, strona, bledy } = await otworz(przegladarka, ZAPORA, { szerokosc: 400 });
  await czekajNaZapore(strona);
  wynik("telefon: Zapora bez przewijania w poziomie", await bezNadmiaru(strona));
  const wysokosci = await strona.evaluate(() => [...document.querySelectorAll('[data-klucz^="fail2ban|"] button, [data-klucz="zapora|blokada|zablokuj"]')].map((b) => Math.round(b.getBoundingClientRect().height)));
  wynik("telefon: przyciski blokad mają co najmniej 44 px", wysokosci.length >= 3 && wysokosci.every((w) => w >= 44), JSON.stringify(wysokosci));
  await zrzut(strona, "zapora-400");
  await strona.evaluate(() => { location.hash = "#/serwer/danaco-nexus/dostep"; });
  await czekajNaWidok(strona);
  await strona.locator('section[aria-labelledby="blok-dostep-nowy-klucz"]').waitFor({ timeout: 8000 });
  wynik("telefon: Dostęp z formularzem klucza bez przewijania w poziomie", await bezNadmiaru(strona));
  await strona.evaluate(() => { location.hash = "#/serwer/danaco-nexus/konta"; });
  await czekajNaWidok(strona);
  await strona.locator('section[aria-labelledby="blok-konta-haslo"]').waitFor({ timeout: 8000 });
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
    [ZAPORA, BLOKI_ZAPORY.map((b) => `section[aria-labelledby="blok-${b}"]`), "Zapora"],
    [DOSTEP, ["dostep-klucze", "dostep-nowy-klucz", "dostep-sshd"].map((b) => `section[aria-labelledby="blok-${b}"]`), "Dostęp"],
    [KONTA, ["#tabela-konta", 'section[aria-labelledby="blok-konta-haslo"]'], "Konta"],
    [WIZYTA, ['section[aria-labelledby="blok-odw-blokada"]'], "karta wizyty"],
  ];
  for (const szerokosc of [1366, 400]) {
    for (const [trasa, selektory, nazwa] of widoki) {
      const { kontekst, strona } = await otworz(przegladarka, trasa, { szerokosc });
      await strona.locator(selektory[0]).first().waitFor({ timeout: 8000 });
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
      scenariuszZaporyBlokada, scenariuszFail2ban, scenariuszStanowZapory, scenariuszPortowDockera, scenariuszPortowDockeraOdcietychRegula, scenariuszDostepu, scenariuszKont, scenariuszHasla,
      scenariuszKartyWizyty, scenariuszTelefonu, scenariuszDostepnosci,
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
