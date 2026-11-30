<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# danaco-too

## Cel
Obszar „Danaco Too” serwera danaco-server: stan rdzenia i usług `danaco-too*` (z ponownym uruchomieniem przez okno akcji panelu), wydania aplikacji z manifestu `/releases/latest.json`, kolejka kont modelu i zdarzenia rotacji rdzenia, urządzenia, dziennik rdzenia i workera, połączenie panelu z rdzeniem (parowanie kodem, wymiana klucza, odłączenie) oraz rozmowa z asystentem Too z poziomu panelu. Na pozostałych serwerach obszar tylko odsyła do danaco-server.

## Kto korzysta
- Punkt montowania: jeden wpis w `common/areas-registry.js` (`OBSZARY`, import z `danaco-too-loading.js`) i arkusz w `index.html`; widok `danaco-too.js` jest w pakiecie na żądanie `obszary` (budżet bajtów strony głównej).
- Publiczny interfejs (eksporty): `ocenaObszaruDanacoToo(ctx)` i `trescDanacoTooLadowanie(ctx)` (program główny), `trescDanacoToo(ctx)` i `pobierzStanToo(wymus)` (pakiet `obszary`).
- Dane: `GET /api/danaco-too/stan`, `POST /api/danaco-too/akcja`, `POST /api/danaco-too/rozmowa` (`danaco_diagnostic/danaco_too.py`).
- Punkty styku: klasy z przedrostkiem `danaco-too-` należą wyłącznie do tego komponentu; wspólne elementy (blok, plakietka, przycisk, komunikat, okno akcji) przez ich publiczne funkcje.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `danaco-too.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `danaco-too-loading.js` | ocena kafla i ładowanie widoku z pakietu `obszary` (program główny) | administrator | tak |
| `danaco-too.js` | widok obszaru (pakiet `obszary`) | administrator | tak |
| `danaco-too.js` | widok na wspólnych klockach (data-table, filter-list, confirm, section, fact-list, Resource); ładowany z pakietu „obszary” | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Klucz połączenia panelu leży w katalogu danych usługi (`danaco-too/urzadzenie.json`, 0600); usuwa go działanie „Odłącz”.
