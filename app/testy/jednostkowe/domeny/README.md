# `testy/jednostkowe/domeny/` — testy warstwy 4, `danaco_diagnostic/domeny/`

## Cel
Miejsce na testy domen (`danaco_diagnostic/domeny/<domena>/`): jeden podkatalog na domenę z własnym `__init__.py` i `README.md`. Podkatalogi zakładają właściciele domen, gdy przenoszą testy swoich modułów; do relokacji w fali 3 testy domen leżą w płaskich plikach `testy/test_*.py`.

## Kto korzysta
Pełny zestaw testów (`testy/rownolegle.py` odkrywa podkatalogi samodzielnie) oraz wykonawcy zmieniający moduły tej warstwy.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie. Nowy plik testów dopisz do tabeli wyżej razem z jednozdaniowym opisem tego, co sprawdza.
