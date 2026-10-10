# dzienniki

## Cel
Obszar „Dzienniki”: wpisy dziennika systemowego z filtrami i stronicowaniem.

## Kto korzysta
- Moduły importujące: `komponenty/uslugi/uslugi.js`, `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty): `POZIOMY_DZIENNIKA`, `pobierzDziennikSystemowy`, `ocenaObszaruDzienniki`, `trescDzienniki`.
- Punkty styku: klasy z przedrostkiem `dzienniki-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `dzienniki.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `dzienniki.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
