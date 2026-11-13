# Plan audytu, naprawy i zakończenia — konfiguracja Code CLI (workflow 8 agentów)

Stan: 2026-10-11, sesja koordynatora 16aa8826. Podstawa: polecenie właściciela z 11.10 (unieważnia poprzednie) — audyt,
plan naprawczy i jego pełne wykonanie, uzupełnienie braków, weryfikacja, obowiązkowe debugowanie przez czytanie, zamknięcie
wydania, krótki raport. Materiały wejściowe: `audyt-2026-10-11/` (rejestr decyzji, audyt stanu, audyt panelu, lista fazy 4,
rejestr błędów, wiadomości właściciela).

## 0. Zasada nadrzędna

Rejestr decyzji właściciela (`audyt-2026-10-11/rejestr-decyzji.md`, 154 decyzje) jest **niezmiennym ograniczeniem**. Każde zadanie
w tym planie ma pole „Decyzje” — numery decyzji, z którymi jest zgodne. Zadanie sprzeczne z decyzją jest odrzucane albo
zastępowane wariantem zgodnym. Tam, gdzie rejestr ma sprawę otwartą, obowiązuje interpretacja z sekcji 3 (zgodna z rejestrem),
odnotowana w raporcie końcowym. Jedyna sprawa wymagająca odpowiedzi właściciela: zgoda na dokładną listę usunięć fazy 4 (decyzja: usunięcie Claude Code dopiero po zgodzie na dokładną listę).

## 1. Schemat (decyzja: plan jako schemat graficzny markdown)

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
│        ↓ raporty audytu → koordynator scala „Plan naprawczy” (sekcja 6) + pytanie o fazę 4
├─ A2 REALIZACJA (równolegle według własności plików, sekcja 5)
│   W1 dane konfiguracji · W2 infrastruktura + faza 4 · W3 panel-poprawki · W4 panel-nowe edytory
│   W5 Code CLI + hooki · W6 aplikacje + dokumentacja projektów · W7 dokumentacja danaco-config
├─ B1 WERYFIKACJA ─ V1 Opus 5-5 (jedyny weryfikator): wykonanie vs plan vs rejestr → lista usterek
│        ↓ usterki → właściciele plików poprawiają (wznowienie ich sesji)
├─ B2 DEBUGOWANIE (obowiązkowe, tylko czytanie i poprawianie, bez testów i narzędzi sprawdzających)
│   ├─ agent dokumentacji (Sonnet 5-5) czyta zmiany agentów danych konfiguracji, infrastruktury oraz kodu Code CLI i hooków · poprawia
│   └─ agent danych konfiguracji (Opus 4-8) czyta zmiany agentów poprawek panelu, nowych edytorów panelu, aplikacji i dokumentacji · poprawia
└─ C ZAMKNIĘCIE ─ weryfikator (Opus 5-5): przegląd poprawek z debugowania → jedyny przebieg testów (narzędzie wydań panelu)
                  → jeden commit danaco-config na obu serwerach + push → wydanie panelu → raport końcowy

KONFIGURACJA (stan docelowy wg decyzji o źródle konfiguracji sesji, o układzie repozytorium ze źródłem prawdy w Diagnostic i o układzie `danaco-<projekt>-config/<miejsce>/`)
danaco-config/
├─ danaco-code-cli-config/
│   ├─ danaco-<projekt>-config/<miejsce>/  miejsce, zmienne, ustawienia, flagi, narzedzia, hooki, skille, instrukcja (+polityka)
│   ├─ kontrola-kont/<serwer>.json         (decyzja: kontrola kont poza konfiguracjami modelu)
│   ├─ szablony/  opcje/code-cli.json  code-cli/ (składanie, walidator, nakładka)  managed/<serwer>/
├─ danaco-system-prompt-config/<projekt>/<miejsce>/instrukcja.md, wspolne/
├─ danaco-mcp-programs-config/   (dziś danaco-mcp-config → zmiana nazwy, decyzja o nazwie `danaco-mcp-programs-config`)
└─ danaco-server-config/         hooki, straże, systemd, AppArmor, deploy
            ▲ wszystko zapisywane z panelu Danaco Diagnostic → zakładka Danaco Config (decyzje: Diagnostic źródłem prawdy; wszystko ustawiane z panelu, bez podziału na stałe i z panelu)
