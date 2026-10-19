# kopie

## Cel
Obszar „Kopie”: stan kopii zapasowych, starsze sesje i dziennik sesji kopii.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`, `komponenty/aktualizacje`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `ocenaObszaruKopie(ctx)`
  - `odczytyNaZadanieDostepne()` — Strony wyników pobieranych na żądanie (starsze kopie, historia instalacji): kolejne strony dopisują się do listy bez powtórzeń.
  - `stronaOdczytu(klucz)`
  - `async pobierzStroneOdczytu(serwer, odczyt, strona, parametry, opcje)`
  - `trescKopie(ctx)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `kopie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `kopie.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `kopie.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
