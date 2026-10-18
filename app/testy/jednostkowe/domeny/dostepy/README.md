# app/testy/jednostkowe/domeny/dostepy

## Cel
Testy jednostkowe domeny dostępów (`danaco_diagnostic/domeny/dostepy/`, warstwa 4). W fali 1 katalog jest pusty: testy modułów i testy samego pakietu
(`TestPakietuDostepy`: kody błędów, wykaz modułów, aliasy dawnych ścieżek) zostają płasko w `app/testy/` do fali 3.

## Kto korzysta
`cd app && /usr/bin/python3 -m unittest discover -s testy -t .` (także `testy/rownolegle.py`), wykonawcy pakietów W04 (fala 1), W21 (fala 3).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | pakiet testów domeny dostępów | administrator | tak |
| `README.md` | ten opis | administrator | tak |

Przenoszone w fali 3 (W21): `testy/test_dostepy.py` (razem z `TestPakietuDostepy` i testem położenia wartości startowych).

## Sprzątanie
Nic nie przyrasta.
