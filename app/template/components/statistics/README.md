<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# statystyki

## Cel
Pasmo statystyk na stronie: liczby z podpisami i odnośnikami.

## Kto korzysta
- Moduły importujące: `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `statystyki`.
- Punkty styku: klasy z przedrostkiem `statystyki-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `statistics.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `statistics.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
