<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# app/tests/metrics

## Cel
Scenariusze skryptu `app/metrics/o.js` w Chromium (Playwright, Node.js) na lokalnym serwerze próbnym: wejście i koniec
odsłony, czas widoczności karty (ukryta karta nie jest liczona), przewinięcie, nawigacja SPA (`pushState`, `popstate`),
pomijanie stron kont, zastępowanie identyfikatorów w ścieżce przez `:id`, brak wysyłki przy GPC, Do Not Track i na hostach
spoza listy, brak zapisu w przeglądarce (localStorage, sessionStorage, ciasteczka, IndexedDB, Cache API), odporność na brak
odpowiedzi zbierania i na przeglądarkę bez `sendBeacon` albo `fetch`. Nazwy witryn Chromium kieruje na 127.0.0.1
(`--host-resolver-rules`), więc skrypt widzi prawdziwe nazwy hostów, a żądania przy opuszczaniu strony są prawdziwe. Domeny
`.app` wymuszają https, więc idą przez przechwycone trasy.

## Kto korzysta
`../test_metrics_browser.py` (uruchamia `scenarios.cjs`; pomijany bez `DANACO_TESTY_PRZEGLADARKA=1`, bez Node.js,
modułu Playwright albo Chromium). Kod wyjścia scenariuszy: 0 w porządku, 1 nieudane sprawdzenia, 3 brak przeglądarki.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `scenarios.cjs` | scenariusze Playwright i lokalny serwer próbny | danaco-official | tak |

## Sprzątanie
Serwery próbne są zamykane wraz z kontekstem przeglądarki; nic nie jest zapisywane na dysku.
