// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
/* ---------- Świeżość odczytu: jeden format i jeden zestaw stanów (czysta logika bez DOM; testy w node) ----------
   Format: „odczyt sprzed 8 s”, „odczyt sprzed 3 min”, „dziś 11:57” (odczyt starszy niż godzina z dzisiejszego dnia), „21 paź, 07:59” (starszy).
   Stany kropki: current (bieżący odczyt), manual (odczyt ręczny), stale (nieaktualny odczyt), offline (brak połączenia). */
export const STALE_AFTER_SECONDS = 180;

const WARSAW_TIME = new Intl.DateTimeFormat("pl-PL", { timeZone: "Europe/Warsaw", hour: "2-digit", minute: "2-digit", hour12: false });
const WARSAW_DAY = new Intl.DateTimeFormat("pl-PL", { timeZone: "Europe/Warsaw", year: "numeric", month: "2-digit", day: "2-digit" });
const WARSAW_LONG = new Intl.DateTimeFormat("pl-PL", { timeZone: "Europe/Warsaw", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });

/* Opis wieku odczytu; `at` i `now` to milisekundy (Date.now()), `null` w `at` oznacza brak odczytu. */
export function describeReadAge(at, now) {
  if (at === null || at === undefined || Number.isNaN(Number(at))) return "brak odczytu";
  const seconds = Math.max(0, Math.round((now - at) / 1000));
  if (seconds < 60) return "odczyt sprzed " + seconds + " s";
  if (seconds < 3600) return "odczyt sprzed " + Math.floor(seconds / 60) + " min";
  const sameDay = WARSAW_DAY.format(new Date(at)) === WARSAW_DAY.format(new Date(now));
  return sameDay ? "dziś " + WARSAW_TIME.format(new Date(at)) : WARSAW_LONG.format(new Date(at)).replace(/\s*(?:o\s+)?(\d{2}:\d{2})$/, ", $1");
}

/* Stan kropki. `source`: "auto" (odczyt odświeżany samoczynnie przez stronę) albo "manual" (odczyt na żądanie przyciskiem); `connected` — czy strona ma połączenie z usługą. */
export function freshnessState(options) {
  const { at, now, source, connected } = options;
  if (connected === false) return "offline";
  if (at === null || at === undefined) return source === "manual" ? "manual" : "offline";
  if (source === "manual") return "manual";
  return (now - at) / 1000 > STALE_AFTER_SECONDS ? "stale" : "current";
}

/* Opis do wyświetlenia przy tytule: tekst wieku, stan kropki i nazwa stanu. */
export function describeFreshness(options, labels) {
  const state = freshnessState(options);
  return { state, label: labels[state], text: describeReadAge(options.at === undefined ? null : options.at, options.now) };
}

/* ---------- Wskaźnik świeżości sekcji względem strony ----------
   Wskaźnik „odczyt sprzed N s” i ⟳ są w nagłówku strony. Sekcja z własnym odczytem pokazuje własny wskaźnik tylko wtedy, gdy jej odczyt różni się od odczytu strony o więcej
   niż 60 s albo się nie udał (wtedy przy wskaźniku jest „Spróbuj ponownie”); w pozostałych przypadkach nie powtarza tego, co jest nad stroną. */
export const SECTION_FRESHNESS_DIFF_MS = 60000;

/* Czas odniesienia (ms) z opcji `reference` sekcji: "page" to czas odczytu strony (`pageAt`), obiekt to zasób (`fetchedAt`) albo opis świeżości (`at`); inaczej null. */
export function referenceTime(reference, pageAt) {
  if (reference === "page") return Number.isFinite(pageAt) ? pageAt : null;
  if (reference && typeof reference === "object") {
    if (Number.isFinite(reference.fetchedAt)) return reference.fetchedAt;
    if (Number.isFinite(reference.at)) return reference.at;
  }
  return null;
}

/* Czy sekcja pokazuje własny wskaźnik: `ownAt` i `referenceAt` w ms, `error` — odczyt sekcji się nie udał. Brak któregokolwiek czasu to też „pokaż” (nie ma z czym porównać). */
export function showOwnFreshness(options) {
  const { ownAt, referenceAt, error } = options;
  if (error === true) return true;
  if (!Number.isFinite(ownAt) || !Number.isFinite(referenceAt)) return true;
  const limit = Number.isFinite(options.limitMs) ? options.limitMs : SECTION_FRESHNESS_DIFF_MS;
  return Math.abs(ownAt - referenceAt) > limit;
}
