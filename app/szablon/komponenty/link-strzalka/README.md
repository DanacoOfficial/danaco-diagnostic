# link-strzalka

## Cel
Odnośnik z napisem i strzałką.

## Kto korzysta
- Moduły importujące: `komponenty/alarm/alarm.js`, `komponenty/alarmy-dzialania/alarmy-dzialania.js`, `komponenty/blok/blok.js`, `komponenty/dyski/dyski.js`, `komponenty/kosz/kosz.js`, `komponenty/odwiedziny/odwiedziny.js`, `komponenty/procesy/procesy.js`, `komponenty/pulpit/pulpit.js`, `komponenty/sesje-claude/sesje-claude.js`, `komponenty/strony/strony.js`, `komponenty/szczegoly/szczegoly.js`, `komponenty/uslugi/uslugi.js`.
- Publiczny interfejs (eksporty): `linkStrzalka`.
- Punkty styku: klasy z przedrostkiem `link-strzalka-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `link-strzalka.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `link-strzalka.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
