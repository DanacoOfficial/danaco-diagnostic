import { app } from "./stale.js";
import { zadanieJson } from "./komunikacja.js";
import { odswiezWidok } from "./rysowanie-widoku.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../komponenty/okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../komponenty/logowanie/logowanie.js";

/* ---------- Danaco Config: odczyty edytorów instrukcji, narzędzi Danaco, polityki serwera, nowego miejsca, historii i publikacji ---------- */
const LIMIT_ODCZYTU_MS = 30000;
const LIMIT_PODGLADU_MS = 400000;
const pamiecZasobow = new Map();

function polaczonyZasoby() {
  return !!app.sesja && app.tryb === "na-zywo" && !!app.adres;
}

/* Wpis pamięci odczytu: `{dane, blad, kod, trwa, pobrano}`; klucz wskazuje odczyt (adres z parametrami). */
export function wpisZasobu(sciezka) {
  if (!pamiecZasobow.has(sciezka)) pamiecZasobow.set(sciezka, { dane: null, blad: null, kod: null, trwa: false, pobrano: 0 });
  return pamiecZasobow.get(sciezka);
}

function opisBledu(r) {
  const b = bladZOdpowiedzi(r);
  if (b.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  return { blad: b.komunikat + (b.pomoc ? " " + b.pomoc : ""), kod: b.kod || null };
}

/* Odczyt `sciezka` (adres z parametrami); powtórne wywołania bez `wymus` nie pobierają danych drugi raz. */
export async function pobierzZasob(sciezka, wymus) {
  const wpis = wpisZasobu(sciezka);
  if (wpis.trwa || (!wymus && wpis.pobrano) || !polaczonyZasoby()) return;
  wpis.trwa = true;
  const r = await zadanieJson(app.adres, sciezka, { limit: LIMIT_ODCZYTU_MS });
  wpis.trwa = false;
  wpis.pobrano = Date.now();
  if (r.siec && r.dane && r.dane.ok === true) Object.assign(wpis, { dane: r.dane, blad: null, kod: null });
  else Object.assign(wpis, opisBledu(r));
  odswiezWidok();
}

/* Po zapisie, cofnięciu albo wdrożeniu wszystkie odczyty edytorów są nieaktualne. */
export function uniewaznijZasoby() {
  for (const wpis of pamiecZasobow.values()) wpis.pobrano = 0;
  odswiezWidok();
}

/* Podgląd zmiany: usługa buduje zmianę, sprawdza ją kopią próbną i zapisuje propozycję; niczego nie zapisuje w repozytorium. */
export async function podgladZasobu(cialo) {
  const r = await zadanieJson(app.adres, "/api/danaco-config/podglad-zasobu", { metoda: "POST", cialo, limit: LIMIT_PODGLADU_MS });
  if (r.siec && r.dane && r.dane.ok === true) return { ok: true, dane: r.dane };
  const b = opisBledu(r);
  return { ok: false, blad: b.blad, kod: b.kod };
}
