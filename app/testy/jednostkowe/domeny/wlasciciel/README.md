# app/testy/jednostkowe/domeny/wlasciciel

## Cel
Miejsce na testy jednostkowe domeny właściciela (`app/danaco_diagnostic/domeny/wlasciciel/`): hasło, sesje, klucze dostępu, logowanie dwuetapowe, profil, powiadomienia push, adresy logowań. W fali 1 iteracji naprawczej testy tej domeny pozostają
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
