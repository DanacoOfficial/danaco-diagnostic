<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plan audytu, naprawy i zakończenia — konfiguracja Code CLI (workflow 8 agentów)

Stan: 2026-10-11, sesja koordynatora 16aa8826. Podstawa: polecenie właściciela z 11.10 (unieważnia poprzednie) — audyt,
plan naprawczy i jego pełne wykonanie, uzupełnienie braków, weryfikacja, obowiązkowe debugowanie przez czytanie, zamknięcie
wydania, krótki raport. Materiały wejściowe: `audyt-2026-10-11/` (rejestr decyzji, audyt stanu, audyt panelu, lista fazy 4,
rejestr błędów, wiadomości właściciela).

## 0. Zasada nadrzędna

Rejestr decyzji właściciela (`audyt-2026-10-11/rejestr-decyzji.md`, D-01…D-154) jest **niezmiennym ograniczeniem**. Każde zadanie
w tym planie ma pole „Decyzje” — numery decyzji, z którymi jest zgodne. Zadanie sprzeczne z decyzją jest odrzucane albo
zastępowane wariantem zgodnym. Tam, gdzie rejestr ma sprawę otwartą, obowiązuje interpretacja z sekcji 3 (zgodna z rejestrem),
odnotowana w raporcie końcowym. Jedyna sprawa wymagająca odpowiedzi właściciela: zgoda na dokładną listę usunięć fazy 4 (D-120).

## 1. Schemat (D-46)

```
WORKFLOW (koordynator 16aa8826 uruchamia; agenci = osobne procesy Code CLI, bez podagentów)
│
├─ A1 AUDYT (równolegle, tylko odczyt)
│   ├─ W1 Opus 4-8   konfiguracja miejsc + katalog zmiennych vs rejestr
│   ├─ W2 Sonnet 5-5 serwery: usługi, powiązania (45+), jednostki, klony git, magazyn
│   ├─ W3 Sonnet 5-5 panel: istniejąca sekcja Code CLI vs kontrakt i rejestr
│   ├─ W4 Opus 4-8   panel: braki funkcji (instrukcje, MCP, polityka, nowe miejsce)
│   ├─ W5 Opus 4-8   kod Code CLI: składanie, walidator, nakładka, hooki, straże
│   ├─ W6 Sonnet 5-5 projekty aplikacji: lex, lex-pl, e-kancelaria, nexus, pilot, lynx, console
│   └─ W7 Sonnet 5-5 dokumentacja, README, rejestr błędów, procesy
│        ↓ raporty A1 → koordynator scala „Plan naprawczy” (sekcja 6) + pytanie o fazę 4
├─ A2 REALIZACJA (równolegle według własności plików, sekcja 5)
│   W1 dane konfiguracji · W2 infrastruktura + faza 4 · W3 panel-poprawki · W4 panel-nowe edytory
│   W5 Code CLI + hooki · W6 aplikacje + dokumentacja projektów · W7 dokumentacja danaco-config
├─ B1 WERYFIKACJA ─ V1 Opus 5-5 (jedyny weryfikator): wykonanie vs plan vs rejestr → lista usterek
│        ↓ usterki → właściciele plików poprawiają (wznowienie ich sesji)
├─ B2 DEBUGOWANIE (obowiązkowe, tylko czytanie i poprawianie, bez testów i narzędzi sprawdzających)
│   ├─ W7 Sonnet 5-5 czyta zmiany W1, W2, W5 · poprawia
│   └─ W1 Opus 4-8   czyta zmiany W3, W4, W6, W7 · poprawia
└─ C ZAMKNIĘCIE ─ V1 Opus 5-5: przegląd poprawek B2 → jedyny przebieg testów (narzędzie wydań panelu)
                  → jeden commit danaco-config na obu serwerach + push → wydanie panelu → raport końcowy

KONFIGURACJA (stan docelowy, D-14/D-15/D-16)
danaco-config/
├─ danaco-code-cli-config/
│   ├─ danaco-<projekt>-config/<miejsce>/  miejsce, zmienne, ustawienia, flagi, narzedzia, hooki, skille, instrukcja (+polityka)
│   ├─ kontrola-kont/<serwer>.json         (D-18)
│   ├─ szablony/  opcje/code-cli.json  code-cli/ (składanie, walidator, nakładka)  managed/<serwer>/
├─ danaco-system-prompt-config/<projekt>/<miejsce>/instrukcja.md, wspolne/
├─ danaco-mcp-programs-config/   (dziś danaco-mcp-config → zmiana nazwy, D-21)
└─ danaco-server-config/         hooki, straże, systemd, AppArmor, deploy
            ▲ wszystko zapisywane z panelu Danaco Diagnostic → zakładka Danaco Config (D-15, D-44, D-45)
```

