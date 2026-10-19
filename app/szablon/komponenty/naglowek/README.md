# naglowek

## Cel
Nagłówek aplikacji: logo, nawigacja główna, przyciski, stan połączenia i przewijanie.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rysowanie-widoku.js`, `wspolne/uruchomienie.js`, `komponenty/panel-nawigacji`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `modelNawigacji()`
  - `wezelZnacznika(z)`
  - `rysujNawigacje()`
  - `przygotujPrzyciskiGorne()`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `naglowek-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `naglowek.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `naglowek.html` | stałe znaczniki komponentu wstawiane do kontenera `data-komponent` przy składaniu strony | administrator | tak |
| `naglowek.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
