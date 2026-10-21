import { app } from "../../wspolne/stale.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";

/* ---------- Platformy: pobieranie danych z API `/api/platforms/*` (tylko odczyt) ----------
   Każdy zasób (lista, szczegóły jednej platformy, usługi firmy) ma własny wpis z ostatnią odpowiedzią i czasem pobrania. Widok rysuje to, co jest, a odczyt
   rusza po wejściu na stronę i po upływie okresu odświeżania; ⟳ w nagłówku wymusza go od razu. */
export const OKRES_ODSWIEZANIA_PLATFORM_MS = 30000;
const LIMIT_ODCZYTU_PLATFORM_MS = 30000;

function nowyWpisPlatform() {
  return { dane: null, blad: null, kod: null, trwa: false, pobrano: 0 };
}

export const stanPlatform = { lista: nowyWpisPlatform(), uslugi: nowyWpisPlatform(), szczegoly: new Map() };

export function wpisSzczegolowPlatformy(id) {
  if (!stanPlatform.szczegoly.has(id)) stanPlatform.szczegoly.set(id, nowyWpisPlatform());
  return stanPlatform.szczegoly.get(id);
}

export function polaczonyPlatformy() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

function opisBleduPlatform(odpowiedz) {
  const blad = bladZOdpowiedzi(odpowiedz);
  if (blad.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  return blad.komunikat + (blad.pomoc ? " " + blad.pomoc : "");
}

export async function pobierzZasobPlatform(wpis, sciezka, wymus) {
  if (wpis.trwa || !polaczonyPlatformy()) return;
  if (!wymus && wpis.pobrano && Date.now() - wpis.pobrano < OKRES_ODSWIEZANIA_PLATFORM_MS) return;
  wpis.trwa = true;
  const odpowiedz = await zadanieJson(app.adres, sciezka, { limit: LIMIT_ODCZYTU_PLATFORM_MS });
  wpis.trwa = false;
  wpis.pobrano = Date.now();
  if (odpowiedz.siec && odpowiedz.dane && odpowiedz.dane.ok === true) Object.assign(wpis, { dane: odpowiedz.dane, blad: null, kod: null });
  else Object.assign(wpis, { blad: opisBleduPlatform(odpowiedz), kod: (odpowiedz.dane && odpowiedz.dane.kod) || null });
  odswiezWidok();
}

/* Odczyt zaplanowany po narysowaniu widoku: rysowanie nie wywołuje sieci wprost, a wpis chroni przed równoległym drugim żądaniem. */
export function zaplanujOdczytPlatform(wpis, sciezka) {
  if (!polaczonyPlatformy() || wpis.trwa) return;
  if (wpis.pobrano && Date.now() - wpis.pobrano < OKRES_ODSWIEZANIA_PLATFORM_MS) return;
  setTimeout(() => pobierzZasobPlatform(wpis, sciezka, false), 0);
}

export function sciezkaListyPlatform() { return "/api/platforms/list"; }

export function sciezkaUslugFirmy() { return "/api/platforms/services"; }

export function sciezkaSzczegolowPlatformy(id) { return "/api/platforms/detail?id=" + encodeURIComponent(id); }
