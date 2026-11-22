<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# roznice

## Cel
Widok różnic tekstu: dodane wiersze na zielono, usunięte na czerwono, z numerami wierszy, znakiem „+” albo „−” i opisem dla czytnika ekranu (kolor nie jest jedyną informacją), z przejściem między seriami zmian.

## Kto korzysta
- Moduły importujące: `components/config-profile`, `components/config-editing`, `components/config-changes`, `components/configuration-file`, `components/configuration-history`, `components/configuration-editing`.
- Publiczny interfejs (eksporty): `widokRoznic` (opcje: `klucz`, `etykieta`, `wiersze`, `pusty`).
- Logika bez DOM (rozbiór unified diff, serie zmian, liczby): `common/differences-model.js`.
- Punkty styku: klasy z przedrostkiem `roznice-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `differences.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `differences.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
