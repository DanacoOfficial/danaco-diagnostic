<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# data

## Cel
Dane tworzone przez działającą usługę `danaco-diagnostic` na tym serwerze, poza katalogiem `app/`, który instalator podmienia
przy każdym wydaniu, a dziennik napraw leży w katalogu dzienników aplikacji (`katalog_logow`): historia dostępności sprawdzanych stron i usług firmy (ostatnie 30 dni),
ostatnia znana lista celów drugiego serwera, baza statystyk odwiedzin (z dzienników Caddy, dane Google Search Console)
i bazy lokalizacji adresów IP.

## Kto korzysta
- Usługa `danaco-diagnostic.service` (root) — zapisuje i czyści te dane; zapytania o odwiedziny z drugiego serwera przychodzą
  przez SSH jako `sudo danaco-diagnostic odwiedziny …` i tylko czytają bazę. Pliki historii stron czyta i zapisuje po każdym
  cyklu sprawdzania stron (domyślnie co 2 minuty).
- Strona diagnostyki — pokazuje z historii stron dostępność z 24 godzin, 7 i 30 dni, przerwy i wykres czasu odpowiedzi (przez stan serwera).
- Właściciel — ogląda statystyki na stronie diagnostyki (zakładka „Odwiedziny”), nie ten katalog; usunięcie `strony-historia.json`
  zeruje historię dostępności.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `strony-historia.json` | dla każdego celu i drogi sprawdzania (`zewnatrz`, `lokalnie`): liczniki prób i prób udanych w każdej godzinie z 30 dni, przerwy z czasem trwania, ostatnie czasy odpowiedzi, stan potwierdzania awarii | usługa | tak (zapis atomowy co 10 min i od razu po zmianie stanu celu, wpisy starsze niż 30 dni usuwa usługa) |
