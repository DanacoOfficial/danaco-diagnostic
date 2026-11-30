<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# filtry

## Cel
Filtry list: jeden zwarty pasek — pole szukania i listy rozwijane (rodzaj/stan i wymiary: projekt, ważność, serwer, konto…) z liczbą pozycji przy każdej opcji, znaczniki aktywnych filtrów z „×”, „Wyczyść” i zapamiętanie ustawień każdej listy w przeglądarce (`localStorage` `danaco-diagnostic-filtry`, do 120 list). Dopasowanie wierszy do filtra.

## Kto korzysta
- Moduły importujące: `components/alerts/alerts.js`, `components/disks/disks.js`, `components/repair-history/repair-history.js`, `components/containers/containers.js`, `components/mail/mail.js`, `components/processes/processes.js`, `components/code-cli-sessions/code-cli-sessions.js`, `components/services/services.js`, `components/sites/sites.js`, `components/tasks/tasks.js`.
- Publiczny interfejs (eksporty): `filtrListy`, `zmienFiltr`, `wyczyscFiltr`, `wartoscWymiaru`, `filtry`, `pustyPoFiltrze`, `pasujeDoTekstu`.
- Punkty styku: klasy z przedrostkiem `filtry-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `filters.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `filters.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
