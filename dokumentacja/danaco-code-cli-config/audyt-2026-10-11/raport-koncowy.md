<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Raport końcowy — audyt, naprawa i zakończenie konfiguracji Code CLI (11.10.2026)

Zamknięcie: V1 (jedyny weryfikator, `claude-opus-5-5`, sesja 16aa8826), ok. 18:15 UTC. Szczegóły: `plan-naprawczy.md`,
`raporty-agentow/` (W1–W7: A1, A2, B2; V1-B1). Etykiety: [p] prawdziwa droga, [k] z kodu/plików.

## 1. Wstrzymane i odstępstwa (najpierw)

| Co | Dlaczego | Decyzja |
|---|---|---|
| Faza 4 — żadne usunięcie (stary układ `danaco-<projekt>/`, `profile/`, uruchamiacz, oba `claude-code`, `/usr/local/bin/claude`, jednostki `danaco-claude-*`, `opcje/silnik.json`, `safe.directory`, 818 katalogów `code-cli-test-*`) | brak zgody na dokładną listę; lista z kolejnością: `faza-4-lista.md` | D-120 |
| Skrypty skilli `weryfikatory-dyscypliny`, `standardy-nazewnictwa` wskazują usunięte `skills/shared/scripts` | naprawa = przywrócenie usuniętych plików | D-80 |
| Miejsca e-kancelarii (4) nie dają się złożyć: katalog domowy konta `ekancelaria-silnik` (`/var/lib/ekancelaria-silnik`) usunęła równoległa sesja porządkująca e-kancelarię (16:29–16:41) | dalej działa złożenie sprzed workflow; usługi e-kancelarii działają [p]; obszar e-kancelarii poza naprawami | D-96 |
| Przydział programów Console w nowym miejscu (K-14) | wymaga zmiany walidatora, która zmienia sesje Console; Console działa na dotychczasowym pliku | D-44, D-120 |
| Przełączenie usług na nakładkę usług `claude-z-miejsca` (lex-pl, lex, e-kancelaria, Nexus) | brak równoważności z dzisiejszą piaskownicą (lex-pl), sprawy otwarte (lex), potrzebna zmiana kodu i wydanie (e-kancelaria, Nexus) | D-110, D-140, I-18 |
| Wydanie panelu Diagnostic | jedno wydanie programu robi sesja d606bd24 (uzgodnienie); gałąź przekazana | D-104, D-110, D-112 |
| Publikacja zmian panelu na danaco-nexus | włączenie po wydaniu panelu; łatka gotowa `batch-c-archive/k16-publikacja-panelu.patch` | D-15 |
| Atrybucja jako jedna pozycja `attribution` (wariant A), nie dwie (nazwa, e-mail) | spełnia „pozycja w Diagnostic, nie w kodzie”; wariant pełny wymaga zmiany składania | D-35 |
| Łata 28 bajtów w binarce i warunek w kodzie pobierania | bez zmian | D-76, D-134 |
| Model wykonawców: wszyscy Sonnet 5-5; weryfikator = sesja koordynatora | limit tygodniowy konta admin (16:29, odnowienie 17.10 06:00) wyłączył agentów jako osobne procesy; podagenci tej sesji mają wymuszony Sonnet 5-5 (decyzja 15:10); Opus 4-8 niedostępny | D-66, D-107 |
| Commity innej sesji na danaco-nexus (`87b2ff5` AppArmor gs/qpdf, `5ecd8e5`) niewypchnięte | wypycha się tylko własne commity; zachowane w gałęzi `lokalne-nexus-87b2ff5`, zmiana gs/qpdf zostaje w drzewie nexusa | D-92 |
| K-04 (tryb uprawnień w jednym pliku) cofnięte w B2 | zmieniłoby flagę usług z `dontAsk` na `bypassPermissions` | D-71, D-44 |

## 2. Błędy znalezione (skrót; pełny rejestr `rejestr-bledow.md`, B-01…B-49)
Krytyczne wcześniejsze: łaty binarki i padające sesje (10:17, 11:04), `/haslo` w bwrap i stare hooki polityki, obejście straży
przez zmienne powłoki, praca na niezatwierdzonej i rozjechanej konfiguracji, wartości startowe groźne dla usług publicznych.
W tym workflow: start 7 agentów bez sprawdzenia limitu konta (B-44); 249 testów uruchomionych przez podagenta audytu po zakazie
(B-46; polecenie dostał przed zakazem); ujawnienie dwóch sekretów przez W6 w zapisie podagenta (naprawione rotacją); propozycja
K-04 zmieniająca tryb usług (wykryta w B2, cofnięta).

## 3. Wykonane naprawy (z decyzjami)

