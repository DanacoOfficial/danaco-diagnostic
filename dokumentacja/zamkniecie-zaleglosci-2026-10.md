# Zamknięcie zaległości — faza F-B1 (październik 2026)

## Metryka
| Pole | Wartość |
|---|---|
| Cel | wynik diagnoz i dowody zaległości Z01–Z11, Z15, Z40–Z43 z planu części B (program diagnostic) |
| Autor | agent wykonawczy części B (zlecenie koordynatora) |
| Data | 14.10.2026 |
| Gałąź | `naprawy-2026-10` (od `main` ef4994c) |
| Zakres | opis i dowody; kod zmian jest w commitach `Zxx: …` tej gałęzi |

Pozycje zapisane niżej mają po jednym wpisie; wpis podaje stan, dowód i (gdy dotyczy) to, co zostaje poza programem.

## Z15, Z43 — pamięć usługi na danaco-nexus (87,4 %)
**Stan 14.10.2026 ok. 09:50 UTC** (`systemctl show danaco-diagnostic -p MemoryCurrent -p MemoryMax`, `memory.stat` grupy kontrolnej):

| Serwer | MemoryCurrent | MemoryMax | Udział | z tego pamięć procesów (`anon`) | z tego pamięć podręczna plików (`file`) |
|---|---|---|---|---|---|
| danaco-nexus | 722 MB | 805 MB | 89,7 % | 113 MB (14 %) | 595 MB (82 %), prawie cała nieaktywna |
| danaco-server | 231 MB | 805 MB | 28,7 % | — | — |

**Przyczyna:** wysoki odczyt na danaco-nexus to pamięć podręczna plików naliczana do grupy kontrolnej usługi (odczyt dzienników i baz przez usługę), a nie pamięć procesu. Proces główny ma RSS 141 MB (`smaps_rollup`: anonimowa 110 MB). Jądro zwalnia tę pamięć samo przed limitem: `memory.events` ma `max 0`, `oom 0`, `oom_kill 0`. Odczyt `MemoryCurrent` bez odjęcia pamięci podręcznej wskazuje więc ryzyko, którego nie ma.

**Wniosek dla kontroli po wydaniu (F-B4):** próg ostrzeżenia i powrotu automatycznego liczyć od pamięci procesów (`anon` + jądro z `memory.stat`), nie od `MemoryCurrent`; pamięć podręczną plików pokazywać osobno.
**Poza programem:** `MemoryMax=768 MiB` w jednostce usługi jest ustawieniem serwera (repozytorium konfiguracji); zmiana limitu nie należy do tej fazy.

## Z09 — poczta wysyłkowa: nadawca
**Stan 14.10.2026:** nadawca ustalony — `noreply@danaco-group.pl` przez `mail.danaco-group.pl:587` (STARTTLS). Serwer poczty Stalwart działa na danaco-server (`danaco-mail-server.service` aktywna; nasłuch 25, 465, 587; API zarządzania 127.0.0.1:2580). Wysyła tylko serwer naprawczy; hasło nadawcy jest w pliku 0600 (`poczta.haslo`) w katalogu sekretów, wartość nie jest zapisana w repozytorium ani tutaj.
**Dowód:** `ss -Hltn` na danaco-server pokazuje porty 25, 465, 587 i 127.0.0.1:2580; `getent hosts mail.danaco-group.pl` → 193.70.46.37; `diagnostic-config/ustawienia-danaco-server.json` (klucz `poczta`). Dawny opis „Stalwart na danaco-system” w `rozbudowa.md` poprawiony.