## 2. Ograniczenia workflow (polecenie właściciela, obowiązkowe)

| Ograniczenie | Realizacja |
|---|---|
| Najwyżej 8 agentów, dokładnie jeden weryfikator | W1–W7 (wykonawcy) + V1 (weryfikator). Kolejne etapy = wznowienie tej samej sesji (`--resume <id>`), nie nowy agent |
| Modele | W1, W4, W5: `claude-opus-4-8`; W2, W3, W6, W7: `claude-sonnet-5-5`; V1: `claude-opus-5-5` |
| Effort | `--effort medium` dla wszystkich |
| Agenci nie powołują podagentów | `--disallowedTools Agent,Workflow`; zakaz w poleceniu każdego agenta (zgodne z D-99) |
| Testy najwyżej raz, przed commitem | jedyny przebieg: etap C, narzędzie wydań panelu (sekcja 3, I-19). Nikt inny nie uruchamia testów |
| Debugowanie bez testów i narzędzi sprawdzających | B2: wyłącznie czytanie kodu/plików i poprawki ręczne |

**ZMIANA 11.10 16:35 (limit konta):** pierwsze uruchomienie A1 (16:29–16:33) padło na limicie tygodniowym konta modelu
konta admin (`seven_day`, `out_of_credits`, odnowienie 17.10 06:00 UTC) — żaden agent nie wykonał pracy. Od tej chwili:
W1–W7 = podagenci sesji koordynatora (konto aplikacji właściciela), wszyscy `claude-sonnet-5-5` (wymuszenie miejsca, D-66;
Sonnet 5-5 jest dozwolonym modelem wykonawcy), effort medium, bez podagentów drugiego poziomu (`MAX_SUBAGENT_SPAWN_DEPTH=1`),
kolejne etapy przez wznowienie tego samego podagenta. V1 (jedyny weryfikator, Opus 5-5) = sesja koordynatora 16aa8826
(model `claude-opus-5-5`) — etapy B1 i C. Opus 4-8 nie jest dostępny bez innego konta; odnotowane w raporcie.

**Uruchomienie agenta — pierwotny mechanizm (niedostępny do 17.10)** (koordynator; danaco-server, konto admin, miejsce `wlasciciel/admin-terminal` przez nakładkę):
`ssh admin@danaco-server 'cd <katalog> && claude -p --session-id <id> --model <model> --effort medium --disallowedTools Agent,Workflow --output-format json < <plik-polecenia>'`;
kolejny etap: `claude -p --resume <id> …`. Identyfikatory: `audyt-2026-10-11/identyfikatory-agentow.txt` (sesje odblokowane
hasłem przez właściciela 11.10). Model podagentów (`CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1`, D-66) nie jest zmieniany —
agenci workflow są procesami głównymi, nie podagentami (I-02).

