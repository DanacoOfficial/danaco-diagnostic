# app/testy/jednostkowe/domeny/alarmy

## Cel
Testy jednostkowe domeny alarmów (`app/danaco_diagnostic/domeny/alarmy/`): akcje wyciszania alarmów (`wyciszenia_akcje`) i powiadomienia
o alarmach (`powiadomienia`).

## Kto korzysta
- `cd app && /usr/bin/python3 -m unittest testy.jednostkowe.domeny.alarmy -q`;
- `testy.rownolegle jednostkowe`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | pakiet testów (docstring) | administrator | tak |
| `README.md` | ten opis | administrator | tak |

Dzisiejsze testy domeny (`testy/test_alarmy_dzialania.py`, `test_powiadomienia_alarmow.py`) zostają w `app/testy/` i są przenoszone w fali 3 (W21);
nowe testy domeny powstają od razu tutaj.

## Sprzątanie
Nic nie przyrasta.
