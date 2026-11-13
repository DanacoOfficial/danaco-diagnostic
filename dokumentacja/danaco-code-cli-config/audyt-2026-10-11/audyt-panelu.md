# Audyt kompletności panelu Danaco Config (Code CLI) — stan 11.10.2026, ok. 16:10 UTC

Zakres: tylko odczyt. Zbadano: gałąź `funkcja-silnik-panel` (worktree `/danaco-server/danaco-projects/danaco-diagnostic/repositories/worktrees/silnik-panel`, 27 zatwierdzeń ponad `wydanie-wspolne`, `git status` czysty o 16:06, ostatnie zatwierdzenia `d3d250d` zgodność/raport i `71fd55e` cofnięcie zmiany tworzącej plik), katalog `/danaco-server/danaco-config/danaco-code-cli-config/opcje/code-cli.json` (identyczny z wyjściem generatora i z kopią na danaco-nexus, skrót sha256 `e3da66d9…`), pliki 21 miejsc, wybory właściciela (141) i oba klony `danaco-config` (server i nexus przez `ssh -F /danaco-server/danaco-users/admin/.ssh/config`).
Liczby policzono funkcjami samego panelu (`config_katalog.opis_code_cli`, `pola_code_cli_miejsca`, `config_zmiany.zastosuj_code_cli`) na prawdziwych plikach, bez zapisu. Zestaw 249 testów konfiguracji (`test_config_code_cli_*`, `test_config_katalog_zmiany`, `test_config_zapis`, `test_config_zgodnosc`, `test_config_raport`, `test_config_rejestr`) przechodzi.

## Wniosek w pięciu zdaniach
1. Kod panelu pokrywa pozycje dobrze: 1025 z 1178 jest edytowalnych, każda z 153 blokad ma w panelu powód, a zabronione wartości (`CLAUDE_CODE_EXTRA_BODY` z `system`, `--system-prompt`, tryb `--bare`) są odrzucane na każdej drodze, którą sprawdziłem.
2. Panel edytuje wyłącznie 9 plików JSON miejsc z `danaco-code-cli-config`. Treść instrukcji (`danaco-system-prompt-config`), serwery MCP i przydziały (`danaco-mcp-config`) oraz polityka serwera i straże (`danaco-serwer-config`, `managed/`) nie są edytowalne z panelu.
3. Dziś zapis z panelu i tak by nie zadziałał: nowy układ miejsc i `danaco-system-prompt-config` są niezatwierdzone w git na obu serwerach (`??`), a funkcja nie jest wydana (produkcja `366f9bf`).
4. Nawet po zatwierdzeniu zmiana dotrze tylko na danaco-server: żywe ustawienia nie włączają publikacji, a klony serwerów mają rozbieżne drzewa (60 plików) i historie.
5. Wartości startowe: miejsca właściciela zgadzają się z wyborami w 525 z 560 porównań edytowalnych (7 pozycji z rozbieżnością, wszystkie wyjaśnione albo drobne); miejsca aplikacji zgadzają się w 78% par (1136 z 1456), reszta to głównie „aplikacja wybiera sama”.

---

## 1. Pokrycie 1178 pozycji

| Kategoria | Liczba | Uwagi |
|---|---|---|
| Edytowalne w panelu (odczyt + zapis) | **1025** (87,0%) | w tym 405 `nie_dotyczy` ukrytych domyślnie (przełącznik „Pokaż ukryte”); domyślnie widocznych i edytowalnych 620 |
| Zabronione (`zabronione: true`) | **61** | wszystkie z `powod` w katalogu (0 braków) |
| Wyliczane przez składanie (`wyliczana`) | **35** | 22 flagi, 9 ustawień, 4 zmienne; w katalogu `powod` pusty, panel podstawia „Wartość wylicza składanie z <plik: ścieżka>” |
| Ustawia sam Code CLI (`ustawia_silnik`, `edytowalna:false`) | **54** | 49 zmiennych czasu pracy (np. `CLAUDE_CODE_SESSION_ID`) + 5 narzędzi (`EndConversation`, `ListMcpResourcesTool`, `ReadMcpResourceTool`, `SubagentHandback`, `WaitForMcpServers`); `powod` pusty, panel podstawia ogólny |
| Bez pliku (dawny szablon profilu) | **3** | `pole_profilu:sklada`, `dziedziczy`, `nakladka`; panel podstawia powód |
| Suma nieedytowalnych | **153** | **153/153 ma powód w panelu** (kontrola: 0 pozycji zablokowanych bez `powod`), ale tylko 61/153 ma go w samym katalogu |

