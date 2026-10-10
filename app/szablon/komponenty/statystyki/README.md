# statystyki

## Cel
Pasmo statystyk na stronie: liczby z podpisami i odnośnikami.

## Kto korzysta
- Moduły importujące: `wspolne/rysowanie-widoku.js`.
- Publiczny interfejs (eksporty): `statystyki`.
- Punkty styku: klasy z przedrostkiem `statystyki-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `statystyki.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `statystyki.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
