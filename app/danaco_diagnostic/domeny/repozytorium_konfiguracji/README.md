# app/danaco_diagnostic/domeny/repozytorium_konfiguracji

## Cel
Domena repozytorium konfiguracji serwera (warstwa 4): pliki konfiguracji serwera w repozytorium git `/<serwer>/danaco-config` — podgląd,
historia i różnice, zapis i usunięcie z zatwierdzeniem jako właściciel, cofnięcie zmiany, ocena ryzyka (plik dowiązany na żywo, plik krytyczny,
wzorce sekretów) oraz wdrożenie i testy katalogów ich własnymi narzędziami (`deploy/`, `tests/`). Każdy serwer ma własne repozytorium;
operacje `konfig-*` wykonuje `danaco-diagnostic pliki konfig-<operacja> -` na tym serwerze, zlecane z serwera naprawczego jak reszta eksploratora.
To nie jest zakładka Danaco Config (konfiguracja miejsc Code CLI, `domeny/konfiguracja_code_cli/`).

## Kto korzysta
- `danaco_diagnostic/polecenia/pliki.py` — dokłada do łańcucha wykonawców podpolecenia `pliki` (`domeny/pliki/lancuch.py`) operacje repozytorium konfiguracji
  (`operacje.wykonawca`, `operacje.OPERACJE`).
- `danaco_diagnostic/serwer.py` — trasy `/api/konfiguracja/*` i limity czasu testów oraz wdrożenia (`wdrozenie.LIMIT_TESTOW_S`, `LIMIT_WDROZENIA_S`).
- `danaco_diagnostic/config_hooks.py`, `config_polityka.py` — `operacje.WZORZEC_SEKRETU` (przez alias).
- Komponenty `szablon/komponenty/repozytorium-konfiguracji/`, `konfiguracja-*/` i `wspolne/konfiguracja-*.js` czytają wyniki operacji.
- Dawne ścieżki `danaco_diagnostic/repozytorium_konfiguracji.py` i `wdrozenie_konfiguracji.py` to aliasy zgodności (etap 1 migracji), usuwane w fali 3.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `__init__.py` | docstring domeny, `KODY_BLEDOW`, `__all__` — bez importów modułów (warstwa 4) | program (repozytorium) | tak |
| `operacje.py` | operacje `konfig-*` (stan, pliki, plik, historia, zmiana, różnica, sprawdzenie, zapis, usunięcie, cofnięcie, wdrożenie, testy) i `wykonawca` łańcucha podpolecenia `pliki` (warstwa 4) | program (repozytorium) | tak |
| `wdrozenie.py` | uruchamianie narzędzi katalogów repozytorium (`NARZEDZIA`: wdrożenie z `--check`/`--deploy`, testy katalogu) z limitem czasu i rozmiaru wyjścia (warstwa 4) | program (repozytorium) | tak |
| `README.md` | ten opis | administrator | tak |

## Sprzątanie
Domena nie ma własnych plików danych. Repozytorium `/<serwer>/danaco-config` należy do właściciela; blokada `.git/danaco-diagnostic.blokada`
jest zakładana i zwalniana przy każdej zmianie (`git_repozytorium.blokada`). Nieudane cofnięcie zdejmuje nałożone zmiany i stan cofania
(`REVERT_HEAD`) od razu; pliki usunięte ze strony idą do kosza serwera.
