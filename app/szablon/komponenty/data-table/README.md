# data-table

## Cel
Tabela danych dla list (etap B7): kolumny z priorytetem (p4, p3, p2 znikają na węższych ekranach według szerokości kontenera), poniżej 560 px każdy wiersz jest kartą, sortowanie po nagłówku (`aria-sort`, `?sort=`),
zaznaczanie wierszy z paskiem działań zbiorczych, kolumna „Działania” (przycisk główny + menu „⋯”), stany wiersza (zajęty, błąd, zaznaczony, rozwinięty) i **wiersz rozwijany**: szczegół w miejscu
(`Enter` na przycisku albo `→`, zwijanie `←`, `aria-expanded`, `?row=` w adresie, ładowanie przy pierwszym rozwinięciu ze stanami wczytywania i błędu). Zastępuje `tabela` i 11 własnych tabel
(współistnieją do przebudowy widoków, etap C).

## Kto korzysta
- Widok przykładowy `komponenty/view-examples` (karta „Tabela”); filtry i licznik „N z M” dodaje klocek `filter-list`.
- Publiczny interfejs (eksporty): `dataTable(options)`; opcje: `key`, `label`, `columns`, `rows`, `defaultSort`, `rowLabel`, `select`, `bulk`, `actions`, `rowState`, `expand` (`load`, `render`, `what`, `height`), `emptyText`.
- Model bez DOM: `wspolne/data-table-model.js` (sortowanie, zaznaczanie, ruch fokusu), `wspolne/list-state.js` (stan w adresie), `wspolne/resource-model.js` (stany szczegółu); render stanów: `resource-state`; menu: `action-menu` (wariant `compact`).
- Klawiatura: `↑ ↓ j k Home End` między wierszami, `→` rozwiń, `←` zwiń, `x` zaznacz.
- Punkty styku: klasy z przedrostkiem `data-table-` należą wyłącznie do tego komponentu; selektory testów: `data-table`, `data-row`, `data-detail`, `data-akcja` (`table-sort`, `table-toggle`, `table-select`, `table-select-all`, `table-action`, `table-clear-selection`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `data-table.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `data-table.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
