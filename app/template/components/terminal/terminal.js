// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS, app } from "../../common/stale.js";
import { h, id } from "../../common/dom-tree.js";
import { adresSerwera, sciezkaPoprawna, zParametrami, zmienParametryAdresu } from "../../common/routes.js";
import { komunikat } from "../message/message.js";
import { oglos, powiadom } from "../notification/notification.js";
import { moznaZmieniacSerwery } from "../server-addition/server-addition.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../repair-window/repair-window.js";
import { wylogujLokalnie } from "../login/login.js";
import { naglowkiZadania, zadanieJson } from "../../common/communication.js";

/* ---------- Terminal w przeglądarce ---------- */
const KLUCZ_PAMIECI_TERMINALI = "danaco-diagnostic-terminale";

const TERMINAL_PACZKA_B = 16 * 1024;

const TERMINAL_OCZEKUJACE_B = 1024 * 1024;

const TERMINAL_BEZ_POLACZENIA_MS = 140000;

const TERMINAL_OPOZNIENIE_ROZMIARU_MS = 120;

const TERMINAL_PRZERWA_MIN_MS = 1000;

const TERMINAL_PRZERWA_MAKS_MS = 5000;

const TERMINAL_POMINIETO = "\r\n\x1b[2m[pominięto część wyniku]\x1b[0m\r\n";

export const TERMINAL_KLAWISZE = [
  ["Esc", "\x1b", "Wysyła klawisz Escape."], ["Tab", "\t", "Wysyła klawisz Tab, który dopełnia nazwy."], ["Ctrl+C", "\x03", "Przerywa uruchomione polecenie."],
  ["Ctrl+D", "\x04", "Kończy powłokę albo wejście programu."], ["Ctrl+L", "\x0c", "Czyści ekran."], ["↑", "\x1b[A", "Poprzednie polecenie z historii."], ["↓", "\x1b[B", "Następne polecenie z historii."],
];

export const TERMINAL_SKROTY = [
  ["Ctrl+C", "przerwij polecenie"], ["Ctrl+D", "zakończ powłokę"], ["Ctrl+L", "wyczyść ekran"], ["Ctrl+R", "szukaj w historii"], ["Tab", "dopełnij nazwę"],
  ["↑ ↓", "historia poleceń"], ["Ctrl+Shift+C", "kopiuj zaznaczenie"], ["Ctrl+Shift+V", "wklej"], ["q", "wyjdź z less i htop"],
];

export const TERMINALE = { pakiet: null, mapa: new Map(), otwarte: {} };

export function adresTerminala(n, parametry) { return zParametrami(adresSerwera(n) + "/terminal", parametry); }

function zaladujPakietTerminala() {
  if (window.DanacoTerminal) return Promise.resolve(true);
  if (TERMINALE.pakiet) return TERMINALE.pakiet;
  // Polityka treści wpuszcza skrypt tylko ze skrótem, więc pakiet jest pobierany i wstawiany jako skrypt o dokładnie tej treści.
  TERMINALE.pakiet = (async () => {
    try {
      const odp = await fetch(app.adres + "/terminal.js", { credentials: "omit", referrerPolicy: "no-referrer", cache: "no-cache" });
      if (!odp.ok) return false;
      const skrypt = document.createElement("script");
      skrypt.textContent = await odp.text();
      document.head.appendChild(skrypt);
      return !!(window.DanacoTerminal && window.DanacoTerminal.utworz);
    } catch (_) {
      return false;
    }
  })().then((ok) => { if (!ok) TERMINALE.pakiet = null; return ok; });
  return TERMINALE.pakiet;
}

function terminalPamiec() {
  try {
    const dane = JSON.parse(window.sessionStorage.getItem(KLUCZ_PAMIECI_TERMINALI) || "{}");
    return dane && typeof dane === "object" ? dane : {};
  } catch (_) { return {}; }
}

function terminalZapamietaj() {
  const dane = {};
  for (const [serwer, ts] of TERMINALE.mapa) if (ts.id && !ts.zakonczony) dane[serwer] = ts.id;
  try {
    if (Object.keys(dane).length) window.sessionStorage.setItem(KLUCZ_PAMIECI_TERMINALI, JSON.stringify(dane)); else window.sessionStorage.removeItem(KLUCZ_PAMIECI_TERMINALI);
  } catch (_) { /* bez pamięci karty terminal nie wróci po odświeżeniu strony */ }
}

