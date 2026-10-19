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
  - `kartaBrakuLacznosci(nazwa, powod, pozycja)` — Karta „Brak łączności” z serwerem (pulpit): ten sam układ co karta alarmu — klasy `alarm-*` należą do tego komponentu — ale bez działań alarmu i z odnośnikiem do strony serwera zamiast do szczegółów alarmu (alarmu w stanie serwera wtedy nie ma).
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
