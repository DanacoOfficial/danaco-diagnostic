# naglowek-strony

## Cel
Pasmo nagłówka strony: okruszki, tytuł, opis, akcje i karta „w skrócie”.

## Kto korzysta
- Moduły importujące: `komponenty/pulpit/pulpit.js`, `komponenty/sesje-claude/sesje-claude.js`, `komponenty/strona-serwera/strona-serwera.js`, `komponenty/strony/strony.js`, `komponenty/szczegoly/szczegoly.js`, `komponenty/zadania/zadania.js`, `wspolne/rysowanie-widoku.js`.
- Publiczny interfejs (eksporty): `kartaSkrotu`, `naglowekStrony`.
- Punkty styku: klasy z przedrostkiem `naglowek-strony-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `naglowek-strony.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `naglowek-strony.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
