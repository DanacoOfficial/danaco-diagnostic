<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# centrum-napraw

## Cel
Obszar serwera „Centrum napraw”: problemy wykryte w stanie serwera, dla których jest gotowa naprawa z zamkniętej listy akcji usługi (restart usługi po awarii,
ponowne uruchomienie zadania zakończonego błędem, restart kontenera, który się restartuje albo jest chory, zakończenie pozostałości po sesjach, zwolnienie pamięci
podręcznej przy braku pamięci, poprawki bezpieczeństwa). Naprawa pojedyncza otwiera okno skutków; hurtem: zaznaczanie i „Napraw zaznaczone” (po kolei,
z podsumowaniem). Każda naprawa idzie zwykłą drogą akcji (przygotuj → token → wykonaj), więc działają uprawnienia sesji i dziennik napraw. Problemy bez automatu
(np. pełny dysk) mają przejście do obszaru, w którym decyduje właściciel.
Gdy serwer ma włączoną kolejkę przygotowanych napraw (`repair_queue.enabled`), widok pokazuje kolejkę (komponent `repair-queue`: zatwierdzanie, odrzucanie, cofanie, przełączniki), a lista propozycji zostaje tylko na serwerach bez kolejki.

## Kto korzysta
- Moduły importujące: `common/areas-registry.js` importuje `repair-center-loading.js` (obszar `centrum-napraw`, trasa `#/serwer/<serwer>/centrum-napraw`); widok `repair-center.js` jest w pakiecie na żądanie `obszary` (budżet bajtów strony głównej).
- Publiczny interfejs (eksporty): `propozycjeNapraw(nazwa, st)` (dyski „bez automatu” liczy `dyskiZajete(st)` z `common/ratings.js`: od progu ostrzeżenia `progi.dysk_proc`, jak alarm), `ocenaObszaruCentrumNapraw(ctx)`, `trescCentrumNaprawLadowanie(ctx)` (ładowanie) i `trescCentrumNapraw(ctx)` (pakiet `obszary`); dla kolejki: `sekcjaKolejki(st)`, `kontekstPozycjiKolejki(p)`, `liczbaDoZatwierdzenia(nazwy)`, `przyciskiNaprawyKolejki(…)` (karta alarmu; „Przygotuj naprawę” z `repair-actions` to `przyciskiNaprawyAlarmu`).
- Widok stoi na klockach `section`, `data-table` (tabela `centrum-napraw`: zaznaczanie, sortowanie po pilności, „Napraw” w wierszu) i `confirm` (hurtem „Napraw zaznaczone” przez `bulkConfirm` z `alerts/area-bulk.js`).
- Punkty styku: klasy z przedrostkiem `centrum-napraw-`; kolory tylko ze zmiennych motywu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `repair-center-loading.js` | propozycje napraw, ocena kafla i ładowanie widoku z pakietu `obszary` (program główny) | administrator | tak |
| `repair-center.js` | widok obszaru (pakiet `obszary`) | administrator | tak |
| `repair-center.css` | arkusz stylów obszaru (w `index.html`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