Rozkład edytowalnych: zmienna 402, ustawienie 230, zmienna ogólna 224, flaga 48, narzędzie 35, zdarzenie hooka 33, pole miejsca 28, pole profilu 25. Typy: tekst 439, wybór 334, JSON 155, logiczny 67, liczba 30. Decyzje: domyślna 460, nie_dotyczy 405, ustawić 153, do decyzji 7 (edytowalne, bez wartości startowej, zgodnie z zasadą „nie wdrażać do decyzji”).
Poziom „polityka” (`polityka.json`): 905 pozycji (katalog podaje 912; panel słusznie odrzuca 7 błędnych wskazań w katalogu: `pole_profilu:ustawienia`, `pole_profilu:zmienne`, `pole_miejsca:{wysilek_maks,uprawnienia,reguly,ustawienia,zmienne}`).
Odczyt: panel pokazuje wartość bieżącą także dla pozycji zablokowanych (`config_katalog.py:pola_code_cli_miejsca`).

### Pozycje, których nie da się ustawić z panelu, a powinny (lista)
Wszystkie leżą w plikach, które panel zapisuje, ale nie ma dla nich pozycji katalogu albo źródło jest tylko „wyliczane”:
1. `instrukcja.json: dopisek_wlasciciela` — jedyna pozycja, która do niego prowadzi (`flaga:--append-system-prompt`), jest wyliczana. Dopisek właściciela jest więc nieedytowalny.
2. `flagi.json: usun_z_aplikacji` — używany w miejscach, brak pozycji.
3. `zmienne.json: usun` (lista zmiennych do wyczyszczenia) — brak pozycji.
4. `skille.json: agenci_wbudowani` — brak pozycji.
5. `miejsce.json: opis` — brak pozycji i brak pola w starym edytorze.
6. `miejsce.json: izolacja.bwrap` i `izolacja.ukryj_polityke_anthropic` — brak w katalogu 1178; edytowalne tylko starym edytorem „Zmień konfigurację” (`config_katalog.py:74-75`).
7. Trzy zmienne Danaco używane w 32 plikach miejsc, spoza katalogu: `DANACO_NO_MANAGED_POLICY` (5 miejsc), `DANACO_WORK_NO_CONTEXT` (9), `DANACO_WORK_DEFAULT_LOCKS` (18). Są w `zmienne.json`, ale panel ich nie zna — to „stałe poza panelem”.
8. Wybory właściciela w pozycjach nieedytowalnych: 29 z 141 wyborów dotyczy pozycji zablokowanych, wyliczanych albo ustawianych przez Code CLI (np. `ListMcpResourcesTool=tak`, `SubagentHandback=tak`, `--max-turns=1000`). Wartości są w miejscach (przez pola źródłowe), ale narzędzia `ListMcpResourcesTool`/`SubagentHandback` mają `edytowalna:false`, więc właściciel nie wyłączy ich z panelu.
9. Treść instrukcji i bloków (zob. sekcja 2) — poza panelem w całości.

Uwaga o duplikatach: 65 edytowalnych pozycji wskazuje ten sam plik i ścieżkę co inna edytowalna (14 ścieżek, np. `narzedzia.json: wbudowane` ma 35 narzędzi + `pole_profilu:narzedzia_wbudowane` + `pole_miejsca:narzedzia`; `skille.json: agenci` ma 3 pozycje). Dwie zmiany tej samej wartości w jednym podglądzie mogą się wzajemnie nadpisać.

## 2. Miejsca, konta i cztery repozytoria

### Miejsca
- Rejestr (`config_rejestr.py:191`) czyta wszystkie `danaco-*-config/*/miejsce.json`: **21 miejsc, wszystkie w nowym układzie, 0 błędów odczytu**.
- Według pola `serwery`: **danaco-server 18** (nie 17, jak w poleceniu; policzone: console 1, diagnostic 1, e-kancelaria 4, lex 1, lex-pl 1, lynx 1, pilot 4, wlasciciel 5), **danaco-nexus 9** (diagnostic/asystent, nexus/agent, nexus/szybkie-pytanie, nexus/tlumacz, wlasciciel 5). Wspólne dla obu: diagnostic/asystent i 5 miejsc `wlasciciel/*`.
- Konta: `wlasciciel/admin-aplikacja`, `admin-terminal`, `agent-aplikacja`, `agent-terminal`, `diagnostic-terminal` — wszystkie obecne i edytowalne. Brak `diagnostic-aplikacja` (nie istnieje w konfiguracji; do potwierdzenia, czy konto diagnostic nie używa aplikacji).
- Nowe miejsce (nowy projekt/konto) nie powstaje z panelu: brak akcji tworzenia/usuwania miejsca, szablony (`danaco-code-cli-config/szablony/*`, 9 szt.) i `kontrola-kont/` nie są edytowalne. Schemat zakłada, że „panel zakłada nowe miejsce z szablonu”.

