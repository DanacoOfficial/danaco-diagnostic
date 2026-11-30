<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# page-tabs

## Cel
Karty strony w jednym wyglądzie: podkreślona bieżąca karta, karta w adresie (odnośniki ze stanem w ścieżce albo po „?”), poziome przewijanie na telefonie zamiast zawijania do kilku rzędów. Zastępuje dawne osobne implementacje kart (Drukarka, Koszty, Danaco Config, Odwiedziny, Zlecenia).

## Kto korzysta
- Moduły importujące: `components/page-header/page-header.js`, `common/view-rendering.js`, `common/launch.js` (skróty `[` i `]`).
- Publiczny interfejs (eksporty): `pageTabs`, `revealActiveTab`, `neighbourTabAddress`.
- Punkty styku: klasy z przedrostkiem `page-tabs-` należą wyłącznie do tego komponentu; karta ma atrybut `data-karta` (selektory testów).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `page-tabs.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `page-tabs.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
