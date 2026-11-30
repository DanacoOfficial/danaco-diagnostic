// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Test skryptu service workera bez przeglądarki: skrypt działa w izolowanym kontekście z mockiem środowiska workera
// (rejestr zdarzeń, powiadomienia, okna klienta), a test wywołuje jego obsługę zdarzeń install, activate, fetch, push i
// notificationclick. Uruchomienie: node service-worker.cjs <ścieżka do service-worker.js>
const fs = require("fs");
const vm = require("vm");

const ORIGIN = "https://diagnostyka.example.pl";
let nieudane = 0;
const wynik = (nazwa, warunek, szczegoly) => {
  if (!warunek) nieudane += 1;
  console.log((warunek ? "OK    " : "BŁĄD ") + nazwa + (warunek || !szczegoly ? "" : " — " + szczegoly));
};

function nowyWorker(opcje = {}) {
  const obsluga = {};
  const stan = { pokazane: [], okna: opcje.okna || [], otwarte: [], skipWaiting: 0, claim: 0 };
  const self = {
    location: { origin: ORIGIN },
    addEventListener: (typ, funkcja) => { obsluga[typ] = funkcja; },
    skipWaiting: () => { stan.skipWaiting += 1; },
    clients: {
      claim: async () => { stan.claim += 1; },
      matchAll: async () => stan.okna,
      openWindow: async (adres) => { stan.otwarte.push(adres); },
    },
    registration: { showNotification: async (tytul, opcjeP) => { stan.pokazane.push({ tytul, opcje: opcjeP }); } },
  };
  const kontekst = vm.createContext({ self, URL, Response, fetch: opcje.fetch || (async () => new Response("ok")), console });
  vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), kontekst);
  const zdarzenie = (dodatki) => {
    const obietnice = [];
    return Object.assign({ waitUntil: (o) => obietnice.push(o), obietnice }, dodatki);
  };
  return { obsluga, stan, zdarzenie };
}
const dane = (obiekt) => ({ json: () => { if (typeof obiekt === "string") throw new SyntaxError("nie JSON"); return obiekt; }, text: () => (typeof obiekt === "string" ? obiekt : JSON.stringify(obiekt)) });

