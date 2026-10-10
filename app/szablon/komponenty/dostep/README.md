# dostep

## Cel
Obszar „Dostęp”: klucze SSH, ustawienia SSH i tunel do komputera.

## Kto korzysta
- Moduły importujące: `komponenty/okno-naprawy/okno-naprawy.js`, `wspolne/rejestr-obszarow.js`, `wspolne/rysowanie-widoku.js`.
- Publiczny interfejs (eksporty): `pobierzDostepGdyPotrzebny`, `ocenaObszaruDostep`, `trescDostep`.
- Punkty styku: klasy z przedrostkiem `dostep-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `dostep.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `dostep.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
