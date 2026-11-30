<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# plakietka

## Cel
Plakietka stanu z ikoną w kolorze poziomu (w normie, uwaga, krytyczne, informacja, neutralna).

## Kto korzysta
- Moduły importujące: `components/updates/updates.js`, `components/alarm/alarm.js`, `components/alert-actions/alert-actions.js`, `components/access/access.js`, `components/disks/disks.js`, `components/logs/logs.js`, `components/repair-history/repair-history.js`, `components/accounts/accounts.js`, `components/containers/containers.js`, `components/backups/backups.js`, `components/vms/vms.js`, `components/visits/visits.js`, `components/memory/memory.js`, `components/mail/mail.js`, `components/help/help.js`, `components/processor/processor.js`, `components/processes/processes.js`, `components/backup-point-restore/backup-point-restore.js`, `components/dashboard/dashboard.js`, `components/tutorial/tutorial.js`, `components/code-cli-sessions/code-cli-sessions.js`, `components/network/network.js`, `components/connection-state/connection-state.js`, `components/server-page/server-page.js`, `components/pages/pages.js`, `components/details/details.js`, `components/table/table.js`, `components/services/services.js`, `components/sites/sites.js`, `components/tasks/tasks.js`, `components/firewall/firewall.js`, `common/for-areas.js`.
- Publiczny interfejs (eksporty): `plakietka`, `plakietkaOceny`, `brakDanych`.
- Punkty styku: klasy z przedrostkiem `plakietka-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `badge.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `badge.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