function nowyTerminal(serwer, zapamietany, katalog, konsola) {
  return {
    serwer, id: zapamietany || null, katalog: zapamietany ? null : (katalog || null), konsola: zapamietany ? null : (konsola || null), stan: "start", komunikat: null, pakiet: null, instancja: null, polaczony: false, odtwarzanie: !!zapamietany,
    wyslane: 0, odebrane: 0, oczekujace: new Uint8Array(0), zsynchronizowany: false, wstrzymany: 0, wysylanie: false, kontroler: null, zakonczony: false, usuniety: false, czasRozmiaru: 0,
  };
}

export function terminalSerwera(serwer) {
  return TERMINALE.mapa.get(serwer) || null;
}

function terminalOdswiez() {
  if (app.trasa && app.trasa.widok === "terminal") odswiezWidok();
}

export function terminalPoziomStanu(ts) {
  switch (ts.stan) {
    case "dziala": return ["ok", "Połączono"];
    case "wznawianie": return ["uwaga", "Wznawiam połączenie…"];
    case "zamkniety": return ["neutralna", "Zamknięty"];
    case "blad": return ["krytyczne", "Nie otwarto"];
    case "przejety": return ["uwaga", "Otwarty w innym oknie"];
    default: return ["info", ts.id && ts.stan === "laczenie" ? "Wznawiam połączenie…" : "Łączę…"];
  }
}

export function terminalDziala(ts) {
  return ts.stan === "dziala" && !!ts.instancja;
}

export function terminalDostepny() {
  return moznaZmieniacSerwery() && !!app.sesja;
}

export function zamontujTerminal(t) {
  if (!t || t.widok !== "terminal" || !terminalDostepny()) return;
  const gospodarz = id("terminal-gospodarz");
  const ts = terminalSerwera(t.serwer);
  if (!gospodarz || !ts) return;
  if (!ts.instancja) {
    if (!window.DanacoTerminal) return;
    ts.instancja = window.DanacoTerminal.utworz({
      rodzic: gospodarz,
      przyDanych: (bajty) => terminalWejscie(ts, bajty),
      przyRozmiarze: (kolumny, wiersze) => terminalRozmiar(ts, kolumny, wiersze),
    });
    if (ts.zakonczony) ts.instancja.wylaczWejscie(true);
    ts.instancja.fokus();
    terminalPolacz(ts);
    return;
  }
  if (!gospodarz.contains(ts.instancja.element)) {
    gospodarz.appendChild(ts.instancja.element);
    ts.instancja.dopasuj();
    if (!ts.zakonczony) ts.instancja.fokus();
  }
}

export function przygotujTerminal(t) {
  if (!t || t.widok !== "terminal" || !terminalDostepny()) return;
  let ts = terminalSerwera(t.serwer);
  if (!ts) {
    ts = nowyTerminal(t.serwer, terminalPamiec()[t.serwer], t.parametry && t.parametry.katalog, t.parametry && t.parametry.konsola);
    TERMINALE.mapa.set(t.serwer, ts);
  }
  if (ts.pakiet === null) {
    ts.pakiet = "laduje";
    zaladujPakietTerminala().then((ok) => { ts.pakiet = ok ? "gotowy" : "blad"; terminalOdswiez(); });
  }
}

