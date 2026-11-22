// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { CZAS, app } from "./stale.js";
import { pobierz, tablica } from "./formatting.js";
import { id } from "./dom-tree.js";
import { sprawdzWersjeProgramu } from "../components/new-version/new-version.js";
import { zaproponujPowiadomienia } from "../components/notifications-proposal/notifications-proposal.js";
import { odnowPowiadomieniaPoCichu } from "../components/phone/phone.js";
import { odswiezWidok } from "./view-rendering.js";
import { rysujStopke } from "../components/footer/footer.js";
import { KOMUNIKATY_BLEDOW } from "../components/repair-window/repair-window.js";
import { rysujLogowanie, uzyjBiletu, wylogujLokalnie } from "../components/login/login.js";
import { rysujPolaczenie } from "../components/connection-state/connection-state.js";
import { rysujBaner } from "../components/banner/banner.js";

/* ---------- Komunikacja z usługą diagnostyki ---------- */
export function naglowkiZadania(o) {
  const naglowki = {};
  if (o.cialo) naglowki["Content-Type"] = "application/json";
  const sesja = o.sesja === undefined ? app.sesja : o.sesja;
  if (sesja) naglowki.Authorization = "Bearer " + sesja;
  return naglowki;
}

export async function zadanieJson(adres, sciezka, opcje) {
  const o = opcje || {};
  const kontroler = new AbortController();
  const zegar = setTimeout(() => kontroler.abort(), o.limit || CZAS.limitStan);
  try {
    const odp = await fetch(adres + sciezka, {
      method: o.metoda || "GET",
      headers: naglowkiZadania(o),
      body: o.cialo ? JSON.stringify(o.cialo) : undefined,
      cache: "no-store",
      credentials: "omit",
      referrerPolicy: "no-referrer",
      signal: kontroler.signal,
    });
    const tekst = await odp.text();
    let dane = null;
    try { dane = JSON.parse(tekst); } catch (_) { dane = null; }
    return { status: odp.status, dane, siec: true, przerwane: false };
  } catch (blad) {
    return { status: 0, dane: null, siec: false, przerwane: blad && blad.name === "AbortError" };
  } finally {
    clearTimeout(zegar);
  }
}

export function normalizujAdres(a) {
  if (typeof a !== "string") return null;
  const t = a.trim().replace(/\/+$/, "");
  return /^https?:\/\/[^\s/]+$/i.test(t) ? t : null;
}

function adresyDoSprawdzenia() {
  const lista = [];
  if (location.protocol === "http:" || location.protocol === "https:") lista.push(location.origin);
  // Strona z adresu HTTPS łączy się tylko ze swoim adresem: przeglądarka i tak blokuje adresy http w sieci prywatnej.
  if (location.protocol === "https:") return [location.origin];
  const zrodlo = app.stan || app.stanZPliku;
  for (const a of tablica(zrodlo && zrodlo.adresy_strony)) lista.push(a);
  const widziane = new Set();
  const wynik = [];
  for (const a of lista) {
    const n = normalizujAdres(a);
    if (n && !widziane.has(n)) { widziane.add(n); wynik.push(n); }
  }
  return wynik;
}

async function sprawdzAdres(adres) {
  const start = performance.now();
  const r = await zadanieJson(adres, "/api/zdrowie", { limit: CZAS.limitZdrowie });
  const dobry = r.status === 200 && r.dane && r.dane.ok === true && Number.isFinite(r.dane.wersja_kontraktu);
  let powod = null;
  if (!dobry) powod = r.siec ? "odpowiada, ale nie jest usługą diagnostyki" : (r.przerwane ? "nie odpowiedział na czas" : "nie odpowiada");
  return { adres, ok: dobry, serwer: dobry ? r.dane.serwer : null, opoznienie: Math.round(performance.now() - start), powod };
}

function przejdzDoBraku(powod) {
  const pierwszy = app.tryb !== "brak-polaczenia";
  app.tryb = "brak-polaczenia";
  app.adres = null;
  app.serwerUslugi = null;
  app.bladPolaczenia = powod || null;
  if (pierwszy || !app.stan) odswiezWidok(); else { rysujPolaczenie(); rysujBaner(); rysujStopke(); }
}

async function polacz() {
  const adresy = adresyDoSprawdzenia();
  if (!adresy.length) { przejdzDoBraku("Strona nie zna żadnego adresu usługi diagnostyki."); return false; }
  const wyniki = await Promise.all(adresy.map(sprawdzAdres));
  app.adresySprawdzone = wyniki;
  const dobre = wyniki.filter((w) => w.ok);
  if (!dobre.length) { przejdzDoBraku(null); return false; }
  const akcyjny = pobierz(app.stan || app.stanZPliku, "serwer_akcji");
  const wybrany = dobre.find((w) => w.serwer === akcyjny) || dobre[0];
  app.adres = wybrany.adres;
  app.serwerUslugi = wybrany.serwer;
  if (!app.sesja) {
    if (app.tryb === "ladowanie") app.tryb = "brak-polaczenia";
    if (app.biletResetu) uzyjBiletu(); else rysujLogowanie();
    return false;
  }
  return pobierzStan();
}

/* Procesy zgłoszone przez usługę jako już zakończone: stan drugiego serwera jest migawką starszą o ponad minutę, a procesy pracy
   w tle żyją krócej, więc do następnej migawki strona nie pokazuje ich na listach (Zakończ przy nich nie miałoby czego kończyć). */
const ZAKONCZONE_PROCESY = new Map();
const PAMIEC_ZAKONCZONYCH_MS = 5 * 60 * 1000;

