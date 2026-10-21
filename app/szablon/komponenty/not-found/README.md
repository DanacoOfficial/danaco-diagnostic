# not-found

## Cel
Widok „Nie ma takiej strony” (404, etap C8): szkielet strony (Wstecz, okruszki z rejestru), akcja główna „Pulpit”, w „Więcej ▾” „Pomoc”, sekcja „Co możesz zrobić” (`fact-list`: wpisany adres z kopiowaniem, Pulpit, Pomoc, szukanie Ctrl+K) i — gdy nazwa z adresu pasuje do tytułu strony bez parametrów — sekcja „Podobne strony” z rejestru tras.
Zastąpił `widokBrak` z komponentu `kosz` w routerze widoków i w obsłudze błędu rysowania; `widokBrak` w `kosz.js` zostaje dla stron szczegółów i zadań do czasu ich przebudowy (etap D usuwa duplikat).

## Kto korzysta
- Moduły importujące: `wspolne/widoki.js`, `wspolne/rysowanie-widoku.js`.
- Publiczny interfejs (eksporty): `notFoundView(stan, zdanie)`, `notFoundAddress(hash)`, `similarPages(hash, trasy)`.
- Selektory testów: `data-widok="not-found"`, `data-section`, `data-fact` (`address`, `dashboard`, `help`, `search`, `similar-<trasa>`), `data-akcja` (`dashboard`, `help`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `not-found.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