(async () => {
  {
    const w = nowyWorker();
    w.obsluga.install();
    const aktywacja = w.zdarzenie();
    w.obsluga.activate(aktywacja);
    await Promise.all(aktywacja.obietnice);
    wynik("sw: nowa wersja przejmuje stronę od razu", w.stan.skipWaiting === 1 && w.stan.claim === 1);
  }
  {
    const w = nowyWorker({ fetch: async () => { throw new TypeError("Failed to fetch"); } });
    const z = w.zdarzenie({ request: { mode: "navigate" }, respondWith: (o) => { z.odpowiedz = o; } });
    w.obsluga.fetch(z);
    const odpowiedz = await z.odpowiedz;
    const tresc = await odpowiedz.text();
    wynik("sw: bez sieci strona „Brak połączenia” z przyciskiem ponowienia", odpowiedz.status === 503 && /Brak połączenia/.test(tresc) && /<a href="\/">Spróbuj ponownie<\/a>/.test(tresc) && /text\/html/.test(odpowiedz.headers.get("content-type")), String(odpowiedz.status));
  }
  {
    const zSerwera = new Response("strona", { status: 200 });
    const w = nowyWorker({ fetch: async () => zSerwera });
    const z = w.zdarzenie({ request: { mode: "navigate" }, respondWith: (o) => { z.odpowiedz = o; } });
    w.obsluga.fetch(z);
    wynik("sw: przy działającej sieci strona idzie wprost z serwera, bez pamięci podręcznej", (await z.odpowiedz) === zSerwera);
    const inne = w.zdarzenie({ request: { mode: "cors" }, respondWith: () => { throw new Error("nie wolno przechwytywać"); } });
    w.obsluga.fetch(inne);
    wynik("sw: żądania danych (API) nie są przechwytywane", true);
  }
  {
    const w = nowyWorker();
    const z = w.zdarzenie({ data: dane({ tytul: "Alarm krytyczny: danaco-server", tresc: "Serwer nie ma udanej kopii.", adres: "/#/serwer/danaco-server/alarmy/x", tag: "alarm-1" }) });
    w.obsluga.push(z);
    await Promise.all(z.obietnice);
    const [p] = w.stan.pokazane;
    wynik("sw: push pokazuje powiadomienie z tytułem, treścią, ikoną, tagiem i adresem", w.stan.pokazane.length === 1 && p.tytul === "Alarm krytyczny: danaco-server" && p.opcje.body === "Serwer nie ma udanej kopii."
      && p.opcje.tag === "alarm-1" && p.opcje.renotify === true && p.opcje.icon === "/ikony/ikona-192.png" && p.opcje.badge === "/ikony/znaczek-96.png" && p.opcje.data.adres === "/#/serwer/danaco-server/alarmy/x" && p.opcje.lang === "pl", JSON.stringify(p));
  }
  {
    const w = nowyWorker();
    const z = w.zdarzenie({ data: dane({ tresc: "Bez tagu" }) });
    w.obsluga.push(z);
    await Promise.all(z.obietnice);
    const [p] = w.stan.pokazane;
    wynik("sw: bez tagu nie ma ponowienia (renotify bez tagu to błąd przeglądarki)", p.tytul === "Danaco Diagnostyka" && !("tag" in p.opcje) && !("renotify" in p.opcje) && p.opcje.data.adres === "/", JSON.stringify(p));
  }
  for (const [opis, tresc] of [["bez treści", null], ["tekst zamiast JSON", "zwykły tekst"]]) {
    const w = nowyWorker();
    const z = w.zdarzenie({ data: tresc === null ? null : dane(tresc) });
    w.obsluga.push(z);
    await Promise.all(z.obietnice);
    wynik(`sw: push ${opis} nadal pokazuje powiadomienie`, w.stan.pokazane.length === 1 && w.stan.pokazane[0].opcje.body === (tresc || "Sprawdź stan serwerów."), JSON.stringify(w.stan.pokazane));
  }
  const klik = async (adres, okna) => {
    const w = nowyWorker({ okna });
    let zamkniete = 0;
    const z = w.zdarzenie({ notification: { close: () => { zamkniete += 1; }, data: adres === undefined ? undefined : { adres } } });
    w.obsluga.notificationclick(z);
    await Promise.all(z.obietnice);
    return { w, zamkniete };
  };
  {
    const komunikaty = [];
    let fokus = 0;
    const okno = { url: ORIGIN + "/#/", focus: async () => { fokus += 1; }, postMessage: (m) => komunikaty.push(m) };
    const { w, zamkniete } = await klik("/#/serwer/danaco-server/alarmy/kopie%3Abrak", [okno]);
    wynik("sw: kliknięcie z otwartą stroną ustawia ją na alarmie i zamyka powiadomienie", zamkniete === 1 && fokus === 1 && w.stan.otwarte.length === 0
      && JSON.stringify(komunikaty) === JSON.stringify([{ typ: "otworz-adres", adres: "#/serwer/danaco-server/alarmy/kopie%3Abrak" }]), JSON.stringify(komunikaty));
  }
  {
    const { w } = await klik("/#/serwer/danaco-nexus", []);
    wynik("sw: kliknięcie bez otwartej strony otwiera nowe okno na alarmie", JSON.stringify(w.stan.otwarte) === JSON.stringify([ORIGIN + "/#/serwer/danaco-nexus"]), JSON.stringify(w.stan.otwarte));
  }
  {
    const { w } = await klik("https://obcy.example.org/#/zle", []);
    wynik("sw: adres z innego pochodzenia otwiera stronę główną", JSON.stringify(w.stan.otwarte) === JSON.stringify([ORIGIN + "/"]), JSON.stringify(w.stan.otwarte));
    const brak = await klik(undefined, []);
    wynik("sw: powiadomienie bez adresu otwiera stronę główną", JSON.stringify(brak.w.stan.otwarte) === JSON.stringify([ORIGIN + "/"]), JSON.stringify(brak.w.stan.otwarte));
    const obce = await klik("/#/x", [{ url: "https://obcy.example.org/", focus: async () => { throw new Error("nie ruszać obcych okien"); }, postMessage: () => {} }]);
    wynik("sw: okno innej strony nie jest używane", obce.w.stan.otwarte.length === 1);
  }
  process.exitCode = nieudane ? 1 : 0;
})();
