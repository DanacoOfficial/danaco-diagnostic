# app/testy/jednostkowe/domeny/dostepy

## Cel
Testy jednostkowe domeny dostępów (`danaco_diagnostic/domeny/dostepy/`, warstwa 4). W fali 1 tylko test samego pakietu (kody błędów, wykaz modułów,
aliasy dawnych ścieżek); testy modułów zostają płasko w `app/testy/` do fali 3.

## Kto korzysta
`cd app && /usr/bin/python3 -m unittest discover -s testy -t .` (także `testy/rownolegle.py`), wykonawcy pakietów W04 (fala 1), W21 (fala 3).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | pakiet testów domeny dostępów | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `test_pakiet_dostepy.py` | `KODY_BLEDOW` domeny zgodne z `serwer.STATUSY_BLEDOW`, `__all__` wskazuje istniejące moduły, aliasy dawnych ścieżek są tym samym modułem, wartości startowe pod `KANDYDACI_STARTOWI` | administrator | tak |

Przenoszone w fali 3 (W21): `testy/test_dostepy.py`.

## Sprzątanie
Nic nie przyrasta.
