<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-zmiany

## Cel
Historia zmian konfiguracji miejsc: kto zmienił (właściciel, agent albo ręcznie poza panelem), kiedy i co, różnice w plikach każdego zatwierdzenia, cofnięcie zmiany (nowe zatwierdzenie) oraz wypchnięcie zaległych zatwierdzeń do repozytorium zdalnego. Używana jako zakładka „Historia zmian” i jako lista zmian na stronie miejsca.

Klocki: `data-table` z `filter-list` (autor), różnice zatwierdzenia w wierszu rozwijanym, „Cofnij” i „Wypchnij zmiany” przez `confirm`, stan odczytu przez `resource-state`.

## Kto korzysta
- Moduły importujące: `components/config-tab`, `components/config-profile`.
- Publiczny interfejs (eksporty): `trescHistorii(raport)`, `listaZmian(zmiany, serwerZapisu, pusty)`.
- Punkty styku: klasy z przedrostkiem `config-zmiany-` należą wyłącznie do tego komponentu; różnice rysuje komponent `roznice`, potwierdzenia — `okno-naprawy` (akcje `cofnij-zmiane-konfiguracji` i `opublikuj-konfiguracje`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-changes.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-changes.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
