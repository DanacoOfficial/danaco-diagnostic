# app/testy/jednostkowe/domeny/zarzadzanie

## Cel
Docelowe miejsce testów jednostkowych domeny zarządzania serwerem (`app/danaco_diagnostic/domeny/zarzadzanie/`). W fali 1 katalog ma tylko
szkielet: pliki `test_*.py` zostają płasko w `app/testy/` (90 importów między modułami testów, P1 §1.3), a jedna mechaniczna relokacja idzie
w fali 3 (W21) po przeniesieniu wspólnych podstaw do `app/testy/pomoce/`. Sekcja „Testy do przeniesienia w fali 3” mówi, które testy tu trafią.

## Kto korzysta
- `cd app && /usr/bin/python3 -m unittest discover -s testy -t .` i `python3 -m testy.rownolegle jednostkowe` (wykrywanie rekurencyjne po pakietach).
- Wykonawca fali 3 (W21) przenoszący testy z `app/testy/` według tego wykazu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | pakiet testów domeny (docstring) | administrator | tak |

## Testy do przeniesienia w fali 3
Każdy wiersz to test, który relokacja w fali 3 (W21) przeniesie do tego katalogu z `app/testy/`.

| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `test_konta_serwera.py`, `test_konta_bezpieczenstwo.py` | konta serwera i ich zabezpieczenia (dziś `app/testy/`) | administrator | tak |
| `test_zapora.py`, `test_zapora_blokada.py`, `test_fail2ban.py`, `test_porty_dockera.py` | zapora, blokady, Fail2ban, porty Dockera (dziś `app/testy/`) | administrator | tak |
| `test_kontenery_akcje.py` | akcje na kontenerach (dziś `app/testy/`) | administrator | tak |
| `test_witryny_caddy.py` | witryny i certyfikaty Caddy (dziś `app/testy/`) | administrator | tak |
| `test_dziennik_systemowy.py` | przeglądarka dziennika (dziś `app/testy/`) | administrator | tak |
| `test_dyski_szczegoly.py`, `test_usuniecie_katalogu.py` | montowania, pomiar i usuwanie katalogów (dziś `app/testy/`) | administrator | tak |
| `test_procesy_lista.py`, `test_procesy_zywe.py` | lista procesów i odczyt `procesy-zywe` (dziś `app/testy/`) | administrator | tak |
| `test_zarzadzanie_uslugami.py`, `test_akcje_zadan.py` | akcje na usługach i zadaniach (dziś `app/testy/`; nazwy do zmiany na `test_uslugi_akcje.py`, `test_zadania_akcje.py` w fali 3) | administrator | tak |
| `test_dostep.py`, `test_dostep_klucz.py` | dostęp: wzorzec, klucze, sshd, tunel (dziś `app/testy/`) | administrator | tak |
| `test_zakonczenie_grup.py`, `test_wyniki_maszyn.py`, `test_serwer_maszyny.py` | pozostałości po sesjach i wyniki maszyn (dziś `app/testy/`) | administrator | tak |
| `test_danaco_code_cli_sessions.py` | sesje Code CLI (dziś `app/testy/`; nazwa do zmiany na `test_sesje_code_cli.py` w fali 3) | administrator | tak |
| `test_tokeny_github.py` | klucze dostępu i klucze SSH GitHuba (dziś `app/testy/`) | administrator | tak |

Testy przeglądarkowe domeny (`test_*_przegladarka.py` i `przegladarka/*.cjs`) zostają w `app/testy/` do decyzji W18 (fala 2).

## Sprzątanie
Katalog nie tworzy plików poza `__pycache__/` (usuwa je `git clean -fdX` albo narzędzie testów). Po relokacji w fali 3 sekcja „Testy do przeniesienia” znika, a wykaz obejmuje
pełną listę plików w katalogu.
