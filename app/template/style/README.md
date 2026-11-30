<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# style

## Cel
Warstwy ogólne arkusza stylów: motyw, podstawa i układ. Zmienia się je tylko wtedy, gdy zmiana dotyczy całego programu, nigdy pod jeden panel.
Wszystkie reguły poza kilkoma celowo niezwarstwionymi leżą w warstwie `aplikacja`, dzięki czemu atrybut `hidden` i ograniczony ruch wygrywają
bez `!important`.

## Kto korzysta
`index.html` dołącza arkusze w kolejności: motyw, podstawa, układ, komponenty.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `theme.css` | zmienne motywu: kolory, kroje, odstępy, promienie, cienie i ruch | administrator | tak |
| `base.css` | krój pisma osadzony w stronie, normalizacja elementów, klasy użytkowe, atrybut hidden i ograniczony ruch | administrator | tak |
| `layout.css` | opakowanie strony, układy dwukolumnowe, przejścia między stronami i progi szerokości | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
