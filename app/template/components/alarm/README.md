<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# alarm

## Cel
Karta jednego alarmu: poziom, treść, rada, odnośniki do elementu i działania (wyciszenie).

## Kto korzysta
- Moduły importujące: `components/updates/updates.js`, `components/alert-actions/alert-actions.js`, `components/alerts/alerts.js`, `components/backups/backups.js`, `components/dashboard/dashboard.js`, `components/server-page/server-page.js`, `components/details/details.js`, `common/view-rendering.js`, `common/servers.js`.
- Publiczny interfejs (eksporty): `KOLEJNOSC_ALARMOW`, `ETYKIETY_ALARMOW`, `liczbaAlarmow`, `alarmyPosortowane`, `adresElementuAlarmu`, `kartaAlarmu`.
- Punkty styku: klasy z przedrostkiem `alarm-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `alarm.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `alarm.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
