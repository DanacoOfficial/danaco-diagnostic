<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# samouczek

## Cel
Widok Terminal (`#/serwer/<serwer>/terminal`) i samouczek terminala. Widok stoi na szkielecie strony: akcja główna „Kopiuj” (działający terminal) albo „Nowy terminal” (zamknięty), w „Więcej ▾” wklejanie, wybór konsoli, katalog domowy i zamknięcie terminala w oknie `confirm`. Stan sesji (łączenie, wznawianie, działa, błąd otwarcia, zamknięty) to `Resource`; okno terminala (xterm w pakiecie na żądanie) zostaje w `komponenty/terminal`. Samouczek: polecenia ogólne i właściwe dla serwera oraz skróty.
Samouczek terminala (pakiet „terminal”): grupy poleceń ogólnych i właściwych dla serwera jako zwijane `section` (pierwsza rozwinięta, stan zwinięcia pamięta klocek), polecenie to przycisk wstawiający tekst do terminala bez uruchamiania, skróty klawiszowe to `fact-list`. Opisy bez określenia „na żywo” („na bieżąco”, „bieżący”).

## Kto korzysta
- Moduły importujące: `components/trash/trash.js`, `components/terminal/terminal.js`.
- Publiczny interfejs (eksporty): `terminalCytuj`, `widokTerminal`.
- Klocki: `resource-state` (`createResource`, `resourceView`), `confirm` (`confirmAction`).
- Punkty styku: klasy z przedrostkiem `samouczek-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `tutorial.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `tutorial.js` | moduł ES komponentu: widok Terminal i samouczek | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
