<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-miejsce

## Cel
Strona jednego miejsca Code CLI (`#/danaco-config/miejsce/<projekt>/<miejsce>`): zgodność z konfiguracją na każdym serwerze z rozbiciem na piętnaście elementów profilu i powodem przy każdym, ostatnie ocenione uruchomienie, wartości pól miejsca, treść sekcji, konfiguracja złożona i ostatnie zmiany. Prowadzi do formularza zmiany konfiguracji.

Klocki: `resource-state`, `page-tabs` (konto i miejsce), `section` + `fact-list` (pola, treść, konfiguracja złożona), `data-table` (elementy zgodności), lista zmian z `config-zmiany`.

## Kto korzysta
- Moduły importujące: `components/trash/trash.js` (rozdzielnik widoków).
- Publiczny interfejs (eksporty): `widokMiejscaConfig(t)`.
- Punkty styku: klasy z przedrostkiem `config-miejsce-` należą wyłącznie do tego komponentu; lista zmian pochodzi z `config-zmiany`, różnice z `roznice`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-profile.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-profile.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
