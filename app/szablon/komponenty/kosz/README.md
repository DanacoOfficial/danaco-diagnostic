# kosz

## Cel
Kosz: podsumowanie obszaru, przeglądanie i przywracanie wpisów oraz opróżnianie jednym działaniem.

## Kto korzysta
- Moduły importujące: `komponenty/szczegoly/szczegoly.js`, `komponenty/zadania/zadania.js`, `wspolne/rejestr-obszarow.js`, `wspolne/rysowanie-widoku.js`, `wspolne/widoki.js`.
- Widok (`trash-view.js`) jest w pakiecie na żądanie „obszary” i stoi na blokach `data-table` (zaznaczanie, działania zbiorcze), `filter-list`, `detail-panel` i `confirm` (przywracanie, usuwanie na stałe i opróżnianie przez istniejące akcje); w programie głównym zostają ocena kafla i ładowanie widoku.
- Gdy usługa zwróciła mniej wpisów niż liczy nagłówek obszaru (albo przerwała odczyt), nad tabelą jest uwaga „Pokazano N najnowsze z M wpisów” z przyciskiem „Pokaż więcej” (ponowny odczyt listy z usługi); nazwy i katalogi źródłowe w tabeli są w jednej linii z obcięciem, pełna wartość w `title`.
- Publiczny interfejs (eksporty): `ocenaObszaruKosz`, `trescKosz`, `widokBrak`.
- Punkty styku: klasy z przedrostkiem `kosz-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `kosz.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `kosz.js` | moduł ES komponentu: ocena kafla i ładowanie widoku (program główny) | administrator | tak |
| `trash-view.js` | widok obszaru na blokach wspólnych (pakiet „obszary”) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
