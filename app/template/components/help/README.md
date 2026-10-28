# pomoc

## Cel
Widok pomocy: rozdziały, słowniczek i strona „brak strony”.

## Kto korzysta
- Moduły importujące: `components/trash/trash.js`.
- Publiczny interfejs (eksporty): `widokPomoc`.
- Punkty styku: klasy z przedrostkiem `pomoc-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `help.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `help.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
