<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# config-edycja

## Cel
Zmiana konfiguracji miejsc Code CLI: lista miejsc do zmiany (zakładka „Konfiguracja”) i formularz miejsca (`#/danaco-config/miejsce/<projekt>/<miejsce>/edycja`). Wartości pól wybiera się z list i pól wyboru według katalogu opcji (pola techniczne nie przyjmują swobodnego tekstu), treść sekcji wpisuje właściciel. Wyjątek to wpisy terytorium
(katalogi do zapisu, odczytu i ukryte oraz adresy sieciowe): lista wpisów z polem dodawania i przyciskiem „Usuń”; wpis musi być pełną ścieżką bez „..” i bez powtórzeń (adres: IP, sieć
CIDR albo `localhost`, `link-local`, `multicast`), a zapis idzie tą samą drogą podglądu i historii co pozostałe pola. Przed zapisem usługa składa konfigurację na próbę (podgląd z ryzykiem, różnicami pól i złożonych plików), a sam zapis idzie przez okno potwierdzenia i kończy się zatwierdzeniem w historii z informacją, czy zmianę przygotował właściciel, czy agent. Po zapisie okno proponuje wdrożenie na drugim serwerze.

Klocki: formularz miejsca to `form` z paskiem `form-actions` (pola z katalogu opcji: lista wyboru, przełączniki, pola liczbowe, treść sekcji; klucz formularza `config-edycja-<miejsce>`), podgląd liczony samym po zmianie pola (`config-podglad-zasobu`), zapis jednym oknem `confirm` i od razu pytanie o wdrożenie na drugim serwerze; lista miejsc to `data-table` z `filter-list`.

## Kto korzysta
- Moduły importujące: `components/config-tab`, `components/trash/trash.js` (rozdzielnik widoków).
- Publiczny interfejs (eksporty): `widokEdycjiConfig(t)`, `trescKonfiguracji(raport)`.
- Punkty styku: klasy z przedrostkiem `config-edycja-` należą wyłącznie do tego komponentu; różnice rysuje `roznice`, potwierdzenie — `okno-naprawy` (akcja `zapisz-konfiguracje-miejsca`); logika formularza bez DOM: `common/config-model.js`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `config-editing.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `config-editing.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
