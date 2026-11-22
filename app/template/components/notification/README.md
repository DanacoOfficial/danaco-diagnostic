<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# powiadomienie

## Cel
Powiadomienia przemijające i ogłoszenia dla czytników ekranu.

## Kto korzysta
- Moduły importujące: `components/assistant/assistant.js`, `components/banner/banner.js`, `components/access/access.js`, `components/logs/logs.js`, `components/explorer/explorer.js`, `components/path-element/path-element.js`, `components/repair-history/repair-history.js`, `components/login/login.js`, `components/header/header.js`, `components/repair-window/repair-window.js`, `components/top-bar/top-bar.js`, `components/notifications-proposal/notifications-proposal.js`, `components/button/button.js`, `components/terminal/terminal.js`, `components/assistant-settings/assistant-settings.js`, `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `powiadom`, `oglos`.
- Scalanie: identyczne powiadomienie (ten sam tekst i rodzaj) w ciągu 5 s od poprzedniego nie tworzy drugiego okienka, tylko podnosi licznik „×N” (`[data-powiadomienie-licznik]`) i wydłuża wyświetlanie od ostatniego zdarzenia. Reguły bez DOM: `common/notification-model.js` (`registerNotice`, `noticeCountLabel`, `noticeDuration`); okienko ma `data-powiadomienie="ok|blad|info"`. Nie dotyczy toastu „Cofnij” z `confirm` (`undoableAction`).
- Punkty styku: klasy z przedrostkiem `powiadomienie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `notification.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `notification.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
