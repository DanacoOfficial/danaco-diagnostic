# `testy/kontraktowe/` — testy kontraktu zewnętrznego

## Cel
Każdy test porównuje to, co kod rzeczywiście udostępnia na zewnątrz (pola pliku ustawień, jednostki systemd, podpolecenia narzędzi i programu, trasy API,
kody błędów, lista akcji, kształt stanu serwera, kolejność kaskady interfejsu), z plikiem zamrożonym w `kontrakt/`. Zmiana kontraktu jest wtedy widoczna w przeglądzie jako zmiana pliku JSON, a nie jako skutek uboczny zmiany w kodzie.

## Kto korzysta
Pełny zestaw testów (`testy/rownolegle.py`), właściciele pakietów zmieniający ustawienia, jednostki albo narzędzia (odświeżają plik kontraktu
świadomie) oraz dokumentacja (tabela pól ustawień powstaje z `kontrakt/ustawienia-pola.json`). Uruchomienie:
`cd app && /usr/bin/python3 -m unittest discover -s testy/kontraktowe -t . -q` (pakiet ma wspólny `__init__.py` bez `load_tests`, więc samo
`python3 -m unittest testy.kontraktowe` nie znajdzie testów).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | administrator | tak |
| `test_ustawienia_pola.py` | zbiory pól każdej sekcji ustawień i pola wycofane z `danaco_diagnostic.ustawienia` ↔ `kontrakt/ustawienia-pola.json` | administrator | tak |
| `test_jednostki_systemd.py` | szablony `app/systemd/*.szablon` (nazwy, `ExecStart`, `SyslogIdentifier`, `WatchdogSec`, `TimeoutStopSec`, `MemoryMax`) ↔ `kontrakt/jednostki-systemd.json` | administrator | tak |
| `test_narzedzia.py` | podpolecenia `danaco-diagnostic-wydanie` (argparse), opcje `danaco-diagnostic-zainstaluj` z sekcji pomocy i pola pliku zadania `danaco-diagnostic-release-job` ↔ `kontrakt/narzedzia.json` | administrator | tak |
| `test_trasy_api.py` | tablica tras API z rejestru `http.rejestr_tras.TRASY` (metoda, ścieżka, wymaganie sesji, źródło strony, limit treści, dostęp konta próbnego, trasy tylko dla sąsiadów) ↔ `kontrakt/trasy-api.json` | administrator | tak |
| `test_kody_bledow.py` | kody błędów API i ich statusy HTTP (`http.bledy.KODY_BLEDOW`, suma tabel domen) ↔ `kontrakt/kody-bledow.json` | administrator | tak |
| `test_lista_akcji.py` | pełna lista nazw akcji i przynależność do list specjalnych ↔ `kontrakt/akcje.json` | administrator | tak |
| `test_podpolecenia.py` | podpolecenia `danaco-diagnostic`, ich argumenty, flagi, wybory i teksty pomocy ↔ `kontrakt/podpolecenia.json` | administrator | tak |
| `test_stan_ksztalt.py` | klucze stanu zbiorczego `GET /api/stan` i pola pierwszego poziomu każdej sekcji stanu serwera ↔ `kontrakt/stan-ksztalt.json` | administrator | tak |
| `test_index_z_manifestu.py` | `szablon/index.html` równa się wynikowi generatora z `manifest.json` (bloki generowane, kontenery `data-komponent`) | administrator | tak |
| `test_kolejnosc_kaskady.py` | kolejność arkuszy i modułów w `manifest.json` ↔ `kontrakt/kaskada.json`, pary zależności, bajtowa zgodność składania z manifestu ze składaniem sprzed manifestu | administrator | tak |
| `kontrakt/` | pliki zamrożone i ich opis (zasady odświeżania) | administrator | tak |

## Sprzątanie
Zamierzona zmiana kontraktu: zmień kod, odśwież plik poleceniem podanym w komunikacie testu (każdy moduł testu ma `--zapisz`), przejrzyj różnicę
w `git diff` i opisz ją w commicie. Nowy kontrakt: moduł `test_<nazwa>.py` z funkcją budującą słownik z kodu, plik `kontrakt/<nazwa>.json` i wiersz
w tabelach wyżej oraz w `kontrakt/README.md`.
