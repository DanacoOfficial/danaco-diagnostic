# app/testy/jednostkowe/domeny/aktualizacje

## Cel
Testy jednostkowe domeny aktualizacji (`app/danaco_diagnostic/domeny/aktualizacje/`): zadanie instalacji uruchamiane poza usługą (`zadanie`)
i wstrzymywanie pakietów (`wstrzymanie_pakietow`).

## Kto korzysta
- `cd app && /usr/bin/python3 -m unittest testy.jednostkowe.domeny.aktualizacje -q`;
- `testy.rownolegle jednostkowe`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | pakiet testów (docstring) | administrator | tak |
| `README.md` | ten opis | administrator | tak |

Dzisiejsze testy domeny (`testy/test_aktualizacje.py` w części dotyczącej zadania, `test_wstrzymanie_pakietow.py`) zostają w `app/testy/` i są
przenoszone w fali 3 (W21); nowe testy domeny powstają od razu tutaj.

## Sprzątanie
Nic nie przyrasta.
