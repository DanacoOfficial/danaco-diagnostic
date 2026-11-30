// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Dzienniki systemowe: porcje wpisów bez DOM (testy w `tests/js_models/logs-model.test.mjs`) ----------
   Odczyt `dziennik` (`/api/zarzadzanie/odczyt`) przyjmuje `limit` i `offset` zamiast `strona` (nie łączy się z nią), a `before` zamraża koniec przedziału (to samo co `kotwica`):
   kolejne porcje obejmują ten sam przedział, więc nowe wpisy nie przesuwają starszych. Odpowiedź ma `has_more`, `offset`, `limit`, `before` i `total` (liczba trafień tylko
   przy szukaniu tekstu w pełnym odczycie, w pozostałych przypadkach null). Lista sięga 2000 najnowszych wpisów przedziału. Moduł niczego nie importuje; żądania wykonuje
   funkcja podana przez wywołującego (`zapytaniePlikow`: `{ ok, dane }` albo `{ ok: false, blad, kod }`). Pakiet „obszary” skleja moduły w jeden skrypt, więc każda nazwa
   najwyższego poziomu ma przedrostek „logsPortion”/„LOGS_PORTION”. */
export const LOGS_PORTION_URL = "/api/zarzadzanie/odczyt";
export const LOGS_PORTION_READ = "dziennik";
export const LOGS_PORTION_SIZE = 100;
export const LOGS_PORTION_MAX = 500;
export const LOGS_PORTION_REACH = 2000;
export const LOGS_PORTION_TIMEOUT_MS = 100000;

/* Parametry odczytu: ustawienia zakresu (`przedzial`, `poziom`, `jednostka`, `szukaj`, `od`, `do`) bez `strona` i `kotwica`, a do nich `limit`, `offset` i `before`. */
export function logsPortionParams(base, options) {
  const o = options && typeof options === "object" ? options : {};
  const params = {};
  for (const [key, value] of Object.entries(base && typeof base === "object" ? base : {})) {
    if (key === "strona" || key === "kotwica" || key === "limit" || key === "offset" || key === "before" || value === null || value === undefined) continue;
    params[key] = value;
  }
  params.limit = Number.isInteger(o.limit) ? Math.min(LOGS_PORTION_MAX, Math.max(1, o.limit)) : LOGS_PORTION_SIZE;
  if (Number.isInteger(o.offset) && o.offset > 0) params.offset = Math.min(LOGS_PORTION_REACH, o.offset);
  if (typeof o.before === "string" && o.before) params.before = o.before;
  return params;
}

export function logsPortionBody(server, base, options) {
  return { serwer: server, odczyt: LOGS_PORTION_READ, parametry: logsPortionParams(base, options) };
}

export function logsPortionLoaded(data) {
  return data && Array.isArray(data.wpisy) ? data.wpisy.length : 0;
}

/* Czy są jeszcze starsze wpisy do doczytania (pole `has_more`, a dla starszych odpowiedzi `jest_wiecej`). */
export function logsPortionHasMore(data) {
  return !!data && (data.has_more === true || (data.has_more === undefined && data.jest_wiecej === true));
}

/* Odpowiedź usługi z dopisanymi wpisami poprzednich porcji; `loaded` to liczba wpisów na ekranie. */
export function logsPortionMerge(previous, response) {
  const next = response && typeof response === "object" ? response : {};
  const entries = [...(previous && Array.isArray(previous.wpisy) ? previous.wpisy : []), ...(Array.isArray(next.wpisy) ? next.wpisy : [])];
  return Object.assign({}, next, { wpisy: entries, loaded: entries.length });
}

/* „100 najnowszych z 183” (znana liczba trafień), „100 najnowszych” (są starsze wpisy), „Wszystkie: 40” (to cały przedział). */
export function logsPortionText(data) {
  const loaded = logsPortionLoaded(data);
  const total = data && Number.isInteger(data.total) ? data.total : null;
  if (!loaded) return "Brak wpisów";
  if (total === null ? !logsPortionHasMore(data) : loaded >= total) return "Wszystkie: " + loaded;
  const form = loaded === 1 ? "najnowszy" : (loaded % 10 >= 2 && loaded % 10 <= 4 && (loaded % 100 < 12 || loaded % 100 > 14) ? "najnowsze" : "najnowszych");
  return loaded + " " + form + (total === null ? "" : " z " + total);
}

/* Pobranie porcji: pierwszej (`previous` puste) albo kolejnej (offset z liczby wpisów na ekranie, `before` z poprzedniej odpowiedzi). `base` to ustawienia zakresu z formularza;
   po ich zmianie wywołujący przekazuje `previous` puste. Wynik: `{ ok: true, data, fetched }` albo `{ ok: false, error, code }`. Gdy nie ma czego doczytać, żądanie nie jest wysyłane. */
export async function logsPortionLoad(post, server, base, previous, options) {
  const o = options && typeof options === "object" ? options : {};
  const hasPrevious = !!previous && Array.isArray(previous.wpisy);
  if (hasPrevious && !logsPortionHasMore(previous)) return { ok: true, data: previous, fetched: false };
  const offset = hasPrevious ? logsPortionLoaded(previous) : 0;
  const limit = Math.min(Number.isInteger(o.limit) ? o.limit : LOGS_PORTION_SIZE, LOGS_PORTION_REACH - offset); // lista sięga 2000 wpisów, więc ostatnia porcja bywa krótsza
  if (limit < 1) return { ok: true, data: previous, fetched: false };
  const before = hasPrevious ? (previous.before || previous.kotwica || "") : "";
  const result = await post(LOGS_PORTION_URL, logsPortionBody(server, base, { limit, offset, before }), Number.isFinite(o.timeoutMs) ? o.timeoutMs : LOGS_PORTION_TIMEOUT_MS);
  if (!result || !result.ok) return { ok: false, error: (result && result.blad) || "Nie udało się pobrać kolejnych wpisów dziennika.", code: result ? result.kod : undefined };
  return { ok: true, data: logsPortionMerge(hasPrevious ? previous : null, result.dane), fetched: true };
}
