# lista-stopniowa

## Cel
Lista pokazywana stopniowo: „Pokaż kolejne”, „Pokaż wszystkie”, „Zwiń listę”.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rysowanie-widoku.js`, `komponenty/aktualizacje`, `komponenty/alarmy`, `komponenty/alarmy-dzialania`,
  `komponenty/config-raport`, `komponenty/config-uruchomienia`, `komponenty/dyski`, `komponenty/historia-napraw`, `komponenty/kontenery`,
  `komponenty/odwiedziny`, `komponenty/pamiec`, `komponenty/procesy`, `komponenty/sesje-claude`, `komponenty/siec`, `komponenty/strony`,
  `komponenty/uslugi`, `komponenty/witryny`, `komponenty/zadania`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `ustawListe(klucz, wartosc, fokus)`
  - `listaStopniowa(o)`
  - `tabelaStopniowa(o)`
  - `ustawFokusPoLiscie()`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `lista-stopniowa-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `lista-stopniowa.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `lista-stopniowa.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