**Wspólne zasady w poleceniu każdego agenta** (D-92, D-84/D-85, D-03, D-04, D-27, D-80, D-90, D-110–D-117):
1. Kasowanie tylko przez `rm` kosza (`/danaco-server/danaco-services/trash-fs/app/bin/rm`; na nexusie nakładka kosza z PATH konta); `sudo rm` tylko pozycje fazy 4 po zgodzie właściciela.
2. Bez commitów w `danaco-config` i bez push, bez wydań (commit i wydanie wyłącznie V1 w etapie C). Bez testów.
3. Pliki edytowane pojedynczo (Edit/Write), bez pętli zapisujących; generatory piszą na stdout.
4. Słowo „silnik” zakazane w nowych tekstach i identyfikatorach — „Code CLI”; istniejących nazw katalogów i plików nie zmieniać (wyjątek: D-21).
5. Sekrety: tylko ścieżki w `/etc/danaco/secrets`, wartości nigdy na ekran; żadnych dowiązań do sekretów.
6. Nie przywracać usuniętych plików (D-80). Wspólnych plików nie nadpisywać w całości.
7. Pliki roota: przez `ssh admin@<serwer> 'sudo -n …'`. Każdy nowy plik/katalog dopisany do `README.md` katalogu (standard katalogów).
8. Kontrola prawdziwą drogą (D-94): `danaco-code-cli zloz <miejsce>` (próba `system/init`, sama cofa przy niezgodności) i `systemctl is-active` — to wdrożenie, nie test; dozwolone w A2, zabronione w B2.
9. Raport do `audyt-2026-10-11/raporty-agentow/<agent>-<etap>.md`: co zrobiono (plik, pole, wartość), numery decyzji, czego nie zrobiono i dlaczego. Każde stwierdzenie z etykietą dowodu: [prawdziwa droga], [z kodu], [hipoteza], [niesprawdzone] (R-22, R-04).
10. Binarka i ścieżki startu (`code-cli/wersje/*`, `ccd-cli`, `~/.local/bin/claude`, `bin/claude-*`, nakładka sesji właściciela) — bez zmian; nakładka usług to nowy plik (R-01, D-76).
11. Odmowa straży albo trybu = stop i wpis w raporcie; zakaz obchodzenia (zmienne w ścieżkach, przepisywanie pod wzorce hooków) (R-05, D-83).
12. Jedna droga zapisu: repozytorium → skrypt wdrożenia (`danaco-config-wdroz --sprawdz` = 0 różnic po wdrożeniu); żadnych ręcznych zmian w `/etc`, jednostkach, AppArmor (R-07).
13. Restarty usług produkcyjnych (Console po zmianie nazwy MCP, usługi po drop-inach nakładki) — przygotowane w A2, wykonane dopiero w oknie etapu C na polecenie V1 (R-18, D-11).
14. Lista plików nieśledzonych i zmienionych w każdym raporcie A2 (R-08).

## 3. Interpretacje spraw otwartych (zgodne z rejestrem; odnotowane w raporcie)

