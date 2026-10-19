# alarmy-dzialania

## Cel
Wyciszanie alarmów, szybkie działania na alarmach, historia i informacje o wyciszeniach na pulpicie.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rysowanie-widoku.js`, `komponenty/alarm`, `komponenty/alarmy`, `komponenty/historia-napraw`, `komponenty/pulpit`,
  `komponenty/szczegoly`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `CZASY_WYCISZENIA_ALARMU` — `okres` to gotowa fraza z przyimkiem („Wycisz alarm ” + okres), bo „do rana” nie łączy się z „na” (A08-06); `tekst` jest etykietą przycisku i faktem „Na jak długo”.
  - `wyciszenieAlarmu(a)`
  - `koniecWyciszeniaTekst(w)`
  - `plakietkaWyciszenia(w, klucz)`
  - `alarmyDzialaniaKarty(a, nazwa, st)`
  - `alarmyDzialaniaSekcja(a, nazwa, st)`
  - `pobierzHistorieAlarmowGdyPotrzebna(t)`
  - `alarmyDzialaniaHistoria(ctx)`
  - `alarmyDzialaniaInformacje(informacje)` — Pulpit: informacje (alarmy bez pilności) w osobnym bloku, także gdy są poważniejsze problemy.
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `alarmy-dzialania-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `alarmy-dzialania.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `alarmy-dzialania.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
