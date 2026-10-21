# scanner

## Cel
Strona „Skaner” (`#/skaner`, temat Biuro): skanowanie na drukarce biurowej HP przez istniejący backend eSCL (`danaco_diagnostic/printer_scan.py`) i zeskanowane dokumenty. Sekcje: stan skanera i liczby (stan, podajnik, liczba skanów, zajęte miejsce), „Nowy skan” (źródło szyba/podajnik, kolor, rozdzielczość, format PDF/JPEG, dwustronnie — wybory i walidacja według odczytu `ScannerCapabilities`), „Możliwości skanera”, „Postęp skanowania” (kroki Przygotowanie → Przyjęcie zadania z odliczaniem do `scan_job_accept_timeout_s` (120 s) → Pobieranie stron → Zapis skanów, wynik albo błąd zadania), „Zeskanowane dokumenty” (nazwa, data, rozmiar, strony, koniec retencji; szukanie w adresie `?q=`, filtry formatu, źródła i okresu, sortowanie z nagłówków i z listy, zaznaczanie grupowe, „Podgląd”, „Pobierz”, „Do kosza” jednym oknem potwierdzenia), panel „Podgląd” (JPEG; strony PDF z nawigacją; adres `?panel=<nazwa>`) i „Magazyn skanów” (limit `scan_quota_bytes`, retencja `scan_retention_days`, wolne miejsce, stan kosza serwera). Link „Skaner” jest na karcie Drukarka (blok na karcie Stan i pozycja menu „Więcej”).

## Kto korzysta
- Moduły importujące: żaden — komponent jest w pakiecie na żądanie `scanner` (`skladanie_interfejsu.PAKIETY_NA_ZADANIE`), poza stroną główną; `wspolne/widoki.js` woła `scannerView(t)` przez `wspolne/pakiet-na-zadanie.js`; trasa `scanner` w `wspolne/route-registry.js` (rodzic: Drukarka, temat `office`). Arkusz stylów idzie z pakietem.
- Publiczny interfejs (eksporty): `scannerView(t)`.
- Dane: `GET /api/printer/scan/capabilities`, `/scan/status`, `/scan/tasks` (odpytywane co sekundę tylko w trakcie skanowania), `/scans` (z `pages`, `expires_at`, `usage`, `trash`), `/scans/<nazwa>/preview?page=N`, `/scans/<nazwa>` (pobranie; pliki idą przez `fetch` z nagłówkiem sesji, podgląd jako adres `data:`, pobranie przez adres blob). Zmiany wyłącznie przez okno `okno-naprawy`: `printer.scan.start` (cel: `color_mode`, `resolution_dpi`, `document_format`, `source`, `duplex`) i `printer.scan.delete` (cel: `names`).
- Błędy kontraktu: `503 printer_unavailable`, `409 printer_scan_busy` i `printer_scan_trash`, `404 printer_scan_not_found`, `422 printer_scan_preview` (PDF, którego obrazu nie da się pokazać — komunikat z pobraniem pliku), `501 not_implemented`.
- Punkty styku: klasy z przedrostkiem `skaner-` należą wyłącznie do tego komponentu; z innych komponentów strona używa funkcji (`blok`, `tabela` z `zaznaczanie`, `miernik`, `plakietka`, `komunikat`, `otworzOknoAkcji`) i klas pól (`pole`, `pole-blad`, `pole-podpowiedz`, `filtry-*`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `scanner.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `scanner.js` | moduł ES komponentu: widok strony, stan, odpytywanie zadania, podgląd, pobranie | administrator | tak |
| `scanner-api.js` | klient API `/api/printer/scan…` z wymiennym transportem (JSON i pliki), nazwy akcji, mapowanie błędów | administrator | tak |
| `scanner-model.js` | dane widoków bez DOM: możliwości, formularz i walidacja, filtry, sortowanie, magazyn, kroki postępu (testy w `testy/modele_js/scanner-*.test.mjs`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Stan formularza, filtrów i podglądu żyje tylko w pamięci karty przeglądarki; szukanie i otwarty podgląd są w adresie.
