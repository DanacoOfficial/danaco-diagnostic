# app/testy/jednostkowe/domeny/konfiguracja_code_cli

## Cel
Miejsce na testy jednostkowe domeny Danaco Config (`danaco_diagnostic/domeny/konfiguracja_code_cli/`). W fali 1 katalog zawiera tylko ten wykaz: moduły `test_*.py` nie są
jeszcze tu przeniesione (przenosi je jedna mechaniczna relokacja w fali 3, bo testy importują się nawzajem), a pomoce testów leżą w `testy/pomoce/`
(`konfiguracja_code_cli.py`, `dane_config.py`; dawne ścieżki `testy/pomoce_config.py` i `testy/dane_config.py` są aliasami).

## Kto korzysta
Sekcja „Testy do przeniesienia w fali 3” służy osobie przenoszącej testy oraz każdemu, kto szuka testu modułu domeny. Testy uruchamia się jak dotąd:
`cd app && /usr/bin/python3 -m unittest testy.test_config_zapis -q` (nazwa modułu z tej sekcji).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis i lista testów do przeniesienia w fali 3 | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | administrator | tak |

## Testy do przeniesienia w fali 3
Te testy leżą dziś płasko w `app/testy/` (nazwa modułu uruchamia je jak dotąd); relokacja w fali 3 (W21) przeniesie je tutaj.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `test_config_rejestr.py`, `test_config_katalog_zmiany.py`, `test_config_code_cli_katalog.py`, `test_config_nakladka.py` | miejsca: rejestr, katalog opcji, wartości i zmiany, nakładka (pakiet W07) | administrator | tak |
| `test_config_zapis.py`, `test_config_code_cli_zapis.py`, `test_config_code_cli_cofniecie.py`, `test_config_git_projekty.py`, `test_config_uklad_kont.py` | miejsca: zapis, cofnięcie, historia, układ projektów i kont (pakiet W07) | administrator | tak |
| `test_config_zasoby.py`, `test_config_zmienne_danaco.py`, `test_synchronizacja.py`, `test_etapy_code_cli.py`, `test_config_api.py`, `test_dane_config.py` | zasoby, zmienne Danaco, synchronizacja, etapy wersji, trasy API i dane próbne (pakiet W07) | administrator | tak |
| `test_config_wersje.py`, `test_config_raport.py`, `test_config_zgodnosc.py`, `test_config_code_cli_zgodnosc.py`, `test_config_hooks.py`, `test_config_hooki_zainstalowane.py` | uruchomienia i hooki (pakiet W08, przenoszone w fali 3) | administrator | tak |
| `test_danaco_config_przegladarka.py`, `test_config_code_cli_przegladarka.py` | testy przeglądarkowe zakładki (przenoszone razem z resztą w fali 3) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
