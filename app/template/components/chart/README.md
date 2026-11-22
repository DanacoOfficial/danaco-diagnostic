<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# wykres

## Cel
Wykresy ostatniej godziny: linie, pola, siatka, legenda i oś czasu.

## Kto korzysta
- Moduły importujące: `components/visits/visits.js`, `components/processor/processor.js`, `components/dashboard/dashboard.js`, `components/server-page/server-page.js`, `components/pages/pages.js`, `common/areas-registry.js`.
- Publiczny interfejs (eksporty): `ladnyMaks`, `wykres`, `wykresyGodziny`, `punktyGodziny`, `ocenaObszaruTrend`, `trescTrend`.
- Punkty styku: klasy z przedrostkiem `wykres-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `chart.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `chart.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
