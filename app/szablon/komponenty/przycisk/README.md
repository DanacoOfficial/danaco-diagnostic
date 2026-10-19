# przycisk

## Cel
Przyciski akcji i ikon, grupy przycisków oraz powód wyłączenia przycisku napraw. Powód to brak logowania, brak połączenia albo proces, któremu sygnał nic nie zrobi (wątek jądra, proces zakończony).

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/serwery.js`, `komponenty/aktualizacje`, `komponenty/alarmy-dzialania`, `komponenty/automatyzacje`,
  `komponenty/centrum-napraw`, `komponenty/config-wersje`, `komponenty/config-zmiany`, `komponenty/danaco-too`, `komponenty/dostep`,
  `komponenty/dyski`, `komponenty/historia-napraw`, `komponenty/konta`, `komponenty/kontenery`, `komponenty/maszyny`, `komponenty/odwiedziny`,
  `komponenty/okno-naprawy`, `komponenty/polaczenia`, `komponenty/procesy`, `komponenty/sesje-claude`, `komponenty/siec`, `komponenty/uslugi`,
  `komponenty/uwierzytelnienia`, `komponenty/witryny`, `komponenty/wydania`, `komponenty/zadania`, `komponenty/zapora`, `komponenty/zlecenia`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `powodBlokadyNapraw(nazwa)`
  - `przyciskAkcji(o)`
  - `niemozliwoscWKomorce(p, klucz)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `przycisk-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `przycisk.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `przycisk.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
