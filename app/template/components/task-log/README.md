<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# dziennik-zadania

## Cel
Blok z wierszami dziennika (wynik zadania, usługi, kontenera) o stałej wysokości z przewijaniem.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `dziennik-zadania-*` budują moduły `components/updates/updates-view.js` (dziennik zadania instalacji), `components/containers/containers.js`, `components/backups/backups.js`, `components/services/services.js`, `components/tasks/tasks.js`.
- Punkty styku: klasy z przedrostkiem `dziennik-zadania-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `task-log.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
