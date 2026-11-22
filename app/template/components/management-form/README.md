<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# formularz-zarzadzania

## Cel
Wspólny układ formularzy działań zarządzających serwerem (konta, zapora, dzienniki, kontenery, dyski).

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `formularz-zarzadzania-*` budują moduły `components/updates/updates.js`, `components/access/access.js`, `components/disks/disks.js`, `components/logs/logs.js`, `components/explorer/explorer.js`, `components/accounts/accounts.js`, `components/containers/containers.js`, `components/visits/visits.js`, `components/processes/processes.js`, `components/services/services.js`.
- Punkty styku: klasy z przedrostkiem `formularz-zarzadzania-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `management-form.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
