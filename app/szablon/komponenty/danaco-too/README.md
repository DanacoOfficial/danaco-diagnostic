# danaco-too

## Cel
Obszar „Danaco Too” serwera danaco-server: rdzeń i usługi, wydania, kolejka kont modelu, urządzenia, dziennik, połączenie programu z rdzeniem i rozmowa z asystentem Too. Zakres: stan rdzenia i usług `danaco-too*` (z ponownym uruchomieniem przez okno akcji), wydania aplikacji ze spisu `/releases/latest.json`, kolejka kont modelu i zdarzenia przełączania kont w rdzeniu, urządzenia, dziennik usług Danaco Too, połączenie programu z rdzeniem (parowanie kodem, wymiana klucza, odłączenie) oraz rozmowa z asystentem Too z tej strony. W wierszach stoi skutek (np. „Podpisany”, „suma kontrolna”), a szczegóły techniczne (Ed25519, minisign, pełna suma SHA-256) są w dymkach (decyzja D-55). Na pozostałych serwerach obszar tylko odsyła do danaco-server.

## Kto korzysta
<!-- generowane: importujace -->
- Moduły importujące: `wspolne/rejestr-obszarow.js`.
- Pakiet na żądanie: `obszary` (`GET /api/pakiet?nazwa=obszary`) — kod komponentu nie jest częścią strony głównej.
<!-- koniec -->
- Punkt montowania: jeden wpis w `wspolne/rejestr-obszarow.js` (`OBSZARY`, import z `danaco-too-ladowanie.js`) i arkusz w `index.html`; widok `danaco-too.js` jest w pakiecie na żądanie `obszary` (budżet bajtów strony głównej).
<!-- generowane: interfejs -->
- Publiczny interfejs (eksporty):
  - `danaco-too-ladowanie.js`:
    - `ocenaObszaruDanacoToo(ctx)`
    - `trescDanacoTooLadowanie(ctx)`
  - `danaco-too.js`:
    - `pobierzStanToo(wymus)` — Pobiera stan przy wejściu na obszar i co 30 s, gdy obszar jest otwarty.
    - `trescDanacoToo(ctx)`
<!-- koniec -->
- Dane: `GET /api/danaco-too/stan`, `POST /api/danaco-too/akcja`, `POST /api/danaco-too/rozmowa` (`domeny/danaco_too/danaco_too.py`; dawna ścieżka `danaco_too.py` działa jako alias).
- Punkty styku: klasy z przedrostkiem `danaco-too-` należą wyłącznie do tego komponentu; wspólne elementy (blok, plakietka, przycisk, komunikat, okno akcji) przez ich publiczne funkcje.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `danaco-too.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `danaco-too-ladowanie.js` | ocena kafla i ładowanie widoku z pakietu `obszary` (program główny) | administrator | tak |
| `danaco-too.js` | widok obszaru (pakiet `obszary`) | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Klucz połączenia programu leży w katalogu danych usługi (`danaco-too/urzadzenie.json`, 0600); usuwa go działanie „Odłącz”.
