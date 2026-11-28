// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
/* ---------- Stan widoku z pakietu na żądanie, bez DOM (testy w Node) ----------
   Widok spoza strony głównej (pakiet na żądanie) jest w jednym z czterech stanów: `ready` (pakiet załadowany), `offline` (strona bez połączenia z usługą, więc pakietu nie da się pobrać),
   `error` (pobranie albo uruchomienie się nie udało) i `loading` (pobieranie trwa). Bez połączenia ładowanie nigdy się nie zaczyna, więc stan `offline` pokazuje komunikat
   zamiast wiecznego „Wczytuję…”. */
export const PACKAGE_OFFLINE_TITLE = "Brak połączenia z usługą";

export function packageStatus(options) {
  const { connected, ready, error } = options;
  if (ready) return "ready";
  if (!connected) return "offline";
  return error ? "error" : "loading";
}

/* Tekst komunikatu obszaru serwera bez połączenia z usługą. */
export function areaOfflineText(name) {
  return PACKAGE_OFFLINE_TITLE + ": obszar " + name + " wczyta się, gdy strona połączy się z usługą diagnostyki.";
}

/* Tekst komunikatu widoku (nie obszaru) bez połączenia; `custom` to własny tekst widoku, a bez niego — zdanie z jego tytułem. */
export function viewOfflineText(title, custom) {
  return custom || title + " jest dostępny, gdy strona ma połączenie z usługą diagnostyki.";
}