| ID | Sprawa | Interpretacja przyjęta w planie | Podstawa |
|---|---|---|---|
| I-01 | Narzędzia wbudowane (D-130) | Obowiązuje późniejszy, szczegółowy wybór z 13:34 i zasada „wszystko z panelu”; stan miejsc bez zmian, każda pozycja ustawialna z panelu | D-44, D-45, D-58 |
| I-02 | Model podagentów (D-131) | `FORCE=1` + Sonnet 5-5 zostaje (decyzja 15:10); panel umożliwia zmianę (D-66 „wybieralne”) — W3 sprawdza edytowalność | D-66, D-107 |
| I-03 | `Workflow` (D-132, D-139) | Blokada „zabronione” w katalogu to zalecenie agenta, sprzeczne z D-44/D-45 → pozycja edytowalna z panelu; wartości startowe bez zmian (wyłączone); zakaz agentów drugiego poziomu (D-99) zostaje | D-44, D-45, D-99, D-109 |
| I-04 | Katalog `opcje/` (D-133) | Bez zmiany nazwy (D-04, najnowsza); `opcje/silnik.json` usunięty po usunięciu zapasu z kodu (zapas był „przejściowy”, D-06); `przydzialy/` i `profile/` w fazie 4 | D-04, D-06, D-49 |
| I-05 | Binarka (D-134) | Bez zmian | D-76 |
| I-06 | Nazwy (D-151, D-143) | Żadnych zmian istniejących nazw (`lex-pl/silnik`, `danaco-code-cli-config`, `config-code-cli`…); wyjątek: `danaco-mcp-config` → `danaco-mcp-programs-config`, bo tę nazwę wskazał właściciel | D-04, D-05, D-21 |
| I-07 | Polityka `/etc/claude-code` (D-135) | Bez zmian | D-124 (stan) |
| I-08 | E-kancelaria, lex, Nexus — D-136…D-140, D-142 | Stan bez zmian (brak decyzji); miejsca istnieją i są ustawialne z panelu | D-44 |
| I-09 | Luka straży konfiguracji (D-141) | Naprawić lukę (ścieżka w zmiennej powłoki); blokady po złych hasłach nie dodawać | D-83 |
| I-10 | Pod-profil AppArmor (D-145) | Bez zmian; zniknie przy restarcie | — |
| I-11 | Nowy katalog, „Piaskownica sesji” (D-146, D-147) | Bez zmian | brak decyzji |
| I-12 | Wartości startowe, 7 „do decyzji”, hooki (D-148, D-64, D-56, D-60) | Wypełnić starty propozycjami z `podzial-pracy.md` (D-47 „wypełnij wszystko”), poza pozycjami, których próba nie przejdzie (wtedy brak wartości + wpis w `roznice-ze-startem.md`); zaprojektować i wdrożyć hooki `PermissionRequest` (automatyczna zgoda), `CwdChanged` (kontrola katalogu sesji), `PostToolUseFailure` (`danaco-jednokrotne-testy-hook`); `--forward-subagent-text` i `CLAUDE_CODE_COORDINATOR_EXTRA_TOOLS` jako pozycje ustawialne | D-47, D-56, D-60 |
| I-13 | Kontakt z właścicielem (D-91), faza 4 (D-120) | Polecenie 11.10 „bez zatwierdzeń, bez przerw”: workflow nie pyta. Usunięcia fazy 4 wymagają zgody na dokładną listę (D-120) — każde wykonanie bez niej narusza decyzję, więc faza 4 jest **wstrzymana** (pkt 5 polecenia); W2 przygotowuje gotową listę i kolejność, raport końcowy ją przedstawia | D-91, D-120 |
| I-14 | Zakres audytu (D-152) | Wywołania Code CLI w e-kancelarii i LEX wchodzą; dane LEX — nie | D-17, D-22, D-96 |
| I-15 | Kontrola nakładki, `/haslo` (D-153) | Nakładka sprawdzona na obu serwerach 11.10; `/haslo` w czacie — po stronie właściciela, poza workflow | D-83 |
| I-16 | Podpis e-mail i nazwa (D-35) | Pozycje w katalogu i panelu (atrybucja commit/PR z wartością startową „Danaco Code CLI” / `support@danaco-group.pl`), żadnych wpisów na stałe w kodzie | D-35, D-70 |
| I-17 | Usunięte skille w klonie danaco-server (526 usunięć, 9 skilli w `/etc/claude-code/.claude/skills`) | Zamierzone (D-80 „nie przywracać”, D-78 polecenia trybów nie dla modelu) — wchodzą do commitu; audyt stanu (P1) skorygowany | D-78, D-80 |
| I-18 | Usługi wołające binarkę wprost | Przepięcie na złożone miejsca bez wydań aplikacji: nakładka usług w `code-cli` + drop-iny systemd; gdy niezbędna zmiana kodu aplikacji — gałąź bez wydania, w raporcie | D-12, D-14, D-110 |
| I-19 | Testy i wydanie panelu | Jedno wydanie programu diagnostic robi sesja d606bd24 (uzgodnienie 11.10); ten workflow przekazuje czoło gałęzi i nie uruchamia żadnych testów | polecenie 11.10, D-104, D-110, D-112 |
| I-20 | Effort | `medium` (polecenie 11.10) zastępuje `high` (D-106) w tym workflow | polecenie 11.10 |
| I-21 | Czynności w terminalu właściciela | Plan ich nie wymaga (odblokowania wykonane) | D-82 |

