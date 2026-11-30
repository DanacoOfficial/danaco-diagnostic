<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# dzienniki

## Cel
Obszar „Dzienniki”: wpisy dziennika systemowego z filtrami; pierwsza porcja 100 najnowszych wpisów, starsze doczytuje usługa porcjami („Pokaż starsze z serwera”), lista pokazuje 25 wierszy i „Pokaż kolejne”.

## Kto korzysta
- Moduły importujące: `components/services/services.js`, `common/areas-registry.js`.
- Widok (`logs-view.js`) jest w pakiecie na żądanie „obszary” i stoi na blokach `data-table` (wpisy, rozwijane i w panelu), `filter-list` (Ważność, szukanie), `detail-panel` i `resource-state`; w programie głównym zostaje pobieranie wpisów, formularz zapytania i ocena kafla.
- Publiczny interfejs (eksporty): `POZIOMY_DZIENNIKA`, `parametryDziennika`, `pobierzDziennikSystemowy`, `ocenaObszaruDzienniki`, `trescDzienniki`.
- Punkty styku: klasy z przedrostkiem `dzienniki-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `logs.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `logs.js` | moduł ES komponentu: pobieranie wpisów, formularz zapytania, ocena kafla i ładowanie widoku (program główny) | administrator | tak |
| `logs-view.js` | widok obszaru na blokach wspólnych (pakiet „obszary”); kolejne porcje przez `logsPortionLoad` | administrator | tak |
| `logs-model.js` | porcje wpisów bez DOM: parametry `limit`/`offset`/`before`, scalanie, opis „N najnowszych z M” albo „N najnowszych” (testy w `tests/js_models/logs-model.test.mjs`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
