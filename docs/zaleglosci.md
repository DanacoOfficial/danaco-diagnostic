<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Zaległości ≥ 7 dni — panel Danaco Diagnostic (stan 14.10.2026, 22:00 UTC)

## Metryka
| Pole | Wartość |
|---|---|
| Cel | tabela zaległości z rozpoznania 4.3 zlecenia (§6.3): wdrożone albo uzasadnione (blokada, decyzja) |
| Autor | Danaco Agent (wykonawca panelu) |
| Źródła | gałęzie repozytorium, `otwarte-sprawy.md`, `ustalenia-w-toku.md`, `dziennik-wykonania.log` (tozsamosci-i-konta, nexus), `dokumentacja/zamkniecie-zaleglosci-2026-10.md`, TODO w kodzie, sesje `653e670e`, `d606bd24` |
| Wydanie z tej pracy | `411e047` (produkcja danaco-server i danaco-nexus); scalenie `naprawa-alarmow-config` po `411e047` |

Stan: **wdrożone** (w `main`, na produkcji lub w kolejce wydania), **zamknięte** (treść już w `main`), **blokada** (warunek zewnętrzny), **decyzja** (czeka na Danaco Official).

## 1. Gałęzie niescalone
| Pozycja | Pierwsza wzmianka | Stan | Dowód / uzasadnienie |
|---|---|---|---|
| `g12-danaco-too-rejestr` | 2026-10-14 | zamknięte | `git cherry main g12-danaco-too-rejestr` → „-” (b3a1d63 = 199a47d w `main`, wariant `g12-danaco-too-rejestr-rebase`). Gałąź do usunięcia. |
| `pakiet-a1-auto-update-prod` | 2026-10-14 | zamknięte | `git cherry` → „-” (1e300db treścią w `main`). Do usunięcia. |
| `panel-zmienne-kont` | 2026-10-13 (Z20) | zamknięte | `git cherry` → „-” (c3a145c treścią w `main`). Do usunięcia. |
| `naprawa-alarmow-config-2026-10-14` | 2026-10-14 | wdrożone (scalenie 9113bcf) | 4 commity, scalenie bez konfliktów; 159 testów modułów config i kosztów OK. Wydanie: następne wydanie panelu. |
| `p6-5-p5c` (aaa643e P6.5, b7fba22 P5.c) | 2026-10-14 | blokada | konflikty w `odczyty_zarzadzania.py`, `sasiedzi.py` (`git merge-tree`). P6.5 przełącza asystenta na konto `danaco-agent`, a plan (otwarte-sprawy: „P6.5 przed P7.3”) wiąże to z oknem kont P13 i klucza `pc-root-sftp` (decyzja Danaco Official). Rozwiązanie konfliktów i wydanie po zamknięciu P13. |
| `naprawy-2026-10-p5a` (8 commitów, zawiera p6-5-p5c) | 2026-10-14 | blokada | jak wyżej, dodatkowo konflikty w `ustawienia.py`, `dodawanie_serwerow.py`, `trasy.js`; zmienia ścieżki sesji kont (P7.2) i listę kont nieusuwalnych (P7.3) — wymagają kont po P13. |
| `konta-danaco-nazwy` | 2026-10-12 | zamknięte | gałąź nie istnieje; d336c70 jest w `main` (od 13.10) i w wydaniu `7fbc38e` (`git merge-base --is-ancestor`); wydane po poprawkach W11. |

