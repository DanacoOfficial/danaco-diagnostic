# `testy/jednostkowe/ustawienia/` — testy warstwy 1 (`danaco_diagnostic/ustawienia/`)

## Cel
Testy scalania żywych ustawień z plikiem startowym przy instalacji (`ustawienia/scalanie.py`, dawny program w heredocu instalatora).
Testy pól, walidacji, plików startowych serwerów, reeksportu dawnych nazw i podziału pakietu `ustawienia` są w płaskich
`testy/test_ustawienia.py` i `testy/test_config_ustawienia.py` (do relokacji w fali 3); kontrakt pól — w `testy/kontraktowe/`.

## Kto korzysta
Pełny zestaw testów oraz wykonawcy zmieniający `ustawienia/` albo skrypt instalatora; uruchomienie warstwy:
`cd app && /usr/bin/python3 -m unittest testy.jednostkowe.ustawienia -q`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet; `load_tests` uruchamia wszystkie testy katalogu | administrator | tak |
| `test_ustawienia_scalanie.py` | `scal()` i `main()`: dopisywanie nowych pól (także w `asystent` i `asystent.mowa`), usuwanie wycofanych, przepinanie ścieżek sekretów, serwer naprawczy tylko w nowych ustawieniach, wykrywanie interfejsu publicznego, prawa pliku | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; testy działają na plikach w katalogach tymczasowych.