async function terminalPolacz(ts) {
  if (ts.polaczony || ts.usuniety) return;
  ts.polaczony = true;
  if (!ts.id) {
    ts.stan = "laczenie";
    ts.komunikat = null;
    const rozmiar = ts.instancja.rozmiar();
    const cialo = Object.assign({ serwer: ts.serwer, kolumny: rozmiar.kolumny, wiersze: rozmiar.wiersze }, ts.katalog ? { katalog: ts.katalog } : {}, ts.konsola ? { konsola: ts.konsola } : {});
    const r = await zadanieJson(app.adres, "/api/terminal/otworz", { metoda: "POST", cialo, limit: CZAS.limitAkcja });
    if (ts.usuniety) return;
    if (r.siec && r.dane && r.dane.ok === true && typeof r.dane.id === "string") {
      Object.assign(ts, { id: r.dane.id, wyslane: 0, odebrane: 0, katalog: sciezkaPoprawna(r.dane.katalog) ? r.dane.katalog : null });
      terminalZapamietaj();
      // Odnośnik jest zużyty: usługa zwraca ścieżkę rzeczywistą (inną przy dowiązaniu), a po odświeżeniu strony parametr wziąłby
      // przywróconą powłokę za terminal w innym katalogu.
      const t = app.trasa;
      if (cialo.katalog && t && t.widok === "terminal" && t.serwer === ts.serwer && t.parametry && t.parametry.katalog === cialo.katalog) zmienParametryAdresu({ katalog: null });
      // ?wstaw= (przejęcie sesji z karty sesji): polecenie trafia do wiersza poleceń bez Enter, gdy powłoka jest gotowa.
      if (t && t.widok === "terminal" && t.serwer === ts.serwer && t.parametry && t.parametry.wstaw) {
        const polecenie = t.parametry.wstaw;
        zmienParametryAdresu({ wstaw: null });
        let proby = 0;
        const wstaw = () => {
          proby += 1;
          if (terminalDziala(ts)) { terminalWstaw(ts, polecenie); powiadom("Polecenie wstawione do terminala — sprawdź je i naciśnij Enter.", "info"); return; }
          if (proby < 40 && !ts.usuniety) setTimeout(wstaw, 250);
        };
        setTimeout(wstaw, 250);
      }
    } else if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") {
      wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
      return;
    } else {
      Object.assign(ts, { stan: "blad", komunikat: bladZOdpowiedzi(r).komunikat, polaczony: false });
      terminalOdswiez();
      return;
    }
  }
  terminalOdswiez();
  terminalStrumien(ts);
}

function terminalBytyZBase64(tekst) {
  const surowy = atob(tekst);
  const bajty = new Uint8Array(surowy.length);
  for (let i = 0; i < surowy.length; i += 1) bajty[i] = surowy.charCodeAt(i);
  return bajty;
}

function terminalBase64ZBajtow(bajty) {
  let tekst = "";
  for (let i = 0; i < bajty.length; i += 8192) tekst += String.fromCharCode.apply(null, bajty.subarray(i, i + 8192));
  return btoa(tekst);
}

function terminalZdarzenia(blok) {
  return blok.split("\n").filter((w) => w.startsWith("data: ")).map((w) => { try { return JSON.parse(w.slice(6)); } catch (_) { return null; } }).filter(Boolean);
}

function terminalObsluzZdarzenie(ts, z) {
  switch (z.typ) {
    case "start":
      terminalSynchronizujWejscie(ts, z.wejscie);
      if (Number.isFinite(z.od) && z.od > ts.odebrane) {
        if (z.luka || ts.odebrane > 0) ts.instancja.zapisz(TERMINAL_POMINIETO);
        ts.odebrane = z.od;
      }
      ts.odtwarzanie = false;
      ts.koniecPowtorki = Number.isFinite(z.do) ? z.do : 0;
      if (ts.stan !== "dziala") { ts.stan = "dziala"; terminalOdswiez(); }
      terminalWysylaj(ts);
      break;
    case "dane": {
      if (Number.isFinite(z.o) && z.o > ts.odebrane) { ts.instancja.zapisz(TERMINAL_POMINIETO); ts.odebrane = z.o; }
      const bajty = terminalBytyZBase64(z.b);
      if (z.o + bajty.length > ts.odebrane) {
        const nowe = z.o < ts.odebrane ? bajty.subarray(ts.odebrane - z.o) : bajty;
        const przed = ts.odebrane;
        ts.odebrane += nowe.length;
        // Odpowiedzi xterm.js na zapytania z powtarzanych bajtów (np. atrybuty urządzenia) nie mogą trafić do powłoki jako wpisany tekst, więc są odfiltrowywane.
        if (przed < ts.koniecPowtorki) {
          ts.wstrzymany += 1;
          ts.instancja.zapisz(nowe, () => { ts.wstrzymany -= 1; });
        } else {
          ts.instancja.zapisz(nowe);
        }
      }
      break;
    }
    case "koniec":
      terminalZakoncz(ts, typeof z.komunikat === "string" ? z.komunikat : "Terminal został zamknięty.");
      break;
    case "zastapiony":
      ts.zakonczony = true;
      ts.stan = "przejety";
      ts.komunikat = "Ten terminal został otwarty w innym oknie przeglądarki.";
      ts.instancja.wylaczWejscie(true);
      terminalZapamietaj();
      terminalOdswiez();
      break;
    default:
  }
}

