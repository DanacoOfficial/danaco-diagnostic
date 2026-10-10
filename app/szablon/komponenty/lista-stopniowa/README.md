# lista-stopniowa

## Cel
Lista pokazywana stopniowo: „Pokaż kolejne”, „Pokaż wszystkie”, „Zwiń listę”.

## Kto korzysta
- Moduły importujące: `komponenty/aktualizacje/aktualizacje.js`, `komponenty/alarmy-dzialania/alarmy-dzialania.js`, `komponenty/alarmy/alarmy.js`, `komponenty/dyski/dyski.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/kontenery/kontenery.js`, `komponenty/odwiedziny/odwiedziny.js`, `komponenty/pamiec/pamiec.js`, `komponenty/procesy/procesy.js`, `komponenty/sesje-claude/sesje-claude.js`, `komponenty/siec/siec.js`, `komponenty/strony/strony.js`, `komponenty/uslugi/uslugi.js`, `komponenty/witryny/witryny.js`, `komponenty/zadania/zadania.js`, `wspolne/rysowanie-widoku.js`.
- Publiczny interfejs (eksporty): `ustawListe`, `listaStopniowa`, `tabelaStopniowa`, `ustawFokusPoLiscie`.
- Punkty styku: klasy z przedrostkiem `lista-stopniowa-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `lista-stopniowa.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `lista-stopniowa.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
