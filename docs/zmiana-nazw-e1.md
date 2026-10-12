# Zmiana nazw, etap E1 (danaco-diagnostic): plik postępu

Gałąź `nazwy-code-cli-config` (od `main` `bbc040f`). Plan: `/danaco-server/danaco-projects/danaco-diagnostic/docs/plan-zmiany-nazw.md`. Następca zaczyna od tego pliku.

## Kroki (commity)

| Krok | Zakres | Stan |
|---|---|---|
| 1 | Zatwierdzenie 100 zmian koordynatora: `konfiguracja-silnika-cli/` -> `danaco-code-cli-config/`, indeks i zmienne konfiguracji, generator katalogu | wykonany |
| 2 | Archiwum paczki C i plik konfiguracji profilu LEX (metafory w nazwach) | wykonany |

## Mapa nazw (stara -> nowa)

| Stara | Nowa | Funkcja |
|---|---|---|
| `dokumentacja/konfiguracja-silnika-cli/` | `dokumentacja/danaco-code-cli-config/` | dokumentacja konfiguracji Code CLI |
| `diagnostic-config/wykaz-konfiguracji-silnika-cli.json` | `diagnostic-config/code-cli-config-index.json` | indeks konfiguracji Code CLI |
| `diagnostic-config/zmienne-silnika-cli.json` | `diagnostic-config/code-cli-config-variables.json` | zmienne konfiguracji Code CLI |
| `zrodla/buduj-katalog-silnika.py` | `zrodla/buduj-katalog-code-cli.py` | generator katalogu Code CLI |
| `audyt-2026-10-11/okno-c-archiwum/` | `audyt-2026-10-11/batch-c-archive/` | archiwum zmian jednej paczki audytu (plan E1) |
| `batch-c-archive/k03-lex-silnik-miejsce.conf` | `batch-c-archive/k03-lex-engine-profile.conf` | drop-in profilu silnika wyszukiwania LEX |

## Wyjątki (zostają z uzasadnieniem)

| Co | Dlaczego |
|---|---|
| nazwy jednostek, kont i katalogów innych projektów (`danaco-lex-silnik`, `ekancelaria-silnik`, `ekancelaria-most*`, `danaco-nexus-*-przedsionek`, `danaco-wtyczki-synchronizacja`, `danaco-straz-pakietow`, `danaco-straznik-interfejsu`, `claude-przedsionek`) | rzeczywiste nazwy działające na serwerach; przemianowują je późniejsze etapy planu (E2 do E12); po ich wdrożeniu opisy w tym programie wymagają ponownej poprawki |
| nazwa gałęzi `funkcja-silnik-panel` w dokumentach historycznych | nazwa gałęzi git, która istniała |
