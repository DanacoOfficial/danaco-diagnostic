// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Weryfikator z tokenem tylko do odczytu w prawdziwej przeglądarce (Chromium, Playwright): strona z danymi po wejściu z tokenem, odmowa zmian
// i tras spoza listy odczytów, brak sekretów w odpowiedziach, ślad użycia w Historii czynności oraz utrata dostępu po odwołaniu tokenu.
// Uruchamia go `../test_verifier_token_browser.py` (usługa próbna z prawdziwym kodem tras, token wydany poleceniem `verifier-token issue`).
// Użycie: node verifier-token.cjs <adres usługi> <plik z tokenem> <nazwy serwerów po przecinku> <faza: dane|odwolany> [<katalog na zrzuty>]
// Zmienna DANACO_TEST_SEKRET: tekst, którego nie może być w odpowiedziach dla tokenu (usługa próbna trzyma go w stanie).
// Token jest czytany z pliku i wstawiany do sessionStorage strony; nie jest wypisywany.
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const [, , ADRES, PLIK_TOKENU, SERWERY, FAZA, ZRZUTY] = process.argv;
const SEKRET = process.env.DANACO_TEST_SEKRET || "";
const NAZWY_SERWEROW = (SERWERY || "").split(",").filter(Boolean);
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}

async function zapytanie(strona, metoda, sciezka, tresc, token) {
  return strona.evaluate(async ([m, s, t, k]) => {
    const glowki = { Authorization: "Bearer " + k };
    if (t !== null) glowki["Content-Type"] = "application/json";
    const r = await fetch(s, { method: m, headers: glowki, body: t === null ? undefined : JSON.stringify(t) });
    const surowe = await r.text();
    let dane = null;
    try { dane = JSON.parse(surowe); } catch (_) { /* odpowiedź bez JSON */ }
    return { status: r.status, dane, surowe };
  }, [metoda, sciezka, tresc === undefined ? null : tresc, token]);
}

async function nowaStrona(przegladarka, token) {
  const kontekst = await przegladarka.newContext({ viewport: { width: 1366, height: 900 }, locale: "pl-PL", timezoneId: "Europe/Warsaw" });
  if (token) await kontekst.addInitScript((k) => { sessionStorage.setItem("danaco-diagnostic-sesja", k); }, token);
  const strona = await kontekst.newPage();
  const bledy = [];
  const odpowiedzi = [];
  strona.on("pageerror", (b) => bledy.push(b.message));
  strona.on("response", async (o) => {
    const adres = new URL(o.url());
    if (adres.pathname.startsWith("/api/")) odpowiedzi.push({ metoda: o.request().method(), sciezka: adres.pathname, status: o.status() });
  });
  return { kontekst, strona, bledy, odpowiedzi };
}

const ekranLogowania = (strona) => strona.evaluate(() => document.body.classList.contains("login-niezalogowany"));

