import { app } from "../../wspolne/stale.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";

/* ---------- Platformy: pobieranie danych z API `/api/platforms/*` (tylko odczyt) ----------
   Każdy zasób (lista, szczegóły jednej platformy, usługi firmy) ma własny wpis z ostatnią odpowiedzią i czasem pobrania. Widok rysuje to, co jest, a odczyt
   rusza po wejściu na stronę i po upływie okresu odświeżania; ⟳ w nagłówku wymusza go od razu. */
export const PLATFORM_REFRESH_PERIOD_MS = 30000;
const PLATFORM_READ_LIMIT_MS = 30000;

function newPlatformEntry() {
  return { dane: null, blad: null, kod: null, trwa: false, pobrano: 0 };
}

export const platformStore = { lista: newPlatformEntry(), uslugi: newPlatformEntry(), szczegoly: new Map() };

export function platformDetailEntry(id) {
  if (!platformStore.szczegoly.has(id)) platformStore.szczegoly.set(id, newPlatformEntry());
  return platformStore.szczegoly.get(id);
}

export function platformsConnected() {
  return app.tryb === "na-zywo" && !!app.sesja && !!app.adres;
}

function platformErrorText(odpowiedz) {
  const blad = bladZOdpowiedzi(odpowiedz);
  if (blad.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  return blad.komunikat + (blad.pomoc ? " " + blad.pomoc : "");
}

export async function fetchPlatformResource(wpis, sciezka, wymus) {
  if (wpis.trwa || !platformsConnected()) return;
  if (!wymus && wpis.pobrano && Date.now() - wpis.pobrano < PLATFORM_REFRESH_PERIOD_MS) return;
  wpis.trwa = true;
  const odpowiedz = await zadanieJson(app.adres, sciezka, { limit: PLATFORM_READ_LIMIT_MS });
  wpis.trwa = false;
  wpis.pobrano = Date.now();
  if (odpowiedz.siec && odpowiedz.dane && odpowiedz.dane.ok === true) Object.assign(wpis, { dane: odpowiedz.dane, blad: null, kod: null });
  else Object.assign(wpis, { blad: platformErrorText(odpowiedz), kod: (odpowiedz.dane && odpowiedz.dane.kod) || null });
  odswiezWidok();
}

/* Odczyt zaplanowany po narysowaniu widoku: rysowanie nie wywołuje sieci wprost, a wpis chroni przed równoległym drugim żądaniem. */
export function schedulePlatformRead(wpis, sciezka) {
  if (!platformsConnected() || wpis.trwa) return;
  if (wpis.pobrano && Date.now() - wpis.pobrano < PLATFORM_REFRESH_PERIOD_MS) return;
  setTimeout(() => fetchPlatformResource(wpis, sciezka, false), 0);
}

export function platformsListPath() { return "/api/platforms/list"; }

export function companyServicesPath() { return "/api/platforms/services"; }

export function platformDetailPath(id) { return "/api/platforms/detail?id=" + encodeURIComponent(id); }
