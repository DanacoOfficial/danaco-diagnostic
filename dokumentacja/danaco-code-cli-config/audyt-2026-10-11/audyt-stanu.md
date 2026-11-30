<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Audyt stanu wdrożenia Code CLI i konfiguracji (danaco-server, danaco-nexus)

Stan na 2026-10-11, ok. 16:00–16:25 UTC. Audyt wyłącznie do odczytu; jedyny zapis to ten plik. Sekretów nie odczytywano
(z plików `.env` pobrano wyłącznie nazwy zmiennych i wartości `PATH`/`CLAUDE_BIN`, które nie są sekretami).

Źródła stanu docelowego: `schemat-konfiguracji-miejsca.md`, `podzial-pracy.md`, `przekazanie-sesji-2e61e2b8.md`,
`przekazanie-sesji-e12d41a6.md` (katalog `/danaco-server/danaco-projects/danaco-diagnostic/repositories/danaco-diagnostic/dokumentacja/danaco-code-cli-config/`)
oraz wykaz `diagnostic-config/code-cli-config-index.json`.

## Wniosek w skrócie

1. Układ docelowy (21 miejsc w `danaco-<projekt>-config/<miejsce>/`, `szablony/`, `kontrola-kont/`, `opcje/code-cli.json`,
   `danaco-system-prompt-config/`) istnieje na obu serwerach i jest złożony (server 18 miejsc, nexus 9), ale w całości NIESKOMITOWANY
   (32 ścieżki nieśledzone na każdym klonie).
2. Klony `danaco-config` rozjechały się: inne `HEAD`, a klon danaco-server ma 526 nieskomitowanych usunięć (497 plików skilli zarządzanych
   i 29 plików testów), których nie ma na nexusie. Jeden wspólny commit „po całości” wymaga rozstrzygnięcia, który klon jest wzorcem.
3. Wszystkie usługi wołają Code CLI przez magazyn `code-cli`, ale tylko część przez złożone miejsce (Console, Hub, eadmin-core, Lynx AI,
   Diagnostic, sesje właściciela). Lex-silnik, lex-asystent, e-kancelaria-silnik (oba) i Nexus 1.0 wołają binarkę magazynu bezpośrednio.
4. Stara instalacja nadal działa: `/usr/local/bin/claude` na danaco-server wskazuje wersję 2.1.284 ze starego `claude-code` i wygrywa
   w PATH wszystkich jednostek systemd oraz w `sudo -u admin`.
5. `danaco-code-cli zloz --sprawdz` NIE zostało uruchomione (odmowa straży trybu pracy, szczegóły w „Czego nie sprawdzono”).

---

## 1. Repozytoria w `/<serwer>/danaco-config/`

### 1.1 Struktura (odstępstwo od opisu zlecenia)

Zlecenie zakłada osobne repozytoria. Faktycznie jest JEDNO repozytorium git w `/<serwer>/danaco-config/` (zgodnie z
`/danaco-server/danaco-config/README.md:4`, od 10.10.2026), a `danaco-code-cli-config`, `danaco-serwer-config`, `danaco-mcp-config`,
`danaco-system-prompt-config` są jego katalogami (każdy `git rev-parse --show-toplevel` zwraca `/<serwer>/danaco-config`).
Nie ma osobnych `.git` w podkatalogach, więc nie ma osobnych „ostatnich commitów” ani „remote” per katalog.

Nazwa `danaco-mcp-programs-config` występuje już w dokumentacji (`README.md` obu klonów, nieskomitowany), ale na dysku katalog
nadal nazywa się `danaco-mcp-config` (obie maszyny). Przemianowanie niewykonane.

### 1.2 Stan klonów

| Cecha | danaco-server | danaco-nexus |
|---|---|---|
| ścieżka | `/danaco-server/danaco-config` | `/danaco-nexus/danaco-config` |
| gałąź | `main` | `main` |
| `HEAD` | `2c0712a7e800bd0a14549d92ab91ed43be7a9b20` (11.10 07:12 UTC) | `5ecd8e53b3213e3fbaacecb3f93d9d5a6def39bd` (11.10 15:08 UTC) |
| liczba commitów w `HEAD` | 330 | 335 |
| remote | `origin https://github.com/DanacoGroup/danaco-config.git` | to samo |
| `origin/main` (lokalna referencja) | `1083515` (ostatni fetch 14:37) | `a2b2379` (ostatni fetch 15:09) |
| względem `origin/main` | w tyle o 2 | do przodu o 2, w tyle o 1 (rozbieżna historia: `5ecd8e5` i `a2b2379` mają ten sam temat, inne skróty) |
| `git status --short \| wc -l` | 622 | 93 |
| zmienione (`M`) | 64 | 61 |
| usunięte (` D`) | 526 | 0 |
| nieśledzone (`??`) | 32 | 32 |
| dodatkowe referencje | brak | `refs/scalenie/{etap-10,etap-11,nazwa,porzadek,ps}` (5) |
| stash / tagi | brak | brak |

Relacja historii: `HEAD` danaco-server (`2c0712a`) jest przodkiem `HEAD` nexusa; nexus ma 5 commitów więcej (`facd436`, `1083515`,
`e83417e`, `87b2ff5`, `5ecd8e5`: studio projektowe, AppArmor gs/qpdf, pośrednik stref). Nic z tego nie jest na danaco-server.
Nie wykonywano `git fetch` (zmieniałby stan), więc rzeczywisty stan GitHuba jest niesprawdzony.

Odmiany lokalne zgodne na obu klonach (identyczne zbiory zmienionych i nieśledzonych ścieżek): `M` w `code-cli/`, `deploy/`, `docs/`,
`konta/`, `profile/`, `danaco-serwer-config/{guards,systemd,hooks,deploy,...}`; `??` nowe moduły (`code-cli/{claude-nakladka,
konfiguracja_miejsca.py,kontrola_kont.py,porownanie_miejsc.py,skladanie_miejsca.py}`, 6 plików testów), 9 katalogów `danaco-*-config/`,
`kontrola-kont/`, `opcje/`, `szablony/`, `danaco-system-prompt-config/`, `danaco-serwer-config/guards/haslo_gniazdo.py` i 7 jednostek
`danaco-haslo-*`. Czyli cały nowy układ i naprawa `/haslo` nie są w historii git.

### 1.3 Rozjazdy zawartości drzewa roboczego (sumy kontrolne)

Metoda: `find . -type f` (bez `.git`, `__pycache__`), sortowanie `LC_ALL=C`, `sha256sum` każdego pliku, porównanie par ścieżka/suma.
(Pierwsza próba z lokalnym `sort` dała fałszywe różnice przez inną kolejność sortowania; poprawiona na `LC_ALL=C`.)
Pliki: server 1584, nexus 2114.

