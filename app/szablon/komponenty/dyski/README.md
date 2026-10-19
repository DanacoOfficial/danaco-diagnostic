# dyski

## Cel
Obszar „Dyski”: punkty montowania, największe katalogi, macierze RAID i zdrowie dysków.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `komponenty/pulpit`, `komponenty/samouczek`, `komponenty/strona-serwera`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `dyskiPosortowane(st)`
  - `ocenaObszaruDyski(ctx)`
  - `trescDyski(ctx)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `dyski-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `dyski.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `dyski.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
