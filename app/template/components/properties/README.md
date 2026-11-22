<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# wlasciwosci

## Cel
Właściwości pliku lub katalogu w panelu szczegółów eksploratora (`properties-panel.js`, pakiet `files`: fakty z listy, odczyt właściwości w `Resource`, rozmiar katalogu, suma SHA-256 i historia na żądanie)
oraz okno uprawnień (`properties.js`, program główny), w którym działa editor uprawnień z `components/permissions`.

## Kto korzysta
- Moduły importujące `properties.js`: `components/explorer/explorer-view.js` (okno uprawnień), `components/path-element/path-element.js` (schowek), `components/backup-point-restore/backup-point-restore.js` (pola okna), `components/permissions/permissions.js`.
- Publiczny interfejs `properties.js` (eksporty): `wl`, `nowyStanOgolnych`, `nowyStanHistorii`, `otworzUprawnienia`, `zamknijWlasciwosci`, `rysujWlasciwosci`, `kopiujDoSchowka`, `faktyWl`, `poleWl`.
- Publiczny interfejs `properties-panel.js` (eksport): `filesPropertiesPanel({ key, rows, serwer, katalog, stamp, actions })`.
- Punkty styku: klasy z przedrostkiem `wlasciwosci-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `properties.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `properties.js` | moduł ES w programie głównym: okno uprawnień, schowek, pomocnicze elementy okien plików | administrator | tak |
| `properties-panel.js` | moduł ES pakietu `files`: panel Właściwości na `detail-panel` | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
