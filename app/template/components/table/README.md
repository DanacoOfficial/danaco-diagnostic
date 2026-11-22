<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# tabela

## Cel
Tabela danych z priorytetami kolumn, trybem kart na wąskim ekranie i nawigacją strzałkami.

## Kto korzysta
- Moduły importujące: `components/updates/updates.js`, `components/disks/disks.js`, `components/logs/logs.js`, `components/repair-history/repair-history.js`, `components/accounts/accounts.js`, `components/containers/containers.js`, `components/stepped-list/stepped-list.js`, `components/vms/vms.js`, `components/visits/visits.js`, `components/memory/memory.js`, `components/processor/processor.js`, `components/processes/processes.js`, `components/code-cli-sessions/code-cli-sessions.js`, `components/network/network.js`, `components/pages/pages.js`, `components/services/services.js`, `components/sites/sites.js`, `components/tasks/tasks.js`, `components/firewall/firewall.js`, `common/view-rendering.js`, `common/launch.js`.
- Publiczny interfejs (eksporty): `normalizujSiatki`, `tabela`, `dopasujTabele`, `zaplanujDopasowanieTabel`, `linkWiersza`, `drugaLinia`.
- Punkty styku: klasy z przedrostkiem `tabela-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `table.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `table.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
