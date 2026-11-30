<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# filter-list

## Cel
Lista z filtrami: pole „Szukaj”, chipy filtrów (każdy z liczbą elementów, jakie zostaną po jego wybraniu), „Wyczyść”, licznik „N z M”, stan w adresie (`?q=`, `?f=wymiar.wartość`)
i „Pokaż kolejne N” (porcje po `step`). Sama lista to dowolny węzeł zwrócony przez `render` (np. `data-table` z zaznaczaniem zbiorczym i oknem `confirm`, kafelki). Zastępuje `filtry`,
pasek zaznaczania i `lista-stopniowa` (współistnieją do przebudowy widoków na klocki).

## Kto korzysta
- Widok przykładowy `components/view-examples` (karta „Lista z filtrem”: `data-table` + `filter-list` + `confirm`).
- Publiczny interfejs (eksporty): `filterList({ key, items, text, dimensions, step, render, emptyText, label })`.
- Logika bez DOM: `common/list-state.js` (`filterItems`, `optionCounts`, `nextShown`, stan w adresie).
- Punkty styku: klasy z przedrostkiem `filter-list-` należą wyłącznie do tego komponentu; selektory testów: `data-filter-list`, `data-wymiar`, `data-filter` (`wymiar.wartość`), `data-licznik`, `data-akcja` (`list-search`, `list-clear`, `list-more`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `filter-list.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `filter-list.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
