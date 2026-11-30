<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Przekazanie sesji e12d41a6 (11.10.2026, ok. 14:35 UTC) — konfiguracja Code CLI w panelu Danaco Diagnostic

> **Dokument historyczny (stan z ok. 14:35).** Stan bieżący, rejestr decyzji i plan naprawczy: `audyt-2026-10-11/`. Od czasu przekazania: poprawka generatora katalogu została zainstalowana
> (15:43, obie kopie `danaco-config`), agent G zakończył pracę (komponent i pola przemianowano na `config-code-cli` / `code-cli:<id>`, dziewiąty plik `polityka.json` dodany), blokady trybów
> `/tryb edit off` i `sleep off` wygasły wraz z sesją. Wydanie panelu nastąpi po zamknięciu workflow (jedno wydanie po całości); produkcja do tego czasu to wersja wskazana poniżej.

Wznowienie: `danaco-przejmij-sesje e12d41a6` (polecenie wypisze `--resume` i katalog). Sesja w bwrap: `sudo` nie działa —
pliki roota i polecenia z sudo przez `ssh -F /danaco-server/danaco-users/admin/.ssh/config admin@danaco-server` (stamtąd `ssh danaco-nexus`).
Blokady właściciela aktywne: `/tryb edit off` (skrypty zapisujące pliki w pętli odrzucane — generatory piszą na stdout, instalacja
po jednym serwerze), `/tryb sleep off`. Agenci: Sonnet, effort high (polecenie właściciela), najwyżej 8 naraz.

## Polecenia właściciela (obowiązują)
1. **Wszystko przez Diagnostic**: każda pozycja konfiguracji Code CLI (1178) ustawiana w zakładce Danaco Config dla każdego projektu
   i konta; nic na stałe poza panelem. Jego wybory (141, plik `/danaco-server/danaco-cloud/from-owner/wybory-zmiennych-silnika-cli-2026-10-11-1534.json`)
   i zalecenia = tylko wartości startowe.
2. **„Code CLI”**, nigdy „silnik”/„program” (pamięć `nazwa-code-cli.md`).
3. **Jedno wydanie i jeden commit „po całości”** (decyzja w sesji 2e61e2b8) — po zakończeniu wszystkich agentów obu sesji.
4. `system[0]` (blok tożsamości) zostaje — API przy OAuth odrzuca zapytania bez niego (429). `CLAUDE_CODE_EXTRA_BODY` z polem `system` zabronione.
5. Właściciel używa trybu auto (56 tur w transkryptach) — `disableAutoMode` tylko w miejscach aplikacji.

## Podział z sesją 2e61e2b8 (fork 2) — kontakt przez SendMessage na jej adres uds
- **2e61e2b8**: układ `danaco-code-cli-config/danaco-<projekt>-config/<miejsce>/` (9 plików: miejsce, zmienne, ustawienia, flagi,
  narzedzia, hooki, skille, instrukcja, opcjonalnie polityka), szablony, `danaco-system-prompt-config`, składanie (`danaco-code-cli`),
  walidator (czyta `opcje/code-cli.json`, zapas `opcje/silnik.json`), nakładka zamiast uruchamiacza, migracja miejsc, commit konfiguracji.
  **Stan: składanie PRZEŁĄCZONE** — danaco-server 17 miejsc, nexus 9, próby zgodne; zapis z panelu + `danaco-code-cli zloz <id>` zmienia działające miejsca.
- **e12d41a6 (ta sesja)**: katalog `opcje/code-cli.json` i panel Diagnostic.
- Schemat (źródło prawdy): `dokumentacja/danaco-code-cli-config/schemat-konfiguracji-miejsca.md` (w repo danaco-diagnostic, katalog główny).

## Katalog Code CLI
- Generator: `dokumentacja/danaco-code-cli-config/zrodla/buduj-katalog-code-cli.py <wykaz.json> <wybory.json> > code-cli.json`
  (wykaz: `diagnostic-config/code-cli-config-index.json`; zalecenia `zrodla/zalecenia/*.tsv`, proste opisy `zrodla/proste-opisy/*.tsv`).
- Zainstalowany na OBU klonach jako `/<serwer>/danaco-config/danaco-code-cli-config/opcje/code-cli.json` i (zapas) `opcje/silnik.json`
  — instalacja: `scp` do `/tmp` + `sudo install -m 644 -o root -g root`, osobno każdy serwer.
- Pola uzgodnione z walidatorem (nie zmieniać bez wiadomości do 2e61e2b8): `id, rodzaj, nazwa, plik, sciezka, zabronione, powod,
  zakazane_wartosci`; dalej `wyliczana, edytowalna, typ, wartosci/min/max, start{wlasciciel,aplikacje}, zrodlo_startu, co_robi/polecam/dlaczego,
  grupa, plik_polityki/sciezka_polityki` (912 pozycji), najwyższy poziom `grupy` (polskie tytuły).
