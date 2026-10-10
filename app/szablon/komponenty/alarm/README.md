# alarm

## Cel
Karta jednego alarmu: poziom, treść, rada, odnośniki do elementu i działania (wyciszenie).

## Kto korzysta
- Moduły importujące: `komponenty/aktualizacje/aktualizacje.js`, `komponenty/alarmy-dzialania/alarmy-dzialania.js`, `komponenty/alarmy/alarmy.js`, `komponenty/kopie/kopie.js`, `komponenty/pulpit/pulpit.js`, `komponenty/strona-serwera/strona-serwera.js`, `komponenty/szczegoly/szczegoly.js`, `wspolne/rysowanie-widoku.js`, `wspolne/serwery.js`.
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
