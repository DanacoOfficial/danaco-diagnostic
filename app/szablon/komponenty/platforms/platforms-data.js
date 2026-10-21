import { app } from "../../wspolne/stale.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { keyedResource } from "../odwiedziny/odwiedziny-zasoby.js";

/* ---------- Platformy: pobieranie danych z API `/api/platforms/*` (tylko odczyt) ----------
   Każdy odczyt (lista, szczegóły jednej platformy, usługi firmy) to `Resource` na klucz (`odwiedziny-zasoby.js`): pierwsze wejście i odczyt starszy niż okres odświeżania
   ruszają po narysowaniu widoku, ⟳ w nagłówku pobiera od nowa, a błąd ma „Spróbuj ponownie” i zostawia stare dane. */
export const PLATFORM_REFRESH_PERIOD_MS = 30000;

const PLATFORM_READ_LIMIT_MS = 30000;

function platformError(odpowiedz) {
  const blad = bladZOdpowiedzi(odpowiedz);
  if (blad.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  const error = new Error(blad.komunikat + (blad.pomoc ? " " + blad.pomoc : ""));
  error.code = blad.kod || null;
  return error;
}

export function fetchPlatformData(sciezka) {
  return zadanieJson(app.adres, sciezka, { limit: PLATFORM_READ_LIMIT_MS }).then((odpowiedz) => {
    if (odpowiedz.siec && odpowiedz.dane && odpowiedz.dane.ok === true) return odpowiedz.dane;
    throw platformError(odpowiedz);
  });
}

export function platformResource(klucz, sciezka) {
  return keyedResource("platformy|" + klucz, () => fetchPlatformData(sciezka), { maxAgeMs: PLATFORM_REFRESH_PERIOD_MS });
}

export function platformsListPath() { return "/api/platforms/list"; }

export function companyServicesPath() { return "/api/platforms/services"; }

export function platformDetailPath(id) { return "/api/platforms/detail?id=" + encodeURIComponent(id); }
