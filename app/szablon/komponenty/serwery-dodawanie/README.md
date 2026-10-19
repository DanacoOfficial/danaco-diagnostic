# serwery-dodawanie

## Cel
Dodawanie i usuwanie serwerów: formularz, postęp kroków i klucz publiczny. Pole „Konto SSH” podpowiada konto właściciela `danaco-official`
(stała `DOMYSLNE_KONTO_SSH`; zaplecze przyjmuje tę samą wartość, gdy żądanie jej nie podaje).

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/widoki.js`, `komponenty/edytor`, `komponenty/eksplorator`, `komponenty/element-sciezki`, `komponenty/historia-napraw`,
  `komponenty/kosz`, `komponenty/naglowek`, `komponenty/poczta`, `komponenty/przywracanie-kopii`, `komponenty/pulpit`, `komponenty/strona-serwera`,
  `komponenty/terminal`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `moznaZmieniacSerwery()`
  - `widokDodajSerwer()`
  - `akcjeSerwera(nazwa)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `serwery-dodawanie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `serwery-dodawanie.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `serwery-dodawanie.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
