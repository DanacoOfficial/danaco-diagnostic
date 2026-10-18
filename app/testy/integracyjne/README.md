# `testy/integracyjne/` — testy integracyjne

## Cel
Miejsce na testy, które łączą kilka elementów albo potrzebują czegoś z zewnątrz: dwie usługi na localhost i przepływ poleceń podpisanych między
nimi, prawdziwy git i terminal (PTY), przestrzenie nazw (`unshare`), instalator w trybie próbnym, narzędzie wydań, programy zewnętrzne. Test,
któremu brakuje roota, programu albo konta w środowisku, pomija się z czytelnym powodem (`skipTest`), a nie kończy błędem środowiska.

## Kto korzysta
Pełny zestaw testów i orkiestrator po scaleniu każdej fali. Dziś te testy leżą jeszcze w płaskich plikach `testy/test_instalator_uklad.py`,
`test_instalator_serwer_naprawczy.py`, `test_wydanie_*.py`, `test_rownolegle.py`, `test_usluga.py` i innych; mechaniczna relokacja jest
zadaniem fali 3.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza katalog jako pakiet testów | administrator | tak |

## Sprzątanie
Nic nie jest czyszczone automatycznie; testy zakładają katalogi tymczasowe i sprzątają je po sobie. Nowy test integracyjny dopisz do tabeli wyżej.
