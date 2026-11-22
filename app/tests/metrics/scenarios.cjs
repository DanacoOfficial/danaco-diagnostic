// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Scenariusze skryptu pomiaru czasu na stronie (app/metrics/o.js) w Chromium z Playwright. Lokalny serwer podaje stronę próbną
// i skrypt oraz zapisuje wywołania /_o, a Chromium kieruje nazwy witryn na 127.0.0.1 (prawdziwe żądania, także przy opuszczaniu strony,
// których przechwytywanie tras Playwright nie widzi).
// Uruchomienie: node scenarios.cjs <ścieżka-do-o.js>. Kod wyjścia: 0 w porządku, 1 nieudane sprawdzenia, 3 brak przeglądarki.
const fs = require("fs");
const http = require("http");
const { chromium } = require("playwright");

const [, , sciezkaSkryptu] = process.argv;
const SKRYPT = fs.readFileSync(sciezkaSkryptu, "utf8");
const KOD_BRAK_PRZEGLADARKI = 3;
const HOST = "www.danaco-group.pl";
const HOSTY = [HOST, "danaco-lex.pl", "www.danaco-lex.pl", "e-kancelaria.app", "www.e-kancelaria.app", "danaco-nexus.pl", "nexus.danaco-nexus.pl",
  "app.danaco-nexus.pl", "test.danaco-nexus.pl", "przyklad.example.org"];
const WYSOKOSC_STRONY = 3000;
const IGNOROWANE_BLEDY = /Failed to load resource|ERR_FAILED|ERR_ABORTED/;
const STRONA = `<!doctype html><html lang="pl"><head><meta charset="utf-8"><title>Strona próbna</title>
<style>html,body{margin:0}#wysoka{height:${WYSOKOSC_STRONY}px}</style></head>
<body><div id="wysoka">Strona próbna</div><script src="/_o.js" defer></script></body></html>`;
let nieudane = 0;

function wynik(nazwa, ok, szczegoly) {
  console.log((ok ? "OK    " : "BŁĄD ") + nazwa + (szczegoly ? " — " + szczegoly : ""));
  if (!ok) nieudane += 1;
}
const pauza = (ms) => new Promise((rozwiaz) => setTimeout(rozwiaz, ms));
const parametry = (zapis) => Object.fromEntries(new URL(zapis.url).searchParams.entries());

// Kontekst z mockiem witryny: zapis.wywolania zbiera każde żądanie /_o, a odpowiedz nadaje kod odpowiedzi zbierania.
async function otworz(przegladarka, opcje = {}) {
  const kontekst = await przegladarka.newContext({ viewport: { width: 800, height: 600 }, locale: "pl-PL" });
  const zapis = { wywolania: [], odpowiedz: 204 };
  const serwer = http.createServer((zadanie, odpowiedz) => {
    const sciezka = new URL(zadanie.url, "http://x").pathname;
    if (sciezka === "/_o.js") {
      odpowiedz.writeHead(200, { "Content-Type": "text/javascript; charset=utf-8" });
      return odpowiedz.end(SKRYPT);
    }
    if (sciezka === "/_o") {
      zapis.wywolania.push({ metoda: zadanie.method, url: "http://x" + zadanie.url });
      if (zapis.odpowiedz === "przerwij") return zadanie.socket.destroy();
      odpowiedz.writeHead(zapis.odpowiedz);
      return odpowiedz.end();
    }
    odpowiedz.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    return odpowiedz.end(STRONA);
  });
  await new Promise((gotowe) => serwer.listen(0, "127.0.0.1", gotowe));
  zapis.port = serwer.address().port;
  const zamknijKontekst = kontekst.close.bind(kontekst);
  kontekst.close = async () => { await zamknijKontekst(); serwer.closeAllConnections(); serwer.close(); };
  await kontekst.addInitScript(() => {
    // Widoczność karty sterowana z testu: headless nie ukrywa kart, więc podmieniamy odczyt i wysyłamy to samo zdarzenie.
    let stan = "visible";
    Object.defineProperty(document, "visibilityState", { configurable: true, get: () => stan });
    window.__ustawWidocznosc = (nowy) => { stan = nowy; document.dispatchEvent(new Event("visibilitychange")); };
  });
  if (opcje.poczatek) await kontekst.addInitScript(opcje.poczatek);
  const strona = await kontekst.newPage();
  const bledy = [];
  strona.on("console", (m) => { if (m.type() === "error" && !IGNOROWANE_BLEDY.test(m.text())) bledy.push(m.text()); });
  strona.on("pageerror", (blad) => bledy.push("wyjątek: " + blad.message));
  return { kontekst, strona, zapis, bledy };
}
const adres = (zapis, sciezka, host = HOST) => `http://${host}:${zapis.port}${sciezka}`;
const ukryj = (strona) => strona.evaluate(() => window.__ustawWidocznosc("hidden"));
const pokaz = (strona) => strona.evaluate(() => window.__ustawWidocznosc("visible"));

