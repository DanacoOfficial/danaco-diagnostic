<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Przekazanie sesji 2e61e2b8 — przejście na Code CLI i nowy układ konfiguracji (11.10.2026)

> **Dokument historyczny (stan z ok. 15:13).** Stan bieżący, rejestr decyzji (D-01…D-154), plan naprawczy: `audyt-2026-10-11/`. Od czasu przekazania: gniazdo `/haslo` wdrożono (15:48),
> miejsce `lex-pl/silnik` złożono (15:50), faza 4 jest wstrzymana do zgody właściciela na listę (D-120), „otwarte decyzje” poniżej przejął rejestr (D-130…D-154), podagenci pracują na
> Sonnet 5-5 i Opus 4-8 z effort medium (polecenie z 11.10 16:10). Sekcja „Do zrobienia” opisuje zadania sprzed tej daty.

Przejęcie: `danaco-przejmij-sesje 2e61e2b8` (pełne polecenie wznowienia wypisze narzędzie). Szczegóły sesji:
`/danaco-server/danaco-users/sessions/admin/2026-10-11-2e61e2b8/README.md` i `robocze/`.
Pracę wykonuje się przez `ssh -F /danaco-server/danaco-users/admin/.ssh/config admin@danaco-server|danaco-nexus 'sudo -n …'`
(w sesji aplikacji `sudo` nie działa — bwrap, no-new-privs). Zapis do `danaco-config` wymaga sesji odblokowanej `/haslo`
(nowa sesja = nowe odblokowanie z terminala właściciela:
`read -rsp 'Haslo: ' HASLO && echo && printf '%s' "$HASLO" | sudo /usr/local/sbin/danaco-haslo odblokuj <id-sesji>; unset HASLO`).
Tryb masowy blokuje `danaco-code-cli`, dopóki właściciel nie wpisze `/tryb edit on` albo `/tryb start off`.

## Polecenie właściciela
Wszystko na danaco-server i danaco-nexus woła Code CLI z magazynu `/<serwer>/danaco-services/code-cli`. Kolejność:
1) przepięcie powiązań, 2) uruchamiacz zastąpiony nakładką w code-cli, 3) kontrola, 4) usunięcie Claude Code po zgodzie na listę.
Konfiguracja w `danaco-config`: `danaco-code-cli-config`, `danaco-server-config`, `danaco-mcp-programs-config` (dziś `danaco-mcp-config`),
`danaco-system-prompt-config`; w `danaco-code-cli-config/danaco-<projekt>-config/<miejsce>/` pełna konfiguracja każdego miejsca,
edytowalna z panelu Diagnostic. Słowo „silnik” zakazane — zawsze „Code CLI”. Commit i wydanie: JEDEN, „po całości” (decyzja właściciela).
Bez commitów do tej pory. Podagenci: model sonnet, effort high.

## Zrobione (sprawdzone)
- Faza 1: 5 usług danaco-server na Code CLI (lex-silnik w kodzie `PROGRAM_CLAUDE`; ekancelaria-silnik i przedsionek przejściowo przez
  PATH → `environments/*/bin/claude`; lex-asystent `CLAUDE_BIN`; alarm e-kancelarii przez miejsce kontrola-kont). `code-cli/bin/claude` →
  produkcja. PATH kont i systemu → `code-cli/bin`. Strażniki starej instalacji wyłączone i wycięte z wdrożenia (oba serwery).
- Faza 2: schemat 9 plików miejsca — `schemat-konfiguracji-miejsca.md` (ten katalog), m.in. `polityka.json` (polityka zarządzana miejsca).
  Składanie i walidator (`code-cli/konfiguracja_miejsca.py`, `skladanie_miejsca.py`, `porownanie_miejsc.py`, `kontrola_kont.py`;
  katalog opcji `opcje/code-cli.json` od sesji e12d41a6). `zloz <id> --porownaj [--zapisz-do K]`.
  Dane: wlasciciel (5), pilot (4), lynx, console, diagnostic, e-kancelaria (czat, analiza, wyszukiwanie, lexarena), nexus (szybkie-pytanie,
  tlumacz, agent), lex-pl/silnik, lex/asystent, `kontrola-kont/<serwer>.json`, `szablony/`, `danaco-system-prompt-config/`.
- Nakładka `code-cli/bin/claude-nakladka` (źródło `danaco-code-cli-config/code-cli/claude-nakladka`), bez instalacji zapasowej;
  `~/.claude/remote/ccd-cli/*` i `~/.local/bin/claude` kont admin/agent/diagnostic przepięte na obu serwerach. Nazwa sesji = numer sesji.
