# app

## Cel
Kod programu diagnostycznego: usługa zbierająca stan serwera (Python ze standardowej biblioteki, systemowy
`/usr/bin/python3`), szablon strony, szablony plików systemowych, testy i instalator wdrażający program na serwer.

## Kto korzysta
`danaco-diagnostic.service` (uruchamia pakiet `danaco_diagnostic` przez nakładkę `/usr/local/sbin/danaco-diagnostic`),
konto `danaco-official` (instalacja, testy).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `danaco-diagnostic-release-job` | opakowanie zadania wydania z panelu (F-B4): blokada `flock`, stan zadania w `releases/rollback/zadania/<id>.json` i dziennik; uruchamia je panel przez `systemd-run --uid=danaco-official` | danaco-official | tak |
| `danaco-diagnostic-wydanie` | wydania: wersja przyrostowa, staging z testem od początku do końca (z `--bez-testow` tylko lekka kontrola), produkcja, kontrola produkcji z powrotem do poprzedniej wersji i alarmem przy błędzie, cofnięcie (`wydaj`, `cofnij`, `lista`) | danaco-official | tak |
| `danaco-diagnostic-zainstaluj` | instalator: wdrożenie programu, ustawienia, klucz serwerów, jednostka, nakładka, reguła zapory, wdrożenie zdalne, sprawdzenie, odinstalowanie | danaco-official | tak |
| `asystent/` | domyślna instrukcja systemowa asystenta AI (konfigurację Code CLI daje miejsce `danaco-official/asystent` w `danaco-config`) — opis w `asystent/README.md` | danaco-official | tak |
| `danaco_diagnostic/` | pakiet Pythona usługi (zbieranie stanu, API, akcje, generator strony) | danaco-official | tak |
| `szablon/` | interfejs z komponentów: `index.html` jako punkt montowania, `komponenty/`, `wspolne/`, `style/`, zasoby, pliki aplikacji oraz pakiety edytora kodu (`szablon/edytor`) i terminala (`szablon/terminal`) — opis w `szablon/README.md` | danaco-official | tak |
| `pomiar/` | skrypt `o.js` pomiaru czasu na stronie witryn firmy (serwowany przez Caddy pod `/_o.js`) — opis w `pomiar/README.md` | danaco-official | tak |
| `systemd/` | szablony jednostki i nakładki | danaco-official | tak |
| `testy/` | testy automatyczne (`cd app && /usr/bin/python3 -m unittest discover -s testy -t .`) | danaco-official | tak |
| `WERSJA` | skrót wersji programu (tylko w katalogu wyjścia, nie w repozytorium) | instalator | nie (powstaje przy wdrożeniu) |

## Moduł „Drukarka”: skanowanie przez eSCL
Backend skanowania na drukarce HP (moduł `printer_scan`, bez interfejsu; widok karty powstaje osobno). Moduł działa tylko na serwerze
z sekcją `printer` w ustawieniach usługi; bez niej wszystkie trasy i akcje odpowiadają 503 „moduł drukarki nie jest włączony”.
eSCL idzie tym samym adresem i portem co EWS (`printer.host`, `printer.ews_port`) z nagłówkiem `Host` z `printer.host_header`.

Trasy (wymagają sesji; błędy w formacie `ok`, `kod`, `error`, `komunikat`; kody: 503 `printer_unavailable`, 409 `printer_scan_busy`,
404 `printer_scan_not_found`, 502 `printer_scan`, 400 `printer_form`):

| Trasa | Znaczenie |
|---|---|
| `GET /api/printer/scan/capabilities` | możliwości skanera: wersja eSCL, model, źródła (`platen`, `adf`), dwustronność, tryby koloru, formaty, rozdzielczości, największy obszar, możliwości każdego wejścia |
| `GET /api/printer/scan/status` | stan skanera i zadań z `ScannerStatus` oraz `running` i `tasks` (zadania skanowania w tle; także przy 503) |
| `GET /api/printer/scan/tasks[?id=]` | stan zadania skanowania w tle (bez id: trwające i ostatnie zadania); nie łączy się z drukarką |
| `GET /api/printer/scans` | lista zapisanych skanów od najnowszego i zajętość magazynu (`usage`) |
| `GET /api/printer/scans/<nazwa>` | pobranie pliku skanu: `Content-Type` z formatu (`application/pdf`, `image/jpeg`, `image/tiff`), `Content-Disposition: attachment`; nazwa musi mieć postać `scan-RRRRMMDD-GGMMSS-NNN.pdf` (albo `.jpg`, `.tiff`) i być w indeksie |