async function scenariuszCzasuIPrzewiniecia(przegladarka) {
  const { kontekst, strona, zapis, bledy } = await otworz(przegladarka);
  await strona.goto(adres(zapis, "/oferta?token=tajny&utm_source=newsletter&strona=2"), { referer: "https://www.google.com/szukaj?q=prywatne" });
  await pauza(300);
  const wejscie = zapis.wywolania.map(parametry);
  wynik("wejście: jedno żądanie e=w", wejscie.length === 1 && wejscie[0].e === "w" && wejscie[0].v === "1", JSON.stringify(wejscie));
  const w = wejscie[0] || {};
  wynik("wejście: identyfikator odsłony 10 znaków, tylko małe litery i cyfry", /^[a-z0-9]{10}$/.test(w.i || ""), w.i);
  wynik("wejście: ścieżka bez wartości parametrów poza utm_*", w.s === "/oferta?token=&utm_source=newsletter&strona=", w.s);
  wynik("wejście: poprzednik tylko host i ścieżka", w.r === "www.google.com/szukaj", w.r);
  wynik("wejście: czas 0, okno 800x600, przewinięcie z pierwszego ekranu", w.c === "0" && w.w === "800" && w.h === "600" && w.p === "20", JSON.stringify(w));
  wynik("wejście: wysyłka sendBeacon (POST bez treści)", zapis.wywolania[0].metoda === "POST");

  await pauza(700);
  await strona.evaluate(() => window.scrollTo(0, 1200));
  await pauza(500);
  await ukryj(strona);
  await pauza(300);
  const poUkryciu = zapis.wywolania.map(parametry);
  const k1 = poUkryciu[1] || {};
  wynik("ukrycie karty: e=k z tym samym identyfikatorem", poUkryciu.length === 2 && k1.e === "k" && k1.i === w.i, JSON.stringify(k1));
  const c1 = Number(k1.c);
  wynik("ukrycie karty: czas widoczności ok. 1,5 s", c1 >= 1300 && c1 <= 2600, k1.c);
  wynik("ukrycie karty: przewinięcie ok. 60% (1200 + 600 z 3000)", Number(k1.p) >= 58 && Number(k1.p) <= 62, k1.p);

  await pauza(1500);
  await pokaz(strona);
  await pauza(500);
  await ukryj(strona);
  await pauza(300);
  const k2 = parametry(zapis.wywolania[2] || { url: "http://x/?" });
  const przyrost = Number(k2.c) - c1;
  wynik("powrót do karty: kolejne e=k z tym samym identyfikatorem", zapis.wywolania.length === 3 && k2.e === "k" && k2.i === w.i, JSON.stringify(k2));
  wynik("czas ukrytej karty nie jest liczony", przyrost >= 400 && przyrost <= 1200, "przyrost " + przyrost + " ms");
  wynik("przewinięcie jest maksimum, nie spada", Number(k2.p) >= Number(k1.p), k2.p);

  await pokaz(strona);
  await strona.goto(adres(zapis, "/inna"));
  await pauza(300);
  const pozaNawigacja = zapis.wywolania.map(parametry);
  const wNowej = pozaNawigacja.filter((p) => p.s === "/inna" && p.e === "w");
  wynik("nawigacja do innej strony: nowa odsłona z nowym identyfikatorem", wNowej.length === 1 && wNowej[0].i !== w.i, JSON.stringify(wNowej));
  const koniecStarej = pozaNawigacja.filter((p) => p.i === w.i && p.e === "k").length;
  wynik("opuszczenie strony: koniec poprzedniej odsłony wysłany przy pagehide", koniecStarej === 3, "liczba e=k: " + koniecStarej);
  wynik("brak błędów skryptu w konsoli", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszNawigacjiSpa(przegladarka) {
  const { kontekst, strona, zapis, bledy } = await otworz(przegladarka);
  await strona.goto(adres(zapis, "/start"));
  await pauza(300);
  const pierwsza = parametry(zapis.wywolania[0]);
  await pauza(400);
  await strona.evaluate(() => history.pushState({}, "", "/produkt?kod=123"));
  await pauza(200);
  let p = zapis.wywolania.map(parametry);
  wynik("pushState: koniec poprzedniej i wejście na nową stronę", p.length === 3 && p[1].e === "k" && p[1].i === pierwsza.i && p[2].e === "w" && p[2].i !== pierwsza.i, JSON.stringify(p.slice(1)));
  wynik("pushState: czas poprzedniej odsłony", Number(p[1].c) >= 350 && Number(p[1].c) <= 1500, p[1].c);
  wynik("pushState: nowa ścieżka bez wartości parametrów, poprzednik to poprzednia strona", p[2].s === "/produkt?kod=" && p[2].r === `${HOST}:${zapis.port}/start`, p[2].s + " r=" + p[2].r);
  await strona.evaluate(() => history.replaceState({}, "", "/produkt?kod=999"));
  await pauza(200);
  wynik("replaceState nie tworzy nowej odsłony", zapis.wywolania.length === 3, "żądań: " + zapis.wywolania.length);
  await strona.evaluate(() => history.pushState({}, "", "/produkt?kod=555"));
  await strona.goBack();
  await pauza(200);
  wynik("powrót między wpisami o tej samej ścieżce nie tworzy odsłony", zapis.wywolania.length === 3, "żądań: " + zapis.wywolania.length);
  await strona.goBack();
  await pauza(300);
  p = zapis.wywolania.map(parametry);
  wynik("popstate (wstecz): koniec odsłony produktu i nowa odsłona strony startowej", p.length === 5 && p[3].e === "k" && p[3].i === p[2].i && p[4].e === "w" && p[4].s === "/start", JSON.stringify(p.slice(3)));
  wynik("po nawigacjach strona nadal działa, bez błędów", (await strona.evaluate(() => document.title)) === "Strona próbna" && bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszBezWysylki(przegladarka) {
  const preferencje = {
    "GPC włączone": "Object.defineProperty(navigator, 'globalPrivacyControl', { value: true });",
    "Do Not Track włączone": "Object.defineProperty(navigator, 'doNotTrack', { value: '1' });",
  };
  for (const [nazwa, poczatek] of Object.entries(preferencje)) {
    const { kontekst, strona, zapis, bledy } = await otworz(przegladarka, { poczatek });
    await strona.goto(adres(zapis, "/oferta"));
    await pauza(300);
    await strona.evaluate(() => history.pushState({}, "", "/inna"));
    await ukryj(strona);
    await pauza(300);
    wynik(nazwa + ": zero żądań /_o", zapis.wywolania.length === 0, "żądań: " + zapis.wywolania.length);
    wynik(nazwa + ": historia przeglądarki nie jest podmieniona", /native code/.test(await strona.evaluate(() => Function.prototype.toString.call(history.pushState))));
    wynik(nazwa + ": bez błędów", bledy.length === 0, JSON.stringify(bledy));
    await kontekst.close();
  }
  for (const host of ["app.danaco-nexus.pl", "test.danaco-nexus.pl", "przyklad.example.org"]) {
    const { kontekst, strona, zapis, bledy } = await otworz(przegladarka);
    await strona.goto(adres(zapis, "/", host));
    await pauza(300);
    await ukryj(strona);
    await pauza(200);
    wynik("host spoza listy (" + host + "): zero żądań /_o i brak podmiany historii", zapis.wywolania.length === 0
      && /native code/.test(await strona.evaluate(() => Function.prototype.toString.call(history.pushState))) && bledy.length === 0);
    await kontekst.close();
  }
  for (const host of ["danaco-lex.pl", "www.danaco-lex.pl", "danaco-nexus.pl", "nexus.danaco-nexus.pl"]) {
    const { kontekst, strona, zapis } = await otworz(przegladarka);
    await strona.goto(adres(zapis, "/", host));
    await pauza(300);
    wynik("host z listy (" + host + "): wejście e=w", zapis.wywolania.length === 1 && parametry(zapis.wywolania[0]).e === "w");
    await kontekst.close();
  }
  // Domena .app jest na liście HSTS przeglądarki (wymusza https), więc strona próbna idzie przez przechwycone trasy, nie przez serwer lokalny.
  for (const host of ["e-kancelaria.app", "www.e-kancelaria.app"]) {
    const { kontekst, strona, zapis } = await otworz(przegladarka);
    await strona.route("**/*", (trasa) => {
      const sciezka = new URL(trasa.request().url()).pathname;
      if (sciezka === "/_o.js") return trasa.fulfill({ status: 200, contentType: "text/javascript", body: SKRYPT });
      if (sciezka === "/_o") {
        zapis.wywolania.push({ metoda: trasa.request().method(), url: trasa.request().url() });
        return trasa.fulfill({ status: 204, body: "" });
      }
      return trasa.fulfill({ status: 200, contentType: "text/html", body: STRONA });
    });
    await strona.goto("https://" + host + "/");
    await pauza(300);
    wynik("host z listy (" + host + "): wejście e=w", zapis.wywolania.length === 1 && parametry(zapis.wywolania[0]).e === "w");
    await kontekst.close();
  }
}

async function scenariuszBrakZapisuWPrzegladarce(przegladarka) {
  const { kontekst, strona, zapis } = await otworz(przegladarka);
  await strona.goto(adres(zapis, "/oferta?a=1"));
  await strona.evaluate(() => { window.scrollTo(0, 800); history.pushState({}, "", "/dalej"); });
  await pauza(500);
  await ukryj(strona);
  await pauza(200);
  const stan = await strona.evaluate(async () => ({
    lokalna: localStorage.length, sesyjna: sessionStorage.length, ciasteczka: document.cookie,
    bazy: indexedDB.databases ? (await indexedDB.databases()).length : 0,
    pamiecPodreczna: window.caches ? (await caches.keys()).length : 0,
  }));
  wynik("brak zapisu: localStorage, sessionStorage, document.cookie, IndexedDB i Cache API puste",
    stan.lokalna === 0 && stan.sesyjna === 0 && stan.ciasteczka === "" && stan.bazy === 0 && stan.pamiecPodreczna === 0, JSON.stringify(stan));
  wynik("brak zapisu: kontekst przeglądarki nie ma żadnych ciasteczek", (await kontekst.cookies()).length === 0);
  wynik("w żądaniach jest tylko format v=1 z dozwolonymi parametrami", zapis.wywolania.length >= 3 && zapis.wywolania.every((z) =>
    [...new URL(z.url).searchParams.keys()].join(",") === "v,e,i,s,r,c,p,w,h"));
  await kontekst.close();
}

async function scenariuszStronPomijanychIIdentyfikatorow(przegladarka) {
  for (const [host, sciezka] of [["danaco-nexus.pl", "/konto"], ["danaco-nexus.pl", "/nowe-haslo.html"], ["danaco-nexus.pl", "/konto/plany"],
    ["danaco-lex.pl", "/panel/historia"], ["www.danaco-lex.pl", "/zaloguj"]]) {
    const { kontekst, strona, zapis, bledy } = await otworz(przegladarka);
    await strona.goto(adres(zapis, sciezka, host));
    await pauza(300);
    await ukryj(strona);
    await pauza(200);
    wynik("strona konta (" + host + sciezka + "): zero żądań /_o", zapis.wywolania.length === 0 && bledy.length === 0, "żądań: " + zapis.wywolania.length);
    await kontekst.close();
  }
  const { kontekst, strona, zapis, bledy } = await otworz(przegladarka);
  await strona.goto(adres(zapis, "/zaloz-konto", "danaco-nexus.pl"));
  await pauza(300);
  wynik("strona spoza listy pomijanych (/zaloz-konto) jest mierzona", zapis.wywolania.length === 1 && parametry(zapis.wywolania[0]).s === "/zaloz-konto");
  await strona.evaluate(() => history.pushState({}, "", "/konto"));
  await pauza(200);
  let p = zapis.wywolania.map(parametry);
  wynik("pushState na stronę konta: koniec poprzedniej odsłony, bez wejścia", p.length === 2 && p[1].e === "k", JSON.stringify(p));
  await strona.evaluate(() => history.pushState({}, "", "/wynik/3f2a9c1e-7b4d-4e8a-9c0f-1a2b3c4d5e6f"));
  await pauza(200);
  await strona.evaluate(() => history.pushState({}, "", "/s/Ng7EkvHRFThDmRO4G2TWRBqbTvqwyV1DpWJZeOZZnrw/a1b2c3d4e5f6a7b8c9d0"));
  await pauza(200);
  await strona.evaluate(() => history.pushState({}, "", "/przepisy/kodeks-cywilny-2026/art-10"));
  await pauza(200);
  await strona.evaluate(() => history.pushState({}, "", "/api/strony/sklep-i-katalog-produktow/podglad/1790767275.5x7Ze3Fyoe18jlgS-DBEGhhywhT8V5o0/"));
  await pauza(200);
  await strona.evaluate(() => history.pushState({}, "", "/chmura/remote.php/dav/files/nexus-a4452b3a6781469f96353df116f0e333/"));
  await pauza(200);
  await strona.evaluate(() => history.pushState({}, "", "/aktualnosci/jak-wybrac-program-do-ksiegowosci-2026-roku"));
  await pauza(200);
  p = zapis.wywolania.map(parametry).filter((x) => x.e === "w");
  wynik("UUID w ścieżce zastąpiony przez :id", p[1] && p[1].s === "/wynik/:id", p[1] && p[1].s);
  wynik("token i ciąg szesnastkowy w ścieżce zastąpione przez :id, poprzednik też bez identyfikatora",
    p[2] && p[2].s === "/s/:id/:id" && p[2].r === `danaco-nexus.pl:${zapis.port}/wynik/:id`, p[2] && p[2].s + " r=" + p[2].r);
  wynik("zwykły adres z cyframi i myślnikami bez zmian", p[3] && p[3].s === "/przepisy/kodeks-cywilny-2026/art-10", p[3] && p[3].s);
  wynik("token z kropką i myślnikiem oraz ciąg szesnastkowy po przedrostku zastąpione przez :id, zwykłe słowa z myślnikami bez zmian",
    p[4] && p[4].s === "/api/strony/sklep-i-katalog-produktow/podglad/:id/" && p[5] && p[5].s === "/chmura/remote.php/dav/files/:id/"
    && p[6] && p[6].s === "/aktualnosci/jak-wybrac-program-do-ksiegowosci-2026-roku", [4, 5, 6].map((i) => p[i] && p[i].s).join(" | "));
  wynik("strony pomijane i identyfikatory: bez błędów", bledy.length === 0, JSON.stringify(bledy));
  await kontekst.close();
}

async function scenariuszOdpornosci(przegladarka) {
  for (const odpowiedz of [404, 500, "przerwij"]) {
    const { kontekst, strona, zapis, bledy } = await otworz(przegladarka);
    zapis.odpowiedz = odpowiedz;
    await strona.goto(adres(zapis, "/oferta"));
    await strona.evaluate(() => history.pushState({}, "", "/dalej"));
    await ukryj(strona);
    await pauza(300);
    wynik("zbieranie odpowiada " + odpowiedz + ": strona działa, brak wyjątków", bledy.length === 0 && (await strona.evaluate(() => location.pathname)) === "/dalej", JSON.stringify(bledy));
    await kontekst.close();
  }
  const { kontekst, strona, zapis, bledy } = await otworz(przegladarka, { poczatek: "Object.defineProperty(navigator, 'sendBeacon', { value: undefined });" });
  await strona.goto(adres(zapis, "/oferta"));
  await pauza(300);
  await ukryj(strona);
  await pauza(300);
  wynik("bez sendBeacon: wysyłka przez fetch (POST, keepalive)", zapis.wywolania.length === 2 && zapis.wywolania.every((z) => z.metoda === "POST") && bledy.length === 0, JSON.stringify(zapis.wywolania.map((z) => z.metoda)));
  await kontekst.close();
  const bez = await otworz(przegladarka, { poczatek: "Object.defineProperty(navigator, 'sendBeacon', { value: undefined }); Object.defineProperty(window, 'fetch', { value: undefined });" });
  await bez.strona.goto(adres(bez.zapis, "/oferta"));
  await pauza(300);
  await ukryj(bez.strona);
  await pauza(200);
  wynik("bez sendBeacon i fetch: zero żądań i brak błędów", bez.zapis.wywolania.length === 0 && bez.bledy.length === 0, JSON.stringify(bez.bledy));
  await bez.kontekst.close();
}

(async () => {
  let przegladarka;
  try {
    przegladarka = await chromium.launch({ args: ["--host-resolver-rules=" + HOSTY.map((h) => `MAP ${h} 127.0.0.1`).join(", ")] });
  } catch (blad) {
    console.error("Brak przeglądarki Chromium: " + blad.message.split("\n")[0]);
    process.exit(KOD_BRAK_PRZEGLADARKI);
  }
  const scenariusze = [scenariuszCzasuIPrzewiniecia, scenariuszNawigacjiSpa, scenariuszBezWysylki, scenariuszStronPomijanychIIdentyfikatorow, scenariuszBrakZapisuWPrzegladarce,
    scenariuszOdpornosci];
  try {
    for (const scenariusz of scenariusze) {
      const poczatek = performance.now();
      try {
        await scenariusz(przegladarka);
      } catch (blad) {
        wynik(scenariusz.name, false, "wyjątek testu: " + blad.message);
      }
      console.log(`CZAS  ${scenariusz.name} ${((performance.now() - poczatek) / 1000).toFixed(1)} s`);
    }
  } finally {
    await przegladarka.close();
  }
  process.exit(nieudane === 0 ? 0 : 1);
})();
