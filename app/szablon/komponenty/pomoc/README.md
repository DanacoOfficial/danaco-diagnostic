# pomoc

## Cel
Ekran „Pomoc”: rozdziały, słowniczek i strona „brak strony”.
Układ strony to ogólny `uklad-obszaru`. Klasa `pomoc-obszary` zeruje odstęp panelu rozdziałów nad treścią (`--obszary-odstep-gorny: 0px`), bo panel nie ma przycisku rozwijania i na telefonie jest ukryty.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/widoki.js`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `widokPomoc(t)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `pomoc-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `pomoc.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `pomoc.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
