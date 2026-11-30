<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# pole

## Cel
Pola formularzy: etykieta, pole tekstowe, lista wyboru, wyszukiwanie i podpowiedzi.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `pole-*` budują moduły `components/updates/updates.js`, `components/assistant/assistant.js`, `components/logs/logs.js`, `components/editor/editor.js`, `components/explorer/explorer.js`, `components/filters/filters.js`, `components/repair-history/repair-history.js`, `components/accounts/accounts.js`, `components/trash/trash.js`, `components/login/login.js`.
- Punkty styku: klasy z przedrostkiem `pole-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `field.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
