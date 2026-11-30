<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# tile-group

## Cel
Kafelki obszarów pogrupowane z nagłówkiem grupy i licznikiem stanów (np. „Co sprawdzić na serwerze”): kolejność w grupie według stanu (wymaga reakcji → uwagi → informacja → w normie → bez oceny),
domyślnie widoczne kafelki z problemem i „Pokaż jeszcze N w normie” (stan w adresie `?more=`), szukanie po nazwie (`?q=`), chipy stanu (`?f=stan.krytyczne`), sortowanie (stan, nazwa, ostatnia zmiana; `?sort=`),
przełącznik „Kafelki / Lista” (`?view=`) i zaznaczanie grupowe kafelków z naprawą: pasek „Zaznaczone: N · Napraw zaznaczone” otwiera jedno okno `confirm`.

## Kto korzysta
- `components/server-page` („Co sprawdzić na serwerze”: kafelki obszarów) i widok przykładowy `components/view-examples` (karta „Kafelki grup”).
- Publiczny interfejs (eksporty): `tileGroup({ key, tiles, groups, repair, label })`; kafelek: `id`, `title`, `state`, `fact`, `href`, `group`, `changedAt`, `repair`.
- Model bez DOM: `common/tile-group-model.js` (układ grup, sortowanie, filtry, zaznaczanie) i `common/list-state.js` (stan listy w adresie); nazwy stanów: `STATE_LABELS` w `common/labels.js`.
- Punkty styku: klasy z przedrostkiem `tile-group-` należą wyłącznie do tego komponentu; selektory testów: `data-tile-group`, `data-group`, `data-tile`, `data-state`, `data-akcja` (`tile-more`, `tile-search`, `tile-sort`, `tile-clear`, `tile-select`, `tile-repair`), `data-filter`, `data-view`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `tile-group.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `tile-group.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
