# przegladanie-opisow

## Cel
Przeglądanie opisów strzałkami w statystykach i legendach.

## Kto korzysta
- Moduły importujące: `wspolne/rysowanie-widoku.js`.
- Publiczny interfejs (eksporty): `normalizujPrzegladanie`.
- Punkty styku: klasy z przedrostkiem `przegladanie-opisow-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `przegladanie-opisow.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
