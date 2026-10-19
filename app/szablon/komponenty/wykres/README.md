# wykres

## Cel
Wykresy ostatniej godziny: linie, pola, siatka, legenda i oś czasu.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `komponenty/odwiedziny`, `komponenty/procesor`, `komponenty/pulpit`, `komponenty/strona-serwera`,
  `komponenty/strony`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `ladnyMaks(wartosc, minimum, krok)`
  - `wykres(o)`
  - `wykresyGodziny(ctx, punkty)`
  - `punktyGodziny(st)`
  - `ocenaObszaruTrend(ctx)`
  - `trescTrend(ctx)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `wykres-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `wykres.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `wykres.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
