# dyski

## Cel
Obszar „Dyski”: punkty montowania, największe katalogi, macierze RAID i zdrowie dysków.

## Kto korzysta
- Moduły importujące: `komponenty/pulpit/pulpit.js`, `komponenty/samouczek/samouczek.js`, `komponenty/strona-serwera/strona-serwera.js`, `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty): `dyskiPosortowane`, `ocenaObszaruDyski`, `trescDyski`.
- Punkty styku: klasy z przedrostkiem `dyski-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `dyski.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `dyski.js` | moduł ES komponentu | administrator | tak |
| `disks-view.js` | widok obszaru „Dyski” (pakiet „obszary”): dyski, macierze, zdrowie, montowania, pomiar katalogów | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
