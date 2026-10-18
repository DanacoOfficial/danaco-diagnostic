# app/testy/jednostkowe/domeny/strony

## Cel
Miejsce testów jednostkowych domeny stron (`app/danaco_diagnostic/domeny/strony/`). W fali 1 katalog jest pusty: dzisiejsze testy leżą
płasko w `app/testy/` (relokacja modułów `test_*.py` w fali 3, P1 §1.3), a nowe testy domeny powstają już tutaj.

## Kto korzysta
`cd app && /usr/bin/python3 -m unittest discover -s testy -t .` oraz `testy.rownolegle` (odkrywanie rekurencyjne przez `__init__.py`).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | pakiet testów domeny | administrator | tak |

Testy przenoszone w fali 3: `test_strony.py`, `test_strony_cele.py`, `test_strony_historia.py`, `test_strony_sondy.py`, `test_strony_na_zadanie.py`.

## Sprzątanie
Nic nie przyrasta; testy piszą wyłącznie do katalogów tymczasowych.
