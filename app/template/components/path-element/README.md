<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# element-sciezki

## Cel
Pełna ścieżka pliku albo katalogu z działaniami (kopiowanie, otwarcie w eksploratorze, edytorze i terminalu).

## Kto korzysta
- Moduły importujące: `components/access/access.js`, `components/disks/disks.js`, `components/repair-history/repair-history.js`, `components/accounts/accounts.js`, `components/containers/containers.js`, `components/vms/vms.js`, `components/processes/processes.js`, `components/details/details.js`, `components/sites/sites.js`, `components/tasks/tasks.js`.
- Publiczny interfejs (eksporty): `elementSciezki`.
- Punkty styku: klasy z przedrostkiem `element-sciezki-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `path-element.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `path-element.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