## 4. Etap A1 — audyt (tylko odczyt; równolegle W1–W7)

Każdy audytor zaczyna od przeczytania `rejestr-decyzji.md`, `schemat-konfiguracji-miejsca.md`, `podzial-pracy.md`, obu przekazań
i swojego materiału wejściowego. Wynik: `raporty-agentow/<agent>-A1.md` — tabela `ID (A-<agent>-nn) | ustalenie | dowód | decyzja
naruszona/dotyczy | proponowana naprawa | zgodność z rejestrem (tak / wariant)`.

| Zadanie | Agent | Zakres i kryteria |
|---|---|---|
| A1-1 | W1 Opus 4-8 | Wszystkie miejsca `danaco-*-config/*` na obu serwerach (pliki vs schemat, wartości vs WYB/D-51…D-66, zasada migracji D-63, `roznice-ze-startem.md`), `kontrola-kont/`, `szablony/`, `managed/`, `danaco-system-prompt-config` (instrukcje vs D-37/D-38/D-81), katalog `opcje/code-cli.json` + generator + wykaz (pokrycie 1178, blokady i ich zgodność z rejestrem — m.in. `Workflow`, starty nie-wartości `--name`/`CLAUDE_CODE_TMPDIR`/…, brak `DANACO_*`, tytuł „Tryby silnika”, żargon w 61 powodach, D-35) |
| A1-2 | W2 Sonnet 5-5 | Wszystkie powiązania z Code CLI (D-12, „ponad 45”): jednostki, drop-iny, PATH, crony, `/usr/local/{s,}bin`, sesje kont; magazyn (`przypiecia.json`, dowiązania), `/usr/local/bin/claude`; klony `danaco-config` (różnice plik po pliku, historia, origin); `danaco-nexus-kontrola.service` (failed); `danaco-mcp-config` (D-21, manifest); publikacja panelu na nexusa; lista fazy 4 (aktualizacja `faza-4-lista.md`); skutki commitu usunięć skilli (I-17) na danaco-nexus — czy coś (hooki, `managed/danaco-nexus/`, manifest, drop-iny) odwołuje się do usuwanych plików |
| A1-3 | W3 Sonnet 5-5 | Panel — istniejąca sekcja Code CLI (`config_*`, komponent `config-code-cli`, kontrakt): poprawność zapisów obu układów, blokady, `izolacja.ukryj_polityke_anthropic` (stary edytor pozwala wyłączyć; 5 miejsc z `false` — czy to usługi, czy błąd), pola `limity.tury`/`podagenci_rownolegle` w starym edytorze, pozycje plików pomijane przez panel (`usun_z_aplikacji`, `zmienne.usun`, `agenci_wbudowani`, `opis`), D-48 (bez wpisywania potwierdzeń) |
| A1-4 | W4 Opus 4-8 | Panel — braki funkcji wobec D-15/D-33/D-37/D-38/D-45: edycja treści instrukcji (`danaco-system-prompt-config`, `dopisek_wlasciciela`), przydział MCP i programów (`danaco-mcp-config`), polityka zarządzana serwera (`managed/<serwer>/`), zakładanie miejsca z szablonu, publikacja zmian na danaco-nexus (sekcja `danaco_config` ustawień), historia i cofanie dla nowych edytorów. Projekt rozwiązania (pliki, trasy, komponenty) zgodny ze standardem interfejsu |
| A1-5 | W5 Opus 4-8 | Kod `danaco-code-cli-config/code-cli/` (składanie, walidator, `profile_config.py` z zapasem `silnik.json`, `kontrola_kont.py`, nakładka, `przekaznik_sesji.py`), `danaco-code-cli`, hooki i straże `danaco-server-config` (luka D-141, hook `danaco-praca-hook`), wyciek `code-cli-test-*` i `__pycache__` (B8), sposób przepięcia usług na złożone miejsca (I-18) — projekt nakładki usług |
| A1-6 | W6 Sonnet 5-5 | Kod projektów, które wołają Code CLI: lex (`asystent.py`), lex-pl (`petla.py` `PROGRAM_CLAUDE`), e-kancelaria (`serwer.py:971`, `alarm_ekancelaria.py:44`, gałąź `funkcja-code-cli-miejsce`), Nexus 1.0 (`NEXUS_CLAUDE_BIN`, `nexus-cli.sh:87`, `config.py`), pilot (`mcp-eadmin.json:18`, hub), lynx-ai, console (`programy-konsoli.json`, PATH): jak przejść na miejsca bez wydań, co wymaga kodu |
| A1-7 | W7 Sonnet 5-5 | Dokumentacja i porządek: README (standard katalogów) we wszystkich dotkniętych katalogach, `code-cli-config/README.md`, wykazy `/usr/local/{s,}bin`, `/etc/systemd/system`; dokumenty w `dokumentacja/danaco-code-cli-config/` (aktualność, „silnik” w tekstach); rejestr błędów (`audyt-2026-10-11/rejestr-bledow.md`) — uzupełnienie i reguły procesu |

