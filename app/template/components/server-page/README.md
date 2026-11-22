<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# strona-serwera
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# server-page

## Cel
Widok strony serwera: werdykt, metryki jako lista faktów (`fact-list`: procesor, pamięć, swap, dysk ze stanem i przejściem do obszaru), ostatnia godzina, alarmy jako `data-table` z wierszem rozwijanym
(co zrobić, element, czynności) i panelem szczegółów (`?panel=`), obszary jako `tile-group` w pięciu grupach zgodnych z menu: Sprzęt, System, Łączność, Bezpieczeństwo, Utrzymanie.

## Kto korzysta
- Moduły importujące: `components/trash/trash.js`, `common/views.js`.
- Publiczny interfejs (eksporty): `widokSerwer`.
- Klocki: `section`, `fact-list`, `data-table`, `filter-list` (przy więcej niż pięciu alarmach), `detail-panel`, `tile-group`; grupy, nazwy i stany kafelków: `components/areas/areas-model.js`.
- Selektory testów: `data-section` (`metryki-serwera`, `godzina`, `alarmy-serwera`, `obszary-serwera`), `data-table="serwer-alarmy"`, `data-tile-group`, `data-fact`.
- Punkty styku: klasy z przedrostkiem `strona-serwera-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `server-page.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `server-page.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