### Cztery repozytoria
| Repozytorium | Edytowalne z panelu? | Dowód |
|---|---|---|
| `danaco-code-cli-config` | tak, ale tylko dziewięć plików JSON miejsca | `config_git.py:40` (`PLIKI_NOWEGO_UKLADU`), `config_git.py:122` (`plik_dozwolony`) |
| `danaco-system-prompt-config` | **nie** (47 plików, w tym 18+ `instrukcja*.md`/dopisków i `wspolne/*.md`) | `config_zapis.py:245`: w nowym układzie sekcje treści są odrzucane; panel zmienia tylko ścieżkę `podstawa` w `instrukcja.json`, nie treść |
| `danaco-mcp-config` (docelowo `danaco-mcp-programs-config`) | **nie** — `serwery.tsv`, `przydzial.py`, `danaco-programs.py`; panel zmienia tylko wybór narzędzi MCP i przydział programów w `narzedzia.json` | brak ścieżki zapisu poza `PLIKI_NOWEGO_UKLADU` |
| `danaco-serwer-config` | **nie** — hooki, straże, zasady, ustawienia diagnostyki; polityka zarządzana `danaco-code-cli-config/managed/<serwer>/managed-settings.json` także poza panelem | j.w. |

Katalog w repozytorium nazywa się dziś `danaco-mcp-config`, a README głównego repozytorium i `danaco-mcp-config/README.md` używają nazwy `danaco-mcp-programs-config` — nazwa nie jest spójna.
Panel działa na jednym korzeniu (`ustawienia.py:326-340`: `DanacoConfig.korzen` + `repozytorium` = tylko `danaco-code-cli-config`).
Dodatkowo `danaco-wlasciciel-config/*/agenci/*.md` (definicje agentów) oraz `roznice-ze-startem.md` i `README.md` miejsc nie są edytowalne — dla dwóch ostatnich to akceptowalne, ale definicje agentów są „treścią”.

## 3. Wartości startowe

### Wybory właściciela (141: wlasna 89, zgoda 46, domyślna 4, puste 2)
Porównanie wszystkich 141 wyborów z 5 miejscami `wlasciciel/*` (705 par): zgodne **525**, niezgodne **35** (7 pozycji × 5 miejsc), nieedytowalne **145** (29 pozycji: wyliczane/zablokowane — wartość wynika z pola źródłowego, sprawdzone pośrednio).
Niezgodności (7 pozycji, identyczne w 5 miejscach):

| Pozycja | Start w katalogu | Faktycznie w miejscu | Ocena |
|---|---|---|---|
| `flaga:--name` | „domyslnie: nazwa sesji ma byc numerem id sesji” | brak | **błąd katalogu**: to opis zamiaru, nie wartość (`code-cli.json:1414`); przycisk „Wartość startowa” wpisałby ten tekst jako nazwę sesji. Zadanie nakładki (2e61e2b8) |
| `narzedzie:CronCreate`, `CronList`, `ListAgents`, `ReportFindings` | `true` | `false` | wybór „własna” bez wartości, tylko uwaga „ustawiane wyborem z poziomu interfejsu”; start `true` pochodzi z zalecenia, a miejsca mają listę `--tools` bez tych narzędzi (udokumentowane w `roznice-ze-startem.md`) |
| `zdarzenie_hooka:PostToolUseFailure` | brak (do decyzji) | dodany hook `danaco-jednokrotne-testy-hook po` | miejsce wyprzedza decyzję; zgodne z uwagą właściciela „do ustawienia”, ale pozycja `do_decyzji` miała nie być wdrażana |
| `zmienna:CLAUDE_CODE_SUBAGENT_MODEL` | `sonnet` | `claude-sonnet-5-5` | równoważne, różny zapis |

Dodatkowo: w miejscach `agent-*` i `diagnostic-terminal` jest `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` bez startu — przepisane z dawnego profilu.

