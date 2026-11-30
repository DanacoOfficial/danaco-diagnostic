<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# terminal

## Cel
Terminal w przeglądarce: połączenie, klawisze dodatkowe i wznawianie sesji.

## Kto korzysta
- Moduły importujące: `components/path-element/path-element.js`, `components/repair-history/repair-history.js`, `components/login/login.js`, `components/new-version/new-version.js`, `components/navigation-panel/navigation-panel.js`, `components/tutorial/tutorial.js`, `components/server-addition/server-addition.js`, `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `TERMINAL_KLAWISZE`, `TERMINAL_SKROTY`, `TERMINALE`, `adresTerminala`, `terminalSerwera`, `terminalPoziomStanu`, `terminalDziala`, `terminalDostepny`, `zamontujTerminal`, `przygotujTerminal`, `terminalZamknijNaZyczenie`, `terminalNowy`, `terminalInnyKatalog`, `terminalPoWylogowaniu` i inne.
- Punkty styku: klasy z przedrostkiem `terminal-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `terminal.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `terminal.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
