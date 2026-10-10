# wykres

## Cel
Wykresy ostatniej godziny: linie, pola, siatka, legenda i oś czasu.

## Kto korzysta
- Moduły importujące: `komponenty/odwiedziny/odwiedziny.js`, `komponenty/procesor/procesor.js`, `komponenty/pulpit/pulpit.js`, `komponenty/strona-serwera/strona-serwera.js`, `komponenty/strony/strony.js`, `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty): `ladnyMaks`, `wykres`, `wykresyGodziny`, `punktyGodziny`, `ocenaObszaruTrend`, `trescTrend`.
- Punkty styku: klasy z przedrostkiem `wykres-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `wykres.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `wykres.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
