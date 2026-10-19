# dymek

## Cel
Dymki z opisami przy najechaniu i przy fokusie z klawiatury oraz opisy elementów z katalogu opisów.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rysowanie-widoku.js`, `wspolne/uruchomienie.js`, `komponenty/asystent`, `komponenty/edytor`, `komponenty/kosz`,
  `komponenty/maszyny`, `komponenty/odwiedziny`, `komponenty/okno-naprawy`, `komponenty/tabela`, `komponenty/wstega`, `komponenty/wykres`,
  `komponenty/zaznaczanie-hurtowe`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `dymek`
  - `opisZRejestru(ref)`
  - `pokazDymek(cel, tekst, x)`
  - `ukryjDymek()`
  - `odswiezDymek()`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `dymek-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `dymek.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `dymek.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
