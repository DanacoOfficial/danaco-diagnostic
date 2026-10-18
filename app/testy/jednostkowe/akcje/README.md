# app/testy/jednostkowe/akcje

## Cel
Miejsce na testy jednostkowe warstwy akcji (warstwa 5: `akcje.py`, `akcje_zarzadzania.py`, `odczyty_zarzadzania.py`, `historia_napraw.py`; od fali 2 pakiet
`akcje/` — W13). W fali 1 katalog jest pusty: testy zostają płasko w `app/testy/` do fali 3.

## Kto korzysta
`cd app && /usr/bin/python3 -m unittest discover -s testy -t .` (także `testy/rownolegle.py`), wykonawcy pakietów W13 (fala 2) i W21 (fala 3).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | pakiet testów warstwy akcji | administrator | tak |
| `README.md` | ten opis | administrator | tak |

Przenoszone w fali 3 (W21): `testy/test_akcje.py`, `testy/test_historia_napraw.py`, `testy/test_odczyty_zarzadzania.py`; `testy/test_nazwy_akcji.py` przechodzi do
`testy/kontraktowe/`, `testy/test_akcje_maszyn.py` do `testy/jednostkowe/domeny/zarzadzanie/`.

## Sprzątanie
Nic nie przyrasta.
