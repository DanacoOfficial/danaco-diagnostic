// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Kosz: porcje listy bez DOM (testy w `tests/js_models/trash-model.test.mjs`) ----------
   Usługa zwraca listę kosza porcjami: żądanie `/api/kosz/lista` z polami `limit` i `offset` daje okno listy ułożonej od najnowszych usunięć, a odpowiedź ma `total`
   (wpisy pasujące do szukania), `has_more`, `offset`, `limit` i `before` (chwila odniesienia: nowsze usunięcia nie przesuwają kolejnych porcji). Bez `limit` i `offset` odpowiedź
   jest taka jak dotąd (cała lista do 5000 wpisów). Moduł niczego nie importuje; żądania wykonuje funkcja podana przez wywołującego (`zapytaniePlikow`: zwraca `{ ok, dane }`
   albo `{ ok: false, blad, kod }`). Pakiet na żądanie „obszary” skleja moduły w jeden skrypt, więc każda nazwa najwyższego poziomu ma przedrostek „trashPortion”/„TRASH_PORTION”. */
export const TRASH_PORTION_URL = "/api/kosz/lista";
export const TRASH_PORTION_SIZE = 100;
export const TRASH_PORTION_MAX = 500;
export const TRASH_PORTION_REACH = 5000;
export const TRASH_PORTION_TIMEOUT_MS = 75000;

/* Treść żądania listy. Bez `limit` lista jest cała (jak dotąd); `offset` poniżej 1 i pusty `before` nie trafiają do żądania. */
export function trashPortionBody(server, options) {
  const o = options && typeof options === "object" ? options : {};
  const body = { serwer: server };
  if (typeof o.search === "string" && o.search) body.szukaj = o.search;
  if (Number.isInteger(o.limit)) body.limit = Math.min(TRASH_PORTION_MAX, Math.max(1, o.limit));
  if (Number.isInteger(o.offset) && o.offset > 0) body.offset = Math.min(TRASH_PORTION_REACH, o.offset);
  if (typeof o.before === "string" && o.before) body.before = o.before;
  return body;
}

export function trashPortionLoaded(data) {
  return data && Array.isArray(data.wpisy) ? data.wpisy.length : 0;
}

/* Czy usługa ma jeszcze wpisy do doczytania (po ostatniej odebranej porcji). */
export function trashPortionHasMore(data) {
  return !!data && data.dostepny !== false && data.has_more === true;
}

/* Odpowiedź usługi z dopisanymi wpisami poprzednich porcji (bez powtórzeń po ścieżce); `loaded` to liczba wpisów na ekranie. */
export function trashPortionMerge(previous, response) {
  const next = response && typeof response === "object" ? response : {};
  const known = new Set();
  const entries = [];
  for (const list of [previous && Array.isArray(previous.wpisy) ? previous.wpisy : [], Array.isArray(next.wpisy) ? next.wpisy : []]) {
    for (const entry of list) {
      if (entry && typeof entry.sciezka === "string") {
        if (known.has(entry.sciezka)) continue;
        known.add(entry.sciezka);
      }
      entries.push(entry);
    }
  }
  return Object.assign({}, next, { wpisy: entries, loaded: entries.length });
}

/* „100 najnowszych z 183”; gdy wszystkie wpisy są na ekranie — „Wszystkie: 7”. */
export function trashPortionText(data) {
  const loaded = trashPortionLoaded(data);
  const total = data && Number.isInteger(data.total) ? data.total : null;
  if (!loaded && !total) return "Brak wpisów";
  const all = total === null ? !trashPortionHasMore(data) : loaded >= total;
  if (all) return "Wszystkie: " + loaded;
  const form = loaded === 1 ? "najnowszy" : (loaded % 10 >= 2 && loaded % 10 <= 4 && (loaded % 100 < 12 || loaded % 100 > 14) ? "najnowsze" : "najnowszych");
  return loaded + " " + form + (total === null ? "" : " z " + total);
}

/* Pobranie porcji: pierwszej (`previous` puste) albo kolejnej (offset i `before` z poprzedniej odpowiedzi). Zmiana szukanego tekstu zaczyna listę od początku.
   Wynik: `{ ok: true, data, fetched }` (`data` to scalona odpowiedź, `fetched` — czy wysłano żądanie) albo `{ ok: false, error, code }`. Gdy nie ma czego doczytać, żądanie nie jest wysyłane. */
export async function trashPortionLoad(post, server, previous, options) {
  const o = options && typeof options === "object" ? options : {};
  const search = typeof o.search === "string" ? o.search : (previous && typeof previous.szukaj === "string" ? previous.szukaj : "");
  const sameList = !!previous && Array.isArray(previous.wpisy) && (previous.szukaj || "") === search;
  if (sameList && !trashPortionHasMore(previous)) return { ok: true, data: previous, fetched: false };
  const offset = sameList ? trashPortionLoaded(previous) : 0;
  const limit = Math.min(Number.isInteger(o.limit) ? o.limit : TRASH_PORTION_SIZE, TRASH_PORTION_REACH - offset); // lista sięga najwyżej 5000 wpisów, więc ostatnia porcja bywa krótsza
  if (limit < 1) return { ok: true, data: previous, fetched: false };
  const body = trashPortionBody(server, { search, limit, offset, before: sameList ? previous.before : "" });
  const result = await post(TRASH_PORTION_URL, body, TRASH_PORTION_TIMEOUT_MS);
  if (!result || !result.ok) return { ok: false, error: (result && result.blad) || "Nie udało się pobrać kolejnych wpisów kosza.", code: result ? result.kod : undefined };
  return { ok: true, data: trashPortionMerge(sameList ? previous : null, result.dane), fetched: true };
}
