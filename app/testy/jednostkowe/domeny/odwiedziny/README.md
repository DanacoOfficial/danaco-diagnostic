# app/testy/jednostkowe/domeny/odwiedziny

## Cel
Miejsce testów jednostkowych domeny odwiedzin (`app/danaco_diagnostic/domeny/odwiedziny/`). W fali 1 katalog jest pusty: dzisiejsze testy
leżą płasko w `app/testy/` (relokacja modułów `test_*.py` w fali 3, P1 §1.3), a nowe testy domeny powstają już tutaj.

## Kto korzysta
`cd app && /usr/bin/python3 -m unittest discover -s testy -t .` oraz `testy.rownolegle` (odkrywanie rekurencyjne przez `__init__.py`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | pakiet testów domeny | administrator | tak |

Testy przenoszone w fali 3: `test_agenci.py`, `test_zrodla_ruchu.py`, `test_mmdb.py`, `test_dzienniki_caddy.py`, `test_odwiedziny_automaty.py`,
`test_odwiedziny_dokladnosc.py`, `test_odwiedziny_domeny.py`, `test_odwiedziny_godziny.py`, `test_odwiedziny_klasyfikacja.py`,
`test_odwiedziny_odpornosc.py`, `test_odwiedziny_zapytania.py`, `test_odwiedziny_zbieranie.py`, `test_search_console.py`
(z pomocami `testy/pomoce/odwiedziny.py`, `testy/pomoce/mmdb_probny.py`); `test_odwiedziny_api.py` trafia do `jednostkowe/http/`.

## Sprzątanie
Nic nie przyrasta; testy piszą wyłącznie do katalogów tymczasowych.
