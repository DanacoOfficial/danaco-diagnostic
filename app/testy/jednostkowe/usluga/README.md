# app/testy/jednostkowe/usluga

## Cel
Miejsce na testy jednostkowe usługi (warstwa 7: `usluga.py`; od fali 2 pakiet `usluga/` — kompozycja współpracowników, pętle wątków, próbkowanie,
watchdog systemd — W12). W fali 1 katalog jest pusty: testy zostają płasko w `app/testy/` do fali 3.

## Kto korzysta
`cd app && /usr/bin/python3 -m unittest discover -s testy -t .` (także `testy/rownolegle.py`), wykonawcy pakietów W12 (fala 2) i W21 (fala 3).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | pakiet testów usługi | administrator | tak |
| `README.md` | ten opis | administrator | tak |

Przenoszone w fali 3 (W21): `testy/test_usluga_probna.py`; `testy/test_usluga.py` (dwie usługi na localhost) i `testy/test_serwer_naprawczy.py` przechodzą do
`testy/integracyjne/`.

## Sprzątanie
Nic nie przyrasta.
