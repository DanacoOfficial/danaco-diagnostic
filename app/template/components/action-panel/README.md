<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# panel-akcji

## Cel
Panel działań na stronie szczegółów: przyciski napraw i powód ich blokady.

## Kto korzysta
- Moduły importujące: `components/code-cli-sessions/code-cli-sessions.js`, `components/details/details.js`, `components/tasks/tasks.js`.
- Publiczny interfejs (eksporty): `panelAkcji`.
- Punkty styku: klasy z przedrostkiem `panel-akcji-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `action-panel.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `action-panel.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
