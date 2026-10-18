# app/testy/jednostkowe/domeny/serwery

## Cel
Testy jednostkowe domeny serwerów (`danaco_diagnostic/domeny/serwery/`, warstwa 4). W fali 1 tylko test samego pakietu (kody błędów, wykaz modułów,
aliasy dawnych ścieżek); testy modułów zostają płasko w `app/testy/` do fali 3.

## Kto korzysta
`cd app && /usr/bin/python3 -m unittest discover -s testy -t .` (także `testy/rownolegle.py`), wykonawcy pakietów W04 (fala 1), W17 (fala 2), W21 (fala 3).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | pakiet testów domeny serwerów | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `test_pakiet_serwery.py` | `KODY_BLEDOW` domeny zgodne z `serwer.STATUSY_BLEDOW`, `__all__` wskazuje istniejące moduły, aliasy dawnych ścieżek (także adapterów `pliki/serwerow`, `poczta/serwerow`, `zarzadzanie/zadania_szczegoly`) są tym samym modułem | administrator | tak |

Przenoszone w fali 3 (W21): `testy/test_sasiedzi.py`, `testy/test_dodawanie_serwerow.py`, `testy/test_polaczenia.py`, `testy/test_dostep.py` (część tunelu).

## Sprzątanie
Nic nie przyrasta.
