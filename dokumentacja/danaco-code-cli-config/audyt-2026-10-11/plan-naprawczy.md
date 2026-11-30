<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plan naprawczy (scalony po A1) — konfiguracja Code CLI

Stan: 11.10.2026 ok. 17:10 UTC, koordynator/V1 sesja 16aa8826. Wejście: raporty `raporty-agentow/W1…W7-A1.md` (A-W1-01…46,
A-W2-01…21, A-W3-01…16, A-W4-01…22, A-W5-01…36, A-W6-01…33, A-W7-01…53). Zasada: każda pozycja zgodna z rejestrem decyzji;
pozycje sprzeczne odrzucone (sekcja 3); sprawy niejasne rozstrzygnięte zgodnie z rejestrem (sekcja 1) i odnotowane w raporcie.

## 1. Rozstrzygnięcia koordynatora (wiążące dla A2)

| ID | Sprawa (źródło) | Rozstrzygnięcie | Decyzje |
|---|---|---|---|
| K-01 | Komunikaty „silnik” w `claude-nakladka` (A-W5-11, O-1, O-5) | Zmienić teksty (i uwagę o AppArmor) w źródle; instalacja `zainstaluj-nakladke` tylko w oknie etapu C (V1), po jednej, z natychmiastowym startem sesji terminalowej admin i agent | D-03 (jawna decyzja ma pierwszeństwo przed regułą agentów R-01) |
| K-02 | Łata 28 bajtów i warunek w kodzie pobierania (A-W5-15/16, O-2) | Bez zmian; ryzyko w raporcie końcowym | D-76, D-134, I-05 |
| K-03 | Nakładka usług `claude-z-miejsca` (A-W5-28…30, A-W6-01/02/13…25, O-3) | W5 tworzy nowy plik (bez zmiany `claude-nakladka`). Przełączenie usługi na złożone miejsce tylko gdy wywołanie po przełączeniu jest równoważne dzisiejszemu (porównanie `polecenie.json` z dzisiejszymi flagami aplikacji) — wykonanie w oknie C. `lex/asystent`: bez przełączenia (D-140 otwarte: przełączenie zawęża narzędzia publicznego asystenta). E-kancelaria i Nexus: zmiany kodu na gałęziach (W6), bez wydań. Konflikt instrukcji miejsca i aplikacji: wygrywa aplikacja (dzisiejsza reguła) | D-12, D-14, D-19, D-110, D-140, I-08, I-18 |
| K-04 | Wyjątek `permissions.defaultMode` w dwóch plikach (O-4) | **COFNIĘTE w B2 (V1):** usunięcie trybu z `ustawienia.json` zmieniłoby po złożeniu flagę usług z `dontAsk` na `bypassPermissions` (W7-B2) — zmiana zachowania bez decyzji właściciela. Przywrócony stan sprzed A2: tryb w obu plikach, wyjątek w walidatorze (W1 dane, W5 walidator) | D-29 ustępuje zasadzie „bez zmian zachowania bez decyzji” (D-71, D-44) |
| K-05 | Hooki I-12 (A-W5-05…07, O-6) | `PermissionRequest` → automatyczna zgoda tylko w `wlasciciel/*`; `CwdChanged` minimalny (zapis i kontrola katalogu sesji, bez blokad); `PostToolUseFailure` → tryb właściwy dla tego zdarzenia (naprawa podłączenia). Pozycje ustawialne z panelu (W1: katalog i `hooki.json`) | D-56, D-60, D-44 |
| K-06 | Usunięte `tests/README.md`, 29 plików testów, `skills/shared/scripts` (O-7, A-W7-05, A-W2-02) | Nie przywracać, wchodzą do commitu (I-17). Skutek: skrypty skilli `weryfikatory-dyscypliny` i `standardy-nazewnictwa` w miejscach właściciela odwołują się do usuniętych plików — **wstrzymane** (każda naprawa = przywrócenie usuniętych plików, sprzeczne z D-80); zgłoszenie w raporcie końcowym | D-80, pkt 5 polecenia |
| K-07 | Ostrzejsza odmowa straży „niewyliczalny cel zapisu” (O-8, A-W5-01) | Tak, tylko w sesji zablokowanej; bez blokady po złych hasłach | D-141, D-83, I-09 |
| K-08 | `danaco-nexus-kontrola.service` (A-W2-04, A-W6) | Źródło prawdy: repozytorium `danaco-serwer-config` (manifest); W2 przenosi do repozytorium stan działający (ścieżka sekretów `/etc/danaco/secrets`), `--sprawdz` = 0 | D-11, D-27, R-07 |
| K-09 | Klony `danaco-config` (A-W2-01) | Lokalnego, cudzego commitu nexusa `87b2ff5` nie porzucać: zostaje w historii (W2 przygotowuje procedurę scalenia bez utraty; V1 wykonuje w C). Jeden commit całości na danaco-server na wierzchu `origin/main` | D-116, D-117, D-92 |
| K-10 | Sekrety ujawnione w transkrypcie podagenta W6 (`LEX_SILNIK_SEKRET`, `SILNIK_SEKRET`) | Rotacja: W2 ustala konsumentów i przygotowuje (nowa wartość generowana na serwerze, nigdy na ekran); wymiana i restart w oknie C | zasady serwera (sekrety), D-27 |
| K-11 | `opcje/silnik.json` (A-W3-05) | Kod (walidator W5, panel W3) odcięty od zapasu teraz; sam plik usuwany w fazie 4 (wstrzymana, D-120) | D-06, D-120, I-04 |
| K-12 | Zapis z panelu przy niezatwierdzonym repo (A-W3-10) | Rozwiązuje commit w C; komunikat w panelu bez odsyłania do terminala (W3) | D-82, D-90 |
| K-13 | Instrukcje podawane przez kod aplikacji w 11 miejscach (A-W1-xx, A-W6) | Bez zmian działania (zmiana = zmiana zachowania usług bez decyzji); osierocone kopie zostają, opis w README miejsc (W1) i w raporcie | D-08…D-11, I-08 |
| K-14 | Przydział programów Console (A-W2-09) | W1 przenosi przydział 30 programów do `console/kanal-glowny` `narzedzia.programy` bez zmiany treści; drop-iny Console przestawia W2 w oknie C | D-10, D-15 |
| K-15 | Zmiana nazwy `danaco-mcp-config` → `danaco-mcp-programs-config` (A-W2-10/11) | W2 przygotowuje w A2 (lista 11 plików, 3 drop-iny, 15 `mcp.json`, 4 `~/.claude.json`), wykonanie w jednym oknie C z restartem 3 usług Console | D-21 |
| K-16 | Publikacja panelu na nexusa (A-W4, A-W2) | W4 kod; W2 kształt ustawień środowiska; włączenie po commicie i po wydaniu panelu (sesja d606bd24) — opis w raporcie | D-15, D-44 |
| K-17 | Pliki bez właściciela (A-W3 „Zlecenia”) | Testy modułu = właściciel modułu (bez uruchamiania); wspólne JS starego edytora i strony miejsca → W3; `config-model.js`, `trasy.js` i komponenty zakładki potrzebne nowym edytorom → W4 | plan sekcja 5 |
| K-18 | Reguły R-xx sprzeczne z poleceniem 11.10 (A-W7-39…53) | Oznaczyć w rejestrze błędów jako zastąpione poleceniem właściciela (testy najwyżej raz; bez czynności w terminalu) | polecenie 11.10, D-82 |

