# tabela

## Cel
Tabela danych z priorytetami kolumn, trybem kart na wąskim ekranie i nawigacją strzałkami.

## Kto korzysta
- Moduły importujące: `komponenty/aktualizacje/aktualizacje.js`, `komponenty/dyski/dyski.js`, `komponenty/dzienniki/dzienniki.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/konta/konta.js`, `komponenty/kontenery/kontenery.js`, `komponenty/lista-stopniowa/lista-stopniowa.js`, `komponenty/maszyny/maszyny.js`, `komponenty/odwiedziny/odwiedziny.js`, `komponenty/pamiec/pamiec.js`, `komponenty/procesor/procesor.js`, `komponenty/procesy/procesy.js`, `komponenty/sesje-claude/sesje-claude.js`, `komponenty/siec/siec.js`, `komponenty/strony/strony.js`, `komponenty/uslugi/uslugi.js`, `komponenty/witryny/witryny.js`, `komponenty/zadania/zadania.js`, `komponenty/zapora/zapora.js`, `wspolne/rysowanie-widoku.js`, `wspolne/uruchomienie.js`.
- Publiczny interfejs (eksporty): `normalizujSiatki`, `tabela`, `dopasujTabele`, `zaplanujDopasowanieTabel`, `linkWiersza`, `drugaLinia`.
- Punkty styku: klasy z przedrostkiem `tabela-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `tabela.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `tabela.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
