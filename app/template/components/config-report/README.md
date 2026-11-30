<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-raport

## Cel
Zakładka „Raport” w Danaco Config: wszystkie miejsca obu serwerów (projekt, funkcja, serwer, konto, binarka i wersja, model, wysiłek, konta Claude, wypełnienie treści, ostatnie użycie, liczba uruchomień, zgodność), rotacja kont Claude i wersje Code CLI na serwerach.

Klocki: `data-table` + `filter-list` (miejsca, filtr zgodności), `section`, `fact-list`.

## Kto korzysta
- Moduły importujące: `components/config-tab`.
- Publiczny interfejs (eksporty): `trescRaportu(raport)`.
- Punkty styku: komponent nie ma własnych klas (korzysta z `tabela`, `filtry`, `lista-stopniowa`, `plakietka`, `blok`); kolumna „Model” ma modyfikator `tabela-wasko` (nazwa modelu w jednym wierszu).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-report.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
