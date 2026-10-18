# app/danaco_diagnostic/domeny/konfiguracja_code_cli/miejsca

## Cel
Miejsca Code CLI w repozytorium `danaco-config` (warstwa 4, domena `konfiguracja_code_cli`): rejestr miejsc z plików obu układów katalogów (projekty i konta),
katalog opcji i opis pól, sprawdzanie i nakładanie zmian pól oraz pozycji Code CLI, nakładka ze złożeniem kandydata przed zapisem, zapis z historią i cofaniem
oraz zakładanie nowych miejsc z szablonu. Kolejność zależności modułów: `katalog` → `wartosci` → `zmiany` → `zapis` (katalog nie importuje zmian).

## Kto korzysta
- `serwis.py` (odczyty katalogu, miejsca, historii i podglądu zmiany), `akcje.py` (zapis, cofnięcie, publikacja, wdrożenie), `synchronizacja.py`.
- `zasoby/` (rejestr miejsc, nakładka, zapis): `potok.py`, `zakres.py`, `proba.py`, `polityka.py`, `instrukcje.py`, `mcp.py`.
- Moduły narzędzi przez aliasy `config_rejestr.py`, `config_zapis.py`, `config_zasoby.py` i pozostałe `config_*` (do fali 3).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza podpakiet (tylko opis) | administrator | tak |
| `rejestr.py` | warstwa 4: rejestr miejsc jako dane (pliki miejsc, konfiguracja złożona, wyjątki, stan wersji), jedyne źródło listy miejsc i serwerów | administrator | tak |
| `katalog.py` | warstwa 4: katalog opcji, opis pól miejsca i pozycji Code CLI z `opcje/`, odczyt wartości z plików miejsca | administrator | tak |
| `wartosci.py` | warstwa 4: sprawdzanie wartości wobec katalogu (pola pliku miejsca, pozycje Code CLI, hooki, wartości zakazane, wartość startowa) | administrator | tak |
| `zmiany.py` | warstwa 4: nałożenie zmian na pola i pliki miejsca, zapis w formacie repozytorium, pola pozycji Code CLI miejsca | administrator | tak |
| `nakladka.py` | warstwa 4: tymczasowa kopia repozytorium ze złożeniem kandydata przez `danaco-code-cli render` | administrator | tak |
| `zapis.py` | warstwa 4: odczyt miejsca do edycji, propozycja, zapis w git, złożenie z próbą, cofnięcie, publikacja | administrator | tak |
| `historia.py` | warstwa 4: historia zmian miejsc z gita (autor, cofnięcie, możliwość cofnięcia) | administrator | tak |
| `nowe_miejsce.py` | warstwa 4: zakładanie miejsca z szablonu | administrator | tak |

## Sprzątanie
Nic nie przyrasta; tymczasowe nakładki (`data/danaco-config/tmp/nakladka.*`) znikają po każdej próbie, a propozycje zmian po upływie czasu ważności.