Pliki tylko na nexusie (530):
- `danaco-code-cli-config/skills/` 498 plików (na serwerze zostało 93 plików w 9 pozycjach katalogu `skills/`, na nexusie 591 plików w 49 pozycjach);
- `danaco-code-cli-config/tests/` 14 + `code-cli/tests/README.md` 1; `danaco-mcp-config/tests/` 4; `danaco-serwer-config/tests/` 10;
- `danaco-serwer-config/accounts/nexus/ssh/sshd_config.d/25-danaco-zdalne.conf`, `bin/nexus/bin/danaco-srodowisko-zdalne`, `bin/server/bin/danaco-srodowisko`.

Pliki tylko na danaco-server: brak.

Pliki o różnej treści (28 par; większość to skutek commitów studia projektowego obecnych tylko na nexusie):
- `danaco-code-cli-config/danaco-lex-pl-config/silnik/{miejsce.json,roznice-ze-startem.md}` (patrz niżej);
- `danaco-code-cli-config/profile/sesja-wlasciciela-prosta/profil.json` (server ma dodatkowo `CLAUDE_CODE_ATTRIBUTION_HEADER=0`);
- `danaco-code-cli-config/skills/{piaskownica-i-izolacja,studio-projektowe}/…` (7 plików);
- `danaco-serwer-config/{accounts/nexus/group,passwd,ssh/…README,apparmor/nexus/local/{gs,qpdf},bin/*/bin/{README,live-README}.md,
  deploy/manifest.tsv,docs/otwarte-sprawy.md,hooks/{README.md,obowiazek_studia.py,studio_sesje.py},secrets/opisy-sekretow.tsv,
  tests/hooki/test_obowiazek_studia.py,vm/broker/live-README.md,vm/srodowiska.json}`.

Ślad usunięć skilli na serwerze (dziennik sudo): 11.10 05:19:28 `git checkout -- danaco-code-cli-config/skills`, 05:20:42 przeniesienie
przywróconych plików do kosza jako `…_skills-przywrocone-omylkowo`. Skutek: na serwerze `/etc/claude-code/.claude/skills` (dowiązanie
do `skills/`) udostępnia 9 pozycji katalogu zamiast 49 (brakują m.in. `haslo`, `haslo-nowe`, `haslo-usun`, `haslo-zmien`, `tryb`, `diagnostyka`,
`uprawnienia-i-tryby`, `sesja-*`). Czy to zamierzone — niewiadome; stan nieskomitowany.

Katalogi miejsc `danaco-*-config/*` — wszystkie identyczne na obu serwerach OPRÓCZ `danaco-lex-pl-config/silnik` (server: nowszy,
`terytorium.zapis=[]`, `ukryte` bez `/run` i `/tmp`; nexus: stara wersja z `zapis=["/tmp/konfiguracja-cli"]`, `ukryte` z `/run`, `/tmp`, `/etc/claude-code`).
`kontrola-kont/`, `szablony/`, `danaco-system-prompt-config/` i `opcje/` — identyczne (opcje: obie sumy `e3da66d9…`).

Sumy per katalog pierwszego poziomu (po poprawce sortowania) różnią się tylko tam, gdzie wypisano powyżej.

### 1.4 Czystość i opisy (standard katalogów)
- Brak `README.md`: `danaco-code-cli-config/opcje/`, `danaco-code-cli-config/danaco-e-kancelaria-config/`.
- `danaco-code-cli-config/README.md` (wykaz) opisuje jeszcze stary układ (`danaco-diagnostic/`, `danaco-nexus/` …), nie `-config`.
- `danaco-mcp-config/__pycache__/` istnieje (pusty) na serwerze; `code-cli/__pycache__/` w repozytorium i `bin/__pycache__/` w magazynie.
- `opcje/silnik.json` = bajt w bajt `opcje/code-cli.json` (zapas przejściowy, do usunięcia po zmianie nazwy w walidatorze).

---

## 2. Miejsca

### 2.1 Zgodność ze schematem (kontrola statyczna, bez uruchamiania `danaco-code-cli`)

