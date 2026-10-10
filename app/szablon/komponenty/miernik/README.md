# miernik

## Cel
Miernik poziomu z progami: pasek wypełnienia w kolorze stanu.

## Kto korzysta
- Moduły importujące: `komponenty/dyski/dyski.js`, `komponenty/odwiedziny/odwiedziny.js`, `komponenty/pamiec/pamiec.js`, `komponenty/pulpit/pulpit.js`.
- Publiczny interfejs (eksporty): `miernik`, `poziomMiernika`.
- Punkty styku: klasy z przedrostkiem `miernik-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `miernik.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `miernik.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
