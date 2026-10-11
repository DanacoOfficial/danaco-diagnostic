# roznice

## Cel
Widok różnic tekstu: dodane wiersze na zielono, usunięte na czerwono, z numerami wierszy, znakiem „+” albo „−” i opisem dla czytnika ekranu (kolor nie jest jedyną informacją), z przejściem między seriami zmian.

## Kto korzysta
- Moduły importujące: `komponenty/config-miejsce`, `komponenty/config-edycja`, `komponenty/config-zmiany`, `komponenty/konfiguracja-plik`, `komponenty/konfiguracja-historia`, `komponenty/konfiguracja-edycja`.
- Publiczny interfejs (eksporty): `widokRoznic` (opcje: `klucz`, `etykieta`, `wiersze`, `pusty`).
- Logika bez DOM (rozbiór unified diff, serie zmian, liczby): `wspolne/roznice-model.js`.
- Punkty styku: klasy z przedrostkiem `roznice-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `roznice.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `roznice.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
