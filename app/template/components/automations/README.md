<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# automatyzacje

## Cel
Obszar serwera „Automatyzacje”: synchronizacja repozytorium konfiguracji danaco-config na wszystkich serwerach względem GitHuba (zatwierdzenia do wysłania
i do pobrania, miejsca Code CLI do złożenia, przeszkody) z przyciskiem „Synchronizuj” (akcja `synchronizuj-konfiguracje`: wysłanie → pobranie bez scalania
→ złożenie miejsc, okno skutków, dziennik kroków, punkt powrotu) oraz automatyczne naprawy i synchronizacje z harmonogramem (timery Danaco ze stanu serwera)
z włączaniem, wyłączaniem i uruchomieniem teraz (istniejące akcje zadań).

## Kto korzysta
- Moduły importujące: `common/areas-registry.js` importuje `automations-loading.js` (obszar `automatyzacje`); widok `automations.js` jest w pakiecie na żądanie `obszary`.
- Publiczny interfejs: `kluczSynchronizacji(serwer)`, `ocenaObszaruAutomatyzacje(ctx)`, `trescAutomatyzacjeLadowanie(ctx)`, `trescAutomatyzacje(ctx)` (pakiet).
- Punkty styku: odczyt `config-synchronizacja` (`danaco_diagnostic/synchronization.py`), akcje `synchronizuj-konfiguracje`, `wlacz-zadanie`, `wylacz-zadanie`, `uruchom-zadanie-teraz`; klasy `automatyzacje-`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `automations-loading.js` | ocena kafla i ładowanie widoku (program główny) | administrator | tak |
| `automations.js` | widok obszaru (pakiet `obszary`) | administrator | tak |
| `automations.css` | arkusz stylów obszaru | administrator | tak |
| `automations.js` | widok na wspólnych klockach (data-table, filter-list, confirm, section, fact-list, Resource); ładowany z pakietu „obszary” | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
