# `testy/jednostkowe/http/` — testy warstwy 6, `danaco_diagnostic/http/`

## Cel
Miejsce na testy warstwy HTTP (`danaco_diagnostic/http/`: serwer, obsługa żądania, rejestr tras, błędy, trasy po domenach). Dziś te testy leżą w płaskich plikach `testy/test_serwer*.py` i `test_*_api.py`; przenosi je relokacja w fali 3.

## Kto korzysta
Pełny zestaw testów (`testy/rownolegle.py` odkrywa podkatalogi samodzielnie) oraz wykonawcy zmieniający moduły tej warstwy.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Nowy plik testów dopisz do tabeli wyżej razem z jednozdaniowym opisem tego, co sprawdza.