| Naprawa | Dowód | Decyzje |
|---|---|---|
| Jeden commit całości `danaco-config` `fcae991` + scalenie origin `65e6f46`, wypchnięty; oba klony: 1621 plików, różnice tylko gs/qpdf (cudze) | [p] sumy plików, `push a2b2379..65e6f46` | D-116, D-117, D-08, D-92 |
| Katalog `opcje/code-cli.json`: 1193 pozycje (z `DANACO_*`, polami izolacji, opisu, `usun`), `Workflow` edytowalne (start wyłączony), 60 powodów blokad prostym językiem, starty poprawione, 0× „silnik” | [p] identyczny na obu serwerach | D-03, D-44, D-45, D-47, D-90, I-03 |
| Nakładka sesji: komunikaty „Code CLI”; nakładka usług `claude-z-miejsca` w magazynach (bez przełączania usług) | [p] start sesji admin/agent na obu serwerach: model, tryb, nowy komunikat | D-03, D-14, D-19 |
| `danaco-mcp-config` → `danaco-mcp-programs-config`: repozytorium, drop-iny Console, MCP kont, 19 miejsc złożonych, restart 3 usług Console | [p] `zloz` próba zgodna, usługi active, 0 starej ścieżki | D-21 |
| Straż konfiguracji: rozwijanie zmiennych powłoki (luka zamknięta); hooki `PermissionRequest` (tylko miejsca właściciela), `CwdChanged`, `PostToolUseFailure` (tryb po-bledzie); manifest i dowiązania | [p] `--sprawdz` 0 różnic | D-56, D-60, D-141, D-83 |
| Rotacja `LEX_SILNIK_SEKRET` i `SILNIK_SEKRET` (6 zmiennych, 5 plików), restart 6 usług | [p] usługi active, e-kancelaria.app 200, silnik 200, alarm success | zasady sekretów |
| Kontrola Nexusa w repozytorium zgodna z działającą jednostką | [p] `--sprawdz` 0 | D-27 |
| Panel (gałąź `funkcja-silnik-panel` `f57bc52`): edytory instrukcji, MCP/programów, polityki serwera, nowe miejsce z szablonu, publikacja; kopia próbna z sąsiednimi repozytoriami; stary edytor zna nowy układ; ostrzeżenie przy izolacji; komunikaty bez terminala | [k] (testów nie uruchamiano) | D-15, D-37, D-38, D-44, D-45, D-48, D-82, D-90 |
| Gałęzie projektów (bez wydań): e-kancelaria `585d000`, `d6f1c94` (jedno miejsce LexAreny, kontrola kont z pliku, ścieżki sekretów), lex-pl `dfbc875`, pilot `28eadc4`, `3d1084b` (bez `DISABLE_GIT_INSTRUCTIONS`, atrybucji pilota, martwego MCP) | [k] | D-27, D-35, D-62 |
| Dokumentacja: 19 nowych README, schemat drzewa konfiguracji, rejestr błędów, przekazania oznaczone jako historyczne | [k] | D-46, standard katalogów |

Interpretacje spraw otwartych (I-01…I-21) i rozstrzygnięcia koordynatora (K-01…K-18): `plan-audytu-naprawy-i-zakonczenia.md`
sekcja 3, `plan-naprawczy.md` sekcja 1.

## 4. Weryfikacja B1 (V1)
Wykonanie zgodne z planem i rejestrem; usterki U-01…U-03 poprawione przed B2 (tryb uprawnień w dwóch miejscach, hooki
w miejscach właściciela, manifest hooków), U-04…U-06 wykonane w C (instalacja `reguly.py`, nakładki, złożenie miejsc).
Końcowo: `zloz --sprawdz` wszystkich miejsc na obu serwerach poprawne; `danaco-config-wdroz --sprawdz` 0 różnic (server 380,
nexus 317); usługi active (14 + 4); jedyna jednostka failed na nexusie (`danaco-zapis-kontrola`) była zepsuta wcześniej.

## 5. Debugowanie B2 (tylko czytanie i poprawki)
W1 (zmiany W3, W4, W6, W7): klucz pola wielowierszowego w katalogu, lista hooków chronionych (`programy`), powrót do domyślnej
instrukcji, etykieta przycisku, ścieżki sekretów w alarmie i 24 plikach gałęzi e-kancelarii, martwe wpisy pilota, README.
W7 (zmiany W1, W2, W5): łatka K-14 zostawiłaby Console bez programów (pominięta), regresja trybu `dontAsk` → `bypassPermissions`
(cofnięte K-04), opisy hooków i `roznice-ze-startem.md`, stała `SILNIK` → `PROGRAM_CODE_CLI`, README magazynu, 15 poprawek
dokumentacji. V1: nieaktualny opis trybu w dwóch miejscach po cofnięciu K-04.

## 6. Testy
W workflow nie uruchomiono żadnego testu. Jedyny dozwolony przebieg należy do wydania programu diagnostic (sesja d606bd24).
Kontrole użyte w A2/C to wdrożeniowe próby `system/init` (`zloz`) i stan usług, nie testy.

## 7. Do zrobienia po stronie właściciela lub innych sesji
Zgoda na listę fazy 4; wydanie panelu (d606bd24) i włączenie publikacji na nexusa; wypchnięcie `87b2ff5` przez sesję-autora;
katalog domowy konta `ekancelaria-silnik` (sesja e-kancelarii) i ponowne złożenie 4 miejsc; decyzje otwarte D-136…D-147, D-151.