function usunZakonczone(wartosc, serwer) {
  if (Array.isArray(wartosc)) {
    for (let i = wartosc.length - 1; i >= 0; i--) {
      const x = wartosc[i];
      if (x && typeof x === "object" && x.pid !== undefined && x.start !== undefined && ZAKONCZONE_PROCESY.has(serwer + "|" + x.pid + "-" + x.start)) wartosc.splice(i, 1);
      else usunZakonczone(x, serwer);
    }
  } else if (wartosc && typeof wartosc === "object") {
    for (const klucz of Object.keys(wartosc)) usunZakonczone(wartosc[klucz], serwer);
  }
}

export function usunZakonczoneZeStanu(stan) {
  const teraz = Date.now();
  for (const [klucz, czas] of ZAKONCZONE_PROCESY) if (teraz - czas > PAMIEC_ZAKONCZONYCH_MS) ZAKONCZONE_PROCESY.delete(klucz);
  if (!ZAKONCZONE_PROCESY.size || !stan || typeof stan.serwery !== "object" || !stan.serwery) return;
  const serwery = new Set([...ZAKONCZONE_PROCESY.keys()].map((k) => k.split("|")[0]));
  for (const serwer of serwery) if (stan.serwery[serwer]) usunZakonczone(stan.serwery[serwer], serwer);
}

function usunNieZywe(wartosc, zywe) {
  let usunieto = 0;
  if (Array.isArray(wartosc)) {
    for (let i = wartosc.length - 1; i >= 0; i--) {
      const x = wartosc[i];
      if (x && typeof x === "object" && Number.isInteger(x.pid) && typeof x.start === "string" && /^\d+$/.test(x.start) && !zywe.has(x.pid + "-" + x.start)) { wartosc.splice(i, 1); usunieto += 1; }
      else usunieto += usunNieZywe(x, zywe);
    }
  } else if (wartosc && typeof wartosc === "object") {
    for (const klucz of Object.keys(wartosc)) usunieto += usunNieZywe(wartosc[klucz], zywe);
  }
  return usunieto;
}

/* Świeży odczyt procesów serwera (`procesy-zywe`) jest wzorcem: z migawki stanu znikają wszystkie procesy, których już nie ma, nie tylko ten kliknięty. */
export function zachowajTylkoZywe(serwer, zywe) {
  const stan = app.stan && app.stan.serwery ? app.stan.serwery[serwer] : null;
  if (!stan || !Array.isArray(zywe) || !zywe.length) return false;
  const zbior = new Set(zywe.map((p) => p[0] + "-" + p[1]));
  return usunNieZywe(stan, zbior) > 0;
}

export function oznaczProcesZakonczony(serwer, pid, start) {
  if (!serwer || pid === undefined || start === undefined) return;
  ZAKONCZONE_PROCESY.set(serwer + "|" + pid + "-" + start, Date.now());
  usunZakonczoneZeStanu(app.stan);
}

async function pobierzStan() {
  if (!app.adres) return polacz();
  const r = await zadanieJson(app.adres, "/api/stan", { limit: CZAS.limitStan });
  if (r.status === 200 && r.dane && typeof r.dane === "object" && r.dane.serwery && typeof r.dane.serwery === "object") {
    app.stan = r.dane;
    usunZakonczoneZeStanu(app.stan);
    app.tryb = "na-zywo";
    app.nieudane = 0;
    app.bladPolaczenia = null;
    app.zrodloStanu = "usluga";
    odswiezWidok();
    return true;
  }
  if (r.siec && r.dane && (r.dane.kod === "sesja-wygasla" || r.dane.kod === "zrodlo-niedozwolone")) {
    wylogujLokalnie(r.dane.kod === "sesja-wygasla" ? KOMUNIKATY_BLEDOW["sesja-wygasla"] : r.dane.komunikat);
    return false;
  }
  app.nieudane += 1;
  if (app.nieudane < CZAS.nieudaneDoUtraty) return false;
  if (r.siec) {
    app.tryb = "blad";
    app.bladPolaczenia = "Usługa diagnostyki odpowiedziała, ale strona nie rozumie jej odpowiedzi.";
    odswiezWidok();
    return false;
  }
  app.nieudane = 0;
  przejdzDoBraku(null);
  return false;
}

function odstepCyklu() {
  if (document.hidden) return CZAS.ukryta;
  if (app.tryb === "na-zywo") return CZAS.odswiezanie;
  if (app.tryb === "ladowanie") return 1500;
  if (app.tryb === "blad") return CZAS.odswiezanie;
  return CZAS.ponowienie;
}

function zaplanujCykl(opoznienie) {
  clearTimeout(app.petla);
  app.petla = setTimeout(cykl, opoznienie);
}

export async function cykl() {
  if (app.cyklTrwa) return;
  app.cyklTrwa = true;
  try {
    if (app.sesja && (app.tryb === "na-zywo" || (app.tryb === "blad" && app.adres))) await pobierzStan();
    else await polacz();
    if (!app.sesja) rysujLogowanie();
    sprawdzWersjeProgramu(false);
    zaproponujPowiadomienia();
    odnowPowiadomieniaPoCichu();
  } finally {
    app.cyklTrwa = false;
    zaplanujCykl(odstepCyklu());
  }
}

export function cyklTeraz() {
  clearTimeout(app.petla);
  return cykl();
}

/* ---------- Uruchomienie ---------- */
export function wczytajStanPoczatkowy() {
  const el = id("stan-poczatkowy");
  if (!el) return null;
  try {
    const dane = JSON.parse(el.textContent);
    return dane && typeof dane === "object" && dane.serwery && typeof dane.serwery === "object" ? dane : null;
  } catch (_) {
    return null;
  }
}