Próbka 30 wyborów (co 4–5. identyfikator alfabetycznie; znaki: `=` zgodne, `!` niezgodne, `n` nieedytowalne; kolejno `admin-aplikacja admin-terminal agent-aplikacja agent-terminal diagnostic-terminal`):
`--add-dir nnnnn` · `--allow-dangerously-skip-permissions nnnnn` · `--append-system-prompt-file nnnnn` · `--disable-slash-commands =====` · `--fallback-model =====` · `--init =====` · `--mcp-config nnnnn` · `--output-format =====` · `--print =====` · `--setting-sources nnnnn` · `--system-prompt-snapshot =====` · `AskUserQuestion =====` · `Edit =====` · `ExitWorktree =====` · **`ListAgents !!!!!`** · **`ReportFindings !!!!!`** · `TaskCreate =====` · `TaskStop =====` · `WebSearch =====` · `Elicitation =====` · `PermissionDenied =====` · **`PostToolUseFailure !!!!!`** · `Stop =====` · `ANTHROPIC_DEFAULT_HAIKU_MODEL =====` · `ANTHROPIC_MODEL nnnnn` · `CLAUDE_CODE_DISABLE_1M_CONTEXT =====` · `CLAUDE_CODE_EXTRA_BODY =====` (start brak, w miejscach brak) · `CLAUDE_CODE_RESTRICTED nnnnn` · `CLAUDE_CODE_SUBAGENT_MODEL_FORCE =====` (`1`) · `DEBUG =====`.
Wynik próbki: 22 w pełni zgodne, 5 tylko wyliczane/zablokowane (`n`), 3 rozbieżne (jak wyżej; `ListAgents`, `ReportFindings`, `PostToolUseFailure`). Dla `lynx/ai` (aplikacja) ta sama próbka zgadza się w pozostałych, np. `--print`, `--system-prompt-snapshot=off`, `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=0`.

Uwaga o „wyborach bez wartości”: w 70 z 89 wyborów „własna” właściciel nie wpisał wartości, tylko uwagę „ustawiane wyborem z poziomu interfejsu” (28 z nich dostało start z zalecenia, **42 nie ma startu**). Panel nie ma filtra „wybór własny czeka na wartość” — filtr „Do decyzji” obejmuje tylko 7 pozycji `do_decyzji`.

### Pozostałe pozycje (polecenie z 13:45)
- Start z wyboru właściciela: 68 pozycji; z zalecenia: 1110 (pole `zrodlo_startu`). Wartość startowa (niepusta) ma 97 edytowalnych pozycji dla sesji właściciela i 91 dla aplikacji; 914 edytowalnych nie ma startu w obu rodzajach (domyślna Code CLI 460 + nie_dotyczy 405 + pozostałe, w tym strukturalne `pole_*`, które mają wartość w plikach, ale bez „startu”).
- Poza wyborami (1037 pozycji) 69 (wlasciciel) / 70 (aplikacje) dostało start z zalecenia; spośród 118 pozycji `ustawić` poza wyborami bez startu zostały tylko pozycje strukturalne (`pole_*`, `ustawienie:hooks`, `zmienna_ogolna:PATH`; `PATH` świadomie pominięty, „do decyzji”).
- Miejsca aplikacji: 1456 par (miejsce × pozycja ze startem), zgodne 1136 (78%). Niezgodności to głównie: narzędzia i flagi, które wybiera aplikacja (`CronCreate…`, `Task*`, `LSP`, `--print`, `--permission-prompts` — miejsce nie ma listy `--tools`, więc wartość `null`), `language` (`polish` vs `polski`, 10 miejsc), `CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH` (start 8000, miejsca 50000), `CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`, `MCP_TOOL_TIMEOUT`. Powody opisane w `roznice-ze-startem.md` każdego miejsca (czytane poza panelem — panel ich nie pokazuje).
- Cztery edytowalne pozycje mają jako start szablon lub opis, nie wartość: `flaga:--name` (2 rodzaje), `zmienna:CLAUDE_CODE_PROJECT_DIR_NAME` (`<projekt>-<miejsce>`), `zmienna:CLAUDE_CODE_TMPDIR` (`/<serwer>/…/<konto>/tmp`, 2 rodzaje), `zmienna:CLAUDE_CONFIG_DIR` (`<katalog konfiguracji miejsca>`). Składanie pomija wartości zaczynające się od `<` (`skladanie_miejsca.py:126`), a przycisk „Wartość startowa” zapisałby je dosłownie.
- Rozbieżność klonów: drzewa `danaco-code-cli-config/danaco-*-config` i `danaco-system-prompt-config` różnią się między serwerami w **60 plikach** (głównie `README.md`; ale też `lex-pl/silnik/miejsce.json` oraz `pilot/hub-eadmin/{flagi,hooki,instrukcja,miejsce,narzedzia,skille}.json`).

## 4. Zgodność z decyzjami

