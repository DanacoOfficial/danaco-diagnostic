# testy/e2e — test od początku do końca na prawdziwych serwerach

## Cel
Sprawdza wersję programu tak, jak użyje jej właściciel: próbna usługa (port 9195, próbne hasło, kod e-mail do pliku)
na danaco-nexus i przeglądarka: logowanie, eksplorator plików na danaco-nexus i danaco-server (w katalogu próbnym w
/tmp), podgląd, szukanie, zaznaczanie, kosz (katalog próbny usunięty do kosza, przeglądanie tylko do odczytu, przywrócenie pod nową
nazwą i bez konfliktu, usunięcie z kosza na stałe; katalog próbny w `/danaco-nexus/danaco-cache` na danaco-nexus i w `/danaco-server/danaco-user` na danaco-server,
bo /tmp jest od kosza wyłączony), kopie zapasowe, zakładka Odwiedziny (próbny dziennik Caddy), dodawanie serwera bez dostępu SSH, wylogowanie. To jest test
przedsionka: `danaco-diagnostic-wydanie wydaj` uruchamia go dla każdej wersji przed produkcją.

## Kto korzysta
`app/danaco-diagnostic-wydanie` (przedsionek), ręcznie konto admin.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `uruchom.sh` | uruchomienie: blokada `/run/lock/<jednostka>.lock` (drugie wydanie czeka na koniec pierwszego, zamiast przejąć jednostkę i port), kopia testowanej wersji na pozostałych serwerach (/tmp, z ustawieniami uzupełnionymi o nowe pola), usługa próbna jako jednostka systemd, scenariusz, sprzątanie (`DANACO_E2E_APLIKACJA`, `DANACO_E2E_KATALOG`, `DANACO_E2E_PORT` i `DANACO_E2E_JEDNOSTKA` dla prób poza wydaniem); z `DANACO_E2E_LEKKI=1` (`danaco-diagnostic-wydanie wydaj --bez-testow`) tylko lekka kontrola: bez kopii na drugie serwery i bez scenariusza, sprawdza, że próbna usługa wstaje, odpowiada na `/api/zdrowie` i podaje stronę (200) | admin | tak |
| `usluga_probna.py` | usługa próbna z kopią ustawień produkcji, hasłem próbnym i pocztą do plików; operacje na plikach tego serwera wykonuje testowana wersja | admin | tak |
| `scenariusz.cjs` | scenariusz Playwright | admin | tak |

## Sprzątanie
Katalogi próbne kosza i ich wpisy w koszu test usuwa sam (także po przerwaniu, przez API strony). Po teście katalog roboczy usługi próbnej trafia do kosza, a katalogi próbne i kopie wersji w /tmp na serwerach są usuwane trwale (/tmp jest poza koszem). Nieudane usunięcie test zgłasza jako UWAGA.
