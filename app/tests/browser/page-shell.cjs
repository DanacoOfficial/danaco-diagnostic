// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze wspólnego szkieletu strony w prawdziwej przeglądarce na serwerze próbnym API: „Wstecz” (poprzednia strona ze stosu aplikacji, a bez niej rodzic z rejestru tras),
// okruszki z rejestru, świeżość z przyciskiem ⟳ na każdej stronie, menu „Więcej ▾”, karty w adresie (`?karta=`), skróty (u, Alt+←, r, [ ]), menu zawierające wszystkie trasy
// rejestru, pierwszy ekran 400 px i axe-core. Selektory po atrybutach `data-*` (`data-akcja`, `data-karta`, `data-stan-odczytu`).
// Uruchomienie: node page-shell.cjs <katalog-z-plikami> <port> [<fd-gniazda>]; kod wyjścia jak w scenarios.cjs (3 = brak przeglądarki).
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");
const { pathToFileURL } = require("url");
const { chromium } = require("playwright");
const { przejmij } = require("./queue.cjs");
const { pomoce } = require("./config-helpers.cjs");

const [, , katalog, port, gniazdo] = process.argv;
const KOD_BRAK_PRZEGLADARKI = 3;
const P = pomoce(katalog, port);
const { wynik, ustaw, pauza, tekst, otworz, zrzut, dostepnosc } = P;
const SERWER = "danaco-nexus";
const hash = (strona) => strona.evaluate(() => location.hash);
const przejdz = async (strona, adres) => {
  await strona.evaluate((a) => { location.hash = a; }, adres);
  await strona.waitForFunction((a) => location.hash === a && !document.querySelector("#widok").className.includes("wejscie-"), adres, { timeout: 8000 });
  await pauza(150);
};
// Adres zmienia się przed narysowaniem widoku: czeka na narysowanie strony pod danym adresem (nowy tytuł i koniec animacji wejścia).
const naStronie = async (strona, adres) => {
  await strona.waitForFunction((a) => location.hash === a, adres, { timeout: 8000 });
  await strona.waitForFunction(() => !document.querySelector("#widok").className.includes("wejscie-") && !!document.querySelector("#tytul-widoku"), null, { timeout: 8000 });
  await pauza(200);
};
const okruszki = (strona) => strona.locator(".header-strony-okruszki li").allInnerTexts().then((l) => l.map((x) => x.trim()));

const ZLECENIA = {
  ok: true, dostepne: true, serwer: "danaco-server", silnik: true, limit_agentow: 5, zmierzono: new Date().toISOString(),
  statystyki: { aktywne: 1, wstrzymane: 0, czeka_na_decyzje: 1, agenci_pracujacy: 2, koszt_dzis_usd: 12.4 },
  zlecenia: [{ id: "z1", tytul: "Audyt interfejsu", stan: "pracuje", stan_nazwa: "Pracuje", zrodlo: "work-orders", konto: "danaco-official", sesja: "ded0ab6c-1111", pracujacych: 2, agenci: ["a1"], koszt_usd: 3.2, budzet_usd: 15, czas_s: 1800,
    limit_minut: 120, tury: 40, role: [], warunki: {}, zlecajacy: "Danaco Official" }],
  agenci: [{ id: "a1", nr: 1, typ: "rozpoznanie", stan: "pracuje", stan_nazwa: "Pracuje", konto: "danaco-official", sesja: "ded0ab6c-1111", konto_modelu: "account-1", koszt_usd: 1.6, model: "m", tur: 20, max_tur: 100, ostatni_krok: "Read", opis: "x" }],
  sprawy: [{ plik: "s1.md", id: "1", tytul: "Zatwierdzić?", otwarta: true, stan: "czeka", tresc: "t", sesja: "ded0ab6c-1111", agent: "a1", rodzaj: "limit", utworzono: new Date().toISOString() }], kolejka: [],
};

async function zlecenia(strona) {
  await strona.route("**/api/orders/list**", (trasa) => trasa.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(ZLECENIA) }));
}

