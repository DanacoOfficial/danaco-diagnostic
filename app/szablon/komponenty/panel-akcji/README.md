# panel-akcji

## Cel
Panel działań na stronie szczegółów: przyciski napraw i powód ich blokady.

## Kto korzysta
- Moduły importujące: `komponenty/sesje-claude/sesje-claude.js`, `komponenty/szczegoly/szczegoly.js`, `komponenty/zadania/zadania.js`.
- Publiczny interfejs (eksporty): `panelAkcji`.
- Punkty styku: klasy z przedrostkiem `panel-akcji-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `panel-akcji.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `panel-akcji.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