| Decyzja | Stan | Dowód |
|---|---|---|
| Tryb auto w sesjach właściciela; `disableAutoMode` tylko w miejscach aplikacji | **zgodne**: ustawione w 13 z 16 miejsc aplikacji, w żadnym z 5 miejsc `wlasciciel/*`; panel nie blokuje ustawienia go w sesji właściciela (sprawdzone na kopii) | pliki `ustawienia.json`; brak w `console/kanal-glowny`, `pilot/hub-eadmin`, `pilot/hub-eadmin-strumien` — dla `hub-eadmin` powód w `roznice-ze-startem.md` („aplikacja może uruchomić sesję w trybie auto”), pozostałych dwóch nie sprawdzałem |
| `system[0]` nie usuwany | **zgodne**: `--system-prompt*` wyliczane i nieedytowalne, `CLAUDE_CODE_SIMPLE`/`--bare` zabronione; próba wpisu przez pozycję wyliczaną odrzucona | `config_zmiany.py:521`, test na kopii: `cel-niedozwolony` |
| `CLAUDE_CODE_EXTRA_BODY` z kluczem `system` zabronione | **zgodne**: odrzucone bezpośrednio, przez `pole_profilu:zmienne` i przez cały obiekt `zmienne`; `{"temperature":1}` przyjęte (poprawnie) | j.w.; w żadnym miejscu nie ustawione |
| `CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS` nie ustawiane | **zgodne**: brak w którymkolwiek miejscu, start `null`; panel pozwala wpisać `1` (pozycja `domyslna`, nie `zabronione`) — decyzja jest „nie ustawiać”, nie „zakaz” | `includeGitInstructions` to osobny klucz (true w sesjach właściciela, false w aplikacjach) |
| `izolacja.ukryj_polityke_anthropic` chronione | **częściowo**: ocena ryzyka „średnie” (`config_zapis.py:48`), cofnięcie zmiany go nie zrywa (test `test_config_code_cli_cofniecie.py:86`), zgodność traktuje go jak politykę własną; **ale** pole jest edytowalne starym edytorem bez blokady, a w 5 miejscach ma wartość `false`: `console/kanal-glowny`, `lex/asystent`, `pilot/hub-czat`, `pilot/hub-eadmin`, `pilot/hub-eadmin-strumien` | `miejsce.json` tych miejsc |
| Słowo „silnik” w interfejsie i tekstach dla użytkownika | **jedno naruszenie**: tytuł grupy „**Tryby silnika**” (`code-cli.json:76`, źródło `buduj-strone-wyboru.py:28`, grupa `tryby_silnika`, 2 pozycje) wyświetlany w panelu jako nagłówek. Poza tym 0 wystąpień w `co_robi`/`polecam`/`dlaczego`/`powod`/etykietach, w komponencie `config-code-cli` ani w komunikatach `config_*.py` (zostały tylko identyfikatory: `domyslna_silnika`, `wersja_silnika`, `ustawia_silnik`, `opcje/silnik.json`, nazwy ustalone przez właściciela). Etykieta decyzji `ustawia_silnik` w UI to „Ustawia Code CLI” (poprawnie) | grep |

Dodatkowo: żadna zabroniona pozycja ani zakazana wartość nie jest ustawiona w żadnym z 21 miejsc (sprawdzone panelem).

## 5. Czytelność opisów (próbka 20 pozycji i statystyka 1178)
Próbka 20 (co ~59. pozycja): np. `--append-subagent-system-prompt-file`, `--session-id`, `ExitWorktree`, `skillOverrides`, `CLAUDE_ENABLE_BYTE_WATCHDOG`, `CLAUDE_BASH_MAINTAIN_PROJECT_WORKING_DIR`, `AZURE_AUTHORITY_HOST`, `SHELL`, `CLAUDE_CODE_BYOC_ENABLE_DATADOG`.
- **Ocena: dobra.** `co_robi` ma medianę 73 znaków, jedno zdanie, po polsku, bez angielskich fragmentów (0 z 1178). 769 z 1178 pozycji nie zawiera żadnego terminu technicznego z listy kontrolnej, tylko 4 zawierają ≥3.
- Wzorzec `polecam`: 171 różnych sformułowań na 1178 pozycji, 443 razy „Zostawić jak jest” — czytelne, ale mało różnicuje; dla pozycji `ustawić` opis jest konkretny („Ustawić: model Sonnet; w aplikacjach: bez zmiany”).
- Uwagi: (a) kilka `dlaczego` odwołuje się do własnych pojęć („skrypty strażników”, „uruchamiacz” — 60 wystąpień, „tryb planowania”) bez wyjaśnienia; (b) nazwy własne (Fable, Bedrock, Vertex, Foundry) w pozycjach `nie_dotyczy` — ukryte domyślnie, więc mało szkodzą; (c) sformułowanie „Aplikacje mają swój tryb ustawiony na sztywno” (`ustawienie:disableAutoMode`) kłóci się z zasadą „nic na stałe poza panelem”.
- **Słaba strona: powody blokad.** 44 z 61 powodów pozycji zabronionych zawiera żargon lub identyfikatory (OAuth, hooki, MCP, claude.ai, `disableRemoteControl=true`, `DANACO_NO_MANAGED_POLICY`, `--mcp-config`, `Workload Identity Federation`). Powody pozycji wyliczanych w panelu wskazują nazwę pliku i ścieżkę („zmienne.json: ustaw”), a nie wartość w języku właściciela; nie ma odnośnika do pola źródłowego (kontrakt obiecuje „panel pokazuje je przy polu źródłowym”, interfejs tego nie robi: `config-code-cli.js:powodBlokady`).
- Etykiety interfejsu zawierają terminy typu „Poziom: polityka”, „Na poziomie polityki”, „plik polityka.json” (`config-code-cli.js`, opis przełącznika) — dla właściciela niezrozumiałe bez wyjaśnienia.

