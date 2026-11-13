# audyt-2026-10-11 — materiały i wyniki workflow audytu, naprawy i zakończenia konfiguracji Code CLI

## Cel
Materiały wejściowe i wyniki workflow opisanego w `../plan-audytu-naprawy-i-zakonczenia.md` (8 agentów, jeden weryfikator).

## Kto korzysta
Właściciel (raport końcowy), koordynator sesji 16aa8826, agenci workflow agentów wykonawców i weryfikator.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin (sesja 16aa8826) | tak |
| `rejestr-decyzji.md` | rejestr decyzji i poleceń właściciela decyzje (łącznie 149) — niezmienne ograniczenia planu | podagent rozpoznania sesji 16aa8826 | tak |
| `rejestr-bledow.md` | rejestr błędów dotychczasowych prac błędy od „pierwsza seria łat binarki Code CLI w magazynie wspólnym” do „rozproszone decyzje i nieścisłe przekazania” i reguły procesu reguły od „nietykalność wspólnej binarki i ścieżek startu” do „poziom dowodu w dokumentach” | podagent rozpoznania sesji 16aa8826, uzupełnia agenta dokumentacji danaco-config | tak |
| `audyt-stanu.md` | wejściowy audyt stanu serwerów (przed workflow) | podagent rozpoznania sesji 16aa8826 | tak |
| `audyt-panelu.md` | wejściowy audyt panelu i katalogu zmiennych (przed workflow) | podagent rozpoznania sesji 16aa8826 | tak |
| `faza-4-lista.md` | zweryfikowana lista usunięć fazy 4 z blokerami | podagent rozpoznania sesji 16aa8826, aktualizuje agent infrastruktury | tak |
| `wiadomosci-wlasciciela.md` | wiadomości właściciela z transkryptów e12d41a6 i 2e61e2b8 | admin (sesja 16aa8826) | tak |
| `identyfikatory-agentow.txt` | identyfikatory sesji agentów wykonawców i weryfikatora przygotowane dla uruchomienia przez `claude -p`, które nie doszło do skutku (limit konta, 16:29); od 16:35 agenci są podagentami sesji koordynatora — plik nieużywany | admin (sesja 16aa8826) | nie |
| `plan-naprawczy.md` | plan naprawczy N-nn scalony po etapie audytu | koordynator | tak |
| `batch-c-archive/` | materiały okna C przygotowane przez agenta infrastruktury (łatki napraw „hooki z interpretacji wartości startowych” i „przydział programów Console” wstrzymana, naprawy „zmiana nazwy danaco-mcp-config” i „publikacja panelu na nexusa” do wydania panelu, drop-in naprawa „wrapper usług claude-z-miejsca”, skrypt rotacji naprawa „rotacja sekretów ujawnionych w transkrypcie”), przeniesione z `danaco-serwer-config/okno-c/` przed commitem | agent infrastruktury, przeniósł weryfikator | tak |
| `raporty-agentow/` | raporty etapów `<agent>-<etap>.md` (etap audytu, etap realizacji, etap weryfikacji i etap debugowania, C) | agenci workflow | tak |
| `raport-koncowy.md` | raport końcowy dla właściciela | weryfikator | tak |

## Sprzątanie
Nie sprzątać do zamknięcia prac; potem materiał archiwalny projektu (decyzja właściciela).
