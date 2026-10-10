# terminal

## Cel
Terminal w przeglądarce: połączenie, klawisze dodatkowe i wznawianie sesji.

## Kto korzysta
- Moduły importujące: `komponenty/element-sciezki/element-sciezki.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/logowanie/logowanie.js`, `komponenty/nowa-wersja/nowa-wersja.js`, `komponenty/panel-nawigacji/panel-nawigacji.js`, `komponenty/samouczek/samouczek.js`, `komponenty/serwery-dodawanie/serwery-dodawanie.js`, `wspolne/rysowanie-widoku.js`.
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
