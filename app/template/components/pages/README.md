<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# strony

## Cel
Obszar „Strony i usługi”: sprawdzanie z zewnątrz przez oba serwery. Lista (`#/strony`) to metryki u góry (`fact-list`), filtry stanu, grupy i serwera w adresie (`filter-list`: `?q=`, `?f=`), tabela (`data-table`) z wierszem rozwijanym ze szczegółami i panelem bocznym (`detail-panel`, `?panel=`, `?row=`; panel otwiera nazwa pozycji, a drugorzędne czynności są w jednym menu „…”); nazwy portów poczty skrócone do „host · 25 SMTP”; cel (`#/strony/<id>`) to metryki dostępności, sekcje Stan, Czas odpowiedzi, Sprawdzenia i Przerwy, akcja główna „Sprawdź teraz” i menu „Więcej”. Dane i stany ładowania/błędu prowadzi `Resource`.

## Kto korzysta
- Moduły importujące: `components/trash/trash.js`, `components/header/header.js`, `components/dashboard/dashboard.js`, `components/sites/sites.js`, `common/view-rendering.js`, `common/views.js`.
- Publiczny interfejs (eksporty `pages.js`, zostaje w programie głównym): `WAGA_STANU_STRONY`, `sekcjeStron`, `celeStron`, `stanCeluStrony`, `czasOdpowiedziTekst`, `certyfikatTekst`, `znacznikStron`, `werdyktStron`, `kafelekStron`, `widokStrony`, `widokCelStrony`. Szczegóły celu pobiera sam widok z pakietu (zasób z odświeżaniem). `widokStrony` i `widokCelStrony` ładują widok z pakietu na żądanie `platforms` (`pages-view.js`: `stronyListaView`, `stronyCelView`).
- Punkty styku: klasy z przedrostkiem `strony-` i wspólne `platforms-*` (nazwa, stan, metryki) z arkusza pakietu platforms; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `pages.js` | moduł ES w programie głównym: dane celów, stany, werdykt, kafelek pulpitu, wejścia do widoków | administrator | tak |
| `pages-view.js` | widoki listy i celu na klockach (pakiet na żądanie `platforms`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta; pamięć rendering to odpowiedzi API na czas sesji strony (limit wpisów w `visits-resources.js`).
