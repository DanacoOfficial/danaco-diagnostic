# serwery-dodawanie

## Cel
Dodawanie i usuwanie serwerów: formularz, postęp kroków i klucz publiczny.

## Kto korzysta
- Moduły importujące: `components/editor/editor.js`, `components/explorer/explorer.js`, `components/path-element/path-element.js`, `components/repair-history/repair-history.js`, `components/trash/trash.js`, `components/header/header.js`, `components/mail/mail.js`, `components/backup-point-restore/backup-point-restore.js`, `components/pulpit/pulpit.js`, `components/server-page/server-page.js`, `components/terminal/terminal.js`.
- Publiczny interfejs (eksporty): `moznaZmieniacSerwery`, `widokDodajSerwer`, `akcjeSerwera`.
- Punkty styku: klasy z przedrostkiem `serwery-dodawanie-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `server-addition.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `server-addition.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