Skrypt kontrolny w Pythonie (`-I`, tylko odczyt) przeszedł 21 katalogów miejsc na danaco-server (nexus ma identyczne poza lex-pl):
- Wszystkie 21 mają 8 plików obowiązkowych: `miejsce, zmienne, ustawienia, flagi, narzedzia, hooki, skille, instrukcja` (`*.json`).
- `polityka.json` (9. opcjonalny) ma 9 miejsc: diagnostic/asystent, e-kancelaria/{analiza,czat,lexarena,wyszukiwanie}, lynx/ai,
  nexus/{szybkie-pytanie,tlumacz}, pilot/eadmin-core. Brak w 12: console/kanal-glowny, lex/asystent, lex-pl/silnik,
  nexus/agent, pilot/hub-{czat,eadmin,eadmin-strumien}, wlasciciel/* (5).
- Pliki spoza schematu w każdym miejscu: `README.md`, `roznice-ze-startem.md`; w `wlasciciel/*` także katalog `agenci/` (ten dopuszcza schemat).
- Brak pozycji zabronionych (wg `zabronione:true` w katalogu opcji) w `zmienne`, `flagi`, `ustawienia`, `polityka`, `narzedzia.wbudowane`,
  `hooki.dodatkowe`; brak pozycji wyliczanych w plikach „surowych” (lista z tabeli schematu); brak zdublowania pozycji między `polityka.json` a
  `ustawienia.json` poza dopuszczonym wyjątkiem `permissions.defaultMode` (`konfiguracja_miejsca.py:36`).
- Polecenia hooków `dodatkowe` istnieją (5 miejsc wlasciciel/*, po 1 hooku). Ścieżki `instrukcja.json` (`podstawa`, `bloki`) istnieją
  (`zasady-<serwer>.md` w wlasciciel/* to zastępnik rozwijany przy składaniu; oba pliki `zasady-danaco-{server,nexus}.md` są w `wspolne/`).
- Odstępstwa od tekstu schematu (walidator je akceptuje): `miejsce.uruchomienie` ma wartości `aplikacja-cli` (16) i `sesja-wlasciciela` (5),
  schemat wymienia `aplikacja | terminal | usluga | wsadowe`; `konfiguracja_miejsca.py:41-42` dopuszcza oba zestawy. Pole `szablon` w `miejsce.json`
  spoza schematu. W 7 z 9 miejsc z polityką `polityka.permissions.defaultMode=bypassPermissions`, a `ustawienia.permissions.defaultMode=dontAsk` (w 2 pozostałych oba `bypassPermissions`).
  `language` w polityce miejsc to `polski`, w `/etc/claude-code/managed-settings.json` to `polish`.
- 6 miejsc (e-kancelaria ×4, diagnostic/asystent, lynx/ai, pilot/eadmin-core) nie ma `sposob` w `instrukcja.json` (instrukcję ustala aplikacja) — zgodnie z odciskiem.

### 2.2 Tabela miejsc

`serwery` z `miejsce.json`; „gdzie leży usługa” ustalone z jednostek systemd i procesów.

| Miejsce (projekt/miejsce) | `serwery` | Usługa leży na | Zgodność `serwery` | `polityka.json` | Złożone (czas) | Rewizja w odcisku | Źródło nowsze od złożenia? |
|---|---|---|---|---|---|---|---|
| console/kanal-glowny | server | server (3 jednostki console) | tak | nie | 15:11:12 | 2c0712a | nie (14:17) |
| diagnostic/asystent | nexus, server | oba (`danaco-diagnostic`) | tak | tak | 15:11:41 (server), 15:11:54 (nexus) | 2c0712a / 5ecd8e5 | nie |
| e-kancelaria/analiza | server | server | tak | tak | 15:11:42 | 2c0712a | nie |
| e-kancelaria/czat | server | server | tak | tak | 15:11:15 | 2c0712a | nie |
| e-kancelaria/lexarena | server | server | tak | tak | 15:11:16 | 2c0712a | nie |
| e-kancelaria/wyszukiwanie | server | server | tak | tak | 15:11:16 | 2c0712a | nie |
| lex/asystent | server | server (`danaco-lex-asystent`) | tak | nie | 15:11:17 | 2c0712a | nie |
| lex-pl/silnik | server | server (`danaco-lex-silnik`) | tak | nie | 15:49:48 | 2c0712a | TAK: źródło 15:50:16 (28 s później) |
| lynx/ai | server | server (`danaco-lynx-ai`) | tak | tak | 15:11:42 | 2c0712a | nie |
| nexus/agent | nexus | nexus | tak | nie | 15:11:56 (nexus) | 5ecd8e5 | nie |
| nexus/szybkie-pytanie | nexus | nexus | tak | tak | 15:11:55 | 5ecd8e5 | nie |
| nexus/tlumacz | nexus | nexus | tak | tak | 15:11:55 | 5ecd8e5 | nie |
| pilot/eadmin-core | server | server | tak | tak | 15:11:41 | 2c0712a | nie |
| pilot/hub-czat | server | server (`danaco-hub`) | tak | nie | 15:11:13 | 2c0712a | nie |
| pilot/hub-eadmin | server | server | tak | nie | 15:11:13 | 2c0712a | nie |
| pilot/hub-eadmin-strumien | server | server | tak | nie | 15:11:14 | 2c0712a | nie |
| wlasciciel/admin-aplikacja | nexus, server | oba | tak | nie | 15:11:04 / 15:11:47 | 2c0712a / 5ecd8e5 | nie |
| wlasciciel/admin-terminal | nexus, server | oba | tak | nie | 15:11:06 / 15:11:48 | j.w. | nie |
| wlasciciel/agent-aplikacja | nexus, server | oba | tak | nie | 15:11:07 / 15:11:50 | j.w. | nie |
| wlasciciel/agent-terminal | nexus, server | oba | tak | nie | 15:11:09 / 15:11:51 | j.w. | nie |
| wlasciciel/diagnostic-terminal | nexus, server | oba | tak | nie | 15:11:10 / 15:11:52 | j.w. | nie |

Wszystkie złożone mają `uklad: "nowy"`, `do_uzupelnienia: []`; `tryb` = `nakladka` (console, lex/asystent, pilot/hub-*, wlasciciel/*) albo `pelne`.
Źródło „nowsze od złożenia” oceniano po czasie modyfikacji najnowszego pliku katalogu miejsca; wspólne wejścia (`opcje/code-cli.json` z 15:43,
`danaco-system-prompt-config` z 14:17, `szablony`) nie są uwzględnione w odcisku — `opcje/code-cli.json` jest nowsze (15:43) od złożeń z 15:11, co
nie musi zmieniać wyniku (katalog opcji zawiera wartości startowe i walidację), ale `--porownaj` tego nie potwierdził (patrz sekcja 8).

Złożone miejsca ze starego układu, wciąż w `/<serwer>/danaco-services/code-cli/miejsca/` (`uklad` brak, rewizja `57f3f36`, 11.10 07:05):
- server: `e-kancelaria/kontrola-kont`, `e-kancelaria/lexarena-ocena`, `…/lexarena-runda`, `…/lexarena-skrypt`;
- nexus: `nexus/kontrola-kont`.
Z nich w użyciu jest `e-kancelaria/kontrola-kont` (`/usr/local/sbin/ekancelaria-alarm.py:44`).
Każde miejsce ma katalog `poprzednia/` (kopia poprzedniego złożenia).

### 2.3 Stary układ i `profile/`

Nadal istnieją (obie maszyny, identyczne): `danaco-code-cli-config/danaco-{console,diagnostic,e-kancelaria,lynx,nexus,pilot,wlasciciel}/`,
`profile/` (8 rodzajów, 21 plików), `templates/` (czat, kod), `przydzialy/` (konsola.json), `danaco-console/programy-konsoli.json`.
Nadal używane:
- jednostki Console (`danaco-console`, `-podglad`, `-studio`) mają `DANACO_PROGRAMS_ASSIGNMENT=/danaco-server/danaco-config/danaco-code-cli-config/danaco-console/programy-konsoli.json`;
- produkcyjny panel Diagnostic czyta stary układ: `/danaco-server/danaco-diagnostic/app/danaco_diagnostic/config_rejestr.py:172` (`danaco-code-cli-config/danaco-{projekt}/{miejsce}`)
  i `:175` (`profile/<rodzaj>`) — nowy układ wejdzie z gałęzią `funkcja-silnik-panel` (niewydaną);
- `ekancelaria-alarm.py` (patrz wyżej) i `nexus/kontrola-kont`.
Dlatego stary układ jeszcze nie może zostać usunięty (faza 4).

---

## 3. Powiązania z Claude / Code CLI

Metoda: `systemctl cat` wszystkich jednostek, `systemctl show` usług istotnych, `/proc/<pid>/environ` (tylko `PATH`, `CLAUDE_BIN`, `NEXUS_CLAUDE_BIN`),
crontaby i `/etc/cron*` (brak wpisów z Claude), `/usr/local/{s,}bin`, kod w katalogach działających usług, nazwy zmiennych w plikach `.env`.
Liczby „ponad 45 powiązań” nie udało się odtworzyć jednym wyszukiwaniem: wyliczono poniżej ok. 40 odrębnych powiązań (jednostki, skrypty, konta).
Stary snapshot Diagnostic `…/danaco-diagnostic/data/danaco-config/kod.json` (12:22) jest nieaktualny (np. wskazuje jeszcze `/usr/local/bin/claude` w lex-asystent).

Legenda: „Magazyn” = binarka `code-cli/…` (wersje/bin); „Miejsce” = złożone `code-cli/miejsca/…/polecenie.json` przez `danaco-code-cli polecenie`/nakładkę.

### 3.1 danaco-server

| Powiązanie | Czym woła (ścieżka, plik:wiersz) | Magazyn | Miejsce | Stan usługi |
|---|---|---|---|---|
| `danaco-console`, `-podglad`, `-studio` (3 jednostki, Go) | binarka zawiera `/usr/local/sbin/danaco-code-cli`; `DANACO_PROFILE_MAIN_CHANNEL=console/kanal-glowny` (drop-in `miejsce-code-cli.conf`) | tak | tak (console/kanal-glowny, nakładka) | active (od 07:04) |
| `danaco-hub` | `…/danaco-pilot/environments/production/app/aplikacja/aplikacja/miejsce_code_cli.py:16` → `danaco-code-cli polecenie pilot/hub-{czat,eadmin,eadmin-strumien}` | tak | tak | active (od 15:01) |
| `danaco-eadmin-core` | `…/app/eadmin-core/miejsce_code_cli.py:16` → `polecenie pilot/eadmin-core`; drop-in `50-danaco-miejsce-pilot-eadmin-core.conf` (BindReadOnlyPaths polityki) | tak | tak | active |
| `danaco-lynx-ai` | `…/danaco-lynx/environments/production/app/ai/miejsce_code_cli.py:16` → `polecenie lynx/ai`; drop-in `50-danaco-miejsce-lynx-ai.conf` | tak | tak | active |
| `danaco-lex-silnik` | `…/danaco-lex-pl/repositories/konta/silnik/petla.py:39` `PROGRAM_CLAUDE = $LEX_SILNIK_CLAUDE_BIN \|\| /danaco-server/danaco-services/code-cli/bin/claude-produkcja`; `serwer.py:534,577` | tak | NIE (miejsce `lex-pl/silnik` złożone, ale nieużywane) | active; kod bierze polecenie z PROGRAM_CLAUDE, nie z miejsca |
| `danaco-lex-asystent` | `…/danaco-lex/environments/production/asystent/app/asystent.py:24,81,105` `CLAUDE_BIN` ze środowiska (`/etc/danaco/secrets/danaco-lex/asystent.env`: `CLAUDE_BIN=…/code-cli/bin/claude-produkcja`) | tak | NIE (`lex/asystent` złożone, nieużywane) | active |
| `ekancelaria-silnik` | `…/e-kancelaria-app/environments/production/danaco-core-lexai-pro/silnik/serwer.py:1332,1857,1988` `"claude","-p"` przez PATH; PATH procesu `…/environments/production/bin:/usr/local/bin:/usr/bin:/bin`; `production/bin/claude` → `code-cli/bin/claude-produkcja` | tak | NIE (e-kancelaria/{analiza,czat,lexarena,wyszukiwanie} złożone, nieużywane) | active (od 12:28) |
| `ekancelaria-silnik-przedsionek` | to samo, `staging/danaco-core-lexai-pro/silnik/serwer.py`; PATH `…/staging/bin:…`; `staging/bin/claude` → `claude-przedsionek` | tak | NIE | active |
| `ekancelaria-alarm` + `-szybki` (timery) | `/usr/local/sbin/ekancelaria-alarm.py:43-44` → `danaco-code-cli polecenie e-kancelaria/kontrola-kont` | tak | tak, ale miejsce w STARYM układzie (rewizja 57f3f36), nie `kontrola-kont/danaco-server.json` | oba timery active (waiting), usługi inactive |
| `danaco-diagnostic` (server) | `asystent_proces.py`/`asystent_miejsce.py` → `polecenie diagnostic/asystent` | tak | tak | active |
| Sesje właściciela admin/agent (aplikacja i terminal) | `~/.claude/remote/ccd-cli/*` i `~/.local/bin/claude` → `code-cli/bin/claude-nakladka` → `miejsca/wlasciciel/<konto>-<tryb>/polecenie.json`; proces: `bwrap … code-cli/wersje/2.1.296/claude … miejsca/wlasciciel/admin-aplikacja/instrukcja.txt` | tak | tak | działa (potwierdzone w `pgrep`) |
| Konto diagnostic (terminal) | `~/.local/bin/claude` → nakładka (brak `ccd-cli`) | tak | tak | j.w. |
| `danaco-sesja-hook`, `danaco-przejmij-sesje` | `SILNIK = /<host>/danaco-services/code-cli/bin/claude` (`…hooks/server/danaco-sesja-hook:33`, `danaco-przejmij-sesje:33`) | tak (bin/claude) | nie | narzędzia |
| `danaco-code-cli-automat.service/.timer` | `ExecStart=/usr/local/sbin/danaco-code-cli automat` | tak | nie | timer active (03:30) |
| `danaco-code-cli-przejmij-aplikacje@{admin,agent}.path/.service` | `danaco-code-cli przejmij-aplikacje %i` | tak | nie | path active (waiting) |
| `/usr/local/sbin/danaco-konto` | szablony `konta/<wzorzec>/ustawienia-<serwer>.json` (nie woła Claude) | — | — | narzędzie |
| `danaco-sesje-czysc.service/.timer` | czyści sesje Claude (nie woła binarki) | — | — | timer active |
| Konfiguracja PATH kont | `/etc/environment` i `env.PATH` w `~/.claude/settings.json` (admin, agent, diagnostic): `code-cli/bin` na początku | tak | nie | zgodne z celem |

Wołają starą instalację albo mogą ją wywołać (danaco-server):

| Powiązanie | Szczegóły |
|---|---|
| `/usr/local/bin/claude` | dowiązanie z 7.10 22:29 → `/danaco-server/danaco-services/claude-code/bin/claude-uslugi` → `versions/2.1.284` (sha256 `5cd90aab…`) |
| PATH jednostek systemd | `danaco-hub`, `danaco-console`, `danaco-lynx-ai`, `danaco-eadmin-core`, `danaco-lex-asystent`: `PATH=/usr/local/sbin:/usr/local/bin:…` (bez `code-cli/bin`) — każde wywołanie `claude` po nazwie trafi w 2.1.284. Dziś nic z nich nie woła po nazwie (Hub: `most_watcher.py:296` `shutil.which("claude")` dotyczy komputera Windows) |
| `sudo -u admin bash -lc 'command -v claude'` | zwraca `/usr/local/bin/claude`: `sudo` nie czyta `/etc/environment` (PAM), więc `code-cli/bin` nie wchodzi do PATH; nieinteraktywne polecenia przez `ssh admin@…`/`sudo` używają starej wersji |
| `danaco-claude-aktualizacja.service/.timer` | `/etc/systemd/system/`, `ExecStart=…/claude-code/aktualizuj.sh` (dowiązanie do `danaco-serwer-config/claude-code/server/aktualizuj.sh`); timer `disabled`, usługa `static` |
| e-kancelaria `serwer.py:971` (obie wersje) | `ODCZYT_W_PIASKOWNICY = ("/danaco-server/danaco-services/claude-code", …)` — piaskownica dopuszcza odczyt starej instalacji; usunięcie katalogu wymaga zmiany kodu |
| `/etc/gitconfig` | `safe.directory = /danaco-server/danaco-services/claude-code/danaco-plugin` (bez źródła w repozytorium) |
| `/etc/apparmor.d/danaco-agent-sesja:48-49` | pozwala na `uruchamiacz-aplikacji` z repozytorium (profil wczytany 15:47, zgodny z repozytorium) |
| `/usr/local/sbin/danaco-uruchamiacz-aplikacji` | dowiązanie do `danaco-code-cli-config/code-cli/uruchamiacz-aplikacji` (plik 11.10 05:39, 29 KB) — nic w jednostkach i hookach go nie woła (z wyjątkiem AppArmor); przeznaczony do usunięcia |
| Pilot `…/danaco-pilot/environments/production/app/aplikacja/konfiguracja/mcp-eadmin.json:18` | serwer MCP `danaco-programy` wskazuje `/danaco-server/danaco-services/claude-code/danaco-plugin/danaco-plugin/mcp/danaco-programy.py` — ta ścieżka NIE istnieje (brak katalogu `danaco-plugin` w starej instalacji); plik edytowany z zakładki konfiguracji eadmin; także komentarz `konfiguracja/hub.env.wzorzec:29` (`DANACO_HUB_CLAUDE=/usr/local/bin/claude`) |
| `danaco-core/…/lexai-pro/data/baza-lex/pan-paragraf/serwer_czat.py:16,69` (też `repositories/baza-lex-silnik/dane/pan-paragraf/serwer_czat.py`) | domyślne `CLAUDE_BIN=/home/ubuntu/.local/bin/claude`; brak jednostki, martwy kod w katalogu danych |
| `/danaco-server/danaco-services/claude-code/` | 963 MB, wersje 2.1.284/293/295/296, `wersja-uslug`=2.1.284 |

Bezpośrednie API (nie Code CLI, poza zakresem przepięcia): `e-kancelaria-app/repositories/aplikacja/worker/src/lib/claude.ts:4` (Worker),
`danaco-aio/…/apps/api/src/modules/ai/claude.service.ts`; w pilocie tylko `test_konfig.py`.

### 3.2 danaco-nexus

| Powiązanie | Czym woła | Magazyn | Miejsce | Stan usługi |
|---|---|---|---|---|
| `danaco-nexus-api`, `danaco-nexus-worker` (produkcja) | `NEXUS_CLAUDE_BIN=/danaco-nexus/danaco-services/code-cli/bin/claude-produkcja` (`/etc/danaco/secrets/danaco-nexus-1.0/nexus/production/nexus.env`, potwierdzone w `/proc`); kod `backend/nexus/agent/runner.py:912` | tak | NIE (nexus/{agent,szybkie-pytanie,tlumacz} złożone, nieużywane przez kod — brak odwołań do `danaco-code-cli` w `backend`) | active |
| `danaco-nexus-przedsionek`, `danaco-nexus-worker-przedsionek` | `NEXUS_CLAUDE_BIN=…/claude-przedsionek` (staging) | tak | NIE | active |
| `danaco-nexus-kontrola.service` (`nexus-cli.sh doctor --cykliczny`) | `…/production/nexus/app/deploy/nexus-cli.sh:87` czyta `/danaco-nexus/danaco-config/secrets/danaco-nexus-1.0/nexus/production/nexus.env` | — | — | FAILED (16:00:36, kod 1: plik nie istnieje; sekrety przeniesione do `/etc/danaco/secrets`) |
| `danaco-diagnostic` (nexus) | `asystent_miejsce.py:1` → `polecenie diagnostic/asystent` | tak | tak | active |
| Sesje właściciela admin/agent/diagnostic | `~/.local/bin/claude` i `ccd-cli/*` → nakładka | tak | tak | zgodne z celem |
| `danaco-code-cli-automat`, `danaco-code-cli-przejmij-aplikacje@{admin,agent}.path` | `danaco-code-cli` | tak | nie | active |
| `/usr/local/sbin/danaco-claude-code-pilnuj` + `danaco-claude-code-pilnuj.{path,service,timer}`, `danaco-claude-code-najnowsza.{service,timer}` | strażnik starej instalacji (`pilnuj` ma `URUCHAMIACZ=/usr/local/sbin/danaco-uruchamiacz-aplikacji`, `KATALOG=/danaco-nexus/danaco-services/claude-code`) | nie | nie | wszystkie `disabled`/`static`, nieaktywne |
| `/danaco-nexus/danaco-services/claude-code/` | 246 MB; `bin/claude` → `ccd-cli/2.1.286` (te same bajty co magazyn, suma `f32ff96f…`), `ccd-cli/2.1.293`; `stan.json` (12:30) wciąż opisuje „dowiązania admin/agent: uruchamiacz Code CLI” | — | — | pozostałość |
| `/usr/local/bin/claude` | nie istnieje; PATH w `/etc/environment` zaczyna się od `code-cli/bin` | — | — | zgodne z celem |
| `/etc/gitconfig`, `/etc/danaco/przeprowadzka-montowania.tsv` | odwołania do `…/claude-code` (porządkowe) | — | — | pozostałość |
| `danaco-sieroty-ubij` | wzorzec procesów `…/claude-code/`, `…/code-cli/(bin|wersje)/` | — | — | narzędzie |
| Nexus 2.0 (`nexus-ai`, `nexus-chat`, `nexus-search`) | brak odwołań do `claude`/`code-cli`/`anthropic` w kodzie (wyjątek zatwierdzony wg `config_raport.py:206`) | — | — | — |

---

## 4. Magazyn `code-cli`

| Cecha | danaco-server | danaco-nexus |
|---|---|---|
| `przypiecia.json` — przedsionek / produkcja | 2.1.296 (10.10 14:13:58Z) / 2.1.296 (10.10 14:33:14Z) | 2.1.296 (10.10 14:11:24Z) / 2.1.296 (10.10 14:33:37Z) |
| sprawdzenia | przedsionek 10.10 23:18:30Z ok; produkcja 10.10 14:33:14Z ok | przedsionek 10.10 23:18:49Z ok; produkcja 10.10 14:45:23Z ok |
| `sumy` w przypięciach | 2.1.296 `24972e3b…` | 2.1.289 `a186b99e…`, 2.1.296 `24972e3b…` |
| wersje na dysku | `2.1.296/claude`, `2.1.296/claude.przed-lata-tozsamosci` | `2.1.289/claude`, `2.1.296/claude` |
| `sha256sum` binarki | `f32ff96f…1756626` (oba pliki identyczne) | 2.1.296: `f32ff96f…1756626`; 2.1.289: `04e5dd5e…73f9263` |
| `bin/claude`, `claude-produkcja`, `claude-przedsionek` | → `../wersje/2.1.296/claude` (3 dowiązania) | to samo |
| `bin/claude-nakladka`, `przekaznik_sesji.py` | = źródło w `code-cli/` (bajt w bajt), 14:16 | to samo |
| automat | `stan-automatu.json`: dostępna 2.1.296, „aktualne”, `wycofane` puste | podobnie |
| wersja uruchomiona | `claude --version` = `2.1.296 (Claude Code)` | to samo |

Wyjaśnienie sum: wpis `sumy` to suma wydania z manifestu (kod `danaco-code-cli`, funkcja `zainstaluj_sprawdzony`: porównanie sumy pobranego pliku z manifestem,
potem `ustaw_limit` i zapis `przypiecia["sumy"]`). Binarka w magazynie jest PO nałożeniu limitu agentów, więc `sha256sum` pliku nie równa się sumie
z manifestu: `cmp -l` oryginał (`claude-code/versions/2.1.296/claude`, `24972e3b…` = manifest) vs magazyn daje dokładnie 28 różniących się bajtów — zgodnie z
`przekazanie-sesji-2e61e2b8.md:73`. To zgodne z projektem, ale prosty test `sha256sum` vs `przypiecia.json` zawsze będzie „niezgodny”.

Uwagi:
- `claude.przed-lata-tozsamosci` (257 MB) jest identyczny z `claude` (cmp bez różnic) — zbędna kopia, wpisana do usunięcia w fazie 4.
- nexus `wersje/2.1.289` nie jest przypięta (poprzednia produkcja z 10.10 14:33; reguła `sprzataj`: 24 h) — przeterminowana.
- `bin/__pycache__/` w magazynie danaco-server (z `claude-nakladka`), wpisane do usunięcia.
- Rozmiary: magazyn server 503 MB / nexus 485 MB; stara instalacja server 963 MB / nexus 246 MB.
- Automat: wynik testu przedsionka z 10.10 23:18 zawiera „katalog opcji: 32 opcji” (sprzed `code-cli.json`); następny test dopiero przy nowej wersji.
- `danaco-code-cli stan`/`sprawdz produkcja` nie uruchamiane (patrz sekcja 8).

---

## 5. `/etc/claude-code/managed-settings.json`

Źródło NIE leży w `danaco-serwer-config`, tylko w `danaco-code-cli-config/managed/<serwer>/managed-settings.json`
(`deploy/manifest-zarzadzane.tsv:3,5`, wdrożenie `danaco-zarzadzane-wdroz`).

| | danaco-server | danaco-nexus |
|---|---|---|
| plik w `/etc` | 5102 B, 11.10 14:05, sha256 `97162fa7…` | 6032 B, 11.10 14:05, sha256 `28db6825…` |
| źródło | `managed/danaco-server/managed-settings.json` (5102 B, 06:58) | `managed/danaco-nexus/managed-settings.json` (6032 B, 07:04) |
| różnica | brak (`cmp`: bajt w bajt) | brak |
| klucze | `claudeMdExcludes`, `env`, `hooks`, `language` | to samo |
| hooki wskazane | 8 poleceń, wszystkie istnieją i są wykonywalne (`/usr/local/sbin/danaco-{jednokrotne-testy,jezyk,po-zapisie,praca,programs,secrets,sesja,straze}-hook`, dowiązania do `danaco-serwer-config`) | 10 poleceń, wszystkie istnieją (dodatkowo `danaco-obowiazek-przegladu-hook`, `danaco-obowiazek-studia-hook`) |
| inne | `/etc/claude-code/managed-settings.d/` pusty (od 22.09); `/etc/claude-code/.claude/skills` → `skills/` (9 pozycji) | brak `managed-settings.d`; `skills/` → 49 pozycji |
| `CLAUDE.md` | brak w `/etc` (zgodnie z notatką); `managed/danaco-nexus/CLAUDE.md` w repozytorium (23954 B) | brak w `/etc` |

Dawne hooki `danaco-obowiazek-opisu-hook`, `danaco-straz-licencji-hook` — brak w obecnych ustawieniach. Polityka server nie zawiera hooków
`obowiazek-*` (istnieje `hooks/obowiazek_studia.py` w repozytorium, różny między klonami). Plik zarządzany jest zgodny z repozytorium;
`managed/` jest śledzone i bez zmian względem `HEAD` (`git status -- managed` pusty na obu klonach).

---

## 6. Katalog `opcje/code-cli.json`

| Miara | danaco-server | danaco-nexus |
|---|---|---|
| sha256 | `e3da66d96bc3e2617f47692c6b835a530e04b395d294f4db020d309275d5d054` | identyczna |
| `opcje/silnik.json` | identyczny z `code-cli.json` | identyczny |
| rozmiar, czas | 1 137 877 B, 11.10 15:43 | to samo |
| liczba pozycji | 1178 | 1178 |
| `edytowalna=true` / `false` | 1025 / 153 | 1025 / 153 |
| `zabronione=true` | 61 (zgodne z `decyzja=zabronione`) | 61 |
| `wyliczana=true` | 35 | 35 |
| `start` wypełniony (dowolna wartość różna od null) | 137 (wlasciciel 121, aplikacje 115, oba 99) | 137 |
| w tym `start` = `false` dla 6 zabronionych narzędzi | Artifact, PushNotification, RemoteTrigger, SendFeedback, ShareOnboardingGuide, Workflow | — |
| `ustawia_silnik` ze startem | 0 (poprawka z przekazania e12d41a6 JEST zainstalowana, plik 15:43) | 0 |
| `do_decyzji` (7) ze startem | 0 (PostToolUseFailure, SendUserFile, autoCompactWindow, CLAUDE_CODE_MAX_RETRIES, …DISABLE_AGENT_VIEW, …ENABLE_TASKS, …MCP_ALLOWLIST_ENV) | 0 |
| rodzaje | zmienna 494, ustawienie 243, zmienna_ogolna 227, flaga 79, narzędzie 46, zdarzenie_hooka 33, pole_profilu 28, pole_miejsca 28 | j.w. |
| `zakazane_wartosci` | 2 (`CLAUDE_CODE_EXTRA_BODY` z kluczem `system`; `NODE_TLS_REJECT_UNAUTHORIZED=0`) | j.w. |
| z `plik_polityki` | 912 | 912 |
| grupy | 53 | 53 |

Pole `start` jest zawsze słownikiem `{wlasciciel, aplikacje}`; „wypełniony” policzono jako wartość inna niż `null` (obejmuje `false` oraz tekstowe zastępniki
typu `<katalog miejsca>/profil` dla pozycji wyliczanych). Katalog zgodny z wykazem (1178; 61 zabronionych; 176 `ustawic`).

---

## 7. Straż pakietów i konfiguracji — ostatnie 24 h (od 10.10 ok. 16:20 UTC)

| Źródło | danaco-server | danaco-nexus |
|---|---|---|
| `journalctl -t danaco-straz-pakietow` | 0 wpisów | 5 wpisów: 4 odmowy, 1 zatwierdzenie (swaks, akceptacja właściciela w sesji; 10.10 20:16 UTC). Odmowy: nowe pakiety perl (`libnet-dns-perl`, `libnet-dns-sec-perl`, `libnet-libidn-perl`, `libdigest-bubblebabble-perl`, `libperl4-corelibs-perl`) jako zależności swaks — wszystkie z jednego ciągu instalacji |
| `danaco-haslo` | ok. 112 wpisów: 96× `wynik=N`, 3 odblokowania sesji, 2× „odmowa: żądanie w złym kształcie”, 4 nieudane próby odblokowania, 1× „odmowa: ustawienie hasła, hasło już ustawione” | ok. 110 wpisów: 96× `wynik=N`, 9 odblokowań sesji, brak odmów |
| `danaco-zasady-hook` | brak | 9 wpisów informacyjnych (wczytanie `/etc/danaco/zasady/nexus.md`) |
| `danaco-poczta-straznik.py` | 22× „bez uwag” | 0 |
| `danaco-porzadek-kontrola` | 1 przebieg | 2 przebiegi |
| AppArmor `DENIED` (dziennik jądra) | 6749, głównie profil `who` (6387, `open`), `danaco-agent-sesja` 216 (ptrace 110, exec 66, mkdir 40: `/run/user/1002/cc-socks/`), `unpriv_bwrap` 54, `dig` 28. Odmowy `exec` hooków przez `danaco-agent-sesja` (`danaco-sesja-hook`, `danaco-secrets-hook`, `danaco-jezyk-hook`, `straze.py`, `wejscie-hookow.sh`) tylko 04:15–04:32 UTC; od przeładowania profilu brak | 10680: `who` 10401, `dig` 107, `unpriv_bwrap` 94, `iotop-c` 30 |

Straż konfiguracji, straż kasowania i hooki `danaco-straze-hook`/`danaco-praca-hook` nie zapisują odmów w dzienniku pod własnym tagiem (zapis w transkryptach sesji
`sesja.jsonl`), więc ich odmów nie da się policzyć z `journalctl`.

---

## 8. Czego nie udało się sprawdzić

1. `danaco-code-cli zloz --sprawdz` i `--porownaj` — NIE uruchomiono. Pierwsza próba (`/usr/local/sbin/danaco-code-cli --help` z tej sesji) została odrzucona przez straż trybu
   pracy: „Praca masowa jest zablokowana poleceniem właściciela /agenci edit off (skrypt /usr/local/sbin/danaco-code-cli zapisuje pliki w pętli)”. Uznano to za granicę i nie obchodzono
   (ponowienie przez `ssh admin@… sudo` byłoby obejściem straży). Zamiast tego: kontrola statyczna schematu (sekcja 2.1), odcisk `odcisk.json` (rewizja, `uklad`,
   `do_uzupelnienia=[]`) i porównanie czasów. Poprawność `zloz --sprawdz` oraz dokładne `--porownaj` (zgodność złożenia z bieżącym źródłem, także dla `opcje/code-cli.json`
   zmienionego po złożeniu) pozostają do wykonania przez właściciela (`/tryb edit on`) albo agenta z odblokowaną sesją.
2. `danaco-code-cli stan`, `sprawdz produkcja` — jw. (zastąpione ręcznym odczytem `przypiecia.json`, `stan-automatu.json`, `sha256sum`).
3. Rzeczywisty stan GitHuba (`git fetch` nie wykonywano) i zgodność `HEAD` z `origin/main`.
4. Przeszukanie kodu: zadanie w tle (grep po `danaco-projects` bez `repositories`, `releases`, `data`) skończyło się po ok. 12 minutach: 147 trafień, w większości transkrypty sesji `.claude-eadmin*/projects/*.jsonl`; wartościowe trafienia ujęto w sekcji 3 (m.in. `mcp-eadmin.json`). Przeszukano ponadto: jednostki systemd obu serwerów,
   `/usr/local/{s,}bin`, crontaby, kod katalogów działających usług (lex-pl/konta/silnik, e-kancelaria silnik, lex/asystent, pilot eadmin-core i hub, lynx/ai,
   console, danaco-diagnostic, nexus 1.0 `app/backend` i `app/deploy`, nexus 2.0 `nexus-ai/-chat/-search`), pliki `.env` (tylko nazwy zmiennych). Nie przeszukano
   `repositories/` ani `releases/` pozostałych projektów (aio, akta, core poza lexai-pro, group, mail, lex-instytucje), kodu Windows (komputer właściciela) ani
   wnętrza maszyn wirtualnych (`danaco-srodowisko`). Konfiguracji `/danaco-nexus/danaco-projects/danaco-nexus-1.0/environments/production/nexus/config` nie odczytano (brak uprawnień).
5. Odmowy straży konfiguracji i kasowania — niedostępne w dzienniku (sekcja 7).
6. Skutek braku części skilli zarządzanych na danaco-server (49 vs 9): nie sprawdzano, czy komendy `/haslo`, `/tryb` działają na serwerze przez inne źródło.
7. Zgodność panelu Diagnostic po wydaniu (gałąź `funkcja-silnik-panel`) — poza zakresem, gałąź niewydana.

---

## Rozbieżności z celem

Priorytety: P1 — blokuje wspólny commit/wydanie lub psuje działanie; P2 — niezgodność z docelowym układem wymagająca działań przed fazą 4; P3 — porządek.

### P1
1. Klony `danaco-config` rozjechane i nieskomitowane. Nowy układ (21 miejsc, `szablony`, `kontrola-kont`, `opcje`, `danaco-system-prompt-config`, nakładka, moduły składania, naprawa `/haslo`) jest
   tylko w drzewie roboczym obu klonów (32 ścieżki `??`, 61–64 `M`). `HEAD` różne (`2c0712a` vs `5ecd8e5`); nexus rozbieżny z `origin/main` (+2/−1). Jeden commit „po całości” trzeba zrobić na jednym klonie,
   a drugi doprowadzić do identyczności (w tym `lex-pl/silnik/miejsce.json`, `profil.json` sesji prostej, studio projektowe).
2. Klon danaco-server: 526 nieskomitowanych usunięć śledzonych plików (497 w `skills/`, 1 w `code-cli/tests/`, 14 w `tests/` code-cli-config, 4 w `danaco-mcp-config/tests`, 10 w `danaco-serwer-config/tests`),
   ślad: `git checkout -- skills` 05:19 i przeniesienie do kosza 05:20 jako „przywrocone-omylkowo”. Commit z serwera skasuje skille i testy nexusowi; commit z nexusa przywróci je na serwerze.
   Skutek już dziś: `/etc/claude-code/.claude/skills` na danaco-server udostępnia 9 z 49 pozycji katalogu `skills/` (brak m.in. `haslo*`, `tryb`). Wymaga decyzji właściciela, co jest wzorcem.
3. `danaco-nexus-kontrola.service` w stanie failed (16:00:36): `nexus-cli.sh:87` czyta usunięty `/danaco-nexus/danaco-config/secrets/danaco-nexus-1.0/nexus/production/nexus.env`
   (sekrety są w `/etc/danaco/secrets`); alarm `OnFailure` uruchomiony.
4. Stara instalacja nadal wygrywa po nazwie: `/usr/local/bin/claude` (danaco-server) → 2.1.284; PATH jednostek systemd (`hub`, `console`, `lynx-ai`, `eadmin-core`, `lex-asystent`) i `sudo -u admin` nie zawierają
   `code-cli/bin` (`/etc/environment` działa tylko przez PAM). Cel: wszystko woła magazyn `code-cli`. Dziś nic krytycznego nie woła po nazwie, ale każde `claude` w skrypcie lub zdalnym `ssh`/`sudo` uruchomi 2.1.284.

### P2
5. Usługi wołające binarkę magazynu bezpośrednio, mimo złożonych miejsc: `danaco-lex-silnik` (`petla.py:39`, miejsce `lex-pl/silnik`), `danaco-lex-asystent` (`asystent.py:24`, miejsce `lex/asystent`),
   `ekancelaria-silnik` i `-przedsionek` (`serwer.py:1332,1857,1988` przez PATH `…/bin/claude`, miejsca `e-kancelaria/*`), Nexus 1.0 (`NEXUS_CLAUDE_BIN`, miejsca `nexus/*`). Miejsca są złożone, ale konfiguracja
   z panelu (zmienne, ustawienia, flagi, instrukcje, narzędzia) dla tych usług nie ma skutku; dotyczy ich także zasada „wszystko ustawiane z panelu”.
6. `lex-pl/silnik`: złożone (15:49:48) starsze od źródła (15:50:16) — trzeba złożyć ponownie; klon nexus ma starą wersję `miejsce.json` (rozjazd klonów); nazwa zawiera słowo zakazane „silnik” (propozycja `wyszukiwanie`).
7. Stary układ nadal w użyciu: `ekancelaria-alarm.py:44` → `e-kancelaria/kontrola-kont` (złożone 07:05, rewizja `57f3f36`), analogicznie `nexus/kontrola-kont`; trzy jednostki Console czytają
   `danaco-console/programy-konsoli.json`; produkcyjny Diagnostic czyta `danaco-<projekt>/` i `profile/` (`config_rejestr.py:172,175`). Do czasu przepięcia i wydania panelu faza 4 (usunięcie starego układu) jest zablokowana.
8. `danaco-mcp-config` nie przemianowany na `danaco-mcp-programs-config` (dokumentacja już nową nazwą; stała `KATALOG_SERWEROW_MCP` w `profil_prosty.py`, jednostki Console używają starej ścieżki `danaco-mcp-config/danaco-programs.py`).
9. Pozostałości starej instalacji do usunięcia (po zgodzie właściciela): `/danaco-server/danaco-services/claude-code` (963 MB), `/danaco-nexus/danaco-services/claude-code` (246 MB; `stan.json` wciąż opisuje „uruchamiacz Code CLI”),
   jednostki `danaco-claude-aktualizacja.{service,timer}` (server), `danaco-claude-code-{pilnuj,najnowsza}.*` + skrypt `danaco-claude-code-pilnuj` (nexus), `/usr/local/sbin/danaco-uruchamiacz-aplikacji` (oba),
   `code-cli/uruchamiacz-aplikacji`, wpis AppArmor `danaco-agent-sesja:48-49`, `danaco-serwer-config/claude-code/`, `safe.directory …/claude-code/danaco-plugin` w `/etc/gitconfig` (oba), odwołanie
   `ODCZYT_W_PIASKOWNICY` w e-kancelaria `serwer.py:971` (wymaga zmiany kodu przed usunięciem katalogu).
9a. Pilot: `konfiguracja/mcp-eadmin.json:18` wskazuje nieistniejący `/danaco-server/danaco-services/claude-code/danaco-plugin/…/danaco-programy.py` (martwa ścieżka starej instalacji); `hub.env.wzorzec:29` zawiera `/usr/local/bin/claude`. Poprawić przy przepinaniu Hub na miejsca i przed usunięciem `claude-code`.
10. `danaco-serwer-config/deploy/manifest.tsv` na danaco-server nie zawiera 3 wpisów obecnych na nexusie (`25-danaco-zdalne.conf`, `danaco-srodowisko-zdalne`, `danaco-srodowisko`); `danaco-config-wdroz --sprawdz` na serwerze po zsynchronizowaniu klonów wykaże różnice.
11. Nie zweryfikowano `zloz --sprawdz`/`--porownaj` (blokada trybu pracy); do wykonania przed „commitem po całości”. `opcje/code-cli.json` (15:43) jest nowsze od wszystkich złożeń (15:11).

### P3
12. Miejsca: pole `miejsce.uruchomienie` w danych (`aplikacja-cli`, `sesja-wlasciciela`) różni się od wartości w schemacie (walidator przyjmuje oba zestawy); pole `szablon` spoza schematu; w 7 miejscach
    `polityka.permissions.defaultMode=bypassPermissions` obok innego trybu w `ustawienia.json`; `language` `polski` w miejscach vs `polish` w polityce serwera.
13. Pliki spoza schematu w każdym miejscu (`README.md`, `roznice-ze-startem.md`); brak `README.md` w `opcje/` i `danaco-e-kancelaria-config/`; `danaco-code-cli-config/README.md` opisuje stary układ.
14. Zbędne duplikaty/śmieci: `claude.przed-lata-tozsamosci` (257 MB, identyczny z `claude`), nexus `wersje/2.1.289` (przeterminowana poprzednia produkcja), `opcje/silnik.json` (zapas), `__pycache__` (`bin/`, `code-cli/`, `danaco-mcp-config/`),
    5 referencji `refs/scalenie/*` na nexusie, `przydzialy/`, `templates/`, pod-profil AppArmor `danaco-agent-sesja//zakrycie_polityki` wczytany bez źródła w repozytorium.
15. Różnica polityki zarządzanej: server nie ma hooków `obowiazek-przegladu/studia` (nexus ma); `.git` danaco-server ma prawa `drwxrwx---`, nexusa `drwxrwxr-x`.
16. Test przedsionka automatu (10.10 23:18) policzył „32 opcji” katalogu (sprzed `code-cli.json`); sumy w `przypiecia.json` to sumy manifestu, a nie `sha256sum` binarki (28 bajtów różnicy z limitem agentów) — rozważyć zapis obu sum.
17. Martwy kod `serwer_czat.py` (`danaco-core/lexai-pro/data/baza-lex/pan-paragraf`, domyślnie `/home/ubuntu/.local/bin/claude`) w katalogu danych i w `repositories/baza-lex-silnik`.
