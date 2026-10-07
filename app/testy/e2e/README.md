# testy/e2e — test od początku do końca na prawdziwych serwerach

## Cel
Sprawdza wersję programu tak, jak użyje jej właściciel: próbna usługa (port 9195, próbne hasło, kod e-mail do pliku)
na danaco-nexus i przeglądarka: logowanie, eksplorator plików na danaco-nexus i danaco-server (w katalogu próbnym w
/tmp), podgląd, szukanie, zaznaczanie, kopie zapasowe, zakładka Odwiedziny (próbny dziennik Caddy), dodawanie serwera bez dostępu SSH, wylogowanie. To jest test
przedsionka: `danaco-diagnostic-wydanie wydaj` uruchamia go dla każdej wersji przed produkcją.

## Kto korzysta
`app/danaco-diagnostic-wydanie` (przedsionek), ręcznie konto admin.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `uruchom.sh` | uruchomienie: kopia testowanej wersji na pozostałych serwerach (/tmp, z ustawieniami uzupełnionymi o nowe pola), usługa próbna jako jednostka systemd, scenariusz, sprzątanie (`DANACO_E2E_APLIKACJA`, `DANACO_E2E_KATALOG`) | admin | tak |
| `usluga_probna.py` | usługa próbna z kopią ustawień produkcji, hasłem próbnym i pocztą do plików; operacje na plikach tego serwera wykonuje testowana wersja | admin | tak |
| `scenariusz.cjs` | scenariusz Playwright | admin | tak |

## Sprzątanie
Po teście katalog roboczy usługi próbnej trafia do kosza, a katalogi próbne i kopie wersji w /tmp na serwerach są usuwane trwale (/tmp jest poza koszem). Nieudane usunięcie test zgłasza jako UWAGA.
