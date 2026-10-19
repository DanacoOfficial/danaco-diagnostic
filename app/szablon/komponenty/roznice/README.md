# roznice

## Cel
Widok różnic tekstu: dodane i usunięte wiersze oznaczone znakiem i opisem dla czytnika ekranu, z przejściem między seriami zmian. Zakres: dodane wiersze na zielono, usunięte na czerwono, z numerami wierszy, znakiem „+” albo „−” i opisem dla czytnika ekranu (kolor nie jest jedyną informacją), z przejściem między seriami zmian.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `komponenty/config-code-cli`, `komponenty/config-edycja`, `komponenty/config-historia-zasobow`,
  `komponenty/config-podglad-zasobu`, `komponenty/config-zmiany`, `komponenty/hooki`, `komponenty/konfiguracja-edycja`,
  `komponenty/konfiguracja-plik`.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `widokRoznic(o)` — Opcje: klucz (stały, unikalny na stronie), etykieta (nazwa tabeli dla czytnika), wiersze, pusty (tekst, gdy nic się nie zmieniło).
<!-- koniec -->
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
