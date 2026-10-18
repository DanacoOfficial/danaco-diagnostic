# app/testy/pomoce

## Cel
Pomoce wspólne dla testów: podstawa przypadków z katalogiem tymczasowym i ustawieniami próbnymi, łatki środowiska włączane
przy imporcie pakietu `testy` oraz atrapa konta systemowego, którego nie ma na maszynie testów (konto `admin` w kontenerach).

## Kto korzysta
Każdy moduł `test_*.py` (`from .pomoce.podstawa import …`; dawny import `from .podstawa import …` działa przez alias
`testy/podstawa.py` do fali 3), `testy/__init__.py` (`srodowisko.przygotuj()`), usługa próbna `e2e/usluga_probna.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet | administrator | tak |
| `podstawa.py` | ustawienia próbne, fałszywe drzewo `/proc`, fałszywy zegar, moduł hasła z katalogu testu, `PrzypadekZKatalogiem` (katalog tymczasowy bez ACL, atrapa konta próbnego) | administrator | tak |
| `srodowisko.py` | łatki środowiska całego pakietu testów: wyciszony dziennik systemowy, usługa jako root w drogach SSH (`przygotuj()`) | administrator | tak |
| `konta_systemowe.py` | atrapa brakującego konta systemowego: `KONTO_PROBNE`, `udawaj_brakujace_konto()` podstawia `pwd.getpwnam`, `pwd.getpwuid` i `grp.getgrnam` | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; pomoce nie zapisują plików poza katalogami tymczasowymi testów.
