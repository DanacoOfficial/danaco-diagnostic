# kosz

## Cel
Kosz: podsumowanie obszaru, przeglądanie i przywracanie wpisów oraz opróżnianie jednym działaniem.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `wspolne/rysowanie-widoku.js`, `wspolne/widoki.js`, `komponenty/szczegoly`, `komponenty/zadania`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `ocenaObszaruKosz(ctx)`
  - `trescKosz(ctx)`
  - `widokBrak(t, zdanie)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `kosz-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `kosz.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `kosz.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