Akcje w oknie potwierdzenia (`akcje/przygotuj` → `akcje/wykonaj`, wpis w dzienniku akcji; koniec zadania w tle zapisuje `_audit_task`):

| Akcja | Cel | Działanie |
|---|---|---|
| `printer.scan.start` | `color_mode` (`RGB24`, `Grayscale8`, `BlackAndWhite1`), `resolution_dpi` (75–1200, sprawdzane z możliwościami skanera), `document_format` (`application/pdf`, `image/jpeg`, `image/tiff` lub `pdf`, `jpeg`, `tiff`), `source` (`platen`, `adf`), `duplex` (tylko z `adf`); wszystkie opcjonalne (domyślnie kolor, 300 dpi, PDF, szyba) | zadanie w tle (grupa `scan`, jedno naraz, nie równocześnie z kopią ani przywracaniem konfiguracji): `POST /eSCL/ScanJobs`, pobranie kolejnych dokumentów (do 500) do `data/printer/scans/`, wynik w stanie zadania (`result.documents`); po przekroczeniu limitu czasu, rozmiaru albo braku miejsca zadanie jest anulowane (`DELETE`), a już zapisane dokumenty zostają |
| `printer.scan.delete` | `name` (nazwa pliku skanu) | usunięcie pliku i wpisu; usunięcie jest nieodwracalne (bez kosza serwera, jak kopie konfiguracji) |

Ustawienia sekcji `printer`: `scan_retention_days` (1–3650, domyślnie 90), `scan_quota_bytes` (1 MiB–1 TiB, domyślnie 2 GiB), `scan_job_timeout_s`
(60–3600, domyślnie 600; budżet czasu całego zadania od wysłania `POST` do ostatniego dokumentu) i `scan_job_accept_timeout_s` (15–600, domyślnie 120;
limit samego `POST /eSCL/ScanJobs`: drukarka HP odpowiada 201 dopiero po zeskanowaniu strony z szyby, czyli po kilkunastu–kilkudziesięciu sekundach, a zwykłe zapytania
używają `timeout_s`). Gdy `POST` nie dostanie odpowiedzi, klient sprawdza `ScannerStatus` i jeśli jest tam świeże zadanie (Pending, Processing albo Completed,
nie starsze niż czas od `POST` plus 5 s), kontynuuje z jego adresem; brak takiego zadania jest błędem. Po każdym skanie, a poza tym raz na dobę w monitorze drukarki,
wpisy starsze niż retencja, a potem najstarsze wpisy ponad limit miejsca są usuwane trwale (właśnie zapisane skany zostają). W trakcie zadania suma
pobranych bajtów nie może przekroczyć `scan_quota_bytes`, a wolne miejsce na dysku danych musi zostać powyżej 256 MiB. Nowe pola (`scan_retention_days`, `scan_quota_bytes`, `scan_job_timeout_s`, `scan_job_accept_timeout_s`) dopisuje się do ustawień
produkcji dopiero po wydaniu wersji z tym modułem (starsza wersja odrzuca nieznane pola), a przy cofnięciu wydania trzeba je usunąć. Katalog skanów
`data/printer/scans/` (0700) jest stałą ścieżką wynikającą z katalogu danych usługi; indeks to `data/printer/scans.json`.
Obszar skanu domyślnie to A4 (2480×3508 w 1/300 cala) przycięty do możliwości skanera.

## Sprzątanie
Nic nie jest czyszczone automatycznie (skany czyści retencja modułu drukarki, opis wyżej). Pamięć podręczna Pythona nie powstaje (`python3 -s`, `PYTHONDONTWRITEBYTECODE=1`
w jednostce i nakładce); stan bieżący usługi leży w `/run/danaco-diagnostic/` i znika przy restarcie serwera.