## 2. `otwarte-sprawy.md` i `ustalenia-w-toku.md`
| Pozycja | Pierwsza wzmianka | Stan | Dowód / uzasadnienie |
|---|---|---|---|
| F7: wydanie panelu, `konta-danaco-nazwy` scalona | 2026-10-13 | zamknięte | j.w.; produkcja `411e047` |
| P5.a naprawy panelu (ustawienia poza sekretami) | 2026-10-14 | blokada | w `naprawy-2026-10-p5a`; patrz wyżej |
| P5.c „Agenci i konta modelu” | 2026-10-14 | blokada | w `p6-5-p5c`; widok częściowo pokrywa Centrum zleceń (agenci, koszt) |
| P6.5 usługa panelu jako `danaco-agent` | 2026-10-14 | blokada | zależność P7.3/P13, decyzja o kluczu `pc-root-sftp` |
| Kopia nieudana (N-17, Veeam `failed`) | 2026-10-13 | decyzja | przyczyna usunięta (katalog `backup-snapshots`); wynik kopii o 22:00 UTC do sprawdzenia po 22:30 (`veeamconfig session list`) |
| Ustalenie 14 (konto diagnostic, dostęp do komputera) | 2026-10-12 | blokada | wymaga P13 |
| Ustalenie 11 (kompetencje agentów w panelu Danaco Config) | 2026-10-12 | wdrożone częściowo | edytory: model, effort, instrukcje, MCP, polityka, limity (rodzaj `limits` zgodny z kontraktem A od `2cfa04e`), konta modelu; luki Z31–Z33 (sudo, konfiguracje asystentów, konto przy wdrożeniu) → blokada: zależą od F4.2 i P13 |
| F4.2 (asystent Pilota w Hubie), F4.4 | 2026-10-13 | decyzja | zadania aplikacji Hub/Console, poza panelem |
| Nexus: `/run/danaco-nexus-gniazda` i `-sockets`, P10.5, P11.16 | 2026-10-14 | decyzja | okno i decyzje przebudowy katalogów |
| Test wersji Code CLI 2.1.299 / `system/init` (Z40) | 2026-10-13 | blokada | poza programem (Code CLI i proxy kont modelu); opis w `zamkniecie-zaleglosci-2026-10.md` |
| Z41 „zatwierdź i zapisz”, Z42 odmowy `plik-zmieniony` | 2026-10-13 | decyzja | czy panel ma zatwierdzać cudze zmiany w danaco-config |
| Z08 powiadomienie push | 2026-10-07 | blokada | wymaga telefonu Danaco Official (scenariusz w dokumencie zamknięcia) |
| Z01 scenariusz przywracania z kopii na staging | 2026-10-06 | decyzja | dokument zamknięcia: brak scenariusza; ryzyko dla wydań, dopisać razem z oknem kopii |
| Koszty: agregacja nie działała (brak jednostki) | 2026-10-14 (B45 §5) | wdrożone | `2cfa04e`: instalator zakłada `danaco-diagnostic-costs.{service,timer}`; na obu serwerach czasomierz aktywny, przebieg o 21:48 UTC zapisał 300 (server) i 68 (nexus) sesji |
| Koszty: schemat limitów i cennik własne zamiast kontraktu A | 2026-10-14 (B45 §5) | wdrożone | `2cfa04e`, `411e047`: formularz z pól `defaults.*`, `team.usd`, `warn_at`; cennik z `cost-rates.json` A; testy `test_costs` (61) |
| Koszty: alarmy dla każdej sesji powyżej wartości domyślnej | 2026-10-14 | wdrożone | `411e047`: alarm tylko dla agenta z własnym budżetem (po `2cfa04e` było 50 alarmów krytycznych) |

## 3. TODO i sesje
| Pozycja | Pierwsza wzmianka | Stan | Dowód / uzasadnienie |
|---|---|---|---|
| TODO/FIXME w kodzie panelu | — | zamknięte | `grep` w `app/` (bez `testy`): 0 w kodzie własnym, 1 w dołączonej bibliotece terminala (`terminal.js`, cudzy komentarz) |
| Sesja `653e670e` (F1.3/F8.2) | 2026-10-13 | blokada | gałęzie poza panelem (`f13-rotacja-f82`, `f13-rotacja-kont`, `o11-konta-modelu`) niescalone przez straż konfiguracji (`/haslo`); `otwarte-sprawy.md`: LEX F13 wydany, Nexus O11 czeka na potok P11 |
| Sesja `d606bd24` | 2026-10-10 | zamknięte w zakresie panelu | katalog sesji nieobecny w `danaco-users/sessions/admin`; jej wyniki: `debug-czesc-1..3` (rozbudowa.md), przekazanie panelu Config (listy wyboru ścieżek i skilli wdrożone w E1, pole uprawnień → luka Z31) |