**Warunek przejścia A1 → A2 (koordynator):** scalenie raportów w tabelę „Plan naprawczy” (sekcja 6: ID N-nn, zadanie, właściciel, decyzje),
odrzucenie lub zamiana pozycji sprzecznych z rejestrem, ostateczna lista fazy 4 → jedno pytanie do właściciela (zgoda na
listę). A2 rusza bez czekania na odpowiedź; faza 4 czeka.

## 5. Etap A2 — realizacja (własność plików; brak nakładania się)

| Agent | Model | Własność (tylko ten agent zmienia) | Zakres zadań (szczegóły: plan naprawczy N-nn) |
|---|---|---|---|
| W1 | Opus 4-8 | `danaco-code-cli-config/{danaco-*-config,kontrola-kont,szablony,managed,opcje}`, `danaco-system-prompt-config`, repo danaco-diagnostic: `diagnostic-config/code-cli-config-index.json`, `dokumentacja/danaco-code-cli-config/zrodla/` | katalog: `Workflow` edytowalne (I-03), starty-wartości, pozycje `DANACO_*` i pól plików pomijanych, atrybucja jako pozycje (I-16), proste powody blokad (D-90), tytuły grup bez „silnik”; starty 7 „do decyzji” i hooków (I-12); generacja na stdout i instalacja na obu serwerach (identyczna suma); dane miejsc: niezgodności z WYB, `lex-pl/silnik` zgodny między klonami; `zloz` każdego dotkniętego miejsca |
| W2 | Sonnet 5-5 | `danaco-server-config/{systemd,deploy,apparmor,accounts}` (bez `guards`, `hooks`), `/etc` przez `danaco-config-wdroz`, `danaco-mcp-config` | PATH usług i kont na `code-cli/bin`; drop-iny usług na nakładkę usług (po W5); `danaco-nexus-kontrola` (ścieżka sekretów, D-27); zmiana nazwy MCP (D-21) z restartem 3 usług Console i odwołaniami; manifest nexus/server; włączenie publikacji panelu na nexusa w ustawieniach Diagnostic (plik ustawień środowiska — uzgodnione z W4); uzgodnienie klonów (drzewa robocze identyczne, nexus bez rozjazdu z origin) — **bez commitu**; faza 4 po zgodzie właściciela, w kolejności z `faza-4-lista.md` (W2/W3) |
| W3 | Sonnet 5-5 | worktree `silnik-panel`: `config_katalog.py`, `config_zmiany.py`, `config_nakladka.py`, `config_historia.py`, `config_zgodnosc.py`, `config_raport.py`, komponent `config-code-cli/` | poprawki z A1-3: usunięcie zapasu `opcje/silnik.json` z `config_katalog.py`, ochrona `izolacja.*` w starym edytorze, pola nowego układu w starym edytorze, pozycje pomijane, kolumna `utworzone` w historii, komunikaty prostym językiem; README modułów |
| W4 | Opus 4-8 | worktree `silnik-panel`: nowe moduły i komponenty, `serwer.py`, `config_zapis.py`, `config_akcje.py`, `config_rejestr.py`, `config_git.py`, `szablon/index.html` (tylko wpisy montujące) | edytory: treść instrukcji, przydział MCP/programów, polityka serwera, nowe miejsce z szablonu; zapis → `zloz` → przy niezgodności cofnięcie; historia i cofanie; publikacja na nexusa; zmiany potrzebne W3 w plikach W4 — przez koordynatora |
| W5 | Opus 4-8 | `danaco-code-cli-config/code-cli/`, `/usr/local/sbin/danaco-code-cli` (źródło), `danaco-server-config/{guards,hooks}` | nakładka usług (wybór miejsca usługi, scalanie flag aplikacji, bez dziedziczenia), usunięcie zapasu `silnik.json` z walidatora, hooki I-12, luka straży (I-09), przyczyna wycieku `code-cli-test-*`/`__pycache__`, usunięcie reguły AppArmor uruchamiacza razem z fazą 4 (plik AppArmor należy do W2 — zmiana zlecana W2) |
| W6 | Sonnet 5-5 | repozytoria projektów (lex, lex-pl, e-kancelaria, nexus, pilot, lynx, console) — tylko gałęzie robocze i pliki konfiguracji środowisk | przepięcie usług na miejsca tam, gdzie wymaga to kodu lub `.env` (bez wydań, I-18); `mcp-eadmin.json:18`, `serwer.py:971`, `alarm_ekancelaria.py:44`, `nexus-cli.sh:87` (we współpracy z W2), `programy-konsoli.json` → miejsce w nowym układzie (bez zmiany treści przydziału) |
| W7 | Sonnet 5-5 | README i dokumenty: `danaco-code-cli-config/README.md` i README podkatalogów, `dokumentacja/danaco-code-cli-config/*.md` (bez planu), wykazy README `/usr/local/{s,}bin`, `/etc/systemd/system` (przez repozytorium) | aktualizacja dokumentacji do stanu po A2, „Code CLI” zamiast „silnik” w tekstach (nazwy plików bez zmian), README brakujące (`opcje/`, `danaco-e-kancelaria-config/`), schemat graficzny w dokumentacji (D-46), rejestr błędów — wersja końcowa |

