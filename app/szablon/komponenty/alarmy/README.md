# alarmy

## Cel
Obszar „Alarmy”: trwające alarmy w tabeli (`data-table`) z grupowaniem po obszarze albo serwerze, filtrami (poziom, serwer, obszar, wyciszone), zaznaczaniem i działaniami
zbiorczymi w jednym oknie potwierdzenia („Wycisz zaznaczone” na czas, „Zdejmij wyciszenie”, „Przygotuj naprawy” z kolejki przygotowanych napraw), przyciskiem „Zatwierdź naprawę”
w wierszu alarmu z pozycją kolejki oraz karta „Historia” minionych alarmów obu serwerów. Wspólne narzędzia widoków obszarów serwera (etap C3b) są w `area-kit.js`.

## Kto korzysta
- Widok (`alarms-view.js`) i `area-kit.js` są w pakiecie na żądanie „obszary” (etap C3b); w programie głównym zostają ocena kafla i ładowanie widoku z pakietu (`alarmy.js`).
- Moduły importujące: `wspolne/rejestr-obszarow.js` (`alarmy.js`); `area-kit.js` importują widoki obszarów serwera w pakiecie „obszary” (Alarmy, Konta, Zapora, Uwierzytelnienia, Dostęp, Dzienniki, Kosz, Kopie, Historia napraw).
- Publiczny interfejs (eksporty): `ocenaObszaruAlarmy`, `trescAlarmy` (ładowanie), `alarmsAreaContent` (widok w pakiecie); `area-kit.js`: `areaEntryResource`, `areaEntryView`, `areaParam`, `areaSetParam`, `areaChoice`,
  `areaGuard`, `areaBulkConfirm`, `areaRunAction`, `areaApproveQueueItem`, `areaSafeId`, `areaGroups`, `areaNamesList`.
- Stan widoku w adresie: `?karta=` (trwające, historia), `?serwer=wszystkie` (zakres), `?rodzaj=` (grupowanie: serwer, obszar, brak), `?f=` i `?q=` (filtry), `?sort=`, `?row=` (rozwinięty wiersz).
- Punkty styku: klasy z przedrostkiem `alarmy-`, `alarms-` i `area-kit-` należą wyłącznie do tego komponentu; selektory testów: `data-table`, `data-filter-list`, `data-akcja` (`table-action`, `alarm-bulk-unmute`, `alarm-bulk-repairs`), `data-naprawa`.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `alarmy.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu, wspólne `area-kit-`) | administrator | tak |
| `alarmy.js` | ocena kafla i ładowanie widoku z pakietu (program główny) | administrator | tak |
| `alarms-view.js` | widok obszaru na `data-table`, `filter-list`, `section` i `confirm` (pakiet „obszary”) | administrator | tak |
| `area-kit.js` | wspólne narzędzia widoków obszarów: zasób z wpisu odczytu, działania zbiorcze w jednym oknie, parametry adresu (pakiet „obszary”) | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
