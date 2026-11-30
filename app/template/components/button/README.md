<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# przycisk

## Cel
Przyciski akcji i ikon, grupy przycisków, powód wyłączenia przycisku napraw (brak logowania, brak połączenia) i opis procesu, któremu sygnał nic nie zrobi (wątek jądra, proces zakończony).

## Kto korzysta
- Moduły importujące: `components/updates/updates.js`, `components/alert-actions/alert-actions.js`, `components/access/access.js`, `components/disks/disks.js`, `components/repair-history/repair-history.js`, `components/accounts/accounts.js`, `components/containers/containers.js`, `components/vms/vms.js`, `components/visits/visits.js`, `components/repair-window/repair-window.js`, `components/processes/processes.js`, `components/code-cli-sessions/code-cli-sessions.js`, `components/services/services.js`, `components/sites/sites.js`, `components/tasks/tasks.js`, `components/firewall/firewall.js`, `common/servers.js`.
- Publiczny interfejs (eksporty): `powodBlokadyNapraw`, `przyciskAkcji`, `niemozliwoscWKomorce`, `przyciskKopiuj` (przycisk „Kopiuj”: tekst do schowka; używają go widoki sesji i widoki Poczty z pakietu).
- Punkty styku: klasy z przedrostkiem `przycisk-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `button.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `button.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
