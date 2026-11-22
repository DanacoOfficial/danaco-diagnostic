<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# lista-stopniowa

## Cel
Lista pokazywana stopniowo: „Pokaż kolejne”, „Pokaż wszystkie”, „Zwiń listę”.

## Kto korzysta
- Moduły importujące: `components/updates/updates.js`, `components/alert-actions/alert-actions.js`, `components/alerts/alerts.js`, `components/disks/disks.js`, `components/repair-history/repair-history.js`, `components/containers/containers.js`, `components/visits/visits.js`, `components/memory/memory.js`, `components/processes/processes.js`, `components/code-cli-sessions/code-cli-sessions.js`, `components/network/network.js`, `components/pages/pages.js`, `components/services/services.js`, `components/sites/sites.js`, `components/tasks/tasks.js`, `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `ustawListe`, `listaStopniowa`, `tabelaStopniowa`, `ustawFokusPoLiscie`.
- Punkty styku: klasy z przedrostkiem `lista-stopniowa-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `stepped-list.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `stepped-list.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
