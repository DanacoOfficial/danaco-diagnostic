<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# serwery-dodawanie

## Cel
Dodawanie i usuwanie serwerów: widok `#/dodaj-serwer` w pakiecie na żądanie „server-add” (formularz na `form` + `form-actions` z oknem potwierdzenia, postęp kroków i klucz publiczny), a w programie głównym warunek zmian (`moznaZmieniacSerwery`) i akcje strony serwera (`akcjeSerwera`), w których usunięcie serwera, zmiana kontroli i usunięcie tylko z listy idą przez okno potwierdzenia. Selektory testów: `data-widok="server-add"`, `data-form="server-add"`, `data-section` (`dodawanie-postep`, `dodawanie-klucz`), `data-akcja` (`remove-server`, `remove-from-list`, `toggle-monitoring`, `another`, `retry`).

## Kto korzysta
- Moduły importujące: `components/editor/editor.js`, `components/explorer/explorer.js`, `components/path-element/path-element.js`, `components/repair-history/repair-history.js`, `components/trash/trash.js`, `components/header/header.js`, `components/mail/mail.js`, `components/backup-point-restore/backup-point-restore.js`, `components/dashboard/dashboard.js`, `components/server-page/server-page.js`, `components/terminal/terminal.js`.
- Publiczny interfejs (eksporty): `moznaZmieniacSerwery`, `akcjeSerwera` (`server-addition.js`); `serverAddView` (`server-add.js`).
- Punkty styku: klasy z przedrostkiem `serwery-dodawanie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `server-addition.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `server-addition.js` | program główny: `moznaZmieniacSerwery` i `akcjeSerwera` (usunięcie serwera i zmiana kontroli przez okno `confirm`) | administrator | tak |
| `server-add.js` | widok „Dodaj serwer” (pakiet „server-add”): `form` + `form-actions`, postęp w `section` + `Resource` i `fact-list`, klucz publiczny | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
