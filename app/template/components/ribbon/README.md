# wstega

## Cel
Wstęga ostatniej godziny: stan w każdej minucie.

## Kto korzysta
- Moduły importujące: `components/pulpit/pulpit.js`, `components/server-page/server-page.js`.
- Publiczny interfejs (eksporty): `wstega`.
- Punkty styku: klasy z przedrostkiem `wstega-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `ribbon.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `ribbon.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
