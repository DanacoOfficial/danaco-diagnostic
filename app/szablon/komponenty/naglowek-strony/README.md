# naglowek-strony

## Cel
Pasmo nagłówka strony: okruszki, tytuł, opis, akcje i karta „w skrócie”.
Nadtytuł pasma ma klasy `k-nadtytul` i `k-kicker` (alias do fali 3), wstęp — `k-wstep` i `naglowek-strony-wstep`.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rysowanie-widoku.js`, `komponenty/dostepy`, `komponenty/konta-modelu`, `komponenty/koszty`, `komponenty/pulpit`,
  `komponenty/sesje-claude`, `komponenty/strona-serwera`, `komponenty/strony`, `komponenty/szczegoly`, `komponenty/wydania`, `komponenty/zadania`,
  `komponenty/zakladka-config`, `komponenty/zlecenia`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `kartaSkrotu(wiersze, tytul)`
  - `naglowekStrony(w)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `naglowek-strony-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `naglowek-strony.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `naglowek-strony.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
