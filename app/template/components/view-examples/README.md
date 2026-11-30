<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# view-examples

## Cel
Widok przykładowy wspólnych klocków widoków: strona `#/wzorce` z jedną kartą na klocek (`#/wzorce/<karta>`: stany zasobu, potwierdzenie, formularz, sekcja, fakty, karty, tabela,
lista z filtrem, panel szczegółów). Pokazuje każdy klocek w użyciu, służy do przeglądu i do testów przeglądarkowych (selektory po `data-*`). Strony nie ma w menu.

## Kto korzysta
- Widok ładuje pakiet na żądanie „examples” (`GET /api/pakiet?nazwa=examples`; trasa `components` w rejestrze tras); moduł nie wchodzi do strony głównej.
- Publiczny interfejs (eksporty): `viewExamplesView(t)`.
- Punkty styku: klasy z przedrostkiem `view-examples-` należą wyłącznie do tego komponentu; karta jest w atrybucie `data-example-card`, stan pokazany w siatce w `data-example-state`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `view-examples.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `view-examples.js` | moduł ES komponentu (widok i karty przykładów) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
