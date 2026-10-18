# app/testy/jednostkowe/domeny/pliki

## Cel
Miejsce na testy jednostkowe domeny plików (`app/danaco_diagnostic/domeny/pliki/`): eksplorator, kosz, kopiowanie, pakowanie, właściwości, uprawnienia, punkty kopii, katalog terminala, historia ścieżki. W fali 1 iteracji naprawczej testy tej domeny pozostają
w `app/testy/test_*.py` (moduły testowe nie są aliasowane, bo `unittest discover` powieliłby testy); katalog powstał, żeby układ testów odbijał
pakiet, a przeniesienie plików `test_*.py` nastąpi w fali 3.

## Kto korzysta
`cd app && /usr/bin/python3 -m unittest discover -s testy -t .` oraz `testy.rownolegle` (katalog jest pakietem, więc discover do niego wchodzi).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | docstring pakietu testów domeny | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
