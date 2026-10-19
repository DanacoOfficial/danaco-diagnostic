# centrum-napraw

## Cel
Obszar serwera „Centrum napraw”: problemy wykryte w stanie serwera, dla których jest gotowa naprawa z zamkniętej listy. Zakres: problemy wykryte w stanie serwera, dla których jest gotowa naprawa z zamkniętej listy akcji usługi (restart usługi po awarii, ponowne uruchomienie zadania zakończonego błędem, restart kontenera, który się restartuje albo jest chory, zakończenie pozostałości po sesjach, zwolnienie pamięci podręcznej przy braku pamięci, poprawki bezpieczeństwa). Naprawa pojedyncza otwiera okno skutków; hurtem: zaznaczanie i „Napraw zaznaczone” (po kolei, z podsumowaniem). Każda naprawa idzie zwykłą drogą akcji (przygotuj → token → wykonaj), więc działają uprawnienia sesji i dziennik napraw. Problemy bez automatu (np. pełny dysk) mają przejście do obszaru, w którym decyduje właściciel.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`.
- Pakiet na żądanie: `obszary` (`GET /api/pakiet?nazwa=obszary`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `centrum-napraw-ladowanie.js`:
    - `PROG_DYSKU_PROC`
    - `propozycjeNapraw(nazwa, st)` — Propozycje napraw dla jednego serwera, od najpilniejszych; bez napraw, których serwer i tak by odmówił (np. usługa bez akcji restartu).
    - `ocenaObszaruCentrumNapraw(ctx)`
    - `trescCentrumNaprawLadowanie(ctx)` — Widok obszaru z pakietu „obszary”; do czasu załadowania — komunikat ładowania (pakiet ładuje się raz na sesję strony).
  - `centrum-napraw.js`:
    - `trescCentrumNapraw(ctx)`
<!-- koniec -->
- Punkty styku: klasy z przedrostkiem `centrum-napraw-`; kolory tylko ze zmiennych motywu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `centrum-napraw-ladowanie.js` | propozycje napraw, ocena kafla i ładowanie widoku z pakietu `obszary` (program główny) | administrator | tak |
| `centrum-napraw.js` | widok obszaru (pakiet `obszary`) | administrator | tak |
| `centrum-napraw.css` | arkusz stylów obszaru (w `index.html`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
