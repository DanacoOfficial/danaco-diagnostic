<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# fact-list

## Cel
Wiersze faktów: etykieta, wartość i podpowiedź w jednej linii pojęć, ikona stanu (kolor + słowo + kształt — plakietka), przycisk „Kopiuj” i link do szczegółu. Jeden klocek zamiast `fakty-wiersze`,
`kartaSkrotu` i ręcznych list `dl`; stare komponenty współistnieją do przebudowy widoków na klocki.

## Kto korzysta
- Widok przykładowy `components/view-examples` (karta „Fakty”).
- Publiczny interfejs (eksporty): `factRow(item)`, `factList({ key, items, label })`; element: `id`, `label`, `value`, `hint`, `state: { level, text }`, `copy`, `href` + `linkLabel`, `mono`, `tooltip`.
- Zależności: `plakietka` (stan), `przycisk` (`przyciskKopiuj`), `link-strzalka`.
- Punkty styku: klasy z przedrostkiem `fact-` należą wyłącznie do tego komponentu; selektory testów: `data-fact` (identyfikator wiersza).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `fact-list.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `fact-list.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
