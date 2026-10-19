# app/danaco_diagnostic/domeny/konfiguracja_code_cli

## Cel
Zaplecze zakładki Danaco Config (warstwa 4, domena `konfiguracja_code_cli`): miejsca Code CLI w repozytorium `danaco-config` (rejestr, katalog opcji, zmiany pól,
zapis z historią i cofaniem), zasoby spoza jednego miejsca (instrukcje, narzędzia Danaco (MCP), polityka serwera, podagenci, zmienne Danaco), operacje git przy zapisie,
synchronizacja repozytorium z GitHubem i innym serwerem Danaco oraz akcje okna potwierdzenia. Ścieżki `/api/danaco-config/*`, nazwy akcji (`zapisz-konfiguracje-miejsca`,
`cofnij-zmiane-konfiguracji`, `synchronizuj-konfiguracje`…) i katalog danych `data/danaco-config/` nie zmieniły się przy przeniesieniu.

## Kto korzysta
- `usluga/kompozycja.py` tworzy `serwis.SerwisKonfiguracji` (dawna nazwa klasy `DanacoConfigUslugi` jest aliasem do fali 3) i podaje go trasom API; tam też rejestruje
  rodzaj zasobu `dostepy` (`zasoby/rejestr_rodzajow.py`) i wstrzykuje `Kontekst.sekcja_konfiguracji_code_cli`.
- `akcje_zarzadzania.py` rejestruje akcje z `akcje.py` i `synchronizacja.py`; `odczyty_zarzadzania.py` odczyty `config-*` z `potok.py`, `zasoby/mcp.py` i `synchronizacja.py`.
- Moduły narzędzi: `dostepy_akcje.py` i `dostepy_skutki.py` (potok zapisu, rozbiór plików miejsc), `config_hooks.py`, `config_limits.py`, `config_accounts.py`
  (zakres zmian), `config_raport.py`, `config_wersje.py`, `config_zgodnosc.py`, `config_rozpoznanie.py` (rejestr miejsc, etapy wersji).
- Dawne ścieżki modułów (`config_zapis.py`, `config_zasoby.py`, `synchronizacja.py`, `etapy_code_cli.py` i pozostałe `config_*` z tej domeny) to aliasy tożsamościowe
  do czasu przepisania importów w fali 3; `serwis.KODY_BLEDOW` wylicza kody błędów domeny.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis całej domeny | administrator | tak |
| `__init__.py` | oznacza pakiet domeny (tylko opis; `KODY_BLEDOW` leżą w `serwis.py` i `hooki/__init__.py`) | administrator | tak |
| `serwis.py` | warstwa 4: punkty wejścia tras API (`SerwisKonfiguracji`), wątki przechwytywania i skanowania kodu, `KODY_BLEDOW` domeny | administrator | tak |
| `akcje.py` | warstwa 4: akcje okna potwierdzenia (zapis, cofnięcie, publikacja, wdrożenie, zmienne Danaco) | administrator | tak |
| `git_zapis.py` | warstwa 4: polecenia git panelu, blokada zapisu, kontrola stanu repozytorium, układy katalogów i stałe plików miejsca | administrator | tak |
| `historia_git.py` | warstwa 4: wspólny rekord historii z gita dla historii miejsc i historii zakresów | administrator | tak |
| `etapy.py` | warstwa 4: etapy wersji Code CLI (staging, produkcja) i nazwy pliku stanu automatu aktualizacji | administrator | tak |
| `synchronizacja.py` | warstwa 4: synchronizacja repozytorium serwer ↔ GitHub ↔ inny serwer Danaco i złożenie miejsc jednym przyciskiem | administrator | tak |
| `miejsca/` | warstwa 4: miejsca Code CLI (rejestr, katalog opcji, wartości, zmiany, nakładka, zapis, historia, nowe miejsce), własny `README.md` | administrator | tak |
| `zasoby/` | warstwa 4: zasoby spoza jednego miejsca (potok zapisu, zakres, kopia próbna, edytory), własny `README.md` | administrator | tak |
| `uruchomienia/` | warstwa 4: przechwytywanie i rozpoznanie uruchomień Code CLI, zgodność, raport, wersje — tworzy pakiet W08; do scalenia moduły leżą w korzeniu pakietu jako `config_przechwytywanie.py`, `config_rozpoznanie.py`, `config_uruchomienia.py`, `config_zgodnosc.py`, `config_kod.py`, `config_raport.py`, `config_wersje.py` | administrator | tak |
| `hooki/` | warstwa 4: edytor reguł hooków, program reguł i hooki zainstalowane — tworzy pakiet W08; do scalenia moduły leżą w korzeniu pakietu jako `config_hooks.py`, `config_hooks_akcje.py`, `hook_engine.py`, `config_hooki_zainstalowane.py` | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Aliasy zgodności w korzeniu pakietu usuwa fala 3 razem z przepisaniem importów; katalog danych `data/danaco-config/` (propozycje zmian, dziennik
uruchomień, tymczasowe nakładki i kopie próbne) sprząta kod domeny po czasie ważności propozycji i po każdej próbie.
