# pomoc

## Cel
Widok pomocy: rozdziały, słowniczek i strona „brak strony”.

## Kto korzysta
- Moduły importujące: `komponenty/kosz/kosz.js`.
- Publiczny interfejs (eksporty): `widokPomoc`.
- Punkty styku: klasy z przedrostkiem `pomoc-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `pomoc.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `pomoc.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
