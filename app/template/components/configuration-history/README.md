<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# konfiguracja-historia

## Cel
Historia zmian repozytorium konfiguracji z gita jako `data-table` z `filter-list`: dla jednego pliku (ze śledzeniem zmiany nazwy i wpisami sprzed połączenia katalogów) albo dla całego repozytorium. Wiersz rozwija się w adresie (`?row=`): w historii pliku pokazuje różnice zatwierdzenia w tym pliku, w historii repozytorium pliki zatwierdzenia. Szukanie i filtr rodzaju zmiany są w adresie (`?q=`, `?f=`); „Wczytaj starsze” dociąga kolejne zatwierdzenia z usługi.
Cofnięcie zmiany to nowe zatwierdzenie z menu wiersza: „Cofnij zmianę…” albo „Cofnij i wdróż…” (testy katalogu i wdrożenie) — przez okno `confirm`; ryzyka zgłoszone przez usługę dostają drugie okno „Cofnij mimo ryzyka”. Wynik cofnięcia (testy, wdrożenie) jest pod tabelą.

## Kto korzysta
- Moduły importujące: `components/configuration-file`, `components/configuration-repository`.
- Publiczny interfejs (eksporty): `historiaPliku(serwer, sciezka)`, `historiaRepozytorium(serwer)`.
- Dane: `POST /api/konfiguracja/historia`, `zmiana`, `roznica` i `cofnij` przez `common/configuration-data.js`.
- Punkty styku: klasy z przedrostkiem `konfiguracja-historia-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `configuration-history.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `configuration-history.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
