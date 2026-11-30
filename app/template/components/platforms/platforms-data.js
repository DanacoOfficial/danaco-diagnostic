// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { zadanieJson } from "../../common/communication.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../repair-window/repair-window.js";
import { wylogujLokalnie } from "../login/login.js";
import { keyedResource } from "../visits/visits-resources.js";

/* ---------- Platformy: pobieranie danych z API `/api/platforms/*` (tylko odczyt) ----------
   Każdy odczyt (lista, szczegóły jednej platformy, usługi firmy) to `Resource` na klucz (`visits-resources.js`): pierwsze wejście i odczyt starszy niż okres odświeżania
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
