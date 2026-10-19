# tabela

## Cel
Tabela danych z priorytetami kolumn, trybem kart na wąskim ekranie i nawigacją strzałkami.
W trybie kart (`data-dopasowanie="karty"`) `dopasujTabele` nakłada na nagłówek klasę ogólną `tylko-czytnik` i zdejmuje ją przed każdym pomiarem. Typografię etykiet czyta ze zmiennych motywu `--rozmiar-etykiety` i `--odstep-etykiety`.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rysowanie-widoku.js`, `wspolne/uruchomienie.js`, `komponenty/aktualizacje`, `komponenty/automatyzacje`,
  `komponenty/centrum-napraw`, `komponenty/config-alarmy`, `komponenty/config-edycja`, `komponenty/config-miejsce`, `komponenty/config-raport`,
  `komponenty/config-uruchomienia`, `komponenty/dyski`, `komponenty/dzienniki`, `komponenty/historia-napraw`, `komponenty/konta`,
  `komponenty/kontenery`, `komponenty/lista-stopniowa`, `komponenty/maszyny`, `komponenty/odwiedziny`, `komponenty/pamiec`, `komponenty/polaczenia`,
  `komponenty/procesor`, `komponenty/procesy`, `komponenty/sesje-claude`, `komponenty/siec`, `komponenty/strony`, `komponenty/uslugi`,
  `komponenty/uwierzytelnienia`, `komponenty/witryny`, `komponenty/zadania`, `komponenty/zapora`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `normalizujSiatki(korzen)`
  - `tabela(o0)`
  - `dopasujTabele(kontener)`
  - `zaplanujDopasowanieTabel()`
  - `linkWiersza(tekst, adres, opis)`
  - `drugaLinia(tekst, mono, opis)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `tabela-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `tabela.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `tabela.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