## 6. Luki znane

| Luka | Stan |
|---|---|
| `config_zgodnosc` / `config_raport` | **zrobione** w `d3d250d` (16:01): pola nowego układu liczone z `pliki`, testy `test_config_code_cli_zgodnosc.py` zielone. Do ponownej oceny po wydaniu (nie uruchamiałem na żywych danych) |
| Cofnięcie zmiany tworzącej plik | **zrobione** w `71fd55e` (16:01): `config_zapis.py:_pliki_po_cofnieciu`/`_zapisz_pliki_w_ukladzie` usuwa plik (poza `miejsce.json`, `config_git.py:44`), okno potwierdzenia wymienia „Plik do usunięcia”, test `test_config_code_cli_cofniecie.py` |
| Wydanie (`app/danaco-diagnostic-wydanie`) | **niewykonane**: produkcja `366f9bf` (od 2026-10-11 02:25 UTC), gałąź ma 27 zatwierdzeń, a razem z niewydanymi `wydanie-wspolne` 151 zatwierdzeń ponad produkcją. Skrypt wymaga czystego `git status` (jest czysty), przejścia testów na nexusie i przeglądarkowych. Poza tym w głównym repozytorium danaco-diagnostic **niezatwierdzone**: `diagnostic-config/code-cli-config-index.json`, `diagnostic-config/code-cli-config-variables.json`, cały `dokumentacja/danaco-code-cli-config/` (schemat, generator, zalecenia) — nie wejdą do wydania |
| Wywołanie `danaco-code-cli zloz <id>` po zapisie | **jest**: `config_zapis.py:443` (`--serwer <serwer> zloz <projekt/miejsce>`, limit 240 s), po zatwierdzeniu; poprzedzone próbą kandydata w nakładce (`config_nakladka.py`, `--bez-proby`) już przy podglądzie. Działa od następnego uruchomienia miejsca (okno potwierdzenia to mówi); jednostki aplikacji wymagają `jednostka.zainstaluj` w `miejsce.json` albo restartu |
| Raportowanie błędu próby | przy podglądzie: odmowa `cel-niedozwolony` z do 600 znaków komunikatu składania (`config_nakladka.py:111`); przy zapisie: `blad-wykonania` „Konfiguracja nie przeszła próby Code CLI: <3 ostatnie wiersze>. Zmiana została cofnięta zatwierdzeniem odwracającym, poprzednia działająca konfiguracja złożona zostaje” albo „UWAGA: nie udało się cofnąć…” (`config_zapis.py:452`). Treść to surowy komunikat programu (żargon). Błąd publikacji nie cofa zmiany, jest dopisany do komunikatu |
| Zmiana dociera na drugi serwer | **nie dociera** (zob. pozycja „zmiana z panelu nie trafia na nexusa”): `publikuj` (`config_zapis.py:456`) wymaga `publikacja.wlaczona`, domyślnie `false` (`ustawienia.py:316`); `nastepne` (przycisk „wdróż” na drugim serwerze) powstaje tylko po udanym wypchnięciu (`config_zapis.py:477`) |

