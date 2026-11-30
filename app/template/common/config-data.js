// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "./stale.js";
import { zadanieJson } from "./communication.js";
import { odswiezWidok } from "./view-rendering.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../components/repair-window/repair-window.js";
import { wylogujLokalnie } from "../components/login/login.js";
import { serviceConnected } from "./service-connection.js";

/* ---------- Danaco Config: odczyty z usługi i pamięć podręczna widoków ---------- */
const LIMIT_RAPORTU_MS = 100000;

const LIMIT_ODCZYTU_CONFIG_MS = 20000;

const ODSWIEZANIE_RAPORTU_MS = 60000;

const KROK_HISTORII = 30;

function pustyWpisConfig() {
  return { dane: null, blad: null, kod: null, trwa: false, pobrano: 0 };
}

const pamiec = { raport: pustyWpisConfig(), katalog: pustyWpisConfig(), miejsca: new Map(), historia: { ...pustyWpisConfig(), zmiany: [], dalej: null, miejsce: null, trwaDalej: false }, zmiany: new Map(), numerHistorii: 0 };

export function raportConfig() {
  return pamiec.raport;
}

export function katalogConfig() {
  return pamiec.katalog;
}

export function miejsceConfig(identyfikator) {
  if (!pamiec.miejsca.has(identyfikator)) pamiec.miejsca.set(identyfikator, pustyWpisConfig());
  return pamiec.miejsca.get(identyfikator);
}

export function historiaConfig() {
  return pamiec.historia;
}

export function zmianaConfig(commit) {
  if (!pamiec.zmiany.has(commit)) pamiec.zmiany.set(commit, pustyWpisConfig());
  return pamiec.zmiany.get(commit);
}

