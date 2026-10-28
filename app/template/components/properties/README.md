# wlasciwosci

## Cel
Okno właściwości pliku lub katalogu: informacje, suma kontrolna, historia i zakładki.

## Kto korzysta
- Moduły importujące: `components/editor/editor.js`, `components/explorer/explorer.js`, `components/path-element/path-element.js`, `components/backup-point-restore/backup-point-restore.js`, `components/permissions/permissions.js`.
- Publiczny interfejs (eksporty): `CZAS_KOPIOWANIA_MS`, `CZAS_PAKOWANIA_MS`, `wl`, `nowyStanOgolnych`, `nowyStanHistorii`, `otworzWlasciwosci`, `otworzUprawnienia`, `zamknijWlasciwosci`, `rysujWlasciwosci`, `kopiujDoSchowka`, `faktyWl`, `poleWl`.
- Punkty styku: klasy z przedrostkiem `wlasciwosci-` należą wyłącznie do tego komponentu; inne komponenty dostają zmiany wyglądu przez zmienne CSS (`--…`) albo własne klasy-aliasy w swoich arkuszach.

## Wykaz
| Plik/katalog | Rola | Kto tworzy | Trwały |
|---|---|---|---|
| `README.md` | ten opis | administrator | tak |
| `properties.css` | arkusz stylów komponentu (klasy z przedrostkiem komponentu) | administrator | tak |
| `properties.js` | moduł ES komponentu | administrator | tak |

## Sprzątanie
Nic nie przyrasta.
