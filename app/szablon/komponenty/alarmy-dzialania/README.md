# alarmy-dzialania

## Cel
Wyciszanie alarmów, szybkie działania na alarmach, historia i informacje o wyciszeniach na pulpicie.

## Kto korzysta
- Moduły importujące: `komponenty/alarm/alarm.js`, `komponenty/alarmy/alarmy.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/pulpit/pulpit.js`, `komponenty/szczegoly/szczegoly.js`, `wspolne/rysowanie-widoku.js`.
- Tabela obszaru „Alarmy” (`alarmy/alarms-view.js`) używa menu czasów wyciszenia z tego komponentu (`CZASY_WYCISZENIA_ALARMU`, `wyciszenieAlarmu`); karty działań w rozwiniętym wierszu pochodzą z `alarmyDzialaniaKarty`.
- Publiczny interfejs (eksporty): `CZASY_WYCISZENIA_ALARMU`, `wyciszenieAlarmu`, `koniecWyciszeniaTekst`, `plakietkaWyciszenia`, `alarmyDzialaniaKarty`, `alarmyDzialaniaSekcja`, `pobierzHistorieAlarmowGdyPotrzebna`, `alarmyDzialaniaHistoria`, `alarmyDzialaniaInformacje`.
- Punkty styku: klasy z przedrostkiem `alarmy-dzialania-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `alarmy-dzialania.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `alarmy-dzialania.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
