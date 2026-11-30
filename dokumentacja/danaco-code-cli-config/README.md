<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# dokumentacja/danaco-code-cli-config — konfiguracja Code CLI: plan, audyt, schemat, źródła wykazu

## Cel
Dokumentacja projektu pełnej konfiguracji Code CLI na danaco-server i danaco-nexus: plan audytu i naprawy z 11.10.2026, rejestr decyzji i błędów, schematy (miejsca i drzewa konfiguracji),
dokumenty przekazania sesji oraz źródła wykazu `diagnostic-config/code-cli-config-index.json`. Nazwy katalogu i plików według decyzji właściciela z 12.10.2026 (dawniej `konfiguracja-silnika-cli`, `wykaz-konfiguracji-silnika-cli.json`, `zmienne-silnika-cli.json`, `buduj-katalog-silnika.py`).

## Kto korzysta
Właściciel (decyzje, raport końcowy), koordynator i agenci workflow (plan, rejestry, raporty), agenci konfigurujący serwery, panel Diagnostic (wykaz jako źródło interfejsu zmiennych).

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | admin | tak |
| `plan-audytu-naprawy-i-zakonczenia.md` | plan workflow 8 agentów: audyt, naprawa, weryfikacja, debugowanie, zamknięcie wydania | admin (sesja 16aa8826) | tak |
| `audyt-2026-10-11/` | rejestr decyzji właściciela, rejestr błędów, audyty wejściowe, plan naprawczy, lista fazy 4, raporty agentów workflow, raport końcowy | admin (sesja 16aa8826), agenci workflow | tak |
| `schemat-konfiguracji-miejsca.md` | obowiązujący schemat konfiguracji miejsca (`danaco-<projekt>-config/<miejsce>/`), wzorzec dla składania i panelu | admin | tak |
| `schemat-drzewa-konfiguracji.md` | schemat markdown: drzewo `danaco-config`, drzewo miejsca, przepływ zapisu i startu sesji, etapy workflow | admin (W7) | tak |
| `podzial-pracy.md` | dokument historyczny z 11.10 13:39: podział wdrożenia na dwa serwery, procedura agentów, decyzje właściciela (stan bieżący: `audyt-2026-10-11/`) | admin | do zakończenia prac |
| `przekazanie-sesji-2e61e2b8.md` | dokument historyczny: przekazanie pracy sesji 2e61e2b8 (przejście na Code CLI, nowy układ, faza 4) | admin (sesja 2e61e2b8) | do zakończenia prac |
| `przekazanie-sesji-e12d41a6.md` | dokument historyczny: przekazanie pracy sesji e12d41a6 (katalog Code CLI i panel Danaco Config) | admin (sesja e12d41a6) | do zakończenia prac |
| `pakiet-danaco-server.tsv` | archiwalne: różnice konfiguracji od zaleceń sprzed przełączenia miejsc, wiersz na miejsce i pozycję | `zrodla/buduj-pakiety.py` | nie (kandydat do usunięcia po zgodzie właściciela) |
| `pakiet-danaco-nexus.tsv` | to samo dla danaco-nexus | `zrodla/buduj-pakiety.py` | nie (kandydat do usunięcia po zgodzie właściciela) |
| `pakiety-podsumowanie.json` | liczby wierszy i czynności obu pakietów | `zrodla/buduj-pakiety.py` | nie (kandydat do usunięcia po zgodzie właściciela) |
| `zrodla/` | generatory, stan serwerów, paczki faktów i zalecenia | admin, podagenci | tak |

## Sprzątanie
Pakiety i podsumowanie są archiwalne (zbudowane przed zasadą „wszystko z panelu” i przed przełączeniem miejsc); usunięcie wymaga zgody właściciela, jak każde kasowanie plików projektu. Dokumenty
przekazania zostają do zakończenia prac. Cały katalog jest nieśledzony w repozytorium danaco-diagnostic do czasu commitu zamykającego prace.
