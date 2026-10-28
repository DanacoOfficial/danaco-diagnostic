# samouczek

## Cel
Samouczek terminala: polecenia ogólne i właściwe dla serwera oraz skróty.

## Kto korzysta
- Moduły importujące: `components/trash/trash.js`, `components/terminal/terminal.js`.
- Publiczny interfejs (eksporty): `terminalCytuj`, `widokTerminal`.
- Punkty styku: klasy z przedrostkiem `samouczek-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `tutorial.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `tutorial.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
