# app/testy/jednostkowe/domeny/repozytorium_konfiguracji

## Cel
Miejsce testów jednostkowych domeny repozytorium konfiguracji serwera (`danaco_diagnostic/domeny/repozytorium_konfiguracji/`): operacje `konfig-*`
na prawdziwym repozytorium git w katalogu testu, wdrożenie i testy katalogów. W fali 1 katalog jest szkieletem: testy leżą nadal płasko
w `app/testy/` (`test_repozytorium_konfiguracji.py`, `test_konfiguracja_api.py`, pomoc `pomoce/repozytorium_probne.py`); relokacja w fali 3.

## Kto korzysta
`unittest discover` przechodzi przez ten pakiet; dopóki jest pusty, nie dodaje testów.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | pakiet testów domeny (docstring) | program (repozytorium) | tak |
| `README.md` | ten opis | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; testy sprzątają własne repozytoria próbne.