function zapiszOdpowiedz(wpis, r) {
  wpis.trwa = false;
  wpis.pobrano = Date.now();
  if (r.siec && r.dane && r.dane.ok === true) {
    wpis.dane = r.dane;
    wpis.blad = null;
    wpis.kod = null;
    return true;
  }
  const b = bladZOdpowiedzi(r);
  wpis.blad = b.komunikat + (b.pomoc ? " " + b.pomoc : "");
  wpis.kod = b.kod || null;
  if (wpis.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  return false;
}

async function wczytaj(wpis, sciezka, limit) {
  if (wpis.trwa || !serviceConnected()) return;
  wpis.trwa = true;
  const r = await zadanieJson(app.adres, sciezka, { limit });
  zapiszOdpowiedz(wpis, r);
  odswiezWidok();
}

export function pobierzRaport(wymus) {
  const w = pamiec.raport;
  if (w.trwa || (!wymus && w.pobrano && Date.now() - w.pobrano < ODSWIEZANIE_RAPORTU_MS)) return;
  wczytaj(w, "/api/danaco-config/raport", LIMIT_RAPORTU_MS);
}

/* Po błędzie odczytu katalog nie jest pobierany ponownie przy kolejnych rysowaniach widoku; ponowienie wyłącznie z `wymus` (przycisk „Spróbuj ponownie”). */
export function pobierzKatalog(wymus) {
  const w = pamiec.katalog;
  if (w.trwa || (!wymus && w.pobrano)) return;
  wczytaj(w, "/api/danaco-config/katalog", LIMIT_ODCZYTU_CONFIG_MS);
}

export function pobierzMiejsce(identyfikator, wymus) {
  const w = miejsceConfig(identyfikator);
  if (w.trwa || (!wymus && w.pobrano)) return;
  wczytaj(w, "/api/danaco-config/miejsce?id=" + encodeURIComponent(identyfikator), LIMIT_ODCZYTU_CONFIG_MS);
}

export function pobierzZmiane(commit) {
  const w = zmianaConfig(commit);
  if (w.trwa || w.pobrano) return;
  wczytaj(w, "/api/danaco-config/zmiana?commit=" + encodeURIComponent(commit), LIMIT_ODCZYTU_CONFIG_MS);
}

/* Ostatnie żądanie wygrywa: odpowiedź starszego żądania (inny filtr miejsca albo ponowienie) nie zmienia pamięci. */
export function pobierzHistorie(miejsce, wymus) {
  const h0 = pamiec.historia;
  const cel = miejsce || null;
  if (!wymus && h0.miejsce === cel && (h0.trwa || h0.pobrano)) return;
  if (h0.miejsce !== cel) Object.assign(h0, { zmiany: [], dalej: null, dane: null, blad: null, kod: null, pobrano: 0, miejsce: cel });
  const numer = ++pamiec.numerHistorii;
  h0.trwa = true;
  h0.trwaDalej = false;
  const zapytanie = "?limit=" + KROK_HISTORII + (cel ? "&miejsce=" + encodeURIComponent(cel) : "");
  zadanieJson(app.adres, "/api/danaco-config/historia" + zapytanie, { limit: LIMIT_ODCZYTU_CONFIG_MS }).then((r) => {
    if (numer !== pamiec.numerHistorii) return;
    if (zapiszOdpowiedz(h0, r)) {
      h0.zmiany = r.dane.zmiany || [];
      h0.dalej = r.dane.dalej || null;
    }
    odswiezWidok();
  });
}

export async function pobierzDalejHistorii() {
  const h0 = pamiec.historia;
  if (h0.trwa || h0.trwaDalej || !h0.dalej) return;
  const numer = pamiec.numerHistorii;
  h0.trwaDalej = true;
  odswiezWidok();
  const zapytanie = "?limit=" + KROK_HISTORII + "&po=" + encodeURIComponent(h0.dalej) + (h0.miejsce ? "&miejsce=" + encodeURIComponent(h0.miejsce) : "");
  const r = await zadanieJson(app.adres, "/api/danaco-config/historia" + zapytanie, { limit: LIMIT_ODCZYTU_CONFIG_MS });
  if (numer !== pamiec.numerHistorii) return;
  h0.trwaDalej = false;
  if (r.siec && r.dane && r.dane.ok === true) {
    h0.zmiany = h0.zmiany.concat(r.dane.zmiany || []);
    h0.dalej = r.dane.dalej || null;
    h0.blad = null;
  } else {
    h0.blad = bladZOdpowiedzi(r).komunikat;
  }
  odswiezWidok();
}

/* Podgląd zmiany: przygotowuje propozycję, niczego nie zapisuje w repozytorium. */
export async function przygotujPodglad(cialo) {
  const r = await zadanieJson(app.adres, "/api/danaco-config/podglad", { metoda: "POST", cialo, limit: LIMIT_RAPORTU_MS });
  if (r.siec && r.dane && r.dane.ok === true) return { ok: true, dane: r.dane };
  const b = bladZOdpowiedzi(r);
  if (b.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  return { ok: false, blad: b.komunikat + (b.pomoc ? " " + b.pomoc : ""), kod: b.kod || null };
}

/* Po zapisie, cofnięciu, wdrożeniu albo zmianie wersji wszystko, co widok pamięta o konfiguracji, jest nieaktualne. */
export function uniewaznijDaneConfig() {
  pamiec.raport.pobrano = 0;
  pamiec.miejsca.clear();
  pamiec.zmiany.clear();
  pamiec.historia.pobrano = 0;
  pamiec.numerHistorii += 1;
  Object.assign(pamiec.historia, { trwa: false, trwaDalej: false });
  odswiezWidok();
}

export function pobierzDaneConfig(t) {
  if (!t || !serviceConnected() || typeof t.widok !== "string" || !t.widok.startsWith("danaco-config")) return;
  pobierzRaport(false);
  if (t.widok === "danaco-config-miejsce") {
    pobierzMiejsce(t.id, false);
    pobierzKatalog(false);
  }
  if (t.widok === "danaco-config-edycja") {
    pobierzMiejsce(t.id, false);
    pobierzKatalog(false);
  }
  if (t.widok === "danaco-config" && t.karta === "historia") pobierzHistorie(null, false);
}
