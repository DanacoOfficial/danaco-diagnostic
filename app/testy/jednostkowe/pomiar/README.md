# app/testy/jednostkowe/pomiar

## Cel
Miejsce testów skryptu pomiaru czasu na stronie witryn (`app/pomiar/o.js`, `app/pomiar/README.md`). W fali 1 katalog jest pusty:
dzisiejszy `test_pomiar.py` leży płasko w `app/testy/` (relokacja w fali 3, P1 §1.3); scenariusze przeglądarkowe pomiaru zostają
w `app/testy/pomiar/scenariusze.cjs` (uruchamia je `test_pomiar_przegladarka.py` tylko z `DANACO_TESTY_PRZEGLADARKA=1`).

## Kto korzysta
`cd app && /usr/bin/python3 -m unittest discover -s testy -t .` oraz `testy.rownolegle`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | pakiet testów pomiaru | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
