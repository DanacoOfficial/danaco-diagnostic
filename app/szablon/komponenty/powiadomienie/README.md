# powiadomienie

## Cel
Powiadomienia przemijające i ogłoszenia dla czytników ekranu.
Zmienna `--komunikaty-wysokosc` (ustawia ją `powiadomienie.js` na elemencie `<html>`) niesie wysokość kontenera komunikatów programu z odstępem 8 px; do 599 px powiadomienia stoją o tyle wyżej, żeby nie zasłaniały komunikatów.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rysowanie-widoku.js`, `komponenty/asystent`, `komponenty/baner`, `komponenty/dostep`, `komponenty/dzienniki`,
  `komponenty/eksplorator`, `komponenty/element-sciezki`, `komponenty/historia-napraw`, `komponenty/konfiguracja-edycja`,
  `komponenty/konfiguracja-historia`, `komponenty/logowanie`, `komponenty/naglowek`, `komponenty/okno-naprawy`, `komponenty/pasek-wierzch`,
  `komponenty/propozycja-powiadomien`, `komponenty/przycisk`, `komponenty/terminal`, `komponenty/ustawienia-asystenta`,
  `komponenty/zaznaczanie-hurtowe`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `powiadom(tekst, rodzaj)`
  - `oglos(tekst)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `powiadomienie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `powiadomienie.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `powiadomienie.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
