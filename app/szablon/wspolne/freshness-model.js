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
