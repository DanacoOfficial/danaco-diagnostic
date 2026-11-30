<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# platformy

## Cel
Widoki „Platformy” (`#/platformy`, `#/platformy/:id`) i „Usługi firmy” (`#/uslugi-firmy`): platformy firmy jako całość. Lista platform i usług to `filter-list` (stan, rodzaj, szukanie: `?q=`, `?f=`) i `data-table` z wierszem rozwijanym (ocena składników, serwery, kontenery, bazy, certyfikat, pełna wersja, adresy) oraz panelem bocznym (`?panel=`, `?row=`, `?sort=`; panel otwiera nazwa platformy). W tabeli zostają kolumny mieszczące się przy 1366 px (platforma, stan, usługi, adresy, alarmy jako plakietki z liczbą, wersja jako skrót „data-7 znaków”); widok platformy ma karty `?karta=` (przegląd, dostępność i certyfikaty, usługi i kontenery, bazy danych, wydania, alarmy) z tabelami `data-table` i odnośnikami do projektu, przeglądarki i odwiedzin. Metryki u góry to `fact-list`, stany ładowania, pustki i błędu prowadzi `Resource`. Wyłącznie odczyt: dane liczy zaplecze (`/api/platforms/list`, `/api/platforms/detail`, `/api/platforms/services`).

## Kto korzysta
- Rejestr tras (`common/route-registry.js`: trasy `platforms`, `platform`, `company-services`) i router widoków (`common/views.js`) ładują pakiet na żądanie `platforms` (`danaco_diagnostic/interface_assembly.py`); wejściem są `platformsView`, `platformView` i `companyServicesView` z `platforms.js`. W tym pakiecie są też widoki Stron (`components/pages/pages-view.js`) i Witryn (`components/sites/sites-view.js`).
- Punkty styku: klasy z przedrostkiem `platforms-` należą do tego komponentu (używają ich też widoki Stron i Witryn); tabele, filtry, panel, plakietki i szkielet strony bierze z klocków.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `platforms.js` | widoki listy platform i usług firmy (wejście pakietu), kolumny, filtry | danaco-official | tak |
| `platforms-details.js` | widok jednej platformy: karty, tabele składników, bazy, wydania, alarmy | danaco-official | tak |
| `platforms-model.js` | czysta logika bez DOM: stany, sortowanie, teksty wyszukiwania, adresy powiązanych widoków, ocena składników (testy w node) | danaco-official | tak |
| `platforms-data.js` | pobieranie danych z API jako `Resource` na klucz (odświeżanie, błędy) | danaco-official | tak |
| `platforms-elements.js` | drobne elementy wspólne: certyfikat, plakietka oceny, lista faktów | danaco-official | tak |
| `platforms.css` | arkusz stylów komponentu | danaco-official | tak |

## Sprzątanie
Nic nie przyrasta; pamięć widoku to kilka zasobów z odpowiedziami API na czas sesji strony.
