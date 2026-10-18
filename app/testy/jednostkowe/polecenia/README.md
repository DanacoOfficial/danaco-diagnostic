# app/testy/jednostkowe/polecenia

## Cel
Testy jednostkowe poleceń programu `danaco-diagnostic <polecenie>` (dziś `danaco_diagnostic/__main__.py`, od fali 2 pakiet `polecenia/`): parser,
tablica poleceń i same polecenia na atrapach — bez uruchamiania procesów, usługi i sieci.

## Kto korzysta
`cd app && /usr/bin/python3 -m unittest discover -s testy -t .` (także `testy/rownolegle.py`, w którym każda klasa testów jest osobną grupą) oraz
`/usr/bin/python3 -m unittest testy.jednostkowe.polecenia.test_main`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | pakiet testów warstwy 7 (polecenia) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `test_main.py` | parser i tablica poleceń, docstring z listą poleceń, `stan`, `strona`, `sprawdz`, `koszty`, `dostep-komputera`, `main` z błędem ustawień (A01-21) | administrator | tak |

Przenoszone w fali 3 (W21): `testy/test_sprawdzenie.py` (samokontrola instalacji).

## Sprzątanie
Nic nie przyrasta: katalogi tymczasowe testów sprząta `PrzypadekZKatalogiem`.
