# app/testy/pomiar

## Cel
Scenariusze skryptu `app/pomiar/o.js` w Chromium (Playwright, Node.js) na lokalnym serwerze próbnym: wejście i koniec
odsłony, czas widoczności karty (ukryta karta nie jest liczona), przewinięcie, nawigacja SPA (`pushState`, `popstate`),
pomijanie stron kont, zastępowanie identyfikatorów w ścieżce przez `:id`, brak wysyłki przy GPC, Do Not Track i na hostach
spoza listy, brak zapisu w przeglądarce (localStorage, sessionStorage, ciasteczka, IndexedDB, Cache API), odporność na brak
odpowiedzi zbierania i na przeglądarkę bez `sendBeacon` albo `fetch`. Nazwy witryn Chromium kieruje na 127.0.0.1
(`--host-resolver-rules`), więc skrypt widzi prawdziwe nazwy hostów, a żądania przy opuszczaniu strony są prawdziwe. Domeny
`.app` wymuszają https, więc idą przez przechwycone trasy.

## Kto korzysta
`../test_pomiar_przegladarka.py` (uruchamia `scenariusze.cjs`; pomijany bez `DANACO_TESTY_PRZEGLADARKA=1`, bez Node.js,
modułu Playwright albo Chromium). Kod wyjścia scenariuszy: 0 w porządku, 1 nieudane sprawdzenia, 3 brak przeglądarki.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `scenariusze.cjs` | scenariusze Playwright i lokalny serwer próbny | danaco-official | tak |

## Sprzątanie
Serwery próbne są zamykane wraz z kontekstem przeglądarki; nic nie jest zapisywane na dysku.
