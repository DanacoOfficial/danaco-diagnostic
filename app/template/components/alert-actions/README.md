<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# alarmy-dzialania

## Cel
Wyciszanie alarmów, szybkie działania na alarmach, historia i informacje o wyciszeniach na pulpicie.

## Kto korzysta
- Moduły importujące: `components/alarm/alarm.js`, `components/alerts/alerts.js`, `components/repair-history/repair-history.js`, `components/dashboard/dashboard.js`, `components/details/details.js`, `common/view-rendering.js`.
- Tabela obszaru „Alarmy” (`alerts/alarms-view.js`) używa menu czasów wyciszenia z tego komponentu (`CZASY_WYCISZENIA_ALARMU`, `wyciszenieAlarmu`); karty działań w rozwiniętym wierszu pochodzą z `alarmyDzialaniaKarty`.
- Publiczny interfejs (eksporty): `CZASY_WYCISZENIA_ALARMU`, `wyciszenieAlarmu`, `koniecWyciszeniaTekst`, `plakietkaWyciszenia`, `alarmyDzialaniaKarty`, `alarmyDzialaniaSekcja`, `pobierzHistorieAlarmowGdyPotrzebna`.
- Punkty styku: klasy z przedrostkiem `alarmy-dzialania-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `alert-actions.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `alert-actions.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
