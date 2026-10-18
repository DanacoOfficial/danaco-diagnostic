# `testy/kontraktowe/` — testy kontraktu zewnętrznego

## Cel
Każdy test porównuje to, co kod rzeczywiście udostępnia na zewnątrz (pola pliku ustawień, jednostki systemd, podpolecenia
narzędzi), z plikiem zamrożonym w `kontrakt/`. Zmiana kontraktu jest wtedy widoczna w przeglądzie jako zmiana pliku JSON,
a nie jako skutek uboczny zmiany w kodzie.

## Kto korzysta
Pełny zestaw testów (`testy/rownolegle.py`), właściciele pakietów zmieniający ustawienia, jednostki albo narzędzia
(odświeżają plik kontraktu świadomie), W14 (tabela pól ustawień w dokumentacji powstaje z `kontrakt/ustawienia-pola.json`).

## Wykaz
| Plik | Co porównuje |
| --- | --- |
| `test_ustawienia_pola.py` | zbiory pól każdej sekcji ustawień i pola wycofane z `danaco_diagnostic.ustawienia` ↔ `kontrakt/ustawienia-pola.json` |
| `test_jednostki_systemd.py` | szablony `app/systemd/*.szablon` (nazwy, `ExecStart`, `SyslogIdentifier`, `WatchdogSec`, `TimeoutStopSec`, `MemoryMax`) ↔ `kontrakt/jednostki-systemd.json` |
| `test_narzedzia.py` | podpolecenia `danaco-diagnostic-wydanie` (argparse), opcje `danaco-diagnostic-zainstaluj` z sekcji pomocy i pola pliku zadania `danaco-diagnostic-release-job` ↔ `kontrakt/narzedzia.json` |
| `kontrakt/` | pliki zamrożone i `README.md` z zasadami odświeżania |

Uruchomienie: `cd app && /usr/bin/python3 -m unittest discover -s testy/kontraktowe -t . -q` (pakiet ma wspólny `__init__.py` bez
`load_tests`, więc `python3 -m unittest testy.kontraktowe` sam nie znajdzie testów).

## Sprzątanie
Zamierzona zmiana kontraktu: zmień kod, odśwież plik poleceniem podanym w komunikacie testu (każdy moduł testu ma `--zapisz`),
przejrzyj różnicę w `git diff` i opisz ją w commicie. Nowy kontrakt: moduł `test_<nazwa>.py` z funkcją budującą słownik z kodu,
plik `kontrakt/<nazwa>.json` i wiersz w tej tabeli oraz w `kontrakt/README.md`.
