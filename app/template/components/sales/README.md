<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# sales

## Cel
Strony „Sprzedaż” (`#/sprzedaz`, karty Przegląd, Transakcje, Subskrypcje, Źródła: `#/sprzedaz/<karta>`) i „Analityka” (`#/analityka`): przychód brutto w złotych (dziś, 7 dni, 30 dni, miesiąc) z porównaniem do poprzedniego okresu, liczba transakcji, nowe, odnowione i anulowane subskrypcje, MRR, zwroty i nieudane płatności, podział na platformy i produkty, wykres w czasie, lista transakcji z filtrami, sortowaniem, panelem szczegółów i eksportem CSV (klient zamaskowany), wykaz źródeł z decyzjami do podjęcia, tryb testowy Stripe oznaczony na każdej karcie oraz konwersja odwiedziny → płatności na platformę.

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `sales` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną; `common/views.js` woła `salesView(t)` i `analyticsView(t)` przez `common/on-demand-package.js`. Trasy `sales` i `analytics` są w `common/route-registry.js`.
- Publiczny interfejs (eksporty): `salesView`, `analyticsView`.
- Dane: `GET /api/sales/overview|transactions|subscriptions|sources|conversion` (odczyt Stripe tylko do odczytu wykonuje usługa na serwerze z kluczem; opis w `danaco_diagnostic/sales.py`). Stan w adresie: `?okres=`, `?platforma=`, `?status=`, `?rodzaj=`, `?produkt=`, `?q=`, `?sortuj=`, `?strona=`, `?na_stronie=`, `?panel=` (szczegóły transakcji w `detail-panel`), `?row=` i `?sort=` (tabele `data-table`).
- Punkty styku: klasy z przedrostkiem `sales-` należą wyłącznie do tego komponentu; metryki to `fact-list`, tabele `data-table` (wiersz rozwijany), szczegóły transakcji `detail-panel`, karty `page-tabs`, stany ładowania i błędu `Resource`; filtry transakcji to pola `filtry-*` z `pole-szukaj`. Nazwy najwyższego poziomu mają przedrostek `sales`, bo pakiety są sklejane w jeden skrypt.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `sales.css` | arkusz stylów komponentu (idzie z pakietem, nie ze stroną główną) | administrator | tak |
| `sales.js` | moduł ES: widoki kart i Analityki na klockach, zasoby `Resource` na klucz, wykres, eksport CSV | administrator | tak |
| `sales-api.js` | klient API `/api/sales/…` z wymiennym transportem i mapowaniem błędów | administrator | tak |
| `sales-model.js` | dane widoków bez DOM: kwoty, zmiany procentowe, filtry w adresie, kafelki, wykres, CSV, świeżość (testy w `testy/modele_js/sales-*.test.mjs`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Stan list żyje tylko w pamięci karty przeglądarki i w adresie.
