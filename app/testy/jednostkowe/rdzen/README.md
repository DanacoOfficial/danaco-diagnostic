# `testy/jednostkowe/rdzen/` — testy warstwy 0 (`danaco_diagnostic/rdzen/`)

## Cel
Testy podstawowych modułów rdzenia: dziennik akcji (tłumienie powtórzeń błędu źródła, odczyt od końca pliku blokami, prawa plików, sprzątanie
starych plików), kontekst próbki i wykonawcy poleceń, czas, teksty po polsku, wyjątki, wersja programu, adresy IP oraz opis akcji. Zapis
atomowy, maskowanie sekretów, uprawnienia i pamięć procesu mają testy w płaskich plikach `testy/test_pliki.py`, `test_oczyszczanie.py`,
`test_uprawnienia_uslugi.py` i `test_pamiec_procesu.py` (do relokacji w fali 3).

## Kto korzysta
Pełny zestaw testów oraz wykonawcy zmieniający `rdzen/`; uruchomienie warstwy: `cd app && /usr/bin/python3 -m unittest testy.jednostkowe.rdzen -q`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet; `load_tests` uruchamia wszystkie testy katalogu | administrator | tak |
| `test_dziennik.py` | `rdzen/dziennik.py`: tłumienie powtórzeń błędu źródła (10 minut), odczyt `ostatnie_akcje` bez wczytywania całych plików, prawa 0640, sprzątanie plików starszych niż 400 dni | administrator | tak |
| `test_kontekst.py` | `rdzen/kontekst.py`, `czas.py`, `teksty.py`, `polecenia.py`, `bledy.py`, `wersja.py`, `adresy_ip.py`: `Kontekst` i wykonawcy poleceń, `bezpiecznie`, czas lokalny, polskie liczebniki i rozmiary, hierarchia wyjątków, wersja z pliku, normalizacja adresów | administrator | tak |
| `test_opis_akcji.py` | `rdzen/opis_akcji.py`: kształt rekordu i wartości domyślne | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; testy zapisują tylko w katalogach tymczasowych. Nowy moduł rdzenia dostaje tu test o nazwie `test_<moduł>.py`
albo klasę w `test_kontekst.py`, jeśli jest częścią podziału kontekstu.
