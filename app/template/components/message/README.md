<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# komunikat

## Cel
Komunikat w bloku (uwaga, informacja, błąd) i pusty stan listy.

## Kto korzysta
- Moduły importujące: `components/updates/updates.js`, `components/alert-actions/alert-actions.js`, `components/alerts/alerts.js`, `components/access/access.js`, `components/disks/disks.js`, `components/editor/editor.js`, `components/explorer/explorer.js`, `components/repair-history/repair-history.js`, `components/containers/containers.js`, `components/backups/backups.js`, `components/trash/trash.js`, `components/vms/vms.js`, `components/visits/visits.js`, `components/memory/memory.js`, `components/mail/mail.js`, `components/processor/processor.js`, `components/processes/processes.js`, `components/profile/profile.js`, `components/backup-point-restore/backup-point-restore.js`, `components/dashboard/dashboard.js`, `components/tutorial/tutorial.js`, `components/server-addition/server-addition.js`, `components/code-cli-sessions/code-cli-sessions.js`, `components/network/network.js`, `components/area-page/area-page.js`, `components/server-page/server-page.js`, `components/pages/pages.js`, `components/details/details.js`, `components/phone/phone.js`, `components/terminal/terminal.js`, `components/permissions/permissions.js`, `components/services/services.js`, `components/assistant-settings/assistant-settings.js`, `components/sites/sites.js`, `components/properties/properties.js`, `components/chart/chart.js`, `components/tasks/tasks.js`, `components/firewall/firewall.js`, `common/servers.js`, `common/management.js`.
- Publiczny interfejs (eksporty): `komunikat`, `pustyKomunikat`, `niedostepna`.
- Punkty styku: klasy z przedrostkiem `komunikat-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `message.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `message.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
