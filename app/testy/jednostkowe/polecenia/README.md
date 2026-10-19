# app/testy/jednostkowe/polecenia

## Cel
Testy jednostkowe poleceń programu `danaco-diagnostic <polecenie>` (pakiet `danaco_diagnostic/polecenia/`, `__main__.py` jest tylko wejściem): parser,
tablica poleceń i same polecenia na atrapach — bez uruchamiania procesów, usługi i sieci.

## Kto korzysta
`cd app && /usr/bin/python3 -m unittest discover -s testy -t .` (także `testy/rownolegle.py`, w którym każda klasa testów jest osobną grupą) oraz
`/usr/bin/python3 -m unittest testy.jednostkowe.polecenia.test_main`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | pakiet testów warstwy 7 (polecenia) | administrator | tak |
| `README.md` | ten opis | administrator | tak |
| `test_main.py` | parser i tablica `POLECENIA` (kolejność, 15 modułów z `NAZWA`, `WYMAGA_USTAWIEN`, `zarejestruj`, `wykonaj`), docstring z listą poleceń, `--help` każdego podpolecenia, `python3 -m danaco_diagnostic` bez argumentów (kod 2, tekst), cienki `__main__`, `stan`, `strona` (zapis atomowy `--do`), `sprawdz`, `koszty`, `dostep-komputera`, `pliki` i łańcuch `domeny/pliki/lancuch.py`, `main` z błędem ustawień (kod 78, A01-21) | administrator | tak |

Przenoszone w fali 3 (W21): `testy/test_sprawdzenie.py` (samokontrola instalacji).

## Sprzątanie
Nic nie przyrasta: katalogi tymczasowe testów sprząta `PrzypadekZKatalogiem`.
