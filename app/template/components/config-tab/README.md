<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# zakladka-config

## Cel
Powłoka zakładki Danaco Config w temacie „Narzędzia”: nagłówek strony, zakładki (uruchomienia, alarmy, raport, wersje Code CLI, konfiguracja, historia zmian), stany ładowania i błędu raportu oraz liczby w skrócie. Treść każdej zakładki buduje osobny komponent.

Klocki: karty jako `page-tabs` w szkielecie strony, stan odczytu raportu przez `resource-state`, akcje przez `confirm`.

## Kto korzysta
- Moduły importujące: `components/trash/trash.js` (rozdzielnik widoków), komponenty zakładek (`naglowekConfig`, `polaczonyZUsluga`).
- Publiczny interfejs (eksporty): `widokZakladkiConfig`, `naglowekConfig`, `okruszkiConfig`, `polaczonyZUsluga`, `statystykiRaportu`.
- Dane: `common/config-data.js` (odczyty `GET /api/danaco-config/*`), logika bez DOM: `common/config-model.js`.
- Punkty styku: klasy z przedrostkiem `zakladka-config-` należą wyłącznie do tego komponentu; adresy `#/danaco-config[/<zakładka>]` w `common/routes.js`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-tab.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-tab.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