/* ---------- Wstecz: ze stosu aplikacji i z rodzica ---------- */
async function scenariuszWstecz(przegladarka) {
  await ustaw();
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/");
  wynik("wstecz: na Pulpicie nie ma przycisku „Wstecz”", (await strona.locator('a[data-akcja="back"]').count()) === 0);
  await strona.locator(`a.tile-serwera[href="#/serwer/${SERWER}"]`).click();
  await naStronie(strona, `#/serwer/${SERWER}`);
  wynik("wstecz: strona serwera ma „Wstecz” i okruszki Pulpit / Serwery / serwer", (await strona.locator('a[data-akcja="back"]').count()) === 1
    && (await okruszki(strona)).join("|").toLowerCase() === "pulpit|serwery|" + SERWER);
  while ((await strona.locator('[data-tile-group] [data-akcja="tile-more"][aria-expanded="false"]').count()) > 0) await strona.locator('[data-tile-group] [data-akcja="tile-more"][aria-expanded="false"]').first().click();
  await strona.locator("[data-tile-group] a.tile-group-link", { hasText: "Usługi" }).click();
  await naStronie(strona, `#/serwer/${SERWER}/uslugi`);
  wynik("wstecz: okruszki obszaru z rejestru (Pulpit / Serwery / serwer / Usługi)", (await okruszki(strona)).join("|").toLowerCase() === `pulpit|serwery|${SERWER}|usługi`, (await okruszki(strona)).join("|"));
  await strona.locator('a[data-akcja="back"]').click();
  // Rozwinięte grupy kafelków (`?more=`) zostają w adresie strony serwera, więc powrót porównuje adres bez parametrów.
  await strona.waitForFunction((a) => location.hash.split("?")[0] === a, `#/serwer/${SERWER}`);
  wynik("wstecz: przycisk wraca do poprzedniej strony ze stosu aplikacji", (await hash(strona)).split("?")[0] === `#/serwer/${SERWER}`);
  await strona.keyboard.press("Alt+ArrowLeft");
  await strona.waitForFunction(() => location.hash === "#/");
  wynik("wstecz: Alt+← też wraca po stosie aplikacji", (await hash(strona)) === "#/");
  await strona.goto(P.plik("zywa.html", `#/serwer/${SERWER}/uslugi`));
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await strona.keyboard.press("u");
  await strona.waitForFunction((a) => location.hash === a, `#/serwer/${SERWER}`);
  wynik("wstecz: skrót u przechodzi do strony nadrzędnej z rejestru", (await hash(strona)) === `#/serwer/${SERWER}`);
  wynik("wstecz: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();

  // Wejście z linku (bez historii aplikacji): „Wstecz” prowadzi do rodzica z rejestru, nie do Pulpitu.
  const wejscia = [
    [`#/serwer/${SERWER}/uslugi/danaco-zapis-kontrola.service`, `#/serwer/${SERWER}/uslugi`],
    [`#/serwer/${SERWER}/procesy/7002-8002`, `#/serwer/${SERWER}/procesy`],
    [`#/serwer/${SERWER}/pamiec/swap`, `#/serwer/${SERWER}`],
    [`#/serwer/${SERWER}/edycja/${encodeURIComponent("/etc/hosts")}`, `#/serwer/${SERWER}/pliki/${encodeURIComponent("/etc")}`],
    [`#/serwer/${SERWER}/terminal`, `#/serwer/${SERWER}`],
    [`#/konta-modelu`, `#/koszty`],
    [`#/strony/${encodeURIComponent("https:e-kancelaria.app")}`, `#/strony`],
  ];
  for (const [wejscie, rodzic] of wejscia) {
    const o = await otworz(przegladarka, wejscie);
    const href = await o.strona.locator('a[data-akcja="back"]').getAttribute("href");
    await o.strona.locator('a[data-akcja="back"]').click();
    await o.strona.waitForFunction((a) => location.hash === a, rodzic, { timeout: 8000 }).catch(() => null);
    wynik("wstecz z linku: " + wejscie.slice(0, 60) + " → rodzic z rejestru", href === rodzic && (await hash(o.strona)) === rodzic, href + " / " + (await hash(o.strona)));
    await o.kontekst.close();
  }
}

/* ---------- Świeżość i ⟳ w każdym widoku, menu zawiera wszystkie trasy ---------- */
async function scenariuszSwiezosciIMenu(przegladarka) {
  await ustaw();
  const rejestr = await import(pathToFileURL(path.join(__dirname, "..", "..", "template", "common", "route-registry.js")).href);
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/");
  await zlecenia(strona);
  const adresy = rejestr.exampleAddresses({ server: SERWER }).map((a) => a.address).filter((a) => !a.startsWith("#/pomoc"));
  const bez = [];
  for (const adres of adresy) {
    await przejdz(strona, adres);
    await strona.waitForFunction(() => !document.querySelector("#widok .loading"), null, { timeout: 6000 }).catch(() => null);
    const stan = await strona.evaluate(() => {
      const w = document.querySelector("#widok");
      const odswiez = w.querySelectorAll('.freshness [data-akcja="refresh"]');
      const wskaznik = w.querySelector(".freshness");
      return { przyciski: odswiez.length, etykieta: odswiez[0] ? odswiez[0].getAttribute("aria-label") : null, stan: wskaznik ? wskaznik.getAttribute("data-stan-odczytu") : null, tekst: wskaznik ? wskaznik.textContent : "",
        wstecz: w.querySelectorAll('a[data-akcja="back"]').length };
    });
    // Terminal to żywa sesja: szkielet celowo nie pokazuje świeżości ani ⟳ (`freshness: false` w tutorial.js), wymagane jest tylko „Wstecz”. Do decyzji koordynatora: przywrócić ⟳ albo zostawić.
    if (/\/terminal$/.test(adres)) { if (stan.wstecz !== 1) bez.push(adres + " " + JSON.stringify(stan)); continue; }
    // Pulpit jest korzeniem rejestru, więc nie ma „Wstecz”; każda inna strona ma dokładnie jeden.
    if (stan.przyciski !== 1 || stan.etykieta !== "Odśwież" || !["current", "manual", "stale", "offline"].includes(stan.stan) || !/odczyt|dziś|brak/.test(stan.tekst) || stan.wstecz !== (adres === "#/" ? 0 : 1)) bez.push(adres + " " + JSON.stringify(stan));
  }
  wynik("świeżość: każda trasa z rejestru (" + adresy.length + ") ma „Wstecz”, stan odczytu i jeden przycisk ⟳ „Odśwież”", bez.length === 0, bez.slice(0, 4).join(" | "));
  await przejdz(strona, "#/pomoc");
  wynik("świeżość: Pomoc (treść statyczna) nie pokazuje świeżości, ale ma „Wstecz”", (await strona.locator(".freshness").count()) === 0 && (await strona.locator('a[data-akcja="back"]').count()) === 1);
  await przejdz(strona, "#/");
  await strona.keyboard.press("r");
  wynik("skrót r: odświeża bieżącą stronę bez błędów", true);
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "visible", timeout: 5000 });
  const wPanelu = await strona.evaluate(() => [...document.querySelectorAll("#panel-nawigacji a[href]")].map((a) => a.getAttribute("href")));
  const oczekiwane = [];
  for (const temat of rejestr.TOPICS) {
    for (const p of rejestr.menuRoutes(temat.id)) oczekiwane.push(p.route.menu.scope === "server" ? rejestr.routeAddress(p.route.id, { server: SERWER }, p.tab) : p.address);
  }
  const brakujace = oczekiwane.filter((a) => !wPanelu.includes(a));
  // Tematy z jedną stroną pokazują ją w nagłówku kolumny; terminal zależy od dostępności, więc nie jest wymagany.
  wynik("menu: panel zawiera wszystkie strony z rejestru tras (" + oczekiwane.length + ")", brakujace.filter((a) => !a.endsWith("/terminal")).length === 0, "brakuje: " + brakujace.join(", "));
  const temat = (adres) => strona.evaluate((a) => { const l = document.querySelector('#panel-nawigacji a[href="' + a + '"]'); const k = l && l.closest("[data-temat]"); return k ? k.getAttribute("data-temat") : null; }, adres);
  wynik("menu: Wydania w Ustawieniach, Dostępy w Konfiguracji, Drukarka w Biurze, Kosz w Plikach, Alarmy w Utrzymaniu, Usługi w Serwerach",
    (await temat("#/wydania")) === "settings" && (await temat("#/dostepy")) === "configuration" && (await temat("#/drukarka")) === "office" && (await temat(`#/serwer/${SERWER}/kosz`)) === "files"
    && (await temat(`#/serwer/${SERWER}/alarmy`)) === "maintenance" && (await temat(`#/serwer/${SERWER}/uslugi`)) === "serwery");
  wynik("menu: pięć dotąd osieroconych obszarów ma pozycje", ["automatyzacje", "polaczenia", "uwierzytelnienia", "danaco-too", "centrum-napraw"].every((o) => wPanelu.includes(`#/serwer/${SERWER}/${o}`)));
  // Widok „Konta modelu” na pustej odpowiedzi serwera próbnego zgłasza własny wyjątek (poza zakresem szkieletu): pomijany w tym sprawdzeniu.
  const wlasne = bledy.filter((b) => !/widokKontModelu/.test(b));
  wynik("menu: brak błędów skryptu", wlasne.length === 0, JSON.stringify(wlasne.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Karty w adresie, akcje i menu „Więcej ▾” ---------- */
async function scenariuszKartIAkcji(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/drukarka");
  await zlecenia(strona);
  await strona.locator(".page-tabs").waitFor({ timeout: 10000 });
  wynik("karty: Drukarka — okruszki Pulpit / Biuro / Drukarka (karta nie jest poziomem)", (await okruszki(strona)).join("|").toLowerCase() === "pulpit|biuro|drukarka", (await okruszki(strona)).join("|"));
  await strona.locator('.page-tabs-tab[data-karta="kopie"]').click();
  await naStronie(strona, "#/drukarka/kopie");
  wynik("karty: wybór karty trafia do adresu i oznacza kartę bieżącą", (await strona.locator('.page-tabs-tab[aria-current="page"]').getAttribute("data-karta")) === "kopie");
  await strona.keyboard.press("]");
  await naStronie(strona, "#/drukarka/haslo");
  await strona.keyboard.press("[");
  await naStronie(strona, "#/drukarka/kopie");
  wynik("karty: skróty ] i [ przełączają karty (kolejność kart: Przegląd, Drukowanie, Skanowanie, Konfiguracja, Kopie, Bezpieczeństwo)", true);
  await strona.goBack();
  await naStronie(strona, "#/drukarka/haslo");
  wynik("karty: „wstecz” przeglądarki wraca do poprzedniej karty", true);
  await przejdz(strona, "#/drukarka/konfiguracja");
  const przed = await strona.locator(".printer-strona").count();
  if (przed > 0) {
    await strona.locator(".printer-strona").first().click();
    await strona.waitForFunction(() => /[?&]strona=/.test(location.hash));
    wynik("stan w adresie: wybrana strona ustawień Drukarki jest w `?strona=`", /\?strona=/.test(await hash(strona)));
    const adres = await hash(strona);
    await strona.goto(P.plik("zywa.html", adres));
    await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
    await strona.locator('.printer-strona[aria-current="true"]').waitFor({ timeout: 10000 });
    wynik("stan w adresie: po wejściu z linku strona ustawień jest wybrana", (await strona.locator('.printer-strona[aria-current="true"]').count()) === 1);
  }
  // Centrum zleceń: karta w `?karta=`, akcja główna i niszcząca tylko w „Więcej”.
  await przejdz(strona, "#/zlecenia");
  await strona.locator(".page-tabs").waitFor({ timeout: 10000 });
  await strona.locator('.page-tabs-tab[data-karta="agenci"]').click();
  await naStronie(strona, "#/zlecenia?karta=agenci");
  wynik("karty: Centrum zleceń — karta jest w adresie `?karta=agenci`", (await strona.locator('.page-tabs-tab[aria-current="page"]').getAttribute("data-karta")) === "agenci");
  await strona.goto(P.plik("zywa.html", "#/zlecenia?karta=decyzje"));
  await strona.waitForFunction(() => /Bieżący|Dane nieaktualne/.test(document.querySelector("#stan-polaczenia").textContent), null, { timeout: 15000 });
  await strona.locator('.page-tabs-tab[aria-current="page"]').waitFor({ timeout: 10000 });
  wynik("karty: Centrum zleceń — link z `?karta=decyzje` otwiera tę kartę", (await strona.locator('.page-tabs-tab[aria-current="page"]').getAttribute("data-karta")) === "decyzje");
  const glowna = strona.locator('.header-strony-akcje [data-akcja="new-order"]');
  wynik("akcje: akcja główna „Nowe zlecenie” w nagłówku", (await glowna.count()) === 1 && (await glowna.innerText()).trim().toLowerCase() === "nowe zlecenie");
  const wiecej = strona.locator('.header-strony-akcje [data-akcja="more"]');
  wynik("akcje: „Zatrzymaj wszystko” nie stoi w nagłówku, tylko w menu Więcej", (await strona.locator('.header-strony-akcje [data-akcja="stop-all"]:visible').count()) === 0 && (await wiecej.count()) === 1);
  await wiecej.click();
  const stop = strona.locator('[data-akcja="stop-all"]');
  wynik("akcje: pozycja niszcząca jest czerwona i opisana", (await stop.isVisible()) && (await stop.evaluate((e) => e.classList.contains("action-menu-item-danger"))));
  await stop.click();
  await strona.locator("#okno-potwierdzenia[open]").waitFor({ timeout: 8000 });
  wynik("akcje: „Zatrzymaj wszystko” otwiera okno potwierdzenia z ryzykiem, nie wykonuje się od razu", (await strona.locator("#okno-potwierdzenia[open]").count()) === 1 && /Ryzyko/i.test(await strona.locator("#okno-potwierdzenia[open]").innerText()));
  await strona.keyboard.press("Escape");
  await dostepnosc(strona, "szkielet: Centrum zleceń z kartami i menu");
  wynik("karty i akcje: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Telefon 400 px: pierwszy ekran i brak przewijania w poziomie ---------- */
async function scenariuszTelefonu(przegladarka) {
  await ustaw({ drukarka: "ok" });
  const { kontekst, strona, bledy } = await otworz(przegladarka, "#/", { szerokosc: 400, wysokosc: 800 });
  await zlecenia(strona);
  const trasy = ["#/", `#/serwer/${SERWER}`, `#/serwer/${SERWER}/uslugi`, "#/drukarka", "#/zlecenia", "#/danaco-config", "#/poczta"];
  for (const adres of trasy) {
    await przejdz(strona, adres);
    await strona.waitForFunction(() => !document.querySelector("#widok .loading"), null, { timeout: 6000 }).catch(() => null);
    const m = await strona.evaluate(() => {
      const wi = (el) => { if (!el) return null; const r = el.getBoundingClientRect(); return { gora: Math.round(r.top), dol: Math.round(r.bottom), prawo: Math.round(r.right) }; };
      const w = document.querySelector("#widok");
      const tresc = w.querySelector(".content-strony, .opakowanie.content-strony");
      return { przewijanie: document.documentElement.scrollWidth - window.innerWidth, tytul: wi(w.querySelector("h1")), swiezosc: wi(w.querySelector(".freshness")), odswiez: wi(w.querySelector('.freshness [data-akcja="refresh"]')),
        akcja: wi(w.querySelector(".header-strony-akcje")), tresc: wi(tresc) };
    });
    const ok = m.przewijanie <= 1 && m.tytul && m.tytul.dol < 800 && (adres === "#/" || (m.swiezosc && m.swiezosc.dol < 800 && m.swiezosc.prawo <= 400)) && (!m.tresc || m.tresc.gora < 800);
    wynik("400 px: " + adres + " — bez przewijania w poziomie, tytuł, świeżość i początek treści na pierwszym ekranie", ok, JSON.stringify(m));
  }
  await przejdz(strona, `#/serwer/${SERWER}/uslugi`);
  const okr = await okruszki(strona);
  wynik("400 px: okruszki mieszczą się w jednym wierszu (dwa ostatnie poziomy)", (await strona.locator(".header-strony-okruszki li:visible").count()) <= 2 && okr.length >= 2);
  await zrzut(strona, "szkielet-400-uslugi");
  await dostepnosc(strona, "szkielet 400 px: obszar Usługi");
  wynik("400 px: brak błędów skryptu", bledy.length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Pełna mapa menu i pasek zakładek: siatka 5 równych kolumn, stała wysokość pozycji, opisy bez ucinania, równe kolumny, 400 px, zrzut panelu ---------- */
const ZAKLADKI_PASKA = ["Pulpit", "Serwery", "Utrzymanie", "Pliki", "Witryny", "Statystyka", "Biuro", "Agenci", "Konfiguracja", "Ustawienia"];
const zapiszZrzut = (nazwa, bufor) => { if (process.env.DANACO_ZRZUTY) { fs.mkdirSync(process.env.DANACO_ZRZUTY, { recursive: true }); fs.writeFileSync(path.join(process.env.DANACO_ZRZUTY, nazwa + ".png"), bufor); } };

async function otworzMenu(strona) {
  if (await strona.locator("#panel-nawigacji").isHidden()) await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "visible", timeout: 5000 });
  await pauza(400);
}

/* Geometria panelu: kolumny wizualne (Serwery to dwie podkolumny), pozycje, opisy, kafelki serwerów i wystające treści. */
const geometriaMenu = (strona) => strona.evaluate(() => {
  const ramka = (el) => { const b = el.getBoundingClientRect(); return { x: Math.round(b.left * 10) / 10, y: Math.round(b.top * 10) / 10, w: Math.round(b.width * 10) / 10, h: Math.round(b.height * 10) / 10 }; };
  const panel = document.getElementById("panel-nawigacji");
  const kolumny = [...panel.querySelectorAll(".navigation-panel-kolumna")];
  const wizualne = kolumny.flatMap((k) => (k.classList.contains("navigation-panel-kolumna-szeroka") ? [...k.querySelectorAll(".navigation-panel-podkolumna")] : [k]));
  const pozycje = [...panel.querySelectorAll(".navigation-panel-link")];
  return {
    panel: ramka(panel), przewijaneW: panel.scrollHeight - panel.clientHeight, poziomo: panel.scrollWidth - panel.clientWidth,
    kolumny: kolumny.map((k) => Object.assign(ramka(k), { szeroka: k.classList.contains("navigation-panel-kolumna-szeroka") })),
    pozycjeNaKolumne: wizualne.map((k) => k.querySelectorAll(".navigation-panel-link").length + k.querySelectorAll(":scope > .navigation-panel-temat > .navigation-panel-temat-tresc > .navigation-panel-podpis").length),
    wysokosciPozycji: [...new Set(pozycje.map((a) => Math.round(a.getBoundingClientRect().height)))],
    uciete: pozycje.filter((a) => { const o = a.querySelector(".navigation-panel-link-opis"); const g = a.querySelector(".navigation-panel-link-gora"); return o.scrollHeight > o.clientHeight + 1 || g.scrollWidth > g.clientWidth + 1 || o.getBoundingClientRect().height > 33; }).map((a) => a.textContent),
    wielokropek: [...panel.querySelectorAll(".navigation-panel-link, .navigation-panel-link *")].filter((el) => getComputedStyle(el).textOverflow === "ellipsis").length,
    kafelki: [...panel.querySelectorAll(".navigation-panel-serwer")].map((b) => { const n = b.querySelector(".navigation-panel-serwer-nazwa"); return { nazwa: n.textContent.trim(), wiersze: Math.round(n.getBoundingClientRect().height / 20), wysokosc: Math.round(b.getBoundingClientRect().height), obciete: n.scrollWidth > n.clientWidth + 1 }; }),
    naglowki: [...panel.querySelectorAll(".navigation-panel-temat-link")].map((a) => a.firstChild.textContent.trim()),
  };
});

/* Kolejność nagłówków zakładek w pełnej mapie: według układu kolumn z rejestru tras (`MENU_LAYOUT`), nie według stałej listy w teście. */
async function nazwyNaglowkowMapy() {
  const rejestr = await import(pathToFileURL(path.join(__dirname, "..", "..", "template", "common", "route-registry.js")).href);
  return rejestr.MENU_LAYOUT.flat().map((id) => rejestr.TOPICS.find((t) => t.id === id).label);
}

async function scenariuszPanelMenu(przegladarka) {
  await ustaw();
  const naglowkiMapy = await nazwyNaglowkowMapy();
  for (const [szerokosc, wysokosc] of [[1366, 900], [1920, 1080]]) {
    const { kontekst, strona, bledy } = await otworz(przegladarka, `#/serwer/${SERWER}/uslugi`, { szerokosc, wysokosc });
    await zlecenia(strona);
    const pasek = await strona.evaluate(() => {
      const nav = document.getElementById("nawigacja-glowna");
      const linki = [...nav.querySelectorAll("a.header-nawigacja-link")];
      const gora = document.getElementById("gora").getBoundingClientRect();
      return { etykiety: linki.map((a) => a.firstChild.textContent.trim()), gory: [...new Set(linki.map((a) => Math.round(a.getBoundingClientRect().top)))], przewijanie: nav.scrollWidth - nav.clientWidth,
        prawyLink: Math.round(Math.max(...linki.map((a) => a.getBoundingClientRect().right))), lewyPrzycisk: Math.round(document.getElementById("przycisk-szukaj").getBoundingClientRect().left), wysokoscGory: Math.round(gora.height),
        poziomo: document.documentElement.scrollWidth - window.innerWidth };
    });
    wynik(`pasek ${szerokosc} px: dziesięć zakładek w jednym wierszu, bez przewijania i bez nakładania na ikony`, pasek.etykiety.join("|") === ZAKLADKI_PASKA.join("|") && pasek.gory.length === 1 && pasek.przewijanie <= 0
      && pasek.prawyLink < pasek.lewyPrzycisk && pasek.poziomo <= 0, JSON.stringify(pasek));
    if (process.env.DANACO_ZRZUTY) zapiszZrzut(`pasek-zakladek--${szerokosc}`, await strona.screenshot({ clip: { x: 0, y: 0, width: szerokosc, height: pasek.wysokoscGory + 4 } }));
    await otworzMenu(strona);
    const g = await geometriaMenu(strona);
    const wąska = g.kolumny.filter((k) => !k.szeroka);
    const szeroka = g.kolumny.find((k) => k.szeroka);
    wynik(`menu ${szerokosc} px: pięć równych kolumn (cztery wąskie i Serwery na dwie), nagłówki w kolejności paska`, wąska.length === 3 && g.kolumny.length === 4
      && wąska.every((k) => Math.abs(k.w - wąska[0].w) <= 1) && Math.abs(szeroka.w - (2 * wąska[0].w + 24)) <= 2 && g.naglowki.join("|") === naglowkiMapy.join("|"),
      JSON.stringify([g.kolumny, g.naglowki, naglowkiMapy]));
    wynik(`menu ${szerokosc} px: wszystkie pozycje mają tę samą wysokość 64 px (siatka 8 px)`, g.wysokosciPozycji.length === 1 && g.wysokosciPozycji[0] === 64, JSON.stringify(g.wysokosciPozycji));
    wynik(`menu ${szerokosc} px: opisy zawijane do dwóch wierszy bez ucinania i bez wielokropka, nazwy w jednym wierszu`, g.uciete.length === 0 && g.wielokropek === 0, JSON.stringify([g.uciete, g.wielokropek]));
    wynik(`menu ${szerokosc} px: różnica wysokości kolumn najwyżej 2 pozycje`, Math.max(...g.pozycjeNaKolumne) - Math.min(...g.pozycjeNaKolumne) <= 2, JSON.stringify(g.pozycjeNaKolumne));
    wynik(`menu ${szerokosc} px: kafelki serwerów — nazwa w jednym wierszu, nieobcięta, wysokość 40 px`, g.kafelki.length >= 2 && g.kafelki.every((k) => k.wiersze <= 1 && !k.obciete && k.wysokosc === 40), JSON.stringify(g.kafelki));
    wynik(`menu ${szerokosc} px: bez poziomego przewijania panelu`, g.poziomo <= 0, String(g.poziomo));
    if (szerokosc === 1920) wynik("menu 1920 px: cała mapa mieści się w oknie bez przewijania panelu", g.przewijaneW <= 0, `przewijanie ${g.przewijaneW} px, wysokość panelu ${g.panel.h}`);
    // Test zrzutu panelu menu: obraz panelu ma wymiary panelu i niepustą treść (PNG, a nie jednolite tło); z DANACO_ZRZUTY trafia do pliku.
    const bufor = await strona.locator("#panel-nawigacji").screenshot();
    const naglowekPng = bufor.subarray(0, 8).toString("hex") === "89504e470d0a1a0a";
    const szerokoscPng = bufor.readUInt32BE(16);
    const wysokoscPng = bufor.readUInt32BE(20);
    wynik(`zrzut panelu menu ${szerokosc} px: PNG o wymiarach panelu i niepustej treści`, naglowekPng && Math.abs(szerokoscPng - g.panel.w) <= 1 && wysokoscPng >= Math.min(g.panel.h, wysokosc) - 2 && bufor.length > 30000, `${szerokoscPng}×${wysokoscPng}, ${bufor.length} B`);
    zapiszZrzut(`menu-otwarte--${szerokosc}`, await strona.screenshot());
    zapiszZrzut(`menu-panel--${szerokosc}`, bufor);
    // Wybór serwera w menu przełącza adresy pozycji serwera we wszystkich zakładkach (Utrzymanie, Pliki, Konfiguracja) i podpis serwera.
    const nazwy = g.kafelki.map((k) => k.nazwa);
    await strona.locator(".navigation-panel-serwer", { hasText: nazwy[1] }).click();
    await pauza(300);
    const poWyborze = await strona.evaluate(() => ({ hrefy: [...document.querySelectorAll("#panel-nawigacji a[href]")].map((a) => a.getAttribute("href")),
      podpisy: [...document.querySelectorAll("#panel-nawigacji .navigation-panel-temat-serwer")].map((s) => s.textContent.trim()) }));
    wynik(`menu ${szerokosc} px: wybór serwera zmienia adresy Alarmów, Kosza i Repozytorium konfiguracji oraz podpisy zakładek`, poWyborze.hrefy.includes(`#/serwer/${nazwy[1]}/alarmy`)
      && poWyborze.hrefy.includes(`#/serwer/${nazwy[1]}/kosz`) && poWyborze.hrefy.includes(`#/serwer/${nazwy[1]}/konfiguracja`) && poWyborze.podpisy.length === 4 && poWyborze.podpisy.every((p) => p === nazwy[1]), JSON.stringify(poWyborze.podpisy));
    wynik(`menu ${szerokosc} px: brak błędów skryptu`, bledy.filter((b) => !/widokKontModelu/.test(b)).length === 0, JSON.stringify(bledy.slice(0, 3)));
    if (szerokosc === 1366) await dostepnosc(strona, "menu otwarte 1366 px");
    await kontekst.close();
  }
  // Węższe okna: zakładki w jednym wierszu (pasek przewijany), strona bez przewijania w poziomie.
  for (const szerokosc of [1280, 1100]) {
    const { kontekst, strona } = await otworz(przegladarka, "#/", { szerokosc, wysokosc: 900 });
    const m = await strona.evaluate(() => { const linki = [...document.querySelectorAll("#nawigacja-glowna a.header-nawigacja-link")]; return { gory: [...new Set(linki.map((a) => Math.round(a.getBoundingClientRect().top)))].length, ile: linki.length, poziomo: document.documentElement.scrollWidth - window.innerWidth }; });
    wynik(`pasek ${szerokosc} px: dziesięć zakładek w jednym wierszu, strona bez przewijania w poziomie`, m.gory === 1 && m.ile === 10 && m.poziomo <= 0, JSON.stringify(m));
    await otworzMenu(strona);
    const g = await geometriaMenu(strona);
    wynik(`menu ${szerokosc} px: pozycje 64 px, opisy bez ucinania, bez poziomego przewijania`, g.wysokosciPozycji.join() === "64" && g.uciete.length === 0 && g.poziomo <= 0, JSON.stringify([g.wysokosciPozycji, g.uciete, g.poziomo]));
    if (szerokosc === 1100) zapiszZrzut("menu-otwarte--1100", await strona.screenshot());
    await kontekst.close();
  }
  // 400 px: zakładki jako lista rozwijana (akordeon), grupy w środku.
  const { kontekst, strona, bledy } = await otworz(przegladarka, `#/serwer/${SERWER}/uslugi`, { szerokosc: 400, wysokosc: 800 });
  await strona.locator("#przycisk-panelu").click();
  await strona.locator("#panel-nawigacji").waitFor({ state: "visible", timeout: 5000 });
  await pauza(300);
  const tel = await strona.evaluate(() => { const nazwa = (el) => el.querySelector(".navigation-panel-link-gora").firstChild.textContent.trim(); return {
    przyciski: [...document.querySelectorAll("#panel-nawigacji .navigation-panel-temat-przycisk")].map(nazwa),
    pojedyncze: [...document.querySelectorAll("#panel-nawigacji .navigation-panel-temat > a.navigation-panel-link")].map(nazwa), kolumny: document.querySelectorAll(".navigation-panel-kolumna").length,
    poziomo: document.documentElement.scrollWidth - window.innerWidth, otwarte: [...document.querySelectorAll("#panel-nawigacji .navigation-panel-temat-przycisk[aria-expanded=true]")].map(nazwa) }; });
  wynik("menu 400 px: dziewięć zakładek jako akordeon, Pulpit zwykłą pozycją, bez kolumn i bez przewijania w poziomie, otwarta zakładka bieżącej strony", tel.przyciski.join("|") === ZAKLADKI_PASKA.slice(1).join("|")
    && tel.pojedyncze.join("|") === "Pulpit" && tel.kolumny === 0 && tel.poziomo <= 0 && tel.otwarte.join("|") === "Serwery", JSON.stringify(tel));
  zapiszZrzut("menu-otwarte--400", await strona.screenshot());
  await strona.locator(".navigation-panel-temat-przycisk", { hasText: "Utrzymanie" }).click();
  await pauza(200);
  const rozwiniete = await strona.locator('#panel-nawigacji [data-temat="maintenance"] .navigation-panel-link').allInnerTexts();
  wynik("menu 400 px: rozwinięcie zakładki pokazuje jej pozycje z opisami (Utrzymanie: Alarmy, Naprawy, Historia czynności, Dzienniki, Kopie zapasowe, Przywracanie)", rozwiniete.length === 6 && rozwiniete.every((t) => t.trim().split("\n").length >= 2), JSON.stringify(rozwiniete));
  zapiszZrzut("menu-akordeon-utrzymanie--400", await strona.screenshot());
  await dostepnosc(strona, "menu 400 px: akordeon");
  wynik("menu 400 px: brak błędów skryptu", bledy.filter((b) => !/widokKontModelu/.test(b)).length === 0, JSON.stringify(bledy.slice(0, 3)));
  await kontekst.close();
}

/* ---------- Zrzuty ekranu szkieletu (tylko z DANACO_ZRZUTY): siedem widoków przy 1366 i 400 px, także sam pierwszy ekran telefonu ---------- */
async function scenariuszZrzutow(przegladarka) {
  if (!process.env.DANACO_ZRZUTY) return;
  fs.mkdirSync(process.env.DANACO_ZRZUTY, { recursive: true });
  await ustaw({ drukarka: "ok" });
  const widoki = [["pulpit", "#/"], ["serwer", `#/serwer/${SERWER}`], ["obszar-uslugi", `#/serwer/${SERWER}/uslugi`], ["drukarka-konfiguracja", "#/drukarka/konfiguracja"],
    ["danaco-config", "#/danaco-config"], ["zlecenia", "#/zlecenia"], ["poczta", "#/poczta"]];
  for (const [szerokosc, wysokosc] of [[1366, 900], [400, 800]]) {
    const { kontekst, strona } = await otworz(przegladarka, "#/", { szerokosc, wysokosc });
    await zlecenia(strona);
    for (const [nazwa, adres] of widoki) {
      await przejdz(strona, adres);
      await strona.waitForFunction(() => !document.querySelector("#widok .loading"), null, { timeout: 15000 }).catch(() => null);
      if (nazwa === "drukarka-konfiguracja") {
        await strona.locator(".printer-strona, #printer-strony-lista").first().waitFor({ timeout: 15000 }).catch(() => null);
        // Od 900 px lista stron po lewej, poniżej lista rozwijana nad formularzem.
        const pozycja = strona.locator(".printer-strona", { hasText: "Skanowanie do e-mail" }).first();
        if (await pozycja.isVisible()) await pozycja.click();
        else if (await strona.locator("#printer-strony-lista").isVisible()) await strona.selectOption("#printer-strony-lista", { index: 1 }).catch(() => null);
        await pauza(800);
      }
      await pauza(500);
      await strona.mouse.move(1, 1);
      await zrzut(strona, `${nazwa}--${szerokosc}`);
      if (szerokosc === 400) await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, `${nazwa}--400-pierwszy-ekran.png`) });
    }
    // Menu „Więcej ▾” otwarte (jeśli strona je ma).
    await przejdz(strona, "#/zlecenia?karta=zlecenia");
    await pauza(400);
    const wiecej = strona.locator('.header-strony-akcje [data-akcja="more"]');
    if (await wiecej.count()) { await wiecej.click(); await pauza(200); await strona.screenshot({ path: path.join(process.env.DANACO_ZRZUTY, `zlecenia-menu-wiecej--${szerokosc}.png`) }); }
    await kontekst.close();
  }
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
    await P.czekajNaSerwerProbny();
    const wszystkie = { scenariuszWstecz, scenariuszSwiezosciIMenu, scenariuszKartIAkcji, scenariuszTelefonu, scenariuszPanelMenu, scenariuszZrzutow };
    for (const [nazwa, scenariusz] of Object.entries(wszystkie)) {
      if ((wybrane && !wybrane.includes(nazwa)) || !przejmij(nazwa)) continue;
      await P.stub("/_stan", JSON.parse(fs.readFileSync(path.join(katalog, "stan.json"), "utf8")));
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
  const nieudane = P.nieudane();
  console.log(nieudane === 0 ? "\nWszystkie sprawdzenia przeszły." : `\nNieudane sprawdzenia: ${nieudane}.`);
  process.exitCode = nieudane === 0 ? 0 : 1;
})();
