# app/testy/jednostkowe/domeny/koszty

## Cel
Miejsce testów jednostkowych domeny kosztów (cennik, agregacja, limity, alarmy, edytor limitów) — odbicie `danaco_diagnostic/domeny/koszty/`. W fali 1 katalog jest pusty: testy zostają
w `app/testy/test_koszty.py` (§1.3 planu), a przenosi je W21 w fali 3 razem z przepisaniem importów.

## Kto korzysta
`testy/rownolegle.py` i `python3 -m unittest discover` (pakiet z `__init__.py` jest odkrywany, choć na razie bez testów).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | oznacza katalog jako pakiet testów domeny | administrator | tak |
| `README.md` | ten opis | administrator | tak |

## Sprzątanie
Nic nie przyrasta; testy używają katalogów tymczasowych.