- **NIEZAINSTALOWANA ostatnia poprawka**: w generatorze dopisano „`decyzja == ustawia_silnik` → start null” (narzędzia ListMcpResourcesTool,
  SubagentHandback psuły próbę). Do zrobienia: wygenerować i zainstalować na obu serwerach.

## Panel Diagnostic — gałąź `funkcja-silnik-panel`, worktree `/danaco-server/danaco-projects/danaco-diagnostic/repositories/worktrees/silnik-panel`
- Odgałęziona od `wydanie-wspolne` (124 niewydane commity innej pracy — wejdą w wydanie). Kontrakt: `dokumentacja/code-cli-panel-kontrakt.md`.
- Gotowe (commity w gałęzi, bez push): A — `config_katalog.py`/`config_zmiany.py` (pola `silnik:<id>`, typy, blokady, 31 testów);
  B — `config_rejestr.py`/`config_nakladka.py`/`config_zapis.py` (+ `config_git`, `config_historia`, `config_akcje`, `serwer.py`), oba układy,
  zapis wszystkich zmienionych plików; C — komponent `config-silnik` (sekcja w ekranie miejsca, 19/19 w Chromium, strażnik bez zgłoszeń);
  F — testy zależne od serwera naprawione; dokumentacja (README, rozbudowa.md).
- **W toku (agent G, Sonnet)**: poprawki (różnica „bylo” w podglądzie pokazuje „(brak)”, „Ryzyko: srednie” bez diakrytyki, `tytul` grup
  z katalogu), przegląd całej zmiany, **zmiana nazw na Code CLI** (komponent `config-code-cli`, pola `code-cli:<id>`, klucz `code_cli`,
  testy `test_config_code_cli_*`, katalog `opcje/code-cli.json` z zapasem `silnik.json`), **dziewiąty plik `polityka.json`** (odczyt/zapis,
  poziom „miejsce/polityka”, przeniesienie w jednej zmianie, nigdy w obu; pole `izolacja.ukryj_polityke_anthropic` nie może zginąć),
  README modułów, testy lokalnie i na danaco-nexus (w tym `DANACO_TESTY_PRZEGLADARKA=1 … testy.test_config_silnik_przegladarka`), strażnik.
  Jeśli G nie zdąży: sprawdzić `git log` gałęzi i dokończyć te punkty.
- Wydanie (po commicie konfiguracji 2e61e2b8, „po całości”): przez ssh na danaco-server, w worktree: `app/danaco-diagnostic-wydanie wydaj`
  (wymaga czystego `git status`; strażnik → testy na nexusie → wersja → przeglądarka + przedsionek → produkcja). Produkcja dziś: `366f9bf`.
- Testy lokalne: `cd app && /usr/bin/python3 -m unittest discover -s testy -t .` — 4 testy ACL (`os.setxattr`) padają tylko w bwrap.

## Zrobione poza panelem (bez commitów)
- Profil `sesja-wlasciciela-prosta`: usunięty `CLAUDE_CODE_DISABLE_GIT_INSTRUCTIONS` (przywraca atrybucję Danaco w commitach).
- `/etc/claude-code/managed-settings.json` na obu serwerach wdrożony z repozytorium (`deploy/danaco-zarzadzane-wdroz`; stary wskazywał
  usunięte hooki `danaco-obowiazek-opisu-hook`, `danaco-straz-licencji-hook`); `/etc/claude-code/CLAUDE.md` do kosza wg manifestu.
- `/haslo` nie działa w sesjach w bwrap (no-new-privs blokuje `sudo -n`); odblokowanie z terminala właściciela:
  `read -rsp 'Haslo: ' HASLO && echo && printf '%s' "$HASLO" | sudo /usr/local/sbin/danaco-haslo odblokuj <id-sesji>; unset HASLO` (oczekiwane `wynik=0`).
  Trwałą naprawę robi agent sesji 2e61e2b8.
- Strona wyboru dla właściciela: `/danaco-server/danaco-cloud/to-owner/admin/wybor-zmiennych-silnika-cli.html` (też na jego pulpicie).

## Otwarte
- Do rozstrzygnięcia właściciela: `--name` (nazwa = numer sesji → zadanie nakładki 2e61e2b8), hook `PermissionRequest` (opis zamiaru, bez wpisu),
  e-kancelaria czat/wyszukiwanie/lexarena — narzędzia dla publicznego czatu (2e61e2b8 zapytała właściciela), pod-profil AppArmor
  `danaco-agent-sesja//zakrycie_polityki` wczytany bez źródła w repozytorium (nie z tej sesji).
- Nazwy katalogów i plików zostają takie, jak ustalił właściciel (bez zmiany `danaco-code-cli-config`, `buduj-katalog-code-cli.py`) — decyzja właściciela 11.10.
- `config_zgodnosc`/`config_raport` nie znają pól nowego układu; cofnięcie zmiany, która utworzyła plik — nieobsłużone.
