# dzienniki

## Cel
Obszar „Dzienniki”: wpisy dziennika systemowego z filtrami i stronicowaniem.

## Kto korzysta
- Moduły importujące: `komponenty/uslugi/uslugi.js`, `wspolne/rejestr-obszarow.js`.
- Widok (`logs-view.js`) jest w pakiecie na żądanie „obszary” i stoi na blokach `data-table` (wpisy, rozwijane i w panelu), `filter-list` (Ważność, szukanie), `detail-panel` i `resource-state`; w programie głównym zostaje pobieranie wpisów, formularz zapytania i ocena kafla.
- Publiczny interfejs (eksporty): `POZIOMY_DZIENNIKA`, `pobierzDziennikSystemowy`, `ocenaObszaruDzienniki`, `trescDzienniki`.
- Punkty styku: klasy z przedrostkiem `dzienniki-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `dzienniki.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `dzienniki.js` | moduł ES komponentu: pobieranie wpisów, formularz zapytania, ocena kafla i ładowanie widoku (program główny) | administrator | tak |
| `logs-view.js` | widok obszaru na blokach wspólnych (pakiet „obszary”) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
