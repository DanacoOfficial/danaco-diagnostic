# app/testy/jednostkowe/domeny/poczta

## Cel
Miejsce testów jednostkowych domeny poczty (`danaco_diagnostic/domeny/poczta/`): klient Stalwart, operacje zarządzania pocztą, przekazywanie
w Cloudflare. W fali 1 katalog jest szkieletem: testy leżą nadal płasko w `app/testy/` (`test_zarzadzanie_poczta.py`, `test_cloudflare_poczta.py`,
`test_serwer_poczta.py`), bo 90 importów między modułami testów nie pozwala przenosić ich pakiet po pakiecie; relokacja jest jednym krokiem fali 3.

## Kto korzysta
`unittest discover` (`cd app && /usr/bin/python3 -m unittest discover -s testy -t .`) przechodzi przez ten pakiet; dopóki jest pusty, nie dodaje testów.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | pakiet testów domeny (docstring) | program (repozytorium) | tak |
| `README.md` | ten opis | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; testy sprzątają własne katalogi tymczasowe.