function terminalZakoncz(ts, komunikat) {
  if (ts.zakonczony && ts.stan === "zamkniety") return;
  ts.zakonczony = true;
  ts.stan = "zamkniety";
  ts.komunikat = komunikat;
  if (ts.kontroler) ts.kontroler.abort();
  if (ts.instancja) {
    ts.instancja.zapisz("\r\n\x1b[2m[" + komunikat + "]\x1b[0m\r\n");
    ts.instancja.wylaczWejscie(true);
  }
  terminalZapamietaj();
  terminalOdswiez();
  oglos(komunikat);
}

function terminalPoczekaj(ms) {
  return new Promise((gotowe) => setTimeout(gotowe, ms));
}

async function terminalStrumien(ts) {
  let przerwa = TERMINAL_PRZERWA_MIN_MS;
  let stracono = 0;
  while (!ts.zakonczony && !ts.usuniety) {
    ts.kontroler = new AbortController();
    ts.zsynchronizowany = false;
    try {
      const odp = await fetch(app.adres + "/api/terminal/wyjscie", {
        method: "POST", headers: naglowkiZadania({ cialo: true }), body: JSON.stringify({ id: ts.id, od: ts.odebrane }),
        cache: "no-store", credentials: "omit", referrerPolicy: "no-referrer", signal: ts.kontroler.signal,
      });
      if (!odp.ok) {
        let dane = null;
        try { dane = await odp.json(); } catch (_) { dane = null; }
        const kod = dane && dane.kod;
        if (kod === "sesja-wygasla") { wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]); return; }
        if (kod === "terminal-nieznany" && ts.odtwarzanie) {
          Object.assign(ts, { id: null, odtwarzanie: false, polaczony: false });
          terminalZapamietaj();
          terminalPolacz(ts);
          return;
        }
        if (kod === "terminal-nieznany") { terminalZakoncz(ts, "Terminal jest już zamknięty po stronie usługi."); return; }
        throw new Error("wyjście terminala: " + odp.status);
      }
      stracono = 0;
      przerwa = TERMINAL_PRZERWA_MIN_MS;
      const czytnik = odp.body.getReader();
      const dekoder = new TextDecoder();
      let bufor = "";
      for (;;) {
        const { done, value } = await czytnik.read();
        if (done) break;
        bufor += dekoder.decode(value, { stream: true });
        const bloki = bufor.split("\n\n");
        bufor = bloki.pop();
        for (const blok of bloki) for (const z of terminalZdarzenia(blok)) terminalObsluzZdarzenie(ts, z);
        if (ts.zakonczony) return;
      }
    } catch (_) {
      if (ts.zakonczony || ts.usuniety) return;
    }
    if (ts.zakonczony || ts.usuniety) return;
    if (!stracono) stracono = Date.now();
    if (Date.now() - stracono > TERMINAL_BEZ_POLACZENIA_MS) {
      terminalZakoncz(ts, "Utracono połączenie z usługą diagnostyki. Terminal został zamknięty po stronie serwera.");
      return;
    }
    if (ts.stan !== "wznawianie") { ts.stan = "wznawianie"; terminalOdswiez(); }
    await terminalPoczekaj(przerwa);
    przerwa = Math.min(przerwa * 2, TERMINAL_PRZERWA_MAKS_MS);
  }
}

function terminalSynchronizujWejscie(ts, przyjete) {
  if (Number.isFinite(przyjete)) {
    const poprzednie = ts.wyslane;
    if (!ts.odtwarzanie && przyjete > poprzednie) ts.oczekujace = ts.oczekujace.slice(Math.min(przyjete - poprzednie, ts.oczekujace.length));
    ts.wyslane = ts.odtwarzanie ? przyjete : Math.max(przyjete, poprzednie);
  }
  ts.zsynchronizowany = true;
}

