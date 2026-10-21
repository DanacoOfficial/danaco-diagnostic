# samouczek

## Cel
Samouczek terminala (etap C8; pakiet „terminal”): grupy poleceń ogólnych i właściwych dla serwera jako zwijane `section` (pierwsza rozwinięta, stan zwinięcia pamięta klocek), polecenie to przycisk wstawiający tekst do terminala bez uruchamiania, skróty klawiszowe to `fact-list`. Opisy bez określenia „na żywo” („na bieżąco”, „bieżący”).

## Kto korzysta
- Moduły importujące: `komponenty/kosz/kosz.js`, `komponenty/terminal/terminal.js`.
- Publiczny interfejs (eksporty): `terminalCytuj`, `widokTerminal`.
- Punkty styku: klasy z przedrostkiem `samouczek-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `samouczek.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `samouczek.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
