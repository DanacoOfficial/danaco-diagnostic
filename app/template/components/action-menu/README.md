<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# action-menu

## Cel
Menu „Więcej ▾” szkieletu strony: akcje drugorzędne i niszczące w jednym stałym miejscu nagłówka. Akcja niszcząca jest czerwona i zawsze przechodzi przez okno potwierdzenia z ryzykiem (`okno-naprawy`); menu samo niczego nie wykonuje bez wywołania przekazanego przez widok. Klawiatura: Enter i Spacja otwierają, strzałki wybierają, Esc zamyka i oddaje fokus przyciskowi.

## Kto korzysta
- Moduły importujące: `components/page-header/page-header.js`.
- Publiczny interfejs (eksporty): `actionMenu`.
- Punkty styku: klasy z przedrostkiem `action-menu-` należą wyłącznie do tego komponentu; pozycje mają atrybut `data-akcja` (selektory testów).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `action-menu.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `action-menu.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
