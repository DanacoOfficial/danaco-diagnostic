# agenci-modelu

## Cel
Obszar „Agenci i konta modelu” (P5.c, nadzór): podagenci w tle wszystkich kont serwera (proces, konto systemowe, konto modelu, model, czas, tury, stan, zużycie), zapas kont modelu, znaczniki sesji miejsc z pochodzeniem i odblokowaniem, zakresy systemd `danaco-agent-*` oraz historia uruchomień i wznowień. Widok tylko do odczytu; dane z odczytu `agenci-modelu` (`danaco_diagnostic/agenci_modelu.py`).

## Kto korzysta
- Widok (`agenci-modelu.js`) jest w pakiecie na żądanie „obszary” (etap B0b); w programie głównym zostają odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu (`agenci-modelu-ladowanie.js`).
- Moduły importujące: `wspolne/rejestr-obszarow.js`.
- Publiczny interfejs (eksporty): `ocenaObszaruAgenci`, `trescAgenci`.
- Punkty styku: odczyt obszaru `agenci` rejestruje się w `ODCZYTY_OBSZAROW` (`wspolne/rejestry-zarzadzania.js`); klasy z przedrostkiem `agenci-modelu-` należą wyłącznie do tego komponentu.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `agenci-modelu.js` | moduł ES widoku (pakiet „obszary”) | administrator | tak |
| `agenci-modelu-ladowanie.js` | odczyt przy wejściu na obszar, ocena kafla i ładowanie widoku z pakietu (program główny) | administrator | tak |
| `agenci-modelu.js` (etap C3a) | widok na wspólnych klockach (data-table, filter-list, confirm, section, fact-list, Resource); ładowany z pakietu „obszary” | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