| `strony-cele-sasiadow.json` | ostatnia lista celów drugiego serwera (potrzebna zaraz po restarcie, zanim usługa pobierze jego stan) | usługa | tak (odnawiana przy każdej zmianie listy) |
| `wyciszenia-alarmow.json` | wyciszenia alarmów krytycznych tego serwera na czas (0600): identyfikator alarmu, początek i koniec, najdłużej doba; wygasłe wpisy znikają przy kolejnym zapisie | usługa | tak |
| `historia-alarmow.json` | alarmy trwające i minione z ostatnich 30 dni (najwyżej 500, 0600) do listy „Historia alarmów” | usługa | tak (zapis atomowy przy każdej zmianie, stare wpisy usuwa usługa) |
| `danaco-config/` | dane zakładki Danaco Config, prawa 0700 root: dziennik uruchomień Claude, wynik przeszukania kodu, statystyki przechwytywania, propozycje zmian konfiguracji i blokada zapisu; opis w README głównym, rozdział „Danaco Config” | usługa | tak |
| `danaco-config/uruchomienia/RRRR-MM-DD.jsonl` | dziennik uruchomień Claude z doby (0600): wiersze `start` (binarka, flagi, konto, projekt, model, wysiłek, miejsce, polecenie z zamaskowanymi sekretami) i `koniec`; najwyżej 50 000 wierszy na dobę | usługa | tak (pliki starsze niż `danaco_config.retencja_dni`, domyślnie 30 dni, usuwa usługa) |
| `danaco-config/kod.json` | wynik ostatniego przeszukania kodu projektów (liczniki na projekt i zamaskowane przykłady, 0600), odświeżany co `co_ile_skanu_kodu_s` | usługa | tak |
| `danaco-config/przechwytywanie.json` | statystyki przechwytywania uruchomień (tryb, liczniki zdarzeń, procesy bez odczytu, przepełnienia bufora), co 30 s | usługa | tak |
| `danaco-config/propozycje/` | propozycje zmian konfiguracji miejsc przygotowane podglądem (0600, zawierają treść zmiany, ważne 30 minut, najwyżej 20) | usługa | nie (znikają po zapisie albo po wygaśnięciu) |
| `danaco-config/tmp/`, `danaco-config/zapis.lock` | nakładki próbnego składania konfiguracji (znikają po sprawdzeniu) i zamek zapisu konfiguracji | usługa | nie |
| `kontrole/` | katalog przyjmowania wyników monitorów aplikacji (np. e-kancelaria.app): pliki JSON zapisywane przez root, z których usługa robi alarmy krytyczne z powiadomieniem push (opis i format: `kontrole/README.md`) | instalator (katalog), monitory aplikacji (zawartość) | tak |
| `printer/print-audit.jsonl` | audyt drukowania z panelu (0600; katalog `printer/` 0750 zakłada `printer_data_path`): czas, użytkownik, nazwa pliku, preset, kopie, `job_id`, wynik (`submitted`, `rejected`, `error`); jeden wiersz JSON na próbę druku | usługa | tak (bez retencji) |
| `printer/tasks.json` | stan zadań drukarki w tle (utworzenie i przywrócenie kopii konfiguracji): `running`, `succeeded`, `failed`, `interrupted` (po restarcie usługi), wynik albo błąd; zapis atomowy 0600, najwyżej 50 ostatnich | usługa | tak |
| `printer/uploads/` | pliki do druku wysłane ze strony przez `/api/pliki/wyslij` (akcja `printer.print` drukuje tylko pliki z tego katalogu); katalog zakłada trasa `GET /api/printer/presets` | strona (wysyłanie plików), usługa | nie |
| `printer/scans/` | skany z drukarki przez eSCL (0700): pliki `scan-RRRRMMDD-GGMMSS-NNN.pdf` (albo `.jpg`, `.tiff`; 0600, czas UTC, NNN to numer dokumentu w zadaniu, do 500); katalog zakłada pierwszy skan | usługa (akcja `printer.scan.start`) | tak (retencja `printer.scan_retention_days`, domyślnie 90 dni, i limit `printer.scan_quota_bytes`, domyślnie 2 GiB; starsze skany są usuwane trwale po każdym skanie i raz na dobę przez monitor drukarki; skany usuwane przez użytkownika (akcja `printer.scan.delete`) idą do kosza serwera, a gdy konto usługi nie ma do niego dostępu, nic nie jest kasowane; retencja i limit miejsca usuwają trwale) |
| `printer/scans.json`, `printer/scans.lock` | indeks skanów (0600, zapis atomowy: nazwa, czas, rozmiar, SHA-256, format, tryb koloru, rozdzielczość, źródło, dwustronnie, liczba dokumentów w zadaniu, liczba stron, zlecający) i zamek zmian indeksu. Zasada eksploatacji: pola `scan_retention_days`, `scan_quota_bytes`, `scan_job_timeout_s` i `scan_job_accept_timeout_s` sekcji `printer` dopisuje się do ustawień produkcji dopiero po wydaniu wersji z modułem skanowania (starsza wersja odrzuca nieznane pola i usługa nie wczyta ustawień), a przy cofnięciu wydania trzeba je z ustawień usunąć; bez tych pól działają wartości domyślne | usługa | tak |
| `asystent/` | dane asystenta AI: katalog konfiguracji Claude Code, instrukcja, ustawienia okna i rozmowy (konfiguracja Code CLI i polityka na `/etc/claude-code` pochodzą z miejsca `diagnostic/asystent` w danaco-config); opis w `app/asystent/README.md` | usługa | tak |
| `asystent/zarzadzane/` | pozostałość sprzed miejsca Code CLI (dawna polityka asystenta); usługa już jej nie tworzy ani nie montuje — do usunięcia przez kosz po wydaniu | usługa (dawniej) | nie |
| `asystent/konfiguracja/` | `CLAUDE_CONFIG_DIR` asystenta (`<konto asystenta> 0700`): historia rozmów do wznowienia (katalog projektu z miejsca, `projects/diagnostic-asystent`) i stan Claude Code; zawartość zarządzana przez Claude Code, stare sesje znikają po czasie pamięci modelu z okna ustawień | Claude Code | tak |
| `wyniki-maszyn/` | archiwa tar.gz wyników maszyn wirtualnych czekające na pobranie jednorazowym linkiem (prawa 0700 root); pusty, gdy nikt nie pobiera | usługa (przy pobieraniu wyników) | nie (plik znika po pobraniu albo po 120 s; osierocone pliki starsze niż 10 min usuwa następne pobranie) |
| `backup-points/` | katalog roboczy podglądu restore pointu Veeam, prawa 0700 root (widok całej kopii serwera); pusty, gdy żaden restore point nie jest zamontowany | usługa (przy montowaniu restore pointu) | nie (znika po odmontowaniu) |
| `backup-points/montaz/` | tu agent Veeam montuje punkt (jeden na serwer); własne, prywatne montowanie; odmontowanie ręczne albo po 15 min bez czynności | agent Veeam, `punkty_kopii.py` | nie |
| `backup-points/montowanie.json`, `montowanie.aktywnosc`, `montowanie.zamek` | rejestr zamontowanego punktu (0600), czas ostatniej czynności w punkcie (czas modyfikacji pliku) i zamek operacji | `punkty_kopii.py` | nie |
| `odwiedziny/` | dane odwiedzin, prawa 0700 root (zawierają pełne adresy IP z ostatnich 90 dni) | instalator (katalog), usługa (zawartość) | tak |
| `odwiedziny/odwiedziny.sqlite` | baza: wizyty i odsłony z pełnym adresem IP (90 dni), dzienne agregaty (bezterminowo), wyniki Search Console, pozycje odczytu dzienników; tryb WAL | usługa | tak |
| `odwiedziny/odwiedziny.sqlite-wal`, `odwiedziny/odwiedziny.sqlite-shm` | pliki pomocnicze trybu WAL, znikają po zamknięciu bazy | SQLite | nie |
| `odwiedziny/adresy-wlasciciela.json` | adresy pełnych logowań właściciela do diagnostyki (0600, najwyżej 500 adresów, przy każdym do 30 czasów logowań, do 180 dni): ich wizyty to ruch własny; drugi serwer dostaje listę w zapytaniach serwera naprawczego | usługa | tak |
| `odwiedziny/geo/` | bazy lokalizacji DB-IP Lite (miasto, ASN), pobierane raz w miesiącu | usługa | tak |
| `odwiedziny/geo/dbip-city-lite.mmdb`, `odwiedziny/geo/dbip-asn-lite.mmdb` | bieżące bazy (CC BY 4.0, „IP geolocation by DB-IP”, https://db-ip.com); poprzednia wersja zostaje do chwili podmiany | usługa | tak |
| `odwiedziny/geo/geo-stan.json` | miesiąc ostatniej udanej aktualizacji, czas ostatniej próby i błąd | usługa | tak |

## Sprzątanie
Usługa sama usuwa z historii stron godziny starsze niż 30 dni oraz cele, które zniknęły z konfiguracji i nie mają już prób
z ostatnich 30 dni (pliki stron zajmują razem rzędu megabajta). Z bazy odwiedzin usuwa wizyty i odsłony starsze niż 90 dni
(po przeliczeniu ich dni do agregatów, które zostają bezterminowo) i zwalnia miejsce w pliku. Pliki `.mmdb` są podmieniane
atomowo po pobraniu nowej wersji; plik `*.nowy` po przerwanym pobraniu usługa usuwa przy następnej próbie. Rozmiar bazy to kilka
megabajtów na miesiąc ruchu obu serwerów. Po zdjęciu serwera ze strony katalog zostaje razem z katalogiem wyjścia.
