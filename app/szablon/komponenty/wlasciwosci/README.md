# wlasciwosci

## Cel
Właściwości pliku lub katalogu w panelu szczegółów eksploratora (`wlasciwosci-panel.js`, pakiet `files`: fakty z listy, odczyt właściwości w `Resource`, rozmiar katalogu, suma SHA-256 i historia na żądanie)
oraz okno uprawnień (`wlasciwosci.js`, program główny), w którym działa edytor uprawnień z `komponenty/uprawnienia`.

## Kto korzysta
- Moduły importujące `wlasciwosci.js`: `komponenty/eksplorator/eksplorator-widok.js` (okno uprawnień), `komponenty/element-sciezki/element-sciezki.js` (schowek), `komponenty/przywracanie-kopii/przywracanie-kopii.js` (pola okna), `komponenty/uprawnienia/uprawnienia.js`.
- Publiczny interfejs `wlasciwosci.js` (eksporty): `wl`, `nowyStanOgolnych`, `nowyStanHistorii`, `otworzUprawnienia`, `zamknijWlasciwosci`, `rysujWlasciwosci`, `kopiujDoSchowka`, `faktyWl`, `poleWl`.
- Publiczny interfejs `wlasciwosci-panel.js` (eksport): `filesPropertiesPanel({ key, rows, serwer, katalog, stamp, actions })`.
- Punkty styku: klasy z przedrostkiem `wlasciwosci-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `wlasciwosci.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `wlasciwosci.js` | moduł ES w programie głównym: okno uprawnień, schowek, pomocnicze elementy okien plików | administrator | tak |
| `wlasciwosci-panel.js` | moduł ES pakietu `files`: panel Właściwości na `detail-panel` | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
