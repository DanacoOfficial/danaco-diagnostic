<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# link-akcji

## Cel
Odnośnik w postaci tekstu wykonujący działanie na wierszu tabeli.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `link-akcji-*` budują moduły `components/access/access.js`, `components/explorer/explorer.js`, `components/backups/backups.js`, `components/trash/trash.js`, `components/mail/mail.js`, `components/backup-point-restore/backup-point-restore.js`, `components/terminal/terminal.js`, `components/permissions/permissions.js`, `components/properties/properties.js`.
- Punkty styku: klasy z przedrostkiem `link-akcji-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `action-link.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