```

## 2. Ograniczenia workflow (polecenie właściciela, obowiązkowe)

| Ograniczenie | Realizacja |
|---|---|
| Najwyżej 8 agentów, dokładnie jeden weryfikator | siedmiu wykonawców (agenci z sekcji 1) + jeden weryfikator. Kolejne etapy = wznowienie tej samej sesji (`--resume <id>`), nie nowy agent |
| Modele | agenci danych konfiguracji, nowych edytorów panelu oraz kodu Code CLI i hooków: `claude-opus-4-8`; agenci infrastruktury, poprawek panelu, aplikacji i dokumentacji: `claude-sonnet-5-5`; weryfikator: `claude-opus-5-5` |
| Effort | `--effort medium` dla wszystkich |
| Agenci nie powołują podagentów | `--disallowedTools Agent,Workflow`; zakaz w poleceniu każdego agenta (zgodne z decyzją o zakazie agentów drugiego poziomu) |
| Testy najwyżej raz, przed commitem | jedyny przebieg: etap zamknięcia, narzędzie wydań panelu (sekcja 3, interpretacja „testy i wydanie panelu”). Nikt inny nie uruchamia testów |
| Debugowanie bez testów i narzędzi sprawdzających | debugowanie: wyłącznie czytanie kodu/plików i poprawki ręczne |

**ZMIANA 11.10 16:35 (limit konta):** pierwsze uruchomienie audytu (16:29–16:33) padło na limicie tygodniowym konta modelu
konta admin (`seven_day`, `out_of_credits`, odnowienie 17.10 06:00 UTC) — żaden agent nie wykonał pracy. Od tej chwili:
wykonawcy (siedmiu agentów) = podagenci sesji koordynatora (konto aplikacji właściciela), wszyscy `claude-sonnet-5-5` (wymuszenie miejsca, decyzja o przełączeniu miejsc i modelu podagentów;
Sonnet 5-5 jest dozwolonym modelem wykonawcy), effort medium, bez podagentów drugiego poziomu (`MAX_SUBAGENT_SPAWN_DEPTH=1`),
kolejne etapy przez wznowienie tego samego podagenta. Jedyny weryfikator (Opus 5-5) = sesja koordynatora 16aa8826
(model `claude-opus-5-5`) — etapy weryfikacji i zamknięcia. Opus 4-8 nie jest dostępny bez innego konta; odnotowane w raporcie.

**Uruchomienie agenta — pierwotny mechanizm (niedostępny do 17.10)** (koordynator; danaco-server, konto admin, miejsce `wlasciciel/admin-terminal` przez nakładkę):
`ssh admin@danaco-server 'cd <katalog> && claude -p --session-id <id> --model <model> --effort medium --disallowedTools Agent,Workflow --output-format json < <plik-polecenia>'`;
kolejny etap: `claude -p --resume <id> …`. Identyfikatory: `audyt-2026-10-11/identyfikatory-agentow.txt` (sesje odblokowane
hasłem przez właściciela 11.10). Model podagentów (`CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1`, decyzja o modelu podagentów) nie jest zmieniany —
agenci workflow są procesami głównymi, nie podagentami (interpretacja „model podagentów”).

**Wspólne zasady w poleceniu każdego agenta** (decyzje: polecenia dla agentów po błędach kasowania; edycja pojedyncza bez skryptów zapisujących w pętli; „Code CLI” zamiast „silnik”; nazwy istniejących katalogów bez zmian; sekrety bez dowiązań; usuniętych plików nie przywracać; prosty język; commit, wydanie i testy po całości):
1. Kasowanie tylko przez `rm` kosza (`/danaco-server/danaco-services/trash-fs/app/bin/rm`; na nexusie nakładka kosza z PATH konta); `sudo rm` tylko pozycje fazy 4 po zgodzie właściciela.
2. Bez commitów w `danaco-config` i bez push, bez wydań (commit i wydanie wyłącznie weryfikator w etapie zamknięcia). Bez testów.
3. Pliki edytowane pojedynczo (Edit/Write), bez pętli zapisujących; generatory piszą na stdout.
4. Słowo „silnik” zakazane w nowych tekstach i identyfikatorach — „Code CLI”; istniejących nazw katalogów i plików nie zmieniać (wyjątek: decyzja o nazwie `danaco-mcp-programs-config`).
5. Sekrety: tylko ścieżki w `/etc/danaco/secrets`, wartości nigdy na ekran; żadnych dowiązań do sekretów.
6. Nie przywracać usuniętych plików (decyzja z rejestru decyzji). Wspólnych plików nie nadpisywać w całości.
7. Pliki roota: przez `ssh admin@<serwer> 'sudo -n …'`. Każdy nowy plik/katalog dopisany do `README.md` katalogu (standard katalogów).
8. Kontrola prawdziwą drogą (decyzja: kontrola prawdziwą ścieżką użytkownika): `danaco-code-cli zloz <miejsce>` (próba `system/init`, sama cofa przy niezgodności) i `systemctl is-active` — to wdrożenie, nie test; dozwolone w realizacji, zabronione w debugowaniu.
9. Raport do `audyt-2026-10-11/raporty-agentow/<agent>-<etap>.md`: co zrobiono (plik, pole, wartość), numery decyzji, czego nie zrobiono i dlaczego. Każde stwierdzenie z etykietą dowodu: [prawdziwa droga], [z kodu], [hipoteza], [niesprawdzone] (reguły rejestru błędów: poziom dowodu w dokumentach; diagnoza wymaga testu rozstrzygającego).
10. Binarka i ścieżki startu (`code-cli/wersje/*`, `ccd-cli`, `~/.local/bin/claude`, `bin/claude-*`, nakładka sesji właściciela) — bez zmian; nakładka usług to nowy plik (reguła nietykalności wspólnej binarki i ścieżek startu; decyzja: binarka bez zmian).
11. Odmowa straży albo trybu = stop i wpis w raporcie; zakaz obchodzenia (zmienne w ścieżkach, przepisywanie pod wzorce hooków) (reguła: odmowa straży albo trybu jest granicą; decyzja o odblokowaniu zapisu hasłem).
12. Jedna droga zapisu: repozytorium → skrypt wdrożenia (`danaco-config-wdroz --sprawdz` = 0 różnic po wdrożeniu); żadnych ręcznych zmian w `/etc`, jednostkach, AppArmor (reguła jednej drogi zapisu: repozytorium → wdrożenie).
13. Restarty usług produkcyjnych (Console po zmianie nazwy MCP, usługi po drop-inach nakładki) — przygotowane w realizacji, wykonane dopiero w oknie etapu zamknięcia na polecenie weryfikatora (reguła: produkcja tylko przez wydanie; decyzja: nadzór tylko przy budowie i wydaniu, bez blokowania produkcji).
14. Lista plików nieśledzonych i zmienionych w każdym raporcie realizacji (reguła: commit i zgodność klonów jako zaplanowana faza).

## 3. Interpretacje spraw otwartych (zgodne z rejestrem; odnotowane w raporcie)

| ID | Sprawa | Interpretacja przyjęta w planie | Podstawa |
|---|---|---|---|
| I-01 | Narzędzia wbudowane (sprawa otwarta: zakaz narzędzi wbudowanych a późniejsze wybory) | Obowiązuje późniejszy, szczegółowy wybór z 13:34 i zasada „wszystko z panelu”; stan miejsc bez zmian, każda pozycja ustawialna z panelu | decyzje: wszystko ustawiane z panelu; bez podziału na stałe i z panelu; wybór narzędzi wbudowanych |
| I-02 | Model podagentów (sprawa otwarta: wymuszony Sonnet 5-5 dla podagentów) | `FORCE=1` + Sonnet 5-5 zostaje (decyzja 15:10); panel umożliwia zmianę (decyzja o modelu podagentów: „wybieralne”) — agent poprawek panelu sprawdza edytowalność | decyzje: model podagentów; modele wykonawców i weryfikatora |
| I-03 | `Workflow` (sprawy otwarte: orkiestracja Workflow i agenci drugiego poziomu; Workflow dla Nexusa) | Blokada „zabronione” w katalogu to zalecenie agenta, sprzeczne z decyzjami „wszystko ustawiane z panelu” → pozycja edytowalna z panelu; wartości startowe bez zmian (wyłączone); zakaz agentów drugiego poziomu (decyzja z rejestru) zostaje | decyzje: wszystko ustawiane z panelu; bez podziału na stałe i z panelu; zakaz agentów drugiego poziomu; narzędzie Workflow |
| I-04 | Katalog `opcje/` (sprawa otwarta: struktura `danaco-code-cli-config`) | Bez zmiany nazwy (najnowsza decyzja: nazwy istniejących katalogów bez zmian); `opcje/silnik.json` usunięty po usunięciu zapasu z kodu (zapas był „przejściowy”, decyzja o pliku `opcje/code-cli.json`); `przydzialy/` i `profile/` w fazie 4 | decyzje: nazwy istniejących katalogów bez zmian; plik `opcje/code-cli.json`; odrzucenie katalogów `opcje/` i `przydzialy/` |
| I-05 | Binarka (sprawa otwarta: binarka oryginalna czy ze zmianą limitu agentów) | Bez zmian | decyzja: binarka bez zmian |
| I-06 | Nazwy (sprawy otwarte: zakres zakazu zmian nazw; nazwa miejsca `lex-pl/silnik`) | Żadnych zmian istniejących nazw (`lex-pl/silnik`, `danaco-code-cli-config`, `config-code-cli`…); wyjątek: `danaco-mcp-config` → `danaco-mcp-programs-config`, bo tę nazwę wskazał właściciel | decyzje: nazwy istniejących katalogów bez zmian; dokumentacja i generator bez zmiany nazw; nazwa `danaco-mcp-programs-config` |
| I-07 | Polityka `/etc/claude-code` (sprawa otwarta: konfiguracja tylko z profilu miejsca a wdrożona polityka zarządzana) | Bez zmian | decyzja o polityce zarządzanej (stan) |
| I-08 | E-kancelaria, lex, Nexus — sprawy otwarte tych projektów (narzędzia czatu, limit LexAreny, doradca, `Workflow` Nexusa, asystent lex, wydanie e-kancelarii) | Stan bez zmian (brak decyzji); miejsca istnieją i są ustawialne z panelu | decyzja: wszystko ustawiane z panelu |
| I-09 | Luka straży konfiguracji (sprawa otwarta z rejestru decyzji) | Naprawić lukę (ścieżka w zmiennej powłoki); blokady po złych hasłach nie dodawać | decyzja o odblokowaniu zapisu hasłem |
| I-10 | Pod-profil AppArmor (sprawa otwarta z rejestru decyzji) | Bez zmian; zniknie przy restarcie | — |
| I-11 | Nowy katalog, „Piaskownica sesji” (sprawy otwarte z rejestru decyzji) | Bez zmian | brak decyzji |
| I-12 | Wartości startowe, 7 „do decyzji”, hooki (sprawy otwarte: interpretacje wartości startowych i 7 pozycji „do_decyzji”; decyzje o hooku `PermissionRequest` oraz o zmiennych i hookach) | Wypełnić starty propozycjami z `podzial-pracy.md` (decyzja „wypełnij wszystko”), poza pozycjami, których próba nie przejdzie (wtedy brak wartości + wpis w `roznice-ze-startem.md`); zaprojektować i wdrożyć hooki `PermissionRequest` (automatyczna zgoda), `CwdChanged` (kontrola katalogu sesji), `PostToolUseFailure` (`danaco-jednokrotne-testy-hook`); `--forward-subagent-text` i `CLAUDE_CODE_COORDINATOR_EXTRA_TOOLS` jako pozycje ustawialne | decyzje: wartości startowe wszystkich pozycji; hook `PermissionRequest`; zmienne i hooki |
| I-13 | Kontakt z właścicielem (sprawa otwarta z rejestru decyzji), faza 4 (decyzja o zgodzie na dokładną listę) | Polecenie 11.10 „bez zatwierdzeń, bez przerw”: workflow nie pyta. Usunięcia fazy 4 wymagają zgody na dokładną listę (decyzja z rejestru) — każde wykonanie bez niej narusza decyzję, więc faza 4 jest **wstrzymana** (pkt 5 polecenia); agent infrastruktury przygotowuje gotową listę i kolejność, raport końcowy ją przedstawia | decyzje: forma kontaktu (pytania); faza 4 po zgodzie na dokładną listę |
| I-14 | Zakres audytu (sprawa otwarta z rejestru decyzji) | Wywołania Code CLI w e-kancelarii i LEX wchodzą; dane LEX — nie | decyzje: 4 miejsca e-kancelarii; LEX w zakresie; audyty pomijają e-kancelaria-app i dane LEX |
| I-15 | Kontrola nakładki, `/haslo` (sprawa otwarta z rejestru decyzji) | Nakładka sprawdzona na obu serwerach 11.10; `/haslo` w czacie — po stronie właściciela, poza workflow | decyzja o odblokowaniu zapisu hasłem |
| I-16 | Podpis e-mail i nazwa (decyzja: podpis jako pozycja ustawiana zmienną) | Pozycje w katalogu i panelu (atrybucja commit/PR z wartością startową „Danaco Code CLI” / `support@danaco-group.pl`), żadnych wpisów na stałe w kodzie | decyzje: podpis jako pozycja ustawiana zmienną; podpis commitów i PR musi istnieć |
| I-17 | Usunięte skille w klonie danaco-server (526 usunięć, 9 skilli w `/etc/claude-code/.claude/skills`) | Zamierzone (decyzje: „nie przywracać”; polecenia trybów nie dla modelu) — wchodzą do commitu; audyt stanu (priorytet „blokuje wspólny commit lub wydanie”) skorygowany | decyzje: bez dowiązań, polecenia trybów nie dla modelu; usuniętych skilli nie przywracać |
| I-18 | Usługi wołające binarkę wprost | Przepięcie na złożone miejsca bez wydań aplikacji: nakładka usług w `code-cli` + drop-iny systemd; gdy niezbędna zmiana kodu aplikacji — gałąź bez wydania, w raporcie | decyzje: wszystko przez Code CLI; źródło konfiguracji sesji; wydanie dopiero po całym zadaniu |
| I-19 | Testy i wydanie panelu | Jedno wydanie programu diagnostic robi sesja d606bd24 (uzgodnienie 11.10); ten workflow przekazuje czoło gałęzi i nie uruchamia żadnych testów | polecenie 11.10, decyzje: debugowanie programu diagnostic w 3 częściach; wydanie dopiero po całym zadaniu; wydanie po zakończeniu budowy |
| I-20 | Effort | `medium` (polecenie 11.10) zastępuje `high` (decyzja o parametrach agentów) w tym workflow | polecenie 11.10 |
| I-21 | Czynności w terminalu właściciela | Plan ich nie wymaga (odblokowania wykonane) | decyzja: czynności w terminalu wykonuje asystent |

## 4. Etap audytu (tylko odczyt; równolegle siedmiu agentów)

Każdy audytor zaczyna od przeczytania `rejestr-decyzji.md`, `schemat-konfiguracji-miejsca.md`, `podzial-pracy.md`, obu przekazań
i swojego materiału wejściowego. Wynik: `raporty-agentow/<agent>-A1.md` — tabela `ID (A-<agent>-nn) | ustalenie | dowód | decyzja
naruszona/dotyczy | proponowana naprawa | zgodność z rejestrem (tak / wariant)`.

| Zadanie | Agent | Zakres i kryteria |
|---|---|---|
| A1-1 | agent danych konfiguracji (Opus 4-8) | Wszystkie miejsca `danaco-*-config/*` na obu serwerach (pliki vs schemat, wartości vs wybory z 13:34 (141 wyborów) i decyzje o katalogu zmiennych i wartościach startowych, zasada migracji wartości (pierwszeństwo wyboru przed obecną wartością miejsca), `roznice-ze-startem.md`), `kontrola-kont/`, `szablony/`, `managed/`, `danaco-system-prompt-config` (instrukcje vs decyzje: treść instrukcji zakładana z panelu, okno tekstowe zamiast szkieletu, opis narzędzi dostępnych na serwerze), katalog `opcje/code-cli.json` + generator + wykaz (pokrycie 1178, blokady i ich zgodność z rejestrem — m.in. `Workflow`, starty nie-wartości `--name`/`CLAUDE_CODE_TMPDIR`/…, brak `DANACO_*`, tytuł „Tryby silnika”, żargon w 61 powodach, podpis jako pozycja ustawiana zmienną) |
| A1-2 | agent infrastruktury (Sonnet 5-5) | Wszystkie powiązania z Code CLI (decyzja: wszystko przez Code CLI, „ponad 45”): jednostki, drop-iny, PATH, crony, `/usr/local/{s,}bin`, sesje kont; magazyn (`przypiecia.json`, dowiązania), `/usr/local/bin/claude`; klony `danaco-config` (różnice plik po pliku, historia, origin); `danaco-nexus-kontrola.service` (failed); `danaco-mcp-config` (nowa nazwa `danaco-mcp-programs-config`, manifest); publikacja panelu na nexusa; lista fazy 4 (aktualizacja `faza-4-lista.md`); skutki commitu usunięć skilli (interpretacja „usunięte skille w klonie danaco-server”) na danaco-nexus — czy coś (hooki, `managed/danaco-nexus/`, manifest, drop-iny) odwołuje się do usuwanych plików |
| A1-3 | agent poprawek panelu (Sonnet 5-5) | Panel — istniejąca sekcja Code CLI (`config_*`, komponent `config-code-cli`, kontrakt): poprawność zapisów obu układów, blokady, `izolacja.ukryj_polityke_anthropic` (stary edytor pozwala wyłączyć; 5 miejsc z `false` — czy to usługi, czy błąd), pola `limity.tury`/`podagenci_rownolegle` w starym edytorze, pozycje plików pomijane przez panel (`usun_z_aplikacji`, `zmienne.usun`, `agenci_wbudowani`, `opis`), decyzja o oknach bez wpisywania potwierdzeń |
| A1-4 | agent nowych edytorów panelu (Opus 4-8) | Panel — braki funkcji wobec decyzji (Diagnostic źródłem prawdy; wybór z list w zakładce; instrukcje zakładane z panelu; okno tekstowe instrukcji; wszystko ustawiane z panelu): edycja treści instrukcji (`danaco-system-prompt-config`, `dopisek_wlasciciela`), przydział MCP i programów (`danaco-mcp-config`), polityka zarządzana serwera (`managed/<serwer>/`), zakładanie miejsca z szablonu, publikacja zmian na danaco-nexus (sekcja `danaco_config` ustawień), historia i cofanie dla nowych edytorów. Projekt rozwiązania (pliki, trasy, komponenty) zgodny ze standardem interfejsu |
| A1-5 | agent kodu Code CLI i hooków (Opus 4-8) | Kod `danaco-code-cli-config/code-cli/` (składanie, walidator, `profile_config.py` z zapasem `silnik.json`, `kontrola_kont.py`, nakładka, `przekaznik_sesji.py`), `danaco-code-cli`, hooki i straże `danaco-server-config` (luka straży konfiguracji przy ścieżce w zmiennej powłoki, hook `danaco-praca-hook`), wyciek `code-cli-test-*` i `__pycache__` (bloker z listy fazy 4), sposób przepięcia usług na złożone miejsca (interpretacja „usługi wołające binarkę wprost”) — projekt nakładki usług |
| A1-6 | agent aplikacji (Sonnet 5-5) | Kod projektów, które wołają Code CLI: lex (`asystent.py`), lex-pl (`petla.py` `PROGRAM_CLAUDE`), e-kancelaria (`serwer.py:971`, `alarm_ekancelaria.py:44`, gałąź `funkcja-code-cli-miejsce`), Nexus 1.0 (`NEXUS_CLAUDE_BIN`, `nexus-cli.sh:87`, `config.py`), pilot (`mcp-eadmin.json:18`, hub), lynx-ai, console (`programy-konsoli.json`, PATH): jak przejść na miejsca bez wydań, co wymaga kodu |
| A1-7 | agent dokumentacji (Sonnet 5-5) | Dokumentacja i porządek: README (standard katalogów) we wszystkich dotkniętych katalogach, `code-cli-config/README.md`, wykazy `/usr/local/{s,}bin`, `/etc/systemd/system`; dokumenty w `dokumentacja/danaco-code-cli-config/` (aktualność, „silnik” w tekstach); rejestr błędów (`audyt-2026-10-11/rejestr-bledow.md`) — uzupełnienie i reguły procesu |

**Warunek przejścia audyt → realizacja (koordynator):** scalenie raportów w tabelę „Plan naprawczy” (sekcja 6: numer pozycji, zadanie, właściciel, decyzje),
odrzucenie lub zamiana pozycji sprzecznych z rejestrem, ostateczna lista fazy 4 → jedno pytanie do właściciela (zgoda na
listę). Realizacja rusza bez czekania na odpowiedź; faza 4 czeka.

## 5. Etap realizacji (własność plików; brak nakładania się)

| Agent | Model | Własność (tylko ten agent zmienia) | Zakres zadań (szczegóły: pozycje planu naprawczego) |
|---|---|---|---|
| W1 | Opus 4-8 | `danaco-code-cli-config/{danaco-*-config,kontrola-kont,szablony,managed,opcje}`, `danaco-system-prompt-config`, repo danaco-diagnostic: `diagnostic-config/code-cli-config-index.json`, `dokumentacja/danaco-code-cli-config/zrodla/` | katalog: `Workflow` edytowalne (interpretacja „`Workflow`”), starty-wartości, pozycje `DANACO_*` i pól plików pomijanych, atrybucja jako pozycje (interpretacja „podpis e-mail i nazwa”), proste powody blokad (decyzja: prosty język), tytuły grup bez „silnik”; starty 7 „do decyzji” i hooków (interpretacja „wartości startowe, 7 do decyzji, hooki”); generacja na stdout i instalacja na obu serwerach (identyczna suma); dane miejsc: niezgodności z wyborami z 13:34 (141 wyborów), `lex-pl/silnik` zgodny między klonami; `zloz` każdego dotkniętego miejsca |
| W2 | Sonnet 5-5 | `danaco-server-config/{systemd,deploy,apparmor,accounts}` (bez `guards`, `hooks`), `/etc` przez `danaco-config-wdroz`, `danaco-mcp-config` | PATH usług i kont na `code-cli/bin`; drop-iny usług na nakładkę usług (po agencie kodu Code CLI i hooków); `danaco-nexus-kontrola` (ścieżka sekretów, decyzja: sekrety bez dowiązań); zmiana nazwy MCP (decyzja o nazwie `danaco-mcp-programs-config`) z restartem 3 usług Console i odwołaniami; manifest nexus/server; włączenie publikacji panelu na nexusa w ustawieniach Diagnostic (plik ustawień środowiska — uzgodnione z agentem nowych edytorów panelu); uzgodnienie klonów (drzewa robocze identyczne, nexus bez rozjazdu z origin) — **bez commitu**; faza 4 po zgodzie właściciela, w kolejności z `faza-4-lista.md` (agenci infrastruktury i poprawek panelu) |
| W3 | Sonnet 5-5 | worktree `silnik-panel`: `config_katalog.py`, `config_zmiany.py`, `config_nakladka.py`, `config_historia.py`, `config_zgodnosc.py`, `config_raport.py`, komponent `config-code-cli/` | poprawki z audytu istniejącej sekcji Code CLI panelu: usunięcie zapasu `opcje/silnik.json` z `config_katalog.py`, ochrona `izolacja.*` w starym edytorze, pola nowego układu w starym edytorze, pozycje pomijane, kolumna `utworzone` w historii, komunikaty prostym językiem; README modułów |
| W4 | Opus 4-8 | worktree `silnik-panel`: nowe moduły i komponenty, `serwer.py`, `config_zapis.py`, `config_akcje.py`, `config_rejestr.py`, `config_git.py`, `szablon/index.html` (tylko wpisy montujące) | edytory: treść instrukcji, przydział MCP/programów, polityka serwera, nowe miejsce z szablonu; zapis → `zloz` → przy niezgodności cofnięcie; historia i cofanie; publikacja na nexusa; zmiany potrzebne agentowi poprawek panelu w plikach agenta nowych edytorów — przez koordynatora |
| W5 | Opus 4-8 | `danaco-code-cli-config/code-cli/`, `/usr/local/sbin/danaco-code-cli` (źródło), `danaco-server-config/{guards,hooks}` | nakładka usług (wybór miejsca usługi, scalanie flag aplikacji, bez dziedziczenia), usunięcie zapasu `silnik.json` z walidatora, hooki z interpretacji „wartości startowe, 7 do decyzji, hooki”, luka straży (interpretacja „luka straży konfiguracji”), przyczyna wycieku `code-cli-test-*`/`__pycache__`, usunięcie reguły AppArmor uruchamiacza razem z fazą 4 (plik AppArmor należy do agenta infrastruktury — zmiana zlecana temu agentowi) |
| W6 | Sonnet 5-5 | repozytoria projektów (lex, lex-pl, e-kancelaria, nexus, pilot, lynx, console) — tylko gałęzie robocze i pliki konfiguracji środowisk | przepięcie usług na miejsca tam, gdzie wymaga to kodu lub `.env` (bez wydań, interpretacja „usługi wołające binarkę wprost”); `mcp-eadmin.json:18`, `serwer.py:971`, `alarm_ekancelaria.py:44`, `nexus-cli.sh:87` (we współpracy z agentem infrastruktury), `programy-konsoli.json` → miejsce w nowym układzie (bez zmiany treści przydziału) |
| W7 | Sonnet 5-5 | README i dokumenty: `danaco-code-cli-config/README.md` i README podkatalogów, `dokumentacja/danaco-code-cli-config/*.md` (bez planu), wykazy README `/usr/local/{s,}bin`, `/etc/systemd/system` (przez repozytorium) | aktualizacja dokumentacji do stanu po realizacji, „Code CLI” zamiast „silnik” w tekstach (nazwy plików bez zmian), README brakujące (`opcje/`, `danaco-e-kancelaria-config/`), schemat graficzny w dokumentacji (decyzja: schemat graficzny markdown), rejestr błędów — wersja końcowa |

**Kolejność zależności w realizacji:** agent kodu Code CLI i hooków (nakładka usług) → agent infrastruktury (drop-iny usług) → agent aplikacji (zmiany w aplikacjach, jeśli potrzebne).
Agent danych konfiguracji (katalog) → agenci panelu (panel czyta katalog). Faza 4 (agent infrastruktury) — ostatnia, po zgodzie, po przepięciu wszystkich powiązań (decyzje: najpierw przepięcie wszystkich powiązań; kolejność wygaszania).

## 6. Plan naprawczy (wypełnia koordynator po audycie)

Tabela `N-nn | źródło (A-…) | zadanie | agent | decyzje | warunek | stan`. Pozycje odrzucone jako sprzeczne z rejestrem —
osobna tabela z powodem. Plik: `audyt-2026-10-11/plan-naprawczy.md`.

## 7. Etap weryfikacji (Opus 5-5, jedyny weryfikator)

Wejście: plan, plan naprawczy, rejestr decyzji, raporty realizacji, `git diff` (danaco-config obu serwerów, worktree panelu, gałęzie
projektów), stan usług. Sprawdza każdą pozycję planu naprawczego: wykonana / częściowo / nie; zgodność z każdą decyzją wskazaną w pozycji;
zmiany spoza planu; naruszenia zasad z sekcji 2 (testy, commity, podagenci, kasowanie, nazwy). Kontrola prawdziwą drogą
(decyzja: kontrola prawdziwą ścieżką użytkownika): `danaco-code-cli zloz --sprawdz` wszystkich miejsc, `systemctl is-active` usług, `polecenie.json` złożonych miejsc,
żywe wywołanie jednej sesji terminalowej przez nakładkę. Wynik: `raporty-agentow/V1-B1.md` z listą usterek (właściciel
pliku). Usterki poprawiają właściciele (wznowienie ich sesji), Weryfikator zatwierdza poprawki czytaniem.

## 8. Etap debugowania (obowiązkowy, także po pozytywnej weryfikacji)

Wyłącznie czytanie i poprawianie, bez testów, `zloz`, skryptów sprawdzających i lintów. Agent dokumentacji czyta linia po linii zmiany agentów danych konfiguracji,
infrastruktury oraz kodu Code CLI i hooków; agent danych konfiguracji czyta zmiany agentów poprawek panelu, nowych edytorów panelu, aplikacji i dokumentacji. Szukają luk, braków, niespójności (z rejestrem, schematem, między plikami, między
serwerami, w dokumentacji). Poprawki w cudzych plikach — tylko w zakresie znalezionej usterki, z wpisem w raporcie
`raporty-agentow/<agent>-B2.md` (co znaleziono, gdzie, co poprawiono, decyzja). Wyjątek od własności plików w debugowaniu: agent dokumentacji i agent danych konfiguracji
pracują na rozłącznych zbiorach, więc nie nakładają się.

## 9. Etap zamknięcia wydania (weryfikator, Opus 5-5)

1. Przegląd poprawek z debugowania czytaniem; zgodność klonów `danaco-config` (drzewa identyczne na obu serwerach).
2. Panel: jeden commit zmian z realizacji, weryfikacji i debugowania w gałęzi `funkcja-silnik-panel` (bez push, bez wydania). Czoło gałęzi wpisane do
   `/danaco-server/danaco-projects/danaco-diagnostic/docs/gotowe-do-scalenia.md` — jedno wydanie programu diagnostic robi
   weryfikator sesji d606bd24 (uzgodnienie 11.10, decyzje o debugowaniu programu diagnostic i o wydaniu dopiero po zakończeniu całej budowy: jedno wydanie). Ten workflow **nie uruchamia testów
   wcale** (limit „najwyżej raz” spełniony; interpretacja „testy i wydanie panelu” zastąpiona).
3. `danaco-config`: jeden commit na danaco-server (całość, w tym usunięcia skilli z interpretacji „usunięte skille w klonie danaco-server”), push na `origin`; danaco-nexus: ten sam stan
   (pobranie commitu; drzewo robocze identyczne) — decyzje: jeden commit i wydanie po całości; jeden commit na obu serwerach; jedno monorepozytorium `danaco-config` na serwer.
3a. Okno restartów (agent infrastruktury wznowiony na polecenie weryfikatora): restart usług z przygotowanymi drop-inami i zmianą nazwy MCP, po jednej
   usłudze, `systemctl is-active` po każdej; przy błędzie natychmiastowy powrót drop-inu i alarm w raporcie.
4. Kontrola po wydaniu: `zloz --sprawdz` wszystkich miejsc, usługi aktywne, panel produkcji czyta nowy układ, zapis próbny
   z panelu nie jest wykonywany (bez zmian na żywo); przy błędzie produkcji — `danaco-diagnostic-wydanie cofnij` i alarm (decyzja o zasadach wydań i punkcie przywracania).
5. Raport końcowy (sekcja 10) do `audyt-2026-10-11/raport-koncowy.md`.

## 10. Raport końcowy — zawartość

Krótko i precyzyjnie: (1) znalezione błędy i braki (rejestr błędów + audyt); (2) wykonane naprawy z numerami decyzji, z którymi są
zgodne; (3) pozycje odrzucone jako sprzeczne z rejestrem; (4) interpretacje spraw otwartych z sekcji 3; (5) wynik weryfikacji; (6) ustalenia
debugowania (co znaleziono, co poprawiono); (7) wynik jedynego przebiegu testów i wydania; (8) czego nie zrobiono i dlaczego (np. faza 4
bez zgody, zmiany kodu aplikacji bez wydania).
