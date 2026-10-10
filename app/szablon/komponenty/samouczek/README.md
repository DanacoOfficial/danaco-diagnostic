# samouczek

## Cel
Samouczek terminala: polecenia ogólne i właściwe dla serwera oraz skróty.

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
