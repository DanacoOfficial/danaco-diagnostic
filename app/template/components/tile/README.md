# kafelek

## Cel
Kafelki pulpitu i stron obszaru: serwer, obszar, strony firmy, werdykt i mini mierniki.

## Kto korzysta
- Komponent bez własnego modułu JavaScript: znaczniki z klasami `kafelek-*` budują moduły `components/trash/trash.js`, `components/pulpit/pulpit.js`, `components/server-page/server-page.js`, `components/pages/pages.js`.
- Punkty styku: klasy z przedrostkiem `kafelek-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `tile.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
