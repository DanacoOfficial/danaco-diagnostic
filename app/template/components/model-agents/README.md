<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# agenci-modelu

## Cel
Obszar „Agenci i konta modelu” (nadzór): podagenci w tle wszystkich kont serwera (proces, konto systemowe, konto modelu, model, czas, tury, stan, zużycie), zapas kont modelu, znaczniki sesji miejsc z pochodzeniem i odblokowaniem, zakresy systemd `danaco-agent-*` oraz historia uruchomień i wznowień. Widok tylko do odczytu; dane z odczytu `agenci-modelu` (`danaco_diagnostic/model_agents.py`).

## Kto korzysta
- Widok (`model-agents.js`) jest w pakiecie na żądanie „obszary”; w programie głównym zostają odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu (`model-agents-loading.js`).
- Moduły importujące: `common/areas-registry.js`.
- Publiczny interfejs (eksporty): `ocenaObszaruAgenci`, `trescAgenci`.
- Punkty styku: odczyt obszaru `agenci` rejestruje się w `ODCZYTY_OBSZAROW` (`common/management-registries.js`); klasy z przedrostkiem `agenci-modelu-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `model-agents.js` | moduł ES widoku (pakiet „obszary”) | administrator | tak |
| `model-agents-loading.js` | odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu (program główny) | administrator | tak |
| `model-agents.js` | widok na wspólnych klockach (data-table, filter-list, confirm, section, fact-list, Resource); ładowany z pakietu „obszary” | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
