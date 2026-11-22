<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# baner

## Cel
Baner nad treścią: brak połączenia, błąd usługi, nieaktualne dane, różne wersje strony i usługi.

## Kto korzysta
- Moduły importujące: `common/communication.js`, `common/view-rendering.js`, `common/launch.js`.
- Publiczny interfejs (eksporty): `rysujBaner`.
- Punkty styku: klasy z przedrostkiem `baner-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `banner.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `banner.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
