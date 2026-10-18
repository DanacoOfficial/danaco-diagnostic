# `testy/jednostkowe/interfejs/` — testy warstwy 2, `danaco_diagnostic/interfejs/`

## Cel
Miejsce na testy składania strony z komponentów, szablonu, manifestu i pakietów ładowanych na żądanie (`danaco_diagnostic/interfejs/`). Dziś te testy leżą w płaskich plikach `testy/test_skladanie_interfejsu.py`, `test_strona.py`, `test_szablon_funkcje.py`, `test_pakiety_na_zadanie.py` (właściciel: pakiet interfejsu); przenosi je relokacja w fali 3.

## Kto korzysta
Pełny zestaw testów (`testy/rownolegle.py` odkrywa podkatalogi samodzielnie) oraz wykonawcy zmieniający moduły tej warstwy.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Nowy plik testów dopisz do tabeli wyżej razem z jednozdaniowym opisem tego, co sprawdza.
