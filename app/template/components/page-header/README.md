<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# page-header

## Cel
Szkielet strony: pasek `[← Wstecz]` + okruszki z rejestru tras (na telefonie przyklejony pod nagłówkiem programu, dwa ostatnie poziomy), pasmo z tytułem i plakietką, świeżością odczytu z ⟳ (komponent `freshness`) w prawym górnym rogu, opisem, jednym miejscem akcji (akcja główna + „Więcej ▾” z `action-menu`), kartami (`page-tabs`) i kartą „w skrócie”.
Opis widoku (`w`) ma pola szkieletu: `actions` (`{ main, more }`), `tabs`, `back`, `freshness`, `refresh` (`false` wyłącza element); `zlozWidok` uzupełnia je domyślnie z rejestru tras, więc widok bez zmian treści dostaje Wstecz, okruszki i odświeżanie. Stany odczytu: bieżący, ręczny, nieaktualny, brak połączenia.
Komponent nazywał się `naglowek-strony` (zmieniono nazwę katalogu i plików). Klasy CSS mają dziś przedrostek `header-strony-`; nazwy eksportów zostały bez zmian, żeby widoki i testy z innych gałęzi działały bez przepisywania; selektory `data-*` (`data-akcja`, `data-karta`, `data-stan-odczytu`) są niezmienne.

## Kto korzysta
- Moduły importujące: `components/dashboard/dashboard.js`, `components/code-cli-sessions/code-cli-sessions.js`, `components/server-page/server-page.js`, `components/pages/pages.js`, `components/details/details.js`, `components/tasks/tasks.js`, `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `kartaSkrotu`, `naglowekStrony`, `navigationBar`.
- Punkty styku: klasy z przedrostkiem `naglowek-strony-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `page-header.css` | arkusz stylów komponentu (klasy z przedrostkiem `naglowek-strony-`) | administrator | tak |
| `page-header.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
