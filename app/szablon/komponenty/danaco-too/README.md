# danaco-too

## Cel
Obszar „Danaco Too” serwera danaco-server: stan rdzenia i usług `danaco-too*` (z ponownym uruchomieniem przez okno akcji panelu), wydania aplikacji z manifestu `/releases/latest.json`, kolejka kont modelu i zdarzenia rotacji rdzenia, urządzenia, dziennik rdzenia i workera, połączenie panelu z rdzeniem (parowanie kodem, wymiana klucza, odłączenie) oraz rozmowa z asystentem Too z poziomu panelu. Na pozostałych serwerach obszar tylko odsyła do danaco-server.

## Kto korzysta
- Punkt montowania: jeden wpis w `wspolne/rejestr-obszarow.js` (`OBSZARY`) i arkusz w `index.html`.
- Publiczny interfejs (eksporty): `ocenaObszaruDanacoToo(ctx)`, `trescDanacoToo(ctx)`, `pobierzStanToo(wymus)`.
- Dane: `GET /api/danaco-too/stan`, `POST /api/danaco-too/akcja`, `POST /api/danaco-too/rozmowa` (`danaco_diagnostic/danaco_too.py`).
- Punkty styku: klasy z przedrostkiem `danaco-too-` należą wyłącznie do tego komponentu; wspólne elementy (blok, plakietka, przycisk, komunikat, okno akcji) przez ich publiczne funkcje.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `danaco-too.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `danaco-too.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta. Klucz połączenia panelu leży w katalogu danych usługi (`danaco-too/urzadzenie.json`, 0600); usuwa go działanie „Odłącz”.
