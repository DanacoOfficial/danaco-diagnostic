# app/danaco_diagnostic/domeny/konfiguracja_code_cli/zasoby

## Cel
Zasoby konfiguracji spoza katalogu jednego miejsca (warstwa 4, domena `konfiguracja_code_cli`): instrukcje i bloki wspólne, narzędzia Danaco (MCP) i programy, polityka serwera,
podagenci w tle, zmienne Danaco, a także wspólny potok zapisu (podgląd z kopią próbną, zatwierdzenie w git, publikacja, cofnięcie) i historia tych zmian. Rodzaj zasobu
obsługiwany przez moduł innej domeny (dostępy) rejestruje się w `rejestr_rodzajow.py`.

## Kto korzysta
- `serwis.py` (odczyty edytorów, historia i podgląd zasobów), `akcje.py` (zapis zasobu, cofnięcie, wdrożenie polityki, zastosowanie zmiennych), `synchronizacja.py`.
- `miejsca/nowe_miejsce.py` (zakres i serwery miejsc z `zakres.py`).
- Moduły narzędzi: `dostepy_akcje.py` (potok zapisu), `config_hooks.py`, `config_limits.py`, `config_accounts.py`, `config_hooki_zainstalowane.py` (typ `Zmiana`, dozwolone ścieżki).
- Składanie usługi (`usluga/kompozycja.py`, fala 2) rejestruje rodzaj `dostepy` w `rejestr_rodzajow.py`; do tego czasu potok zapasowo ładuje `dostepy_akcje` w chwili użycia.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `__init__.py` | oznacza podpakiet (tylko opis) | administrator | tak |
| `potok.py` | warstwa 4: potok zapisu zasobów, historia zakresów, cofnięcie, publikacja (dawny `config_zasoby`) | administrator | tak |
| `zakres.py` | warstwa 4: typ `Zmiana`, dozwolone ścieżki zapisu, odczyt plików repozytorium, rozbiór identyfikatora miejsca | administrator | tak |
| `rejestr_rodzajow.py` | warstwa 4: rejestr rodzajów zasobów budowanych przez moduły innych domen (`zarejestruj`, `modul_rodzaju`) | administrator | tak |
| `proba.py` | warstwa 4: kopia próbna repozytorium i równoległe składanie dotkniętych miejsc | administrator | tak |
| `instrukcje.py` | warstwa 4: edytor instrukcji miejsca i bloków wspólnych | administrator | tak |
| `mcp.py` | warstwa 4: edytor przydziału serwerów narzędzi (MCP) i programów, odczyt katalogu programów | administrator | tak |
| `polityka.py` | warstwa 4: edytor polityki zarządzanej serwera z blokadami i próbą wdrożenia | administrator | tak |
| `podagenci.py` | warstwa 4: edytor konfiguracji podagentów w tle | administrator | tak |
| `zmienne_danaco.py` | warstwa 4: edytor zmiennych Danaco Code CLI i zasad wydań, zastosowanie na obu serwerach | administrator | tak |

## Sprzątanie
Nic nie przyrasta; kopie próbne (`data/danaco-config/tmp/`) znikają po każdej próbie, propozycje zmian po upływie czasu ważności.