// Odpowiedzi terminala na zapytania programów: atrybuty urządzenia, położenie kursora, tryby DEC, kolory (OSC), ciągi DCS i zdarzenia fokusu (tryb 1004).
const TERMINAL_ODPOWIEDZI = /\x1b(?:\[[IO]|\[[?>=]?[\d;:]*[cRnx]|\[[?]?[\d;:]*\$y|\][^\x07\x1b]*(?:\x07|\x1b\\)|P[^\x1b]*\x1b\\)/g;

function terminalBezOdpowiedzi(bajty) {
  const tekst = new TextDecoder().decode(bajty);
  const reszta = tekst.replace(TERMINAL_ODPOWIEDZI, "");
  return reszta === tekst ? bajty : new TextEncoder().encode(reszta);
}

function terminalWejscie(ts, wejscie) {
  // Na czas przetwarzania powtórki odpowiedzi xterm.js na zapytania z odtwarzanego ekranu nie trafiają do powłoki jako wpisany tekst; znaki użytkownika przechodzą.
  const bajty = ts.wstrzymany > 0 ? terminalBezOdpowiedzi(wejscie) : wejscie;
  if (ts.zakonczony || !bajty.length) return;
  // Ctrl+C porzuca niewysłaną resztę wklejenia, żeby znak przerwania nie czekał za nią w kolejce.
  if (bajty.includes(3) && ts.oczekujace.length) ts.oczekujace = new Uint8Array(0);
  if (ts.oczekujace.length + bajty.length > TERMINAL_OCZEKUJACE_B) {
    powiadom("Za dużo znaków czeka na wysłanie do terminala. Poczekaj chwilę i spróbuj jeszcze raz.", "blad");
    return;
  }
  const razem = new Uint8Array(ts.oczekujace.length + bajty.length);
  razem.set(ts.oczekujace);
  razem.set(bajty, ts.oczekujace.length);
  ts.oczekujace = razem;
  terminalWysylaj(ts);
}

function terminalPrzyjeteWejscie(ts, przyjete, wyslano) {
  const nowe = Number.isFinite(przyjete) ? Math.max(przyjete - ts.wyslane, 0) : wyslano;
  const zdjete = Math.min(nowe, ts.oczekujace.length);
  ts.wyslane += zdjete;
  ts.oczekujace = ts.oczekujace.slice(zdjete);
}

async function terminalWysylaj(ts) {
  if (ts.wysylanie) return;
  ts.wysylanie = true;
  let przerwa = TERMINAL_PRZERWA_MIN_MS;
  try {
    while (ts.oczekujace.length && !ts.zakonczony && !ts.usuniety) {
      if (!ts.id || !ts.zsynchronizowany) return;
      const paczka = ts.oczekujace.subarray(0, TERMINAL_PACZKA_B);
      const r = await zadanieJson(app.adres, "/api/terminal/wejscie", { metoda: "POST", cialo: { id: ts.id, o: ts.wyslane, d: terminalBase64ZBajtow(paczka) }, limit: 15000 });
      if (r.siec && r.dane && r.dane.ok === true) {
        terminalPrzyjeteWejscie(ts, r.dane.przyjete, paczka.length);
        przerwa = TERMINAL_PRZERWA_MIN_MS;
      } else if (r.siec && r.dane && r.dane.kod === "terminal-zajety") {
        terminalPrzyjeteWejscie(ts, r.dane.przyjete, 0);
        await terminalPoczekaj(przerwa);
        przerwa = Math.min(przerwa * 2, TERMINAL_PRZERWA_MAKS_MS);
      } else if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") {
        wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
        return;
      } else if (r.siec && r.dane && ["terminal-nieznany", "terminal-zamkniety"].includes(r.dane.kod)) {
        ts.oczekujace = new Uint8Array(0);
        return;
      } else if (r.siec && r.dane && r.dane.kod === "zle-zadanie") {
        ts.oczekujace = new Uint8Array(0);
        powiadom(r.dane.komunikat || "Terminal nie przyjął wpisanych znaków.", "blad");
        return;
      } else {
        await terminalPoczekaj(przerwa);
        przerwa = Math.min(przerwa * 2, TERMINAL_PRZERWA_MAKS_MS);
      }
    }
  } finally {
    ts.wysylanie = false;
  }
}

function terminalRozmiar(ts, kolumny, wiersze) {
  clearTimeout(ts.czasRozmiaru);
  ts.czasRozmiaru = setTimeout(() => {
    if (!ts.id || ts.zakonczony || ts.usuniety) return;
    zadanieJson(app.adres, "/api/terminal/rozmiar", { metoda: "POST", cialo: { id: ts.id, kolumny, wiersze }, limit: CZAS.limitStan });
  }, TERMINAL_OPOZNIENIE_ROZMIARU_MS);
}

export async function terminalZamknijNaZyczenie(ts) {
  if (!ts.id || ts.zakonczony) return;
  const r = await zadanieJson(app.adres, "/api/terminal/zamknij", { metoda: "POST", cialo: { id: ts.id }, limit: CZAS.limitStan });
  if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") { wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]); return; }
  setTimeout(() => { if (!ts.zakonczony) terminalZakoncz(ts, "Terminal został zamknięty."); }, 3000);
}

function terminalZwolnij(ts) {
  ts.usuniety = true;
  clearTimeout(ts.czasRozmiaru);
  if (ts.kontroler) ts.kontroler.abort();
  if (ts.instancja) ts.instancja.zniszcz();
  TERMINALE.mapa.delete(ts.serwer);
  terminalZapamietaj();
}

/* Cytowanie tekstu do wiersza poleceń powłoki (używa go terminal i samouczek, który jest w pakiecie na żądanie). */
export function terminalCytuj(tekst) {
  if (typeof tekst !== "string" || !tekst || /[\u0000-\u001f\u007f]/.test(tekst)) return null;
  return /^[A-Za-z0-9_.@:/+=,%-]+$/.test(tekst) ? tekst : "'" + tekst.replace(/'/g, "'\\''") + "'";
}

export function terminalNowy(serwer) {
  const ts = terminalSerwera(serwer);
  if (ts) terminalZwolnij(ts);
  odswiezWidok();
}

/* Odnośnik „Otwórz w terminalu” (?katalog=), gdy terminal serwera już działa: zamiast wpisywać cokolwiek do działającego programu strona
   proponuje wstawienie polecenia cd (bez Entera) albo nowy terminal w tym katalogu. */
export function terminalInnyKatalog(t, ts) {
  const katalog = t.parametry && t.parametry.katalog;
  if (!katalog || katalog === ts.katalog || !ts.id || ts.zakonczony) return null;
  const cytat = terminalCytuj(katalog);
  return komunikat("info", "Terminal tego serwera już działa" + (ts.katalog ? " w katalogu " + ts.katalog : "") + ". Odnośnik prowadzi do katalogu " + katalog + ".",
    h("p", { klasa: "button-rzad", klucz: "terminal|inny-katalog" },
      cytat ? h("button", { type: "button", klasa: "button button-maly", disabled: terminalDziala(ts) ? null : true, opis: "Wstawia do terminala polecenie przejścia do katalogu. Uruchomisz je klawiszem Enter.",
        onclick: () => { zmienParametryAdresu({ katalog: null }); terminalWstaw(ts, "cd -- " + cytat); odswiezWidok(); } }, "Wstaw polecenie cd") : null,
      h("button", { type: "button", klasa: "button button-obrys button-maly", opis: "Kończy obecną powłokę razem z jej programami i otwiera nową w katalogu " + katalog + ".",
        onclick: () => terminalOtworzWKatalogu(ts) }, "Zamknij obecny i otwórz w tym katalogu"),
      h("button", { type: "button", klasa: "action-link", onclick: () => { zmienParametryAdresu({ katalog: null }); odswiezWidok(); } }, "Zostań w obecnym")));
}

async function terminalOtworzWKatalogu(ts) {
  if (ts.id && !ts.zakonczony) await zadanieJson(app.adres, "/api/terminal/zamknij", { metoda: "POST", cialo: { id: ts.id }, limit: CZAS.limitStan });
  terminalNowy(ts.serwer);
}

export function terminalPoWylogowaniu() {
  for (const ts of Array.from(TERMINALE.mapa.values())) terminalZwolnij(ts);
  try { window.sessionStorage.removeItem(KLUCZ_PAMIECI_TERMINALI); } catch (_) { /* brak pamięci karty */ }
}

export function terminalWstaw(ts, polecenie) {
  if (!terminalDziala(ts)) return;
  ts.instancja.wklejTekst(polecenie);
  ts.instancja.fokus();
}

export async function terminalKopiuj(ts) {
  if (!ts.instancja) return;
  if (await ts.instancja.kopiuj()) powiadom("Skopiowano zaznaczony tekst.", "ok");
  else powiadom("Nic nie jest zaznaczone albo przeglądarka nie pozwoliła skopiować. Zaznacz tekst myszą i użyj Ctrl+Shift+C.", "blad");
  ts.instancja.fokus();
}

export async function terminalWklej(ts) {
  if (!terminalDziala(ts)) return;
  if (!(await ts.instancja.wklej())) powiadom("Przeglądarka nie pozwala odczytać schowka. Wklej skrótem Ctrl+Shift+V.", "blad");
  ts.instancja.fokus();
}