(async () => {
  const token = fs.readFileSync(PLIK_TOKENU, "utf8").trim();
  const przegladarka = await chromium.launch();
  try {
    if (FAZA === "dane") {
      // 1. Bez tokenu strona pokazuje tylko ekran logowania.
      const bez = await nowaStrona(przegladarka, null);
      await bez.strona.goto(ADRES + "/");
      await bez.strona.waitForFunction(() => document.body.classList.contains("login-niezalogowany"), null, { timeout: 60000 });
      wynik("bez tokenu: ekran logowania", await ekranLogowania(bez.strona));
      await bez.kontekst.close();

      // 2. Z tokenem: strona z danymi (stan obu serwerów), bez ekranu logowania i bez błędów skryptu.
      const z = await nowaStrona(przegladarka, token);
      await z.strona.goto(ADRES + "/");
      await z.strona.waitForFunction(() => /Bieżący/.test(document.querySelector("#stan-polaczenia")?.textContent || ""), null, { timeout: 90000 });
      await z.strona.waitForTimeout(1500);
      wynik("z tokenem: brak ekranu logowania", !(await ekranLogowania(z.strona)));
      const tekst = (await z.strona.locator("body").innerText()).replace(/\s+/g, " ");
      for (const nazwa of NAZWY_SERWEROW) wynik(`z tokenem: na stronie jest serwer ${nazwa}`, tekst.includes(nazwa));
      wynik("z tokenem: strona nie zawiera sekretu z testu", !SEKRET || !tekst.includes(SEKRET));
      wynik("z tokenem: bez błędów skryptu strony", z.bledy.length === 0, z.bledy.slice(0, 2).join(" | "));
      const niepowodzenia = z.odpowiedzi.filter((o) => o.status >= 400);
      wynik("z tokenem: żądania strony bez odmów 401/403", !niepowodzenia.some((o) => o.status === 401 || o.status === 403), JSON.stringify(niepowodzenia.slice(0, 6)));
      wynik("z tokenem: strona pobrała stan (GET /api/stan 200)", z.odpowiedzi.some((o) => o.metoda === "GET" && o.sciezka === "/api/stan" && o.status === 200));
      wynik("z tokenem: strona nie wysłała żądania zmieniającego stan", !z.odpowiedzi.some((o) => !["GET", "HEAD"].includes(o.metoda)), JSON.stringify(z.odpowiedzi.filter((o) => !["GET", "HEAD"].includes(o.metoda)).slice(0, 4)));
      if (ZRZUTY) await z.strona.screenshot({ path: path.join(ZRZUTY, "weryfikator-pulpit.png"), fullPage: true });

      // 3. Zmiany i trasy spoza listy odczytów: 403 z kodem.
      const odmowy = [
        ["POST", "/api/akcje/wykonaj", {}, "verifier-read-only"], ["POST", "/api/akcje/przygotuj", { akcja: "restart-uslugi" }, "verifier-read-only"],
        ["POST", "/api/sesja/zaloguj", { haslo: "x" }, "verifier-read-only"], ["POST", "/api/sesja/aktywnosc", {}, "verifier-read-only"],
        ["POST", "/api/kosz/usun", { serwer: NAZWY_SERWEROW[0], wpisy: [] }, "verifier-read-only"], ["POST", "/api/pliki/zapisz", {}, "verifier-read-only"],
        ["POST", "/api/pliki/tekst", { serwer: NAZWY_SERWEROW[0], sciezka: "/etc/hostname" }, "verifier-read-only"],
        ["PUT", "/api/stan", {}, "verifier-read-only"], ["PATCH", "/api/stan", {}, "verifier-read-only"], ["DELETE", "/api/stan", undefined, "verifier-read-only"],
        ["GET", "/api/pliki/plik?serwer=x&sciezka=%2Fetc%2Fhostname", undefined, "verifier-route-denied"], ["GET", "/api/asystent/rozmowy", undefined, "verifier-route-denied"],
        ["GET", "/api/cloud/obiekt/plik?t=x", undefined, "verifier-route-denied"],
      ];
      for (const [metoda, sciezka, tresc, kod] of odmowy) {
        const o = await zapytanie(z.strona, metoda, sciezka, tresc, token);
        wynik(`${metoda} ${sciezka.split("?")[0]} → 403 ${kod}`, o.status === 403 && o.dane && o.dane.kod === kod, `status ${o.status}, kod ${o.dane && o.dane.kod}`);
      }

      // 4. Odczyty: GET i POST z listy odczytów działają, a odpowiedzi nie mają sekretu.
      const stan = await zapytanie(z.strona, "GET", "/api/stan", undefined, token);
      wynik("GET /api/stan: 200 i dane serwerów", stan.status === 200 && stan.dane && Object.keys(stan.dane.serwery || {}).length === NAZWY_SERWEROW.length);
      wynik("GET /api/stan: odpowiedź bez sekretu z testu", !SEKRET || !stan.surowe.includes(SEKRET));
      wynik("GET /api/stan: pole sekretne zamaskowane", /•••/.test(stan.surowe));
      const kosz = await zapytanie(z.strona, "POST", "/api/kosz/lista", { serwer: NAZWY_SERWEROW[0] }, token);
      wynik("POST /api/kosz/lista (czysty odczyt z listy): 200", kosz.status === 200 && kosz.dane && kosz.dane.ok === true, `status ${kosz.status}`);
      const profil = await zapytanie(z.strona, "GET", "/api/profil", undefined, token);
      wynik("GET /api/profil: adres e-mail zamaskowany", profil.status === 200 && profil.dane && !String(profil.dane.email).includes("wlasciciel@example.pl") && !!profil.dane.email, `email ${profil.dane && profil.dane.email}`);
      const head = await z.strona.evaluate(async (k) => { const r = await fetch("/api/stan", { method: "HEAD", headers: { Authorization: "Bearer " + k } }); return { status: r.status, dlugosc: (await r.text()).length }; }, token);
      wynik("HEAD /api/stan: 200 bez treści", head.status === 200 && head.dlugosc === 0, JSON.stringify(head));

      // 5. Ślad użycia w Historii czynności (dziennik akcji): API i widok.
      const czynnosci = await zapytanie(z.strona, "GET", "/api/activity-log?rodzaj=login&na_stronie=100", undefined, token);
      const wpisy = (czynnosci.dane && czynnosci.dane.wpisy) || [];
      const uzycia = wpisy.filter((w) => w.action === "token-weryfikatora");
      wynik("Historia czynności: użycia tokenu w dzienniku", czynnosci.status === 200 && uzycia.length >= 10, `wpisów tokenu ${uzycia.length}`);
      wynik("Historia czynności: jest odmowa metody zapisu", uzycia.some((w) => w.result === "denied" && String(w.details && w.details.komunikat).includes("HTTP 403")));
      wynik("Historia czynności: w odpowiedzi nie ma tokenu", !czynnosci.surowe.includes(token));
      await z.strona.evaluate(() => { location.hash = "#/historia-czynnosci?rodzaj=login"; });
      let widokHistorii = true;
      await z.strona.waitForFunction(() => /Token weryfikatora/.test(document.querySelector("#widok")?.textContent || ""), null, { timeout: 60000 }).catch(() => { widokHistorii = false; });
      wynik("Historia czynności (strona): wiersze „Token weryfikatora”", widokHistorii,
        widokHistorii ? "" : (await z.strona.locator("#widok").innerText()).replace(/\s+/g, " ").slice(0, 200));
      if (ZRZUTY) await z.strona.screenshot({ path: path.join(ZRZUTY, "weryfikator-historia-czynnosci.png"), fullPage: true });
      await z.kontekst.close();
    } else if (FAZA === "odwolany") {
      // Po odwołaniu tokenu: ekran logowania i 401 z API.
      const o = await nowaStrona(przegladarka, token);
      await o.strona.goto(ADRES + "/");
      let ekran = true;
      await o.strona.waitForFunction(() => document.body.classList.contains("login-niezalogowany"), null, { timeout: 30000 }).catch(() => { ekran = false; });
      const opis = ekran ? "" : JSON.stringify({ klasy: await o.strona.evaluate(() => document.body.className), polaczenie: await o.strona.evaluate(() => (document.querySelector("#stan-polaczenia")?.textContent || "").trim()),
        odpowiedzi: o.odpowiedzi.slice(0, 8), bledy: o.bledy.slice(0, 2) });
      wynik("po odwołaniu: ekran logowania", ekran, opis);
      const stan = await zapytanie(o.strona, "GET", "/api/stan", undefined, token);
      wynik("po odwołaniu: GET /api/stan → 401 sesja-wygasla", stan.status === 401 && stan.dane && stan.dane.kod === "sesja-wygasla", `status ${stan.status}`);
      await o.kontekst.close();
    } else {
      wynik("faza testu", false, "nieznana faza " + FAZA);
    }
  } finally {
    await przegladarka.close();
  }
  console.log(nieudane ? `Niepowodzenia: ${nieudane}` : "Wszystkie sprawdzenia przeszły.");
  process.exit(nieudane ? 1 : 0);
})().catch((blad) => { console.error("BŁĄD SCENARIUSZA: " + (blad && blad.stack || blad)); process.exit(2); });