**Kolejność zależności w A2:** W5 (nakładka usług) → W2 (drop-iny usług) → W6 (zmiany w aplikacjach, jeśli potrzebne).
W1 (katalog) → W3/W4 (panel czyta katalog). Faza 4 (W2) — ostatnia, po zgodzie, po przepięciu wszystkich powiązań (D-13, D-123).

## 6. Plan naprawczy (wypełnia koordynator po A1)

Tabela `N-nn | źródło (A-…) | zadanie | agent | decyzje | warunek | stan`. Pozycje odrzucone jako sprzeczne z rejestrem —
osobna tabela z powodem. Plik: `audyt-2026-10-11/plan-naprawczy.md`.

## 7. Etap B1 — weryfikacja (V1 Opus 5-5, jedyny weryfikator)

Wejście: plan, plan naprawczy, rejestr decyzji, raporty A2, `git diff` (danaco-config obu serwerów, worktree panelu, gałęzie
projektów), stan usług. Sprawdza każdą pozycję N-nn: wykonana / częściowo / nie; zgodność z każdą decyzją wskazaną w pozycji;
zmiany spoza planu; naruszenia zasad z sekcji 2 (testy, commity, podagenci, kasowanie, nazwy). Kontrola prawdziwą drogą
(D-94): `danaco-code-cli zloz --sprawdz` wszystkich miejsc, `systemctl is-active` usług, `polecenie.json` złożonych miejsc,
żywe wywołanie jednej sesji terminalowej przez nakładkę. Wynik: `raporty-agentow/V1-B1.md` z listą usterek U-nn (właściciel
pliku). Usterki poprawiają właściciele (wznowienie ich sesji), V1 zatwierdza poprawki czytaniem.

