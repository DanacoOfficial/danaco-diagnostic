# plakietka

## Cel
Plakietka stanu z ikoną w kolorze poziomu: w normie, ostrzeżenie, krytyczne, informacja albo neutralna. Poziom ostrzeżenia ma w kodzie identyfikator `uwaga`.
Wariant `ryzyko` (argument `wariant`, klasa `plakietka-ryzyko`) to plakietka poziomu ryzyka naprawy z `ryzykoPlakietka` (`wspolne/dla-obszarow.js`): kolory z poziomu, pogrubienie, rozmiar 0,875 rem i zawijanie tekstu jak w zdaniu obok.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/dla-obszarow.js`, `wspolne/elementy-config.js`, `komponenty/aktualizacje`, `komponenty/alarm`,
  `komponenty/alarmy-dzialania`, `komponenty/automatyzacje`, `komponenty/centrum-napraw`, `komponenty/config-alarmy`, `komponenty/config-code-cli`,
  `komponenty/config-edycja`, `komponenty/config-historia-zasobow`, `komponenty/config-instrukcja`, `komponenty/config-miejsce`,
  `komponenty/config-nowe-miejsce`, `komponenty/config-podglad-zasobu`, `komponenty/config-polityka`, `komponenty/config-publikacja`,
  `komponenty/config-raport`, `komponenty/config-uruchomienia`, `komponenty/config-wersje`, `komponenty/config-zmiany`, `komponenty/danaco-too`,
  `komponenty/dostep`, `komponenty/dostepy`, `komponenty/dyski`, `komponenty/dzienniki`, `komponenty/historia-napraw`, `komponenty/hooki`,
  `komponenty/konfiguracja-edycja`, `komponenty/konfiguracja-historia`, `komponenty/konfiguracja-plik`, `komponenty/konfiguracja-wdrozenie`,
  `komponenty/konta`, `komponenty/konta-modelu`, `komponenty/kontenery`, `komponenty/kopie`, `komponenty/koszty`, `komponenty/maszyny`,
  `komponenty/odwiedziny`, `komponenty/pamiec`, `komponenty/poczta`, `komponenty/polaczenia`, `komponenty/pomoc`, `komponenty/procesor`,
  `komponenty/procesy`, `komponenty/przywracanie-kopii`, `komponenty/pulpit`, `komponenty/repozytorium-konfiguracji`, `komponenty/samouczek`,
  `komponenty/sesje-claude`, `komponenty/siec`, `komponenty/stan-polaczenia`, `komponenty/strona-serwera`, `komponenty/strony`,
  `komponenty/szczegoly`, `komponenty/tabela`, `komponenty/uslugi`, `komponenty/ustawienia-asystenta`, `komponenty/uwierzytelnienia`,
  `komponenty/witryny`, `komponenty/wydania`, `komponenty/zadania`, `komponenty/zapora`, `komponenty/zlecenia`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `plakietka(poziom, tekst, opis, klucz, wariant)`
  - `plakietkaOceny(poziom, klucz)`
  - `brakDanych()`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `plakietka-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `plakietka.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `plakietka.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
