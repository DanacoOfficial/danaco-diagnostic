# plakietka

## Cel
Plakietka stanu z ikoną w kolorze poziomu (w normie, uwaga, krytyczne, informacja, neutralna).

## Kto korzysta
- Moduły importujące: `komponenty/aktualizacje/aktualizacje.js`, `komponenty/alarm/alarm.js`, `komponenty/alarmy-dzialania/alarmy-dzialania.js`, `komponenty/dostep/dostep.js`, `komponenty/dyski/dyski.js`, `komponenty/dzienniki/dzienniki.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/konta/konta.js`, `komponenty/kontenery/kontenery.js`, `komponenty/kopie/kopie.js`, `komponenty/maszyny/maszyny.js`, `komponenty/odwiedziny/odwiedziny.js`, `komponenty/pamiec/pamiec.js`, `komponenty/poczta/poczta.js`, `komponenty/pomoc/pomoc.js`, `komponenty/procesor/procesor.js`, `komponenty/procesy/procesy.js`, `komponenty/przywracanie-kopii/przywracanie-kopii.js`, `komponenty/pulpit/pulpit.js`, `komponenty/samouczek/samouczek.js`, `komponenty/sesje-claude/sesje-claude.js`, `komponenty/siec/siec.js`, `komponenty/stan-polaczenia/stan-polaczenia.js`, `komponenty/strona-serwera/strona-serwera.js`, `komponenty/strony/strony.js`, `komponenty/szczegoly/szczegoly.js`, `komponenty/tabela/tabela.js`, `komponenty/uslugi/uslugi.js`, `komponenty/witryny/witryny.js`, `komponenty/zadania/zadania.js`, `komponenty/zapora/zapora.js`, `wspolne/dla-obszarow.js`.
- Publiczny interfejs (eksporty): `plakietka`, `plakietkaOceny`, `brakDanych`.
- Punkty styku: klasy z przedrostkiem `plakietka-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `plakietka.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `plakietka.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
