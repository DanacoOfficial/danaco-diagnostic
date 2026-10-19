# alarm

## Cel
Karta jednego alarmu: poziom, treść, rada, odnośniki do elementu i działania (wyciszenie).

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rysowanie-widoku.js`, `wspolne/serwery.js`, `komponenty/aktualizacje`, `komponenty/alarmy`,
  `komponenty/alarmy-dzialania`, `komponenty/config-alarmy`, `komponenty/kopie`, `komponenty/pulpit`, `komponenty/strona-serwera`,
  `komponenty/szczegoly`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `KOLEJNOSC_ALARMOW`
  - `ETYKIETY_ALARMOW`
  - `liczbaAlarmow(st, poziom)`
  - `alarmyPosortowane(st)`
  - `adresElementuAlarmu(nazwa, a, st)` — Adres elementu, którego dotyczy alarm (strona szczegółów albo obszar).
  - `kartaAlarmu(a, nazwa, st, opcje)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `alarm-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `alarm.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `alarm.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
