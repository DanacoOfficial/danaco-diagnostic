# serwery-dodawanie

## Cel
Dodawanie i usuwanie serwerów: formularz, postęp kroków i klucz publiczny. Pole „Konto SSH” podpowiada konto właściciela `danaco-official`
(stała `DOMYSLNE_KONTO_SSH`; zaplecze przyjmuje tę samą wartość, gdy żądanie jej nie podaje).

## Kto korzysta
- Moduły importujące: `komponenty/edytor/edytor.js`, `komponenty/eksplorator/eksplorator.js`, `komponenty/element-sciezki/element-sciezki.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/kosz/kosz.js`, `komponenty/naglowek/naglowek.js`, `komponenty/poczta/poczta.js`, `komponenty/przywracanie-kopii/przywracanie-kopii.js`, `komponenty/pulpit/pulpit.js`, `komponenty/strona-serwera/strona-serwera.js`, `komponenty/terminal/terminal.js`.
- Publiczny interfejs (eksporty): `moznaZmieniacSerwery`, `widokDodajSerwer`, `akcjeSerwera`.
- Punkty styku: klasy z przedrostkiem `serwery-dodawanie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `serwery-dodawanie.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `serwery-dodawanie.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
