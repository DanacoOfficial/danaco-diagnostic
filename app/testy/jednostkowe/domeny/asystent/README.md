# app/testy/jednostkowe/domeny/asystent

## Cel
Miejsce testów jednostkowych domeny asystenta (`danaco_diagnostic/domeny/asystent/`): usługa asystenta, miejsce Code CLI, rozmowy, załączniki,
ustawienia i instrukcja, klasyfikacja poleceń, proces na koncie miejsca, mowa. W fali 1 katalog jest szkieletem: testy leżą nadal płasko
w `app/testy/` (`test_asystent.py` z podstawami, `test_asystent_rozmowy.py`, `test_asystent_proces.py`, `test_asystent_diagnoza.py`,
`test_asystent_api.py`, `test_asystent_polecenia.py`, `test_asystent_regula_glosu.py`, `test_asystent_ustawienia*.py`, `test_asystent_zalaczniki.py`,
`test_mowa_google.py`); relokacja jest jednym krokiem fali 3, bo inne testy importują podstawy z `test_asystent.py`.

## Kto korzysta
`unittest discover` przechodzi przez ten pakiet; dopóki jest pusty, nie dodaje testów.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | pakiet testów domeny (docstring) | program (repozytorium) | tak |
| `README.md` | ten opis | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; testy sprzątają własne katalogi tymczasowe.
