// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Opis błędu odpowiedzi usługi diagnostyki ----------
   Wspólny szkielet funkcji `cloudError`, `printerError`, `scannerError`, `previewError`, `projectsError`, `salesError`: brak sieci → limit czasu → kod i komunikat z odpowiedzi →
   status HTTP → odpowiedź nierozumiana. Odpowiedź ma kształt klienta API `{ network, timeout, status, data }` (starszy kształt `{ siec, przerwane, status, dane }` też jest przyjmowany).
   Wynik: `{ code, text }`; tekst jest po polsku i nadaje się do pokazania użytkownikowi.

   `describeServiceError(response, options)`, opcje (wszystkie nieobowiązkowe):
   - `codes`: tablica komunikatów `{ kod: "tekst" }` dla kodów, które strona opisuje po swojemu;
   - `tableFirst`: gdy `true`, tablica `codes` wygrywa z komunikatem usługi (domyślnie wygrywa `komunikat` z odpowiedzi);
   - `codeKeys`: pola odpowiedzi z kodem, w kolejności (domyślnie `["kod"]`; drukarka i skaner: `["error", "kod"]`);
   - `extraMessageKeys`: dodatkowe pola z tekstem, sprawdzane po tablicy i `komunikat` (drukarka i skaner: `["message"]`);
   - `statusCodes`: `{ status: kod }` — status HTTP bez kodu w odpowiedzi daje tekst z `codes` (drukarka: `{ 503: "printer_unavailable", 501: "not_implemented" }`);
   - `notFound`: tekst dla HTTP 404 (usługa nie ma jeszcze tej funkcji), kod `not_found`. */
export const SERVICE_ERROR_TEXTS = {
  noTime: "Usługa diagnostyki nie odpowiedziała na czas.",
  noConnection: "Nie udało się połączyć z usługą diagnostyki.",
  notFound: "Usługa diagnostyki nie ma tej funkcji.",
  unexpected: "Usługa diagnostyki zwróciła odpowiedź, której strona nie rozumie",
};

function serviceText(value) {
  return typeof value === "string" && value ? value : null;
}

function serviceField(data, keys) {
  for (const key of keys) {
    const value = serviceText(data[key]);
    if (value) return value;
  }
  return null;
}

export function describeServiceError(response, options = {}) {
  const network = response && (response.network !== undefined ? response.network : response.siec);
  if (!network) {
    const timeout = response && (response.timeout !== undefined ? response.timeout : response.przerwane);
    return { code: "network", text: timeout ? SERVICE_ERROR_TEXTS.noTime : SERVICE_ERROR_TEXTS.noConnection };
  }
  const raw = response.data !== undefined ? response.data : response.dane;
  const data = raw && typeof raw === "object" && !Array.isArray(raw) ? raw : {};
  const codes = options.codes || {};
  const code = serviceField(data, options.codeKeys || ["kod"]);
  const fromTable = code && Object.prototype.hasOwnProperty.call(codes, code) ? { code, text: codes[code] } : null;
  const message = serviceText(data.komunikat);
  const fromMessage = message ? { code: code || "service", text: message } : null;
  const first = options.tableFirst ? fromTable || fromMessage : fromMessage || fromTable;
  if (first) return first;
  const extra = serviceField(data, options.extraMessageKeys || []);
  if (extra) return { code: code || "service", text: extra };
  const statusCode = options.statusCodes ? options.statusCodes[response.status] : null;
  if (statusCode && Object.prototype.hasOwnProperty.call(codes, statusCode)) return { code: statusCode, text: codes[statusCode] };
  if (response.status === 404) return { code: "not_found", text: options.notFound || SERVICE_ERROR_TEXTS.notFound };
  return { code: code || "unexpected", text: SERVICE_ERROR_TEXTS.unexpected + " (HTTP " + response.status + ")." };
}
