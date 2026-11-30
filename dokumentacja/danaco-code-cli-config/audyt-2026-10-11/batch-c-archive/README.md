<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# okno-c — zmiany przygotowane do okna restartów etapu C

## Cel
Zmiany konfiguracji, które nie mogą wejść na żywo przed oknem restartów (zmiana nazwy katalogu MCP, drop-iny Console, publikacja panelu, rotacja sekretów,
hooki I-12). Pliki leżą poza `deploy/manifest.tsv`, więc `danaco-config-wdroz` ich nie widzi i nie wdraża. Pełna instrukcja wykonania (kolejność, polecenia, powrót):
`dokumentacja/danaco-code-cli-config/audyt-2026-10-11/raporty-agentow/W2-A2.md`, sekcja „Okno C — instrukcja wykonania” (repozytorium danaco-diagnostic).

## Kto korzysta
Weryfikator V1 w oknie restartów etapu C; przygotował W2 (11.10.2026). Po oknie C katalog jest do przeniesienia do kosza.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | W2 | nie |
| `k15-nazwa-mcp.patch` | zmiana nazwy `danaco-mcp-config` → `danaco-mcp-programs-config` w 7 plikach repozytorium (3 drop-iny Console, `danaco-config-zgodnosc`, 2× `danaco-konto`, komentarz w `danaco-zarzadzane-wdroz`); ścieżki względem korzenia `danaco-config`, `-p1` | W2 | nie |
| `k14-przydzial-console.patch` | `DANACO_PROGRAMS_ASSIGNMENT` w 3 drop-inach Console → złożony `przydzial.json` miejsca `console/kanal-glowny`; stosować po `k15` i po złożeniu miejsca przez W1. **WSTRZYMANA (K-14, usterka U-07 z weryfikacji):** przydział 30 programów nie został przeniesiony do `console/kanal-glowny` (walidator odrzuca `narzedzia.programy` bez narzędzi `mcp__danaco-programs__*`), więc plik `przydzial.json` nie powstanie; zastosowanie łatki bez niego pozbawiłoby Console przydziału (plik nieczytelny = pusty katalog programów). Console zostaje przy `danaco-console/programy-konsoli.json` | W2 | nie |
| `k16-publikacja-panelu.patch` | `danaco_config.publikacja` w `diagnostic/{server,nexus}/ustawienia.json`; stosować po commicie i po wydaniu panelu | W2 | nie |
| `k05-hooki-manifest.patch` | wiersze `deploy/manifest.tsv` dla hooków `danaco-zgoda-hook` i `danaco-katalog-hook`; już zastosowane i wdrożone (etap B1); łatka nieużywana, do kosza z resztą katalogu | W2 | nie |
| `k03-lex-engine-profile.conf` | drop-in przełączający `danaco-lex-silnik` na nakładkę usług (fala 1, K-03); po dostarczeniu nakładki przez W5 i porównaniu `polecenie.json` | W2 | nie |
| `k10-ustaw-sekret.sh` | podmiana wartości jednej zmiennej w jednym pliku `EnvironmentFile` (wartość z pliku 0600, nic na ekranie) | W2 | nie |

## Sprzątanie
Po zakończeniu okna C cały katalog trafia do kosza (`rm` nakładki kosza), a wpis znika z wykazu.
