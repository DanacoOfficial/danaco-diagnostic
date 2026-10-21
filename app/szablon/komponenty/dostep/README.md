# dostep

## Cel
Obszar „Dostęp”: klucze SSH, ustawienia SSH i tunel do komputera.

## Kto korzysta
- Moduły importujące: `komponenty/okno-naprawy/okno-naprawy.js`, `wspolne/rejestr-obszarow.js`, `wspolne/rysowanie-widoku.js`.
- Widok (`access-view.js`) jest w pakiecie na żądanie „obszary” i stoi na wspólnych blokach: `data-table` (klucze SSH), `filter-list`, `detail-panel`, `confirm`, `resource-state`, `section`, `fact-list`; w programie głównym zostają odczyt, ocena kafla i ładowanie widoku z pakietu.
- Publiczny interfejs (eksporty): `pobierzDostepGdyPotrzebny`, `ocenaObszaruDostep`, `trescDostep`.
- Punkty styku: klasy z przedrostkiem `dostep-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `dostep.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `dostep.js` | moduł ES komponentu: odczyt, ocena kafla i ładowanie widoku (program główny) | administrator | tak |
| `access-view.js` | widok obszaru na blokach wspólnych (pakiet „obszary”) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
