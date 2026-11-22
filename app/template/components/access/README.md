<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# dostep

## Cel
Obszar „Dostęp”: klucze SSH, ustawienia SSH i tunel do komputera.

## Kto korzysta
- Moduły importujące: `components/repair-window/repair-window.js`, `common/areas-registry.js`, `common/view-rendering.js`.
- Widok (`access-view.js`) jest w pakiecie na żądanie „obszary” i stoi na wspólnych blokach: `data-table` (klucze SSH), `filter-list`, `detail-panel`, `confirm`, `resource-state`, `section`, `fact-list`; w programie głównym zostają odczyt, ocena kafla i ładowanie rendering z pakietu.
- Publiczny interfejs (eksporty): `pobierzDostepGdyPotrzebny`, `ocenaObszaruDostep`, `trescDostep`.
- Punkty styku: klasy z przedrostkiem `dostep-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `access.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `access.js` | moduł ES komponentu: odczyt, ocena kafla i ładowanie rendering (program główny) | administrator | tak |
| `access-view.js` | widok obszaru na blokach wspólnych (pakiet „obszary”) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
