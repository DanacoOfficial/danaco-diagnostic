# serwery-dodawanie

## Cel
Dodawanie i usuwanie serwerów (etap C8): widok `#/dodaj-serwer` w pakiecie na żądanie „server-add” (formularz na `form` + `form-actions` z oknem potwierdzenia, postęp kroków i klucz publiczny), a w programie głównym warunek zmian (`moznaZmieniacSerwery`) i akcje strony serwera (`akcjeSerwera`), w których usunięcie serwera, zmiana kontroli i usunięcie tylko z listy idą przez okno potwierdzenia. Selektory testów: `data-widok="server-add"`, `data-form="server-add"`, `data-section` (`dodawanie-postep`, `dodawanie-klucz`), `data-akcja` (`remove-server`, `remove-from-list`, `toggle-monitoring`, `another`, `retry`).

## Kto korzysta
- Moduły importujące: `komponenty/edytor/edytor.js`, `komponenty/eksplorator/eksplorator.js`, `komponenty/element-sciezki/element-sciezki.js`, `komponenty/historia-napraw/historia-napraw.js`, `komponenty/kosz/kosz.js`, `komponenty/naglowek/naglowek.js`, `komponenty/poczta/poczta.js`, `komponenty/przywracanie-kopii/przywracanie-kopii.js`, `komponenty/pulpit/pulpit.js`, `komponenty/strona-serwera/strona-serwera.js`, `komponenty/terminal/terminal.js`.
- Publiczny interfejs (eksporty): `moznaZmieniacSerwery`, `akcjeSerwera` (`serwery-dodawanie.js`); `serverAddView` (`server-add.js`).
- Punkty styku: klasy z przedrostkiem `serwery-dodawanie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `serwery-dodawanie.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `serwery-dodawanie.js` | program główny: `moznaZmieniacSerwery` i `akcjeSerwera` (usunięcie serwera i zmiana kontroli przez okno `confirm`) | administrator | tak |
| `server-add.js` | widok „Dodaj serwer” (etap C8; pakiet „server-add”): `form` + `form-actions`, postęp w `section` + `Resource` i `fact-list`, klucz publiczny | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