Dodatkowe spostrzeżenia z kodu:
- Zapis działa tylko na serwerze `serwer_akcji` (`config_akcje.py:56`); w żywych ustawieniach to `danaco-server` (`/danaco-server/danaco-config/danaco-serwer-config/diagnostic/server/ustawienia.json:12`, `…/nexus/ustawienia.json:9`), a sekcji `danaco_config` (publikacja) w żadnym z nich nie ma.
- Stary edytor „Zmień konfigurację” (`config_katalog.py:62,67`, `config-model.js:282`) zapisuje `limity.kroki` i `agenci.rownolegle`, a nowy schemat i walidator składania mają `limity.tury` i `limity.podagenci_rownolegle` (`konfiguracja_miejsca.py:333-336`). Zapis tych pól w miejscu nowego układu prawdopodobnie zakończy się odrzuceniem przy składaniu (nie uruchamiałem tej ścieżki — hipoteza do sprawdzenia).
- Komentarz modułu `config_katalog.py:3` („Katalog opcji … zniesiono 11.10.2026”) jest nieaktualny.

---

## Czego nie udało się sprawdzić
- Praca panelu na żywo w przeglądarce (nie uruchamiałem Chromium ani usługi); zapis „na sucho” z podglądem i `danaco-code-cli zloz` nie były wykonane (to zmiany stanu).
- Pełny zestaw testów (uruchomiłem 249 testów konfiguracji; reszta zestawu i testy przeglądarkowe nie).
- Zachowanie `zloz` dla miejsca działającego tylko na nexusie z poziomu danaco-server (kod nie filtruje po `serwery`, więc złoży miejsce w magazynie serwera, ale to nie jest działające miejsce).
- Żywe ustawienia usługi na nexusie poza repozytorium (`/etc/danaco/...`): przyjąłem pliki z `danaco-serwer-config/diagnostic/*/ustawienia.json`; poświadczenia `gh` (`gh_config_dir`) nie sprawdzane.
- Konsultacja z doradcą niemożliwa (limit) — oceny priorytetów są moje.
- Narzędzie Write nie było dostępne w tej sesji, więc ten plik zapisałem jednym poleceniem Bash pod wskazaną ścieżką. Wcześniej utworzyłem i od razu usunąłem pomocniczy plik `/tmp/audyt_wspolne.py` (jedyny ślad poza plikiem wynikowym).

## Braki do uzupełnienia

