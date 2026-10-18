# app/testy/e2e

## Cel
Test od początku do końca na prawdziwych serwerach Danaco (staging): sprawdza wersję programu tak, jak użyje jej właściciel. Próbna usługa
(port 9195, próbne hasło, kod e-mail do pliku) na danaco-nexus i przeglądarka: logowanie, eksplorator plików na danaco-nexus i danaco-server
(w katalogu próbnym w /tmp), podgląd, szukanie, zaznaczanie, kosz (katalog próbny usunięty do kosza, przeglądanie tylko do odczytu, przywrócenie
pod nową nazwą i bez konfliktu, usunięcie z kosza na stałe; katalog próbny w `/danaco-nexus/danaco-cache` na danaco-nexus i w
`/danaco-server/danaco-users` na danaco-server, bo /tmp jest od kosza wyłączony), kopie zapasowe, zakładka Odwiedziny (próbny dziennik Caddy),
widoki funkcji etapu B tylko do odczytu (Hooki w Danaco Config, Centrum zleceń, Wydania, Koszty i limity z kartą limitów: tytuł, koniec ładowania
bez komunikatu krytycznego, zrzut `e2e-<widok>.png`), dodawanie serwera bez dostępu SSH, wylogowanie oraz konto próbne (sesja roli „dowody”
z pliku `<katalog-roboczy>/konto-probne`: wejście bez hasła, odczyt Centrum zleceń, odmowa 403 dla plików, wykonania akcji i terminala).
`danaco-diagnostic-wydanie wydaj` uruchamia ten test dla każdej wersji przed produkcją.

## Wymagania
Test działa tylko na serwerze Danaco (zgodnie z przeznaczeniem; poza nim nie wystartuje):
- konto testu z `sudo -n` bez hasła (konto właściciela `danaco-official`): `systemd-run`, `systemctl`, `journalctl`, `chown`, `install`, `tar`, `sh -c`
  na tym serwerze i przez SSH na pozostałych;
- systemd z `systemd-run` (usługa próbna jako jednostka `DANACO_E2E_JEDNOSTKA`, domyślnie `danaco-diagnostic-e2e`) i katalog `/run/lock`
  zapisywalny dla konta testu (blokada `flock` jednej usługi próbnej na jednostkę);
- plik żywych ustawień produkcji (`ustawienia.json` albo `settings.json` w `/etc/danaco/secrets/danaco-diagnostic`, zapasowo w
  `/etc/danaco/danaco-diagnostic`), czytany przez `sudo -n`; usługa próbna dostaje jego kopię uzupełnioną o pola nowej wersji;
- SSH w trybie `BatchMode` (klucze w `~/.ssh/config` konta testu) do każdego niewyłączonego sąsiada z listy produkcji z `sudo -n` po drugiej
  stronie — tam ląduje kopia testowanej wersji w /tmp;
- Node 22 z Playwright pod `NODE_PATH` (domyślnie `/danaco-nexus/danaco-programs/kod/node/lib/node_modules`) i Chromium pod
  `PLAYWRIGHT_BROWSERS_PATH` (domyślnie `/danaco-nexus/danaco-cache/playwright`), `/usr/bin/python3` 3.13, `mktemp`, `flock`;
- katalog repozytorium konfiguracji (danaco-config) na serwerze — widoki Danaco Config są czytane tylko do odczytu.
Lekka kontrola `DANACO_E2E_LEKKI=1` (`danaco-diagnostic-wydanie wydaj --bez-testow`) nie potrzebuje SSH do sąsiadów ani przeglądarki.

## Kto korzysta
`app/danaco-diagnostic-wydanie` (staging), ręcznie konto właściciela (`danaco-official`) na danaco-nexus.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `uruchom.sh` | uruchomienie: blokada `/run/lock/<jednostka>.lock` (drugie wydanie czeka na koniec pierwszego, zamiast przejąć jednostkę i port), kopia testowanej wersji na pozostałych serwerach (/tmp, z ustawieniami uzupełnionymi o nowe pola), usługa próbna jako jednostka systemd, scenariusz, sprzątanie (`DANACO_E2E_APLIKACJA`, `DANACO_E2E_KATALOG`, `DANACO_E2E_PORT` i `DANACO_E2E_JEDNOSTKA` dla prób poza wydaniem); z `DANACO_E2E_LEKKI=1` (`danaco-diagnostic-wydanie wydaj --bez-testow`) tylko lekka kontrola: bez kopii na pozostałe serwery i bez scenariusza, sprawdza, że próbna usługa wstaje, odpowiada na `/api/zdrowie` i podaje stronę (200) | administrator | tak |
| `usluga_probna.py` | usługa próbna z kopią ustawień produkcji, hasłem próbnym i pocztą do plików; operacje na plikach tego serwera wykonuje testowana wersja; przy starcie wydaje konto próbne (rola „dowody”, tylko odczyt, najwyżej 24 h, ważne tylko w tej usłudze) i zapisuje jego klucz do pliku 0600 `konto-probne` konta testu | administrator | tak |
| `scenariusz.cjs` | scenariusz Playwright (własny scenariusz zamiast niego: `DANACO_E2E_SCENARIUSZ=<plik.cjs>` dla `uruchom.sh`, te same argumenty; konto próbne do dowodów i pomiarów kroków czyta klucz z `<katalog-roboczy>/konto-probne`, nigdy go nie wypisując) | administrator | tak |
| `dowody-funkcji.cjs` | dowód działania trzech funkcji (Centrum zleceń, Wydania, Koszty i limity) kontem próbnym: zrzuty w trzech układach (komputer jasny i ciemny, telefon), audyt axe-core WCAG 2.2 A/AA, odczyty API (kod i kształt, bez treści), wyłącznik awaryjny; wynik `dowody-<serwer>.json` obok zrzutów. Uruchomienie: `DANACO_E2E_SCENARIUSZ=<plik> DANACO_DOWODY_ETYKIETA=<serwer> uruchom.sh <katalog-na-zrzuty>`; dla usługi próbnej na innym serwerze: `DANACO_DOWODY_ADRES=<adres tunelu>` | administrator | tak |

## Sprzątanie
Katalogi próbne kosza i ich wpisy w koszu test usuwa sam (także po przerwaniu, przez API strony). Po teście katalog roboczy usługi próbnej trafia do kosza,
a katalogi próbne i kopie wersji w /tmp na serwerach są usuwane trwale (/tmp jest poza koszem). Nieudane usunięcie test zgłasza jako UWAGA.
