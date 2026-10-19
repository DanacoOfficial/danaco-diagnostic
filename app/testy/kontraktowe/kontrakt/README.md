# `testy/kontraktowe/kontrakt/` — pliki zamrożonego kontraktu

## Cel
Obraz kontraktu zewnętrznego programu zapisany w plikach JSON: to, co czytają instalator, narzędzie wydań, jednostki systemd, właściciel
w pliku ustawień, strona i inne serwery Danaco (trasy API, kody błędów, nazwy akcji, podpolecenia, kształt stanu, kolejność kaskady interfejsu). Testy z katalogu wyżej porównują z nimi kod. Pliki są generowane z kodu (klucze posortowane, wcięcie 2, UTF-8 bez ucieczek),
więc ręczna edycja nie ma sensu: zmienia się kod i odświeża plik.

## Kto korzysta
Testy kontraktowe (`../test_*.py`), dokumentacja (tabela pól ustawień) i przegląd zmian — różnica w tych plikach to różnica kontraktu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `ustawienia-pola.json` | pola najwyższego poziomu, pola każdej sekcji (klucz to ścieżka sekcji, `[]` oznacza listę obiektów) i pola wycofane; odświeżenie: `cd app && /usr/bin/python3 -m testy.kontraktowe.test_ustawienia_pola --zapisz` | administrator | tak |
| `jednostki-systemd.json` | szablony jednostek: nazwa, `ExecStart`, `SyslogIdentifier`, `WatchdogSec`, `TimeoutStopSec`, `MemoryMax`; odświeżenie: `cd app && /usr/bin/python3 -m testy.kontraktowe.test_jednostki_systemd --zapisz` | administrator | tak |
| `narzedzia.json` | podpolecenia i opcje `danaco-diagnostic-wydanie`, opcje instalatora, pola pliku zadania `release-job`; odświeżenie: `cd app && /usr/bin/python3 -m testy.kontraktowe.test_narzedzia --zapisz` | administrator | tak |
| `trasy-api.json` | trasy API: `metoda`, `sciezka`, `obsluga`, `sesja`, `zrodlo_strony`, `tresc`, `maks_tresci_b`, `dowody`, `tylko_z_sasiada`; odświeżenie: `python3 narzedzia/kontrakt/trasy_api.py --zapisz`; opis kluczy: `narzedzia/kontrakt/README.md` | administrator | tak |
| `kody-bledow.json` | kod błędu API → nazwa statusu `HTTPStatus` (posortowane kody; zmiana statusu albo nowy kod to zmiana kontraktu) | administrator | tak |
| `akcje.json` | `AKCJE` (wszystkie nazwy akcji) i listy specjalne: `AKCJE_ODCZYTU`, `AKCJE_JEDNOCZESNE_POJEDYNCZO`, `TYLKO_LOKALNIE`, `Z_SEKRETEM`; odświeżenie: funkcja `listy_akcji()` z `test_lista_akcji.py` | administrator | tak |
| `podpolecenia.json` | `program`, `opcje` i `podpolecenia` programu `danaco-diagnostic`: argumenty, flagi, wybory, teksty pomocy; odświeżenie: funkcja `opis_parsera()` z `test_podpolecenia.py` | administrator | tak |
| `stan-ksztalt.json` | `stan_zbiorczy` (klucze `GET /api/stan`) i `serwer` (pola pierwszego poziomu każdej sekcji stanu serwera); odświeżenie: `cd app && /usr/bin/python3 -m testy.kontraktowe.test_stan_ksztalt --zapisz` | administrator | tak |
| `kaskada.json` | kolejność arkuszy i modułów interfejsu jak w `manifest.json` | administrator | tak |

## Sprzątanie
Pole albo podpolecenie wycofane z kodu znika z pliku przy odświeżeniu; wiersz w tabeli wyżej zostaje, dopóki istnieje plik.
