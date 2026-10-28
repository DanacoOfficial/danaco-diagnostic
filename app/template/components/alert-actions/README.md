# alarmy-dzialania

## Cel
Wyciszanie alarmów, szybkie działania na alarmach, historia i informacje o wyciszeniach na pulpicie.

## Kto korzysta
- Moduły importujące: `components/alarm/alarm.js`, `components/alerts/alerts.js`, `components/repair-history/repair-history.js`, `components/pulpit/pulpit.js`, `components/details/details.js`, `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `CZASY_WYCISZENIA_ALARMU`, `wyciszenieAlarmu`, `koniecWyciszeniaTekst`, `plakietkaWyciszenia`, `alarmyDzialaniaKarty`, `alarmyDzialaniaSekcja`, `pobierzHistorieAlarmowGdyPotrzebna`, `alarmyDzialaniaHistoria`, `alarmyDzialaniaInformacje`.
- Punkty styku: klasy z przedrostkiem `alarmy-dzialania-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `alert-actions.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `alert-actions.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
