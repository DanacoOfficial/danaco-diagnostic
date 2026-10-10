# wstega

## Cel
Wstęga ostatniej godziny: stan w każdej minucie.

## Kto korzysta
- Moduły importujące: `komponenty/pulpit/pulpit.js`, `komponenty/strona-serwera/strona-serwera.js`.
- Publiczny interfejs (eksporty): `wstega`.
- Punkty styku: klasy z przedrostkiem `wstega-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `wstega.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `wstega.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