## 2. Zakres A2 na agenta

Każdy agent wykonuje WSZYSTKIE naprawy ze swojego raportu A1 oznaczone jako proponowane, z rozstrzygnięciami K-01…K-18,
oraz zlecenia skierowane do niego w sekcjach „Zlecenia dla innych agentów” raportów pozostałych agentów — z wyjątkiem
pozycji z sekcji 3 i spraw przeniesionych do okna C. Kolejność zależności: W5 (`claude-z-miejsca`, walidator) i W1
(katalog, dane) najpierw — W3/W4 korzystają z katalogu, W2 z nakładki usług.

| Agent | Główne pozycje (oprócz własnych A-…) |
|---|---|
| W1 | katalog: `Workflow` edytowalne (I-03), starty-wartości (`--name`, `--print`, `CLAUDE_CONFIG_DIR`, `CLAUDE_CODE_PROJECT_DIR_NAME`, `CLAUDE_CODE_TMPDIR`), pozycje `DANACO_*`, `izolacja.*`, `opis`, `agenci_wbudowani`, `usun_z_aplikacji`, `zmienne.usun`; atrybucja w wariancie pełnym (nazwa i e-mail jako pozycje, D-35); powody blokad prostym językiem; tytuł grupy bez „silnik”; starty 7 „do decyzji” (I-12) i hooków K-05; dane miejsc (K-04, K-14, `roznice-ze-startem.md` dla 5 miejsc z `ukryj_polityke_anthropic=false`, `lex-pl/silnik` zgodny na obu klonach); generacja na stdout + instalacja na obu serwerach + `zloz` dotkniętych miejsc |
| W2 | K-08, K-09 (procedura), K-10 (przygotowanie), K-15 (przygotowanie), README/wykazy jednostek i sbin w repozytorium (z W7), aktualizacja `faza-4-lista.md` (wstrzymana), drop-iny usług wg K-03 przygotowane (nie włączone) |
| W3 | A-W3-01 (kopia próbna z `danaco-system-prompt-config` i MCP — wspólne z A-W4-01; sprawdzić prawdziwym `zloz --bez-proby` na kopii), A-W3-02 (stary edytor nowy układ), ostrzeżenie przy zmianie `izolacja.*`, K-11 (panel), K-12, pozycje niewidoczne, model podagentów edytowalny (D-66), D-90 w komunikatach |
| W4 | edytory: treść instrukcji i bloki wspólne (zapis źródła, nie dowiązania), przydział MCP/programów, polityka zarządzana z blokadami i `--proba`, nowe miejsce z szablonu, publikacja na nexusa (K-16); historia i cofanie |
| W5 | K-01 i K-05 (źródła; instalacja nakładki w C), K-03 (`claude-z-miejsca`), K-04, K-07 (luka straży), K-11 (walidator), `addCleanup` w testach i `dont_write_bytecode` (bez uruchamiania testów) |
| W6 | gałęzie robocze: e-kancelaria (`funkcja-code-cli-miejsce` — usunięcie odwołań do `lexarena-*`, `kontrola-kont` na `kontrola-kont/<serwer>.json`), Nexus, lex-pl (zatwierdzenie na gałęzi zmiany uruchamianej przez produkcję — bez wydania), pilot (`harness-eadmin.json` sprzeczny z D-62/D-35 — usunąć sprzeczne pozycje w pliku konfiguracji środowiska tylko jeśli nie wymaga to restartu poza oknem C; inaczej przygotować), `mcp-eadmin.json:18`; bez wydań |
| W7 | README w 19 katalogach, `danaco-code-cli-config/README.md` (układ docelowy), dokumenty katalogu `danaco-code-cli-config` (stan faktyczny, „Code CLI” w prozie), `schemat-drzewa-konfiguracji.md` (D-46), rejestr błędów: B-44 (limit konta 16:29), K-18, korekta wpisu o skillach (D-80), testy 15:43–15:57 i 249 testów agenta audytu panelu, ujawnienie sekretów (W6) |

