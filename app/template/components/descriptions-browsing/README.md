<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# przegladanie-opisow

## Cel
Przeglądanie opisów strzałkami w statystykach i legendach.

## Kto korzysta
- Moduły importujące: `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `normalizujPrzegladanie`.
- Punkty styku: klasy z przedrostkiem `przegladanie-opisow-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `descriptions-browsing.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
