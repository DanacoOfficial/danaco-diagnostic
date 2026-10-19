# `testy/pomoce/` — pomoce wspólne dla testów

## Cel
Podstawa przypadków z katalogiem tymczasowym i ustawieniami próbnymi, łatki środowiska włączane przy imporcie pakietu `testy` oraz atrapa kont
Danaco, których nie ma na maszynie testów (właściciel `danaco-official`, asystent panelu `danaco-diagnostic-agent`, agent `danaco-agent`).
Dzięki atrapie testy nie zależą od kont w `/etc/passwd`: `PrzypadekZKatalogiem` podstawia `pwd.getpwnam` i `grp.getgrnam` dla tych trzech
nazw (UID i GID bieżącego procesu, katalogi domowe w osobnym katalogu tymczasowym `self.domy_kont`).

## Kto korzysta
Każdy moduł `test_*.py` (`from .pomoce.podstawa import …`; dawny import `from .podstawa import …` działa przez alias `testy/podstawa.py` do fali 3),
`testy/__init__.py` (`srodowisko.przygotuj()`) oraz usługa próbna `e2e/usluga_probna.py`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet pomocy | administrator | tak |
| `podstawa.py` | ustawienia próbne (`ustawienia_probne`, konto asystenta próbnego), fałszywe drzewo `/proc`, fałszywy zegar, moduł hasła z katalogu testu, `PrzypadekZKatalogiem` (katalog tymczasowy bez ACL, atrapa kont) | administrator | tak |
| `srodowisko.py` | łatki środowiska całego pakietu testów: wyciszony dziennik systemowy, usługa jako root w drogach SSH (`przygotuj()`) | administrator | tak |
| `konta_systemowe.py` | atrapa brakujących kont: `KONTA_PROBNE`, `udawaj_brakujace_konta()` i `udawaj_brakujace_konto()` podstawiają `pwd.getpwnam` i `grp.getgrnam` | administrator | tak |
| `test_konta_systemowe.py` | test atrapy kont: wpisy z UID procesu, domy poza katalogiem testu, konta istniejące nie zasłaniane | administrator | tak |
| `konfiguracja_code_cli.py` | pomoce testów Danaco Config: konta próbne (`KONTO_WLASCICIELA`, `KONTO_ASYSTENTA`, `KONTO_AGENTA`), próbne repozytorium konfiguracji z git, magazyn Code CLI i mock polecenia `danaco-code-cli`, wykonawca poleceń bez `systemd-run` (dawny `testy/pomoce_config.py`, alias do fali 3) | administrator | tak |
| `dane_config.py` | dane próbne widoków Danaco Config i repozytorium konfiguracji liczone prawdziwym kodem zaplecza (raport miejsc, uruchomienia, historia, odczyty edytorów zasobów) i zapisywane do `danaco-config.json` dla serwera próbnego przeglądarki (dawny `testy/dane_config.py`, alias do fali 3) | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; pomoce zapisują tylko w katalogach tymczasowych testów, usuwanych po teście.