## 3. Odrzucone lub wstrzymane (sprzeczne z decyzją albo bez zgody)

| Pozycja | Powód | Decyzja |
|---|---|---|
| Faza 4 (wszystkie usunięcia, w tym `opcje/silnik.json`, stary układ, `claude-code`, `/usr/local/bin/claude`) | brak zgody na dokładną listę | D-120 |
| Przywrócenie `skills/shared/scripts`, testów, `tests/README.md` | zakaz przywracania | D-80 |
| Usunięcie łaty 28 bajtów / zmiana kodu pobierania | binarka bez zmian, sprawa otwarta | D-76, D-134 |
| Zmiana nazw: `lex-pl/silnik`, `opcje/`, `danaco-code-cli-config`, `config-code-cli` | zakaz zmiany nazw | D-04, D-05 |
| Przełączenie publicznego asystenta lex na miejsce, zawężenie narzędzi czatu e-kancelarii, limit LexAreny, doradca, `Workflow` dla Nexusa (wartość) | sprawy otwarte | D-136…D-140, I-08 |
| Zmiana `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` | decyzja 15:10 | D-66 |
| Wydania aplikacji (e-kancelaria 1.1.6, Nexus, lex-pl) i panelu w tym workflow | jedno wydanie po całości; limit testów; wydanie diagnostic robi d606bd24 | D-110, D-112, D-142 |
| Testy w A2/B2 | polecenie 11.10 | — |
