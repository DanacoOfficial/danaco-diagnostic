<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# scanner

## Cel
Strona „Skaner” (`#/skaner`, temat Biuro) i karta „Skanowanie” na stronie Drukarka (`#/drukarka?karta=skanowanie`): skanowanie na drukarce biurowej HP przez istniejący backend eSCL (`danaco_diagnostic/printer_scan.py`) i zeskanowane dokumenty, na wspólnych klockach widoków. Sekcje: liczby stanu skanera (stan, podajnik, liczba skanów, zajęte miejsce), „Nowy skan” (źródło szyba/podajnik, kolor, rozdzielczość, format PDF/JPEG, dwustronnie — wybory i walidacja według odczytu `ScannerCapabilities`, pola w stylu `form`), „Możliwości skanera” (sekcja zwijana, `fact-list`), „Postęp skanowania” (kroki Przygotowanie → Przyjęcie zadania z odliczaniem do 120 s → Pobieranie stron → Zapis skanów), „Zeskanowane dokumenty” (`filter-list` z szukaniem `?q=` i chipami formatu, źródła i wieku, `data-table` z sortowaniem `?sort=`, zaznaczaniem i „Do kosza” jednym oknem `confirm`, „Podgląd” i „Więcej ▾” z „Pobierz” i „Do kosza”), panel „Podgląd” (`detail-panel`, `?panel=<nazwa>`: obraz strony JPEG albo PDF z nawigacją, fakty, „Pobierz”, „Do kosza”) i „Magazyn skanów” (limit, retencja, wolne miejsce, stan kosza serwera).

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `scanner` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną; `common/views.js` woła `scannerView(t)` przez `common/on-demand-package.js`; trasa `scanner` w `common/route-registry.js` (rodzic: Drukarka, temat `office`). Karta Skanowanie Drukarki rysuje `scannerEmbedded(t)` z tego pakietu (on `printer` ładuje go przez `pakietNaZadanieGotowy`). Arkusz stylów idzie z pakietem.
- Publiczny interfejs (eksporty): `scannerView(t)`, `scannerEmbedded(t)`.
- Dane: `GET /api/printer/scan/capabilities`, `/scan/status`, `/scan/tasks` (odpytywane co sekundę tylko w trakcie skanowania), `/scans` (z `pages`, `expires_at`, `usage`, `trash`), `/scans/<nazwa>/preview?page=N`, `/scans/<nazwa>` (pobranie; pliki idą przez `fetch` z nagłówkiem sesji, podgląd jako adres `data:`, pobranie przez adres blob). Zmiany wyłącznie przez okno `confirm`, które po zgodzie woła `akcje/przygotuj` i `akcje/wykonaj`: `printer.scan.start` (cel: `color_mode`, `resolution_dpi`, `document_format`, `source`, `duplex`) i `printer.scan.delete` (cel: `names`).
- Błędy kontraktu: `503 printer_unavailable`, `409 printer_scan_busy` i `printer_scan_trash`, `404 printer_scan_not_found`, `422 printer_scan_preview` (PDF, którego obrazu nie da się pokazać — komunikat z pobraniem pliku), `501 not_implemented`.
- Punkty styku: klasy z przedrostkiem `skaner-` należą wyłącznie do tego komponentu; z innych komponentów strona używa klocków (`section`, `fact-list`, `data-table`, `filter-list`, `detail-panel`, `confirm`), `common/resource-model.js`, miernika, plakietki i klas pól `form-*`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `scanner.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `scanner.js` | moduł ES: treść wspólna strony i karty, views `scannerView` i `scannerEmbedded`, formularz, postęp, lista, panel podglądu, magazyn | administrator | tak |
| `scanner-api.js` | klient API `/api/printer/scan…` z wymiennym transportem (JSON i pliki), nazwy akcji, mapowanie błędów przez wspólny `describeServiceError` (`common/service-error.js`) | administrator | tak |
| `scanner-model.js` | dane widoków bez DOM: możliwości, formularz i walidacja, wiek i szukanie w liście skanów, magazyn, kroki postępu (testy w `testy/modele_js/scanner-*.test.mjs`) | administrator | tak |
| `scanner-data.js` | zasoby `Resource` (możliwości, stan, skany, zadania), transport HTTP i pliki | administrator | tak |
| `scanner-actions.js` | konteksty skanowania i usuwania, okno potwierdzenia przez wspólny `confirmServerAction` (`common/confirm-server-action.js`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Stan formularza, podgląd i zasoby żyją tylko w pamięci karty przeglądarki; szukanie, filtry, sortowanie i otwarty podgląd są w adresie.
