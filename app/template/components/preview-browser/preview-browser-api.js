// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { describeServiceError } from "../../common/service-error.js";

/* ---------- Przeglądarka: klient API `/api/preview-browser/…` z wymiennym transportem ----------
   Transport to obiekt `{ request(path, { method, body, timeoutMs }) }`; zwraca obietnicę `{ network, timeout, status, data }`. Strona podaje transport HTTP usługi,
   a testy w Node mock w pamięci. Poświadczeń basic-auth strona nigdy nie widzi: dokłada je proxy po stronie serwera. */
const PREVIEW_TIMEOUT_MS = 20000;
const PREVIEW_SHOT_TIMEOUT_MS = 75000;

const PREVIEW_ERRORS = {
  "sesja-wygasla": "Sesja wygasła. Zaloguj się ponownie.",
  "brak-dostepu": "Przeglądarka jest dostępna tylko dla administratora.",
  "cel-niedozwolony": "Ten adres nie jest na liście adresów Danaco (konfiguracja Caddy obu serwerów), więc nie można go otworzyć w podglądzie.",
  "adres-niepoprawny": "Adres jest niepoprawny. Podaj adres strony Danaco zaczynający się od https://.",
  "brak-agenta": "Zrzut wymaga przeglądarki na danaco-nexus, a ten serwer nie ma do niej dostępu.",
  "narzedzie-niedostepne": "Na danaco-nexus brakuje przeglądarki potrzebnej do zrzutu.",
  "serwer-niedostepny": "Nie udało się połączyć z serwerem strony albo z danaco-nexus.",
  "limit-czasu": "Strona nie odpowiedziała na czas.",
  "terminal-limit": "Trwa zbyt wiele podglądów naraz. Spróbuj za chwilę.",
  "za-duzy": "Odpowiedź strony jest za duża na podgląd.",
  "bilet-niewazny": "Bilet podglądu wygasł. Odśwież podgląd.",
};

const PREVIEW_ERROR_OPTIONS = { codes: PREVIEW_ERRORS, tableFirst: true, notFound: "Usługa diagnostyki nie ma jeszcze modułu Przeglądarka." };

export const previewError = (response) => describeServiceError(response, PREVIEW_ERROR_OPTIONS);

function previewResult(response) {
  const good = response && response.network && response.status >= 200 && response.status < 300 && response.data && typeof response.data === "object" && response.data.ok === true;
  return good ? { ok: true, data: response.data } : { ok: false, error: previewError(response) };
}

export function previewApiClient(transport) {
  const get = (path) => transport.request(path, { method: "GET", timeoutMs: PREVIEW_TIMEOUT_MS }).then(previewResult);
  const post = (path, body, timeoutMs) => transport.request(path, { method: "POST", body, timeoutMs: timeoutMs || PREVIEW_TIMEOUT_MS }).then(previewResult);
  return {
    targets: () => get("/api/preview-browser/targets"),
    ticket: (url) => post("/api/preview-browser/ticket", { url }),
    probe: (url) => post("/api/preview-browser/probe", { url }),
    screenshot: (url, width) => post("/api/preview-browser/screenshot", { url, width }, PREVIEW_SHOT_TIMEOUT_MS),
  };
}