## 8. Etap B2 — debugowanie (obowiązkowe, także po pozytywnym B1)

Wyłącznie czytanie i poprawianie, bez testów, `zloz`, skryptów sprawdzających i lintów. W7 czyta linia po linii zmiany W1,
W2, W5; W1 czyta zmiany W3, W4, W6, W7. Szukają luk, braków, niespójności (z rejestrem, schematem, między plikami, między
serwerami, w dokumentacji). Poprawki w cudzych plikach — tylko w zakresie znalezionej usterki, z wpisem w raporcie
`raporty-agentow/<agent>-B2.md` (co znaleziono, gdzie, co poprawiono, decyzja). Wyjątek od własności plików w B2: W7 i W1
pracują na rozłącznych zbiorach, więc nie nakładają się.

## 9. Etap C — zamknięcie wydania (V1 Opus 5-5)

1. Przegląd poprawek B2 czytaniem; zgodność klonów `danaco-config` (drzewa identyczne na obu serwerach).
2. Panel: jeden commit zmian A2/B1/B2 w gałęzi `funkcja-silnik-panel` (bez push, bez wydania). Czoło gałęzi wpisane do
   `/danaco-server/danaco-projects/danaco-diagnostic/docs/gotowe-do-scalenia.md` — jedno wydanie programu diagnostic robi
   weryfikator sesji d606bd24 (uzgodnienie 11.10, D-104, D-110, D-112: jedno wydanie). Ten workflow **nie uruchamia testów
   wcale** (limit „najwyżej raz” spełniony; I-19 zastąpione).
3. `danaco-config`: jeden commit na danaco-server (całość, w tym usunięcia I-17), push na `origin`; danaco-nexus: ten sam stan
   (pobranie commitu; drzewo robocze identyczne) — D-116, D-117, D-08.
3a. Okno restartów (W2 wznowiony na polecenie V1): restart usług z przygotowanymi drop-inami i zmianą nazwy MCP, po jednej
   usłudze, `systemctl is-active` po każdej; przy błędzie natychmiastowy powrót drop-inu i alarm w raporcie.
4. Kontrola po wydaniu: `zloz --sprawdz` wszystkich miejsc, usługi aktywne, panel produkcji czyta nowy układ, zapis próbny
   z panelu nie jest wykonywany (bez zmian na żywo); przy błędzie produkcji — `danaco-diagnostic-wydanie cofnij` i alarm (D-115).
5. Raport końcowy (sekcja 10) do `audyt-2026-10-11/raport-koncowy.md`.

## 10. Raport końcowy — zawartość

Krótko i precyzyjnie: (1) znalezione błędy i braki (rejestr błędów + A1); (2) wykonane naprawy z numerami decyzji, z którymi są
zgodne; (3) pozycje odrzucone jako sprzeczne z rejestrem; (4) interpretacje I-01…I-21; (5) wynik weryfikacji B1; (6) ustalenia
B2 (co znaleziono, co poprawiono); (7) wynik jedynego przebiegu testów i wydania; (8) czego nie zrobiono i dlaczego (np. faza 4
bez zgody, zmiany kodu aplikacji bez wydania).
