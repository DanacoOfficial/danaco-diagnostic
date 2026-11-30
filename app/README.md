<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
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
| `danaco-diagnostic-release-job` | opakowanie zadania wydania z panelu: blokada `flock`, stan zadania w `releases/rollback/zadania/<id>.json` i dziennik; uruchamia je panel przez `systemd-run --uid=danaco-official` | danaco-official | tak |
| `danaco-diagnostic-release` | wydania: wersja przyrostowa, staging z testem od początku do końca (z `--bez-testow` tylko lekka kontrola), produkcja, kontrola produkcji z powrotem do poprzedniej wersji i alarmem przy błędzie, cofnięcie (`wydaj`, `cofnij`, `lista`) | danaco-official | tak |
| `danaco-diagnostic-install` | instalator: wdrożenie programu, ustawienia, klucz serwerów, jednostka, nakładka, reguła zapory, wdrożenie zdalne, sprawdzenie, odinstalowanie | danaco-official | tak |
| `assistant/` | domyślna instrukcja systemowa asystenta AI (konfigurację Code CLI daje miejsce `danaco-official/asystent` w `danaco-config`) — opis w `assistant/README.md` | danaco-official | tak |
| `danaco_diagnostic/` | pakiet Pythona usługi (zbieranie stanu, API, akcje, generator strony) | danaco-official | tak |
| `template/` | interfejs z komponentów: `index.html` jako punkt montowania, `components/`, `common/`, `style/`, zasoby, pliki aplikacji oraz pakiety edytora kodu (`template/editor`) i terminala (`template/terminal`) — opis w `template/README.md` | danaco-official | tak |
| `metrics/` | skrypt `o.js` pomiaru czasu na stronie witryn firmy (serwowany przez Caddy pod `/_o.js`) — opis w `metrics/README.md` | danaco-official | tak |
| `systemd/` | szablony jednostki i nakładki | danaco-official | tak |
| `tests/` | testy automatyczne (`cd app && /usr/bin/python3 -m unittest discover -s testy -t .`) | danaco-official | tak |
| `VERSION` | skrót wersji programu (tylko w katalogu wyjścia, nie w repozytorium) | instalator | nie (powstaje przy wdrożeniu) |

## Moduł „Drukarka”: skanowanie przez eSCL
Backend skanowania na drukarce HP (moduł `printer_scan`, bez interfejsu; widok karty powstaje osobno). Moduł działa tylko na serwerze
z sekcją `printer` w ustawieniach usługi; bez niej wszystkie trasy i akcje odpowiadają 503 „moduł drukarki nie jest włączony”.
eSCL idzie tym samym adresem i portem co EWS (`printer.host`, `printer.ews_port`) z nagłówkiem `Host` z `printer.host_header`.

Interfejs strony „Skaner” (`#/skaner`, pakiet na żądanie `scanner`, `template/components/scanner/`) używa tych tras i akcji; opis w `template/components/scanner/README.md`.

Trasy (wymagają sesji; błędy w formacie `ok`, `kod`, `error`, `komunikat`; kody: 503 `printer_unavailable`, 409 `printer_scan_busy` i `printer_scan_trash`,
404 `printer_scan_not_found`, 422 `printer_scan_preview`, 502 `printer_scan`, 400 `printer_form`):

| Trasa | Znaczenie |
|---|---|
| `GET /api/printer/scan/capabilities` | możliwości skanera: wersja eSCL, model, źródła (`platen`, `adf`), dwustronność, tryby koloru, formaty, rozdzielczości, największy obszar, możliwości każdego wejścia |
| `GET /api/printer/scan/status` | stan skanera i zadań z `ScannerStatus` oraz `running`, `progress` i `tasks` (zadania skanowania w tle; także przy 503) |
| `GET /api/printer/scan/tasks[?id=]` | stan zadania skanowania w tle (bez id: `running`, `tasks` i `progress` — faza `preparing`/`accepting`/`downloading`/`finishing`, czas od początku i od początku fazy, `accept_timeout_s`, `job_timeout_s`, liczba dokumentów i bajtów); nie łączy się z drukarką |
| `GET /api/printer/scans` | lista zapisanych skanów od najnowszego (z `pages` — liczbą stron, i `expires_at` — końcem retencji), zajętość magazynu (`usage`: liczba, bajty, limit, retencja, katalog, najstarszy skan, wolne miejsce na dysku) i `trash` (`available`, `reason`: czy skany mogą iść do kosza serwera) |
| `GET /api/printer/scans/<nazwa>/preview[?page=N]` | obraz strony do podglądu w panelu: JPEG zwraca plik, z PDF wyciąga obraz strony (DCT, Flate+DCT, Flate szary/RGB 1 i 8 bitów) bez zewnętrznych programów; 422 `printer_scan_preview`, gdy kodowania nie da się pokazać, 404 przy stronie spoza pliku |
| `GET /api/printer/scans/<nazwa>` | pobranie pliku skanu: `Content-Type` z formatu (`application/pdf`, `image/jpeg`, `image/tiff`), `Content-Disposition: attachment`; nazwa musi mieć postać `scan-RRRRMMDD-GGMMSS-NNN.pdf` (albo `.jpg`, `.tiff`) i być w indeksie |

Akcje w oknie potwierdzenia (`akcje/przygotuj` → `akcje/wykonaj`, wpis w dzienniku akcji; koniec zadania w tle zapisuje `_audit_task`):

| Akcja | Cel | Działanie |
|---|---|---|
| `printer.scan.start` | `color_mode` (`RGB24`, `Grayscale8`, `BlackAndWhite1`), `resolution_dpi` (75–1200, sprawdzane z możliwościami skanera), `document_format` (`application/pdf`, `image/jpeg`, `image/tiff` lub `pdf`, `jpeg`, `tiff`), `source` (`platen`, `adf`), `duplex` (tylko z `adf`); wszystkie opcjonalne (domyślnie kolor, 300 dpi, PDF, szyba) | zadanie w tle (grupa `scan`, jedno naraz, nie równocześnie z kopią ani przywracaniem konfiguracji): `POST /eSCL/ScanJobs`, pobranie kolejnych dokumentów (do 500) do `data/printer/scans/`, wynik w stanie zadania (`result.documents`); po przekroczeniu limitu czasu, rozmiaru albo braku miejsca zadanie jest anulowane (`DELETE`), a już zapisane dokumenty zostają |
| `printer.scan.delete` | `names` (1–200 nazw plików skanów; dla zgodności także `name`) | jedno okno i jeden wpis w dzienniku dla wielu skanów: pliki idą do kosza serwera nakładką `rm` (`rm_kosz`), dopiero potem znikają wpisy z indeksu; wynik `deleted` i `failed`. Bez nakładki, bez prawa zapisu konta usługi do kosza albo gdy katalog skanów leży poza zakresem kosza przygotowanie kończy się odmową `cel-niedozwolony` i nic nie jest kasowane (retencja czasowa i limit miejsca nadal usuwają trwale) |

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
