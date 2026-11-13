# Zasady wspólne agentów workflow (obowiązują w każdym etapie)

Katalog bazowy: `K=/danaco-server/danaco-projects/danaco-diagnostic/repositories/danaco-diagnostic/dokumentacja/danaco-code-cli-config`.

1. Najpierw przeczytaj w całości: `$K/plan-audytu-naprawy-i-zakonczenia.md` (szczególnie sekcje 0, 2, 3 i swoją pozycję
   w sekcjach 4–5), `$K/audyt-2026-10-11/rejestr-decyzji.md` (decyzje (łącznie 149) — NIEZMIENNE ograniczenia), `$K/schemat-konfiguracji-miejsca.md`.
   Każda zmiana, którą proponujesz lub robisz, ma numery decyzji, z którymi jest zgodna. Zmiana sprzeczna z decyzją jest
   zakazana — zastosuj wariant zgodny albo wstrzymaj i opisz. Sprawy otwarte rozstrzygają interpretacje (łącznie 21) z planu.
2. Jesteś jednym z 8 agentów workflow. NIE powołujesz podagentów ani innych sesji (`claude -p`, `--resume`, Agent, Workflow,
   SendMessage do agentów). Pracujesz sam do końca swojego zakresu.
3. NIE uruchamiasz żadnych testów (unittest, pytest, testy przeglądarkowe, `--test`, `danaco-diagnostic-wydanie`) — polecenie
   właściciela. Kontrola zmian konfiguracji miejsc: `danaco-code-cli zloz <miejsce>` / `--sprawdz` (wdrożenie z próbą) — tylko w etapie realizacji.
4. Bez commitów w `danaco-config`, bez push, bez wydań. W worktree panelu (`/danaco-server/danaco-projects/danaco-diagnostic/repositories/worktrees/silnik-panel`) też bez commitów (commit robi weryfikator w etapie C). Bez `git stash`.
5. Kasowanie tylko `rm` kosza (bez sudo). `sudo rm`, `unlink`, `find -delete` — zakazane. Faza 4 (lista usunięć) jest WSTRZYMANA.
6. Pliki edytujesz pojedynczo (Edit/Write); żadnych pętli/skryptów zapisujących wiele plików; generatory piszą na stdout.
7. Pliki roota: `ssh -F /danaco-server/danaco-users/admin/.ssh/config admin@danaco-server 'sudo -n …'` (nexus: `admin@danaco-nexus`).
   Zmiany w `/etc`, jednostkach, AppArmor — tylko przez repozytorium i `danaco-config-wdroz` (po wdrożeniu `--sprawdz` = 0 różnic).
8. Odmowa straży lub trybu = stop tego kroku i wpis w raporcie. Żadnego obchodzenia (zmienne w ścieżkach, przepisywanie pod wzorce).
9. Binarka Code CLI, `code-cli/wersje/*`, dowiązania startu sesji (`ccd-cli`, `~/.local/bin/claude`, `bin/claude-*`, `claude-nakladka`) — bez zmian.
10. Restartów usług produkcyjnych NIE wykonujesz w etapie realizacji — przygotowujesz je i opisujesz (okno restartów w etapie C).
11. Słowo „silnik” zakazane w nowych tekstach i identyfikatorach — „Code CLI”. Istniejących nazw plików/katalogów nie zmieniasz (wyjątek: decyzja „nazwa katalogu danaco-mcp-programs-config” `danaco-mcp-config` → `danaco-mcp-programs-config`, tylko agenta infrastruktury).
12. Sekrety: tylko ścieżki w `/etc/danaco/secrets`; wartości nigdy na ekran ani do plików; żadnych dowiązań do sekretów.
13. Nie przywracasz usuniętych plików (decyzji „zakaz przywracania usuniętych skilli”). Nie nadpisujesz w całości wspólnych plików. Nowy plik/katalog → wpis w README katalogu.
14. Zmieniasz WYŁĄCZNIE pliki ze swojej własności (plan, sekcja 5). Potrzebę zmiany cudzego pliku opisz w raporcie w sekcji „Zlecenia dla innych agentów”.
15. Na danaco-nexus nie używaj portów 9400–9449 ani jednostek `diag-audyt-*` (inna sesja). Nie dotykaj gałęzi `naprawy-*`, `debug-czesc-*`, `audyt-baza` programu diagnostic.
16. Raport zapisujesz narzędziem Write: `$K/audyt-2026-10-11/raporty-agentow/<agent>-<etap>.md`. Na początku: agent, model, etap. Każde
    stwierdzenie z etykietą dowodu: [prawdziwa droga], [z kodu], [hipoteza], [niesprawdzone]. Język: polski z diakrytykami, prosto.
    Na końcu: lista plików zmienionych/utworzonych (etapu realizacji) albo „bez zmian” (etap audytu), „Zlecenia dla innych agentów”, „Czego nie zrobiono i dlaczego”.
