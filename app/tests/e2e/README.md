<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# tests/e2e — test od początku do końca na prawdziwych serwerach

## Cel
Sprawdza wersję programu tak, jak użyje jej właściciel: próbna usługa (port 9195, próbne hasło, kod e-mail do pliku)
na danaco-nexus i przeglądarka: logowanie, eksplorator plików na danaco-nexus i danaco-server (w katalogu próbnym w
/tmp), podgląd, szukanie, zaznaczanie, kosz (katalog próbny usunięty do kosza, przeglądanie tylko do odczytu, przywrócenie pod nową
nazwą i bez konfliktu, usunięcie z kosza na stałe; katalog próbny w `/danaco-nexus/danaco-cache` na danaco-nexus i w `/danaco-server/danaco-users` na danaco-server,
bo /tmp jest od kosza wyłączony), kopie zapasowe, zakładka Odwiedziny (próbny dziennik Caddy), widoki tylko do odczytu (Hooki w Danaco
Config, Centrum zleceń, Wydania, Koszty i limity z kartą limitów: tytuł, koniec ładowania bez komunikatu krytycznego, zrzut `e2e-<widok>.png`),
dodawanie serwera bez dostępu SSH, wylogowanie oraz konto próbne (sesja roli „dowody” z pliku `<katalog-roboczy>/konto-probne`,
wejście bez hasła, odczyt Centrum zleceń, odmowa 403 dla plików, wykonania akcji i terminala). To jest test
staging: `danaco-diagnostic-release wydaj` uruchamia go dla każdej wersji przed produkcją.

## Kto korzysta
`app/danaco-diagnostic-release` (staging), ręcznie konto danaco-official.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | danaco-official | tak |
| `run.sh` | uruchomienie: blokada `/run/lock/<jednostka>.lock` (drugie wydanie czeka na koniec pierwszego, zamiast przejąć jednostkę i port), kopia testowanej wersji na pozostałych serwerach (/tmp, z ustawieniami uzupełnionymi o nowe pola), usługa próbna jako jednostka systemd, scenariusz, sprzątanie (`DANACO_E2E_APLIKACJA`, `DANACO_E2E_KATALOG`, `DANACO_E2E_PORT` i `DANACO_E2E_JEDNOSTKA` dla prób poza wydaniem); z `DANACO_E2E_LEKKI=1` (`danaco-diagnostic-release wydaj --bez-testow`) tylko lekka kontrola: bez kopii na drugie serwery i bez scenariusza, sprawdza, że próbna usługa wstaje, odpowiada na `/api/zdrowie` i podaje stronę (200) | danaco-official | tak |
| `sample_service.py` | usługa próbna z kopią ustawień produkcji, hasłem próbnym i pocztą do plików; operacje na plikach tego serwera wykonuje testowana wersja; przy starcie wydaje konto próbne (rola „dowody”, tylko odczyt, najwyżej 24 h, ważne tylko w tej usłudze) i zapisuje jego klucz do pliku 0600 `konto-probne` konta testu | danaco-official | tak |
| `scenario.cjs` | scenariusz Playwright (własny scenariusz zamiast niego: `DANACO_E2E_SCENARIUSZ=<plik.cjs>` dla `run.sh`, te same argumenty; konto próbne do dowodów i pomiarów kroków czyta klucz z `<katalog-roboczy>/konto-probne`, nigdy go nie wypisując) | danaco-official | tak |

| `feature-evidence.cjs` | dowód działania trzech funkcji (Centrum zleceń, Wydania, Koszty i limity) kontem próbnym: zrzuty w trzech układach (komputer jasny i ciemny, telefon), audyt axe-core WCAG 2.2 A/AA, odczyty API (kod i kształt, bez treści), wyłącznik awaryjny; wynik `dowody-<serwer>.json` obok zrzutów. Uruchomienie: `DANACO_E2E_SCENARIUSZ=<plik> DANACO_DOWODY_ETYKIETA=<serwer> run.sh <katalog-na-zrzuty>`; dla usługi próbnej na drugim serwerze: `DANACO_DOWODY_ADRES=<adres tunelu>` | danaco-official | tak |

## Sprzątanie
Katalogi próbne kosza i ich wpisy w koszu test usuwa sam (także po przerwaniu, przez API strony). Po teście katalog roboczy usługi próbnej trafia do kosza, a katalogi próbne i kopie wersji w /tmp na serwerach są usuwane trwale (/tmp jest poza koszem). Nieudane usunięcie test zgłasza jako UWAGA.
