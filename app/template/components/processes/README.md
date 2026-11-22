<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# procesy

## Cel
Obszar „Procesy”: procesy wymagające uwagi, porządek procesów i sesji, pełna lista na żądanie.

## Kto korzysta
- Moduły importujące: `components/alarm/alarm.js`, `components/assistant/assistant.js`, `components/repair-window/repair-window.js`, `components/memory/memory.js`, `components/processor/processor.js`, `components/code-cli-sessions/code-cli-sessions.js`, `components/details/details.js`, `common/areas-registry.js`, `common/view-rendering.js`.
- Publiczny interfejs (eksporty): `ryzykoProcesu`, `mozeZakonczyc`, `przyciskProcesu`, `wierszProcesu`, `wszystkieProcesy`, `znajdzProcesPoPid`, `ocenaObszaruProcesy`, `STANY_GRUP`, `podsumowaniePorzadku`, `pobierzPorzadekGdyPotrzebny`, `trescProcesy`, `procesZListy`.
- Punkty styku: klasy z przedrostkiem `procesy-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `processes.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `processes.js` | moduł ES komponentu | administrator | tak |
| `processes-view.js` | widok obszaru „Procesy” (pakiet „obszary”): karty Do przejrzenia, Grupy i sesje, Wyszukiwanie | administrator | tak |
| `process-rows.js` | wiersze, kolumny i działania list procesów (Procesy, Procesor, Pamięć) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
