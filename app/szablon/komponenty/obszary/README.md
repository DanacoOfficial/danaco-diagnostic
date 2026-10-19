# obszary

## Cel
Panel obszarów serwera: lista obszarów z licznikami uwag i przełącznik serwera.
Klasa `obszary-przyklejone` (modyfikator panelu): do 1199 px panel stoi nad treścią z odstępem (zmienna `--obszary-odstep-gorny`, domyślnie 24 px), od 1200 px jest przyklejony do górnej krawędzi okna i przewija się własnym paskiem. Nakładają ją `panelObszarow` i widok pomocy.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/strona-obszaru`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `panelObszarow(nazwa, aktywny, oceny)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `obszary-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `obszary.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `obszary.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
