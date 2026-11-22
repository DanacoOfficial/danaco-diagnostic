<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# tresc

## Cel
Obszar treści strony, w którym rysowany jest widok.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `tresc-*` budują moduły `components/updates/updates.js`, `components/assistant/assistant.js`, `components/banner/banner.js`, `components/logs/logs.js`, `components/editor/editor.js`, `components/containers/containers.js`, `components/backups/backups.js`, `components/trash/trash.js`, `components/stepped-list/stepped-list.js`, `components/login/login.js`.
- Punkty styku: klasy z przedrostkiem `tresc-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `content.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
