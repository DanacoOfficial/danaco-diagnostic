# komunikat

## Cel
Komunikat w bloku (uwaga, informacja, błąd) i pusty stan listy.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/elementy-config.js`, `wspolne/pakiet-na-zadanie.js`, `wspolne/serwery.js`, `wspolne/zarzadzanie.js`,
  `komponenty/aktualizacje`, `komponenty/alarmy`, `komponenty/alarmy-dzialania`, `komponenty/automatyzacje`, `komponenty/centrum-napraw`,
  `komponenty/config-alarmy`, `komponenty/config-code-cli`, `komponenty/config-edycja`, `komponenty/config-historia-zasobow`,
  `komponenty/config-instrukcja`, `komponenty/config-mcp`, `komponenty/config-miejsce`, `komponenty/config-nowe-miejsce`,
  `komponenty/config-podagenci`, `komponenty/config-podglad-zasobu`, `komponenty/config-polityka`, `komponenty/config-publikacja`,
  `komponenty/config-uruchomienia`, `komponenty/config-wersje`, `komponenty/config-zasoby`, `komponenty/config-zmiany`,
  `komponenty/config-zmienne-danaco`, `komponenty/danaco-too`, `komponenty/dostep`, `komponenty/dostepy`, `komponenty/dyski`, `komponenty/edytor`,
  `komponenty/eksplorator`, `komponenty/historia-napraw`, `komponenty/hooki`, `komponenty/konfiguracja-edycja`, `komponenty/konfiguracja-historia`,
  `komponenty/konfiguracja-plik`, `komponenty/konfiguracja-wdrozenie`, `komponenty/konta-modelu`, `komponenty/kontenery`, `komponenty/kopie`,
  `komponenty/kosz`, `komponenty/koszty`, `komponenty/maszyny`, `komponenty/odwiedziny`, `komponenty/pamiec`, `komponenty/poczta`,
  `komponenty/polaczenia`, `komponenty/procesor`, `komponenty/procesy`, `komponenty/profil`, `komponenty/przywracanie-kopii`, `komponenty/pulpit`,
  `komponenty/repozytorium-konfiguracji`, `komponenty/roznice`, `komponenty/samouczek`, `komponenty/serwery-dodawanie`, `komponenty/sesje-claude`,
  `komponenty/siec`, `komponenty/strona-obszaru`, `komponenty/strona-serwera`, `komponenty/strony`, `komponenty/szczegoly`, `komponenty/telefon`,
  `komponenty/terminal`, `komponenty/uprawnienia`, `komponenty/uslugi`, `komponenty/ustawienia-asystenta`, `komponenty/uwierzytelnienia`,
  `komponenty/witryny`, `komponenty/wlasciwosci`, `komponenty/wydania`, `komponenty/wykres`, `komponenty/zadania`, `komponenty/zakladka-config`,
  `komponenty/zapora`, `komponenty/zlecenia`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `komunikat(poziom, tekst, dodatki)`
  - `pustyKomunikat(tekst, poziom)`
  - `niedostepna(obiekt)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `komunikat-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `komunikat.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `komunikat.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
