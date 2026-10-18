# `testy/jednostkowe/wspolne/` — testy warstwy 2 (`danaco_diagnostic/wspolne/`)

## Cel
Testy modułów dostępu do systemu i wiedzy o Danaco bez znajomości domen. Moduły tej warstwy, które miały testy przed podziałem na podpakiety
(`jednostki_systemd`, `caddy_*`, `dns_publiczny`, `harmonogram`, `opisy_uslug`, `kontrola_skladni`, `wireguard`, `git_repozytorium`), zostają
w płaskich plikach `testy/test_*.py` do relokacji w fali 3; tutaj są testy modułów, które wcześniej nie miały żadnych.

## Kto korzysta
Pełny zestaw testów oraz wykonawcy zmieniający `wspolne/`; uruchomienie warstwy: `cd app && /usr/bin/python3 -m unittest testy.jednostkowe.wspolne -q`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet; `load_tests` uruchamia wszystkie testy katalogu | administrator | tak |
| `test_poza_sandbox.py` | `wspolne/poza_sandbox.py`: polecenie przez `systemd-run` bez powłoki dla wykonawcy systemowego, opakowanie dla wykonawców podstawionych, ostatni wiersz wyjścia | administrator | tak |
| `test_tokeny_kont.py` | `wspolne/tokeny_kont.py`: kolejność naturalna nazw kont, pomijanie plików pustych i ukrytych, brak katalogu | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; testy działają w katalogach tymczasowych.