- Przełączenie (zgoda właściciela): danaco-server 17 miejsc, danaco-nexus 9 — `zloz` z próbą zgodną; usługi active.
  Poprawki przy przełączeniu: `izolacja.ukryj_polityke_anthropic=true` w wlasciciel/*; z `wbudowane` usunięte `ListMcpResourcesTool`,
  `SubagentHandback` (diagnostic/asystent, pilot/eadmin-core, lynx/ai, e-kancelaria/analiza); `CLAUDE_CODE_SUBAGENT_MODEL=claude-sonnet-5-5`
  (FORCE=1), limit 1000 tur w wlasciciel/* (decyzja właściciela).
- Naprawa `/haslo` (pomocnik przez gniazdo `/run/danaco-haslo-gniazdo`, systemd socket) — w repozytorium, NIEWDROŻONA.
- Plan zmiany nazwy MCP: `/danaco-server/danaco-users/sessions/admin/2026-10-11-2e61e2b8/robocze/plan-danaco-mcp-programs-config.md`
  (dokumentacja już z nową nazwą — przełączyć w tej samej dobie; stała `KATALOG_SERWEROW_MCP` w `profil_prosty.py`).

## Do zrobienia
1. Kontrola: nowa sesja właściciela w aplikacji na obu serwerach przez nakładkę (proces z `claude-nakladka`, init jak przed).
2. Wdrożenie `/haslo` z terminala właściciela (danaco-server; nexus analogicznie z `systemd/nexus/…`, bez AppArmor, + `--obszar accounts/nexus/environment`):
   `sudo /danaco-server/danaco-config/danaco-server-config/deploy/danaco-config-wdroz --wdroz --obszar guards/haslo_gniazdo.py
   --obszar systemd/server/danaco-haslo-gniazdo.socket --obszar systemd/server/danaco-haslo-gniazdo@.service
   --obszar systemd/server/wlaczone.tsv --obszar apparmor/server/danaco-agent-sesja` + `sudo apparmor_parser -r /etc/apparmor.d/danaco-agent-sesja`,
   potem `--sprawdz` = 0 różnic.
3. `lex-pl/silnik` niezłożone: terytorium ukrywa `/run` i `/tmp` → próba bez `system/init`. Poprawić przy przejściu kodu usługi na miejsce.
4. Faza 4 — lista do usunięcia (tylko po zgodzie właściciela, przez kosz albo na jego polecenie): stary układ `danaco-code-cli-config/danaco-<projekt>/`
   i `profile/`; miejsca złożone `e-kancelaria/kontrola-kont`, `lexarena-{runda,skrypt,ocena}`, `nexus/kontrola-kont` (po przejściu alarmu/Nexusa
   na `kontrola-kont/<serwer>.json`); `/usr/local/sbin/danaco-uruchamiacz-aplikacji` (oba), `code-cli/uruchamiacz-aplikacji`, `tests/test_uruchamiacz.py`;
   `/danaco-*/danaco-services/claude-code` (oba), `/usr/local/bin/claude` (server); `danaco-server-config/claude-code/` (oba klony);
   jednostki `danaco-claude-code-*` i `danaco-claude-aktualizacja.*` w `/etc/systemd/system`; `/usr/local/sbin/danaco-claude-code-pilnuj` (nexus);
   `code-cli/wersje/2.1.296/claude.przed-lata-tozsamosci`; `danaco-system-prompt-config/pilot/hub-czat/instrukcja.md` (nieużywany);
   `code-cli/bin/__pycache__/`; katalogi `code-cli-test-*` w `/danaco-server/danaco-cache/accounts/admin/tmp/`; opcje/silnik.json (zastąpiony code-cli.json).
   Wpis `safe.directory …/claude-code` w `/etc/gitconfig` (bez źródła w repozytorium).
5. Jeden commit w `danaco-config` na obu serwerach (+ repozytoria projektów lex-pl, e-kancelaria monitoring, nexus .env.example, danaco-programs na nexusie).
   Sesja e12d41a6 (panel Diagnostic, gałąź funkcja-silnik-panel) czeka na ten commit z hashem i zgodnością klonów.

## Otwarte decyzje właściciela
- Publiczny czat/wyszukiwanie/lexarena e-kancelarii: dziś bez narzędzi (`--tools ""`), wybór właściciela wstrzymany.
- Limit LexAreny 54 s (Worker przerywa po 58 s + do 8 s czekania na konto): zostawić / 50 s / podnieść w Workerze.
- `CLAUDE_CODE_ENABLE_EXPERIMENTAL_ADVISOR_TOOL=1` obok `CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1` w miejscach usług — które zostaje.
- `Workflow` dla Nexusa (zabroniony w katalogu, Nexus używa z decyzji 4.10); osobne miejsca na warianty (Nexus tryb Kod, lex-pl e-kancelaria/rozmowa).
- Publiczny asystent lex: dziś pełne narzędzia i całe środowisko usługi (w tym `DANACO_MCP_TOKEN`) — zalecone zawężenie (miejsce `lex/asystent` gotowe) i biała lista zmiennych; wymaga zmiany kodu.
- E-kancelaria 1.1.6 (gałąź `funkcja-code-cli-miejsce`) — przepisanie pod nowy układ i wydanie.
- Luka w straży konfiguracji: ścieżki w zmiennych powłoki przechodziły (zgłoszone przez agenta „naprawa /haslo”) — poprawić.
- Nazwa miejsca `lex-pl/silnik` (słowo zakazane) — proponowane `lex-pl/wyszukiwanie`.
- Plan MCP: termin restartu 3 usług Console, wpis tymczasowy w README i `.git/info/exclude`.
- Pod-profil AppArmor `danaco-agent-sesja//zakrycie_polityki` (wczytany 11.10 05:39, nieużywany, poza repozytorium) — zniknie przy przeładowaniu.

## Ustalenia techniczne
- API przy logowaniu subskrypcją wymaga bloku tożsamości w `system[0]`; `CLAUDE_CODE_EXTRA_BODY` z kluczem `system` kładzie sesje (zabronione).
- `CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS` wycina atrybucję Danaco — nie ustawiać.
- `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` sprawdzone atrapą: start poprawny, znika tylko `DesignSync` i `/design-*`.
- Binarka magazynu = oryginał 2.1.296 + standardowa zmiana limitu agentów (28 bajtów); suma przypięcia to suma z manifestu.