| # | Priorytet | Praca | Brak | Proponowana droga |
|---|---|---|---|---|
| 1 | **priorytet „blokuje commit lub działanie”** | S | Nowy układ (`danaco-code-cli-config/danaco-*-config`, `danaco-system-prompt-config`) jest niezatwierdzony (`??`) na obu serwerach — `sprawdz_stan_repozytorium` (`config_git.py:150`) odmówi każdego zapisu z panelu, a `wersja_sciezki` zwraca „brak” | zatwierdzenie „po całości” przez sesję 2e61e2b8 (README, `roznice-ze-startem.md` i pliki JSON) |
| 2 | **priorytet „blokuje commit lub działanie”** | M | Zmiana z panelu nie trafia na nexus: `publikacja.wlaczona=false` (brak sekcji `danaco_config` w `diagnostic/{server,nexus}/ustawienia.json`), brak `gh_config_dir`; klony mają rozbieżne drzewa (60 plików) i historie (nexus HEAD `5ecd8e5` nieznany na serwerze, serwer 2 zatwierdzenia za lokalnym `origin/main`; push `HEAD:main` mógłby zostać odrzucony). Dotyczy 9 miejsc nexusa, w tym 5 sesji właściciela | uzgodnić klony, włączyć publikację z kontem do push, sprawdzić `wdroz` na nexusie |
| 3 | **priorytet „blokuje commit lub działanie”** | L | Treść instrukcji (`danaco-system-prompt-config`: `instrukcja.md` 18+ plików, `wspolne/*.md`, dopiski) nie jest edytowalna z panelu; `dopisek_wlasciciela` bez pozycji. Wymóg właściciela: „treść zapisywana z interfejsu” | edytor plików Markdown w miejscu + podgląd składania + zapis tą samą drogą (podgląd, okno, git, `zloz`), rozszerzenie `plik_dozwolony` o `danaco-system-prompt-config` |
| 4 | **priorytet „blokuje commit lub działanie”** | L | Pozostałe dwa repozytoria poza panelem: `danaco-mcp-config` (`serwery.tsv`, przydziały, nazwa katalogu vs README) i `danaco-serwer-config` (polityka serwera `managed/*/managed-settings.json`, hooki, zasady, ustawienia diagnostyki) | rozszerzyć zakres zapisu o dozwolone pliki z oceną ryzyka „wysokie”; osobna decyzja, które pliki wolno ruszać |
| 5 | **priorytet „blokuje commit lub działanie”** | S–M | Funkcja niewydana (produkcja `366f9bf`; 151 zatwierdzeń ponad); dokumentacja, katalog, generator, wykaz i schemat (`dokumentacja/danaco-code-cli-config/`, `diagnostic-config/wykaz-*.json`) nie są w git | zatwierdzić dokumenty, po punktach 1–2 `danaco-diagnostic-wydanie wydaj` |
| 6 | priorytet „do naprawy przed fazą 4” | S | Wartości startowe będące opisem lub szablonem: `flaga:--name` (tekst „domyslnie: …”), `CLAUDE_CODE_PROJECT_DIR_NAME`, `CLAUDE_CODE_TMPDIR`, `CLAUDE_CONFIG_DIR` | w generatorze ustawić `null` (albo panel podstawia szablon i odrzuca `<…>`) |
| 7 | priorytet „do naprawy przed fazą 4” | M | Brakujące pozycje katalogu: `instrukcja.json:dopisek_wlasciciela`, `flagi.json:usun_z_aplikacji`, `zmienne.json:usun`, `skille.json:agenci_wbudowani`, `miejsce.json:opis`, `izolacja.*` (osobno z ochroną `ukryj_polityke_anthropic`), 3 zmienne `DANACO_*` | dopisać do generatora (grupa „Zmienne Danaco”), uzgodnić z walidatorem 2e61e2b8 |
| 8 | priorytet „do naprawy przed fazą 4” | S–M | Stary edytor zapisuje `limity.kroki`/`agenci.rownolegle` zamiast `tury`/`podagenci_rownolegle`; pola starego edytora (np. `uprawnienia`, `narzedzia`, `tresc`) w nowym układzie kończą odmową | przepisać `SCHEMAT` albo ukryć stary edytor dla nowego układu; zweryfikować hipotezę |
| 9 | priorytet „do naprawy przed fazą 4” | M | Brak tworzenia/usuwania miejsca z szablonu i edycji szablonów oraz `kontrola-kont/` — „dla każdego projektu i konta” | akcja „załóż miejsce z szablonu” (9 plików) i usuwanie do kosza |
| 10 | priorytet „do naprawy przed fazą 4” | S | Tytuł grupy „Tryby silnika” (`code-cli.json:76`) — słowo „silnik” w interfejsie | zmienić tytuł w `buduj-strone-wyboru.py:28` na „Tryby Code CLI”, wygenerować i zainstalować katalog na obu serwerach |
| 11 | priorytet „do naprawy przed fazą 4” | S | 5 miejsc z `ukryj_polityke_anthropic:false`, 2 aplikacje bez `disableAutoMode` bez sprawdzonego uzasadnienia (`console/kanal-glowny`, `pilot/hub-eadmin-strumien`) | potwierdzić z właścicielem, że to zamierzone; dopisać do `roznice-ze-startem.md` |
| 12 | priorytet „do naprawy przed fazą 4” | S | Rozbieżne wartości startowe narzędzi (`CronCreate`, `CronList`, `ListAgents`, `PowerShell`, `ReportFindings` start `true`, miejsca `false`) i `PostToolUseFailure` wdrożony mimo `do_decyzji` | ustawić start zgodny z decyzją albo oznaczyć pozycje; zdecydować o 7 pozycjach `do_decyzji` |
| 13 | priorytet „do naprawy przed fazą 4” | M | 42 wybory „własna” bez wartości (tylko uwaga „ustawiane z interfejsu”) nie mają startu ani filtra | filtr „czeka na Twoją wartość” w sekcji Code CLI |
| 14 | priorytet „do naprawy przed fazą 4” | S–M | Powody blokad z żargonem (44/61) i ogólne powody 92 pozycji bez `powod` w katalogu; brak odnośnika do pola źródłowego dla pozycji wyliczanych | przepisać powody prostym językiem, dodać `powod` w katalogu dla wyliczanych i `ustawia_silnik`, odnośnik „przejdź do pola” |
| 15 | priorytet „porządek” | S | 65 pozycji pod 14 wspólnymi ścieżkami (duplikaty `pole_profilu:*`/`pole_miejsca:*`) mogą się nadpisywać w jednym podglądzie | ostrzeżenie w podglądzie albo ukrycie duplikatów |
| 16 | priorytet „porządek” | S | Przycisk „Zastosuj wszystkie wartości startowe” (dziś tylko po jednej pozycji) i podgląd `roznice-ze-startem.md` w panelu | dodać zbiorczą akcję i link do dokumentu |
| 17 | priorytet „porządek” | S | Drobne: nieaktualny komentarz `config_katalog.py:3`, 7 błędnych `sciezka_polityki` w katalogu, liczba miejsc serwera (18, nie 17) w dokumentach, zapasowy `opcje/silnik.json` po rozstrzygnięciu nazw, brak `diagnostic-aplikacja` | porządki w dokumentacji i generatorze |
